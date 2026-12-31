"""Find public copies by DOI or title. Download only allowlisted, identity-checked PDFs."""
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
import base64
import json
import os
import re
import threading
import time
import unicodedata
from urllib.error import HTTPError
from urllib.parse import quote, urlencode, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from xml.etree import ElementTree as ET

from citetree import discovery
from citetree import open_text

ARXIV_ID = r"(?:[0-9]{4}\.[0-9]{4,5}|[a-z-]+(?:\.[A-Z]{2})?/[0-9]{7})(?:v[0-9]+)?"
GITHUB = "https://api.github.com"
ENDPOINTS = {
    "zenodo.org",
    "api.openaire.eu",
    "api.openalex.org",
    "api.crossref.org",
    "export.arxiv.org",
    "api.github.com",
    "api.archives-ouvertes.fr",
    "api.semanticscholar.org",
    "www.bing.com",
    "api.search.brave.com",
    "api.unpaywall.org",
}
LIMIT = 4 * 1024 * 1024


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        raise ValueError("Unexpected search redirect")


def api(url):
    host = urlsplit(url).netloc
    if host not in ENDPOINTS or urlsplit(url).scheme != "https":
        raise ValueError("Unsupported search service")
    headers = dict(discovery.HEADERS)
    # Only explicitly configured keys, on their own fixed endpoints. Do not forward on redirects.
    if host == "api.search.brave.com":
        headers["X-Subscription-Token"] = os.environ["BRAVE_SEARCH_API_KEY"]
        headers["Accept"] = "application/json"
    if host == "api.github.com" and os.getenv("CITETREE_GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["CITETREE_GITHUB_TOKEN"]
    if host == "api.semanticscholar.org" and os.getenv("S2_API_KEY"):
        headers["x-api-key"] = os.environ["S2_API_KEY"]
    with build_opener(NoRedirect()).open(Request(url, headers=headers), timeout=10) as r:
        raw = r.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError("Oversize search response")
    return raw


def xml(data):
    if b"<!DOCTYPE" in data.upper() or b"<!ENTITY" in data.upper():
        raise ValueError("Unexpected feed")
    return ET.fromstring(data)


def clean_url(url):
    """Canonical public PDFs only. A repository tree or README is never itself evidence."""
    if not isinstance(url, str) or len(url) > 2000 or re.search(r"[\x00-\x20\\]", url):
        return ""
    url = re.sub("^http://", "https://", url.split("#")[0])
    if re.search(r"[?&](token|signature|x-amz-signature|access_token|auth|key)=", url, re.I):
        return ""
    try:
        u = urlsplit(url)
    except ValueError:
        return ""
    if u.scheme != "https" or re.search(r"(?:^|/)(?:\.|%2e){1,2}(?:/|$)", u.path, re.I):
        return ""
    if u.netloc in ("arxiv.org", "export.arxiv.org", "www.arxiv.org"):
        m = re.fullmatch(r"/(?:abs|pdf|html)/(" + ARXIV_ID + r")(?:\.pdf)?/?", u.path)
        return "https://arxiv.org/pdf/" + m[1] if m else ""
    if u.netloc == "github.com":
        m = re.fullmatch(r"/([\w.-]+/[\w.-]+)/(?:blob|raw)/(.+\.pdf)", u.path, re.I)
        if not m:
            return ""
        url = "https://raw.githubusercontent.com/" + m[1] + "/" + m[2]
    return url if discovery.allowed(url) else ""


def normalized(value):
    return discovery.norm(
        "".join(c for c in unicodedata.normalize("NFKD", value or "") if not unicodedata.combining(c))
    )


def title_end(lines, name):
    for i in range(min(12, len(lines))):
        candidate = ""
        for j in range(i, min(i + 8, len(lines))):
            candidate += normalized(lines[j])
            if candidate == name:
                return j + 1
            if not name.startswith(candidate):
                break
    return None


def valid_pdf(pages, title, author, doi):
    """A bibliography hit alone must never identify a copy."""
    if not pages or not title:
        return False
    header = (pages[0] or "")[:4000]
    # Only use front matter. A section can start on the same line as its label.
    front = re.split(
        r"(?im)^[ \t]*(?:(?:\d+(?:\.\d+)*|[ivxlcdm]+)[.)、:]?\s*)?"
        r"(?:(?:abstract|summary|introduction|keywords?|index terms|references|bibliography)\b|摘要|关键词|引言|参考文献)"
        r"|(?i:\s(?:abstract|references|bibliography)\s*[:—–])",
        header,
        maxsplit=1,
    )[0]
    doi = open_text.doi_key(doi)
    printed = {
        m.lower().rstrip(".,;")
        for m in re.findall(r"(?<![\w.])10\.\d{4,9}/[-a-z0-9._;()/:+]+", front, re.I)
    }
    if doi and printed - {doi}:
        return False
    name = normalized(title)
    if not name:
        return False
    # A wrapped title must occupy complete lines before the first body heading.
    lines = [x.strip() for x in front.splitlines() if x.strip()]
    end = title_end(lines, name)
    if end is None:
        return False
    if doi and doi in printed:
        return True
    byline = normalized(" ".join(lines[end : end + 4]))[:650]
    parts = [normalized(a) for a in author.split() if normalized(a)]
    if (len(name) < 9 and not re.search("[一-鿿]", title)) or not parts:
        return False
    if normalized(author) in byline and (
        len(parts) > 1 or len(parts[0]) >= 4 or re.search("[一-鿿]", author)
    ):
        return True
    return (
        len(parts) > 1
        and len(parts[-1]) >= 2
        and any(s in byline for s in (parts[0][0] + parts[-1], parts[-1] + parts[0]))
    )


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        if tag == "meta" and (d.get("name") or "").lower() in (
            "citation_pdf_url",
            "eprints.document_url",
        ):
            self.urls.append(d.get("content"))
        elif tag in ("a", "link"):
            url = d.get("href") or ""
            if d.get("type") == "application/pdf" or re.search(
                r"\.pdf(?:\?|$)|/pdf(?:/|$)|arxiv\.org/abs/", url, re.I
            ):
                self.urls.append(url)


def page_links(url):
    if not discovery.allowed(url):
        return []
    with build_opener(discovery.PaperRedirect()).open(
        Request(url, headers=discovery.HEADERS), timeout=10
    ) as r:
        data = r.read(LIMIT + 1)
        if data.startswith(b"%PDF-"):
            return [url]
        if len(data) > LIMIT or "html" not in r.headers.get_content_type():
            return []
        parser = Links()
        parser.feed(data.decode("utf8", "replace"))
        return [urljoin(r.url, x) for x in parser.urls if x][:8]


def verified_reader(reader, row):
    doi = open_text.doi_key(row["doi"])
    author = next(iter(json.loads(row["people"]).get("names") or []), "")

    def verified(raw):
        doc, pages = reader(raw)
        try:
            if not valid_pdf(pages, row["title"], author, doi):
                raise ValueError("PDF 首页题名、署名或 DOI 未通过核验 / PDF identity mismatch")
            return doc, pages
        except Exception:
            if doc is not None:
                doc.close()
            raise

    return verified


def source_tag(url):
    host = urlsplit(url).hostname or ""
    if host in ("arxiv.org", "export.arxiv.org"):
        return "arXiv"
    if host in ("github.com", "raw.githubusercontent.com") or host.endswith(".github.io"):
        return "GitHub"
    return host


class Finder:
    """One worker per search service at most. Never run PDFium in provider threads."""

    def __init__(self, stop):
        self.stop = stop
        self.next = {}
        self.lock = threading.Lock()
        self.memo = {}

    def request(self, url):
        host = urlsplit(url).netloc
        interval = {
            "api.openaire.eu": 1.1,
            "zenodo.org": 2.2,
            "export.arxiv.org": 3.2,
            "api.semanticscholar.org": 1.1,
            "www.bing.com": 1.0,
            "api.search.brave.com": 1.1,
            "api.archives-ouvertes.fr": 1.0,
        }.get(host, 0.25)
        if host == "api.openalex.org" and os.getenv("OPENALEX_API_KEY"):
            url += "&" + urlencode({"api_key": os.environ["OPENALEX_API_KEY"]})
        if url.startswith(GITHUB + "/search/"):
            host = "github-search"
            interval = 2.1 if os.getenv("CITETREE_GITHUB_TOKEN") else 6.2
        with self.lock:
            now = time.monotonic()
            wait = max(0, self.next.get(host, 0) - now)
            if wait > interval + 0.1:
                raise TimeoutError("Service cooling down")
            self.next[host] = now + wait + interval
        if self.stop.wait(wait):
            raise InterruptedError()
        try:
            return api(url)
        except HTTPError as exc:
            if exc.code in (403, 429):
                delay = exc.headers.get("Retry-After", "") if exc.headers else ""
                with self.lock:
                    self.next[host] = time.monotonic() + max(60, int(delay) if delay.isdigit() else 60)
            raise

    def arxiv(self, title, doi):
        q = urlencode(dict(search_query="ti:" + phrase(title), max_results=8))
        feed = xml(self.request("https://export.arxiv.org/api/query?" + q))
        for entry in feed.findall("{*}entry"):
            if re.search(r"\b(?:withdrawn|retracted)\b", entry.findtext("{*}summary") or "", re.I):
                continue
            if entry.findtext("{*}title") == "Error":
                raise ValueError("arXiv unavailable")
            if normalized(entry.findtext("{*}title")) == normalized(title):
                yield entry.findtext("{*}id")

    def hal(self, title, doi):
        q = urlencode(dict(q="title_t:" + phrase(title), fl="title_s,fileMain_s,doiId_s", wt="json"))
        records = json.loads(self.request("https://api.archives-ouvertes.fr/search/?" + q))
        for item in records["response"]["docs"]:
            if normalized(title) in [normalized(s) for s in item.get("title_s", [])]:
                yield item.get("fileMain_s")

    def scholar(self, title, doi):
        endpoint = (
            "https://api.semanticscholar.org/graph/v1/paper/DOI:"
            + quote(doi)
            + "?fields=title,openAccessPdf,externalIds"
        )
        result = json.loads(self.request(endpoint))
        ids = result.get("externalIds") or {}
        if (
            normalized(result.get("title")) == normalized(title)
            and (ids.get("DOI") or doi).lower() == doi
        ):
            yield (result.get("openAccessPdf") or {}).get("url")
            if ids.get("ArXiv"):
                yield "https://arxiv.org/pdf/" + ids["ArXiv"]

    def github(self, title, doi):
        scope = " in:readme" + (" is:public" if os.getenv("CITETREE_GITHUB_TOKEN") else "")
        q = urlencode(dict(q=phrase(title) + scope, per_page=5))
        result = json.loads(self.request(GITHUB + "/search/repositories?" + q))
        for repo in result["items"][:3]:
            name = repo.get("full_name", "")
            branch = repo.get("default_branch", "")
            if repo.get("private") or not re.fullmatch(r"[\w.-]+/[\w.-]+", name) or not branch:
                continue
            base = GITHUB + "/repos/" + name
            tree = json.loads(
                self.request(base + "/git/trees/" + quote(branch, safe="") + "?recursive=1")
            )
            sha = tree.get("sha", "")
            if not re.fullmatch("[a-f0-9]{40,64}", sha):
                continue
            root = "https://raw.githubusercontent.com/" + name + "/" + sha + "/"
            files = [
                i["path"]
                for i in tree.get("tree", [])
                if i.get("type") == "blob"
                and i.get("path", "").lower().endswith(".pdf")
                and 0 < i.get("size", 1) <= discovery.MAX_BYTES
            ]

            def score(path):
                words = set(re.findall(r"\w{4,}", title.lower()))
                return (
                    normalized(title) in normalized(path),
                    sum(w in path.lower() for w in words),
                    path.lower().endswith("paper.pdf"),
                )

            for f in sorted(files, key=score, reverse=True)[:3]:
                exact, overlap, paper = score(f)
                if (
                    exact
                    or overlap >= 2
                    or paper
                    or len(files) == 1
                    and normalized(title) in normalized(repo.get("description"))
                ):
                    yield root + quote(f)
            if any(i.get("path", "").lower().startswith("readme") for i in tree.get("tree", [])):
                obj = json.loads(self.request(base + "/readme?ref=" + sha))
                readme = base64.b64decode(obj.get("content", "")).decode("utf8", "replace")
                for line in readme.splitlines():
                    if (
                        normalized(title) in normalized(line)
                        or doi
                        and doi in line.lower()
                        or len(readme) < 3500
                    ):
                        for link in re.findall(r'https?://[^\s<>)"\]]+', line):
                            if ".pdf" in link.lower() or "/abs/" in link:
                                yield link
                        for relative in re.findall(r"\]\(([^():?#]+[.]pdf)\)", line, re.I):
                            yield urljoin(root, quote(relative.lstrip("/"), safe="/%"))

    def web(self, title, doi):
        if os.getenv("BRAVE_SEARCH_API_KEY"):
            q = urlencode(dict(q=phrase(title) + " pdf", count=12))
            results = json.loads(self.request("https://api.search.brave.com/res/v1/web/search?" + q))
            links = [(v["url"], v.get("title", "")) for v in results.get("web", {}).get("results", [])]
        else:
            q = urlencode(dict(format="rss", q=phrase(title) + " filetype:pdf"))
            feed = xml(self.request("https://www.bing.com/search?" + q))
            if feed.tag != "rss":
                raise ValueError("Unexpected web feed")
            links = [
                (e.findtext("link") or "", e.findtext("title") or "") for e in feed.findall(".//item")
            ]
        for address, label in links:
            url = clean_url(address)
            if not url:
                continue
            if ".pdf" in url.lower() or "/pdf/" in url:
                yield url
            elif normalized(title) in normalized(label):
                yield from page_links(url)

    def crossref(self, title, doi):
        m = json.loads(self.request("https://api.crossref.org/works/" + quote(doi)))["message"]
        if m["DOI"].lower() != doi:
            return
        for link in m.get("link", []):
            if link.get("content-type") == "application/pdf":
                yield link["URL"]
        url = clean_url(m.get("resource", {}).get("primary", {}).get("URL"))
        if url:
            yield from page_links(url)

    def unpaywall(self, title, doi):
        q = urlencode(dict(email=os.environ["UNPAYWALL_EMAIL"]))
        data = json.loads(self.request("https://api.unpaywall.org/v2/" + quote(doi) + "?" + q))
        if data["doi"].lower() == doi:
            for loc in data.get("oa_locations") or []:
                yield loc.get("url_for_pdf")

    def openaire(self, title, doi):
        def many(x):
            return x if isinstance(x, list) else ([x] if x else [])

        q = urlencode(dict(doi=doi, format="json"))
        data = json.loads(self.request("https://api.openaire.eu/search/publications?" + q))
        for item in many((data["response"].get("results") or {}).get("result")):
            obj = item["metadata"]["oaf:entity"]["oaf:result"]
            if not any(normalized(v.get("$")) == normalized(title) for v in many(obj.get("title"))):
                continue
            for version in many((obj.get("children") or {}).get("instance")):
                if (version.get("accessright") or {}).get("@classid") != "OPEN":
                    continue
                for tag in many(version.get("url")):
                    url = clean_url(tag.get("$"))
                    if url and (".pdf" in url.lower() or "/pdf/" in url or url.endswith("/document")):
                        yield url

    def zenodo(self, title, doi):
        q = urlencode(dict(q="metadata.title:" + phrase(title), size=5))
        data = json.loads(self.request("https://zenodo.org/api/records?" + q))
        for record in data["hits"]["hits"]:
            meta = record["metadata"]
            if normalized(meta.get("title")) != normalized(title) or meta.get("access_right") != "open":
                continue
            for f in record.get("files") or []:
                if f.get("key", "").lower().endswith(".pdf"):
                    yield f["links"]["self"]

    def openalex(self, title, doi):
        q = urlencode(
            {"filter": "title.search:" + phrase(title), "per_page": 8, "select": "title,doi,locations"}
        )
        data = json.loads(self.request("https://api.openalex.org/works?" + q))
        for work in data["results"]:
            if normalized(work.get("title")) != normalized(title):
                continue
            for loc in work.get("locations") or []:
                if loc.get("is_oa"):
                    yield loc.get("pdf_url")
                    landing = clean_url(loc.get("landing_page_url"))
                    if landing and ("/pdf/" in landing or ".pdf" in landing):
                        yield landing

    def group(self, providers, title, doi, trace):
        def search(pair):
            name, provider = pair
            links = []
            try:
                for raw in provider(title, doi):
                    url = clean_url(raw)
                    if url and url not in links:
                        links.append(url)
                    if len(links) >= 6 or self.stop.is_set():
                        break
                status = "candidates" if links else "no_hit"
            except Exception as exc:
                status = "HTTP " + str(exc.code) if isinstance(exc, HTTPError) else type(exc).__name__
            return name, status, links

        with ThreadPoolExecutor(max_workers=5) as pool:
            results = list(pool.map(search, providers))
        for name, status, links in results:
            trace[name] = dict(status=status, count=len(links))
            yield from links

    def find(self, project, row, read_pdf, receipt, errors):
        title = row["title"].strip()
        doi = open_text.doi_key(row["doi"])
        people = json.loads(row["people"])
        author = next(iter(people.get("names") or []), "")
        if not title or title == row["source"] or self.stop.is_set():
            return
        state = receipt["publicSearch"] = {}
        key = (row["source"], doi, title, author)
        if key in self.memo:
            receipt["publicSearch"] = self.memo[key]
            return
        seen = set(json.loads(row["urls"] or "[]"))
        direct = []
        if doi.startswith("10.48550/arxiv."):
            direct.append("https://arxiv.org/pdf/" + doi.split("arxiv.", 1)[1])
        direct.extend(people.get("openLocations", []))
        if not doi and len(normalized(title)) < 8 and not direct and not author:
            state["Web"] = dict(status="insufficient_metadata", count=0)
            return
        first = [("Crossref", self.crossref), ("Semantic Scholar", self.scholar)] if doi else []
        if doi and os.getenv("UNPAYWALL_EMAIL"):
            first.append(("Unpaywall", self.unpaywall))
        others = [
            ("arXiv", self.arxiv),
            ("GitHub", self.github),
            ("HAL", self.hal),
            ("Web", self.web),
            ("OpenAlex", self.openalex),
            ("Zenodo", self.zenodo),
        ]
        if doi:
            others.append(("OpenAIRE", self.openaire))
        verified = verified_reader(read_pdf, row)
        for urls in (
            direct,
            self.group(first, title, doi, state),
            self.group(others, title, doi, state),
        ):
            for address in urls:
                if self.stop.is_set():
                    return
                url = clean_url(address)
                if not url or url in seen:
                    continue
                seen.add(url)
                note = []
                found = project.pdf(row["source"], [url], verified, note, doi=doi, receipt=receipt)
                if found:
                    receipt["pdfSource"] = source_tag(found[0])
                    return found
                errors.extend(note)
        self.memo[key] = state


def trace_label(trace):
    labels = {
        "candidates": "找到候选",
        "no_hit": "未找到可用链接",
        "TimeoutError": "超时或限流",
        "ValueError": "响应或跳转未通过校验",
        "insufficient_metadata": "题录不足",
        "InterruptedError": "已停止",
    }
    return " · ".join(
        f"{name} {labels.get(item['status'],item['status'])} ({item['count']})"
        for name, item in trace.items()
    )


def phrase(title):
    return '"' + title.replace('"', " ")[:210] + '"'
