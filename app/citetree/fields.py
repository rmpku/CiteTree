"""Direction discovery is separate from the citing inventory. Never infer an honor here."""
from collections import defaultdict
from datetime import datetime
import hashlib, json, re
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from citetree import dimensions, discovery, knowledge, inventory

VERSION = "fields-2"
SOURCES = {
    "Wikidata": ["aliases"],
    "OpenAlex": ["works", "topics", "authors"],
    "registry": ["credentials"],
}


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def wiki(**params):
    url = "https://www.wikidata.org/w/api.php?" + urlencode(dict(format="json", **params))
    with urlopen(
        Request(url, headers={"User-Agent": "CiteTree/1.5 (academic bibliography)"}), timeout=7
    ) as stream:
        data = json.load(stream)
        if "error" in data:
            raise ValueError("alias lookup")
        return data


def translations(term):
    data = wiki(action="wbsearchentities", search=term, language="zh", uselang="zh", limit=5)
    ids = [
        r["id"]
        for r in data["search"]
        if dimensions.normalize(r.get("label", "")) == dimensions.normalize(term)
        and re.fullmatch(r"Q\d+", r["id"])
    ]
    if not ids:
        # A short alias completion is a search hint only, never an identity check.
        ids = [
            r["id"]
            for r in data["search"]
            if r.get("match", {}).get("type") == "alias"
            and r["match"]["text"].startswith(term)
            and len(r["match"]["text"]) <= len(term) + 2
            and re.fullmatch(r"Q\d+", r["id"])
        ]
    if not ids:
        return {}
    entities = wiki(action="wbgetentities", ids="|".join(ids), props="labels", languages="en")[
        "entities"
    ]
    return {k: v["labels"]["en"]["value"] for k, v in entities.items() if "en" in v.get("labels", {})}


def specs(job):
    result = {}
    for k in ("researchField", "discipline"):
        for text in re.split("[,，;；、]", job.get(k, "")):
            text = text.strip()
            if not text:
                continue
            positive, *negative = text.split("!")
            words = [w.strip() for w in positive.split("=") if w.strip()]
            if not words:
                continue
            term = words[0]
            fixed = next(
                (
                    g
                    for g in dimensions.RULES["fields"]
                    if dimensions.normalize(term) in map(dimensions.normalize, g)
                ),
                [],
            )
            aliases = list(dict.fromkeys(words + list(fixed)))
            result.setdefault(
                dimensions.normalize(term),
                dict(
                    raw=text,
                    name=term,
                    aliases=aliases,
                    exclude=[x.strip() for x in negative if x.strip()],
                    confirmed=len(words) > 1,
                ),
            )
    return list(result.values())


def exact(word, texts):
    word = dimensions.normalize(word)
    pattern = re.escape(word)
    if not re.search("[一-鿿]", word):
        pattern = r"(?<![a-z0-9])" + pattern + r"(?![a-z0-9])"
    return any(re.search(pattern, dimensions.normalize(x)) for x in texts if isinstance(x, str))


def match(d, texts):
    if any(exact(x, texts) for x in d["exclude"]):
        return ""
    if d.get("state") == "ambiguous":
        return ""
    return next(
        (
            x
            for x in d["aliases"]
            if exact(x, texts)
            and not (re.fullmatch("[A-Z]{1,5}", x) and (not d["confirmed"] or x == d["name"]))
        ),
        "",
    )


