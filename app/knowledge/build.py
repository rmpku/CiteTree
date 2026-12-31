"""Rebuild public seed files from saved OpenAlex responses and a Wikidata result."""
import json, hashlib, sys, re
from datetime import datetime
from pathlib import Path
from collections import defaultdict

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from citetree import experts
from citetree import dimensions


def build(src, version):
    groups = defaultdict(list)
    for page in sorted(src.glob("p[0-9]*.json")):
        for a in json.loads(page.read_text())["results"]:
            topics = [t for t in a["topics"] if t["field"]["id"].endswith("/17")]
            if not topics or a["topics"][0] != topics[0]:
                continue
            groups["computer-science"].append(
                dict(
                    kind="index",
                    aid=a["id"].split("/")[-1],
                    name=a["display_name"],
                    orcid=a["orcid"] or "",
                    h=a["summary_stats"]["h_index"],
                    topics=[t["display_name"] for t in topics],
                    source=a["id"],
                )
            )
    for row in json.loads((src / "awards.json").read_text())["results"]["bindings"]:
        r = {
            k: v["value"].split("/")[-1] if k in ("person", "award") else v["value"]
            for k, v in row.items()
        }
        if re.fullmatch("Q[0-9]+", r["personLabel"]):
            continue
        groups["global"].append(
            dict(
                kind="lead",
                name=r["personLabel"],
                aid=r.get("oa", ""),
                orcid="https://orcid.org/" + r["orcid"] if r.get("orcid") else "",
                dblp=r.get("dblp", ""),
                role={"Q185667": "Turing Award", "Q18748039": "ACM Fellow"}[r["award"]],
                year=r.get("year", "")[:4],
                source="https://www.wikidata.org/wiki/" + r["person"] + "#P166",
            )
        )
    base, _ = dimensions.catalog()

    def fact(pack, aid, bio, oid=""):
        groups[pack].append(
            dict(
                kind="credential",
                aid=aid,
                name=bio[0],
                org=bio[1],
                role=bio[2],
                source=bio[3],
                orcid="https://orcid.org/" + oid if oid else "",
            )
        )

    for aid, bio in base["profiles"].items():
        fact("computer-science", aid, bio)
    for aid, bio in experts.ANCHORS.items():
        fact("optics", aid, bio, bio[4])
    fact(
        "optics",
        "A5100331746",
        ["Xü Liu", "Zhejiang University", "Optica Fellow · 2017", experts.OPTICA.format(2017)],
        experts.ALIASES["A5100331746"][2],
    )
    for aid, org in [
        ("A5086198262", "Université de Montréal"),
        ("A5108093963", "University of Toronto"),
        ("A5001226970", "New York University"),
    ]:
        a = next(x for x in groups["computer-science"] if x["aid"] == aid)
        fact(
            "global",
            aid,
            [
                a["name"],
                org,
                "ACM A.M. Turing Award · 2018",
                "https://awards.acm.org/binaries/content/assets/press-releases/2019/march/turing-award-2018.pdf",
            ],
            a["orcid"].split("/")[-1],
        )
    manifest = dict(
        version=version, updated=datetime.now().astimezone().isoformat(timespec="seconds"), files={}
    )
    for group, records in groups.items():
        rows = sorted(set(json.dumps(r, ensure_ascii=False, sort_keys=True) for r in records))
        content = ("".join(x + "\n" for x in rows)).encode()
        (ROOT / (group + ".jsonl")).write_bytes(content)
        manifest["files"][group] = dict(rows=len(rows), sha256=hashlib.sha256(content).hexdigest())
    (ROOT / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    build(Path(sys.argv[1]), sys.argv[2])
