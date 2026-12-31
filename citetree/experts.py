"""Field libraries are candidate indexes. Only published credentials support identity claims."""
from collections import defaultdict, Counter
from contextlib import closing
from datetime import datetime
from html import escape, unescape
from pathlib import Path
import json
import hashlib
import os
import re
import sqlite3
import time
from urllib.request import build_opener, Request, HTTPRedirectHandler

from citetree import dimensions, fields as topics
from citetree import knowledge
from citetree import discovery
from citetree.inventory import source_people

OPTICA = (
    "https://www.optica.org/get_involved/awards_and_honors/fellow_members/elected_fellows/{}_fellows/"
)
# Anchors are checked again on official sites. Never navigate to index/user supplied URLs.
ANCHORS = {
    "A5090605103": (
        "Jiubin Tan",
        "Harbin Institute of Technology",
        "中国工程院院士 · 2017",
        "https://en.cae.cn/cae/html/main/colys/11224492.html",
        "0000-0002-0941-7932",
        ["谭久彬", "哈尔滨工业大学", "2017年当选中国工程院院士"],
    ),
    "A5079282997": (
        "Cuifang Kuang",
        "Zhejiang University",
        "Professor",
        "https://person.zju.edu.cn/en/cfkuang",
        "0000-0002-7650-0349",
        ["Cuifang Kuang", "Professor", "Zhejiang University"],
    ),
    "A5076662290": (
        "Fucai Zhang",
        "Southern University of Science and Technology",
        "Professor",
        "https://www.sustech.edu.cn/en/faculties/zhangfucai.html",
        "0000-0002-7531-8828",
        ["Fucai Zhang", "Professor", "SUSTech"],
    ),
}
ALIASES = {"A5100331746": ("Xü Liu", "Xu Liu", "0000-0003-3982-3197")}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError("Unexpected registry redirect")


def official(url, accept="text/html"):
    with build_opener(NoRedirect()).open(
        Request(url, headers=dict(discovery.HEADERS, Accept=accept)), timeout=8
    ) as r:
        raw = r.read(4000001)
    if len(raw) > 4000000:
        raise ValueError("Oversize directory")
    return raw.decode("utf-8")


def plain(raw):
    return " ".join(unescape(re.sub(r"<[^>]+>", " ", raw)).split())


def roster(year):
    url = OPTICA.format(year)
    raw = official(url)
    if f"{year} Fellows" not in plain(raw):
        raise ValueError("Wrong year")
    pairs = re.findall(
        r'<p[^>]*class="[^"]*name-Fellow[^"]*"[^>]*>(.*?)</p>\s*<p[^>]*class="[^"]*affiliation-Fellow[^"]*"[^>]*>(.*?)</p>',
        raw,
        re.I | re.S,
    )
    entries = [
        [plain(n), plain(a).split(",")[0].strip(), f"Optica Fellow · {year}", url]
        for n, a in pairs
        if plain(n) and plain(a)
    ]
    if not entries:
        raise ValueError("No roster")
    return entries


def anchor(aid):
    entry = ANCHORS[aid]
    raw = official(entry[3])
    txt = plain(re.sub(r"<(script|style)\b.*?</\1>", " ", raw, flags=re.I | re.S)).casefold()
    if not all(token.casefold() in txt for token in entry[5]):
        raise ValueError("Credential not found")
    if entry[2] == "Professor" and not re.search(r"(?<!associate )(?<!assistant )\bprofessor\b", txt):
        raise ValueError("Ambiguous rank")
    return [entry[:4]]


def library(project):
    root = project.folder.parent
    path = (
        root.parent / "专家索引.sqlite3"
        if root.name == "分析项目"
        else project.folder / ".citetree-experts.sqlite3"
    )
    db = sqlite3.connect(path, timeout=5)
    db.execute("CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, ts INTEGER, value TEXT)")
    db.execute(
        "CREATE TABLE IF NOT EXISTS fields (field TEXT, aid TEXT, topic TEXT, PRIMARY KEY(field,aid,topic))"
    )
    return db


def get(db, key):
    row = db.execute(
        "SELECT value FROM cache WHERE key=? AND ts>?", (key, int(time.time()) - 30 * 86400)
    ).fetchone()
    return json.loads(row[0]) if row else None


