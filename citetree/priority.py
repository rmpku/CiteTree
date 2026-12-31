"""Evidence-based reading suggestions for unavailable indexed papers. No PDF or model calls."""
import json
import time
import re
from collections import Counter
from contextlib import closing
from datetime import datetime
from html import escape
from pathlib import Path
from urllib.parse import quote
from citetree import discovery
from citetree import dimensions
from citetree import experts, fields
from citetree import knowledge
from citetree.inventory import authors

ROOT = Path(__file__).resolve().parents[1] / "templates"
REPORT = "建议人工核查清单.html"
REASONS = {"no_link": "无 PDF 链接", "unsupported": "暂无受支持的开放链接", "unreadable": "下载或解析失败"}


def venue_match(v, rules):
    if not rules.get("cs", True):
        return ""
    name, raw = v["name"], v["raw"]
    # A workshop or companion volume can share the parent conference's source ID.
    if re.search(
        r"workshop|companion|demo track|satellite|supplement|tutorial|doctoral consortium|\bcvprw\b",
        raw + " " + name,
        re.I,
    ):
        return ""
    if v["type"] == "journal" and v["ccf"]:
        return "CCF A 类期刊"
    if v["type"] not in (None, "conference", "book series", "journal"):
        return ""
    cleaned = re.sub(
        r"^(?:proceedings of (?:the )?)?(?:(?:\d{4}|\d+(?:st|nd|rd|th))\s+)*", "", raw, flags=re.I
    )
    for short, aliases in rules["conferences"].items():
        if any(
            discovery.norm(alias) in {discovery.norm(cleaned), discovery.norm(name)} for alias in aliases
        ):
            return short
    return "CCF A 类会议" if v["type"] == "conference" and v["ccf"] else ""


def author_id(value):
    aid = (value or "").rsplit("/", 1)[-1]
    return aid if re.fullmatch("A[0-9]+", aid) and aid != "A9999999999" else ""


def collect(queue, job, cached):
    """Group by source across representative works, preserving every eligible association."""
    with closing(queue.db()) as db:
        statuses = {
            (i, k): (status, json.loads(item).get("error", ""))
            for i, k, status, item in db.execute(
                "SELECT scope,source,status,item FROM outcomes WHERE report=? AND status IN ('no_link','unsupported','unreadable')",
                (job["id"],),
            )
        }
        available = {
            k
            for k, in db.execute(
                "SELECT source FROM outcomes WHERE report=? AND status='ok'", (job["id"],)
            )
        }
    if not statuses:
        return {}, 0
    j, rows = queue.inventory.read({"id": job["inventoryId"]}, all_rows=True, include_people=True)
    records = {}
    for row in rows:
        i, k = row["scope"], row["source"]
        if (i, k) not in statuses or k in available or row["kind"] not in ("external", "unknown"):
            continue
        status, error = statuses[i, k]
        if k not in records:
            people = json.loads(row["people"])
            v = people.get("outlet", discovery.outlet({}))
            old = cached.get(k)
            if (
                old
                and old["id"].rsplit("/", 1)[-1] == k
                and (not row["doi"] or row["doi"] == old.get("doi"))
            ):
                people, v = authors(old), discovery.outlet(old)
            records[k] = dict(
                id=k,
                title=row["title"],
                doi=row["doi"],
                year=row["year"],
                people=people,
                venue=v,
                status=status,
                error=error,
                targets=[],
                pending=False,
            )
        record = records[k]
        record["pending"] |= row["kind"] == "unknown"
        record["targets"].append(j["scopes"][i]["paper"]["title"])
    return records, j["rev"]


