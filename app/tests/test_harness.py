"""Offline regression checks for author screening, website sources, and additional citations."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import patch
from citetree import dimensions
from citetree import experts
from citetree import insights
from citetree import open_text
from citetree import priority
from citetree import reporting
from citetree import server
from citetree.projects import Project, write_file


def byline(aid="A1", org="School", name="A Researcher"):
    return dict(
        ids=[aid],
        names=[name],
        orcids=[""],
        institutions=[[org]],
        institutionIds=[["I1"]],
        topics=["Optics"],
    )


class Registry(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "分析项目"
        self.project = Project(self.root / "A")
        self.project.data.mkdir(parents=True)
        self.stop = Event()
        self.job = dict(id="demo", inventoryRev=2, discipline="光学工程", researchField="衍射成像")
        self.rows = {(0, "W1"): dict(kind="external", status="no_link", people=byline(), title="<test>")}
        self.profiles = {
            "A1": dict(id="A1", display_name="A Researcher", summary_stats=dict(h_index=72))
        }
        self.config = dimensions.catalog()[0]

    @patch("citetree.experts.official")
    def test_dynamic_roster_and_cross_project_reuse(self, read):
        read.side_effect = (
            lambda url: url.split("/")[-2][:4]
            + ' Fellows <p class="_-name-Fellow">A Researcher</p><p class="_-affiliation-Fellow">School, China</p>'
        )

        def screen(project):
            return experts.prepare(project, self.job, self.rows, self.profiles, write_file, self.stop)

        data = screen(self.project)
        self.assertIn("A1", data["verified"])
        self.assertIn("Ptychography", data["terms"])
        self.assertNotIn("A1", self.config["profiles"])
        config = experts.config(self.config, data)
        job = dict(self.job, items=[], searchCount=3, searchTotal=3)
        stats, html, word = experts.coverage(
            job, self.rows, self.profiles, config, insights.author_matches, data, lambda a, b: a, False
        )
        self.assertEqual((stats["credentials"], stats["confirmed"], stats["analyzed"]), (1, 0, 0))
        self.assertIn("仅索引署名", html)
        self.assertIn("&lt;test&gt;", html)
        self.assertIn("A Researcher", word[-1]["body"])
        self.assertFalse(
            list(insights.author_matches(byline(org="Another"), self.profiles, config))[0][-1]
        )
        other = Project(self.root / "B")
        other.data.mkdir(parents=True)
        read.reset_mock()
        self.assertEqual(data["verified"], screen(other)["verified"])
        read.assert_not_called()
        self.assertEqual(
            experts.snapshot(other.data, dict(self.job, inventoryRev=3))["verified"], data["verified"]
        )
        self.assertFalse(experts.snapshot(other.data, dict(self.job, inventoryRev=1)))
        self.rows[(0, "W2")] = dict(self.rows[(0, "W1")], people=byline("A2"))
        self.assertFalse(screen(other)["verified"])

    @patch("citetree.experts.official", side_effect=TimeoutError)
    def test_no_directory_or_no_byline(self, read):
        self.rows[(0, "W2")] = dict(self.rows[(0, "W1")], people=byline(""))
        data = experts.prepare(self.project, self.job, self.rows, self.profiles, write_file, self.stop)
        self.assertEqual(data["missing"], 1)
        self.assertFalse(data["verified"])
        self.assertIn("TimeoutError", data["checks"].values())
        self.assertEqual(list(insights.author_matches(byline(), self.profiles, self.config))[0][3], None)

    @patch("citetree.discovery.author_profiles")
    def test_cache_expiry(self, api):
        self.profiles["A1"]["fetchedAt"] = int(experts.time.time())
        experts.reuse(self.project, {"A1"}, self.profiles, save=True)
        queue = type("Local", (), {"project": self.project})()
        output = {}
        priority.update_profiles(queue, self.project.data, output, {"A1"}, write_file, True, self.stop)
        api.assert_not_called()
        self.assertEqual(output, self.profiles)
        with patch("citetree.experts.time.time", return_value=9999999999):
            priority.update_profiles(queue, self.project.data, {}, {"A1"}, write_file, True, self.stop)
        api.assert_called_once_with(["A1"])

    @patch("citetree.experts.official")
    def test_orcid_self_assertion_is_insufficient(self, read):
        oid = "0000-0000-0000-0001"
        item = dict(
            organization={"name": "School"},
            source={"source-orcid": {"path": oid}},
            **{"role-title": "Professor"},
        )

        def fetch():
            read.return_value = json.dumps(
                {
                    "path": "/" + oid + "/employments",
                    "affiliation-group": [{"summaries": [{"employment-summary": item}]}],
                }
            )
            return experts.employment(oid)

        self.assertFalse(fetch())
        item["source"] = {"source-client-id": {"path": "client"}, "source-name": {"value": "School"}}
        self.assertEqual(fetch(), [["School", "Professor"]])
        item["end-date"] = {"year": "2023"}
        self.assertFalse(fetch())

    def test_aliases_and_field_separation(self):
        for field, text in [
            ("信息安全", "Information security"),
            ("衍射成像", "Ptychographic reconstruction"),
            ("光学成像", "Autofocusing"),
            ("光学工程", "Optics"),
        ]:
            self.assertTrue(dimensions.matches(field, [text]))
        self.assertFalse(dimensions.matches("衍射成像", ["security"]))


class FullText(TestCase):
    def test_open_text_lookup_is_batched_and_rechecks_title(self):
        body = "Readable paragraph. " * 70
        raw = f'<meta name="citation_doi" content="10.3390/a"><meta name="citation_title" content="Study"><article><div class="html-p">{body}</div><section id="html-references_list"><li data-content="1.">Target</li></section></article>'
        records = [dict(doi="10.3390/" + v, scope=0, source=v, pdf="none") for v in ["a", "b"]]
        meta = dict(
            doi="10.3390/a",
            title="Study",
            isOpenAccess="Y",
            journalIssn="0000-000X",
            journalVolume="1",
            issue="2",
            pageInfo="3",
        )
        with patch("citetree.open_text.lookup", return_value=[meta]) as query, patch(
            "citetree.open_text.read", return_value=raw
        ) as read:
            results = [
                open_text.retrieve(r["doi"], "Study", [], Event(), batch)
                for r, batch in open_text.batches(records, set(), Event())
            ]
        query.assert_called_once()
        read.assert_called_once_with("https://www.mdpi.com/0000-000X/1/2/3")
        self.assertEqual(results[0][0]["textSource"], "HTML")
        self.assertIn("1. Target", results[0][1][1])
        self.assertIsNone(results[1])
        for doi, title in [("10.3390/a", "Other title"), ("10.3390/c", "Study")]:
            with self.assertRaises(ValueError):
                open_text.parse(raw, doi, title, "HTML")

    def test_xml_reference_not_used_as_evidence(self):
        raw = (
            '<article><front><article-meta><article-id pub-id-type="doi">10.1000/x</article-id><title-group><article-title>Study</article-title></title-group></article-meta></front><body><p>'
            + "A result. " * 150
            + "</p></body><back><ref-list><ref>Example [4].</ref></ref-list></back></article>"
        )
        article = open_text.parse(raw, "10.1000/x", "Study", "XML")
        result = dict(
            quote="Example [4].",
            page=1,
            relation="external",
            sentiment="positive",
            institutions=[],
            textSource="fake",
        )
        with patch("citetree.server.infer", return_value=result):
            value = server.analyze(
                dict(article=article, model="test", en=False, target="Example", authors="Scholar")
            )
        self.assertEqual(value["quoteLocation"], "missing")
        self.assertNotIn("textSource", value)

    def test_additional_evidence_only_counts_primary(self):
        record = dict(kind="external", scope=0, source="W2")
        item = dict(
            relation="external",
            quoteTarget="target",
            page=1,
            quote="Primary [1].",
            sentiment="neutral",
            scope=0,
            source="W2",
        )
        other = dict(item, quote="Limit [1].", sentiment="critical")
        item["alternatives"] = [other, other, dict(other, quote="Other.", quoteTarget="other")]
        reporting.effective(item, record)
        self.assertEqual([x["sentiment"] for x in item["extraExcerpts"]], ["critical"])
        self.assertEqual(reporting.counts([item])["external"], 1)
        self.assertIn("Limit [1].", str(insights.evidence_input([item])))
        reporting.effective(item, dict(record, kind="self"))
        self.assertFalse(item["extraExcerpts"])
