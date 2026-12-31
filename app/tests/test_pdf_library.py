import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor

from citetree.pdf_library import PdfLibrary
from citetree.projects import Project

URL = "https://arxiv.org/pdf/12"
NEW = "https://arxiv.org/pdf/12v2"
PDF = b"%PDF-data"


class PdfTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "分析项目"
        self.root.mkdir()
        self.projects = [
            Project.create(self.root, dict(papers=[dict(title="A")], auto=True)) for _ in range(3)
        ]
        self.lib = PdfLibrary(self.root)
        for p in self.projects:
            p.pdf_library = self.lib

    @patch("citetree.discovery.download", return_value=PDF)
    def test_identical_file_url_and_doi_conflict(self, download):
        p, q, r = self.projects
        p.pdf("W1", [URL], bytes, doi="10.1234/first")
        self.assertEqual(q.pdf("W2", [URL], bytes), (URL, PDF))
        download.assert_called_once()
        r.pdf("W3", [URL], bytes, doi="10.1234/other")
        self.assertEqual(download.call_count, 2)

    @patch("citetree.discovery.download", return_value=PDF)
    def test_changed_urls_and_restart_legacy_doi(self, download):
        p, q, r = self.projects
        p.pdf("W1", [URL], bytes)
        meta = p.data / "W1.json"
        obj = json.loads(meta.read_text())
        obj.pop("doi")
        meta.write_text(json.dumps(obj))
        db = sqlite3.connect(p.data / "inventory.sqlite3")
        db.execute("CREATE TABLE records(source TEXT,doi TEXT)")
        db.execute("INSERT INTO records VALUES ('W1','https://doi.org/10.1234/foo')")
        db.commit()
        db.close()
        q.pdf_library = PdfLibrary(self.root)
        self.assertEqual(q.pdf("W2", [NEW], bytes, doi="doi:10.1234/FOO"), (URL, PDF))
        self.assertEqual(q.pdf("W2", [], bytes), (URL, PDF))
        self.assertEqual(r.pdf("W1", [NEW], bytes), (URL, PDF))
        download.assert_called_once()

    @patch("citetree.discovery.download", return_value=PDF)
    def test_corrupt_local_uses_valid_project_then_download(self, download):
        p, q, r = self.projects
        p.pdf("W1", [URL], bytes)
        q.pdf("W1", [URL], bytes)
        path = q.folder / "论文全文/W1.pdf"
        path.write_bytes(b"%PDF-corrupt")
        self.assertEqual(q.pdf("W1", [NEW], bytes), (URL, PDF))
        self.assertEqual(path.read_bytes(), PDF)
        download.assert_called_once()
        path.unlink()
        (p.folder / "论文全文/W1.pdf").write_bytes(b"%PDF-broken")
        self.assertIsNone(r.pdf("W1", [], bytes))
        self.assertEqual(r.pdf("W1", [NEW], bytes), (NEW, PDF))
        self.assertEqual(download.call_count, 2)

    @patch("citetree.discovery.download", return_value=PDF)
    def test_reject_conflicts_and_unparseable_pdf(self, download):
        p, q, r = self.projects
        p.pdf("W1", [URL], bytes, doi="10.1234/one")
        self.assertIsNone(q.pdf("W1", [], bytes, doi="10.1234/two"))
        self.assertIsNone(q.pdf("W2", [], bytes))

        def parse(raw):
            if raw == PDF:
                raise ValueError("bad")
            return raw

        download.return_value = b"%PDF-ok"
        self.assertEqual(r.pdf("W1", [NEW], parse), (NEW, b"%PDF-ok"))
        self.assertEqual(download.call_count, 2)

    @patch("citetree.discovery.download", return_value=PDF)
    def test_concurrent_lookup(self, download):
        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(lambda p: p.pdf("W1", [URL], bytes), self.projects))
        self.assertEqual(results, [(URL, PDF)] * 3)
        download.assert_called_once()