def screen(records, profiles, rules):
    rules = experts.guard(rules, experts.authors({(0, k): r for k, r in records.items()})[0], profiles)
    possible = {}
    for r in records.values():
        p = r["people"]
        r.update(
            top=venue_match(r["venue"], rules), orgs=set(), stars=[], missing=0, known=set(), similar=[]
        )
        personal = experts.indexed(p)["institutions"]
        matched = set()
        for i, name in enumerate(p["names"]):
            affiliations = (p.get("institutions") or [[] for _ in p["names"]])[i]
            r["known"].update(affiliations)
            aid = author_id(p["ids"][i])
            a = profiles.get(aid) or {}
            orcid = p["orcids"][i]
            verified = bool(
                aid
                and name
                and author_id(a.get("id")) == aid
                and discovery.norm(name) == discovery.norm(a.get("display_name"))
                and aid not in rules.get("conflicts", {})
                and not knowledge.disagree(orcid, a.get("orcid"))
            )
            h = (a.get("summary_stats") or {}).get("h_index") if verified else None
            if not isinstance(h, int):
                r["missing"] += 1
                h = None
            bio = knowledge.bio(rules, aid, name, personal[i], orcid or a.get("orcid"))
            if bio and (
                (a and not verified)
                or discovery.norm(name) != discovery.norm(bio[0])
                or bio[1] not in personal[i]
                or not bio[3].startswith("https://")
            ):
                bio = None
            if bio or (h is not None and h >= rules["min_h_index"]):
                if aid not in matched:
                    r["stars"].append(dict(name=name, aid=aid, h=h, bio=bio))
                    matched.add(aid)
        r["groups"] = dimensions.classify(r["known"])
        r["orgs"] = set().union(*r["groups"].values())
        r["fieldHit"] = fields.matched(
            rules.get("directions", []), rules.get("field"), [r["title"], *p.get("topics", [])]
        )
        r["flags"] = [k for k in ("top", "orgs", "stars") if r[k]]
        r["h"] = max((s["h"] or 0 for s in r["stars"]), default=0)
        # Flag alternate spellings without merging different OpenAlex records.
        suffix = discovery.norm(r["title"].split(":", 1)[-1])
        if len(suffix) > 38 and p["names"]:
            key = (suffix, discovery.norm(p["names"][0]))
            possible.setdefault(key, []).append(r)
    for group in possible.values():
        if len(group) > 1:
            for r in group:
                r["similar"] = [x["id"] for x in group if x is not r]
    return sorted(
        records.values(), key=lambda x: (-len(x["flags"]), -bool(x["top"]), -x["h"], x["title"])
    )


def upgrade_checklist(folder, write_file):
    """Retain the exact selection and download markers of pre-rename projects."""
    previous = folder / "重点补阅清单.html"
    if not previous.is_file() or previous.is_symlink():
        return False
    old = previous.read_text(encoding="utf8")
    before, sep, body = old.partition("<main>")
    if not sep or "<title>重点补阅清单 · CiteTree</title>" not in before:
        return False
    template = (ROOT / "priority_template.html").read_text(encoding="utf8")
    header = template.partition("<main>")[0]
    intro = template[template.index("<aside>") : template.index("</aside>") + 8]
    body = (
        body.replace("人工补阅</strong>", "人工核查</strong>", 1)
        .replace("<h1>重点补阅清单</h1>", "<h1>建议人工核查清单</h1>", 1)
        .replace('<div class="box">', intro + '<div class="box">', 1)
        .replace(">重点补阅</span>", ">建议人工核查</span>", 1)
        .replace("条有补阅线索", "条建议人工核查", 1)
        .replace("<h2>人工下载候选</h2>", "<h2>待核查论文</h2>", 1)
        .replace('data-filter="selected">重点 ', 'data-filter="selected">建议核查 ', 1)
    )
    write_file(folder / REPORT, header + sep + body)
    return True


def generate(queue, job, write_file, *, fetch=True, stop=None):
    folder = queue.project.data / "补阅元数据"
    folder.mkdir(mode=0o700, exist_ok=True)

    def load(name):
        path = folder / name
        return json.loads(path.read_text(encoding="utf8")) if path.exists() else {}

    records, rev = collect(queue, job, load("works.json"))
    rules = dict(
        dimensions.catalog()[0], cs=dimensions.computer_science(job), field=job.get("researchField")
    )
    profiles = load("authors.json")
    ids = {author_id(v) for r in records.values() for v in r["people"]["ids"]} - {""}
    audit = experts.snapshot(queue.project.data, job) if job.get("id") else {}
    if "profiles" in audit:
        profiles = audit["profiles"]
    elif fetch:
        update_profiles(queue, folder, profiles, ids, write_file, fetch, stop)
    rules = experts.config(rules, audit)
    rules["directions"] = audit.get("directions", [])
    papers = screen(records, profiles, rules)
    report = render(job, papers, rev, rules)
    dest = queue.project.folder / "分析报告" / REPORT
    write_file(dest, report)
    result = dict(count=sum(bool(p["flags"]) for p in papers), total=len(papers), rev=rev)
    queue.project.log("整理建议人工核查清单", **result)
    return result


def link(url, label):
    return f'<a href="{escape(url,quote=True)}" target="_blank" rel="noreferrer">{escape(label)} ↗</a>'


