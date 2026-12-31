import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

from citetree import discovery
from citetree.inventory import Inventory


class ResolutionTests(unittest.TestCase):
    def setUp(self):
        self.paper = dict(title="Paper: A title", authors="R Ma, J Li", year="2022", doi="")
        self.row = dict(
            title=["Paper: A Title"],
            author=[dict(given="Rui", family="Ma")],
            DOI="10.1234/demo",
            published={"date-parts": [[2022, 10, 10]]},
        )
        self.work = dict(
            id="W222",
            title=self.paper["title"],
            doi="https://doi.org/10.1234/demo",
            publication_year=2022,
            authorships=[dict(author=dict(display_name="Rui Ma"))],
        )

    def response(self, rows):
        return io.BytesIO(json.dumps({"message": {"items": rows}}).encode())

    @patch("citetree.discovery.works")
    @patch("citetree.discovery.urlopen")
    def test_scholar_uses_unique_doi_not_search(self, request, works):
        request.return_value = self.response(
            [dict(self.row, DOI="10.1234/wrong", title=["Other"]), self.row]
        )
        works.return_value = self.work
        result = discovery.resolve(self.paper)
        self.assertEqual(result["matchedBy"], "crossref")
        self.assertEqual(works.call_args.args[0], "/https://doi.org/10.1234/demo")
        self.assertNotIn("search", works.call_args.kwargs)
        self.assertFalse(self.paper["doi"])

    @patch("citetree.discovery.works")
    @patch("citetree.discovery.urlopen")
    def test_conflicting_metadata_falls_back(self, request, works):
        for rows in (
            [self.row, dict(self.row, DOI="10.1234/other")],
            [dict(self.row, author=[{"family": "Martin"}])],
            [dict(self.row, published={"date-parts": [[1999]]})],
        ):
            request.return_value = self.response(rows)
            works.return_value = {"results": [self.work]}
            self.assertEqual(discovery.resolve(self.paper)["id"], "W222")
            self.assertIn("search", works.call_args.kwargs)
        request.return_value = self.response([self.row])
        works.side_effect = [dict(self.work, title="Unrelated"), {"results": []}]
        self.assertIsNone(discovery.resolve(self.paper))

    @patch("citetree.discovery.works")
    @patch("citetree.discovery.urlopen", side_effect=TimeoutError)
    def test_crossref_unavailable(self, request, works):
        works.return_value = {"results": [self.work]}
        self.assertEqual(discovery.resolve(self.paper), self.work)
        works.return_value = self.work
        self.assertEqual(discovery.resolve(dict(self.paper, doi=self.row["DOI"])), self.work)
        request.assert_called_once()

    @patch("citetree.discovery.citation_page")
    @patch("citetree.discovery.resolve")
    def test_rate_limit_and_resume(self, resolve, fetch):
        resolve.side_effect = [HTTPError("url", 429, "", {}, io.BytesIO(b'{"retryAfter":1}')), self.work]
        fetch.side_effect = [
            HTTPError("url", 429, "", {"Retry-After": "120"}, None),
            dict(meta=dict(count=0, next_cursor=None), results=[]),
        ]
        with tempfile.TemporaryDirectory() as root:
            lists = Inventory(Path(root))
            try:
                key = lists.submit(dict(auto=True, papers=[self.paper]))
                lists.pool.submit(lambda: None).result(5)
                j = lists.read(key)["job"]
                self.assertEqual((j["state"], j["scopes"][0]["status"]), ("partial", "rate_limited"))
                self.assertEqual(j["scopes"][0]["httpStatus"], 429)
                self.assertEqual(j["scopes"][0]["key"], "W222")
                lists.control(dict(key, action="resume"))
                lists.pool.submit(lambda: None).result(5)
                j = lists.read(key)["job"]
                self.assertEqual(j["state"], "done")
                self.assertNotIn("httpStatus", j["scopes"][0])
                self.assertEqual(resolve.call_count, 2)
            finally:
                lists.pool.shutdown()


class EvidenceTests(unittest.TestCase):
    def test_pdf_text_offsets(self):
        from unittest.mock import Mock
        from citetree.server import quote_range

        page = Mock()
        page.get_text_range.return_value = "foo\r\na sur\x02prising result."
        page.count_chars.return_value = len(page.get_text_range.return_value)
        with patch("citetree.server.pdf.raw.FPDFText_GetCharIndexFromTextIndex", side_effect=lambda tp, i: i):
            self.assertEqual(quote_range(page, "a surprising\nresult."), (5, 21))
            self.assertIsNone(quote_range(page, "unrelated text"))

    def test_docx_control_markers(self):
        from docx import Document
        from citetree.server import word

        data = word({"rows": [{"heading": "1\x02", "body": "A sur\x02prising result.\nNew line"}]})
        doc = Document(io.BytesIO(data))
        self.assertEqual(doc.paragraphs[-1].text, "A surprising result.\nNew line")

    @patch("citetree.discovery.urlopen")
    def test_pdf_limits_and_failure_reasons(self, _):
        from unittest.mock import MagicMock

        pdf = MagicMock()
        pdf.open.return_value.__enter__.return_value.read.return_value = b"%PDF-test"
        urls = ["https://arxiv.org/pdf/example"]
        with patch("citetree.discovery.build_opener", return_value=pdf):
            self.assertEqual(discovery.download(urls[0]), b"%PDF-test")
            with patch("citetree.discovery.MAX_BYTES", 8):
                reasons = []
                self.assertIsNone(discovery.read_open_pdf(urls, lambda x: x, errors=reasons))
                self.assertIn("64 MiB", reasons[0])
