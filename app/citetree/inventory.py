"""Append-only citation inventories. Each committed page publishes a revision."""
import base64
import csv
import hashlib
import io
import json
import os
import re
import sqlite3
import threading
import time
import uuid
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from urllib.error import HTTPError

from citetree import discovery


def authors(work):
    people = [a.get("author") or {} for a in work.get("authorships") or []]
    return dict(
        institutionMeta={
            inst["id"]: [inst.get("type") or "", inst.get("country_code") or ""]
            for author in work.get("authorships") or []
            for inst in author.get("institutions") or []
            if inst.get("id") and inst.get("display_name")
        },
        institutionIds=[
            [
                inst.get("id") or ""
                for inst in a.get("institutions") or []
                if inst.get("display_name") or inst.get("id")
            ]
            for a in work.get("authorships") or []
        ],
        institutions=[
            [
                inst.get("display_name") or inst.get("id")
                for inst in a.get("institutions") or []
                if inst.get("display_name") or inst.get("id")
            ]
            for a in work.get("authorships") or []
        ],
        names=[p.get("display_name") or "" for p in people],
        ids=[
            p.get("id") if p.get("id") and p["id"].rsplit("/", 1)[-1] != "A9999999999" else ""
            for p in people
        ],
        orcids=[p.get("orcid") or "" for p in people],
        complete=bool(people) and len(people) < 100 and not work.get("is_authors_truncated"),
    )


def name_parts(name):
    normalized = "".join(
        c for c in unicodedata.normalize("NFKD", name.casefold()) if not unicodedata.combining(c)
    )
    if "," in normalized:
        last, first = normalized.split(",", 1)
        normalized = first + " " + last
    return re.findall(r"[^\W\d_]+", normalized)


def possible_match(a, b):
    # Allow reversed names, missing middle names and given-name initials.
    if sorted(a) == sorted(b) or "".join(a) == "".join(b):
        return True
    return any(
        x[-1] == y[-1] and (x[0] == y[0] or (min(len(x[0]), len(y[0])) == 1 and x[0][0] == y[0][0]))
        for x in (a, a[::-1])
        for y in (b, b[::-1])
    )


def identity_pairs(a, b):
    left, right = [[name_parts(name) for name in group["names"]] for group in (a, b)]
    pairs = []
    for i, x in enumerate(left):
        for k, y in enumerate(right):
            if not x or not y or not possible_match(x, y):
                continue
            orgs = [
                set(g["institutions"][idx]) if g.get("institutions") else set()
                for g, idx in ((a, i), (b, k))
            ]
            pairs.append(
                dict(
                    target=a["names"][i],
                    source=b["names"][k],
                    sharedInstitutions=sorted(orgs[0] & orgs[1]),
                )
            )
    return pairs


def compare(a, b):
    ids, orcids = (
        [[v.rstrip("/").rsplit("/", 1)[-1].upper() for v in group[field]] for group in (a, b)]
        for field in ("ids", "orcids")
    )
    if (set(orcids[0]) & set(orcids[1])) - {""}:
        return "self", "orcids"
    shared = (set(ids[0]) & set(ids[1])) - {""}
    if shared:
        if any(
            oa and ob and oa != ob
            for ia, oa in zip(ids[0], orcids[0])
            for ib, ob in zip(ids[1], orcids[1])
            if ia == ib and ia in shared
        ):
            return "unknown", "conflict"
        return "self", "ids"
    if not a["complete"] or not b["complete"]:
        return "unknown", "incomplete"
    if all(orcids[0] + orcids[1]):
        return "external", "orcids"
    parts = [name_parts(n) for n in a["names"] + b["names"]]
    if not all(parts):
        return "unknown", "incomplete"
    pairs = identity_pairs(a, b)
    if pairs:
        # Shared affiliations and coauthors support review but never prove identity alone.
        return (
            "unknown",
            "context_match"
            if len(pairs) > 1 or any(p["sharedInstitutions"] for p in pairs)
            else "name_match",
        )
    if any(len(n) < 2 or n == ["et", "al"] for n in parts):
        return "unknown", "incomplete"
    if all(ids[0] + ids[1]):
        return "external", "openalex_names"
    if any(min(len(n[0]), len(n[-1])) < 2 for n in parts):
        return "unknown", "incomplete"
    return "external", "names"


def source_people(scope, source, raw):
    people = json.loads(raw)
    if source in scope.get("supplementalInstitutions", {}):
        people["institutions"] = scope["supplementalInstitutions"][source]
        people["institutionIds"] = scope.get("supplementalInstitutionIds", {}).get(source, [])
    return people


