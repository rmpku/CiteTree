"""Public discovery must stay offline in tests and never trust a search hit alone."""
import base64, hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from citetree import discovery
from citetree import public_search as search
from citetree.projects import Project

TITLE = "Measuring the Light Across a Lens"
DOI = "10.1000/lens"
AUTHOR = "Li Hua"


class PublicSearch(TestCase):
    def setUp(self):
        self.stop = Event()
        self.finder = search.Finder(self.stop)
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name) / "work"
        for sub in ("分析结果", "论文全文", "运行日志"):
            (folder / sub).mkdir(parents=True)
        self.project = Project(folder)
        self.row = dict(
            source="W41", title=TITLE, doi=DOI, people=json.dumps(dict(names=[AUTHOR])), urls="[]"
        )

    def test_resolve_only_public_data(self):
        self.assertEqual(
            search.clean_url("http://arxiv.org/abs/2101.10000v3"), "https://arxiv.org/pdf/2101.10000v3"
        )
        self.assertEqual(
            search.clean_url("https://github.com/lab/code/blob/main/paper.pdf?raw=true"),
            "https://raw.githubusercontent.com/lab/code/main/paper.pdf",
        )
        for u in [
            "https://localhost/file.pdf",
            "file:///tmp/paper.pdf",
            "https://arxiv.org@localhost/foo",
            "https://arxiv.org.evil.test/abs/2101.10000",
            "https://github.com/org/name/blob/master/script.sh",
            "https://raw.githubusercontent.com/a/b/ref/../x.pdf",
            "https://raw.githubusercontent.com/a/b/ref/file.pdf?token=secret",
        ]:
            self.assertFalse(search.clean_url(u), u)
        with self.assertRaises(ValueError):
            discovery.PaperRedirect().redirect_request(None, None, None, None, None, "http://127.0.0.1/")
        with self.assertRaises(ValueError):
            search.api("https://example.org/api")

    def test_pdf_header(self):
        self.assertTrue(search.valid_pdf([TITLE + "\n" + AUTHOR], TITLE, AUTHOR, DOI))
        self.assertTrue(search.valid_pdf([TITLE + "\nhttps://doi.org/" + DOI], TITLE, "", DOI))
        for fragment in [
            TITLE + "\nDifferent author",
            TITLE + "\n" + AUTHOR + " doi:10.1000/wrong",
            "Another paper\nReferences\n" + TITLE + "\n" + DOI,
            TITLE + "\n" + DOI + "99",
        ]:
            self.assertFalse(search.valid_pdf([fragment], TITLE, AUTHOR, DOI))
        self.assertFalse(search.valid_pdf(["Other", TITLE + "\n" + AUTHOR], TITLE, AUTHOR, DOI))

    def test_github_public_files_and_readme(self):
        sha = "e" * 40
        readme = TITLE + " [paper](docs/accepted.pdf) https://arxiv.org/abs/2101.10000v3"
        responses = [
            dict(
                items=[
                    dict(full_name="lab/private", default_branch="main", private=True),
                    dict(full_name="lab/optics", default_branch="main"),
                ]
            ),
            dict(
                sha=sha,
                tree=[
                    dict(type="blob", path="media/paper.pdf"),
                    dict(type="blob", path="README.md"),
                    dict(type="blob", path="unrelated.pdf"),
                ],
            ),
            dict(content=base64.b64encode(readme.encode()).decode()),
        ]
        with patch.object(self.finder, "request", side_effect=list(map(json.dumps, responses))) as api:
            urls = list(self.finder.github(TITLE, DOI))
        self.assertEqual(
            urls,
            [
                f"https://raw.githubusercontent.com/lab/optics/{sha}/media/paper.pdf",
                "https://arxiv.org/abs/2101.10000v3",
                f"https://raw.githubusercontent.com/lab/optics/{sha}/docs/accepted.pdf",
            ],
        )
        self.assertNotIn("/private/", str(api.call_args_list))

    def test_arxiv_version_and_withdrawal(self):
        raw = (
            '<feed xmlns="http://www.w3.org/2005/Atom">'
            + "".join(
                f"<entry><title>{name}</title><id>http://arxiv.org/abs/{i}</id><summary>{description}</summary></entry>"
                for i, name, description in [
                    ("2101.00100", TITLE, "Withdrawn by authors"),
                    ("2101.00101", "Other", "another"),
                    ("2101.00102v2", TITLE, "valid"),
                ]
            )
            + "</feed>"
        )
        with patch.object(self.finder, "request", return_value=raw.encode()):
            self.assertEqual(list(self.finder.arxiv(TITLE, DOI)), ["http://arxiv.org/abs/2101.00102v2"])

    @patch("citetree.discovery.download", side_effect=[b"%PDF-bad", b"%PDF-good"])
    def test_mismatch_closes_pdf_and_next_verified_copy_is_reusable(self, download):
        self.row["people"] = json.dumps(
            dict(
                names=[AUTHOR],
                openLocations=[
                    "https://arxiv.org/abs/2101.10000",
                    "https://github.com/a/b/blob/main/paper.pdf",
                ],
            )
        )
        first = Mock()
        reader = Mock(
            side_effect=[
                (first, ["Survey\n1. References\n" + TITLE + "\n" + AUTHOR + "\nDOI: " + DOI]),
                (None, [TITLE + "\n" + AUTHOR]),
            ]
        )
        info = {}
        with patch("citetree.public_search.api") as api:
            result = self.finder.find(self.project, self.row, reader, info, [])
            api.assert_not_called()
        first.close.assert_called_once()
        self.assertEqual(info["pdfSource"], "GitHub")
        self.assertEqual(info["pdfSha256"], hashlib.sha256(b"%PDF-good").hexdigest())
        self.assertEqual((self.project.folder / "论文全文" / "W41.pdf").read_bytes(), b"%PDF-good")
        reused = {}
        self.assertEqual(
            self.project.pdf("W41", [], lambda b: b, doi=DOI, receipt=reused), (result[0], b"%PDF-good")
        )
        self.assertEqual(reused["pdfOrigin"], "local")

    def test_rate_limit_and_stop(self):
        with patch("citetree.public_search.api", side_effect=HTTPError("", 429, "slow", {}, None)) as api:
            self.assertFalse(
                list(self.finder.group([("GitHub", self.finder.github)], TITLE, DOI, state := {}))
            )
            self.assertEqual(state["GitHub"]["status"], "HTTP 429")
            self.assertFalse(list(self.finder.group([("GitHub", self.finder.github)], TITLE, DOI, {})))
            self.assertEqual(api.call_count, 1)
            self.stop.set()
            self.assertIsNone(self.finder.find(self.project, self.row, Mock(), {}, []))
            self.assertEqual(api.call_count, 1)

    def test_web_search_and_repository(self):
        xml = b"<rss><channel><item><link>https://lab.github.io/paper.pdf</link></item><item><link>https://localhost/paper.pdf</link></item></channel></rss>"
        with patch.dict("os.environ", BRAVE_SEARCH_API_KEY=""), patch.object(
            self.finder, "request", return_value=xml
        ):
            self.assertEqual(list(self.finder.web(TITLE, DOI)), ["https://lab.github.io/paper.pdf"])
        msg = dict(
            metadata=dict(access_right="open", title=TITLE),
            files=[dict(key="a.pdf", links=dict(self="https://zenodo.org/records/1/files/a.pdf"))],
        )
        with patch.object(self.finder, "request", return_value=json.dumps(dict(hits=dict(hits=[msg])))):
            self.assertEqual(
                list(self.finder.zenodo(TITLE, DOI)), ["https://zenodo.org/records/1/files/a.pdf"]
            )
