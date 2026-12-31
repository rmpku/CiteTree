from types import SimpleNamespace
import unittest
from unittest.mock import Mock
from citetree import insights


class InsightTests(unittest.TestCase):

    def test_visuals_use_distinct_works_and_verified_links(self):
        from docx import Document
        from io import BytesIO
        from citetree.server import word

        items = [
            dict(
                scope=i,
                source="W1",
                name="Study",
                year="2025",
                page=2,
                theme="鲁棒性与精度",
                quote="A <script>example</script>",
                relation="external",
                sentiment=tone,
            )
            for i, tone in enumerate(["positive", "critical"])
        ]
        items.append(
            dict(
                scope=0,
                source="W2",
                name="Self",
                year="2023",
                page=9,
                relation="self",
                sentiment="positive",
            )
        )
        p = dict(
            names=["Ada", "Leo"],
            ids=["A1", "A2"],
            orcids=["", ""],
            institutions=[["Alpha", "Beta"], ["Alpha"]],
            institutionIds=[["I1", "I2"], ["I1"]],
            institutionMeta={"I1": ["education", "CN"], "I2": ["company", "US"]},
        )
        records = {(i, "W1"): dict(people=p, status="ok") for i in (0, 1)}
        records[0, "W2"] = dict(people={}, status="ok")
        job = dict(view="author", items=items, targets=[dict(title="A"), dict(title="B")])
        data = insights.build(SimpleNamespace(project=None), job, records)
        tables = {r["heading"]: r["matrix"]["rows"] for r in data["word"] if "matrix" in r}
        self.assertEqual(tables["他引增长趋势"], [["2025", 1, 1]])
        self.assertEqual(tables["年度评价热力图"], [["2025", 1, 0, 1, 0]])
        self.assertEqual([n for _, n in tables["证据筛选过程"]], [3, 3, 2, 1])
        self.assertEqual(tables["引文所在页"][1][1], 2)
        self.assertEqual(len(tables["机构类型"]), 2)
        self.assertEqual(len(tables["他引机构地域分布"]), 2)
        self.assertIn("Alpha × Beta · 1", data["html"])
        self.assertIn('data-cites="1 2"', data["html"])
        self.assertNotIn("<script>", data["html"])
        self.assertIn("&lt;script&gt;", data["html"])
        self.assertEqual(data["html"].count('class="cv-quotes"'), 1)
        self.assertLess(data["html"].index('id="ct-publications"'), data["html"].index('class="cv-quotes"'))
        self.assertIn('href="#paper-1"', data["html"].split('class="cv-quotes"')[1])
        out = Document(BytesIO(word(dict(rows=data["word"]))))
        self.assertIn(
            ["2025", "1", "0", "1", "0"],
            [[c.text for c in t.rows[1].cells] for t in out.tables if len(t.rows) > 1],
        )

    def test_missing_and_conflicting_metadata_do_not_create_buckets(self):
        items = [
            dict(
                scope=i,
                source="W1",
                name="Study",
                year=str(2023 + i),
                relation="external",
                sentiment="unclear",
            )
            for i in (0, 1)
        ]
        records = {
            (i, "W1"): dict(
                people=dict(
                    institutions=[["Lab"]],
                    institutionIds=[["I1"]],
                    institutionMeta={"I1": ["company", code]},
                )
            )
            for i, code in enumerate(["CN", "US"])
        }
        data = insights.build(
            SimpleNamespace(project=None),
            dict(view="author", items=items, targets=[dict(title="A"), dict(title="B")]),
            records,
            en=True,
        )
        self.assertIn("No verified institution locations", data["html"])
        self.assertIn("No confirmed years", data["html"])
        self.assertNotIn('class="cv-quotes"', data["html"])
        self.assertNotIn('class="cv-network"', data["html"])
        self.assertNotIn('class="cv-stems"', data["html"])
        self.assertEqual(data["pendingYears"], 1)

    def test_distinct_papers_and_identity(self):
        people = dict(
            names=["Willy Susilo", "Name"],
            ids=["A5054741725", "A2"],
            orcids=["", ""],
            institutionIds=[["I1"], ["I2"]],
            institutions=[["University of Wollongong"], ["Peking University"]],
            outlet=dict(name="Journal <test>", date="2025-04-16", type="journal"),
        )
        papers = [
            dict(
                name="Paper",
                scope=i,
                source="W1",
                year="2025",
                relation="external",
                sentiment="positive",
                institutions=["School of Science, Peking University", "<script>test</script>"],
            )
            for i in (0, 1)
        ]
        papers.append(
            dict(
                name="Self",
                scope=0,
                source="W2",
                relation="self",
                sentiment="critical",
                institutions=["Tsinghua University"],
            )
        )
        data = insights.build(
            SimpleNamespace(project=None),
            dict(items=papers, view="author", targets=[dict(title="A"), dict(title="B")]),
            {(i, "W1"): dict(people=people) for i in (0, 1)},
        )
        self.assertEqual(
            [data[k] for k in ("works", "edges", "scholars", "fellows", "featured")], [1, 2, 1, 1, 2]
        )
        self.assertIn("Journal &lt;test&gt; · 2025-04-16", papers[0]["metaHtml"])
        self.assertNotIn("<script>", papers[0]["metaHtml"])
        self.assertIn("Peking University × 1", data["html"])
        self.assertNotIn("Tsinghua University", data["html"])
        config = insights.rules()[0]
        people["institutions"][0] = ["Other"]
        self.assertFalse(list(insights.author_matches(people, {}, config)))
        hi = {"A2": dict(id="A2", display_name="Name", summary_stats=dict(h_index=89), orcid="abc")}
        self.assertEqual(list(insights.author_matches(people, hi, config)), [("A2", "Name", 89, None)])
        people["orcids"][1] = "different"
        self.assertFalse(list(insights.author_matches(people, hi, config)))

    def test_publication_charts_and_word_export(self):
        from io import BytesIO
        from docx import Document
        from citetree.server import word

        papers = [
            dict(
                name="Example", scope=i, source="W1", year=2024, relation="external", sentiment="neutral"
            )
            for i in (0, 1)
        ]
        papers.append(
            dict(
                name="Other", scope=0, source="W2", year=2025, relation="external", sentiment="positive"
            )
        )
        papers.append(
            dict(
                name="Excluded",
                scope=1,
                source="W3",
                year=2023,
                relation="excluded",
                sentiment="unclear",
            )
        )
        outlet = dict(type="conference", name="A < B - A < B")
        records = {(i, "W1"): dict(people=dict(outlet=outlet)) for i in (0, 1)}
        data = insights.build(
            SimpleNamespace(project=None),
            dict(items=papers, view="author", targets=[dict(title="T1"), dict(title="T2")]),
            records,
            True,
        )
        charts = [r["chart"] for r in data["word"] if r.get("chart")]
        self.assertEqual(charts[0]["values"], [("2024", 1), ("2025", 1)])
        self.assertEqual(charts[1]["values"], [("A < B", 1)])
        self.assertIn("A &lt; B", data["html"])
        self.assertIn("1 / 2 papers with venues", data["html"])
        document = Document(BytesIO(word(dict(rows=data["word"]))))
        self.assertEqual(len(document.tables), 5)
        self.assertEqual([t.cell(0, 0).text for t in document.tables[2:]], ["Year", "Stage", "Year"])
        self.assertEqual(document.tables[0].cell(1, 0).text, "2025")
        self.assertIn("w:shd", document.tables[1].cell(0, 1)._tc.xml)

    def test_same_affiliation_not_borrowed_from_coauthor(self):
        for reverse in (False, True):
            for own in ("", "I1"):
                order = [("Willy Susilo", "A5054741725", own), ("Other", "A2", "I1")]
                if reverse:
                    order.reverse()
                p = dict(
                    names=[x[0] for x in order],
                    ids=[x[1] for x in order],
                    orcids=["", ""],
                    institutions=[["University of Wollongong"]] * 2,
                    institutionIds=[[x[2]] for x in order],
                )
                paper = dict(
                    name="Paper", scope=0, source="W1", relation="external", sentiment="neutral"
                )
                data = insights.build(
                    SimpleNamespace(project=None),
                    dict(view="0", items=[paper]),
                    {(0, "W1"): dict(people=p)},
                )
                self.assertEqual(data["scholars"], int(bool(own)))
                self.assertEqual(data["dimensions"]["universities"]["works"], 1)

    def test_publication_conflicts_are_not_double_counted(self):
        papers = [
            dict(
                name="Example",
                scope=i,
                source="W1",
                year=2021 + i,
                yearSource="manual",
                relation="external",
                sentiment="neutral",
            )
            for i in (0, 1)
        ]
        records = {
            (i, "W1"): dict(people=dict(outlet=dict(type="journal", name=str(i)))) for i in (0, 1)
        }
        for order in (papers, papers[::-1]):
            data = insights.build(
                SimpleNamespace(project=None),
                dict(view="author", items=order, targets=[dict(title="A"), dict(title="B")]),
                records,
            )
            self.assertEqual(
                (data["works"], data["edges"], data["pendingYears"], data["pendingVenues"]), (1, 2, 1, 1)
            )
            self.assertIn("年份待核", data["html"])
            self.assertTrue(all(not r["chart"]["values"] for r in data["word"] if r.get("chart")))

    def test_venue_limit_and_missing_metadata(self):
        venues = {f"Journal {k}": set(range(k)) for k in range(1, 8)}
        year, venue = insights.publication_charts({}, venues, 7, lambda zh, en: zh)
        self.assertIn("暂无年份记录", insights.chart_html(year))
        self.assertEqual(venue["values"], [(f"Journal {k}", k) for k in (7, 6, 5, 4, 3)])
        self.assertIn("前 5 名", venue["caption"])

    def test_complete_claim_and_cache_identity(self):
        rows = [
            dict(
                name="Paper",
                scope=0,
                source=f"W{i}",
                target="T",
                relation="external",
                page=1,
                quote="The method [4] " + "x" * 600 + " failed.",
            )
            for i in range(2)
        ]
        model = Mock(return_value=dict(points=[dict(heading="Results", text="Conditions", refs=[1, 2])]))
        job = dict(model="test")
        old = insights.synthesis(rows, job, model)
        self.assertIn(" failed.", model.call_args.args[0])
        rows[0]["quote"] = rows[0]["quote"].replace("failed", "improved")
        new = insights.synthesis(rows, job, model)
        self.assertIn(" improved.", model.call_args.args[0])
        self.assertNotEqual(old["digest"], new["digest"])
        rows[0]["source"] = "W99"
        self.assertNotEqual(new["digest"], insights.digest(insights.evidence_input(rows), job))
        rows.append(dict(rows[1], quote="long" * 50000))
        self.assertEqual(insights.synthesis(rows, job, model)["omitted"], 1)
        self.assertNotIn("longlong", model.call_args.args[0])

    def test_invalid_findings_and_preprints(self):
        rows = [
            dict(name="citing", page=1, quote="yes", relation="external"),
            dict(name="other", page=2, quote="no", relation="external"),
        ]
        infer = Mock(return_value={"points": [dict(heading="Bad", text="Bad", refs=[1, 3])]})
        with self.assertRaises(ValueError):
            insights.synthesis(rows, dict(model="test"), infer)
        rows[1]["relation"] = "self"
        self.assertEqual(insights.synthesis(rows, dict(model="test"), infer), {})
        infer.assert_called_once()
        self.assertIn(
            "正式发表待核",
            insights.publication(dict(outlet=dict(type="repository", name="arXiv")), 2025, False),
        )
