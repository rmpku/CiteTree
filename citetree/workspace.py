"""Local job queue, report storage and publication discovery."""

import re
import base64
import csv
import io
import sqlite3
import hashlib
from citetree import discovery
from citetree import open_text
from citetree import public_search
from citetree import reporting
from citetree import insights
from citetree.inventory import identity_pairs, source_people, authors as indexed_authors
from contextlib import closing
from html.parser import HTMLParser
import json
import os
import threading
import time
import uuid
import unicodedata
from html import unescape
from urllib.error import HTTPError
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlencode, quote, unquote, urlsplit, parse_qs
from urllib.request import Request, urlopen


DEFAULT_MODEL = "gpt-6.3-astra"
DEFAULT_EFFORT = "medium"


def analysis_settings(data):
    provider = data.get("model", "Codex")
    name, effort = data.get("modelId", ""), data.get("effort", "")
    if provider == "Codex":
        if not name:
            name, effort = DEFAULT_MODEL, effort or DEFAULT_EFFORT
        elif "effort" not in data:
            effort = DEFAULT_EFFORT
    return dict(model=provider, modelId=name, effort=effort)


class ScholarPage(HTMLParser):
    """Extract public profile fields, ignoring links, scripts and markup."""

    def __init__(self):
        super().__init__()
        self.name = ""
        self.rows = []
        self.row = None
        self.field = None
        self.has_authors = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        if attrs.get("id") == "gsc_prf_in":
            self.field = ("name", tag)
        elif tag == "tr" and "gsc_a_tr" in classes:
            self.row = dict(title="", authors="", year="")
            self.has_authors = False
        elif self.row is not None:
            if "gsc_a_at" in classes:
                self.field = ("title", tag)
                query = urlsplit(attrs.get("href") or "").query
                self.row["scholarId"] = parse_qs(query).get("citation_for_view", [""])[0]
            elif "gs_gray" in classes and not self.has_authors:
                self.field = ("authors", tag)
                self.has_authors = True
            elif "gsc_a_ac" in classes or "gsc_a_c" in classes:
                self.row["citations"] = ""
                self.field = ("citations", tag)
            elif "gsc_a_y" in classes:
                self.field = ("year", tag)

    def handle_data(self, text):
        if self.field:
            key = self.field[0]
            if key == "name":
                self.name += text
            elif self.row is not None:
                self.row[key] += text

    def handle_endtag(self, tag):
        if self.field and self.field[1] == tag:
            self.field = None
        if tag == "tr" and self.row is not None:
            if self.row["title"].strip():
                row = {k: v.strip() for k, v in self.row.items()}
                if "citations" in row:
                    # Scholar leaves uncited cells blank and may mark counts with *.
                    digits = re.sub(r"\D", "", row["citations"])
                    row["citations"] = int(digits) if digits else (None if row["citations"] else 0)
                self.rows.append(row)
            self.row = None
            self.field = None


DOI_PATTERN = re.compile(r"10[.]\d{4,9}/\S{1,480}")


def _bibliographic_text(value):
    # Crossref titles sometimes contain inline formatting or JATS tags.
    return " ".join(unescape(re.sub(r"</?[a-zA-Z][^>]*>", "", value)).split())


def _title_key(title):
    # Keep meaningful symbols such as the plus signs in C++.
    text = unicodedata.normalize("NFKC", title).casefold()
    return re.sub(r"""[\s,:;!?。、“”‘’"'()\[\]{}‐‑–—-]+""", "", text).strip(".")


def _crossref_row(item):
    doi = (item.get("DOI") or "").strip().lower()
    titles = item.get("title") or []
    title = _bibliographic_text(titles[0]) if titles else ""
    if not title or not DOI_PATTERN.fullmatch(doi):
        return None
    authors = [
        a.get("name") or " ".join(filter(None, [a.get("given"), a.get("family")]))
        for a in item.get("author") or []
    ]
    dates = (item.get("published") or {}).get("date-parts") or []
    venues = item.get("container-title") or []
    return dict(
        title=title,
        doi=doi,
        authors=", ".join(filter(None, authors)),
        year=dates[0][0] if dates and dates[0] else "",
        venue=_bibliographic_text(venues[0]) if venues else "",
        citations=item.get("is-referenced-by-count"),
    )


