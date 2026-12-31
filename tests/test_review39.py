"""Regressions from review v1.10. All external inputs are fixtures."""
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import json, sqlite3, shutil, hashlib
from citetree import experts, insights, knowledge, priority, reporting, server, public_search
from citetree.projects import Project, write_file
from tests.test_harness import byline
from tests.test_public_search import TITLE, DOI, AUTHOR


class Review(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "分析项目"
        self.project = Project(self.root / "A")
        self.project.data.mkdir(parents=True)
        self.stop = Event()
        self.job = dict(
            id="x",
            inventoryRev=1,
            searchCount=2,
            items=[dict(scope=0, source="W1", relation="external")],
        )

    def test_conflict_across_works(self):
        aid = "A5108093963"
        a = "0000-0001-0000-0001"
        b = "0000-0001-0000-0002"
        p = byline(aid, "University of Toronto", "Geoffrey E. Hinton")
        p["topics"] = []
        base = dict(
            profiles={aid: [p["names"][0], "University of Toronto", "Award", "https://example.org"]},
            min_h_index=50,
        )
        for first, last, expected in [
            (a, b, 0),
            (b, a, 0),
            (a, "https://orcid.org/" + a, 1),
            (a, "", 1),
        ]:
            rows = {
                (0, "W" + str(i)): dict(
                    kind="external", status="ok", people=dict(p, orcids=[x]), title="T"
                )
                for i, x in enumerate([first, last], 1)
            }
            data = experts.prepare(self.project, self.job, rows, {}, write_file, self.stop)
            cfg = experts.config(base, data)
            info, html, _ = experts.coverage(
                self.job, rows, {}, cfg, insights.author_matches, data, lambda a, b: a, False
            )
            self.assertEqual(
                (info["credentials"], info["confirmed"], info["identityPending"]),
                (expected, expected, 1 - expected),
            )
            if not expected:
                self.assertIn("身份待核", html)
                self.assertIn("W2", html)
                self.assertFalse(list(insights.author_matches(p, {}, cfg)))
                self.assertFalse(data["knowledge"]["matches"])
        self.assertIn(aid, knowledge.conflicts(data["candidates"], {aid: dict(orcid=b)}))

    def test_pdf_citations_do_not_identify_a_copy(self):
        target = f"{TITLE}\n{AUTHOR}\nhttps://doi.org/{DOI}"
        for s in [
            "A Survey of Light\nOther Writer\nDOI: 10.1000/other\nAbstract\nWe review "
            + TITLE
            + " by "
            + AUTHOR
            + " (https://doi.org/"
            + DOI
            + ").",
            target + "\nDOI: 10.1000/other",
            "Other\n1. References\n" + target,
            "Other\nII. Bibliography\n" + target,
            "Other\n1 Introduction\n" + target,
            "Other\n摘要\n" + target,
        ]:
            self.assertFalse(public_search.valid_pdf([s], TITLE, AUTHOR, DOI), s)
        self.assertTrue(
            public_search.valid_pdf([target + "\nAbstract\nDOI: 10.1000/other"], TITLE, AUTHOR, DOI)
        )
        self.assertTrue(
            public_search.valid_pdf(
                [TITLE.replace("Across", "\nAcross") + "\n" + AUTHOR], TITLE, AUTHOR, DOI
            )
        )

    def test_pending_quotes(self):
        main = dict(
            quote="Resolution improved [1].",
            quoteTarget="target",
            relation="unknown",
            unknownReason="author",
            sentiment="positive",
            page=1,
            institutions=[],
        )
        extra = dict(main, quote="It failed under noise [1].", sentiment="critical")
        choices = [
            extra,
            dict(extra, unknownReason="both"),
            dict(extra, quoteTarget="other"),
            dict(extra, quote="Noise."),
        ]
        with patch("citetree.server.infer", return_value=dict(main, alternatives=choices)) as infer:
            row = server.analyze(
                dict(
                    pdf=(None, [main["quote"] + " " + extra["quote"] + " Noise. Noise."]),
                    authors="Scholar",
                    target="T",
                    model="test",
                    en=True,
                )
            )
            self.assertEqual([e["unknownReason"] for e in row["alternatives"]], ["author"])
            for kind in ["unknown", "external", "self"]:
                reporting.effective(row, dict(kind=kind, scope=0, source="W1"))
                if kind == "external":
                    self.assertEqual([e["sentiment"] for e in row["extraExcerpts"]], ["critical"])
                    self.assertIn(extra["quote"], str(insights.evidence_input([row])))
                    self.assertEqual(reporting.counts([row]), dict(external=1, positive=1))
                else:
                    self.assertFalse(row["extraExcerpts"])
                    self.assertFalse(insights.evidence_input([row]))
            infer.assert_called_once()

    def test_pack_order(self):
        root = self.root / "copy"
        shutil.copytree(knowledge.ROOT, root)
        people = {"A1": [dict(name="Alan Edelman", orcid="", topics=[], orgs=[], source="W1")]}
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)

        def read(conn):
            return knowledge.audit(knowledge.select(conn, people), people, {}, [])

        original = read(db)
        records = knowledge.resolved(original)
        self.assertTrue(records["A1"])
        path = root / "manifest.json"
        meta = json.loads(path.read_bytes())
        obsolete = hashlib.sha256(json.dumps(meta, sort_keys=True).encode()).hexdigest()
        self.assertFalse(knowledge.resolved(dict(original, digest=obsolete)))
        meta["files"] = dict(reversed(list(meta["files"].items())))
        path.write_text(json.dumps(meta))
        with patch.object(knowledge, "ROOT", root):
            knowledge.catalog.cache_clear()
            self.addCleanup(knowledge.catalog.cache_clear)
            new = sqlite3.connect(":memory:")
            self.addCleanup(new.close)
            for data in original, read(db), read(new):
                self.assertEqual(knowledge.resolved(data), records)

    def test_cache_does_not_renew_on_copy(self):
        queue = SimpleNamespace(project=self.project)
        folder = self.project.data / "补阅元数据"
        folder.mkdir()
        old = dict(id="A1", display_name="A Researcher", summary_stats=dict(h_index=72))
        with patch("citetree.experts.time.time", return_value=100):
            experts.reuse(self.project, {"A1"}, {"A1": dict(old, fetchedAt=100)}, save=True)
        snap = (
            dict(scopes=[{}]),
            {(0, "W1"): dict(kind="external", title="T", people=json.dumps(dict(byline(), topics=[])))},
        )
        with patch("citetree.experts.time.time", return_value=100 + 31 * 86400), patch(
            "citetree.discovery.author_profiles", side_effect=TimeoutError
        ) as api:
            (folder / "authors.json").write_text(json.dumps({"A1": old}))
            result = insights.screen_authors(queue, self.job, snap, write_file, self.stop)
            api.assert_called_once()
            self.assertEqual(result["pendingProfiles"], ["A1"])
            experts.reuse(self.project, {"A1"}, {"A1": old}, save=True)
            output = {}
            experts.reuse(self.project, {"A1"}, output)
            self.assertFalse(output)
            second = Project(self.root / "B")
            second.data.mkdir(parents=True)
            with patch(
                "citetree.discovery.author_profiles", return_value=[dict(old, summary_stats=dict(h_index=80))]
            ) as refresh:
                priority.update_profiles(
                    SimpleNamespace(project=second),
                    second.data,
                    output,
                    {"A1"},
                    write_file,
                    True,
                    self.stop,
                )
                refresh.assert_called_once_with(["A1"])
                self.assertEqual(output["A1"]["summary_stats"]["h_index"], 80)