def put(db, key, value):
    db.execute(
        "INSERT OR REPLACE INTO cache VALUES(?,?,?)",
        (key, int(time.time()), json.dumps(value, ensure_ascii=False)),
    )


def profile_digest(ids, profiles):
    return hashlib.sha256(
        json.dumps({a: profiles.get(a) for a in ids}, sort_keys=True).encode()
    ).hexdigest()


def fresh(value):
    ts = value.get("fetchedAt")
    return type(ts) is int and 0 <= time.time() - ts < 30 * 86400


def reuse(project, ids, profiles, *, save=False):
    if not ids or not isinstance(getattr(project, "folder", None), Path):
        return
    try:
        with closing(library(project)) as db, db:
            for aid in ids:
                key = "author-v2:" + aid
                if save:
                    if (
                        aid in profiles
                        and not profiles[aid].get("publicVersion")
                        and fresh(profiles[aid])
                        and (get(db, key) or {}).get("fetchedAt", -1) < profiles[aid]["fetchedAt"]
                    ):
                        put(db, key, profiles[aid])
                else:
                    value = get(db, key)
                    if value and fresh(value):
                        profiles[aid] = value
    except (sqlite3.Error, ValueError):
        project.log("共享作者缓存不可用")


def file(folder, job):
    key = str(job.get("id", ""))
    if not re.fullmatch("[a-zA-Z0-9_-]+", key):
        raise ValueError("Invalid report ID")
    return folder / ("专家筛查-" + key + "-r" + str(int(job.get("inventoryRev") or 0)) + ".json")


def history(folder, job):
    path = file(folder, job)
    return sorted(
        [
            p.stem[-64:]
            for p in (path.parent / "筛查历史").glob(path.stem + "-*.json")
            if re.fullmatch(r"[0-9a-f]{64}", p.stem[len(path.stem) + 1 :])
        ],
        key=lambda x: (path.parent / "筛查历史" / (path.stem + "-" + x + ".json")).stat().st_mtime,
        reverse=True,
    )


def snapshot(folder, job):
    """After a manual review, reapply the last available roster to current bylines only."""
    path = file(folder, job)
    if selected := job.get("screenHistory"):
        if not re.fullmatch(r"[0-9a-f]{64}", selected):
            raise ValueError("Invalid screening revision")
        path = path.parent / "筛查历史" / (path.stem + "-" + selected + ".json")
        content = path.read_bytes()
        if hashlib.sha256(content).hexdigest() != selected:
            raise ValueError("Invalid screening history")
        return json.loads(content)
    if not path.exists():
        prefix = "专家筛查-" + job["id"] + "-r"
        candidates = [
            (int(x.stem[len(prefix) :]), x)
            for x in folder.glob(prefix + "*.json")
            if x.stem[len(prefix) :].isdigit()
        ]
        path = max(
            (pair for pair in candidates if pair[0] <= int(job.get("inventoryRev") or 0)),
            default=(0, path),
        )[1]
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def records(snap):
    header, mapping = snap
    return {
        key: dict(
            people=source_people(header["scopes"][key[0]], key[1], r["people"]),
            doi=r["doi"] if "doi" in r.keys() else "",
            kind=r["kind"],
            title=r["title"],
        )
        for key, r in mapping.items()
        if r["kind"] in ("external", "unknown")
    }


def indexed(people):
    """Pair each name only with the institution ID at the same byline position."""
    names = people.get("institutions") or []
    ids = people.get("institutionIds") or []
    affiliations = []
    for i in range(len(people.get("names", []))):
        pairs = zip(names[i], ids[i]) if i < len(names) and i < len(ids) else ()
        affiliations.append(
            [
                name.strip()
                for name, key in pairs
                if name and re.fullmatch(r"(?:https://openalex.org/)?I[0-9]+", key or "")
            ]
        )
    return dict(people, institutions=affiliations)


