import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from citetree import dimensions
from citetree import insights
from citetree import priority
from citetree import inventory
from citetree import reporting


class DimensionTests(unittest.TestCase):
    def test_defaults_and_settings(self):
        values = reporting.settings({})
        self.assertEqual((values["discipline"], values["researchField"]), ("计算机", "计算机视觉"))
        self.assertTrue(dimensions.computer_science(values))
        self.assertFalse(dimensions.computer_science(dict(discipline="物理学")))
        self.assertEqual(
            dimensions.settings(dict(discipline="", researchField="  "))["researchField"], ""
        )
        with self.assertRaises(ValueError):
            reporting.settings(dict(researchField=["CV"]))
        infer = Mock(return_value=dict(points=[dict(heading="ok", text="ok", refs=[1, 2])]))
        papers = [dict(relation="external", page=1, quote="Here")] * 2
        finding = insights.synthesis(
            papers, dict(model="test", discipline="物理", researchField="光学"), infer
        )
        self.assertIn("光学", infer.call_args.args[0])
        self.assertNotEqual(finding["digest"], insights.digest(insights.evidence_input(papers), values))

    def test_keywords_and_affiliations(self):
        self.assertTrue(dimensions.matches("计算机视觉", ["Image watermarking methods"]))
        self.assertTrue(dimensions.matches("机器人，计算机视觉", ["Robotics"]))
        self.assertFalse(dimensions.matches("图像分割", ["object detection"]))
        self.assertFalse(dimensions.matches("AI", ["Chair"]))
        self.assertEqual(
            dimensions.classify(["Microsoft Research Asia (China)", "微软亚洲研究院", "Microsoft Corp."]),
            {"institutes": {"Microsoft Research Asia"}, "companies": {"Microsoft"}},
        )
        self.assertEqual(
            dimensions.classify(["University of Chinese Academy of Sciences"]),
            {"universities": {"University of Chinese Academy of Sciences"}},
        )
        self.assertFalse(
            dimensions.classify(
                ["Meta-Analysis Institute", "Peking University Hospital", "Metaverse", "NVIDIAx"]
            )
        )
        self.assertFalse(
            priority.venue_match(dict(type="journal", name="Foo", raw="Foo", ccf=True), dict(cs=False))
        )

    def test_intersections_by_source_and_sentiment_by_link(self):
        ids = ["A5054741725"]
        pp = dict(
            ids=ids,
            names=["Willy Susilo"],
            institutionIds=[["I1", "I2"]],
            institutions=[["University of Wollongong", "Microsoft Research Asia (China)"]],
            orcids=[""],
            topics=["Computer Science", "Computer Vision and Pattern Recognition"],
        )
        records = {(i, "W1"): dict(people=pp) for i in [0, 1]}
        records[0, "W2"] = dict(people=dict(institutions=[["NVIDIA"]], institutionIds=[["I3"]]))
        items = [
            dict(name="Example", scope=i, source="W1", relation="external", sentiment=s)
            for i, s in enumerate(["positive", "critical"])
        ]
        items.extend(
            [
                dict(
                    name="Paper",
                    scope=0,
                    source="W2",
                    relation="external",
                    sentiment="neutral",
                    institutions=["NVIDIA", "NVIDIA"],
                ),
                dict(
                    name="Pending",
                    scope=0,
                    source="W3",
                    relation="unknown",
                    sentiment="positive",
                    institutions=["Tencent"],
                ),
            ]
        )
        job = dict(
            items=items, view="author", targets=[dict(title="A"), dict(title="B")], **dimensions.DEFAULTS
        )
        result = insights.build(SimpleNamespace(project=None), job, records)
        d = result["dimensions"]
        self.assertEqual(
            [
                d[k]["works"]
                for k in (
                    "scholars",
                    "universities",
                    "institutes",
                    "companies",
                    "joint",
                    "field",
                    "discipline",
                )
            ],
            [1, 1, 1, 2, 1, 1, 1],
        )
        self.assertEqual(
            [
                d["companies"][k]
                for k in ("entities", "edges", "positive", "critical", "neutral", "relevant")
            ],
            [2, 3, 1, 1, 1, 1],
        )
        self.assertIn("署名论文 1 · 引用关系 2", result["html"])
        self.assertIn("Microsoft", items[0]["metaHtml"])
        self.assertNotIn("Tencent", result["html"])
        job.update(researchField="<script>evil()</script>", discipline="")
        self.assertNotIn("<script>", insights.build(SimpleNamespace(project=None), job, records)["html"])

    def test_all_companies_visible_but_university_tail_preserved(self):
        counts = dimensions.Breakdown()
        for k in ("companies", "universities"):
            for i in range(7):
                counts.groups[k][f"Org {i}"].add("W1")
        parts = []
        counts.charts(
            {"W1": [1]}, [dict(sentiment="neutral")], parts, [], lambda ns: "", lambda zh, en: zh
        )
        html = "".join(parts)
        universities, companies = html.split('id="ct-companies"')
        self.assertIn("显示其余单位", universities)
        self.assertNotIn("显示其余单位", companies)
        self.assertEqual(companies.count('class="ct-rank-details"'), 7)
        self.assertEqual(html.count("<details"), html.count("</details>"))

    def test_unverified_organizations(self):
        for org in ("Microsoft", "Apple Tree Research Institute", "IBM", "MIT"):
            self.assertFalse(dimensions.identify(org))
        r = dict(institutions=["Microsoft"])
        self.assertFalse(insights.affiliations(r, dict(institutions=[["NVIDIA"]]))[1])
        self.assertEqual(r["institutionHints"], ["Microsoft", "NVIDIA"])

    def test_topic_persistence(self):
        import json

        work = dict(
            id="W1",
            topics=[
                dict(
                    display_name="Scene analysis",
                    field={"display_name": "Computer Science"},
                    subfield={"display_name": "Computer Vision and Pattern Recognition"},
                )
            ],
        )
        people = json.loads(inventory.row(dict(people=inventory.authors({})), work)[-1])
        self.assertIn("Computer Science", people["topics"])
