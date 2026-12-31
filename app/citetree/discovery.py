"""Find citing works in OpenAlex and fetch readable open-access PDFs."""
import json
from html import unescape
import os
import re
import unicodedata
from urllib.error import HTTPError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen

HEADERS = {"User-Agent": "CiteTree/1.0 (local research tool)"}
MAX_BYTES = 64 * 1024 * 1024
# Only contact known scholarly hosts, including on HTTP redirects. OpenAlex
# records can contain arbitrary third-party URLs.
HOSTS = {
    "academic.oup.com",
    "aclanthology.org",
    "acm.org",
    "ai.stanford.edu",
    "article.sciencepg.com",
    "article.sciencepublishinggroup.com",
    "arxiv.org",
    "cdn.ncbi.nlm.nih.gov",
    "ceur-ws.org",
    "cnrs.hal.science",
    "cs.stanford.edu",
    "cs231n.stanford.edu",
    "dash.harvard.edu",
    "digitalcommons.unl.edu",
    "discovery.ucl.ac.uk",
    "dl.acm.org",
    "dr.ntu.edu.sg",
    "dspace.mit.edu",
    "eprint.iacr.org",
    "eprints.lancs.ac.uk",
    "eprints.nottingham.ac.uk",
    "eprints.soton.ac.uk",
    "eprints.whiterose.ac.uk",
    "escholarship.org",
    "europepmc.org",
    "export.arxiv.org",
    "files.osf.io",
    "hal.archives-ouvertes.fr",
    "hal.science",
    "ieeexplore.ieee.org",
    "inria.hal.science",
    "iopscience.iop.org",
    "jmlr.org",
    "journals.aps.org",
    "journals.plos.org",
    "journals.sagepub.com",
    "link.springer.com",
    "linkinghub.elsevier.com",
    "mdpi-res.com",
    "ntrs.nasa.gov",
    "ojs.aaai.org",
    "onlinelibrary.wiley.com",
    "openaccess.city.ac.uk",
    "openaccess.thecvf.com",
    "openresearch-repository.anu.edu.au",
    "openreview.net",
    "opg.optica.org",
    "ora.ox.ac.uk",
    "osf.io",
    "papers.nips.cc",
    "papers.ssrn.com",
    "pdfs.semanticscholar.org",
    "people.csail.mit.edu",
    "people.eecs.berkeley.edu",
    "people.engr.tamu.edu",
    "people.ucas.ac.cn",
    "pmc.ncbi.nlm.nih.gov",
    "proceedings.icml.cc",
    "proceedings.mlr.press",
    "proceedings.neurips.cc",
    "public-pages-files-2025.frontiersin.org",
    "publications.lib.chalmers.se",
    "pubmed.ncbi.nlm.nih.gov",
    "pubs.acs.org",
    "pubs.aip.org",
    "pubs.rsc.org",
    "pure.mpg.de",
    "quantum-journal.org",
    "repository.cam.ac.uk",
    "repository.hkust.edu.hk",
    "repository.kaust.edu.sa",
    "repository.library.noaa.gov",
    "repository.tudelft.nl",
    "research.google",
    "research.nvidia.com",
    "researchportal.bath.ac.uk",
    "royalsocietypublishing.org",
    "scholars.lib.ntu.edu.tw",
    "www.biorxiv.org",
    "www.bmj.com",
    "www.cambridge.org",
    "www.cell.com",
    "www.cs.berkeley.edu",
    "www.cs.cmu.edu",
    "www.cs.columbia.edu",
    "www.cs.cornell.edu",
    "www.cs.cuhk.edu.hk",
    "www.cs.ox.ac.uk",
    "www.cs.princeton.edu",
    "www.cs.stanford.edu",
    "www.cs.tau.ac.il",
    "www.cs.toronto.edu",
    "www.cs.tsinghua.edu.cn",
    "www.cs.ubc.ca",
    "www.cs.ucla.edu",
    "www.cs.umd.edu",
    "www.ebi.ac.uk",
    "www.eecs.qmul.ac.uk",
    "www.frontiersin.org",
    "www.ijcai.org",
    "www.isca-archive.org",
    "www.jmlr.org",
    "www.jstage.jst.go.jp",
    "www.lamda.nju.edu.cn",
    "www.mdpi.com",
    "www.medrxiv.org",
    "www.microsoft.com",
    "www.nature.com",
    "www.ncbi.nlm.nih.gov",
    "www.nist.gov",
    "www.opticsjournal.net",
    "www.osti.gov",
    "www.pnas.org",
    "www.preprints.org",
    "www.repository.cam.ac.uk",
    "www.researching.cn",
    "www.robots.ox.ac.uk",
    "www.science.org",
    "www.sciencedirect.com",
    "www.sciencepublishinggroup.com",
    "www.semanticscholar.org",
    "www.spiedigitallibrary.org",
    "www.tandfonline.com",
    "www.usenix.org",
    "zenodo.org",
}