def authors(rows):
    from citetree.priority import author_id

    people = defaultdict(list)
    missing = 0
    for (_, source), row in rows.items():
        p = indexed(row["people"])
        for i, name in enumerate(p.get("names", [])):

            def at(key, default):
                values = p.get(key) or []
                return values[i] if i < len(values) else default

            aid = author_id(at("ids", ""))
            if not aid:
                missing += 1
                continue
            people[aid].append(
                dict(
                    name=name,
                    orgs=at("institutions", []),
                    orcid=at("orcids", ""),
                    source=source,
                    topics=p.get("topics", []),
                )
            )
    return people, missing


def compatible(aid, entry, profile):
    from citetree.priority import author_id

    return bool(
        profile
        and author_id(profile.get("id")) == aid
        and entry["name"]
        and (
            discovery.norm(profile.get("display_name")) == discovery.norm(entry["name"])
            or (
                knowledge.orcid(entry["orcid"])
                and knowledge.orcid(entry["orcid"]) == knowledge.orcid(profile.get("orcid"))
            )
        )
        and not (knowledge.disagree(entry["orcid"], profile.get("orcid")))
    )


def employment(oid):
    """Only organization-issued positions, not personal claims or form imports."""
    raw = official(f"https://pub.orcid.org/v3.0/{oid}/employments", "application/json")
    data = json.loads(raw)
    if data.get("path") != "/" + oid + "/employments":
        raise ValueError("ORCID mismatch")
    result = []
    for group in data.get("affiliation-group", []):
        for row in group.get("summaries", []):
            item = row.get("employment-summary") or {}
            source = item.get("source") or {}
            org = (item.get("organization") or {}).get("name")
            issuer = (source.get("source-name") or {}).get("value")
            role = (item.get("role-title") or "").strip()
            if (
                not org
                or not source.get("source-client-id")
                or source.get("source-orcid")
                or item.get("end-date")
            ):
                continue
            if discovery.norm(org) != discovery.norm(issuer) or role.casefold() not in {
                "professor",
                "full professor",
                "distinguished professor",
                "教授",
                "特聘教授",
            }:
                continue
            result.append([org, role])
    return result


def public_selection(project, people):
    with closing(library(project)) as db:
        return knowledge.select(db, people)