def discover(job, stop, previous, project=None):
    from citetree import experts
    from contextlib import closing
    import sqlite3

    def query(source, params, fetch):
        nonlocal budget
        key = "field-v1:" + digest([source, params])
        if project:
            try:
                with closing(experts.library(project)) as db:
                    saved = experts.get(db, key)
                    if saved is not None:
                        return saved
            except (sqlite3.Error, ValueError):
                pass
        budget -= 1
        value = fetch()
        if project and value:
            try:
                with closing(experts.library(project)) as db, db:
                    experts.put(db, key, value)
            except sqlite3.Error:
                pass
        return value

    online = job.get("fieldSearch") and job.get("authorOnline", True)
    budget = 12
    result = []
    old = {d["raw"]: d for d in previous}
    wiki_available = True
    for spec in specs(job):
        prior = old.get(spec["raw"], {})
        if (
            online
            and prior
            and (datetime.now().astimezone() - datetime.fromisoformat(prior["updated"])).days < 30
            and prior.get("version") == VERSION
            and prior["state"] in ("complete", "partial")
            and not prior["errors"]
            and not job.get("refreshFields")
        ):
            result.append(prior)
            continue
        d = dict(
            spec,
            version=VERSION,
            id=digest(spec),
            updated=datetime.now().astimezone().isoformat(timespec="seconds"),
            queries=[],
            errors=[],
            branches={},
            works={},
            state="local",
        )
        result.append(d)
        if not online:
            continue
        if budget <= 0 or stop.is_set():
            d["unqueried"] = list(d["aliases"])
            d["state"] = "unattempted"
            continue
        term = d["name"]
        if wiki_available and len(d["aliases"]) == 1 and re.search("[一-鿿]", term):
            try:
                choices = query("Wikidata", term, lambda: translations(term))
                d["branches"] = choices
                if len(choices) == 1:
                    d["aliases"].extend(choices.values())
            except Exception as e:
                d["errors"].append("Wikidata/" + str(getattr(e, "code", type(e).__name__)))
                if getattr(e, "code", 0) == 429:
                    wiki_available = False
        elif not wiki_available and len(d["aliases"]) == 1 and re.search("[一-鿿]", term):
            d["errors"].append("Wikidata/limited")
        if (len(d["branches"]) > 1 or re.fullmatch("[A-Z]{1,5}", term)) and len(d["aliases"]) == 1:
            d["state"] = "ambiguous"
            continue
        terms = list(
            dict.fromkeys(
                [
                    *d["aliases"],
                    *job.get("targetTopics", []),
                    *[t.get("title", "") for t in job.get("targets", [])],
                ]
            )
        )
        terms = [t for t in terms if t and not re.fullmatch("[A-Z]{1,5}", t)]
        if not terms:
            d["state"] = "ambiguous"
            continue
        d.update(planned=terms, leads={}, returned=0)
        more = False
        for q in terms[:4]:
            if budget <= 0 or stop.is_set():
                more = True
                break
            cursor = True
            for page in range(2):
                if budget <= 0 or stop.is_set():
                    more = True
                    break
                trace = dict(term=q, page=page + 1, new=0, newAuthors=0)
                d["queries"].append(trace)
                try:
                    params = {
                        "search": q,
                        "per_page": 25,
                        "page": page + 1,
                        "select": "id,title,doi,publication_year,authorships,topics,primary_location",
                    }
                    data = query("OpenAlex", params, lambda: discovery.openalex("works", params))
                    prior_authors = {a["id"] for w in d["works"].values() for a in w["authors"]}
                    trace.update(returned=len(data["results"]), filtered=defaultdict(int))
                    d["returned"] += trace["returned"]
                    for work in data["results"]:
                        key = work["id"].split("/")[-1]
                        topics = {x["id"]: x["display_name"] for x in work.get("topics") or []}
                        basis = match(d, [work.get("title"), *topics.values()])
                        if not re.fullmatch(r"W\d+", key) or key in d["works"]:
                            trace["filtered"]["duplicate_or_invalid"] += 1
                            continue
                        if not basis:
                            if any(
                                exact(x, [work.get("title"), *topics.values()]) for x in d["exclude"]
                            ):
                                trace["filtered"]["excluded"] += 1
                            else:
                                trace["filtered"]["unconfirmed"] += 1
                                d["leads"][key] = dict(
                                    term=q, title=work.get("title") or "", topics=topics
                                )
                            continue
                        p = inventory.authors(work)
                        d["works"][key] = dict(
                            basis=basis,
                            title=work.get("title"),
                            year=work.get("publication_year"),
                            venue=discovery.outlet(work)["name"],
                            topics=topics,
                            authors=[
                                dict(
                                    id=a.split("/")[-1],
                                    name=p["names"][i],
                                    orcid=p["orcids"][i],
                                    orgs=p["institutions"][i],
                                )
                                for i, a in enumerate(p["ids"])
                                if a
                            ],
                        )
                        trace["new"] += 1
                    trace["newAuthors"] = len(
                        {a["id"] for w in d["works"].values() for a in w["authors"]} - prior_authors
                    )
                    cursor = data["meta"].get("count", 0) > 25 * (page + 1) or data["meta"].get(
                        "next_cursor"
                    )
                    if not cursor:
                        break
                except Exception as e:
                    trace["error"] = str(getattr(e, "code", type(e).__name__))
                    d["errors"].append("OpenAlex/" + trace["error"])
                    if getattr(e, "code", 0) == 429:
                        budget = 0
                    break
            if cursor:
                more = True
            if (
                d["works"]
                and (q != term or len(d["aliases"]) == 1)
                or d["errors"]
                and d["errors"][-1].startswith("OpenAlex")
            ):
                break
        d["unqueried"] = [t for t in terms if not any(q["term"] == t for q in d["queries"])]
        d["state"] = (
            "partial"
            if d["errors"] or more or (len(terms) > 4 and len({q["term"] for q in d["queries"]}) >= 4)
            else "complete"
            if d["works"]
            else "pending"
            if d["leads"]
            else "filtered"
            if d["returned"]
            else "empty"
        )
    return result


