import base64
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from citetree.inventory import Inventory
from citetree.projects import Projects
from citetree.server import submit_analysis
from citetree.workspace import Queue


class ProjectTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.env = patch.dict("os.environ", CITETREE_DATA=tmp.name)
        self.env.start()
        self.addCleanup(self.env.stop)
        self.model = Mock(
            return_value=dict(
                relation="external",
                sentiment="positive",
                quote="A < B",
                image=base64.b64encode(b"image").decode(),
            )
        )
        self.data = dict(
            papers=[dict(title="../Example: Paper", sources=[dict(name="note.txt", data="YWJj")])],
            auto=False,
            model="test",
        )
        self.library = self.load()

    def load(self, reader=None):
        legacy = Queue(self.model, reader or (lambda raw: (None, ["text"])))
        legacy.inventory = Inventory(legacy.root)
        self.addCleanup(legacy.pool.shutdown)
        self.addCleanup(legacy.inventory.pool.shutdown)
        return Projects(legacy)

    def wait(self):
        self.library.legacy.inventory.pool.submit(lambda: None).result(10)
        self.library.legacy.pool.submit(lambda: None).result(10)

    def review(self, q, kind, scope=None):
        j = q.inventory.tasks()[0]
        rows = q.inventory.read(dict(id=j["id"]))["rows"]
        for r in rows:
            if scope is not None and r["scope"] != scope:
                continue
            q.inventory.control(
                dict(
                    id=j["id"],
                    rev=q.inventory.tasks()[0]["rev"],
                    action="check",
                    scope=r["scope"],
                    source=r["source"],
                    kind=kind,
                    verified=True,
                    note="Checked reference and author lists",
                )
            )
            q.refresh_report(j["id"])
        q.pool.submit(lambda: None).result(10)

    def test_isolation_and_reopen(self):
        old = self.library.legacy.inventory.submit(self.data)
        first = self.library.submit(self.data, submit_analysis)
        second = self.library.submit(self.data, submit_analysis)
        folder = self.library.lookup(first["id"]).project.folder
        self.assertEqual(folder.parent, self.library.root)
        self.assertNotEqual(folder, self.library.lookup(second["id"]).project.folder)
        self.assertEqual(len(self.library.tasks()), 3)
        self.assertTrue((folder / "他引清单.csv").exists())
        self.assertNotIn("YWJj", (folder / "项目配置.json").read_text())
        self.assertFalse(list((folder / "论文全文").iterdir()))
        self.assertFalse(self.model.called)
        restarted = self.load()
        self.assertEqual(len(restarted.tasks()), 3)
        self.assertEqual(restarted.lookup(first["id"]).project.folder, folder)
        self.assertIs(restarted.lookup(old["id"]), restarted.legacy)
        if sys.platform == "win32":
            with patch("citetree.projects.os.startfile") as startfile:
                restarted.open(first["id"])
                startfile.assert_called_once_with(folder)
        else:
            with patch("citetree.projects.subprocess.run") as run:
                restarted.open(first["id"])
                self.assertEqual(run.call_args.args[0][-1], str(folder))
        restarted.archive(first["id"])
        self.assertEqual(len(restarted.tasks()), 2)
        self.assertTrue((folder.parent.parent / "已归档项目" / folder.name / "他引清单.csv").exists())
        self.assertEqual(len(self.load().tasks()), 2)

    @patch("citetree.server.models", return_value={"test": True})
    def test_author_report_reuses_paper_evidence(self, _):
        papers = [
            dict(title=title, authors="Example", sources=[dict(name="note.txt", data="YWJj")])
            for title in ("Alpha", "Beta")
        ]
        self.model.side_effect = lambda data: dict(
            relation="external",
            sentiment="positive" if data["target"] == "Alpha" else "critical",
            page=1,
            quote="Text",
            institutions=["Peking University"],
        )
        data = dict(self.data, papers=papers, fullText=True, reportMode="author", reportAuthor="Example")
        with self.assertRaises(ValueError):
            self.library.submit(data, submit_analysis)
        result = self.library.submit(dict(data, authorConfirmed=True), submit_analysis)
        self.wait()
        q = self.load().lookup(result["reportId"])
        self.assertFalse(q.project.warning)
        view = q.access("/report", dict(id=result["reportId"]))
        self.assertEqual(view["view"], "author")
        self.assertEqual((view["positive"], view["external"]), (0, 0))
        self.review(q, "external")
        view = q.access("/report", dict(id=result["reportId"]))
        self.assertEqual((view["positive"], view["external"]), (1, 2))
        self.assertEqual((view["insights"]["works"], view["insights"]["edges"]), (1, 2))
        self.assertIn("同时引用", view["insights"]["html"])
        compact = q.access("/overview", dict(id=result["reportId"]))
        self.assertEqual(compact["view"], "author")
        self.assertEqual(compact["revision"], view["inventoryRev"])
        self.assertIn('class="cv-funnel"', compact["html"])
        self.assertNotIn('class="cv-quotes"', compact["html"])
        self.assertNotIn("items", compact)
        self.assertIn(
            "Citing works", q.access("/overview", dict(id=result["reportId"], view="0", en=True))["html"]
        )
        self.assertEqual(len(view["appendix"]["entries"]), 2)
        self.assertTrue((q.project.folder / "分析报告/作者汇总报告.html").exists())
        self.assertEqual(q.access("/report", dict(id=result["reportId"], view="1"))["positive"], 0)
        self.review(q, "excluded", scope=0)
        for key, expected in [("0", 0), ("1", 1), ("author", 1)]:
            report = q.access("/report", dict(id=result["reportId"], view=key))
            self.assertEqual(
                (report["external"], report["positive"], report["insights"]["edges"]),
                (expected, 0, expected),
            )
        self.assertEqual(q.access("/overview", dict(id=result["reportId"], view="0"))["html"], "")
        self.assertEqual(self.model.call_count, 2)

    @patch("citetree.server.models", return_value={"test": True})
    def test_synthesis_saved_once_per_eligible_paper(self, _):
        self.library.legacy.synthesize = Mock(
            return_value={"points": [dict(heading="Finding", text="A & B", refs=[1, 2])]}
        )
        self.model.side_effect = lambda data: dict(
            relation="external",
            sentiment="positive",
            page=1,
            quote="Text",
            verifiedAffiliations=[
                dict(name="Microsoft Research Asia", byline="Author\nMicrosoft Research Asia", page=1)
            ],
        )
        papers = [
            dict(
                title="Alpha",
                authors="Example",
                sources=[dict(name="note.txt", data=d) for d in ["YWJj", "ZGVm"]],
            )
        ]
        result = self.library.submit(dict(self.data, papers=papers, fullText=True), submit_analysis)
        self.wait()
        q = self.library.lookup(result["reportId"])
        key = dict(id=result["reportId"])
        pending = q.access("/report", key)
        self.assertEqual(pending["items"][0]["modelRelation"], "external")
        self.assertEqual(pending["items"][0]["relation"], "unknown")
        self.library.legacy.synthesize.assert_not_called()
        self.review(q, "external")
        for _ in range(2):
            data = q.access("/report", dict(id=result["reportId"]))
            self.assertIn("A &amp; B", data["insights"]["html"])
        self.review(q, "excluded")
        for rev, expected in [(1, 0), (3, 2), (5, 0)]:
            data = q.access("/report", dict(key, rev=rev))
            self.assertEqual(
                (
                    data["inventoryRev"],
                    data["external"],
                    data["positive"],
                    data["insights"]["dimensions"]["companies"]["works"],
                ),
                (rev, expected, expected, expected),
            )
            self.assertEqual("A &amp; B" in data["insights"]["html"], bool(expected))
        self.assertNotIn("A &amp; B", (q.project.folder / "分析报告/他引分析报告.html").read_text())
        self.assertEqual(q.access("/tasks", {})[0]["positive"], 0)
        self.library.legacy.synthesize.assert_called_once()
        self.assertFalse(q.project.warning)

    @patch("citetree.server.models", return_value={"test": True})
    @patch("citetree.discovery.resolve", return_value=dict(id="W77"))
    @patch("citetree.discovery.download", return_value=b"%PDF-first")
    @patch("citetree.discovery.citation_page")
    def test_previous_projects_and_archive_without_open_link(self, page, download, *args):
        self.library.legacy.read_pdf = lambda raw: (None, ["Test\nDOI: 10.1234/foo"])
        record = dict(
            id="W12",
            title="Test",
            doi="https://doi.org/10.1234/Foo",
            locations=[dict(is_oa=True, pdf_url="https://arxiv.org/pdf/12")],
        )
        page.return_value = dict(meta=dict(count=1, next_cursor=None), results=[record])
        data = dict(self.data, auto=True, fullText=True, papers=[dict(title="A")])

        def run():
            key = self.library.submit(data, submit_analysis)["reportId"]
            self.wait()
            q = self.library.lookup(key)
            self.assertFalse(q.project.warning)
            return key, q, q.access("/report", dict(id=key))

        k1, q1, r1 = run()
        self.assertEqual(r1["reused"], 0)
        self.assertEqual(r1["items"][0]["pdfOrigin"], "download")
        record["locations"] = []
        k2, q2, r2 = run()
        self.assertEqual((r2["analyzed"], r2["reused"], r2["unavailable"]), (1, 1, 0))
        self.assertEqual(r2["items"][0]["pdfOrigin"], "project")
        self.assertIn("项目库复用", q2.status_csv(k2).decode())
        local = q2.project.folder / "论文全文/W12.pdf"
        self.assertFalse(local.samefile(q1.project.folder / "论文全文/W12.pdf"))
        self.library.archive(k1)
        self.assertEqual(local.read_bytes(), b"%PDF-first")
        self.library.archive(k2)
        record.update(id="W13", doi="10.1234/foo")
        k3, q3, r3 = run()
        self.assertEqual(r3["items"][0]["pdfOrigin"], "archive")
        self.assertIn("归档复用", q3.status_csv(k3).decode())
        self.assertEqual((q3.project.folder / "论文全文/W13.pdf").read_bytes(), b"%PDF-first")
        self.assertEqual(self.model.call_count, 3)
        download.assert_called_once()

    @patch("citetree.server.models", return_value={"test": True})
    def test_review_specific_quote_and_correct_year(self, _):
        from citetree import insights

        self.model.side_effect = lambda _: dict(
            quote="It helps [2]",
            quoteContext="It helps [2], but only on sparse graphs.",
            page=1,
            reason="Other work",
            relation="unrelated",
            sentiment="positive",
        )
        papers = [
            dict(title=title, authors="Example", sources=[dict(name="note.txt", year=year, data="YWJj")])
            for title, year in (("A", 2021), ("B", 2022))
        ]
        result = self.library.submit(
            dict(
                self.data,
                papers=papers,
                fullText=True,
                reportMode="author",
                reportAuthor="Example",
                authorConfirmed=True,
            ),
            submit_analysis,
        )
        self.wait()
        q = self.library.lookup(result["reportId"])
        key = dict(id=result["reportId"])
        inv = dict(id=result["id"])
        self.review(q, "external")
        initial = q.access("/report", key)
        self.assertEqual((initial["external"], initial["positive"]), (0, 0))
        self.assertFalse(insights.evidence_input(initial["items"]))
        for i in (0, 1, 0):
            current = q.inventory.read(inv)
            q.attach_excerpts(current)
            row = current["rows"][i]
            q.inventory.control(
                dict(
                    inv,
                    action="check",
                    scope=i,
                    source=row["source"],
                    rev=current["job"]["rev"],
                    kind="external",
                    note="Marker verified",
                    verified=True,
                    quoteKey=row["excerpt"]["excerptKey"],
                    quoteDecision="target",
                    yearOverride="2023" if row.get("quoteDecision") else "",
                )
            )
            q.refresh_report(inv["id"])
            if i == 1:
                self.assertEqual(q.access("/report", key)["insights"]["pendingYears"], 1)
        report = q.access("/report", key)
        self.assertEqual(
            (report["positive"], report["insights"]["works"], report["insights"]["pendingYears"]),
            (2, 1, 0),
        )
        charts = [r["chart"] for r in report["insights"]["word"] if "chart" in r]
        self.assertEqual(charts[0]["values"], [("2023", 1)])
        self.assertIn(
            "<mark>It helps [2]</mark>, but only on sparse graphs.",
            (q.project.folder / "分析报告/作者汇总报告.html").read_text(),
        )
        self.assertEqual(q.access("/report", dict(key, rev=initial["inventoryRev"]))["external"], 0)

    def test_invalid_submission(self):
        with self.assertRaises(ValueError):
            self.library.submit(dict(self.data, papers=[dict(title="invalid")]), submit_analysis)
        self.assertEqual(list(self.library.root.iterdir()), [])

    @patch("citetree.server.models", return_value={"test": True})
    @patch(
        "citetree.discovery.resolve",
        return_value=dict(id="W77", authorships=[dict(author=dict(id="A1", display_name="James Li"))]),
    )
    @patch("citetree.discovery.citation_page")
    @patch(
        "citetree.discovery.author_profiles",
        return_value=[dict(id="A2", display_name="Alex Reed", summary_stats={"h_index": 63})],
    )
    @patch("citetree.public_search.Finder.find", return_value=None)
    def test_report_embeds_all_records_without_readable_pdfs(self, finder, profiles, page, *_):
        page.return_value = dict(
            meta=dict(count=30, next_cursor=None),
            results=[
                dict(
                    id=f"W{i}",
                    title=f"Paper <{i}>",
                    authorships=[
                        dict(author=dict(id="A1" if i == 0 else "A2", display_name="Alex Reed"))
                    ],
                )
                for i in range(30)
            ],
        )
        result = self.library.submit(
            dict(self.data, auto=True, fullText=True, papers=[dict(title="Test")]), submit_analysis
        )
        self.wait()
        q = self.library.lookup(result["id"])
        report = q.access("/report", dict(id=result["reportId"]))
        self.assertEqual((report["total"], report["unavailable"], report["analyzed"]), (29, 29, 0))
        self.assertEqual(len(report["appendix"]["entries"]), 30)
        self.assertIn("已跳过", report["appendix"]["entries"][0]["detail"])
        self.assertIn("无 PDF 链接", report["appendix"]["entries"][-1]["detail"])
        file = q.project.folder / "分析报告/他引分析报告.html"
        self.assertIn("Paper &lt;29&gt;", file.read_text())
        self.assertNotIn("../他引清单.csv", file.read_text())
        j = q.inventory.tasks()[0]
        q.inventory.control(
            dict(
                id=j["id"],
                action="check",
                rev=j["rev"],
                source="W1",
                scope=0,
                kind="excluded",
                note="Checked <record>",
            )
        )
        q.refresh_report(j["id"])
        self.assertIn("Checked &lt;record&gt;", file.read_text())
        self.assertEqual(report["reading"]["count"], 29)
        self.assertEqual(q.index[result["reportId"]]["reading"]["count"], 28)
        self.assertIn("建议人工核查清单.html", file.read_text())
        shortlist = (file.parent / "建议人工核查清单.html").read_text()
        self.assertIn("h 63", shortlist)
        self.assertIn("Paper &lt;29&gt;", shortlist)
        self.assertNotIn("Paper &lt;1&gt;", shortlist)
        profiles.assert_called_once_with(["A2"])
        self.assertEqual(finder.call_count, 29)
        self.model.assert_not_called()

    @patch("citetree.server.models", return_value={"test": True})
    @patch("citetree.discovery.resolve", return_value=dict(id="W77"))
    @patch("citetree.discovery.download", return_value=b"%PDF-test")
    @patch("citetree.discovery.citation_page")
    def test_shared_paper_and_report(self, page, download, *args):
        self.library.legacy.read_pdf = lambda raw: (None, ["source\nDOI: 10.1234/source"])
        page.return_value = dict(
            meta=dict(count=1, next_cursor=None),
            results=[
                dict(
                    id="W12",
                    title="source",
                    doi="10.1234/source",
                    locations=[dict(is_oa=True, pdf_url="https://arxiv.org/pdf/12")],
                )
            ],
        )
        data = dict(self.data, auto=True, fullText=True, papers=[dict(title="A"), dict(title="B")])
        result = self.library.submit(data, submit_analysis)
        self.wait()
        q = self.library.lookup(result["reportId"])
        self.assertIs(q, self.library.lookup(result["id"]))
        folder = q.project.folder
        download.assert_called_once()
        self.assertEqual(self.model.call_count, 2)
        self.assertEqual(q.index[result["reportId"]]["reused"], 1)
        self.assertEqual((folder / "论文全文/W12.pdf").read_bytes(), b"%PDF-test")
        self.assertEqual(len(list((folder / "引用证据").glob("*.png"))), 2)
        self.assertTrue((folder / "分析结果/处理明细.csv").exists())
        directory = folder / "分析报告"
        self.assertFalse((directory / "作者汇总报告.html").exists())
        self.assertFalse(q.project.warning)
        restored = self.load().lookup(result["reportId"])
        for i in (0, 1):
            file = f"单篇报告-{i+1:03}.html"
            self.assertIn(file, (directory / "他引分析报告.html").read_text())
            self.assertIn("A &lt; B", (directory / file).read_text())
            view = restored.access("/report", dict(id=result["reportId"], view=i))
            self.assertEqual([r["target"] for r in view["items"]], ["AB"[i]])
            self.assertEqual(len(view["appendix"]["entries"]), 1)
            self.assertEqual(view["done"], 1)
            self.assertEqual(view["total"], 1)
        with self.assertRaises(ValueError):
            restored.access("/report", dict(id=result["reportId"], view="author"))
        self.assertEqual(len(json.loads((folder / "项目配置.json").read_text())["papers"]), 2)

    @patch("citetree.server.models", return_value={"test": True})
    @patch("citetree.discovery.resolve", return_value=dict(id="W77"))
    @patch("citetree.discovery.download", return_value=b"%PDF-test")
    @patch("citetree.discovery.citation_page")
    def test_resume_project(self, page, download, *args):
        import threading

        entered = threading.Event()
        release = threading.Event()

        def analyze(data):
            entered.set()
            release.wait(5)
            return {"relation": "external", "sentiment": "neutral"}

        self.model.side_effect = analyze
        download.side_effect = lambda url: b"%PDF-" + url.split("/")[-1].encode()
        self.library.legacy.read_pdf = lambda raw: (
            None,
            ["paper " + raw[-1:].decode() + "\nDOI: 10.1234/" + raw[-1:].decode()],
        )
        page.return_value = dict(
            meta=dict(count=2, next_cursor=None),
            results=[
                dict(
                    id=f"W{i}",
                    title=f"paper {i}",
                    doi=f"10.1234/{i}",
                    locations=[dict(is_oa=True, pdf_url=f"https://arxiv.org/pdf/{i}")],
                )
                for i in (1, 2)
            ],
        )
        result = self.library.submit(
            dict(self.data, auto=True, fullText=True, papers=[dict(title="A")]), submit_analysis
        )
        key = {"id": result["reportId"]}
        q = self.library.lookup(key["id"])
        self.assertTrue(entered.wait(5))
        q.access("/stop-analysis", key)
        release.set()
        self.wait()
        self.assertEqual(q.access("/report", key)["done"], 1)
        self.library = self.load(self.library.legacy.read_pdf)
        q = self.library.lookup(key["id"])
        choice = dict(model="Codex", modelId="gpt-6.3-astra", effort="medium")
        q.access("/resume-analysis", dict(key, **choice))
        self.wait()
        self.assertEqual(q.access("/report", key)["done"], 2)
        for k, v in choice.items():
            self.assertEqual(self.model.call_args.args[0][k], v)
            self.assertEqual(q.access("/report", key)[k], v)
            self.assertEqual(json.loads((q.project.folder / "项目配置.json").read_text())[k], v)
        self.assertEqual(self.model.call_count, 2)
        self.assertEqual(download.call_count, 2)
        self.assertEqual(len(list(self.library.root.iterdir())), 1)

    @patch("citetree.server.models", return_value={"test": True})
    @patch(
        "citetree.discovery.resolve",
        return_value=dict(id="W77", authorships=[dict(author=dict(id="A11", display_name="Ann Jones"))]),
    )
    @patch("citetree.discovery.author_profiles", return_value=[dict(id="A22", display_name="Joe Smith")])
    @patch("citetree.discovery.citation_page")
    @patch("citetree.open_text.read")
    def test_repository_to_report(self, read, page, profiles, *_):
        from citetree import server

        page.return_value = dict(
            meta=dict(count=1, next_cursor=None),
            results=[
                dict(
                    id="W99",
                    title="A study",
                    doi="https://doi.org/10.1234/study",
                    authorships=[dict(author=dict(id="A22", display_name="Joe Smith"))],
                )
            ],
        )
        meta = dict(doi="10.1234/study", title="A study", isOpenAccess="Y", pmcid="PMC123")
        read.side_effect = [
            json.dumps(dict(hitCount=1, resultList=dict(result=[meta]))),
            '<article><front><article-meta><article-id pub-id-type="doi">10.1234/study</article-id><title-group><article-title>A study</article-title></title-group></article-meta></front><body><p>We used the method [4]. '
            + "Other text. " * 110
            + "</p></body><back><ref-list><ref>Target</ref></ref-list></back></article>",
        ]
        self.library.legacy.analyze = server.analyze
        response = dict(
            quote="We used the method [4].",
            page=1,
            authors="Joe Smith",
            reason="Method",
            relation="external",
            quoteTarget="target",
            sentiment="neutral",
            institutions=[],
        )
        with patch("citetree.server.infer", return_value=response) as model, patch(
            "citetree.public_search.Finder.find", return_value=None
        ):
            result = self.library.submit(
                dict(
                    self.data,
                    auto=True,
                    fullText=True,
                    papers=[dict(title="Target", authors="Ann Jones")],
                ),
                submit_analysis,
            )
            self.wait()
        q = self.library.lookup(result["id"])
        report = q.access("/report", dict(id=result["reportId"]))
        self.assertEqual((report["analyzed"], report["external"], report["downloaded"]), (1, 1, 0))
        self.assertEqual(report["items"][0]["textSource"], "XML")
        self.assertEqual(report["insights"]["coverage"]["profiles"], 1)
        self.assertIn("Joe Smith", model.call_args.args[0])
        self.assertIn("XML", q.status_csv(result["reportId"]).decode())
        self.assertIn("查看 XML 原文", (q.project.folder / "分析报告/他引分析报告.html").read_text())

    @patch("citetree.server.models", return_value={"test": True})
    @patch(
        "citetree.discovery.resolve",
        return_value=dict(id="W77", authorships=[dict(author=dict(id="A11", display_name="Ann Jones"))]),
    )
    @patch("citetree.discovery.author_profiles", return_value=[dict(id="A22", display_name="Joe Smith")])
    @patch("citetree.discovery.citation_page")
    @patch("citetree.open_text.retrieve", return_value=None)
    @patch("citetree.public_search.Finder.group")
    @patch("citetree.discovery.download", return_value=b"%PDF-copy")
    def test_missing_then_public_copy_on_rescan(self, download, group, article, page, *_):
        title = "A new method for lens testing"
        page.return_value = dict(
            meta=dict(count=1, next_cursor=None),
            results=[
                dict(
                    id="W99",
                    title=title,
                    doi="https://doi.org/10.1234/study",
                    authorships=[dict(author=dict(id="A22", display_name="Joe Smith"))],
                )
            ],
        )
        download.side_effect = [b"%PDF-wrong", b"%PDF-copy"]
        self.library.legacy.read_pdf = lambda raw: (
            None,
            [
                "Survey\n1. References\n" + title + "\nJoe Smith"
                if raw == b"%PDF-wrong"
                else title + "\nJoe Smith\nWe used [3]."
            ],
        )
        self.model.return_value = dict(
            relation="external",
            quoteTarget="target",
            sentiment="neutral",
            quote="We used [3].",
            page=1,
            reason="checked",
        )
        group.side_effect = [
            ["https://arxiv.org/abs/2301.00001v1"],
            [],
            [],
            ["https://arxiv.org/abs/2301.00001v2"],
        ]
        result = self.library.submit(
            dict(self.data, auto=True, fullText=True, papers=[dict(title="Test")]), submit_analysis
        )
        self.wait()
        q = self.library.lookup(result["reportId"])
        req = dict(id=result["reportId"])
        prior = q.access("/report", req)
        self.assertEqual(prior["unavailable"], 1)
        self.model.assert_not_called()
        for _ in range(2):
            q.inventory.control(dict(id=result["id"], action="rescan"))
            q.continue_inventory(result["id"])
            self.wait()
        report = q.access("/report", req)
        self.assertEqual((report["analyzed"], report["unavailable"], report["downloaded"]), (1, 0, 1))
        self.assertEqual(report["items"][0]["pdfSource"], "arXiv")
        self.assertIn("arXiv", q.status_csv(req["id"]).decode())
        self.assertEqual(q.access("/report", dict(req, rev=prior["inventoryRev"]))["unavailable"], 1)
        self.model.assert_called_once()
        self.assertEqual(
            [c.args[0] for c in download.call_args_list],
            ["https://arxiv.org/pdf/2301.00001v1", "https://arxiv.org/pdf/2301.00001v2"],
        )
