"""Use the running loopback service. No submission on startup."""
import argparse, json, sys
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

URL = "http://127.0.0.1:18763"
VERSION = (Path(__file__).resolve().parents[1] / "citetree/VERSION").read_text().strip()


def call(endpoint, payload=None):
    req = Request(
        URL + "/" + endpoint,
        None if payload is None else json.dumps(payload).encode(),
        headers={"Origin": URL, "Content-Type": "application/json"},
    )
    with urlopen(req, timeout=60) as response:
        return json.load(response)


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(required=True, dest="action")
    subs.add_parser("check")
    submit = subs.add_parser("submit")
    submit.add_argument("paper", help="DOI or unique title")
    submit.add_argument("--mode", choices=["inventory", "authors", "full"], default="inventory")
    submit.add_argument("--field", default="")
    submit.add_argument("--provider", choices=["Codex", "API"], default="Codex")
    subs.add_parser("status").add_argument("id")
    args = parser.parse_args()
    version = call("version")
    if version != {"name": "CiteTree", "version": VERSION}:
        raise ValueError("Wrong local service or version")
    if args.action == "check":
        return version
    if args.action == "submit":
        result = call("search", dict(mode="paper", term=args.paper))
        if not result.get("autoAdd") or len(result["rows"]) != 1:
            raise ValueError("No unique match. Supply a DOI.")
        return call(
            "submit",
            dict(
                papers=result["rows"],
                auto=True,
                fullText=args.mode == "full",
                authorStats=args.mode != "inventory",
                model=args.provider,
                fieldSearch=bool(args.field),
                researchField=args.field,
                discipline="",
            ),
        )
    tasks = call("tasks", {})
    row = next((j for j in tasks if j["id"] == args.id), None)
    if not row:
        raise ValueError("Unknown task ID")
    inv = row.get("inventoryId") or row["id"]
    return [
        dict(
            {
                k: j[k]
                for k in (
                    "id",
                    "inventoryId",
                    "state",
                    "phase",
                    "done",
                    "total",
                    "count",
                    "failed",
                    "incomplete",
                    "notices",
                    "fullTextIssue",
                    "saveWarning",
                )
                if k in j
            },
            relativeFolder="分析项目/" + j.get("folder", ""),
        )
        for j in tasks
        if (j.get("inventoryId") or j["id"]) == inv
    ]


if __name__ == "__main__":
    try:
        print(json.dumps(run(), ensure_ascii=False))
    except (HTTPError, OSError, ValueError) as e:
        print(json.dumps(dict(error=str(e)), ensure_ascii=False), file=sys.stderr)
        sys.exit(1)