def prepare(
    project, job, rows, profiles, write_file, stop, selection=None, directions=None, batches=None
):
    people, missing = authors(rows)
    fields = sorted(
        set(
            dimensions.normalize(x)
            for x in re.split(r"[,，;；、\n]", ",".join(job.get(k, "") for k in dimensions.DEFAULTS))
            if x.strip()
        )
    )
    terms = list(dict.fromkeys(dimensions.terms(",".join(fields))))
    optics = "Optical Engineering" in terms or any(
        dimensions.matches("光学工程", [r["title"], *r["people"].get("topics", [])]) for r in rows.values()
    )
    if selection is None:
        selection = public_selection(project, people)
    public = knowledge.audit(selection, people, profiles, fields)
    blocked = public["conflicts"]
    facts = knowledge.resolved(public)
    covered = {aid for aid, items in facts.items() if any(r["kind"] == "credential" for r in items)}
    requests = {
        aid: lambda a=aid: anchor(a)
        for aid in people
        if aid in ANCHORS and aid not in covered and aid not in blocked
    }
    if (optics or set(people) & ALIASES.keys()) and people.keys() - covered:
        for year in (2017, 2023, 2024, 2025, 2026):
            requests[str(year)] = lambda y=year: roster(y)
    verified, checks = {}, {}
    orcid_lookup = defaultdict(set)
    use_orcid = os.getenv("CITETREE_ORCID") == "1"
    if use_orcid:
        for aid, items in people.items():
            if aid in covered or aid in blocked:
                continue
            p = profiles.get(aid, {})
            oid = knowledge.orcid(p.get("orcid"))
            if not re.fullmatch(r"\d{4}-\d{4}-\d{4}-\d{3}[\dX]", oid):
                continue
            if not all(compatible(aid, e, p) for e in items) or not any(
                knowledge.orcid(e["orcid"]) == oid for e in items
            ):
                continue
            orcid_lookup[oid].add(aid)
            requests["orcid:" + oid] = lambda o=oid: employment(o)
    if not job.get("authorOnline", True):
        requests.clear()
    if directions is None:
        directions = topics.discover(dict(job, fieldSearch=False), stop, [])
    topics.link(directions, rows, people, blocked, profiles)
    if stop.is_set():
        return
    with closing(library(project)) as db:
        # Full-name/affiliation collisions stay unresolved across the candidate set.
        identities = defaultdict(set)
        for aid, items in people.items():
            p = profiles.get(aid, {})
            for e in items:
                name = e["name"]
                if not name:
                    continue
                if aid in ALIASES:
                    index, alias, oid = ALIASES[aid]
                    if name == index and knowledge.orcid(p.get("orcid")) == oid:
                        name = alias
                for org in e["orgs"]:
                    identities[(name.casefold(), org)].add(aid)
        unavailable = set()
        for key, fetch in requests.items():
            if stop.is_set():
                return
            cache = "official-v1:" + key
            host = "optica" if key.isdigit() else "orcid" if key.startswith("orcid:") else key
            try:
                entries = get(db, cache)
                checks[key] = "cache" if entries is not None else "online"
                if entries is None:
                    if host in unavailable:
                        checks[key] = "unavailable"
                        continue
                    entries = fetch()
                    with db:
                        put(db, cache, entries)
            except Exception as exc:
                checks[key] = type(exc).__name__
                if getattr(exc, "code", 0) in (429, 403) or str(exc) == "Unexpected registry redirect":
                    unavailable.add(host)
                continue
            if key.startswith("orcid:"):
                url = "https://orcid.org/" + key[6:]
                if len(orcid_lookup[key[6:]]) != 1:
                    continue
                for aid in orcid_lookup[key[6:]]:
                    items = people[aid]
                    p = profiles.get(aid, {})
                    if (
                        knowledge.orcid(p.get("orcid")) != key[6:]
                        or aid in verified
                        or not all(compatible(aid, e, p) for e in items)
                    ):
                        continue
                    for org, role in entries:
                        if any(
                            knowledge.orcid(e["orcid"]) == key[6:] and org in e["orgs"] for e in items
                        ):
                            verified[aid] = [p["display_name"], org, role, url]
                continue
            for name, org, role, url in entries:
                ids = identities.get((name.casefold(), org), set())
                if len(ids) != 1:
                    continue
                aid = next(iter(ids))
                if aid in blocked:
                    continue
                p = profiles.get(aid, {})
                if key in ANCHORS and (key != aid or knowledge.orcid(p.get("orcid")) != ANCHORS[key][4]):
                    continue
                if not all(compatible(aid, e, p) for e in people[aid]):
                    continue
                if aid not in verified or "Fellow" in role:
                    verified[aid] = [p["display_name"], org, role, url]
    counts = {d["name"]: len(d["evidence"]) for d in directions}
    public["extensions"] = knowledge.extensions(
        people,
        profiles,
        facts,
        covered | verified.keys() | blocked.keys(),
        dimensions.catalog()[0]["min_h_index"],
    )
    result = dict(
        sources=topics.SOURCES,
        fieldLibrarySizes=counts,
        version="0.50",
        inventoryRev=job.get("inventoryRev", 0),
        fieldVersion=topics.VERSION,
        directions=directions,
        profiles={a: profiles[a] for a in people.keys() & profiles.keys()},
        batches=batches or {},
        mode="authors" if job.get("authorsOnly") else "full",
        online=job.get("authorOnline", True),
        discovery=bool(job.get("fieldSearch")),
        directionAuthors=len({a for d in directions for a in d["evidence"]}),
        knowledge=public,
        profileDigest=profile_digest(people, profiles),
        pendingProfiles=sorted(people.keys() - profiles.keys()),
        settings=[job.get(k, "") for k in dimensions.DEFAULTS],
        updated=datetime.now().astimezone().isoformat(timespec="seconds"),
        fields=fields,
        terms=terms,
        works=len(rows),
        candidates=people,
        missing=missing,
        verified=verified,
        checks=checks,
    )
    result["revision"] = topics.digest(result)
    dest = file(project.data, job)
    if dest.exists():
        old = dest.read_bytes()
        archive = dest.parent / "筛查历史" / (dest.stem + "-" + hashlib.sha256(old).hexdigest() + ".json")
        archive.parent.mkdir(exist_ok=True)
        if not archive.exists():
            write_file(archive, old)
    write_file(dest, json.dumps(result, ensure_ascii=False))
    return result