def paper_html(r, number, multi):
    esc = escape
    tags = []
    if r["top"]:
        tags.append(esc(r["top"]))
    if r["orgs"]:
        tags.extend(dimensions.LABELS[k][0] for k in r["groups"])
    if r["stars"]:
        tags.append("作者影响力")
    people = r["people"]
    venue = r["venue"]["raw"] or r["venue"]["name"] or "来源未收录"
    who = []
    for a in r["stars"]:
        name = a["name"] + (f' · h {a["h"]}' if a["h"] is not None else "")
        entry = link("https://openalex.org/" + a["aid"], name)
        if a["bio"]:
            entry += "　" + link(a["bio"][3], a["bio"][2])
        who.append(entry)
    k = r["id"]
    links = [
        link("https://openalex.org/" + k, "OpenAlex"),
        link("https://scholar.google.com/scholar?q=" + quote('"' + r["title"] + '"'), "查找版本"),
        link("https://arxiv.org/search/?searchtype=title&query=" + quote(r["title"]), "arXiv"),
        link(
            "https://github.com/search?type=repositories&q=" + quote('"' + r["title"] + '" in:readme'),
            "GitHub",
        ),
    ]
    if r["doi"]:
        doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", r["doi"], flags=re.I)
        if re.fullmatch(r"10\.\d{4,9}/\S+", doi):
            links.insert(0, link("https://doi.org/" + quote(doi, safe="/:;._-()"), doi))
    elif r["venue"]["name"]:
        links.append(link("https://search.crossref.org/?q=" + quote(r["title"]), "检索 DOI"))
    notes = []
    if r["pending"]:
        notes.append("作者关系待核")
    if not r["known"]:
        notes.append("未收录机构")
    if not people["complete"]:
        notes.append("作者表不全")
    if r["missing"]:
        notes.append(f'{r["missing"]} 位作者指标待核')
    if r["similar"]:
        notes.append("疑似重复，下载前核对 " + ", ".join(r["similar"]))

    def line(label, body):
        return f'<div class="line"><b>{label}</b><div>{body}</div></div>' if body else ""

    badges = "".join(f"<em>{t}</em>" for t in tags)
    return f"""<article data-flags="{' '.join(r['flags'])}" id="{esc(k)}">
    <div class="rank">{number:02d}</div><div class="entry">
    <header>{badges}<small>{esc(REASONS[r['status']])} {esc(r['error'] or '')}</small></header>
    <h3>{esc(r['title'])}</h3>
    <p>{esc(str(r['year'] or '年份未知'))} · {esc(venue)}</p>
    {line("代表作",esc(" / ".join(r["targets"]))) if multi else ""}
    {line("作者",esc(", ".join(people['names']) or "未收录"))}
    {line("领域匹配",esc(r["fieldHit"]))}
    {''.join(line(dimensions.LABELS[k][0],esc(" · ".join(sorted(names)))) for k,names in r["groups"].items())}
    {line("作者线索","<br>".join(who))}
    {line("其他机构",esc(" · ".join(sorted(x for x in r["known"] if not dimensions.identify(x)))))}
    <div class="caveat">{esc(" · ".join(notes))}</div>
    <footer>{'　'.join(links)}</footer></div>
    <label><input type="checkbox"> 待下载</label></article>"""