def row(scope, work):
    key = work["id"].rsplit("/", 1)[-1]
    if not re.fullmatch(r"W\d+", key):
        raise ValueError("Invalid record")
    people = authors(work)
    people["outlet"] = discovery.outlet(work)
    # Preserve public repository locations, including arXiv abstracts and GitHub blobs.
    people["openLocations"] = list(
        dict.fromkeys(
            url
            for loc in work.get("locations") or []
            if loc.get("is_oa")
            for url in (loc.get("pdf_url"), loc.get("landing_page_url"))
            if isinstance(url, str)
            and re.match(
                r"https?://(?:(?:export\.|www\.)?arxiv\.org/|github\.com/|raw\.githubusercontent\.com/)",
                url,
            )
            and "?" not in url
        )
    )
    people["topics"] = sorted(
        {
            value["display_name"]
            for topic in work.get("topics") or []
            for value in (topic, topic.get("subfield") or {}, topic.get("field") or {})
            if value.get("display_name")
        }
    )
    kind, basis = compare(scope["people"], people)
    pdf = any(loc.get("pdf_url") for loc in work.get("locations") or [])
    return (
        key,
        work.get("title") or key,
        work.get("publication_year") or "",
        work.get("doi") or "",
        ", ".join(people["names"]),
        kind,
        basis,
        "link" if pdf else "none",
        json.dumps(people, ensure_ascii=False),
    )


