"""Fallback for open articles. No browser, remote scripts, or arbitrary landing pages."""
from html.parser import HTMLParser
from itertools import islice
import hashlib
import json
import re
from urllib.parse import urlencode
from urllib.request import Request, build_opener
from xml.etree import ElementTree as ET

from citetree import discovery

BASE = "https://www.ebi.ac.uk/europepmc/webservices/rest/"
LIMIT = 8 * 1024 * 1024


def read(url):
    if not discovery.allowed(url):
        raise ValueError("Unlisted article host")
    with build_opener(discovery.PaperRedirect()).open(
        Request(url, headers=discovery.HEADERS), timeout=9
    ) as response:
        raw = response.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError("Article too large")
    return raw.decode("utf-8-sig")


def clean(text):
    return " ".join(text.split())


class Publisher(HTMLParser):
    def __init__(self):
        super().__init__()
        self.meta, self.body, self.refs = {}, [], []
        self.article = self.bibliography = False
        self.block = None

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        if tag == "meta" and attr.get("name", "").startswith("citation_"):
            self.meta[attr["name"]] = attr.get("content", "")
        if tag == "article":
            self.article = True
        if not self.article:
            return
        if attr.get("id") == "html-references_list":
            self.bibliography = True
        if self.block:
            if tag == self.block:
                self.depth += 1
            return
        if self.bibliography and tag == "li" and attr.get("data-content"):
            self.buf = [attr["data-content"] + " "]
        elif not self.bibliography and tag == "div" and "html-p" in attr.get("class", "").split():
            self.buf = []
        else:
            return
        self.block, self.depth = tag, 1

    def handle_data(self, data):
        if self.block:
            self.buf.append(data)

    def handle_endtag(self, tag):
        if tag == "article":
            self.article = False
        if tag == self.block:
            self.depth -= 1
            if not self.depth:
                (self.refs if self.bibliography else self.body).append(clean("".join(self.buf)))
                self.block = None


def parse(raw, doi, title, fmt):
    if fmt == "HTML":
        raw = re.sub(r"<(script|style)\b.*?</\1>", " ", raw, flags=re.I | re.S)
        parser = Publisher()
        parser.feed(raw)
        meta = parser.meta
        real, name = meta["citation_doi"], meta["citation_title"]
        body, refs = parser.body, parser.refs
    else:
        if "<!ENTITY" in raw.upper():
            raise ValueError("XML entities")
        doc = ET.fromstring(raw)
        meta = doc.find("./front/article-meta")
        real = meta.findtext("article-id[@pub-id-type='doi']")
        text = lambda e: clean("".join(e.itertext()))
        name = text(meta.find("title-group/article-title"))
        body = [text(p) for p in doc.findall("./body//p")]
        refs = [text(r) for r in doc.findall("./back/ref-list/ref")]
    if real.strip().lower() != doi or discovery.norm(name) != discovery.norm(title):
        raise ValueError("DOI/title mismatch")
    paragraphs = "\n".join(body)
    if len(paragraphs) < 1000 or not refs:
        raise ValueError("Incomplete article")
    return paragraphs, "References\n" + "\n".join(refs)


def doi_key(value):
    doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", (value or "").lower())
    return doi if re.fullmatch(r"10\.\d{4,9}/[-a-z0-9._;()/:+]{1,220}", doi) else ""


def lookup(dois):
    query = " OR ".join('DOI:"' + doi + '"' for doi in dois)
    params = {"query": query, "format": "json", "pageSize": 80}
    data = json.loads(read(BASE + "search?" + urlencode(params)))
    rows = data["resultList"]["result"]
    if len(rows) < data.get("hitCount", 0):
        raise ValueError("Partial DOI search")
    return rows


def batches(rows, seen, stop):
    """At most one lazy Europe PMC lookup per group of 16 eligible works."""
    rows = iter(rows)
    while not stop.is_set():
        group = list(islice(rows, 16))
        if not group:
            break
        keys = {
            doi_key(r["doi"])
            for r in group
            if r["pdf"] != "manual" and (r["scope"], r["source"]) not in seen
        }
        shared = dict(keys=sorted(keys - {""}))
        for row in group:
            yield row, shared


def retrieve(doi, title, errors, stop, shared=None):
    doi = doi_key(doi)
    if not doi or not title or stop.is_set():
        return
    urls = []
    try:
        if shared is None:
            results = lookup([doi])
        else:
            if "rows" not in shared:
                try:
                    shared["rows"] = lookup(shared["keys"])
                except Exception as exc:
                    shared["rows"] = None
                    shared["error"] = type(exc).__name__
            if shared["rows"] is None:
                errors.append("Europe PMC · " + shared["error"])
                return
            results = shared["rows"]
        for r in results:
            if (
                r.get("doi", "").lower() != doi
                or r.get("isOpenAccess") != "Y"
                or discovery.norm(r.get("title")) != discovery.norm(title)
            ):
                continue
            pmc = r.get("pmcid", "")
            if re.fullmatch(r"PMC\d+", pmc):
                urls.append((BASE + pmc + "/fullTextXML", "XML"))
            parts = (
                r.get("journalIssn", "").upper(),
                r.get("journalVolume", ""),
                r.get("issue", ""),
                r.get("pageInfo", ""),
            )
            if (
                doi.startswith("10.3390/")
                and re.fullmatch(r"\d{4}-\d{3}[\dX]", parts[0])
                and all(str(v).isdigit() for v in parts[1:])
            ):
                urls.append(("https://www.mdpi.com/" + "/".join(map(str, parts)), "HTML"))
    except Exception as e:
        errors.append("Europe PMC · " + type(e).__name__)
    for url, fmt in dict.fromkeys(urls):
        if stop.is_set():
            return
        try:
            body, refs = parse(read(url), doi, title, fmt)
            sha = hashlib.sha256((body + "\n" + refs).encode()).hexdigest()
            return dict(url=url, textSource=fmt, textSha256=sha), (body, refs)
        except Exception as e:
            errors.append(fmt + " · " + type(e).__name__)