def render(job, papers, rev, rules):
    chosen = [r for r in papers if r["flags"]]
    counts = Counter(key for r in chosen for key in r["flags"])
    reasons = Counter(r["status"] for r in papers)
    reasons_hit = Counter(r["status"] for r in chosen)
    overlaps = Counter(len(r["flags"]) for r in chosen)
    journals = Counter(
        r["venue"]["name"] or r["venue"]["raw"] if r["top"] == "CCF A 类期刊" else r["top"]
        for r in chosen
        if r["top"]
    )
    group_counts = {
        k: Counter(o for r in chosen for o in sorted(r["groups"].get(k, [])))
        for k in ("universities", "institutes", "companies")
    }
    experts = Counter((a["name"], a["aid"]) for r in chosen for a in r["stars"])
    missing = sum(bool(r["missing"]) or not r["people"]["complete"] for r in papers)
    related = sum(bool(r["similar"]) for r in papers)
    total, n = len(papers), len(chosen)

    def histogram(label, values, limit=5):
        body = []
        for key, value in values.most_common(limit):
            name = key[0] if isinstance(key, tuple) else key
            body.append(
                f'<div class="bar"><span>{escape(name)}</span><b>{value}</b><progress max="{max(values.values())}" value="{value}"></progress></div>'
            )
        return f"<section><h4>{label}</h4>" + ("".join(body) or "暂无匹配") + "</section>"

    ratio = f"{n/total:.1%}" if total else "—"
    metrics = [
        ("建议人工核查", n),
        ("重点期刊 / 会议", counts["top"]),
        ("关注机构", counts["orgs"]),
        ("作者影响力", counts["stars"]),
    ]
    hero = "".join(f"<div><span>{title}</span><b>{value}</b></div>" for title, value in metrics)
    charts = histogram("发表渠道", journals) + histogram("作者线索", experts)
    for k, counts_by_name in group_counts.items():
        nums = sum(k in r["groups"] for r in chosen)
        charts += histogram(
            f"{dimensions.LABELS[k][0]} · {nums} 篇", counts_by_name, None if k == "companies" else 5
        )
    if job.get("researchField"):
        charts += histogram("研究领域关键词", Counter(r["fieldHit"] for r in chosen if r["fieldHit"]))
    reason_text = "，".join(
        f"{label} {reasons[key]} 条（入选 {reasons_hit[key]} 条）" for key, label in REASONS.items()
    )
    coverage = f"缺少明确发表渠道 {sum(not (r['venue']['name'] or r['venue']['raw']) for r in papers)} 条，缺少署名机构 {sum(not r['known'] for r in papers)} 条，作者指标或署名不完整 {missing} 条。"
    if related:
        coverage += f"其中有 {related} 条记录的题名主体及第一作者相同，已标注疑似重复，暂按不同记录保留。"
    multi = len({target for r in papers for target in r["targets"]}) > 1
    content = "".join(paper_html(r, i, multi) for i, r in enumerate(papers, 1))
    data = dict(
        title=escape(job["target"]),
        field=escape(dimensions.label(job)),
        direction="本专业未启用计算机 CCF 筛选。" if not rules.get("cs", True) else "",
        display="" if rules.get("cs", True) else "hidden",
        time=datetime.now().astimezone().isoformat(timespec="minutes"),
        rev=rev,
        total=total,
        chosen=n,
        ratio=ratio,
        metrics=hero,
        charts=charts,
        reasons=reason_text,
        coverage=coverage,
        journals=sum(r["top"] == "CCF A 类期刊" for r in chosen),
        meetings=sum(bool(r["top"]) and r["top"] != "CCF A 类期刊" for r in chosen),
        pending=sum(r["pending"] for r in chosen),
        three=overlaps[3],
        two=overlaps[2],
        one=overlaps[1],
        unmatched=total - n,
        content=content,
        minimum=int(rules["min_h_index"]),
        orgs=escape(" · ".join(rules["institutions"])),
        conferences=escape("、".join(rules["conferences"])),
        job=escape(job["id"]),
    )
    template = (ROOT / "priority_template.html").read_text(encoding="utf8")
    return re.sub(r"@@(\w+)@@", lambda m: str(data[m.group(1)]), template)


def update_profiles(
    queue, folder, profiles, ids, write_file, fetch, stop, selection=None, *, prepared=False
):
    before = set(profiles)
    if not prepared and (fetch or selection is not None):
        for aid in ids & before:
            if profiles[aid].get("publicVersion") and selection is None:
                continue
            if not experts.fresh(profiles[aid]):
                del profiles[aid]
        experts.reuse(queue.project, ids - profiles.keys(), profiles)
        if selection:
            knowledge.prefill(selection, profiles)
    pending = sorted(ids - profiles.keys()) if fetch else []
    path = folder / "author-batches.json"
    try:
        until = json.loads(path.read_text(encoding="utf8")).get("retryAfter", 0)
    except (OSError, ValueError):
        until = 0
    log = dict(cached=len(ids & profiles.keys()), batches=[], retryAfter=until, unattempted=pending)
    if fetch:
        write_file(path, json.dumps(log))
    for n in range(0, len(pending), 50):
        if stop and stop.is_set() or time.time() < log["retryAfter"]:
            break
        batch = pending[n : n + 50]
        state = "ok"
        try:
            for value in discovery.author_profiles(batch):
                aid = author_id(value.get("id"))
                if aid in batch:
                    profiles[aid] = dict(value, fetchedAt=int(time.time()))
        except Exception as exc:
            state = "timeout" if isinstance(getattr(exc, "reason", exc), TimeoutError) else "failed"
            if getattr(exc, "code", 0) == 429:
                from email.utils import parsedate_to_datetime

                state = "limited"
                delay = (getattr(exc, "headers", {}) or {}).get("Retry-After", "60")
                try:
                    until = time.time() + int(delay)
                except ValueError:
                    try:
                        until = parsedate_to_datetime(delay).timestamp()
                    except Exception:
                        until = time.time() + 60
                log["retryAfter"] = max(time.time() + 1, until)
            queue.project.log("作者指标未取全", reason=state)
        missing = sorted(set(batch) - profiles.keys())
        if missing and state == "ok":
            state = "partial"
        log["batches"].append(dict(status=state, requested=batch, missing=missing))
        log["unattempted"] = pending[n + len(batch) :]
        experts.reuse(queue.project, set(batch), profiles, save=True)
        write_file(path, json.dumps(log))
    if pending or set(profiles) != before or selection:
        write_file(folder / "authors.json", json.dumps(profiles, ensure_ascii=False))
    return log
