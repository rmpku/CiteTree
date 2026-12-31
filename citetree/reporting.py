"""Scoped views over one retrieval run. One source can cite several selected works."""
from collections import Counter
from contextlib import closing
import json
import hashlib
from citetree import insights
from citetree import dimensions


def settings(data):
    mode = (
        data.get("reportMode", "paper")
        if data.get("fullText") is True or data.get("authorStats") is True
        else "paper"
    )
    name = data.get("reportAuthor", "")
    if mode not in ("paper", "author"):
        raise ValueError("报告模式无效 / Invalid report mode")
    if mode == "author" and (
        not isinstance(name, str)
        or not 0 < len(name.strip()) <= 120
        or data.get("authorConfirmed") is not True
    ):
        raise ValueError("请填写汇总作者并确认所选论文归属 / Confirm authorship of the selected papers")
    return dict(
        **dimensions.settings(data),
        reportMode=mode,
        reportAuthor=name.strip() if mode == "author" else "",
    )


def choices(job):
    result = [(str(i), p["title"]) for i, p in enumerate(job.get("targets", []))]
    if job.get("reportMode") == "author":
        result.insert(0, ("author", job["reportAuthor"]))
    return result or [("all", job["target"])]


def filename(job, key):
    if key == "author":
        return "作者汇总报告.html"
    if key == "all" or len(job["targets"]) == 1:
        return "他引分析报告.html"
    return f"单篇报告-{int(key)+1:03}.html"


def snapshot(queue, job, rev=None):
    key = job.get("inventoryId")
    if not key or not queue.inventory:
        return None
    try:
        info, rows = queue.inventory.read({"id": key, "rev": rev}, all_rows=True, include_people=True)
    except ValueError:
        if queue.project or rev is not None:
            raise
        return None  # Detached legacy report
    return info, {(r["scope"], r["source"]): r for r in rows}


def locate(text, quote):
    """Return a unique, whitespace-insensitive match in original character offsets."""
    needle = "".join(quote.split())
    if not needle:
        return None
    offsets = [i for i, c in enumerate(text) if not c.isspace()]
    body = "".join(text.split())
    pos = body.find(needle)
    if pos < 0:
        return None
    if body.find(needle, pos + 1) >= 0:
        return "ambiguous"
    return offsets[pos], offsets[pos + len(needle) - 1] + 1


def attribution(item):
    relation = item.get("relation")
    if relation == "unrelated":
        return "other"
    if relation == "unknown" and item.get("unknownReason") in ("both", "attribution"):
        return "unknown"
    value = item.get("quoteTarget")
    if value in ("target", "other", "unknown"):
        return value
    if relation in ("external", "self") or item.get("unknownReason") == "author":
        return "target"
    return "unknown"


def display_quote(item):
    """One rendering contract for the browser, local project, print and Word."""
    quote = item.get("quote") or ""
    context = item.get("quoteContext") or quote
    match = locate(context, quote)
    if item.get("quoteLocation") == "ambiguous" or match == "ambiguous":
        item.update(quoteLocation="ambiguous", quoteParts=[context, "", ""], image="")
    elif (
        item.get("quoteLocation") == "missing"
        or not match
        or type(item.get("page")) is not int
        or item["page"] < 1
    ):
        item.update(quoteLocation="missing", quoteParts=[context, "", ""], image="")
    else:
        start, end = match
        item.update(
            quoteLocation="matched",
            quoteStart=start,
            quoteEnd=end,
            quoteParts=[context[:start], context[start:end], context[end:]],
        )
    item["displayQuote"] = context


def excerpt_key(item, scope, source):
    fields = [
        scope,
        source,
        item.get("target"),
        item.get("page"),
        item.get("quote"),
        item.get("quoteContext"),
        item.get("pdfSha256") or item.get("textSha256"),
    ]
    return hashlib.sha256(json.dumps(fields, ensure_ascii=False).encode()).hexdigest()


