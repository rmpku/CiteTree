"""One inventory-scoped dataset for the author table, CSV, Word and anonymous diagnostics."""
import csv, io
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from citetree import experts, knowledge, priority


def build(job, records, profiles, config, audit, match, tr):
    conflicts = dict(config.get("conflicts", {}))
    conflicts.update(
        knowledge.conflicts(
            experts.authors(
                {k: v for k, v in records.items() if v.get("kind") in ("external", "unknown")}
            )[0],
            profiles,
        )
    )
    config = dict(config, conflicts=conflicts)
    people = {}
    works = set()
    links = set()
    checked = {
        (r["scope"], r["source"]): r
        for r in job["items"]
        if r.get("relation") == "external" and not r.get("error") and r.get("eligible", True)
    }
    labels = dict(
        no_link=tr("无链接", "No link"),
        unsupported=tr("无开放链接", "No open link"),
        unreadable=tr("下载或读取失败", "Retrieval or read failure"),
        failed=tr("分析失败", "Analysis failed"),
        missing_material=tr("缺材料", "Missing file"),
    )
    for (i, key), row in records.items():
        if row.get("kind") not in ("external", "unknown"):
            continue
        pending = row["kind"] == "unknown"
        if not pending:
            works.add(key)
            links.add((i, key))
        p = experts.indexed(row["people"])
        hits = {a: bio for a, _, _, bio in match(p, profiles, config) if bio}
        item = checked.get((i, key), {})
        status = row.get("status")
        state = (
            item.get("textSource")
            or row.get("textSource")
            or (
                tr("已有 PDF", "PDF")
                if (item.get("pdfSha256") or row.get("hasPDF"))
                else labels.get(status, tr("未知", "Unknown") if status else tr("未尝试", "Not attempted"))
            )
        )
        if row.get("accessDenied") and not (row.get("textSource") or row.get("hasPDF")):
            state = tr("访问受限", "Restricted")
        for n, raw in enumerate(p.get("ids", [])):
            aid = priority.author_id(raw)
            if not aid or n >= len(p["names"]):
                continue
            name = p["names"][n]
            person = people.setdefault(
                (pending, aid, (i, key, n) if aid in conflicts else None),
                dict(
                    id=aid,
                    name=name,
                    pending=pending,
                    works={},
                    orgs=set(),
                    credentials=set(),
                    high=False,
                    h=None,
                    date="",
                    evidence=0,
                    fields=[],
                    conflict=aid in config.get("conflicts", {}),
                ),
            )
            profile = profiles.get(aid, {})
            if not person["conflict"] and experts.compatible(
                aid, dict(name=name, orcid=p["orcids"][n]), profile
            ):
                h = (profile.get("summary_stats") or {}).get("h_index")
                if isinstance(h, int):
                    person.update(h=h, high=h >= config["min_h_index"])
                    if profile.get("fetchedAt"):
                        person["date"] = (
                            datetime.fromtimestamp(profile["fetchedAt"], timezone.utc).date().isoformat()
                        )
                    elif profile.get("publicVersion") == knowledge.catalog()[0]["version"]:
                        person["date"] = knowledge.catalog()[0]["updated"][:10]
            orgs = p["institutions"][n]
            person["orgs"].update(orgs)
            if aid in hits and not person["conflict"]:
                person["credentials"].add(" · ".join(hits[aid][2:]))
            count = (1 + len(item.get("extraExcerpts", []))) if item and not pending else 0
            if (i, key) not in person["works"]:
                person["evidence"] += count
            person["works"][i, key] = [
                job.get("targets", [{}])[i].get("title", "")
                if i < len(job.get("targets", []))
                else job.get("target", ""),
                row["title"],
                key,
                row.get("doi", ""),
                row.get("year", ""),
                " / ".join(orgs),
                state,
                count,
                name,
            ]
    people = sorted(
        people.values(),
        key=lambda p: (p["pending"], not p["credentials"], not p["high"], -len(p["works"]), p["id"]),
    )
    for p in people:
        aid = p["id"]
        p["count"] = len({key for i, key in p["works"]})
        tags = []
        if p["conflict"]:
            tags.append(tr("身份待核", "Identity conflict"))
        elif p["credentials"]:
            tags.append(tr("履历已核", "Credential verified"))
        elif p["high"]:
            tags.append(tr("高影响力待核", "High h, unverified"))
        if p["count"] >= 2:
            tags.append(tr("多篇署名", "Multiple works"))
        if any(x["kind"] == "lead" for x in config.get("publicFacts", {}).get(aid, [])):
            tags.append(tr("荣誉线索", "Honor lead"))
        if p["h"] is None:
            tags.append(tr("资料待补", "Missing metrics"))
        p["tags"] = " · ".join(tags) or tr("索引署名", "Indexed")
        for d in audit.get("directions", []):
            if p["conflict"]:
                continue
            for source, basis, origin in d["evidence"].get(aid, []):
                if origin == "OpenAlex" or any(k == source for i, k in p["works"]):
                    p["fields"].append(f'{d["name"]} · {basis} · {source}')
    confirmed = [p for p in people if not p["pending"] and not p["conflict"]]
    summary = dict(
        authors=len(confirmed),
        credentials=sum(bool(p["credentials"]) for p in confirmed),
        high=sum(p["high"] and not p["credentials"] for p in confirmed),
        works=len(works),
        links=len(links),
        quotes=sum(1 + len(checked[k].get("extraExcerpts", [])) for k in links & checked.keys()),
        pending=sum(p["pending"] for p in people),
        unresolvedBylines=sum(p["conflict"] and not p["pending"] for p in people),
        missingOrg=sum(not p["orgs"] for p in confirmed),
        withEvidence=sum(bool(p["evidence"]) for p in confirmed),
    )
    return people, summary