def allowed(url):
    try:
        u = urlsplit(url)
        return u.scheme == "https" and (
            u.netloc in HOSTS
            or (
                u.netloc == "raw.githubusercontent.com"
                and bool(re.fullmatch(r"/[\w.-]+/[\w.-]+/[^/]+/.+\.pdf", u.path, re.I))
            )
            or bool(re.fullmatch(r"[a-z0-9-]+[.]github[.]io", u.netloc))
            or bool(re.fullmatch(r"[a-z0-9-]+\.(?:biomedcentral|springeropen)\.com", u.netloc))
        )
    except ValueError:
        return False


class PaperRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed(newurl):
            raise ValueError("Unlisted PDF host")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def download(url):
    if not allowed(url):
        raise ValueError("Unlisted PDF host")
    with build_opener(PaperRedirect()).open(Request(url, headers=HEADERS), timeout=30) as r:
        blob = r.read(MAX_BYTES + 1)
    if len(blob) > MAX_BYTES:
        raise ValueError("PDF 超过 64 MiB / PDF exceeds 64 MiB")
    if not blob.startswith(b"%PDF-"):
        raise ValueError("No accessible PDF")
    return blob


def works(path="", **params):
    return openalex("works" + path, params)


def author_profiles(ids):
    return openalex(
        "authors",
        dict(
            filter="openalex:" + "|".join(ids), per_page=50, select="id,display_name,orcid,summary_stats"
        ),
    )["results"]


def openalex(resource, params):
    if os.getenv("OPENALEX_API_KEY"):
        params["api_key"] = os.environ["OPENALEX_API_KEY"]
    url = "https://api.openalex.org/" + resource + "?" + urlencode(params)
    with urlopen(Request(url, headers=HEADERS), timeout=18) as response:
        return json.load(response)


def outlet(work):
    location = work.get("primary_location") or {}
    source = location.get("source") or {}
    return dict(
        date=work.get("publication_date") or "",
        name=source.get("display_name") or "",
        raw=unescape(location.get("raw_source_name") or ""),
        type=source.get("type"),
        ccf="ccf-a" in (source.get("listed_in") or []),
    )


def norm(s):
    return re.sub(r"[\W_]+", "", unicodedata.normalize("NFKC", s or "").casefold())


FIELDS = "id,title,doi,publication_year,authorships,topics"


def _doi_work(doi):
    doi = doi.strip().lower()
    work = works("/https://doi.org/" + quote(doi), select=FIELDS)
    return work if (work.get("doi") or "").lower() == "https://doi.org/" + doi else None


def _same_first_author(paper, name):
    first = (paper.get("authors") or "").split(",")[0].strip().split()
    if not first:
        return True
    parts = (name or "").split()
    if not parts or norm(first[-1]) != norm(parts[-1]):
        return False
    return len(first) == 1 or len(parts) == 1 or norm(first[0])[:1] == norm(parts[0])[:1]


def _matches(paper, work):
    if not work or not norm(paper["title"]) or norm(work.get("title")) != norm(paper["title"]):
        return False
    year = work.get("publication_year")
    if year and str(paper.get("year", "")).isdigit() and abs(year - int(paper["year"])) > 1:
        return False
    authors = work.get("authorships") or []
    return not authors or _same_first_author(paper, (authors[0].get("author") or {}).get("display_name"))