def eligible_alternative(other):
    return other.get("quoteTarget") == "target" and (
        other.get("relation") == "external"
        or (other.get("relation") == "unknown" and other.get("unknownReason") == "author")
    )


def effective(item, record):
    """Require a confirmed relationship, an exact location and a target-specific claim."""
    record = dict(record)
    if "modelRelation" in item and "modelSentiment" in item:
        item.update(relation=item["modelRelation"], sentiment=item["modelSentiment"])
    item.update(modelRelation=item.get("relation"), modelSentiment=item.get("sentiment"))
    kind = record["kind"]

    def check(candidate):
        display_quote(candidate)
        key = excerpt_key(candidate, record.get("scope"), record.get("source"))
        decision = record.get("quoteDecision") if record.get("quoteKey") == key else None
        target = decision or attribution(candidate)
        candidate.update(excerptKey=key, attribution=target, attributionReviewed=bool(decision))
        return (
            kind == "external"
            and candidate["quoteLocation"] == "matched"
            and target == "target"
            and not candidate.get("error")
        )

    eligible = check(item)
    # An unrelated excerpt cannot suppress an independently verified citation in this paper.
    if not eligible and kind == "external":
        for other in item.get("alternatives", []):
            candidate = dict(
                other,
                target=item.get("target"),
                pdfSha256=item.get("pdfSha256"),
                textSha256=item.get("textSha256"),
            )
            if eligible_alternative(candidate) and check(candidate):
                original = {
                    k: item.get(k) for k in ("quote", "page", "reason", "attribution", "quoteLocation")
                }
                item.update(
                    candidate,
                    discardedExcerpt=original,
                    modelRelation=other.get("relation"),
                    modelSentiment=other.get("sentiment"),
                    image=other.get("image", ""),
                )
                eligible = True
                break
    item["extraExcerpts"] = []
    if eligible:
        seen = {(item.get("page"), "".join(item["quote"].split()))}
        for other in item.get("alternatives", []):
            candidate = dict(
                other,
                target=item.get("target"),
                pdfSha256=item.get("pdfSha256"),
                textSha256=item.get("textSha256"),
            )
            if not eligible_alternative(candidate) or not check(candidate):
                continue
            key = (candidate["page"], "".join(candidate["quote"].split()))
            if key not in seen:
                seen.add(key)
                item["extraExcerpts"].append(
                    {
                        k: candidate.get(k)
                        for k in (
                            "quote",
                            "page",
                            "sentiment",
                            "theme",
                            "reason",
                            "excerptKey",
                            "quoteParts",
                        )
                    }
                )
    item.update(
        classification=kind,
        eligible=eligible,
        basis=record.get("basis"),
        relation="unknown" if kind == "external" and not eligible else kind,
    )
    if not eligible:
        item["sentiment"] = "unclear"


def counts(items):
    external = positive = 0
    for item in items:
        if item.get("relation") == "external":
            external += 1
            positive += int(item.get("sentiment") == "positive")
    return dict(external=external, positive=positive)


def sync_counts(queue, job, snap):
    if snap is not None:
        job.update(
            evidenceRules=3, inventoryRev=snap[0]["rev"], **counts(evidence_rows(queue, job, snap=snap))
        )


def outcomes_at(rev):
    if rev is None:
        return "(SELECT *,rowid AS seq FROM outcomes)"
    rev = int(rev)
    return f"""(SELECT *,rowid AS seq FROM outcomes WHERE first_rev<={rev}
                UNION ALL SELECT report,scope,source,status,item,first_rev,seq
                FROM outcome_history WHERE first_rev<={rev} AND last_rev>={rev})"""