def cells(p, tr):
    return [
        p["name"],
        p["id"],
        tr("待核", "Pending") if p["pending"] else tr("他引", "External"),
        p["tags"],
        p["h"] if p["h"] is not None else "—",
        p["date"] or "—",
        "https://openalex.org/" + p["id"],
        " / ".join(sorted(p["credentials"])),
        " / ".join(dict.fromkeys(p["fields"])),
        p["count"],
        p["evidence"],
    ]


def render(job, people, s, audit, tr):
    heading = tr("他引论文署名与专家线索", "Citing authors and credential leads")
    summary = tr(
        "{authors} 名署名作者 · {credentials} 人履历已核 · {high} 人高影响力待核 · {works} 篇他引论文 · {links} 条关系 · {quotes} 处已核引文",
        "{authors} authors · {credentials} verified credentials · {high} unverified high-h authors · {works} works · {links} links · {quotes} verified excerpts",
    ).format(**s)
    summary += tr("。按作者 ID 去重，合著不代表个人评价。", " Unique IDs. Coauthorship does not imply endorsement.")
    summary += tr(
        " 高影响力筛选采用 OpenAlex h ≥ 50，缺失值记为 —。方向成果包含清单外候选，不代表履历已核。",
        " High impact uses OpenAlex h ≥ 50. A dash denotes missing data. Field results include outside candidates, not verified credentials.",
    )
    if audit.get("revision"):
        summary += (
            tr(" 清单修订 ", " Inventory ")
            + str(job.get("inventoryRev"))
            + " · "
            + tr("筛查版 ", "Screen ")
            + audit["revision"][:10]
        )
    if s.get("unresolvedBylines"):
        summary += tr(" · 身份待核署名（未计入人数）", " · Unresolved bylines (excluded) ") + str(
            s["unresolvedBylines"]
        )
    if audit.get("sourceInventoryRev") != audit.get("inventoryRev"):
        summary += tr(" · 资料来源修订 ", " · Source revision ") + str(audit["sourceInventoryRev"])
    word = [dict(heading=heading, body=summary)]
    html = [
        '<style>.ct-byline table td,.ct-byline th{padding:9px 6px;border-bottom:1px solid #ddebe5;vertical-align:top;overflow-wrap:anywhere}.ct-byline th{position:sticky;top:0;background:#eef7f3}.ct-byline summary{cursor:pointer;color:#145e4e}.ct-byline details{margin:7px 0}.ct-byline caption{text-align:left;font-weight:600;padding:10px 0}.ct-byline table{min-width:620px;border-collapse:collapse}@media print{.ct-byline .byline-scroll{max-height:none!important;overflow:visible!important}.ct-byline table{min-width:0}}</style><section class="ct-coverage ct-byline"><h3>'
        + heading
        + "</h3><p>"
        + summary
        + "</p>"
    ]
    export = [
        [
            "inventory_revision",
            "screen_revision",
            "author",
            "author_id",
            "relation",
            "group",
            "h_index",
            "as_of",
            "profile",
            "credential",
            "field_evidence",
            "unique_works",
            "verified_excerpts",
            "target",
            "source",
            "work_id",
            "doi",
            "year",
            "affiliation",
            "text_status",
            "link_excerpts",
            "original_byline",
        ]
    ]
    for d in audit.get("directions", []):
        state = {
            "local": "本地匹配",
            "empty": "无匹配",
            "pending": "方向待确认",
            "filtered": "结果均被过滤",
            "partial": "部分完成",
            "complete": "检索完成",
            "ambiguous": "请明确含义",
            "unattempted": "未执行",
        }
        info = (
            f'{d["name"]} · '
            + tr(state[d["state"]], d["state"])
            + tr(
                f' · 方向成果 {len(d["works"])} · 独立发现 {d["independent"]} 人 · 清单交集 {d["intersection"]} 人',
                f' · {len(d["works"])} results · {d["independent"]} discovered · {d["intersection"]} also in inventory',
            )
        )
        detail = " / ".join(dict.fromkeys([*d["aliases"], *d["branches"].values(), *d["errors"]]))
        if d.get("returned") is not None:
            info += tr(f' · 返回 {d["returned"]} 篇', f' · {d["returned"]} returned')
        if d.get("conflicts"):
            info += tr(" · 方向身份待核 ", " · Field conflicts ") + str(len(d["conflicts"]))
        if d.get("unqueried"):
            detail += tr(" · 未查词 ", " · Unqueried ") + ", ".join(d["unqueried"])
        if d.get("leads") or d.get("unqueried"):
            detail += tr(
                " · 在任务页选择「仅补查专家」，用 原词=确认别名 重新检索", " · Use Screen authors with term=confirmed alias"
            )
        for wid, lead in d.get("leads", {}).items():
            detail += (
                tr(" · 方向待确认 ", " · Pending ")
                + wid
                + " / "
                + lead["term"]
                + " / "
                + lead["title"]
                + " / "
                + ", ".join(lead["topics"].values())
            )
        if d["state"] == "ambiguous":
            detail += tr(" · 请用 原词=明确全称 重新补查", " · Retry with term=full name")
        if d["state"] == "local":
            info = d["name"] + tr(" · 本地匹配，未独立检索", " · Local only, discovery not run")
        detail += " · " + d["updated"][:10]
        for q in d["queries"]:
            if q.get("filtered"):
                for reason, number in q["filtered"].items():
                    detail += (
                        " · "
                        + tr(
                            {
                                "duplicate_or_invalid": "重复或无效",
                                "excluded": "排除词",
                                "unconfirmed": "待确认",
                            }.get(reason, reason),
                            reason,
                        )
                        + " "
                        + str(number)
                    )
            detail += f' · {q["term"]} (p.{q["page"]} +{q["new"]})'
        html.append("<details><summary>" + escape(info) + "</summary><p>" + escape(detail) + "</p>")
        for wid, w in d["works"].items():
            html.append(
                f'<p><a href="https://openalex.org/{wid}" target="_blank" rel="noopener">'
                + escape(
                    " · ".join(str(x) for x in (w["title"], w["year"], w["venue"], w["basis"]) if x)
                )
                + "</a> · "
                + escape(", ".join(a["name"] + " (" + a["id"] + ")" for a in w["authors"]))
                + "</p>"
            )
        html.append("</details>")
        word.append(dict(body=info + " · " + detail))
    headers = tr(
        ["作者 / ID", "署名依据", "h / 日期", "论文", "引文", "署名与全文状态"],
        ["Author / ID", "Group", "h / date", "Works", "Excerpts", "Byline and access"],
    )
    for pending in (False, True):
        group = [p for p in people if p["pending"] == pending]
        if not group:
            continue
        title = (
            tr("待核关系，不计入上方人数", "Pending links, excluded above")
            if pending
            else tr("已分类他引", "External links")
        )
        html.append(
            '<div class="byline-scroll" style="overflow:auto;max-height:420px"><table style="width:100%;font-size:13px;text-align:left"><caption>'
            + title
            + "</caption><thead><tr>"
            + "".join("<th>" + h + "</th>" for h in headers)
            + "</tr></thead><tbody>"
        )
        table = []
        for p in group:
            c = cells(p, tr)
            more = [c[7], c[8]]
            for values in p["works"].values():
                export.append(
                    [job.get("inventoryRev"), audit.get("revision", ""), values[-1], *c[1:], *values]
                )
                more.append(" · ".join(str(x) for x in values if x))
            more = " | ".join(x for x in more if x)
            org = " / ".join(sorted(p["orgs"])) or "—"
            status = " / ".join(sorted({v[-3] for v in p["works"].values()}))
            row = [
                p["name"] + " · " + p["id"],
                c[3],
                str(c[4]) + " · " + c[5],
                str(p["count"]),
                str(p["evidence"]),
                org + " · " + status,
            ]
            table.append([*row[:-1], row[-1] + " | " + c[6] + " | " + more])
            html.append(
                f'<tr><td><a href="{c[6]}" target="_blank" rel="noopener">'
                + escape(row[0])
                + "</a></td>"
                + "".join("<td>" + escape(v) + "</td>" for v in row[1:-1])
                + "<td><details><summary>"
                + escape(row[-1])
                + "</summary>"
                + escape(more)
                + "</details></td></tr>"
            )
        html.append("</tbody></table></div>")
        word.append(dict(body=title, bylineTable=[headers, *table]))
    output = io.StringIO()
    csv.writer(output).writerows(
        [("'" + str(v)) if str(v).lstrip().startswith(("=", "+", "-", "@")) else v for v in row]
        for row in export
    )
    return "".join(html) + "</section>", word, output.getvalue()