class Inventory:
    def __init__(self, root, *, project=None, pool=None):
        self.project = project
        self.path = root / "inventory.sqlite3"
        self.exports = root / "exports"
        self.pool = pool or ThreadPoolExecutor(max_workers=1)
        self.lock = threading.RLock()
        self.active = {}
        with self.db() as db:
            db.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS revisions(
                  job TEXT, rev INTEGER, info TEXT, PRIMARY KEY(job,rev));
                CREATE TABLE IF NOT EXISTS records(
                  job TEXT, scope INTEGER, rev INTEGER, source TEXT, title TEXT, year TEXT,
                  doi TEXT, names TEXT, kind TEXT, basis TEXT, pdf TEXT, people TEXT,
                  PRIMARY KEY(job,scope,source));
                CREATE INDEX IF NOT EXISTS by_revision ON records(job,rev);
                CREATE TABLE IF NOT EXISTS checks(
                  job TEXT, scope INTEGER, source TEXT, first INTEGER, last INTEGER,
                  classification TEXT, note TEXT, evidence TEXT, checked REAL,
                  PRIMARY KEY(job,scope,source,first));
                CREATE TABLE IF NOT EXISTS seen(
                  job TEXT, scope INTEGER, source TEXT, PRIMARY KEY(job,scope,source));
                CREATE TABLE IF NOT EXISTS open_links(
                  job TEXT, scope INTEGER, source TEXT, urls TEXT,
                  PRIMARY KEY(job,scope,source));
                CREATE TABLE IF NOT EXISTS pages(
                  job TEXT, scope INTEGER, cursor TEXT, fetched REAL, hits INTEGER,
                  PRIMARY KEY(job,scope,cursor));
            """
            )
            if "basis" not in {r[1] for r in db.execute("PRAGMA table_info(checks)")}:
                db.execute("ALTER TABLE checks ADD COLUMN basis TEXT NOT NULL DEFAULT 'review'")
            # Old revisions expose all records. Seed their first published set once.
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='scan_hits'").fetchone():
                db.execute("BEGIN IMMEDIATE")
                db.execute(
                    """CREATE TABLE scan_hits(
                    job TEXT, scope INTEGER, scan INTEGER, source TEXT, rev INTEGER,
                    PRIMARY KEY(job,scope,scan,source))"""
                )
                db.execute(
                    """INSERT INTO scan_hits SELECT job,scope,1,source,rev
                              FROM records WHERE pdf!='manual'"""
                )
            db.execute("CREATE INDEX IF NOT EXISTS scan_source ON scan_hits(job,scope,source,scan)")
            for table, columns in (
                ("records", {"identity_rev": "INTEGER DEFAULT 0", "links_rev": "INTEGER DEFAULT 0"}),
                ("checks", {"quote_key": "TEXT", "quote_decision": "TEXT", "year_override": "TEXT"}),
            ):
                existing = {r[1] for r in db.execute(f"PRAGMA table_info({table})")}
                for name, kind in columns.items():
                    if name not in existing:
                        db.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
            db.execute(
                """CREATE TABLE IF NOT EXISTS pending_metadata(
                job TEXT, scope INTEGER, source TEXT, payload TEXT, urls TEXT,
                PRIMARY KEY(job,scope,source))"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS record_history AS
                SELECT r.*,r.rowid AS seq, l.urls,0 AS until_rev FROM records r
                LEFT JOIN open_links l USING(job,scope,source) WHERE 0"""
            )
            db.execute("CREATE INDEX IF NOT EXISTS record_period ON record_history(job,rev,until_rev)")
            for j in self.tasks(db):
                if j["state"] in ("running", "queued", "pausing"):
                    self.save(db, j, "paused")

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def tasks(self, db=None):
        if db is None:
            with self.db() as conn:
                jobs = self.tasks(conn)
                for j in jobs:
                    if j["state"] in ("done", "partial", "paused"):
                        j["csvReady"] = self.csv_path(j).is_file()
                return jobs
        return [
            json.loads(r[0])
            for r in db.execute(
                "SELECT info FROM revisions JOIN (SELECT job,max(rev) rev FROM revisions GROUP BY job) USING(job,rev)"
            )
        ]

    def get(self, db, key, rev=None):
        r = db.execute(
            "SELECT info FROM revisions WHERE job=? AND (? IS NULL OR rev=?) ORDER BY rev DESC LIMIT 1",
            (key, rev, rev),
        ).fetchone()
        if not r:
            raise ValueError("找不到清单 / Inventory not found")
        return json.loads(r[0])

    def save(self, db, j, state):
        j.update(state=state, rev=j["rev"] + 1, updated=time.time())
        db.execute(
            "INSERT INTO revisions VALUES(?,?,?)", (j["id"], j["rev"], json.dumps(j, ensure_ascii=False))
        )

    @staticmethod
    def membership(j, history=False):
        """Published source set for this revision. A retry stays private until verified."""
        rounds = [
            (i, int(s.get("published", 1))) for i, s in enumerate(j["scopes"]) if s.get("scan", 1) > 1
        ]
        if not rounds:
            return "0" if history else "1"
        published = "CASE r.scope " + " ".join(f"WHEN {i} THEN {n}" for i, n in rounds) + " ELSE 1 END"
        hit = """SELECT 1 FROM scan_hits h WHERE h.job=r.job AND h.scope=r.scope
                 AND h.source=r.source AND h.rev<=""" + str(
            int(j["rev"])
        )
        active = f"""(r.pdf='manual' OR coalesce(c.evidence,'') IN ('verified','matched')
                     OR EXISTS({hit} AND h.scan={published}))"""
        if history:
            return f"NOT {active} AND EXISTS({hit} AND h.scan<{published})"
        return active

    def recount(self, db, j):
        revision = dict(j, rev=j["rev"] + 1)
        base = """ FROM records r LEFT JOIN checks c
                   ON c.job=r.job AND c.scope=r.scope AND c.source=r.source AND c.last IS NULL
                   WHERE r.job=? AND """
        j.update(count=0, external=0, self=0, unknown=0, excluded=0, links=0, screening={})
        sql = (
            """SELECT coalesce(c.classification,r.kind), r.kind, r.basis,
                 count(*), sum(r.pdf='link')"""
            + base
            + self.membership(revision)
        )
        for kind, initial, basis, n, links in db.execute(sql + " GROUP BY 1,2,3", (j["id"],)):
            j[kind] += n
            j["count"] += n
            j["links"] += links
            if initial == "external":
                j["screening"][basis] = j["screening"].get(basis, 0) + n
        j["historyCount"] = db.execute(
            "SELECT count(*)" + base + self.membership(revision, True), (j["id"],)
        ).fetchone()[0]

    @staticmethod
    def records_at(j):
        # Preserve row order and keep a link set in the same interval as its metadata.
        rev = int(j["rev"])
        return f"""(SELECT r.*,r.rowid AS seq,l.urls,NULL AS until_rev FROM records r
                    LEFT JOIN open_links l USING(job,scope,source) WHERE r.rev<={rev}
                    UNION ALL SELECT * FROM record_history WHERE rev<={rev} AND until_rev>={rev})"""

    def publish_metadata(self, db, j, i):
        """Publish a verified rescan in the same transaction as its membership."""
        scope = j["scopes"][i]
        revision = j["rev"] + 1
        sql = """SELECT r.*,p.payload,p.urls AS fresh_urls,l.urls,c.classification,c.note,c.basis AS decision
                 FROM pending_metadata p JOIN records r USING(job,scope,source)
                 LEFT JOIN open_links l USING(job,scope,source)
                 LEFT JOIN checks c ON c.job=r.job AND c.scope=r.scope AND c.source=r.source AND c.last IS NULL
                 WHERE p.job=? AND p.scope=?"""
        for old in db.execute(sql, (j["id"], i)):
            record = json.loads(old["payload"])
            source, title, year, doi, names, kind, basis, pdf, raw = record
            ref = (j["id"], i, source)
            old_people, fresh = json.loads(old["people"]), json.loads(raw)
            links_changed = json.loads(old["urls"] or "[]") != json.loads(old["fresh_urls"])
            author_fields = ("names", "ids", "orcids", "complete")
            identity_changed = doi != old["doi"] or any(
                old_people.get(k) != fresh.get(k) for k in author_fields
            )
            if (
                not links_changed
                and old_people == fresh
                and (title, str(year), doi, names, kind, basis, pdf)
                == tuple(old[k] for k in ("title", "year", "doi", "names", "kind", "basis", "pdf"))
            ):
                continue
            db.execute(
                """INSERT INTO record_history SELECT r.*,r.rowid,l.urls,?
                          FROM records r LEFT JOIN open_links l USING(job,scope,source)
                          WHERE job=? AND scope=? AND source=?""",
                (revision - 1, *ref),
            )
            db.execute(
                """UPDATE records SET rev=?,title=?,year=?,doi=?,names=?,kind=?,basis=?,pdf=?,people=?,
                          identity_rev=?,links_rev=? WHERE job=? AND scope=? AND source=?""",
                (
                    revision,
                    *record[1:],
                    revision if identity_changed else old["identity_rev"],
                    revision if links_changed else old["links_rev"],
                    *ref,
                ),
            )
            if links_changed:
                db.execute(
                    "INSERT OR REPLACE INTO open_links VALUES(?,?,?,?)", (*ref, old["fresh_urls"])
                )
            for key in ("supplementalInstitutions", "supplementalInstitutionIds"):
                scope.get(key, {}).pop(source, None)
            if identity_changed and old["classification"]:
                if old["decision"] in ("review", "review_conflict"):
                    # A changed byline cannot silently defeat a human decision.
                    if kind != old["classification"] or doi != old["doi"]:
                        self.set_check(
                            db,
                            j,
                            ref,
                            old["classification"],
                            "unknown",
                            "作者或标识变更，需复核 / Metadata changed · " + (old["note"] or ""),
                            "unverified",
                            "review_conflict",
                        )
                else:
                    db.execute(
                        "UPDATE checks SET last=? WHERE job=? AND scope=? AND source=? AND last IS NULL",
                        (revision - 1, *ref),
                    )
        db.execute("DELETE FROM pending_metadata WHERE job=? AND scope=?", (j["id"], i))

    def add(self, db, j, i, record):
        cur = db.execute(
            "INSERT OR IGNORE INTO records(job,scope,rev,source,title,year,doi,names,kind,basis,pdf,people) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (j["id"], i, j["rev"] + 1, *record),
        )
        if record[7] != "manual":
            scope = j["scopes"][i]
            scan = scope.get("scan", 1)
            scope["count"] += db.execute(
                "INSERT OR IGNORE INTO scan_hits VALUES(?,?,?,?,?)",
                (j["id"], i, scan, record[0], j["rev"] + 1),
            ).rowcount
            if scan > 1:
                return
        if cur.rowcount:
            j[record[5]] += 1
            if record[5] == "external" and "screening" in j:
                counts = j["screening"]
                counts[record[6]] = counts.get(record[6], 0) + 1
            j["count"] += 1
            if record[7] == "manual":
                j["manual"] += 1
            else:
                j["links"] += int(record[7] == "link")

    def submit(self, data):
        start, end = (int(data[k]) if data.get(k) else None for k in ("minYear", "maxYear"))
        if (
            not data["papers"]
            or not 1000 <= (1000 if start is None else start) <= (9999 if end is None else end) <= 9999
        ):
            raise ValueError("请检查论文和年份 / Check papers and years")
        auto = bool(data["auto"])
        j = dict(
            id=uuid.uuid4().hex,
            inventory=True,
            fullText=data.get("fullText") is True,
            fullTextIssue=data.get("fullTextIssue", ""),
            created=time.time(),
            rev=0,
            start=start,
            end=end,
            auto=auto,
            scopes=[],
            screening={},
            count=0,
            manual=0,
            external=0,
            self=0,
            unknown=0,
            excluded=0,
            links=0,
            target=" · ".join(p["title"] for p in data["papers"]),
        )
        with self.lock, self.db() as db:
            for i, p in enumerate(data["papers"]):
                paper = {k: p.get(k, "") for k in ("title", "authors", "doi", "year")}
                if not paper["title"].strip():
                    raise ValueError("Missing title")
                j["scopes"].append(
                    dict(
                        paper=paper,
                        key="",
                        cursor="*",
                        scan=1,
                        published=1,
                        count=0,
                        total=None,
                        pages=0,
                        status="pending" if auto else "manual",
                    )
                )
                for src in p.get("sources", []):
                    year = src.get("year")
                    if (start or end) and (
                        not year or not (start or 1000) <= int(year) <= (end or 9999)
                    ):
                        continue
                    raw = base64.b64decode(src["data"], validate=True)
                    if not 0 < len(raw) <= 25000000:
                        raise ValueError("Invalid attachment")
                    fingerprint = hashlib.sha256(raw).hexdigest()
                    self.add(
                        db,
                        j,
                        i,
                        (
                            fingerprint,
                            src["name"],
                            year or "",
                            "",
                            "",
                            "unknown",
                            "unverified",
                            "manual",
                            "{}",
                        ),
                    )
                if (
                    not auto
                    and not db.execute(
                        "SELECT 1 FROM records WHERE job=? AND scope=?", (j["id"], i)
                    ).fetchone()
                ):
                    raise ValueError("缺少材料 / Missing material")
            self.save(db, j, "queued" if auto else "done")
            db.commit()
            if auto:
                self.schedule(j["id"])
            else:
                self.publish_csv(j)
        return {"id": j["id"]}

    def csv_path(self, j):
        return self.exports / f"他引清单-{j['id']}-v{j['rev']}.csv"

    def publish_csv(self, j):
        # The local copy is independent of browser polling and the optional model job.
        dest = self.csv_path(j)
        tmp = dest.with_suffix(".tmp")
        try:
            self.exports.mkdir(exist_ok=True, mode=0o700)
            content = self.read({"id": j["id"], "rev": j["rev"]}, export=True)
            tmp.write_bytes(content)
            tmp.replace(dest)
            if self.project:
                self.project.inventory_saved(j, content)
        except OSError:
            if self.project:
                self.project.warning = True
            return False
        return True

    def schedule(self, key):
        stop = self.active[key] = threading.Event()
        self.pool.submit(self.run, key, stop)

    def control(self, data):
        key, action = data["id"], data["action"]
        with self.lock, self.db() as db:
            j = self.get(db, key)
            if action == "pause" and key in self.active:
                self.active[key].set()
                self.save(db, j, "pausing")
            elif (
                key not in self.active
                and j["auto"]
                and (
                    action == "resume"
                    and j["state"] in ("paused", "partial")
                    or action == "rescan"
                    and j["state"] in ("done", "partial", "paused")
                )
            ):
                for i, s in enumerate(j["scopes"]):
                    if not s.get("scan") and s["status"] != "done":
                        # A pre-migration partial job may already have cumulative counts.
                        s["status"] = "mismatch"
                    if (
                        action == "rescan"
                        or s["status"] in ("mismatch", "cycle")
                        or (s["status"] == "depth" and os.getenv("OPENALEX_API_KEY"))
                    ):
                        s.update(
                            cursor="*",
                            pages=0,
                            total=None,
                            count=0,
                            status="pending",
                            scan=s.get("scan", 1) + 1,
                        )
                        db.execute("DELETE FROM pending_metadata WHERE job=? AND scope=?", (key, i))
                        db.execute("DELETE FROM seen WHERE job=? AND scope=?", (key, i))
                        db.execute("DELETE FROM pages WHERE job=? AND scope=?", (key, i))
                    if s["status"] != "done":
                        s["status"] = "pending"
                        s.pop("retryAt", None)
                        s.pop("httpStatus", None)
                self.save(db, j, "queued")
                db.commit()
                self.schedule(key)
            elif action == "check" and key not in self.active:
                if j["rev"] != data["rev"]:
                    raise ValueError("清单已更新，请刷新 / Refresh before reviewing")
                self.review(db, j, data)
                db.commit()
                self.publish_csv(j)
            elif action == "delete" and key not in self.active:
                for file in self.exports.glob(f"他引清单-{key}-v*.csv"):
                    file.unlink()
                for table in (
                    "scan_hits",
                    "record_history",
                    "pending_metadata",
                    "pages",
                    "records",
                    "revisions",
                    "seen",
                    "checks",
                    "open_links",
                ):
                    db.execute(f"DELETE FROM {table} WHERE job=?", (key,))
            else:
                raise ValueError("任务状态已变化 / Refresh task status")
        return {}

    def run(self, key, stop):
        try:
            with self.lock, self.db() as db:
                j = self.get(db, key)
                if not stop.is_set():
                    self.save(db, j, "running")
            for i, s in enumerate(j["scopes"]):
                if s["status"] == "done":
                    continue
                retried = False
                while not stop.is_set():
                    try:
                        if not s["key"]:
                            target = discovery.resolve(s["paper"])
                            if not target:
                                s["status"] = "ambiguous"
                                break
                            s.update(
                                key=target["id"].rsplit("/", 1)[-1],
                                people=authors(target),
                                targetTopics=[
                                    x["display_name"]
                                    for x in target.get("topics") or []
                                    if x.get("display_name")
                                ],
                                resolvedDoi=target.get("doi") or "",
                                matchedBy=target.get("matchedBy")
                                or ("doi" if s["paper"].get("doi") else "title"),
                            )
                            if self.project:
                                self.project.log("匹配代表作", scope=i, method=s["matchedBy"], work=s["key"])
                            retried = False
                        if s["cursor"] == "page:101":
                            s["status"] = "depth"
                            break
                        page = discovery.citation_page(s["key"], s["cursor"], j["start"], j["end"])
                        meta, results = page["meta"], page["results"]
                        nxt, total = meta["next_cursor"], meta.get("count")
                        if not isinstance(results, list) or (
                            nxt is not None and not isinstance(nxt, str)
                        ):
                            raise ValueError("Invalid page")
                        records = [row(s, w) for w in results]
                    except HTTPError as e:
                        s["httpStatus"] = e.code
                        s["status"] = {401: "auth", 403: "forbidden", 429: "rate_limited"}.get(
                            e.code, "network"
                        )
                        if e.code == 404 and not s["key"]:
                            s["status"] = "missing"
                        delay = discovery.retry_delay(e) if e.code == 429 else None
                        if self.project:
                            self.project.log(
                                "检索请求失败",
                                scope=i,
                                stage="page" if s["key"] else "resolve",
                                code=e.code,
                                retryAfter=delay,
                            )
                        if delay is not None:
                            s["retryAt"] = time.time() + max(1, delay)
                            if not retried and delay <= 60:
                                retried = True
                                s["status"] = "retrying"
                                with self.lock, self.db() as db:
                                    if stop.is_set():
                                        break
                                    self.save(db, j, "running")
                                if stop.wait(max(1, delay)):
                                    break
                                s.pop("retryAt", None)
                                s.pop("httpStatus", None)
                                continue
                        break
                    except Exception as e:
                        s["status"] = "network"
                        if self.project:
                            self.project.log(
                                "检索请求失败",
                                scope=i,
                                stage="page" if s["key"] else "resolve",
                                reason=type(e).__name__,
                            )
                        break
                    retried = False
                    with self.lock, self.db() as db:
                        if stop.is_set():
                            break
                        db.execute(
                            "INSERT INTO pages VALUES(?,?,?,?,?)",
                            (key, i, s["cursor"], time.time(), len(records)),
                        )
                        db.executemany(
                            "INSERT OR IGNORE INTO seen VALUES(?,?,?)", ((key, i, r[0]) for r in records)
                        )
                        for record, work in zip(records, results):
                            self.add(db, j, i, record)
                            links = (
                                discovery.open_links(work)
                                if j.get("fullText") and not j.get("fullTextIssue")
                                else []
                            )
                            if s.get("scan", 1) > 1:
                                db.execute(
                                    """INSERT OR IGNORE INTO pending_metadata VALUES(?,?,?,?,?)""",
                                    (
                                        key,
                                        i,
                                        record[0],
                                        json.dumps(record, ensure_ascii=False),
                                        json.dumps(links),
                                    ),
                                )
                            elif links:
                                db.execute(
                                    "INSERT OR IGNORE INTO open_links VALUES(?,?,?,?)",
                                    (key, i, record[0], json.dumps(links)),
                                )
                        s["pages"] += 1
                        changed = s["pages"] > 1 and total != s["total"]
                        s.update(total=total, cursor=nxt, status="running")
                        if (
                            changed
                            or (not records and nxt)
                            or (total is not None and s["count"] > total)
                        ):
                            s["status"] = "mismatch"
                        elif nxt == "page:101":
                            s["status"] = "depth"
                        elif nxt is None:
                            verified = db.execute(
                                "SELECT count(*) FROM seen WHERE job=? AND scope=?", (key, i)
                            ).fetchone()[0]
                            s["status"] = "done" if total == s["count"] == verified else "mismatch"
                            if s["status"] == "done" and s.get("scan", 1) > 1:
                                self.publish_metadata(db, j, i)
                                s["published"] = s["scan"]
                                self.recount(db, j)
                        elif (
                            not nxt
                            or db.execute(
                                "SELECT 1 FROM pages WHERE job=? AND scope=? AND cursor=?", (key, i, nxt)
                            ).fetchone()
                        ):
                            s["status"] = "cycle"
                        self.save(db, j, "running")
                    if s["status"] != "running":
                        break
                if stop.is_set():
                    break
                if s["status"] != "done":
                    with self.lock, self.db() as db:
                        if not stop.is_set():
                            self.save(db, j, "running")
        finally:
            with self.lock, self.db() as db:
                self.active.pop(key, None)
                latest = self.get(db, key)
                complete = all(s["status"] == "done" for s in latest["scopes"])
                self.save(db, latest, "done" if complete else "paused" if stop.is_set() else "partial")
                db.commit()
                self.publish_csv(latest)

    def analysis_rows(self, j):
        """Read one fixed revision in batches, without holding a transaction during inference."""
        last = 0
        while True:
            with self.db() as db:
                rows = db.execute(
                    f"""
                    SELECT r.seq,r.scope,r.source,r.title,coalesce(c.year_override,r.year) year,r.doi,r.pdf,r.urls,
                           r.people,r.identity_rev,r.links_rev,coalesce(c.basis,r.basis) AS basis
                    FROM {self.records_at(j)} r
                    LEFT JOIN checks c ON r.job=c.job AND r.scope=c.scope AND r.source=c.source
                      AND c.first<=? AND (c.last IS NULL OR c.last>=?)
                    WHERE r.job=? AND r.rev<=? AND r.seq>? AND
                      coalesce(c.classification,r.kind) IN ('external','unknown')
                      AND """
                    + self.membership(j)
                    + " ORDER BY r.seq LIMIT 200",
                    (j["rev"], j["rev"], j["id"], j["rev"], last),
                ).fetchall()
            if not rows:
                return
            yield from rows
            last = rows[-1]["seq"]

    def review(self, db, j, data):
        kind, note = data["kind"], data["note"].strip()
        ref = (j["id"], int(data["scope"]), data["source"])
        record = db.execute(
            """SELECT kind,pdf,classification,c.year_override,c.quote_key,c.quote_decision FROM records r
            LEFT JOIN checks c ON c.job=r.job AND c.scope=r.scope AND c.source=r.source AND c.last IS NULL
            WHERE r.job=? AND r.scope=? AND r.source=? AND """
            + self.membership(j),
            ref,
        ).fetchone()
        if (
            not record
            or kind not in ("external", "self", "unknown", "excluded")
            or not 1 <= len(note) <= 1500
        ):
            raise ValueError("请填写核验依据 / Provide review notes")
        verified = data.get("verified") is True
        if record["pdf"] == "manual" and kind in ("external", "self") and not verified:
            raise ValueError("请先核实正文引用链 / Verify the citation chain first")
        year = str(data.get("yearOverride", record["year_override"] or "")).strip()
        if year and (
            not verified or record["pdf"] != "manual" or not re.fullmatch(r"[1-9][0-9]{3}", year)
        ):
            raise ValueError("年份无效 / Invalid year")
        decision = data.get("quoteDecision", record["quote_decision"] or "")
        quote_key = data.get("quoteKey", record["quote_key"] or "") or ""
        if decision and (
            not isinstance(quote_key, str)
            or decision not in ("target", "other")
            or not re.fullmatch("[0-9a-f]{64}", quote_key)
            or not verified
        ):
            raise ValueError("请核实具体引句与代表作的对应关系 / Verify this excerpt first")
        self.set_check(
            db,
            j,
            ref,
            record["classification"] or record["kind"],
            kind,
            note,
            "verified" if verified else "unverified",
            "review",
            quote_key if decision else None,
            decision or None,
            year or None,
        )
        if any(s.get("published", 1) > 1 for s in j["scopes"]):
            self.recount(db, j)
        self.save(db, j, j["state"])

    def set_check(
        self, db, j, ref, previous, kind, note, evidence, basis, quote_key=None, decision=None, year=None
    ):
        j[previous] -= 1
        j[kind] = j.get(kind, 0) + 1
        db.execute(
            "UPDATE checks SET last=? WHERE job=? AND scope=? AND source=? AND last IS NULL",
            (j["rev"], *ref),
        )
        db.execute(
            "INSERT INTO checks VALUES(?,?,?,?,NULL,?,?,?,?,?,?,?,?)",
            (*ref, j["rev"] + 1, kind, note, evidence, time.time(), basis, quote_key, decision, year),
        )

    def reconcile(self, key, outcomes, *, recheck=False, supplements=None):
        """Apply a batch to the latest revision. A human decision always wins."""
        with self.lock, self.db() as db:
            if key in self.active:
                return False
            j = self.get(db, key)
            changed = False
            sql = """SELECT r.scope,r.source,r.people,coalesce(c.classification,r.kind) kind,
                       coalesce(c.basis,r.basis) basis FROM records r
                       LEFT JOIN checks c ON r.job=c.job AND r.scope=c.scope AND r.source=c.source AND c.last IS NULL
                       WHERE r.job=? AND r.pdf!='manual' AND """ + self.membership(
                j
            )
            if recheck:
                # Older snapshots lack affiliations. Only attach a supplement when its
                # ordered author names match, and keep the earlier revisions intact.
                for scope in j["scopes"]:
                    fresh = (supplements or {}).get(scope["key"])
                    if fresh and fresh["names"] == scope["people"]["names"]:
                        scope["people"]["institutions"] = fresh["institutions"]
                counts = {}
                rows = db.execute(sql, (key,))
            else:
                rows = (
                    db.execute(sql + " AND r.scope=? AND r.source=?", (key, i, source)).fetchone()
                    for i, source in outcomes
                )
            for row in rows:
                if (
                    not row
                    or row["basis"] in ("review", "review_conflict", "model")
                    or row["kind"] in ("excluded", "self")
                ):
                    continue
                i, source = row["scope"], row["source"]
                kind, basis = row["kind"], row["basis"]
                evidence, note = "unverified", ""
                if recheck and kind == "unknown":
                    scope = j["scopes"][i]
                    people = source_people(scope, source, row["people"])
                    fresh = (supplements or {}).get(source)
                    if fresh and fresh["names"] == people["names"]:
                        people["institutions"] = fresh["institutions"]
                        scope.setdefault("supplementalInstitutions", {})[source] = fresh["institutions"]
                        scope.setdefault("supplementalInstitutionIds", {})[source] = fresh.get(
                            "institutionIds", []
                        )
                    kind, basis = compare(scope["people"], people)
                if recheck and kind == "external":
                    counts[basis] = counts.get(basis, 0) + 1
                item = outcomes.get((i, source), {})
                relation = item.get("relation")
                page = item.get("page")
                if (
                    relation in ("external", "self")
                    and item.get("quoteTarget", "target") == "target"
                    and item.get("quoteLocation", "matched") == "matched"
                    and type(page) is int
                    and page > 0
                    and str(item.get("quote") or "").strip()
                    and item.get("reason")
                    and basis != "conflict"
                    and (basis not in ("name_match", "context_match") or item.get("authorEvidence"))
                ):
                    if relation == "self" and basis == "orcids":
                        kind, basis = "unknown", "conflict"
                    else:
                        kind, basis = relation, "model"
                    evidence = "matched"
                    note = f'p. {page} · {item["reason"]} · {item["quote"]}'[:1500]
                if (kind, basis) != (row["kind"], row["basis"]):
                    self.set_check(db, j, (key, i, source), row["kind"], kind, note, evidence, basis)
                    changed = True
            if recheck and "screening" not in j:
                j["screening"] = counts
                changed = True
            if changed:
                self.save(db, j, j["state"])
                db.commit()
                self.publish_csv(j)
            return True

    def read(self, data, export=False, *, all_rows=False, include_people=False):
        with self.db() as db:
            db.execute("BEGIN")
            j = self.get(db, data["id"], data.get("rev"))
            base = f""" FROM {self.records_at(j)} r LEFT JOIN checks c
                ON r.job=c.job AND r.scope=c.scope AND r.source=c.source
                AND c.first<=? AND (c.last IS NULL OR c.last>=?)
                WHERE r.job=? AND r.rev<=?"""
            base += " AND " + self.membership(j, data.get("history") in ("1", True))
            args = [j["rev"], j["rev"], j["id"], j["rev"]]
            for k in ("kind", "pdf", "scope"):
                if data.get(k, "") != "":
                    column = "coalesce(c.classification,r.kind)" if k == "kind" else "r." + k
                    base += f" AND {column}=?"
                    args.append(data[k])
            if data.get("q"):
                base += " AND instr(lower(title||' '||names||' '||doi||' '||r.source||' '||coalesce(c.year_override,r.year)),lower(?))"
                args.append(data["q"].strip())
            sql = (
                """SELECT r.scope,r.source,title,coalesce(c.year_override,r.year) year,doi,names,
                     c.year_override AS yearOverride,c.quote_key AS quoteKey,c.quote_decision AS quoteDecision,
                     r.identity_rev,r.links_rev,
                     coalesce(c.classification,r.kind) kind,
                     coalesce(c.basis,r.basis) basis,
                     pdf,c.note,coalesce(c.evidence,'unverified') evidence,c.checked"""
                + (",r.people" if include_people else "")
                + base
                + " ORDER BY r.seq"
            )
            if export:
                return export_csv(j, db.execute(sql, args), history=data.get("history") in ("1", True))
            if all_rows:
                return j, db.execute(sql, args).fetchall()
            count = db.execute("SELECT count(*)" + base, args).fetchone()[0]
            rows = db.execute(sql + " LIMIT 25 OFFSET ?", [*args, max(0, int(data.get("offset", 0)))])
            return dict(
                job=j, latest=self.get(db, j["id"])["rev"], matches=count, rows=[dict(r) for r in rows]
            )


def export_csv(j, rows, *, history=False):
    out = io.StringIO()
    writer = csv.writer(out)

    def write(*values):
        writer.writerow(
            [
                "'" + v if isinstance(v, str) and v.lstrip().startswith(("=", "+", "-", "@")) else v
                for v in values
            ]
        )

    write(
        "修订 Revision",
        "任务状态 Status",
        "起始 From",
        "结束 To",
        "类型 Type",
        "代表作 Target",
        "OpenAlex ID",
        "检索状态 Scope",
        "页数 Pages",
        "已取 Retrieved",
        "来源总数 Total",
        "他引论文或材料 Title",
        "年份 Year",
        "作者 Authors",
        "DOI",
        "来源 Source",
        "记录 ID / SHA256",
        "分类 Class",
        "作者依据 Basis",
        "全文 PDF",
        "正文核验 Evidence",
        "核验说明 Notes",
        "核验时间 UTC",
    )

    def prefix(i, typ):
        s = j["scopes"][i]
        return (
            j["rev"],
            j["state"],
            j["start"],
            j["end"],
            typ,
            s["paper"]["title"],
            s["key"],
            s["status"],
            s["pages"],
            s["count"] if j["auto"] else "",
            s["total"],
        )

    for i in range(len(j["scopes"])):
        write(*prefix(i, "scope"), *([""] * 12))
    for r in rows:
        write(
            *prefix(r["scope"], "本轮未再命中 / historical" if history else "candidate"),
            r["title"],
            r["year"],
            r["names"],
            r["doi"],
            "Manual" if r["pdf"] == "manual" else "OpenAlex",
            r["source"],
            r["kind"],
            r["basis"],
            r["pdf"],
            r["evidence"],
            r["note"],
            time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(r["checked"])) if r["checked"] else "",
        )
    return out.getvalue().encode("utf-8-sig")
