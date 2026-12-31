import json
import unittest
from pathlib import Path
from unittest.mock import patch
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from citetree.inventory import authors
from citetree import discovery
from citetree import priority
from citetree.projects import write_file

RULES = json.loads((Path(__file__).resolve().parents[1] / "rules" / "priority_rules.json").read_text())


def record(name="Alex Morgan", org="", aid="A10", source="W1", venue=None):
    people = authors(
        dict(
            authorships=[
                dict(
                    author=dict(display_name=name, id=aid, orcid="O1"),
                    institutions=[dict(id="I1", display_name=org)],
                )
            ]
        )
    )
    return dict(
        id=source,
        people=people,
        title="Test paper",
        venue=venue or discovery.outlet({}),
        status="unsupported",
        pending=False,
        targets=["Test"],
        year=2025,
        doi="",
        error="",
    )


class PriorityTests(unittest.TestCase):
    def test_conference_and_workshop(self):
        hit = lambda title: priority.venue_match(
            dict(
                type="conference",
                raw=title,
                name="International Conference on Machine Learning",
                ccf=False,
            ),
            RULES,
        )
        self.assertEqual(hit("ICML 2025"), "ICML")
        self.assertFalse(hit("Workshop at ICML 2025"))
        self.assertFalse(
            priority.venue_match(
                dict(
                    type="conference",
                    name="ACM International Conference on Multimedia in Asia",
                    raw="",
                    ccf=False,
                ),
                RULES,
            )
        )
        self.assertFalse(
            priority.venue_match(dict(type="journal", name="Journal", raw="", ccf=False), RULES)
        )

    def test_three_independent_signals_and_conflicting_identity(self):
        profile = dict(id="A10", display_name="Alex Morgan", orcid="O1", summary_stats=dict(h_index=50))
        r = record(org="Peking University", venue=dict(type="journal", name="Journal", raw="", ccf=True))
        priority.screen({"W1": r}, {"A10": profile}, RULES)
        self.assertEqual(r["flags"], ["top", "orgs", "stars"])
        profile["orcid"] = "O2"
        priority.screen({"W1": r}, {"A10": profile}, RULES)
        self.assertEqual(r["flags"], ["top", "orgs"])
        self.assertEqual(r["missing"], 1)
        r = record(org="Peking University Hospital")
        priority.screen({"W1": r}, {}, RULES)
        self.assertFalse(r["flags"])

    def test_old_checklist_keeps_selection_and_marks(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            old = folder / "重点补阅清单.html"
            old.write_text(
                "<title>重点补阅清单 · CiteTree</title><main><h1>重点补阅清单</h1>"
                '<div class="box"><span>重点补阅</span><b>73</b></div>'
                '<article id="W123" data-flags="top"></article></main>'
            )
            previous = old.read_bytes()
            self.assertTrue(priority.upgrade_checklist(folder, write_file))
            self.assertEqual(old.read_bytes(), previous)
            current = (folder / priority.REPORT).read_text()
            self.assertNotIn("重点补阅", current)
            self.assertIn("建议人工核查清单", current)
            self.assertIn('id="W123" data-flags="top"', current)
            self.assertIn("<b>73</b>", current)

    def test_known_profile_requires_institution(self):
        for org, expected in [("University of Wollongong", True), ("Unknown", False)]:
            r = record("Willy Susilo", org, "A5054741725")
            priority.screen({"W1": r}, {}, RULES)
            self.assertEqual(bool(r["stars"]), expected)

    def test_profile_without_personal_institution_id_stays_unconfirmed(self):
        r = record("Willy Susilo", "University of Wollongong", "A5054741725")
        r["people"]["institutionIds"] = [[""]]
        priority.screen({"W1": r}, {}, RULES)
        self.assertFalse(r["stars"])

    @patch("citetree.discovery.author_profiles", side_effect=TimeoutError())
    def test_author_lookup_failure_preserves_local_results(self, lookup):
        with TemporaryDirectory() as d:
            path = Path(d)
            (path / "分析报告").mkdir()
            q = SimpleNamespace(
                project=SimpleNamespace(folder=path, data=path, log=lambda *args, **kwargs: None)
            )
            rec = record("<img src=x>", "Stanford University")
            with patch("citetree.priority.collect", return_value=({"W1": rec}, 5)):
                summary = priority.generate(q, dict(id="abc", target="Test"), write_file)
            self.assertEqual(summary["count"], 1)
            text = (path / "分析报告" / priority.REPORT).read_text()
            self.assertIn("&lt;img src=x&gt;", text)
            self.assertNotIn("<img src=x>", text)
            self.assertIn("1 位作者指标待核", text)
            self.assertNotIn("@@", text)