def diagnostics(audit, summary, coverage, records):
    log = audit.get("batches", {})
    batches = log.get("batches", [])
    return dict(
        version=Path(__file__).with_name("VERSION").read_text().strip(),
        rules=audit.get("version"),
        fieldRules=audit.get("fieldVersion"),
        library=audit.get("knowledge", {}).get("version"),
        mode=audit.get("mode", "not run"),
        online=audit.get("online", False),
        discovery=audit.get("discovery", False),
        inventory=audit.get("inventoryRev"),
        sourceInventory=audit.get("sourceInventoryRev", audit.get("inventoryRev")),
        summary=dict(summary, indexOnly=summary["authors"] - summary["withEvidence"]),
        coverage={
            k: coverage.get(k)
            for k in (
                "pending",
                "missingIds",
                "identityPending",
                "profiles",
                "identified",
                "pendingProfiles",
            )
        },
        **material_counts(records),
        batches=len(batches),
        cache=log.get("cached"),
        received=sum(len(b["requested"]) - len(b["missing"]) for b in batches),
        unattempted=len(log.get("unattempted", [])),
        missing={
            s: sum(len(b["missing"]) for b in batches if b["status"] == s)
            for s in ("partial", "limited", "timeout", "failed")
        },
        directions=[
            dict(
                number=n,
                state=d["state"],
                resolution="ambiguous"
                if d["state"] == "ambiguous"
                else "resolved"
                if len(d["aliases"]) > 1
                else "literal",
                queries=sum("error" not in q for q in d["queries"]),
                works=len(d["works"]),
                authors=d["independent"],
                overlap=d["intersection"],
                fieldConflicts=len(d.get("conflicts", [])),
                unqueried=len(d.get("unqueried", [])),
                pendingWorks=len(d.get("leads", {})),
            )
            for n, d in enumerate(audit.get("directions", []), 1)
        ],
    )


def material_counts(records):
    from collections import defaultdict

    works = defaultdict(list)
    counts = dict(
        notAttempted=0,
        withoutText=0,
        pdf=0,
        webText=0,
        unknownText=0,
        restricted=0,
        notAnalyzed=0,
        analysisFailed=0,
        analysisDone=0,
    )
    for (_, key), row in records.items():
        if row.get("kind") == "external":
            works[key].append(row)
    for rows in works.values():
        states = {r.get("status") for r in rows}
        if any(r.get("hasPDF") for r in rows):
            counts["pdf"] += 1
        elif any(r.get("textSource") for r in rows):
            counts["webText"] += 1
        else:
            if any(r.get("accessDenied") for r in rows):
                counts["restricted"] += 1
                counts["withoutText"] += 1
            elif states & {"no_link", "unsupported", "unreadable", "missing_material"}:
                counts["withoutText"] += 1
            elif not any(states):
                counts["notAttempted"] += 1
            else:
                counts["unknownText"] += 1
            continue
        counts[
            "analysisDone"
            if "ok" in states
            else "analysisFailed"
            if "failed" in states
            else "notAnalyzed"
        ] += 1
    return counts
