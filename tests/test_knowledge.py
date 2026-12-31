"""Offline checks for shared credentials and prior revisions."""
import unittest, sqlite3, tempfile, json
from pathlib import Path
from unittest.mock import patch
from datetime import datetime
from citetree import knowledge, insights, experts
from tests.test_harness import byline


class PublicLibrary(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.aid = "A5108093963"
        self.p = byline(self.aid, "University of Toronto", "Geoffrey E. Hinton")
        self.people = experts.authors({(0, "W1"): {"people": self.p}})[0]
        self.base = dict(profiles={}, min_h_index=50)

    def audit(self):
        selected = knowledge.select(self.db, self.people)
        return knowledge.audit(selected, self.people, {}, ["AI"])

    def test_match_and_rebuild(self):
        self.db.execute("CREATE TABLE cache(id TEXT)")
        self.db.execute("INSERT INTO cache VALUES ('private')")
        self.db.commit()
        result = self.audit()
        self.db.execute("UPDATE public_version SET digest='old'")
        self.db.commit()
        self.assertEqual(result, self.audit())
        self.assertEqual(self.db.execute("SELECT * FROM cache").fetchone(), ("private",))
        cfg = experts.config(self.base, dict(knowledge=result))
        self.assertIn("Turing", next(insights.author_matches(self.p, {}, cfg))[3][2])
        self.p["institutions"] = [["Other"]]
        self.assertFalse(list(insights.author_matches(self.p, {}, cfg)))
        self.assertFalse(knowledge.resolved(dict(result, digest="old")))

    def test_same_name_is_not_proof(self):
        self.people["A123"] = self.people.pop(self.aid)
        self.p["ids"] = ["A123"]
        result = self.audit()
        self.assertTrue(result["gaps"])
        self.assertFalse(
            list(insights.author_matches(self.p, {}, experts.config(self.base, dict(knowledge=result))))
        )

    def test_identifier_conflict(self):
        person = dict(
            name="Yann LeCun",
            orgs=["New York University"],
            orcid="https://orcid.org/0000-0000-0000-0000",
            topics=[],
        )
        self.assertFalse(knowledge.select(self.db, {"A5001226970": [person]}))

    def test_extensions_are_not_credentials(self):
        profile = {
            self.aid: dict(
                id=self.aid, display_name="Geoffrey E. Hinton", summary_stats=dict(h_index=10)
            )
        }
        self.assertFalse(knowledge.extensions(self.people, profile, {}, set(), 50))
        self.people[self.aid].append(dict(self.people[self.aid][0], source="W2"))
        self.assertEqual(knowledge.extensions(self.people, profile, {}, set(), 50)[0]["works"], 2)
        self.assertFalse(knowledge.extensions(self.people, profile, {}, set(profile), 50))

    def test_prefill_and_age(self):
        selected = knowledge.select(self.db, self.people)
        with patch("citetree.knowledge.datetime", wraps=datetime) as dt:
            dt.now.return_value = datetime.fromisoformat(knowledge.catalog()[0]["updated"])
            profiles = {}
            knowledge.prefill(selected, profiles)
            self.assertIn(self.aid, profiles)
            dt.now.return_value = datetime(2100, 1, 1)
            profiles = {}
            knowledge.prefill(selected, profiles)
            self.assertFalse(profiles)

    def test_legacy_order_and_doi(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "补阅元数据"
            path.mkdir()
            work = dict(
                id="W1",
                doi="d",
                authorships=[
                    dict(
                        author=dict(id="A1", display_name="Test"),
                        institutions=[dict(id="I1", display_name="Example")],
                    )
                ],
            )
            (path / "works.json").write_text(json.dumps(dict(W1=work)))
            p = dict(names=["Test"], ids=["A1"])
            row = dict(people=p, doi="other")
            rows = {(0, "W1"): row}
            insights.restore_byline(rows, path.parent)
            self.assertNotIn("institutionIds", p)
            row["doi"] = "d"
            p["ids"] = ["A2"]
            insights.restore_byline(rows, path.parent)
            self.assertNotIn("institutionIds", p)
            p["ids"] = ["A1"]
            insights.restore_byline(rows, path.parent)
            self.assertEqual(p["institutionIds"], [["I1"]])
