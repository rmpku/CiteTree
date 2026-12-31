"""Offline fixtures for review R40–R45."""
from pathlib import Path
import json, tempfile, unittest
from types import SimpleNamespace
from threading import Event
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from citetree import fields, experts, knowledge, priority, bylines, insights, server, reporting
from citetree.projects import Projects, Project, write_file
from citetree.workspace import Queue
from citetree.inventory import Inventory
from tests.test_harness import byline


def paper(key, title, aid):
    return dict(id=key, title=title, authorships=[dict(author=dict(id=aid, display_name="Dana Test"))])


class Screening(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.stop = Event()
        self.queue = SimpleNamespace(project=Project(self.folder))
        self.queue.project.data.mkdir()

    def test_fields(self):
        rows = {
            (0, "W1"): dict(
                title="Urban Heat Island",
                kind="external",
                people=byline(name="Dana Test") | dict(topics=[]),
            ),
            (0, "W2"): dict(
                title="Palaeography",
                kind="external",
                people=byline("A2", name="Dana Test") | dict(topics=[]),
            ),
        }
        job = dict(researchField="城市热岛,古文字学", fieldSearch=True, id="local")

        def lookup(resource, args):
            a = "A1" if args["search"] in ("Urban Heat Island", "城市热岛") else "A2"
            return dict(
                results=[paper("W3", args["search"], a), paper("W4", args["search"], "A3")],
                meta={"count": 2},
            )

        with patch(
            "citetree.fields.translations",
            side_effect=[{"Q1": "Urban Heat Island"}, {"Q2": "Palaeography"}],
        ), patch("citetree.discovery.openalex", side_effect=lookup):
            dirs = fields.discover(job, self.stop, [])
            data = experts.prepare(
                self.queue.project, job, rows, {}, write_file, self.stop, directions=dirs
            )
            self.assertEqual(data["directionAuthors"], 3)
            self.assertEqual([sorted(d["evidence"]) for d in dirs], [["A1", "A3"], ["A2", "A3"]])
            self.assertEqual([d["intersection"] for d in dirs], [1, 1])
            self.assertNotIn("A3", data["candidates"])
            self.assertFalse(data["verified"])
        data = experts.prepare(
            self.queue.project,
            dict(job, researchField="Urban Heat Island,Palaeography"),
            rows,
            {},
            write_file,
            self.stop,
        )
        self.assertEqual(sorted(data["fieldLibrarySizes"].values()), [1, 1])
        self.assertFalse(fields.match(dict(aliases=["DP"], exclude=[], confirmed=False), ["DP"]))

    def test_batches(self):
        ids = {"A" + str(i) for i in range(1, 102)}
        first = set(sorted(ids)[:50])

        def query(batch):
            if first.intersection(batch):
                raise TimeoutError()
            return [dict(id=a) for a in batch]

        output = {}
        with patch("citetree.discovery.author_profiles", side_effect=query):
            log = priority.update_profiles(
                self.queue, self.folder, output, ids, write_file, True, self.stop
            )
        self.assertEqual(len(output), 51)
        self.assertEqual(log["batches"][0]["status"], "timeout")
        with patch("citetree.discovery.author_profiles", return_value=[]) as api:
            log = priority.update_profiles(
                self.queue, self.folder, output, ids, write_file, True, self.stop
            )
            api.assert_called_once_with(sorted(first))
            self.assertEqual(log["batches"][0]["missing"], sorted(first))
        ids = {"A" + str(i) for i in range(200, 301)}
        with patch(
            "citetree.discovery.author_profiles",
            side_effect=HTTPError("", 429, "", {"Retry-After": "70"}, None),
        ) as api:
            log = priority.update_profiles(self.queue, self.folder, {}, ids, write_file, True, self.stop)
            self.assertEqual(len(log["unattempted"]), 51)
            priority.update_profiles(self.queue, self.folder, {}, ids, write_file, True, self.stop)
            api.assert_called_once()
        rows = {(0, k): dict(people=byline()) for k in ["W1", "W2"]}
        self.assertIsNone(knowledge.extensions(experts.authors(rows)[0], {}, {}, set(), 50)[0]["h"])

    def test_scopes(self):
        p = byline("A2", name="Dana Test")
        rows = {(i, "W3"): dict(people=p, kind="external", title="paper") for i in [0, 1]}
        rows[2, "W4"] = dict(people=byline(), kind="unknown", title="other")
        _, s = bylines.build(
            dict(items=[dict(scope=0, source="W3", relation="external")]),
            rows,
            {},
            dict(profiles={}, min_h_index=50),
            {},
            insights.author_matches,
            lambda a, b: a,
        )
        self.assertEqual(
            [s[k] for k in ["authors", "works", "links", "quotes", "pending"]], [1, 1, 2, 1, 1]
        )

    def library(self):
        env = patch.dict("os.environ", CITETREE_DATA=str(self.folder))
        env.start()
        self.addCleanup(env.stop)
        q = Queue(Mock(side_effect=AssertionError), Mock(side_effect=AssertionError))
        q.inventory = Inventory(q.root)
        self.addCleanup(q.inventory.pool.shutdown)
        self.addCleanup(q.pool.shutdown)
        return Projects(q)

    def test_no_model_and_retry(self):
        lib = self.library()
        work = paper("W22", "PRIVATE-TITLE", "A2")
        work["authorships"].append(
            dict(
                author=dict(id="A5108093963", display_name="Geoffrey E. Hinton"),
                institutions=[dict(id="I1", display_name="University of Toronto")],
            )
        )
        data = dict(
            auto=True,
            fullText=True,
            model="API",
            researchField="PRIVATE-QUERY",
            discipline="",
            papers=[dict(title="Target")],
        )
        with patch(
            "citetree.discovery.resolve",
            return_value=paper("W77", "Target", "A99")
            | dict(authorships=[dict(author=dict(id="A99", display_name="J Doe"))]),
        ), patch(
            "citetree.discovery.citation_page",
            return_value=dict(results=[work], meta=dict(count=1, next_cursor=None)),
        ), patch(
            "citetree.server.models", return_value={}
        ), patch(
            "citetree.discovery.author_profiles", side_effect=TimeoutError
        ), patch(
            "citetree.discovery.download"
        ) as download:
            result = lib.submit(data, server.submit_analysis)
            q = lib.lookup(result["id"])
            q.pool.submit(lambda: None).result(10)
            rid = result["reportId"]
            first = q.access("/report", dict(id=rid))["insights"]
            self.assertEqual(first["bylines"]["credentials"], 1)
            self.assertTrue(first["coverage"]["pendingProfiles"])
            self.assertEqual(first["bylines"]["quotes"], 0)
            with patch(
                "citetree.discovery.author_profiles",
                return_value=[dict(id="A2", display_name="Dana Test", summary_stats={"h_index": 72})],
            ):
                q.rescreen(
                    dict(
                        id=result["id"],
                        rev=q.inventory.tasks()[0]["rev"],
                        authorOnline=True,
                        researchField="PRIVATE-QUERY",
                        discipline="",
                    )
                )
                q.pool.submit(lambda: None).result(10)
            second = q.access("/report", dict(id=rid))["insights"]
            self.assertEqual(second["coverage"]["pendingProfiles"], 0)
            self.assertEqual(second["bylines"]["high"], 1)
            self.assertEqual(second["bylines"]["authors"], 2)
            past = q.access("/report", dict(id=rid, screen=second["screenHistory"][0]))["insights"]
            self.assertEqual(past["coverage"]["pendingProfiles"], 1)
            self.assertEqual(past["bylines"]["high"], 0)
            self.assertIn("72", second["authorCSV"])
            self.assertIn("Dana Test", second["html"])
            self.assertTrue(server.word(dict(rows=second["word"])).startswith(b"PK"))
            diag = json.dumps(second["diagnostics"])
            for value in ["Dana Test", "A2", "PRIVATE", "Toronto", "Target"]:
                self.assertNotIn(value, diag)
            self.assertTrue(list((q.project.folder / "分析报告").glob("*署名明细.csv")))
            download.assert_not_called()
            q.analyze.assert_not_called()

    def fixture(self, full):
        lib = self.library()
        target = paper("W1", "Target", "A1")
        target["authorships"][0]["author"]["display_name"] = "Jane Other"
        with patch("citetree.discovery.resolve", return_value=target), patch(
            "citetree.discovery.citation_page",
            return_value=dict(
                results=[paper("W2", "Source", "A2")], meta=dict(count=1, next_cursor=None)
            ),
        ), patch("citetree.server.models", return_value={"test": True}):
            res = lib.submit(
                dict(auto=True, fullText=full, model="test", papers=[dict(title="Target")]),
                server.submit_analysis,
            )
            q = lib.lookup(res["id"])
            q.inventory.pool.submit(lambda: None).result(10)
            q.pool.submit(lambda: None).result(10)
            return q, res

    def test_existing_inventory_offline(self):
        with patch("citetree.discovery.author_profiles") as lookup, patch(
            "citetree.fields.translations"
        ) as aliases:
            q, res = self.fixture(False)
            self.assertNotIn("reportId", res)
            args = dict(
                id=res["id"], researchField="城市热岛", discipline="", fieldSearch=True, authorOnline=False
            )
            with self.assertRaises(ValueError):
                q.rescreen(dict(args, rev=-1))
            report = q.rescreen(dict(args, rev=q.inventory.tasks()[0]["rev"]))
            q.pool.submit(lambda: None).result(10)
            info = q.access("/report", dict(id=report["id"]))["insights"]
            self.assertEqual(info["bylines"]["authors"], 1)
            self.assertFalse(info["diagnostics"]["online"])
            lookup.assert_not_called()
            aliases.assert_not_called()
            q.analyze.assert_not_called()

    def test_final_retry_before_publication(self):
        with patch("citetree.public_search.Finder.find", return_value=None), patch(
            "citetree.open_text.retrieve", return_value=None
        ), patch(
            "citetree.discovery.author_profiles",
            side_effect=[
                TimeoutError(),
                [dict(id="A2", display_name="Dana Test", summary_stats={"h_index": 72})],
            ],
        ) as lookup:
            q, res = self.fixture(True)
            info = q.access("/report", dict(id=res["reportId"]))["insights"]
            self.assertEqual(info["coverage"]["pendingProfiles"], 0)
            self.assertEqual(info["bylines"]["high"], 1)
            self.assertEqual(lookup.call_count, 2)
            self.assertIn("h 72", (q.project.folder / "分析报告/建议人工核查清单.html").read_text())
            q.analyze.assert_not_called()

    def test_conflicting_byline_names(self):
        import csv, io

        for order in [("Dana Test", "John Smith"), ("John Smith", "Dana Test")]:
            rows = {
                (0, str(i)): dict(kind="external", title=name, people=byline("A2", name=name))
                for i, name in enumerate(order)
            }
            profiles = {"A2": dict(id="A2", display_name="Dana Test", summary_stats={"h_index": 72})}
            job = dict(items=[])

            def report():
                group, total = bylines.build(
                    job,
                    rows,
                    profiles,
                    dict(profiles={}, min_h_index=50),
                    {},
                    insights.author_matches,
                    lambda a, b: a,
                )
                data = bylines.render(job, group, total, {}, lambda a, b: a)[2]
                return total, list(csv.DictReader(io.StringIO(data)))

            total, data = report()
            self.assertEqual(total["unresolvedBylines"], 2)
            self.assertTrue(
                all(
                    x["author"] == x["source"] and x["h_index"] == "—" and x["unique_works"] == "1"
                    for x in data
                )
            )
            for row in rows.values():
                row["people"]["orcids"] = ["0000-0001-0000-0001"]
            profiles["A2"]["orcid"] = "0000-0001-0000-0001"
            total, data = report()
            self.assertEqual(total["authors"], 1)
            self.assertTrue(all(x["author"] == x["source"] for x in data))

    def test_direction_orcids(self):
        a, b = "0000-0001-0000-0001", "0000-0001-0000-0002"
        ds = [
            dict(works={key: dict(basis="word", authors=[dict(id="A2", orcid=oid, name="Dana Test")])})
            for key, oid in [("W33", a), ("W44", b)]
        ]
        for order in [ds, ds[::-1]]:
            fields.link(order, {}, {"A2": []}, {}, {"A2": dict(orcid=a)})
            self.assertEqual([d["intersection"] for d in ds], [1, 0])
            fields.link(order, {}, {"A2": []}, {})
            self.assertEqual([d["intersection"] for d in ds], [0, 0])
        ds[1]["works"]["W44"]["authors"][0]["orcid"] = a
        fields.link(ds, {}, {"A2": []}, {}, {"A2": dict(orcid=a)})
        self.assertEqual([d["intersection"] for d in ds], [1, 1])

    def test_recompute_intersection(self):
        q, res = self.fixture(False)
        rev = q.inventory.tasks()[0]["rev"]
        with patch("citetree.discovery.author_profiles", return_value=[]), patch(
            "citetree.discovery.openalex",
            return_value=dict(results=[paper("W90", "Palaeography", "A2")], meta=dict(count=1)),
        ):
            rep = q.rescreen(
                dict(
                    id=res["id"],
                    rev=rev,
                    authorOnline=True,
                    fieldSearch=True,
                    researchField="Palaeography",
                    discipline="",
                )
            )
            q.pool.submit(lambda: None).result(10)

        def diag(**args):
            return q.access("/report", dict(rep, **args))["insights"]["diagnostics"]

        with patch("citetree.discovery.openalex") as net:
            self.assertEqual(diag()["directions"][0]["overlap"], 1)
            q.inventory.control(
                dict(
                    id=res["id"],
                    action="check",
                    rev=rev,
                    source="W2",
                    scope=0,
                    kind="excluded",
                    note="test",
                )
            )
            q.refresh_report(res["id"])
            d = diag()
            self.assertEqual(
                (d["inventory"], d["sourceInventory"], d["directions"][0]["overlap"]), (rev + 1, rev, 0)
            )
            self.assertEqual(diag(rev=rev)["directions"][0]["overlap"], 1)
            net.assert_not_called()

    def test_fallback_leads(self):
        job = dict(
            researchField="城市热岛",
            discipline="",
            fieldSearch=True,
            targets=[dict(title="Urban Heat Island")],
        )

        def search(_, p):
            rows = (
                [paper("W90", "Urban Heat Island", "A2")] if p["search"] == "Urban Heat Island" else []
            )
            return dict(results=rows, meta=dict(count=len(rows)))

        with patch("citetree.fields.translations", return_value={}), patch(
            "citetree.discovery.openalex", side_effect=search
        ):
            d = fields.discover(job, self.stop, [])[0]
            self.assertEqual((d["state"], len(d["leads"]), d["returned"]), ("pending", 1, 1))
            self.assertFalse(d["works"])
            d = fields.discover(dict(job, targetTopics=["alpha", "beta", "gamma"]), self.stop, [])[0]
            self.assertEqual((d["state"], d["unqueried"]), ("partial", ["Urban Heat Island"]))

    def test_local_refresh(self):
        import time

        q, res = self.fixture(False)
        now = int(time.time())

        def profile(h, age):
            return dict(
                id="A2",
                display_name="Dana Test",
                summary_stats=dict(h_index=h),
                fetchedAt=now - age * 86400,
            )

        folder = q.project.data / "补阅元数据"
        folder.mkdir(exist_ok=True)
        (folder / "authors.json").write_text(json.dumps({"A2": profile(72, 31)}))
        experts.reuse(q.project, {"A2"}, {"A2": profile(45, 0)}, save=True)
        with patch("citetree.discovery.author_profiles") as api:
            rep = q.rescreen(dict(id=res["id"], rev=q.inventory.tasks()[0]["rev"], authorOnline=False))
            q.pool.submit(lambda: None).result(10)
            info = q.access("/report", rep)["insights"]
            self.assertEqual(info["bylines"]["high"], 0)
            self.assertIn(",45,", info["authorCSV"])
            api.assert_not_called()

    def test_access_and_analysis(self):
        rows = {
            (0, i): dict(kind="external", **row)
            for i, row in enumerate(
                [
                    {},
                    {},
                    dict(status="failed", hasPDF=True),
                    dict(status="failed", textSource="XML"),
                    dict(status="unreadable", accessDenied=True),
                ]
            )
        }
        rows[1, 2] = rows[0, 2]
        d = bylines.material_counts(rows)
        self.assertEqual(
            [
                d[k]
                for k in (
                    "notAttempted",
                    "withoutText",
                    "pdf",
                    "webText",
                    "analysisFailed",
                    "restricted",
                )
            ],
            [2, 1, 1, 1, 2, 1],
        )
