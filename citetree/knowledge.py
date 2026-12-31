"""Versioned public evidence, independent of private project caches."""
from pathlib import Path
from functools import lru_cache
from datetime import datetime, timedelta
from collections import defaultdict, Counter
import json, hashlib, re
from citetree import discovery

ROOT = Path(__file__).resolve().parents[1] / "knowledge"


@lru_cache(maxsize=1)
def catalog():
    meta = json.loads((ROOT / "manifest.json").read_bytes())
    records = []
    for pack, info in sorted(meta["files"].items()):
        if not re.fullmatch("[a-z-]+", pack):
            raise ValueError(pack)
        content = (ROOT / (pack + ".jsonl")).read_bytes()
        if (
            hashlib.sha256(content).hexdigest() != info["sha256"]
            or len(content.splitlines()) != info["rows"]
        ):
            raise ValueError(pack)
        for line in content.splitlines():
            r = json.loads(line)
            if (
                r["kind"] not in ("index", "lead", "credential")
                or not r["source"].startswith("https://")
                or not r["name"]
            ):
                raise ValueError(pack)
            if r["kind"] != "lead" and not re.fullmatch("A[0-9]+", r["aid"]):
                raise ValueError(pack)
            if r["kind"] == "credential" and not (r["org"] and r["role"]):
                raise ValueError(pack)
            records.append(dict(r, pack=pack))
    return meta, records


def fingerprint():
    return hashlib.sha256(
        json.dumps(["sorted-packs-v2", catalog()[0]], sort_keys=True).encode()
    ).hexdigest()


def orcid(value):
    raw = re.sub(
        r"^(?:https?://)?(?:www[.])?orcid[.]org/", "", str(value or "").strip().rstrip("/"), flags=re.I
    ).upper()
    return raw if re.fullmatch(r"[0-9]{4}-[0-9]{4}-[0-9]{4}-[0-9]{3}[0-9X]", raw) else ""


def disagree(a, b):
    return bool(a and b and (orcid(a) or a) != (orcid(b) or b))


@lru_cache(maxsize=1)
def registry(digest):
    ids = defaultdict(list)
    for r in catalog()[1]:
        if r["aid"] and r["kind"] != "lead" and orcid(r["orcid"]):
            ids[r["aid"]].append((r["orcid"], r["source"]))
    return ids


def conflicts(people, profiles):
    result = {}
    index = registry(fingerprint())
    for aid, entries in people.items():
        evidence = defaultdict(set)
        for value, source in [
            *((e.get("orcid"), str(e.get("source") or "?")) for e in entries),
            ((profiles.get(aid) or {}).get("orcid"), "OpenAlex/" + aid),
            *index.get(aid, []),
        ]:
            if oid := orcid(value):
                evidence[oid].add(source)
        names = defaultdict(set)
        for e in entries:
            if discovery.norm(e.get("name")):
                names[discovery.norm(e["name"])].add(str(e.get("source") or "?"))
        if len(names) > 1 and not (len(evidence) == 1 and all(orcid(e.get("orcid")) for e in entries)):
            for name, sources in names.items():
                evidence["name/" + name].update(sources)
        if len(evidence) > 1:
            result[aid] = {k: sorted(v) for k, v in sorted(evidence.items())}
    return result


def select(db, people):
    meta, records = catalog()
    digest = fingerprint()
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS public_version (digest TEXT PRIMARY KEY)")
        db.execute(
            "CREATE TABLE IF NOT EXISTS public_keys (key TEXT, pos INTEGER, PRIMARY KEY(key,pos))"
        )
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM public_version WHERE digest=?", (digest,)).fetchone():
            db.execute("DELETE FROM public_keys")
            db.execute("DELETE FROM public_version")
            db.executemany(
                "INSERT INTO public_keys VALUES (?,?)",
                (
                    (key, i)
                    for i, r in enumerate(records)
                    for key in ([r["aid"]] if r["aid"] else ["name:" + discovery.norm(r["name"])])
                ),
            )
            db.execute("INSERT INTO public_version VALUES (?)", (digest,))
        result = defaultdict(list)
        blocked = conflicts(people, {})
        for aid, items in people.items():
            if aid in blocked:
                continue
            keys = {aid, *("name:" + discovery.norm(e["name"]) for e in items)}
            for key in sorted(keys):
                for (pos,) in db.execute("SELECT pos FROM public_keys WHERE key=?", (key,)):
                    r = records[pos]
                    if all(compatible(r, e) for e in items):
                        result[aid].append(pos)
    return dict(result)