def evidence_rows(queue, job, scope=None, images=False, snap=None):
    if snap is None:
        snap = snapshot(queue, job)
    table = outcomes_at(snap[0]["rev"] if snap else None)
    sql = f"SELECT scope,source,status,item,first_rev FROM {table} WHERE report=?"
    args = [job["id"]]
    if scope is not None:
        sql += " AND scope=?"
        args.append(scope)
    with closing(queue.db()) as db:
        for i, source, status, raw, first in db.execute(
            sql + " AND status IN ('ok','failed') ORDER BY seq", args
        ):
            item = json.loads(raw)
            if snap is not None:
                record = snap[1].get((i, source))
                if record is None or first < record["identity_rev"]:
                    continue
                item.update(
                    year=record["year"],
                    yearSource="review"
                    if record["yearOverride"]
                    else "manual"
                    if record["pdf"] == "manual"
                    else "index",
                )
                if record["pdf"] != "manual":
                    item["title"] = record["title"]
                effective(item, record)
            else:
                display_quote(item)
            if not snap:
                item.pop("extraExcerpts", None)
            if not snap and item["quoteLocation"] == "ambiguous":
                item.update(relation="unknown", sentiment="unclear", eligible=False)
            item.pop("alternatives", None)
            if not images:
                item["image"] = bool(item.get("image"))
            yield dict(item, source=source, scope=i)


def view(
    queue, job, key=None, en=False, images=False, *, snap=None, rev=None, preview=False, all_scopes=False
):
    options = {"all": job["target"]} if all_scopes else dict(choices(job))
    key = next(iter(options)) if key is None else str(key)
    if key not in options:
        raise ValueError("报告不存在 / Invalid report")
    scope = int(key) if key.isdigit() else None
    if snap is None:
        snap = snapshot(queue, job, rev)
    items = list(evidence_rows(queue, job, scope, images, snap))
    result = dict(job, items=items, view=key, views=options)
    if key == "author":
        result.update(
            target=("Author report · " if en else "作者汇总 · ") + options[key], authors=options[key]
        )
    if scope is not None:
        target = job["targets"][scope]
        result.update(target=target["title"], authors=target.get("authors", ""))
        if snap is None and len(job["targets"]) > 1:
            with closing(queue.db()) as db:
                states = Counter(
                    s
                    for s, in db.execute(
                        f"SELECT status FROM {outcomes_at(snap[0]['rev'] if snap else None)} WHERE report=? AND scope=?",
                        (job["id"], scope),
                    )
                )
            result.update(
                done=sum(states.values()),
                analyzed=states["ok"],
                failed=states["failed"],
                downloaded=sum(bool(r.get("url")) and not r.get("textSource") for r in items),
                reused=sum(r.get("pdfOrigin") in ("local", "project", "archive") for r in items),
                unavailable=sum(states.values()) - states["ok"] - states["failed"],
            )
    records = {}
    result.update(counts(items))
    if snap is not None:
        result["inventoryRev"] = snap[0]["rev"]
        result["incomplete"] = snap[0]["state"] != "done"
        scopes = [s for i, s in enumerate(snap[0]["scopes"]) if scope is None or i == scope]
        result["searchCount"] = sum(s.get("count") or 0 for s in scopes)
        result["searchTotal"] = (
            sum(s["total"] for s in scopes) if all(type(s.get("total")) == int for s in scopes) else None
        )
        if result.get("reading", {}).get("rev") != result["inventoryRev"]:
            result.pop("reading", None)
        result["appendix"] = queue.report_appendix(job, en, scope, records, snap=snap, preview=preview)
        if rev is not None or (scope is not None and len(job["targets"]) > 1):
            states = Counter(r["status"] for r in records.values() if r["status"])
            done = sum(states.values())
            result.update(
                done=done,
                analyzed=states["ok"],
                failed=states["failed"],
                unavailable=done - states["ok"] - states["failed"],
                downloaded=sum(bool(r.get("url")) and not r.get("textSource") for r in items),
                reused=sum(r.get("pdfOrigin") in ("local", "project", "archive") for r in items),
            )
            result["total"] = result["done"] + sum(
                not r["status"] and r["kind"] in ("external", "unknown") for r in records.values()
            )
    if preview:
        return dict(
            html=insights.build(queue, result, records, en, preview=True),
            view=key,
            views=options,
            revision=result.get("inventoryRev"),
        )
    result["insights"] = insights.build(queue, result, records, en)
    return result