def _paper_search(term):
    prefix = re.match(r"^(?:(?:https?://)?(?:dx\.)?doi\.org/|doi\s*[:：]\s*)", term, re.I)
    doi = term[prefix.end() :].strip() if prefix else term
    if prefix and prefix.group().endswith("/"):
        doi = unquote(doi.split("?")[0].split("#")[0])
    url = "https://api.crossref.org/works"
    if DOI_PATTERN.fullmatch(doi):
        try:
            with urlopen(
                Request(url + "/" + quote(doi), headers=discovery.HEADERS), timeout=18
            ) as response:
                row = _crossref_row(json.load(response)["message"])
        except HTTPError as err:
            if err.code != 404:
                raise
            row = None
        rows = [row] if row and row["doi"] == doi.lower() else []
        return dict(kind="doi", rows=rows, autoAdd=bool(rows))

    if prefix or re.match(r"^(?:https?://|10\.\d{4,9}/)", term, re.I):
        raise ValueError("doi")
    key = _title_key(term)
    if not key or len(term) > 1000 or not discovery.norm(term):
        raise ValueError("title")
    query = urlencode(
        {
            "query.title": term,
            "rows": 20,
            "select": "DOI,title,author,published,is-referenced-by-count,container-title",
        }
    )
    with urlopen(Request(url + "?" + query, headers=discovery.HEADERS), timeout=18) as response:
        items = json.load(response)["message"]["items"]
    matches, suggestions = {}, {}
    for item in items:
        row = _crossref_row(item)
        if not row:
            continue
        group = matches if _title_key(row["title"]) == key else suggestions
        group.setdefault(row["doi"], row)
    # Crossref returns related titles even for a verbatim query. Never select
    # the top relevance score in place of an unambiguous bibliographic match.
    return dict(
        kind="title",
        rows=list((matches or suggestions).values()),
        exact=bool(matches),
        autoAdd=len(matches) == 1,
    )


def search(data):
    term = data["term"].strip()
    headers = {"User-Agent": "CiteTree/1.0 (local research tool)"}
    if data["mode"] == "scholar":
        if not re.fullmatch(r"[a-zA-Z0-9_-]{4,40}", term):
            raise ValueError("profile")
        # A fresh profile URL uses Scholar's default most-cited-first order.
        query = urlencode(dict(user=term, hl="en", cstart=0, pagesize=20))
        url = "https://scholar.google.com/citations?" + query
        page = ScholarPage()
        if data.get("html"):
            page.feed(data["html"])
        else:
            with urlopen(Request(url, headers=headers), timeout=18) as response:
                page.feed(
                    response.read(5000000).decode(
                        response.headers.get_content_charset() or "utf-8",
                        errors="replace",
                    )
                )
        page.close()
        if not page.name.strip() and not page.rows:
            raise ValueError("profile")
        rows = {}
        for row in sorted(
            page.rows,
            key=lambda r: r.get("citations") if r.get("citations") is not None else -1,
            reverse=True,
        ):
            key = row.get("scholarId") or (row["title"], row["year"], row["authors"])
            rows.setdefault(key, row)
            if len(rows) == 20:
                break
        return dict(name=page.name.strip(), rows=list(rows.values()))
    if data["mode"] not in ("paper", "doi"):
        raise ValueError("mode")
    return _paper_search(term)


def summary(job):
    items = job["items"]
    return {
        **{k: v for k, v in job.items() if k != "items"},
        "done": len(items),
        "failed": sum("error" in i for i in items),
        "external": sum(i.get("relation") == "external" for i in items),
        "positive": sum(
            i.get("relation") == "external" and i.get("sentiment") == "positive" for i in items
        ),
    }