def compatible(r, e):
    return discovery.norm(r["name"]) == discovery.norm(e["name"]) and not (
        disagree(r["orcid"], e.get("orcid"))
    )


def prefill(selection, profiles):
    meta, records = catalog()
    if (
        not timedelta(0)
        <= datetime.now().astimezone() - datetime.fromisoformat(meta["updated"])
        < timedelta(days=30)
    ):
        return
    for aid, indices in selection.items():
        for i in indices:
            r = records[i]
            if r["kind"] == "index" and aid not in profiles:
                profiles[aid] = dict(
                    id=r["source"],
                    display_name=r["name"],
                    orcid=r["orcid"],
                    summary_stats=dict(h_index=r["h"]),
                    publicVersion=meta["version"],
                    fetchedAt=int(datetime.fromisoformat(meta["updated"]).timestamp()),
                )


def audit(selection, people, profiles, fields):
    meta, records = catalog()
    found = defaultdict(list)
    gaps = Counter()
    blocked = conflicts(people, profiles)
    for aid, items in people.items():
        p = profiles.get(aid, {})
        entry = dict(name=p.get("display_name"), orcid=p.get("orcid"))
        for pos in [] if aid in blocked else selection.get(aid, []):
            r = records[pos]
            if p and (str(p.get("id")).split("/")[-1] != aid or not compatible(r, entry)):
                continue
            if r["kind"] == "credential" and not any(
                r["org"] in e["orgs"]
                and (
                    not r["orcid"] or orcid(r["orcid"]) in (orcid(e.get("orcid")), orcid(entry["orcid"]))
                )
                for e in items
            ):
                continue
            found[aid].append(pos)
        if not any(records[i]["kind"] == "credential" for i in found.get(aid, [])):
            gaps.update(set(t for e in items for t in e["topics"]) or set(fields))
    return dict(
        version=meta["version"],
        digest=fingerprint(),
        matches=dict(found),
        conflicts=blocked,
        gaps=sorted(gaps.items(), key=lambda x: (-x[1], x[0]))[:5],
    )


def extensions(people, profiles, facts, known, threshold):
    """Rank local leads only. An extension cannot create a verified credential."""
    todo = []
    for aid in sorted(people.keys() - known):
        entries = people[aid]
        p = profiles.get(aid, {})
        h = (p.get("summary_stats") or {}).get("h_index")
        if (
            p
            and str(p.get("id")).split("/")[-1] != aid
            or p
            and not all(
                discovery.norm(e["name"]) == discovery.norm(p.get("display_name"))
                and not (disagree(e["orcid"], p.get("orcid")))
                for e in entries
            )
        ):
            continue
        count = len({e["source"] for e in entries})
        award = any(r["kind"] == "lead" for r in facts.get(aid, []))
        if award or isinstance(h, int) and h >= threshold or count >= 2:
            todo.append(
                dict(
                    aid=aid,
                    h=h,
                    works=count,
                    award=award,
                    topics=sorted({t for e in entries for t in e["topics"]}),
                )
            )
    return sorted(todo, key=lambda x: (-int(x["award"]), -x["works"], -(x["h"] or 0), x["aid"]))


def resolved(audit):
    if not audit or audit.get("digest") != fingerprint():
        return {}
    records = catalog()[1]
    return {
        aid: [
            records[i]
            for i in indices
            if type(i) == int and 0 <= i < len(records) and records[i]["aid"] in ("", aid)
        ]
        for aid, indices in audit["matches"].items()
    }


def bio(config, aid, name, orgs, oid):
    if aid in config.get("conflicts", {}):
        return None
    for r in config.get("publicFacts", {}).get(aid, []):
        if r["kind"] == "credential" and r["org"] in orgs and compatible(r, dict(name=name, orcid=oid)):
            return [r["name"], r["org"], r["role"], r["source"]]
    return config["profiles"].get(aid)


if __name__ == "__main__":
    meta, records = catalog()
    print(meta["version"], Counter(r["kind"] for r in records))
