import csv
import io
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from citetree.inventory import Inventory
from citetree.discovery import citation_page


def work(i, person=None):
    authors = [] if not person else [dict(author=dict(id=person, orcid=person, display_name=person))]
    return dict(id=f"W{i}", title=f"Paper {i}", authorships=authors)


def page(rows, count, cursor=None):
    return dict(results=rows, meta=dict(count=count, next_cursor=cursor))


class InventoryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = Inventory(self.root)
        self.addCleanup(self.store.pool.shutdown)
        self.lookup = patch("citetree.discovery.resolve", return_value=work(0, "A")).start()
        self.fetch = patch("citetree.discovery.citation_page").start()
        self.addCleanup(patch.stopall)
        self.paper = dict(title="Target")
        self.data = dict(auto=True, papers=[self.paper])

    def finish(self, timeout=15):
        self.store.pool.submit(lambda: None).result(timeout)
        return self.store.read(self.key)

    def start(self, timeout=15):
        self.key = self.store.submit(self.data)
        return self.finish(timeout)

    def test_large_and_duplicates(self):
        def fetch(key, cursor, start, end):
            start = 0 if cursor == "*" else int(cursor)
            return page(
                [work(i) for i in range(start, start + 100)],
                10100,
                str(start + 100) if start < 10000 else None,
            )

        self.fetch.side_effect = fetch
        # This case commits 101 pages to disk, which can exceed 15s on Windows CI.
        j = self.start(timeout=180)["job"]
        self.assertEqual((j["count"], j["state"]), (10100, "done"))
        self.assertEqual(self.store.read(dict(self.key, offset=10000))["rows"][0]["source"], "W10000")
        self.assertEqual(self.store.read(dict(self.key, rev=3))["matches"], 100)

    def test_duplicate_cursor_recheck(self):
        self.fetch.side_effect = [
            page([work(1)], 2, "x"),
            page([work(1)], 2, "x"),
            page([work(1), work(2)], 2),
        ]
        j = self.start()["job"]
        self.assertEqual((j["state"], j["count"], j["scopes"][0]["status"]), ("partial", 1, "cycle"))
        self.store.control(dict(self.key, action="resume"))
        j = self.finish()["job"]
        self.assertEqual((j["count"], j["state"]), (2, "done"))

    def test_replacement_across_scans_and_interruption(self):
        full = page([work(2), work(3)], 2)
        self.fetch.side_effect = [
            page([work(1)], 2),
            full,
            full,
            page([work(4)], 2, "next"),
            OSError("offline"),
            page([work(5)], 2),
        ]
        first = self.start()["job"]
        self.assertEqual(first["state"], "partial")
        for action in ("resume", "rescan"):
            self.store.control(dict(self.key, action=action))
            result = self.finish()
            scope = result["job"]["scopes"][0]
            self.assertEqual((scope["count"], scope["total"], result["job"]["state"]), (2, 2, "done"))
            self.assertEqual([r["source"] for r in result["rows"]], ["W2", "W3"])
            self.assertEqual(
                [r["source"] for r in self.store.read(dict(self.key, history=True))["rows"]], ["W1"]
            )
        self.store.control(dict(self.key, action="rescan"))
        partial = self.finish()
        self.assertEqual(partial["job"]["state"], "partial")
        self.assertEqual([r["source"] for r in partial["rows"]], ["W2", "W3"])
        self.store.control(dict(self.key, action="resume"))
        done = self.finish()
        self.assertEqual(done["job"]["scopes"][0]["scan"], partial["job"]["scopes"][0]["scan"])
        self.assertEqual([r["source"] for r in self.store.analysis_rows(done["job"])], ["W4", "W5"])
        self.assertEqual(self.store.read(dict(self.key, rev=first["rev"]))["rows"][0]["source"], "W1")
        self.assertEqual(
            [r["source"] for r in self.store.read(dict(self.key, rev=partial["job"]["rev"]))["rows"]],
            ["W2", "W3"],
        )

    def test_legacy_history_migration_and_returning_id(self):
        self.fetch.side_effect = [page([work(1)], 1), page([work(2)], 1), page([work(1)], 1)]
        original = self.start()["job"]
        with self.store.db() as db:
            db.execute("DROP TABLE scan_hits")
        self.store = Inventory(self.root)
        self.addCleanup(self.store.pool.shutdown)
        self.store.control(
            dict(
                self.key,
                action="check",
                rev=original["rev"],
                scope=0,
                source="W1",
                kind="excluded",
                note="Checked separately",
            )
        )
        self.store.control(dict(self.key, action="rescan"))
        second = self.finish()
        self.assertEqual(second["job"]["excluded"], 0)
        historical = self.store.read(dict(self.key, history=True))
        self.assertEqual(historical["rows"][0]["note"], "Checked separately")
        self.store.control(dict(self.key, action="rescan"))
        current = self.finish()
        self.assertEqual((current["job"]["excluded"], current["job"]["count"]), (1, 1))
        self.assertEqual(current["rows"][0]["source"], "W1")
        self.assertEqual(
            self.store.read(dict(self.key, rev=original["rev"]))["rows"][0]["kind"], "unknown"
        )

    def test_rescan_commits_authors_and_urls_only_at_end(self):
        a = dict(
            work(1, "A"),
            publication_year=2020,
            locations=[dict(is_oa=True, pdf_url="https://arxiv.org/pdf/1")],
        )
        b = dict(work(1, "B"), publication_year=2021)
        self.data["fullText"] = True
        self.fetch.side_effect = [page([a], 1), page([b], 2, "next"), TimeoutError(), page([b], 1)]
        first = self.start()["job"]
        self.assertEqual(first["self"], 1)
        self.store.control(dict(self.key, action="rescan"))
        midway = self.finish()
        self.assertEqual((midway["rows"][0]["year"], midway["rows"][0]["pdf"]), ("2020", "link"))
        self.store.control(dict(self.key, action="rescan"))
        final = self.finish()
        self.assertEqual(
            (final["job"]["external"], final["job"]["self"], final["job"]["links"]), (1, 0, 0)
        )
        self.assertEqual(final["rows"][0]["year"], "2021")
        row = next(self.store.analysis_rows(final["job"]))
        self.assertEqual(row["urls"], "[]")
        for j in (first, midway["job"]):
            old = self.store.read(dict(self.key, rev=j["rev"]))["rows"][0]
            self.assertEqual((old["kind"], old["year"], old["names"]), ("self", "2020", "A"))

    def test_changed_author_flags_conflicting_human_review(self):
        self.fetch.side_effect = [page([work(1, "B")], 1), page([work(1, "A")], 1)]
        first = self.start()["job"]
        self.store.control(
            dict(
                self.key,
                action="check",
                rev=first["rev"],
                scope=0,
                source="W1",
                kind="external",
                verified=True,
                note="Original evidence",
            )
        )
        self.store.control(dict(self.key, action="rescan"))
        result = self.finish()["rows"][0]
        self.assertEqual((result["kind"], result["basis"]), ("unknown", "review_conflict"))
        self.assertIn("Original evidence", result["note"])

    def test_rescan_retains_verified_citation(self):
        self.fetch.side_effect = [page([work(1)], 1), page([], 0)]
        j = self.start()["job"]
        self.store.control(
            dict(
                self.key,
                action="check",
                rev=j["rev"],
                scope=0,
                source="W1",
                kind="external",
                verified=True,
                note="p. 12",
            )
        )
        self.store.control(dict(self.key, action="rescan"))
        result = self.finish()
        self.assertEqual((result["job"]["external"], result["job"]["scopes"][0]["count"]), (1, 0))
        self.assertEqual(result["rows"][0]["note"], "p. 12")

    def test_unknown_or_invalid_count(self):
        self.fetch.return_value = page([], None)
        self.assertEqual(self.start()["job"]["state"], "partial")
        self.fetch.return_value = page([], 0)
        self.assertEqual(self.start()["job"]["state"], "done")
        self.fetch.return_value = page([], 5)
        self.assertEqual(self.start()["job"]["state"], "partial")

    def test_restart_and_resume(self):
        entered, release = threading.Event(), threading.Event()

        def fetch(key, cursor, start, end):
            if cursor == "*":
                return page([work(1)], 2, "next")
            entered.set()
            release.wait(5)
            return page([work(2)], 2)

        self.fetch.side_effect = fetch
        self.key = self.store.submit(self.data)
        self.assertTrue(entered.wait(5))
        self.store.control(dict(self.key, action="pause"))
        release.set()
        self.assertEqual(self.finish()["job"]["state"], "paused")
        self.store.pool.shutdown()
        self.store = Inventory(self.root)
        self.addCleanup(self.store.pool.shutdown)
        self.store.control(dict(self.key, action="resume"))
        self.assertEqual(self.finish()["job"]["count"], 2)
        self.assertEqual([c.args[1] for c in self.fetch.call_args_list], ["*", "next", "next"])

    def test_mixed_and_partial(self):
        self.paper["sources"] = [dict(name="material.txt", data="YWJj")] * 2
        self.data["papers"].append(dict(title="Other"))
        self.lookup.side_effect = [work(0, "A"), None]
        self.fetch.return_value = page([work(1, "A"), work(2, "B"), work(3)], 3)
        j = self.start()["job"]
        self.assertEqual(
            (j["count"], j["manual"], j["self"], j["external"], j["unknown"]), (4, 1, 1, 1, 2)
        )
        self.assertEqual(j["state"], "partial")
        data = self.store.read(dict(self.key, q="nonexistent"), True)
        self.assertEqual(len(list(csv.reader(io.StringIO(data.decode("utf-8-sig"))))), 3)

    def test_manual_revisions(self):
        self.data["auto"] = False
        self.paper["sources"] = [dict(name="=file.txt", data="YWJj")]
        result = self.start()
        self.fetch.assert_not_called()
        change = dict(
            self.key,
            action="check",
            rev=1,
            scope=0,
            source=result["rows"][0]["source"],
            kind="external",
            note="p. 4",
        )
        with self.assertRaises(ValueError):
            self.store.control(change)
        self.store.control(dict(change, verified=True))
        with self.assertRaises(ValueError):
            self.store.control(change)
        self.store.control(dict(change, rev=2, kind="excluded", note="wrong target"))
        for rev, kind in enumerate(("unknown", "external", "excluded"), 1):
            req = dict(self.key, rev=rev, kind=kind, scope=0)
            self.assertEqual(self.store.read(req)["job"][kind], 1)
            data = self.store.read(req, True).decode("utf-8-sig")
            self.assertIn("'" + "=file.txt", data)
            self.assertIn("," + kind + ",", data)
        self.store.control(dict(self.key, action="delete"))
        self.assertEqual(self.store.tasks(), [])

    @patch.dict("os.environ", {"OPENALEX_API_KEY": ""})
    @patch("citetree.discovery.works")
    def test_numbered(self, works):
        works.return_value = page([work(1)], 190)
        result = citation_page("W0", "*", None, 2015)
        self.assertEqual(result["meta"]["next_cursor"], "page:2")
        self.assertNotIn("has_pdf", works.call_args.kwargs["filter"])

    def test_default_export_independent_of_full_text(self):
        from citetree.server import submit_analysis
        from unittest.mock import Mock
        reports = Mock()
        self.fetch.return_value = page([work(1)], 1)
        with patch("citetree.server.models", side_effect=AssertionError("Model not needed")):
            self.key = submit_analysis(self.data, self.store, reports)
        j = self.finish()["job"]
        reports.submit.assert_not_called()
        self.assertEqual(self.store.csv_path(j).read_bytes(), self.store.read(self.key, True))
        self.assertIn("Paper 1", self.store.csv_path(j).read_text(encoding="utf-8-sig"))

    @patch("citetree.server.models", return_value={"API": False})
    def test_missing_model_still_exports(self, models):
        from citetree.server import submit_analysis
        from unittest.mock import Mock
        self.fetch.return_value = page([], 0)
        reports = Mock()
        self.key = submit_analysis(dict(self.data, fullText=True, model="API"), self.store, reports)
        self.assertEqual(self.key["fullTextIssue"], "model")
        reports.submit.assert_not_called()
        j = self.finish()["job"]
        self.assertIn("scope", self.store.csv_path(j).read_text(encoding="utf-8-sig"))

    @patch("citetree.server.models", return_value={"Codex": True})
    def test_optional_analysis_also_exports(self, models):
        from citetree.server import submit_analysis
        from unittest.mock import Mock
        reports = Mock()
        reports.submit.return_value = {"id": "report"}
        self.fetch.side_effect = TimeoutError()
        self.key = submit_analysis(dict(self.data, fullText=True, model="Codex"), self.store, reports)
        j = self.finish()["job"]
        self.assertEqual(self.key["reportId"], "report")
        self.assertEqual(reports.submit.call_args.args[0]["inventoryId"], j["id"])
        self.assertIn("partial", self.store.csv_path(j).read_text(encoding="utf-8-sig"))