def config(base, data):
    # Revalidate the permitted evidence origins even when importing old projects.
    allowed = {v[3] for v in ANCHORS.values()} | {
        OPTICA.format(y) for y in (2017, 2023, 2024, 2025, 2026)
    }
    verified = {
        aid: bio
        for aid, bio in data.get("verified", {}).items()
        if isinstance(bio, list)
        and len(bio) == 4
        and all(isinstance(v, str) for v in bio)
        and (
            bio[3] in allowed or re.fullmatch(r"https://orcid.org/\d{4}-\d{4}-\d{4}-\d{3}[\dX]", bio[3])
        )
    }
    return dict(
        base,
        conflicts=data.get("knowledge", {}).get("conflicts", {}),
        publicFacts=knowledge.resolved(data.get("knowledge")),
        profiles={**verified, **base["profiles"]},
    )


def guard(config, people, profiles):
    return dict(
        config, conflicts={**config.get("conflicts", {}), **knowledge.conflicts(people, profiles)}
    )


def coverage(job, records, profiles, config, match, data, tr, compact):
    if "searchCount" not in job:
        return {}, "", []
    rows = {key: r for key, r in records.items() if r["kind"] in ("external", "unknown")}
    if compact and not rows:
        return {}, "", []
    people, missing = authors(rows)
    config = guard(config, people, profiles)
    pending_ids = sorted(people.keys() & config["conflicts"].keys())
    loaded = {a for a, items in people.items() if all(compatible(a, e, profiles.get(a)) for e in items)}
    confirmed = {
        (r["scope"], r["source"])
        for r in job["items"]
        if r.get("relation") == "external" and not r.get("error")
    }
    hits = defaultdict(dict)
    candidates = set()
    for key, r in rows.items():
        for aid, name, h, bio in match(indexed(r["people"]), profiles, config):
            if not bio:
                candidates.add(aid)
                continue
            status = (
                "pending" if r["kind"] == "unknown" else "confirmed" if key in confirmed else "index"
            )
            hits[aid][key] = (name, bio, status, r["title"])
    total = job.get("searchTotal")
    known = len(hits)
    n = len(people)
    done = sum(r.get("status") == "ok" for r in rows.values())
    status = sorted((key for key, v in data.get("checks", {}).items() if v not in ("online", "cache")))
    info = dict(
        retrieved=job["searchCount"],
        expected=total,
        incomplete=job.get("incomplete", False),
        analyzed=done,
        candidates=len(rows),
        pending=sum(r["kind"] == "unknown" for r in rows.values()),
        identified=n,
        profiles=len(loaded),
        pendingProfiles=n - len(loaded),
        missingIds=missing,
        credentials=known,
        identityPending=len(pending_ids),
        highImpactPending=len(candidates - set(hits)),
        confirmed=sum(any(v[2] == "confirmed" for v in works.values()) for works in hits.values()),
        unverifiedSources=status,
        extraExcerpts=sum(len(item.get("extraExcerpts", [])) for item in job["items"]),
    )
    labels = [
        (tr("索引检索", "Index retrieval"), info["retrieved"], total),
        (tr("全文已分析", "Full text analyzed"), done, len(rows)),
        (tr("作者资料匹配", "Profiles matched"), len(loaded), n),
        (tr("公开履历命中", "Credentials matched"), known, n),
    ]
    title = tr("覆盖范围与专家核验", "Coverage & credentials")
    cards, strings = [], []
    for label, value, den in labels:
        ratio = f"{value/den:.1%}" if den else "—"
        numbers = f'{value} / {den if den is not None else "—"}'
        cards.append(
            f'<div><span>{label}</span><b>{numbers}</b><em>{ratio}</em><progress value="{min(value,den or 0)}" max="{den or 1}"></progress></div>'
        )
        strings.append(f"{label} {numbers} ({ratio})")
    lines = [
        tr(
            f'筛查范围包含 {info["pending"]} 条待核关系，已排除自引和剔除项。{known} 人匹配到公开履历，其中 {info["confirmed"]} 人署名于已核他引。',
            f'Includes {info["pending"]} pending links. Self-citations and exclusions omitted. {known} credentials matched, {info["confirmed"]} on confirmed links.',
        )
    ]
    pending_profiles = len(people.keys() & set(data.get("pendingProfiles", [])))
    if pending_profiles:
        lines.append(
            tr(f"{pending_profiles} 份作者指标待补。", f"{pending_profiles} author profiles awaiting refresh.")
        )
    if data and not data.get("online", True):
        lines.append(tr("仅本地匹配，未联网补查。", "Local matching only. No online checks."))
    if any(d["state"] not in ("complete", "local") for d in data.get("directions", [])):
        lines.append(
            tr("部分方向未查全或未命中，详见署名表。", "Some fields are incomplete or empty. See the author table.")
        )
    if pending_ids:
        lines.append(
            tr(
                f"{len(pending_ids)} 名身份待核（姓名或 ORCID 冲突），已暂停履历匹配。",
                f"{len(pending_ids)} unresolved identities (name or ORCID conflict). Credentials withheld.",
            )
        )
    public = data.get("knowledge")
    facts = config.get("publicFacts", {})
    leads = []
    if public and public.get("digest") == knowledge.fingerprint():
        scoped = set(people) & facts.keys()
        shared = {
            a
            for a in scoped
            if any(
                r["kind"] == "credential"
                and any(w[1][3] == r["source"] for w in hits.get(a, {}).values())
                for r in facts[a]
            )
        }
        index = {a for a in scoped if any(r["kind"] == "index" for r in facts[a])}
        leads = [r for a in sorted(scoped - hits.keys()) for r in facts[a] if r["kind"] == "lead"]
        gaps = Counter()
        for aid in sorted(people.keys() - hits.keys()):
            gaps.update(
                sorted({t for e in people[aid] for t in e["topics"]} or set(data.get("fields", [])))
            )
        info["shared"] = dict(
            version=public["version"],
            profiles=len(index),
            credentials=len(shared),
            leads=len(leads),
            gaps=gaps.most_common(3),
        )
        v = public["version"]
        lines.append(
            tr(
                f"共享库 v{v} 匹配 {len(index)} 份作者索引、{len(shared)} 人履历。另有 {len(leads)} 条荣誉线索待核。",
                f"Shared library v{v} matched {len(index)} profiles and {len(shared)} credentials. {len(leads)} award leads await review.",
            )
        )
        if gaps and not compact:
            lines.append(
                tr("建议增补方向（未匹配履历人数）", "Suggested extensions (unmatched authors)")
                + " · "
                + escape(" / ".join(f"{k} ({n})" for k, n in gaps.most_common(3)))
            )
    elif public:
        lines.append(tr("共享库版本已变化，需重新筛查。", "Library changed. Rescreen required."))
    if info["incomplete"]:
        lines.insert(0, tr("检索未完成。", "Retrieval incomplete."))
    if not compact and info["highImpactPending"]:
        lines.append(
            tr(
                f'另有 {info["highImpactPending"]} 名高 h 指数作者待核。',
                f'{info["highImpactPending"]} additional high-h authors await verification.',
            )
        )
    if missing:
        lines.append(
            tr(
                f"{missing} 处署名缺少作者 ID，未计入人数。",
                f"{missing} bylines lack IDs and are excluded from author totals.",
            )
        )
    if not known and n:
        lines.append(tr("当前名录未命中，无法判断是否有其他专家。", "No directory matches. Other experts may be present."))
    if (status and compact) or not data:
        lines.append(
            tr(
                "部分名录未能核验。" if data else "尚无在线核验快照。",
                "Some registries unavailable." if data else "No online check on file.",
            )
        )
    if not compact:
        lines.append(
            tr(
                "履历按作者 ID 去重，未命中不代表非专家。署名不代表个人评价。",
                "Unique author IDs. Unmatched credentials remain unknown. Authorship does not imply endorsement.",
            )
        )
        if info["extraExcerpts"]:
            lines.append(
                tr(
                    f'另有 {info["extraExcerpts"]} 处引文，评价统计按主引文计。',
                    f'{info["extraExcerpts"]} additional excerpts. Sentiment totals use primary passages.',
                )
            )
    note = " ".join(lines)
    html = f'<section class="ct-coverage"><strong>{title}</strong><div class="ct-rates">{"".join(cards)}</div><p>{note}</p>'
    word = [dict(heading=title, body="    ".join(strings) + "\n" + note)]
    if not compact:
        if pending_ids:
            html += "<details><summary>" + tr("身份待核", "Identity review") + "</summary>"
            for aid in pending_ids:
                detail = (
                    aid
                    + " · "
                    + " / ".join(
                        oid + " (" + ", ".join(sources) + ")"
                        for oid, sources in config["conflicts"][aid].items()
                    )
                )
                html += "<p>" + escape(detail) + "</p>"
                word.append(dict(body=detail))
            html += "</details>"
        if public and public.get("digest") == knowledge.fingerprint():
            todo = [
                r["aid"]
                for r in public.get("extensions", [])
                if r["aid"] in people and r["aid"] not in hits
            ]
            if todo:
                html += (
                    "<details><summary>"
                    + tr("方向增补候选（未核实）", "Local extension candidates (unverified)")
                    + f" · {len(todo)}</summary>"
                )
                for aid in todo:
                    label = escape(people[aid][0]["name"])
                    html += f'<p><a href="https://openalex.org/{aid}" target="_blank" rel="noopener">{label}</a></p>'
                html += "</details>"
        if leads:
            html += (
                "<details><summary>"
                + tr("同名或标识符线索，未计入专家", "Possible matches, excluded from credentials")
                + "</summary>"
            )
            for r in leads:
                label = escape(r["name"] + " · " + r["role"] + " " + r["year"])
                html += (
                    f'<p><a href="{escape(r["source"])}" target="_blank" rel="noopener">{label}</a></p>'
                )
            html += "</details>"
        topic_counts = Counter(
            topic for row in rows.values() for topic in sorted(set(row["people"].get("topics", [])))
        )
        topics = [name for name, count in topic_counts.most_common(4) if count >= 2]
        if topics:
            topic_note = tr("候选论文的常见索引主题", "Common index topics") + " · " + " / ".join(topics)
            html += "<small>" + escape(topic_note) + "</small>"
            word.append(dict(body=topic_note))
        if data.get("checks"):
            unavailable = ", ".join("Optica " + s if s.isdigit() else s for s in status[:8])
            note = (
                tr("履历来源核验", "Directory check")
                + " · "
                + data["updated"]
                + (" · " + tr("未能核验 ", "Unavailable ") + unavailable if status else "")
            )
            html += "<small>" + escape(note) + "</small>"
            word.append(dict(body=note))
        states = {
            "pending": tr("关系待核", "Pending relation"),
            "confirmed": tr("已核他引", "Confirmed"),
            "index": tr("仅索引署名", "Index only"),
        }
        for aid, works in sorted(
            hits.items(), key=lambda kv: (not any(w[2] == "confirmed" for w in kv[1].values()), kv[0])
        ):
            name, bio, _, _ = next(iter(works.values()))
            role = (
                tr("教授", "Professor")
                if bio[2] == "Professor"
                else tr("中国工程院院士 · 2017", "CAE member · 2017")
                if bio[2] == "中国工程院院士 · 2017"
                else bio[2]
            )
            caption = " · ".join([name, role, bio[1]])
            html += f'<div class="ct-author-proof"><a href="{escape(bio[3])}" target="_blank" rel="noreferrer">{escape(caption)} ↗</a>'
            text = [caption, bio[3]]
            for (scope, source), (_, _, state, paper) in works.items():
                line = states[state] + " · " + paper
                if len(job.get("targets", [])) > 1:
                    line = f"#{scope+1} · " + line
                url = "https://openalex.org/" + source if re.fullmatch(r"W\d+", source) else ""
                html += (
                    f"<div>{escape(line)}"
                    + (f' <a href="{escape(url)}" target="_blank" rel="noreferrer">↗</a>' if url else "")
                    + "</div>"
                )
                text.append(line + " " + url)
            html += "</div>"
            word.append(dict(body="\n".join(text)))
    return info, html + "</section>", word