def crossref_doi(paper):
    """Use a unique bibliographic match, never the top-ranked hit alone."""
    if not (paper.get("authors") or "").strip() or not norm(paper["title"]):
        return None
    query = urlencode(
        {"query.title": paper["title"], "rows": 10, "select": "DOI,title,author,published"}
    )
    req = Request("https://api.crossref.org/works?" + query, headers=HEADERS)
    with urlopen(req, timeout=12) as response:
        hits = json.load(response)["message"]["items"]
    candidates = set()
    for item in hits:
        if not any(norm(t) == norm(paper["title"]) for t in item.get("title") or []):
            continue
        year = str(paper.get("year") or "")
        dates = (item.get("published") or {}).get("date-parts") or []
        if year.isdigit() and (not dates or not dates[0] or str(dates[0][0]) != year):
            continue
        authors = item.get("author") or []
        if not authors:
            continue
        first = authors[0]
        name = " ".join(filter(None, [first.get("given"), first.get("family")])) or first.get("name")
        if not _same_first_author(paper, name):
            continue
        doi = (item.get("DOI") or "").strip().lower()
        if re.fullmatch(r"10[.]\d{4,9}/\S{1,480}", doi):
            candidates.add(doi)
    return next(iter(candidates)) if len(candidates) == 1 else None


def resolve(paper):
    if paper.get("doi"):
        return _doi_work(paper["doi"])
    # Scholar frequently omits DOIs. Direct identifier lookup avoids dependence
    # on the availability of the separate OpenAlex title-search endpoint.
    try:
        doi = crossref_doi(paper)
        if doi:
            result = _doi_work(doi)
            if _matches(paper, result):
                return dict(result, matchedBy="crossref")
    except (OSError, ValueError, KeyError, TypeError):
        pass
    candidates = works(search='"' + paper["title"].replace('"', " ") + '"', per_page=15, select=FIELDS)
    matches = [w for w in candidates["results"] if _matches(paper, w)]
    return matches[0] if len(matches) == 1 else None


def retry_delay(error):
    """Respect a server-provided wait time; never store the request URL or error body."""
    header = (error.headers or {}).get("Retry-After")
    if not header:
        try:
            header = json.loads(error.read(4096)).get("retryAfter")
        except (OSError, ValueError, AttributeError, TypeError):
            return None
    return int(header) if str(header).isdigit() and len(str(header)) < 8 else None


def open_links(work):
    """Preserve every distinct supported open PDF link in source order."""
    return list(
        dict.fromkeys(
            loc["pdf_url"]
            for loc in work.get("locations") or []
            if loc.get("is_oa") and loc.get("pdf_url") and allowed(loc["pdf_url"])
        )
    )


def read_open_pdf(urls, read_pdf, keep=None, errors=None):
    for url in urls:
        try:
            raw = download(url)
            result = read_pdf(raw)
        except Exception as exc:
            if errors is not None:
                if isinstance(exc, HTTPError):
                    errors.append(f"HTTP {exc.code}")
                elif type(exc) == ValueError:
                    errors.append(str(exc) or "无法解析 PDF")
                else:
                    errors.append(type(exc).__name__)
            continue
        if keep:
            keep(url, raw)
        return url, result
    return None


def citation_page(key, cursor, start, end):
    """Enumerate citations independently of full-text availability."""
    if not re.fullmatch(r"W\d+", key):
        raise ValueError("Invalid OpenAlex ID")
    filters = ["cites:" + key]
    if start:
        filters.append(f"from_publication_date:{int(start)}-01-01")
    if end:
        filters.append(f"to_publication_date:{int(end)}-12-31")
    # Numbered pagination remains available for shallow, keyless searches.
    numbered = cursor.startswith("page:") or (cursor == "*" and not os.getenv("OPENALEX_API_KEY"))
    page = 1 if cursor == "*" else int(cursor[5:]) if numbered else None
    result = works(
        filter=",".join(filters),
        per_page=100,
        select="id,title,doi,publication_year,publication_date,authorships,locations,primary_location,topics",
        **({"page": page} if numbered else {"cursor": cursor}),
    )
    if numbered:
        meta = result["meta"]
        total = meta.get("count")
        more = total is None or page * 100 < total
        meta["next_cursor"] = f"page:{page + 1}" if more else None
    return result
