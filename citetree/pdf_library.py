"""Reuse verified open PDFs without tying a report's lifetime to another project."""
from collections import defaultdict
from contextlib import closing
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import threading
from urllib.parse import unquote

from citetree import discovery


def doi_key(value):
    doi = str(value or "").strip().casefold()
    if doi.startswith(("https://", "http://")):
        doi = unquote(doi).casefold()
    doi = re.sub(r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", "", doi)
    return doi if re.fullmatch(r"10\.[0-9]{4,9}/\S+", doi) else ""


def old_dois(folder):
    """Older project sidecars stored only the download URL and hash."""
    db = folder / "分析结果" / "inventory.sqlite3"
    if db.is_file() and not db.is_symlink():
        try:
            with closing(sqlite3.connect(db.as_uri() + "?mode=ro&immutable=1", uri=True)) as con:
                return {
                    source: doi_key(doi)
                    for source, doi in con.execute(
                        "SELECT source,doi FROM records WHERE doi IS NOT NULL AND doi<>''"
                    )
                }
        except sqlite3.Error:
            pass
    return {}


def read_info(path):
    if path.is_symlink() or not path.is_file():
        return {}
    try:
        obj = json.loads(path.read_text(encoding="utf8"))
        return obj if isinstance(obj, dict) else {}
    except (OSError, ValueError):
        return {}


class PdfLibrary:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.archive = self.root.parent / "已归档项目"
        self.lock = threading.RLock()
        self.index = None

    def register(self, folder, source, doi, url):
        if self.index is not None:
            self.index[source][folder, source] = doi
            if isinstance(url, str) and discovery.allowed(url):
                self.index[url][folder, source] = doi
            if doi:
                self.index[doi][folder, source] = doi

    def scan(self):
        self.index = defaultdict(dict)
        for root in (self.root, self.archive):
            if root.is_symlink() or not root.is_dir():
                continue
            try:
                folders = sorted(root.iterdir())
            except OSError:
                continue
            for folder in folders:
                data = folder / "分析结果"
                if folder.is_symlink() or data.is_symlink() or (folder / "论文全文").is_symlink():
                    continue
                if read_info(folder / "项目配置.json").get("format") != "CiteTree/1":
                    continue
                old = None
                for path in data.glob("W*.json"):
                    if not re.fullmatch(r"W[0-9]+", path.stem):
                        continue
                    info = read_info(path)
                    if not info:
                        continue
                    if "doi" not in info and old is None:
                        old = old_dois(folder)
                    self.register(
                        folder,
                        path.stem,
                        doi_key(info.get("doi")) or (old or {}).get(path.stem, ""),
                        info.get("url"),
                    )

    def candidates(self, folder, source, doi, urls):
        if self.index is None:
            self.scan()
        matches = dict(self.index.get(source, {}))
        if doi:
            matches.update(self.index.get(doi, {}))
        for url in urls:
            matches.update(self.index.get(url, {}))
        matches.setdefault((folder, source), "")
        # Prefer this project, then other active projects, then archived copies.
        for (base, key), saved in sorted(
            matches.items(),
            key=lambda pair: (
                pair[0][0] != folder,
                pair[0][0].parent == self.archive,
                pair[0][1] != source,
            ),
        ):
            if doi and saved and doi != saved:
                continue
            yield base, key, saved

    def acquire(self, project, source, urls, read_pdf, write_file, errors=None, doi="", receipt=None):
        if not re.fullmatch(r"W[0-9]+", source):
            raise ValueError("Invalid work ID")
        doi = doi_key(doi)
        folder = project.folder
        receipt = {} if receipt is None else receipt

        def save(url, raw, origin="download", prior_doi="", digest=None):
            digest = digest or hashlib.sha256(raw).hexdigest()
            receipt.update(pdfOrigin=origin, pdfSha256=digest)
            if origin == "local":
                return
            try:
                dest = folder / "论文全文"
                if dest.is_symlink() or project.data.is_symlink():
                    raise OSError("Linked project directories")
                meta = dict(url=url, sha256=digest, doi=doi or prior_doi)
                write_file(dest / (source + ".pdf"), raw)
                write_file(project.data / (source + ".json"), json.dumps(meta))
                self.register(folder, source, meta["doi"], url)
            except OSError:
                project.warning = True
                project.log("PDF 保存失败", source=source)

        # Projects share one analysis worker. Keep the lookup and save atomic for other callers too.
        with self.lock:
            for base, key, saved in self.candidates(folder, source, doi, urls):
                directory = base / "论文全文"
                data = base / "分析结果"
                path = directory / (key + ".pdf")
                if any(p.is_symlink() for p in (base.parent, base, directory, data, path)):
                    continue
                meta = read_info(data / (key + ".json"))
                url = meta.get("url")
                known = doi_key(meta.get("doi")) or saved
                if (
                    not isinstance(url, str)
                    or not discovery.allowed(url)
                    or (doi and known and doi != known)
                ):
                    continue
                if key != source and url not in urls and (not doi or doi != known):
                    continue
                try:
                    if not path.is_file() or path.stat().st_size > discovery.MAX_BYTES:
                        continue
                    raw = path.read_bytes()
                    if not raw.startswith(b"%PDF-") or hashlib.sha256(raw).hexdigest() != meta.get(
                        "sha256"
                    ):
                        project.log("跳过校验失败的 PDF", source=source, previous=key)
                        continue
                    parsed = read_pdf(raw)
                except Exception as exc:
                    project.log("跳过不可读的 PDF", source=source, previous=key, reason=type(exc).__name__)
                    continue
                origin = (
                    "local"
                    if base == folder and key == source
                    else ("archive" if base.parent == self.archive else "project")
                )
                save(url, raw, origin, known, meta["sha256"])
                project.log("复用 PDF", source=source, previous=key, origin=origin, folder=base.name)
                return url, parsed
            if not urls:
                return None
            return discovery.read_open_pdf(urls, read_pdf, save, errors)