class Queue:
    def __init__(self, analyze, read_pdf=None, *, project=None, pool=None):
        self.project = project
        self.root = (
            project.data
            if project
            else (
                Path(
                    os.getenv("CITETREE_DATA")
                    or os.getenv("CITELENS_DATA")
                    or (
                        Path.home()
                        / (
                            ".citelens"
                            if (Path.home() / ".citelens" / "reports").exists()
                            else ".citetree"
                        )
                    )
                )
                / "reports"
            )
        )
        self.root.mkdir(exist_ok=True, parents=True, mode=0o700)
        self.pool = pool or ThreadPoolExecutor(max_workers=1)
        self.lock = threading.RLock()
        self.analyze = analyze
        self.read_pdf = read_pdf
        self.inventory = None
        self.active = {}
        self.held = {}
        self.refresh = set()
        self.index = {}
        for file in [] if project else self.root.glob("*.json"):
            job = json.loads(file.read_text(encoding="utf8"))
            if job["state"] in ("queued", "running"):
                job["state"] = "interrupted"
                tmp = file.with_suffix(".tmp")
                tmp.write_text(json.dumps(job), encoding="utf8")
                tmp.replace(file)
            self.index[job["id"]] = summary(job)

        with closing(self.db()) as db, db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS reports(id TEXT PRIMARY KEY, info TEXT);
                CREATE TABLE IF NOT EXISTS outcomes(report TEXT, scope INTEGER, source TEXT,
                    status TEXT, item TEXT, PRIMARY KEY(report,scope,source));
            """
            )
            if "first_rev" not in {r[1] for r in db.execute("PRAGMA table_info(outcomes)")}:
                db.execute("ALTER TABLE outcomes ADD COLUMN first_rev INTEGER NOT NULL DEFAULT 0")
            db.execute(
                """CREATE TABLE IF NOT EXISTS outcome_history(
                report TEXT,scope INTEGER,source TEXT,status TEXT,item TEXT,
                first_rev INTEGER,last_rev INTEGER,seq INTEGER,
                PRIMARY KEY(report,scope,source,first_rev))"""
            )
            for (raw,) in db.execute("SELECT info FROM reports").fetchall():
                job = json.loads(raw)
                if job["state"] in ("queued", "running"):
                    job.update(state="interrupted", phase="")
                    db.execute("UPDATE reports SET info=? WHERE id=?", (json.dumps(job), job["id"]))
                self.index[job["id"]] = job

    def db(self):
        return sqlite3.connect(self.root / "analysis.sqlite3", timeout=20)

    def store(self, job, results=()):
        """Persist only the changed rows and counters, never rewrite prior screenshots."""
        with self.lock, closing(self.db()) as db, db:
            db.executemany(
                "INSERT INTO outcomes VALUES(?,?,?,?,?,?)",
                ((*r, job.get("inventoryRev") or 0) for r in results),
            )
            db.execute("INSERT OR REPLACE INTO reports VALUES(?,?)", (job["id"], json.dumps(job)))
            self.index[job["id"]] = dict(job)

    def submit(self, data):
        papers = data["papers"]
        authors_only = data.get("authorsOnly") is True
        if not papers or any(
            not p["title"].strip()
            or (not authors_only and not data.get("auto") and not p.get("sources"))
            for p in papers
        ):
            raise ValueError("材料不完整 / Missing inputs")
        if data.get("auto") and not data.get("inventoryId"):
            raise ValueError("缺少他引清单 / Inventory required")
        job = dict(
            id=uuid.uuid4().hex,
            created=time.time(),
            state="queued",
            **(dict(model="", modelId="", effort="") if authors_only else analysis_settings(data)),
            authorsOnly=authors_only,
            authorOnline=bool(data.get("auto") and data.get("authorOnline", True)),
            fieldSearch=bool(
                data.get("auto") and data.get("authorOnline", True) and data.get("fieldSearch")
            ),
            inventoryId=data.get("inventoryId"),
            **reporting.settings(data),
            targets=[dict(title=p["title"], authors=p.get("authors", "")) for p in papers],
            target=" · ".join(p["title"] for p in papers),
            authors=" / ".join(p.get("authors", "") for p in papers),
            total=0,
            done=0,
            analyzed=0,
            unavailable=0,
            downloaded=0,
            reused=0,
            failed=0,
            external=0,
            positive=0,
            notices=[],
            exclude=bool(data.get("exclude", True)),
            en=bool(data.get("en")),
            phase="search",
            streamed=True,
        )
        with self.lock:
            self.schedule(job, papers)
        return {"id": job["id"]}

    def schedule(self, job, papers):
        job.update(state="queued", phase="search")
        self.store(job)
        stop = self.active[job["id"]] = threading.Event()
        # The inventory has its own executor. Wait for its committed snapshot, not another search.
        barrier = (
            self.inventory.pool.submit(self.snapshot, job["inventoryId"]) if job["inventoryId"] else None
        )
        self.pool.submit(self.run, job, papers, barrier, stop)

    def snapshot(self, key):
        with self.inventory.db() as db:
            return self.inventory.get(db, key)

    def using_inventory(self, key):
        with self.lock:
            return any(self.index[k]["inventoryId"] == key for k in self.active)

    def rescreen(self, data):
        from citetree import dimensions

        with self.lock:
            inv = self.snapshot(data["id"])
            if inv["rev"] != data.get("rev") or self.active or inv["state"] not in ("done", "partial"):
                raise ValueError("请刷新清单 / Refresh the inventory")
            online = bool(inv["auto"] and data.get("authorOnline") is True)
            options = dict(
                **dimensions.settings(data),
                authorOnline=online,
                fieldSearch=online and data.get("fieldSearch") is True,
            )
            old = next((j for j in self.index.values() if j.get("inventoryId") == inv["id"]), None)
            if not old:
                return self.submit(
                    dict(
                        options,
                        papers=[s["paper"] for s in inv["scopes"]],
                        auto=inv["auto"],
                        inventoryId=inv["id"],
                        authorsOnly=True,
                    )
                )
            job = dict(old, **options, state="running", phase="experts", inventoryRev=inv["rev"])
            stop = self.active[job["id"]] = threading.Event()
            self.store(job)
            self.pool.submit(self.only_screen, job, stop, old["state"])
            return dict(id=job["id"])

    def only_screen(self, job, stop, state):
        key = job["id"]
        try:
            self.project.screen(self, job, stop)
        finally:
            with self.lock:
                self.active.pop(key, None)
                current = self.snapshot(job["inventoryId"])
                if current["rev"] != job["inventoryRev"]:
                    job.update(self.index[key])
                    job["notices"].append("清单已变化，请重新筛查 / Inventory changed. Run screening again.")
                job.update(state=state, phase="")
                self.store(job)
                self.refresh_report(job["inventoryId"], synthesize=False)
                if key in self.refresh:
                    self.refresh.remove(key)
                    self.schedule(job, self.held.pop(key, []))

    def continue_inventory(self, key):
        with self.lock:
            for j in list(self.index.values()):
                if j.get("inventoryId") != key or not j.get("streamed") or j["state"] == "stopped":
                    continue
                if j["id"] in self.active:
                    self.refresh.add(j["id"])
                else:
                    self.schedule(dict(j), self.held.pop(j["id"], []))

    def invalidate_changed(self, job, snap):
        """Move superseded attempts to history. A year-only update never invokes a model."""
        key = job["id"]
        _, records = self.inventory.read({"id": snap["id"], "rev": snap["rev"]}, all_rows=True)
        changed = {(r["scope"], r["source"]): r for r in records}
        if not changed:
            return
        with self.lock, closing(self.db()) as db, db:
            previous = db.execute(
                "SELECT scope,source,status,first_rev FROM outcomes WHERE report=?", (key,)
            ).fetchall()
            for i, source, status, first in previous:
                r = changed.get((i, source))
                if not r:
                    continue
                invalidations = [r["identity_rev"]]
                if status in ("no_link", "unsupported", "unreadable"):
                    invalidations.append(r["links_rev"])
                    # A completed, explicit rescan may uncover files even if the index links are unchanged.
                    scan = snap["scopes"][i]
                    if (
                        self.project
                        and scan.get("published", 1) > 1
                        and scan.get("published") == scan.get("scan")
                        and snap["rev"] > first
                        and r["kind"] in ("external", "unknown")
                    ):
                        old = json.loads(
                            db.execute(
                                "SELECT item FROM outcomes WHERE report=? AND scope=? AND source=?",
                                (key, i, source),
                            ).fetchone()[0]
                        )
                        if old.get("searchRound", 1) < scan["published"]:
                            invalidations.append(snap["rev"])
                until = min((v for v in invalidations if v > first), default=0)
                if not until:
                    continue
                args = (key, i, source)
                if status in ("ok", "failed"):
                    raw = db.execute(
                        "SELECT item FROM outcomes WHERE report=? AND scope=? AND source=?", args
                    ).fetchone()[0]
                    item = json.loads(raw)
                    if item.get("url") and not item.get("textSource"):
                        job["downloaded"] = max(0, job["downloaded"] - 1)
                    if "reused" in job and item.get("pdfOrigin") in ("local", "project", "archive"):
                        job["reused"] = max(0, job["reused"] - 1)
                db.execute(
                    """INSERT INTO outcome_history SELECT report,scope,source,status,item,first_rev,?,rowid
                              FROM outcomes WHERE report=? AND scope=? AND source=?""",
                    (until - 1, *args),
                )
                db.execute("DELETE FROM outcomes WHERE report=? AND scope=? AND source=?", args)
                job["done"] -= 1
                counter = {"ok": "analyzed", "failed": "failed"}.get(status, "unavailable")
                job[counter] -= 1
            if not job["unavailable"]:
                job.pop("reading", None)
            db.execute("UPDATE reports SET info=? WHERE id=?", (json.dumps(job), key))
            self.index[key] = dict(job)

    def saved_checks(self, key):
        with closing(self.db()) as db:
            rows = db.execute(
                "SELECT scope,source,item FROM outcomes WHERE report=? AND status='ok'", (key,)
            )
            return {(i, source): self.check_fields(json.loads(item)) for i, source, item in rows}

    @staticmethod
    def check_fields(item):
        return {
            k: item.get(k)
            for k in (
                "relation",
                "page",
                "reason",
                "quote",
                "authorEvidence",
                "quoteTarget",
                "quoteLocation",
            )
        }

    def run(self, job, papers, barrier, stop):
        key = job["id"]
        en = job["en"]
        pending = []
        checks = {}

        def flush():
            self.store(job, pending)
            pending.clear()

        def reconcile():
            if checks and job.get("inventoryId"):
                try:
                    if self.inventory.reconcile(job["inventoryId"], checks):
                        checks.clear()
                except Exception as exc:
                    if self.project:
                        self.project.warning = True
                        self.project.log("清单回写失败", reason=type(exc).__name__)
            snap = reporting.snapshot(self, job)
            reporting.sync_counts(self, job, snap)
            self.store(job)
            return snap

        def publish():
            with self.lock:
                snap = reconcile()
                if not self.project:
                    return
                try:
                    self.project.report(self, job, snap=snap)
                except Exception as exc:
                    self.project.warning = True
                    self.project.log("报告文件生成失败", reason=type(exc).__name__)

        def record(i, source, status, item):
            pending.append((key, i, source, status, json.dumps(item, ensure_ascii=False)))
            job["done"] += 1
            if status == "ok":
                job["analyzed"] += 1
                if job.get("inventoryId"):
                    checks[i, source] = self.check_fields(item)
                if item.get("runtime"):
                    job["runtime"] = item["runtime"]
                if not job.get("inventoryId") and item.get("relation") == "external":
                    job["external"] += 1
                    job["positive"] += int(item.get("sentiment") == "positive")
            elif status == "failed":
                job["failed"] += 1
            else:
                job["unavailable"] += 1
            if self.project and status == "ok":
                try:
                    self.project.evidence(i, source, item)
                    if item.get("runtime"):
                        self.project.record_runtime(job, i, source)
                except (OSError, ValueError):
                    self.project.warning = True
                    self.project.log("证据文件保存失败", scope=i, source=source)
            if len(pending) >= 200 or status in ("ok", "failed"):
                flush()
                # Replace a previous empty report as soon as evidence is available.
                if status == "ok" and (job["analyzed"] == 1 or job["analyzed"] % 10 == 0):
                    publish()

        try:
            job["state"] = "running"
            flush()
            if barrier:
                while not barrier.done():
                    if stop.wait(0.2):
                        job["state"] = "stopped"
                        return
                snap = barrier.result()
                job.update(
                    inventoryRev=snap["rev"],
                    total=snap["external"] + snap["unknown"],
                    incomplete=snap["state"] != "done",
                )
                rows = self.inventory.analysis_rows(snap)
                scopes = snap["scopes"]
                if snap["state"] == "paused":
                    job["state"] = "paused"
                    if stop.is_set():
                        job["state"] = "stopped"
                    else:
                        self.held[key] = papers
                    return
            else:
                scopes = [dict(paper=p) for p in papers]
                rows = [
                    dict(
                        scope=i, source=str(k), title=src["name"], pdf="manual", year=src.get("year", "")
                    )
                    for i, p in enumerate(papers)
                    for k, src in enumerate(p["sources"])
                ]
                job["total"] = len(rows)
            manual = {}
            for i, p in enumerate(papers):
                for k, src in enumerate(p.get("sources", [])):
                    digest = (
                        hashlib.sha256(base64.b64decode(src["data"])).hexdigest() if barrier else str(k)
                    )
                    manual[i, digest] = src
            if barrier and job["done"]:
                self.invalidate_changed(job, snap)
            with closing(self.db()) as db:
                seen = set(db.execute("SELECT scope,source FROM outcomes WHERE report=?", (key,)))
            if seen and barrier:
                checks.update(self.saved_checks(key))
                # Retain the original outcomes if a later review changed eligibility.
                job["total"] = len(seen) + sum(
                    (r["scope"], r["source"]) not in seen for r in self.inventory.analysis_rows(snap)
                )
            if self.project and barrier and not stop.is_set():
                job["phase"] = "experts"
                flush()
                self.project.screen(self, job, stop)
            if job.get("authorsOnly"):
                job.update(state="stopped" if stop.is_set() else "done", total=0)
                return
            job["phase"] = "fetch"
            flush()
            work = (
                open_text.batches(rows, seen, stop)
                if self.project and barrier
                else ((r, None) for r in rows)
            )
            finder = public_search.Finder(stop)
            for row, batch in work:
                if stop.is_set():
                    break
                i, source = row["scope"], row["source"]
                if (i, source) in seen:
                    continue
                scope = scopes[i]
                paper = scope["paper"]
                authors = paper.get("authors", "")
                names = scope.get("people", {}).get("names", [])
                if names and all(names) and len(names) >= len(authors.split(",")):
                    authors = ", ".join(names)
                    if not scope["people"]["complete"]:
                        authors += ", …"
                info = dict(name=row["title"], target=paper["title"], year=row["year"], source=source)
                payload = dict(target=paper["title"], authors=authors, en=en, model=job["model"])
                payload.update(modelId=job.get("modelId", ""), effort=job.get("effort", ""))
                if (
                    barrier
                    and row["pdf"] != "manual"
                    and row["basis"]
                    in ("name_match", "context_match", "incomplete", "conflict", "names")
                ):
                    target, other = scope["people"], source_people(scope, source, row["people"])
                    payload["identity"] = dict(
                        target=target, source=other, ambiguous=identity_pairs(target, other)
                    )
                    if payload["identity"]["ambiguous"]:
                        info["authorPairs"] = payload["identity"]["ambiguous"]
                doc = None
                if row["pdf"] == "manual":
                    src = manual.get((i, source))
                    if not src:
                        record(i, source, "missing_material", info)
                        continue
                    payload.update(data=src["data"], name=src["name"])
                else:
                    urls = json.loads(row["urls"] or "[]")
                    job.update(phase="fetch", candidate=f'{job["done"]+1} / {job["total"]}')
                    flush()
                    errors = []
                    info["searchRound"] = scope.get("published", 1)
                    reader = public_search.verified_reader(self.read_pdf, row)
                    found = (
                        self.project.pdf(source, urls, reader, errors, doi=row["doi"], receipt=info)
                        if self.project
                        else discovery.read_open_pdf(urls, reader, errors=errors)
                    )
                    if not found and self.project and not stop.is_set():
                        job["phase"] = "publicSearch"
                        flush()
                        try:
                            found = finder.find(self.project, row, self.read_pdf, info, errors)
                        except Exception as exc:
                            errors.append("Public search · " + type(exc).__name__)
                    text = None
                    if not found and self.project:
                        text = open_text.retrieve(row["doi"], row["title"], errors, stop, batch)
                    if not found and stop.is_set():
                        break
                    if text:
                        receipt, article = text
                        info.update(title=row["title"], **receipt)
                        byline = source_people(scope, source, row["people"])
                        payload.update(
                            name=row["title"] + ".txt",
                            article=article,
                            indexedByline=dict(
                                title=row["title"],
                                names=byline.get("names", []),
                                complete=byline.get("complete", False),
                            ),
                        )
                    elif not found:
                        if errors:
                            info["error"] = " / ".join(dict.fromkeys(errors))
                        if not urls:
                            record(i, source, "no_link" if row["pdf"] == "none" else "unsupported", info)
                            continue
                        record(i, source, "unreadable", info)
                        continue
                    else:
                        url, (doc, pages) = found
                        info.update(title=row["title"], url=url, pdfSource=public_search.source_tag(url))
                        payload.update(name=row["title"] + ".pdf", pdf=(doc, pages))
                try:
                    if stop.is_set():
                        break
                    if row["pdf"] != "manual" and not info.get("textSource"):
                        job["downloaded"] += 1
                        if "reused" in job and info.get("pdfOrigin") in ("local", "project", "archive"):
                            job["reused"] += 1
                    job["phase"] = "analyze"
                    flush()
                    result = self.analyze(payload)
                    for field in (
                        "url",
                        "textSource",
                        "textSha256",
                        "extraExcerpts",
                        "pdfSource",
                        "publicSearch",
                        "searchRound",
                    ):
                        result.pop(field, None)
                except Exception as exc:
                    info["error"] = str(exc) if type(exc) == ValueError else type(exc).__name__
                    record(i, source, "failed", info)
                else:
                    record(i, source, "ok", dict(result, **info))
                finally:
                    if doc is not None:
                        doc.close()
            if job.get("inventoryId"):
                flush()
                reconcile()
            if self.project and (job["inventoryId"] or job["external"]) and not stop.is_set():
                job["phase"] = "insights"
                flush()
                self.project.prepare_reports(self, job, stop)
            if self.project and job["unavailable"] and not stop.is_set():
                job["phase"] = "reading"
                flush()
                self.project.reading_list(self, job, fetch=False, stop=stop)
            job["state"] = "stopped" if stop.is_set() else ("done" if job["done"] else "empty")
        except Exception as exc:
            job["state"] = "interrupted"
            job["notices"].append(type(exc).__name__)
        finally:
            with self.lock:
                job["phase"] = ""
                flush()
            publish()
            with self.lock:
                self.active.pop(key, None)
                if key in self.refresh:
                    self.refresh.remove(key)
                    if not stop.is_set():
                        self.schedule(job, self.held.pop(key, []))

    def access(self, route, data):
        with self.lock:
            if route == "/tasks":
                return sorted(self.index.values(), key=lambda j: -j["created"])
            key = data["id"]
            item = self.index[key]
            file = self.root / (key + ".json")
            if route == "/start-text":
                if (
                    not self.project
                    or key in self.active
                    or not item.get("authorsOnly")
                    or item["state"] != "done"
                ):
                    raise ValueError("Refresh task status")
                inv = self.snapshot(item["inventoryId"])
                if not inv.get("auto") or inv["rev"] != data.get("rev") or inv["state"] != "done":
                    raise ValueError("Refresh inventory")
                settings = analysis_settings(data)
                job = dict(item, authorsOnly=False, **settings)
                self.project.change_model(job, dict(settings, fullText=True))
                self.schedule(job, [])
                return {}
            if route == "/resume-analysis":
                if (
                    not self.project
                    or key in self.active
                    or item["state"] not in ("stopped", "interrupted")
                ):
                    raise ValueError("任务状态已变化 / Refresh task status")
                settings = analysis_settings(data if "model" in data else item)
                job = dict(item, **settings)
                if any(item.get(k) != v for k, v in settings.items()):
                    self.project.change_model(job, settings)
                self.schedule(job, self.held.pop(key, []))
                return {}
            if route == "/stop-analysis":
                if key in self.active:
                    self.active[key].set()
                return {}
            if route == "/remove":
                if key in self.active:
                    raise ValueError("Task is active")
                if item.get("streamed"):
                    with closing(self.db()) as db, db:
                        db.execute("DELETE FROM outcomes WHERE report=?", (key,))
                        db.execute("DELETE FROM outcome_history WHERE report=?", (key,))
                        db.execute("DELETE FROM reports WHERE id=?", (key,))
                    self.held.pop(key, None)
                else:
                    file.unlink()
                del self.index[key]
                return {}
            if route == "/report" and data.get("screen"):
                item = dict(item, screenHistory=data["screen"])
            if route == "/overview":
                if not item.get("streamed"):
                    return {}
                return reporting.view(self, item, data.get("view"), data.get("en", False), preview=True)
            if not item.get("streamed"):
                return json.loads(file.read_text(encoding="utf8"))
            return reporting.view(
                self,
                item,
                data.get("view"),
                data.get("en", item.get("en")),
                images=True,
                rev=data.get("rev"),
            )

    def attach_excerpts(self, result):
        """Only load quotes for the visible page, never send the underlying PDFs."""
        with self.lock, closing(self.db()) as db:
            for job in self.index.values():
                if job.get("inventoryId") != result["job"]["id"] or not job.get("streamed"):
                    continue
                for row in result["rows"]:
                    ref = (job["id"], row["scope"], row["source"])
                    found = db.execute(
                        """SELECT item FROM outcomes WHERE report=? AND scope=? AND source=?
                                        AND status='ok' AND first_rev>=?""",
                        (*ref, row["identity_rev"]),
                    ).fetchone()
                    if not found:
                        continue
                    item = json.loads(found[0])
                    reporting.effective(item, row)
                    if item.get("quote"):
                        if row.get("quoteKey") != item["excerptKey"]:
                            row["quoteDecision"] = None
                        row["excerpt"] = {
                            k: item.get(k)
                            for k in (
                                "excerptKey",
                                "displayQuote",
                                "textSource",
                                "quoteParts",
                                "page",
                                "quoteLocation",
                                "attribution",
                            )
                        }

    def refresh_report(self, inventory_id, synthesize=True):
        """Withdraw stale conclusions before scheduling any additional model work."""
        with self.lock:
            for item in list(self.index.values()):
                key = item["id"]
                if item.get("inventoryId") != inventory_id or not item.get("streamed"):
                    continue
                job = dict(item)
                snap = reporting.snapshot(self, job)
                reporting.sync_counts(self, job, snap)
                self.store(job)
                if not self.project:
                    continue
                try:
                    if key not in self.active:
                        self.project.reading_list(self, job, fetch=False)
                        self.store(job)
                    self.project.report(self, job, snap=snap)
                    if (
                        key not in self.active
                        and synthesize
                        and job["external"] >= 2
                        and getattr(self, "synthesize", None)
                        and job["state"] == "done"
                    ):
                        self.pool.submit(self.refresh_findings, key, job["inventoryRev"])
                except Exception as exc:
                    self.project.warning = True
                    self.project.log("报告文件更新失败", reason=type(exc).__name__)

    def refresh_findings(self, key, rev):
        with self.lock:
            job = dict(self.index.get(key, {}))
            if key in self.active or job.get("inventoryRev") != rev or not self.project.folder.exists():
                return
            stop = self.active[key] = threading.Event()
        try:
            self.project.prepare_reports(self, job, stop, profiles=False)
        finally:
            with self.lock:
                self.active.pop(key, None)
                current = self.index[key]
                if key in self.refresh:
                    self.refresh.remove(key)
                    self.schedule(dict(current), self.held.pop(key, []))
                elif current["inventoryRev"] != rev and not stop.is_set():
                    self.refresh_report(current["inventoryId"])
                elif current["inventoryRev"] == rev:
                    self.store(job)
                    try:
                        self.project.report(self, job)
                    except Exception as exc:
                        self.project.warning = True
                        self.project.log("报告文件更新失败", reason=type(exc).__name__)

    def report_appendix(
        self, job, en=False, scope_filter=None, records=None, *, snap=None, preview=False
    ):
        snap = snap or reporting.snapshot(self, job)
        if snap is None:
            return None
        j, mapping = snap
        rows = [r for (i, _), r in mapping.items() if scope_filter is None or i == scope_filter]
        with closing(self.db()) as db:
            status = {
                (i, source): state
                for i, source, state in db.execute(
                    f"SELECT scope,source,status FROM {reporting.outcomes_at(j['rev'])} WHERE report=?",
                    (job["id"],),
                )
            }

            media = {
                (i, k): (text, has_pdf, error)
                for i, k, text, has_pdf, error in db.execute(
                    f"SELECT scope,source,json_extract(item,'$.textSource'),json_extract(item,'$.pdfSha256') IS NOT NULL,json_extract(item,'$.error') FROM {reporting.outcomes_at(j['rev'])} WHERE report=?",
                    (job["id"],),
                )
            }

        def tr(zh, english):
            return english if en else zh

        kinds = dict(
            external=tr("他引", "External"),
            self=tr("自引", "Self"),
            unknown=tr("待核", "Pending"),
            excluded=tr("已排除", "Excluded"),
        )
        states = dict(
            ok=tr("已分析", "Analyzed"),
            failed=tr("分析失败", "Analysis failed"),
            no_link=tr("无 PDF 链接", "No PDF link"),
            unsupported=tr("无可用开放链接", "No supported link"),
            unreadable=tr("下载或解析失败", "Retrieval or parsing failed"),
            missing_material=tr("需补充材料", "Material needed"),
        )
        basis = dict(
            orcids="ORCID",
            ids="OpenAlex ID",
            openalex_names=tr("OpenAlex ID 与姓名", "OpenAlex ID and names"),
            names=tr("完整姓名", "Full names"),
            review=tr("人工核验", "Human review"),
            review_conflict=tr("书目变更待复核", "Metadata changed, review needed"),
            model=tr("模型核对作者", "Model author check"),
            name_match=tr("疑似同名", "Possible namesake"),
            context_match=tr("姓名与机构或合作者重合", "Overlapping names and affiliations or coauthors"),
            conflict=tr("身份依据冲突", "Conflicting IDs"),
            incomplete=tr("作者信息不足", "Incomplete author data"),
            unverified=tr("材料待核", "Unverified material"),
        )
        if scope_filter is not None:
            j = dict(
                j, count=len(rows), **{kind: sum(r["kind"] == kind for r in rows) for kind in kinds}
            )
        summary = [f"v{j['rev']}", tr("候选", "Candidates") + " " + str(j["count"])]
        summary.extend(f"{label} {j.get(kind,0)}" for kind, label in kinds.items())
        if j["state"] != "done":
            summary.append(tr("检索尚未完成", "Retrieval incomplete"))
        entries = []
        cached = {}
        if self.project:
            cached = insights.load(self.project.data / "补阅元数据" / "analysis_works.json")
        for n, r in enumerate(rows, 1):
            scope, source, kind = r["scope"], r["source"], r["kind"]
            fallback = (
                tr("已跳过", "Skipped") if kind in ("self", "excluded") else tr("未处理", "Not processed")
            )
            process = states.get(status.get((scope, source)), fallback)
            people = source_people(j["scopes"][scope], source, r["people"] or "{}")
            # Older projects store the same-version OpenAlex work separately.
            work = cached.get(source)
            if (
                work
                and work.get("id", "").rsplit("/", 1)[-1] == source
                and (not r["doi"] or work.get("doi") == r["doi"])
            ):
                fresh = indexed_authors(work)
                if (
                    fresh["names"] == people.get("names")
                    and fresh["ids"] == people.get("ids")
                    and not any(
                        a and b and a != b for a, b in zip(people.get("orcids", []), fresh["orcids"])
                    )
                ):
                    if (
                        "institutionIds" not in people
                        or not people["institutionIds"]
                        and not people.get("institutions")
                    ):
                        people.update(
                            institutions=fresh["institutions"], institutionIds=fresh["institutionIds"]
                        )
                    people.setdefault("outlet", discovery.outlet(work))
                    people.setdefault("topics", fresh.get("topics", []))
                    people.setdefault("institutionMeta", fresh.get("institutionMeta", {}))
            if records is not None:
                records[scope, source] = dict(
                    people=people,
                    kind=kind,
                    status=status.get((scope, source)),
                    year=r["year"],
                    textSource=media.get((scope, source), ("", False))[0],
                    accessDenied=any(
                        code in str(media.get((scope, source), ("", False, ""))[2])
                        for code in ("HTTP 401", "HTTP 403", "HTTP 451")
                    ),
                    hasPDF=media.get((scope, source), ("", False))[1],
                    doi=r["doi"],
                    title=r["title"],
                )
            if preview:
                continue
            detail = [
                kinds[kind],
                process,
                basis.get(r["basis"], r["basis"]),
                insights.publication(people, r["year"], en),
                r["names"],
                r["doi"] or source,
            ]
            if len(j["scopes"]) > 1:
                detail.append(tr("代表作 ", "Target ") + j["scopes"][scope]["paper"]["title"])
            if r["basis"] in ("review", "review_conflict"):
                detail.append(r["note"])
            entries.append(
                dict(title=f"{n}. {r['title']}", detail=" · ".join(str(v) for v in detail if v))
            )
        return dict(title=tr("他引清单", "Citation inventory"), summary=" · ".join(summary), entries=entries)

    def status_csv(self, key):
        with closing(self.db()) as db:
            out = io.StringIO()
            writer = csv.writer(out)
            writer.writerow(
                [
                    "代表作",
                    "他引论文或材料",
                    "来源 ID",
                    "处理状态",
                    "原因",
                    "全文 URL",
                    "返回模型",
                    "返回推理强度",
                    "PDF 获取方式",
                    "PDF SHA-256",
                    "全文格式",
                    "网页正文 SHA-256",
                    "下载来源",
                    "公开检索明细",
                ]
            )
            labels = dict(
                ok="已分析",
                failed="分析失败",
                no_link="无 PDF 链接",
                unsupported="无受支持的开放 PDF",
                unreadable="下载或解析失败",
                missing_material="需重新提供材料",
            )
            for status, raw in db.execute(
                "SELECT status,item FROM outcomes WHERE report=? ORDER BY rowid", (key,)
            ):
                r = json.loads(raw)
                values = [
                    r["target"],
                    r["name"],
                    r["source"],
                    labels[status],
                    r.get("error", ""),
                    r.get("url", ""),
                    (r.get("runtime") or {}).get("modelId") or "",
                    (r.get("runtime") or {}).get("effort") or "",
                    {"local": "本项目复用", "project": "项目库复用", "archive": "归档复用", "download": "新下载"}.get(
                        r.get("pdfOrigin"), ""
                    ),
                    r.get("pdfSha256", ""),
                    r.get("textSource") or ("PDF" if r.get("url") else ""),
                    r.get("textSha256", ""),
                    r.get("pdfSource") or (public_search.source_tag(r["url"]) if r.get("url") else ""),
                    public_search.trace_label(r.get("publicSearch", {})),
                ]
                writer.writerow(
                    ["'" + v if v.lstrip().startswith(("=", "+", "-", "@")) else v for v in values]
                )
            return out.getvalue().encode("utf-8-sig")