def link(directions, rows, people, blocked, profiles=None):
    from citetree.priority import author_id

    # Compare all fields together, keeping independent conflicts away from verified bylines.
    profiles = profiles or {}
    observed = defaultdict(set)
    variants = defaultdict(set)
    registry = knowledge.registry(knowledge.fingerprint())
    anchors = defaultdict(set)
    for d in directions:
        for w in d["works"].values():
            for p in w["authors"]:
                aid = author_id(p["id"])
                if not aid:
                    continue
                if oid := knowledge.orcid(p["orcid"]):
                    observed[aid].add(oid)
                variants[aid].add(discovery.norm(p["name"]))
                for raw in [
                    profiles.get(aid, {}).get("orcid"),
                    *[e.get("orcid") for e in people.get(aid, [])],
                    *[v for v, _ in registry.get(aid, [])],
                ]:
                    if oid := knowledge.orcid(raw):
                        anchors[aid].add(oid)
    for d in directions:
        evidence = defaultdict(list)
        independent = set()
        collisions = set()
        rejected = set()
        identities = defaultdict(set)
        orcids = defaultdict(set)
        for key, work in d["works"].items():
            for person in work["authors"]:
                aid = author_id(person["id"])
                if not aid:
                    continue
                known = anchors[aid]
                oid = knowledge.orcid(person["orcid"])
                if (
                    len(known) > 1
                    or (known and oid and oid not in known)
                    or (len(observed[aid]) > 1 and (not known or not oid))
                    or (len(variants[aid]) > 1 and not (known and oid in known))
                ):
                    rejected.add(aid)
                    continue
                independent.add(aid)
                if oid := knowledge.orcid(person["orcid"]):
                    orcids[aid].add(oid)
                identities[aid].add(discovery.norm(person["name"]))
                if any(
                    (
                        discovery.norm(e["name"]) != discovery.norm(person["name"])
                        and not (oid and oid == knowledge.orcid(e["orcid"]))
                    )
                    or knowledge.disagree(e["orcid"], person["orcid"])
                    for e in people.get(aid, [])
                ):
                    collisions.add(aid)
                evidence[aid].append([key, work["basis"], "OpenAlex"])
        for (_, key), row in rows.items():
            p = row["people"]
            basis = match(d, [row["title"], *p.get("topics", [])])
            if not basis:
                continue
            for raw in p.get("ids", []):
                aid = author_id(raw)
                if aid:
                    evidence[aid].append([key, basis, row["kind"]])
        collisions.update(a for a, n in identities.items() if len(n) > 1)
        collisions.update(a for a, v in orcids.items() if len(v) > 1)
        excluded = collisions | set(blocked)
        d.update(
            evidence={a: v for a, v in evidence.items() if a not in excluded},
            conflicts=sorted(collisions | rejected),
            independent=len(independent - excluded),
            intersection=len((independent - excluded) & people.keys()),
        )


def matched(directions, value, texts):
    selected = {dimensions.normalize(x) for x in re.split("[,，;；、]", value or "")}
    relevant = [d for d in directions if dimensions.normalize(d["raw"]) in selected]
    if not relevant:
        return dimensions.matches(value, texts)
    return next((hit for d in relevant if (hit := match(d, texts))), "")
