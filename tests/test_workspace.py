import base64
import io
import json
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from citetree.workspace import Queue, search
from citetree.server import analyze, submit_analysis
from citetree.inventory import Inventory


class Tests(unittest.TestCase):
    def test_profile(self):
        html = """<div id="gsc_prf_in">Alex</div><table><tr class="gsc_a_tr">
        <td><a class="gsc_a_at" href="/citations?citation_for_view=abc:1">A &amp; <b>B</b></a>
        <div class="gs_gray">Alex, Sam</div><div class="gs_gray">Venue</div></td>
        <td class="gsc_a_y"><span>2025</span></td></tr></table>"""
        result = search(dict(mode="scholar", term="abcd", html=html))
        self.assertEqual(result["name"], "Alex")
        self.assertEqual(
            result["rows"],
            [dict(title="A & B", authors="Alex, Sam", year="2025", scholarId="abc:1")],
        )

    def test_most_cited_papers(self):
        html = "".join(
            f'<tr class="gsc_a_tr"><td><a class="gsc_a_at" '
            f'href="?citation_for_view=abcd:{n}">Paper {n}</a></td>'
            f'<td class="gsc_a_c"><a class="gsc_a_ac">{n:,}</a>*</td></tr>'
            for n in [1001, *range(25), 1001]
        )
        rows = search(dict(mode="scholar", term="abcd", html=html))["rows"]
        self.assertEqual([r["citations"] for r in rows], [1001, *range(24, 5, -1)])
        self.assertEqual(rows[0]["title"], "Paper 1001")

    def test_missing_and_zero_citations(self):
        html = "".join(
            f'<tr class="gsc_a_tr"><td class="gsc_a_at">{title}</td>{cell}</tr>'
            for title, cell in [
                ("Unknown", ""),
                ("Uncited", '<td class="gsc_a_c"><a class="gsc_a_ac"></a></td>'),
                ("Cited", '<td class="gsc_a_c">17</td>'),
            ]
        )
        rows = search(dict(mode="scholar", term="abcd", html=html))["rows"]
        self.assertEqual([r.get("citations") for r in rows], [17, 0, None])

    def test_invalid_profile(self):
        with self.assertRaises(ValueError):
            search(dict(mode="scholar", term="https://example.org/"))

    @patch("citetree.workspace.urlopen")
    def test_doi_link(self, request):
        request.return_value.__enter__.return_value.read.return_value = (
            '{"message":{"title":["Tree"],"DOI":"10.9999/tree","is-referenced-by-count":42}}'
        )
        data = search(dict(mode="doi", term="https://doi.org/10.9999/tree?from=test"))
        self.assertEqual(
            request.call_args.args[0].full_url,
            "https://api.crossref.org/works/10.9999/tree",
        )
        self.assertEqual(data["rows"][0]["title"], "Tree")
        self.assertEqual(data["rows"][0]["citations"], 42)
        self.assertTrue(data["autoAdd"])

    @patch("citetree.workspace.urlopen")
    def test_unique_title_deduplicates_dois_and_skips_nearby_results(self, request):
        item = {"title": ["图检索：<i>方法</i>与应用"], "DOI": "10.9876/ABC",
                "author": [{"name": "Lin"}], "container-title": ["Journal"],
                "is-referenced-by-count": 0, "published": {"date-parts": [[2025]]}}
        items = [dict(item, title=["图检索：方法与应用综述"], DOI="10.9876/b"),
                 item, dict(item, DOI="10.9876/abc")]
        request.return_value = io.BytesIO(json.dumps({"message": {"items": items}}).encode())
        term = "图检索: 方法与应用"
        data = search(dict(mode="paper", term=term))
        query = parse_qs(urlsplit(request.call_args.args[0].full_url).query)
        self.assertEqual(query["query.title"], [term])
        self.assertTrue(data["exact"] and data["autoAdd"])
        self.assertEqual(data["rows"], [dict(title="图检索：方法与应用", doi="10.9876/abc",
                                              authors="Lin", venue="Journal", citations=0, year=2025)])

    @patch("citetree.workspace.urlopen")
    def test_same_title_distinct_papers_are_not_auto_selected(self, request):
        items = [dict(title=[title], DOI="10.9876/" + key)
                 for title, key in [("Tree", "a"), ("TREE.", "b"), ("Trees", "c")]]
        request.return_value = io.BytesIO(json.dumps({"message": {"items": items}}).encode())
        data = search(dict(mode="paper", term="Tree"))
        self.assertFalse(data["autoAdd"])
        self.assertEqual([p["doi"] for p in data["rows"]], ["10.9876/a", "10.9876/b"])

    @patch("citetree.workspace.urlopen")
    def test_related_and_missing_titles_are_never_auto_selected(self, request):
        item = dict(title=["Programming in C"], DOI="10.9876/demo")
        for items in ([item], [], [dict(item, title=[])]):
            request.return_value = io.BytesIO(json.dumps({"message": {"items": items}}).encode())
            data = search(dict(mode="paper", term="Programming in C++"))
            self.assertFalse(data["autoAdd"] or data["exact"])
            self.assertEqual(len(data["rows"]), int(items == [item]))

    @patch("citetree.workspace.urlopen")
    def test_paper_search_doi_inputs_and_not_found(self, request):
        for term in ("10.9876/A", "DOI: 10.9876/A", "doi.org/10.9876/%41#page"):
            request.return_value = io.BytesIO(b'{"message":{"title":["A"],"DOI":"10.9876/a"}}')
            data = search(dict(mode="paper", term=term))
            self.assertTrue(data["autoAdd"])
            self.assertEqual(data["kind"], "doi")
        request.side_effect = HTTPError("url", 404, "", {}, None)
        self.assertEqual(search(dict(mode="paper", term="10.9876/nothing"))["rows"], [])

    @patch("citetree.workspace.urlopen")
    def test_invalid_paper_terms_are_not_sent_as_titles(self, request):
        for term in ("  ", "https://example.org/test", "https://doi.org/broken", "10.1234/", "!" * 1001):
            with self.assertRaises(ValueError):
                search(dict(mode="paper", term=term))
        request.assert_not_called()

    def test_quote_must_match(self):
        data = dict(
            name="test.txt",
            data=base64.b64encode(b"We used the method."),
            en=True,
            target="Method",
            authors="Lee",
            model="test",
        )
        result = dict(
            relation="external",
            sentiment="positive",
            institutions=[],
            quote="exceptionally good",
        )
        with patch("citetree.server.infer", return_value=result):
            item = analyze(data)
        self.assertEqual((item["relation"], item["quote"], item["page"]), ("unknown", "", 0))

    @patch("citetree.discovery.download")
    @patch("citetree.discovery.works")
    def test_automatic_queue(self, works, download):
        works.side_effect = [
            {
                "id": "https://openalex.org/W123",
                "doi": "https://doi.org/10.9999/demo",
                "authorships": [{"author": {"display_name": "Alex Lane"}}],
            },
            {
                "meta": {"count": 3, "next_cursor": None},
                "results": [
                    dict(
                        title="Skipped",
                        id="W1",
                        locations=[dict(is_oa=True, pdf_url="https://example.org/paper.pdf")],
                    ),
                    dict(
                        title="Private",
                        id="W2",
                        locations=[dict(is_oa=False, pdf_url="https://arxiv.org/pdf/0000.00")],
                    ),
                    dict(
                        title="Citing paper",doi="10.1234/citation",
                        id="W3",
                        publication_year=2024,
                        locations=[dict(is_oa=True, pdf_url="https://arxiv.org/pdf/1234.56")],
                    ),
                ],
            },
        ]

        def infer_result(prompt, model):
            self.assertIn("Alex Lane", prompt)
            self.assertIn("Demo [3]", prompt)
            return dict(
                quote="Demo [3] helps.",
                reason="Confirmed citation and authors",
                institutions=[],
                relation="external",
                page=1,
                sentiment="positive",
                url="discard",
            )

        with tempfile.TemporaryDirectory() as path, patch.dict("os.environ", CITETREE_DATA=path), patch(
            "citetree.server.infer", side_effect=infer_result
        ):
            q = Queue(analyze, lambda _: (None, ["Citing paper\nDOI: 10.1234/citation\nAbstract\nDemo [3] helps."]))
            q.inventory = Inventory(q.root)
            with patch("citetree.server.models", return_value={"test": True}):
                result = submit_analysis(
                    dict(
                        papers=[dict(title="Demo", doi="10.9999/demo", authors="A Lane")],
                        model="test",
                        auto=True,
                        fullText=True,
                        minYear="2023",
                        maxYear="2025",
                        exclude=True,
                        en=True,
                    ),
                    q.inventory,
                    q,
                )
            key = {"id": result["reportId"]}
            q.inventory.pool.shutdown()
            q.pool.shutdown()
            row = q.access("/tasks", {})[0]
            self.assertEqual(
                (row["state"], row["done"], row["total"], row["positive"]), ("done", 3, 3, 1)
            )
            self.assertEqual((row["analyzed"], row["unavailable"]), (1, 2))
            self.assertIn(
                "from_publication_date:2023-01-01,to_publication_date:2025-12-31",
                works.call_args.kwargs["filter"],
            )
            item = q.access("/report", key)["items"][0]
            self.assertEqual(item["url"], "https://arxiv.org/pdf/1234.56")
            self.assertNotIn("pdf", item)
            download.assert_called_once_with(item["url"])

    @patch("citetree.discovery.resolve", return_value=None)
    def test_empty_discovery(self, resolve):
        with tempfile.TemporaryDirectory() as path, patch.dict("os.environ", CITETREE_DATA=path):
            q = Queue(analyze)
            q.inventory = Inventory(q.root)
            data = dict(
                papers=[dict(title="Demo")], auto=True, fullText=True, model="test", exclude=True
            )
            key = q.submit(dict(data, inventoryId=q.inventory.submit(data)["id"]))
            q.pool.shutdown()
            q.inventory.pool.shutdown()
            row = q.access("/report", key)
            self.assertEqual((row["state"], row["total"], row["items"]), ("empty", 0, []))
            self.assertTrue(row["incomplete"])
            self.assertEqual(q.inventory.tasks()[0]["scopes"][0]["status"], "ambiguous")

    @patch("citetree.discovery.download")
    @patch("citetree.discovery.citation_page")
    @patch("citetree.discovery.resolve", return_value=dict(id="W123", authorships=[dict(author=dict(id="A1"))]))
    def test_all_pages_and_failures(self, resolve, fetch, download):
        def work(i):
            return dict(
                id=f"W{i}",
                title=f"Paper {i}",doi=f"10.1234/{i}",
                locations=[dict(is_oa=True, pdf_url=f"https://arxiv.org/pdf/{i}")],
            )

        records = [work(i) for i in range(1, 110)]
        records[0]["authorships"] = [dict(author=dict(id="A1"))]
        records[1]["locations"] = []
        records[2]["locations"] += [
            dict(is_oa=True, pdf_url="https://arxiv.org/pdf/alt" + str(i)) for i in (1, 2)
        ]
        fetch.side_effect = [
            dict(results=records[:100], meta=dict(count=109, next_cursor="next")),
            dict(results=records[100:], meta=dict(count=109, next_cursor=None)),
        ]

        def get(url):
            if url.endswith(("/3", "alt1", "/4")):
                raise ValueError()
            i="3" if url.endswith("alt2") else url.split("/")[-1]
            return f"Paper {i}\nDOI: 10.1234/{i}".encode()

        download.side_effect = get

        def analyze_item(payload):
            if payload["name"] == "Paper 5.pdf":
                raise ValueError("model error")
            return dict(relation="external", sentiment="neutral")

        with tempfile.TemporaryDirectory() as path, patch.dict("os.environ", CITETREE_DATA=path):
            q = Queue(analyze_item, lambda raw: (None, [raw.decode()]))
            q.inventory = Inventory(q.root)
            data = dict(papers=[dict(title="Demo")], auto=True, fullText=True, model="test", limit=5)
            key = q.submit(dict(data, inventoryId=q.inventory.submit(data)["id"]))
            q.pool.shutdown()
            q.inventory.pool.shutdown()
            j = q.access("/report", key)
            self.assertEqual(
                (j["done"], j["total"], j["downloaded"], j["unavailable"], j["failed"], j["analyzed"]),
                (108, 108, 106, 2, 1, 105),
            )
            self.assertEqual(j["items"][-1]["title"], "Paper 109")
            self.assertEqual(j["items"][0]["url"], "https://arxiv.org/pdf/alt2")
            self.assertNotIn("https://arxiv.org/pdf/1", [c.args[0] for c in download.call_args_list])
            self.assertEqual(fetch.call_count, 2)
            self.assertIn("无 PDF 链接", q.status_csv(key["id"]).decode())
            self.assertIn("下载或解析失败", q.status_csv(key["id"]).decode())

    def test_byline_and_context(self):
        text = "Title\nAda Doe\nNew University\nAbstract\nIt helps [2], but only on sparse graphs. More context."
        model = dict(
            institutions=["New University", "Microsoft"],
            authors="Ada Doe",
            quote="It helps [2]",
            relation="external",
            sentiment="positive",
            page=1,
            verifiedAffiliations=[dict(name="Microsoft")],
        )
        with patch("citetree.server.infer", return_value=model):
            item = analyze(dict(pdf=(None, [text]), model="test", target="T", authors="Other", en=True))
        self.assertEqual(item["institutions"], ["New University"])
        self.assertEqual(item["institutionHints"], ["Microsoft"])
        self.assertIn("only on sparse graphs", item["quoteContext"])

    def test_queue(self):
        with tempfile.TemporaryDirectory() as path, patch.dict("os.environ", CITETREE_DATA=path):

            def fake(data):
                if data["target"] == "B":
                    raise ValueError("test")
                return dict(relation="external", sentiment="positive")

            q = Queue(fake)
            papers = [
                dict(
                    title=t,
                    authors="Z",
                    sources=[dict(name="source.txt", data="private")],
                )
                for t in ["A", "B"]
            ]
            key = q.submit(dict(papers=papers, exclude=True, model="test", en=True))
            q.pool.shutdown()
            restored = Queue(fake)
            row = restored.access("/tasks", {})[0]
            self.assertEqual((row["done"], row["positive"], row["failed"]), (2, 1, 1))
            self.assertNotIn("private", str(restored.access("/report", key)))
            restored.access("/remove", key)
            self.assertFalse(restored.access("/tasks", {}))
            restored.pool.shutdown()

    @patch("citetree.discovery.download", return_value=b"pdf")
    @patch("citetree.discovery.citation_page")
    @patch("citetree.discovery.resolve", return_value=dict(id="W1"))
    def test_supplemental_search_reuses_completed_items(self, resolve, fetch, download):
        from unittest.mock import Mock

        def page(i, cursor):
            loc = dict(is_oa=True, pdf_url=f"https://arxiv.org/pdf/{i}")
            return dict(
                results=[dict(id=f"W{i}", title=f"Test {i}",doi=f"10.1234/{i}", locations=[loc])],
                meta=dict(count=2, next_cursor=cursor),
            )

        fetch.side_effect = [page(2, "next"), TimeoutError(), page(3, None)]
        with tempfile.TemporaryDirectory() as path, patch.dict("os.environ", CITETREE_DATA=path):
            model = Mock(return_value=dict(relation="unknown"))
            download.side_effect=lambda url:url.split("/")[-1].encode()
            q = Queue(model, lambda raw: (None, ["Test "+raw.decode()+"\nDOI: 10.1234/"+raw.decode()]))
            q.inventory = Inventory(q.root)
            data = dict(papers=[dict(title="A")], auto=True, fullText=True, model="test")
            key = q.inventory.submit(data)
            report = q.submit(dict(data, inventoryId=key["id"]))
            q.pool.submit(lambda: None).result(5)
            self.assertTrue(q.access("/report", report)["incomplete"])
            q.inventory.control(dict(key, action="resume"))
            q.continue_inventory(key["id"])
            q.pool.shutdown()
            q.inventory.pool.shutdown()
            result = q.access("/report", report)
            self.assertEqual(
                (result["done"], result["total"], model.call_count, download.call_count), (2, 2, 2, 2)
            )
            self.assertFalse(result["incomplete"])

    def test_rescan_retries_new_pdf_once_and_reuses_year_change(self):
        from tests.test_inventory import page, work
        from unittest.mock import Mock

        first = dict(work(1, "B"), publication_year=2020,doi="10.1234/1")
        with_pdf = dict(
            first, publication_year=2021, locations=[dict(is_oa=True, pdf_url="https://arxiv.org/pdf/1")]
        )
        latest = dict(with_pdf, publication_year=2022)
        corrected = dict(latest, authorships=work(1, "A")["authorships"])
        pages = [page([v], 1) for v in (first, with_pdf, with_pdf, latest, corrected)]
        with tempfile.TemporaryDirectory() as path, patch.dict("os.environ", CITETREE_DATA=path), patch(
            "citetree.discovery.resolve", return_value=work(0, "A")
        ), patch("citetree.discovery.citation_page", side_effect=pages), patch(
            "citetree.discovery.download", return_value=b"pdf"
        ) as download:
            model = Mock(
                return_value=dict(
                    relation="external", quote="Here", page=1, reason="Verified", sentiment="positive"
                )
            )
            q = Queue(model, lambda raw: (None, ["Paper 1\nDOI: 10.1234/1\nAbstract\nHere"]))
            q.inventory = Inventory(q.root)
            self.addCleanup(q.inventory.pool.shutdown)
            self.addCleanup(q.pool.shutdown)
            data = dict(auto=True, fullText=True, papers=[dict(title="Demo")], model="test")
            inv = q.inventory.submit(data)
            key = q.submit(dict(data, inventoryId=inv["id"]))
            versions = []
            for i in range(4):
                if i:
                    q.inventory.control(dict(inv, action="rescan"))
                    q.continue_inventory(inv["id"])
                q.pool.submit(lambda: None).result(5)
                result = q.access("/report", key)
                self.assertEqual(result["state"], "done", result.get("notices"))
                self.assertEqual(
                    (result["done"], result["unavailable"], result["positive"]),
                    (1, int(not i), int(i > 0)),
                )
                if i:
                    self.assertEqual(result["items"][0]["year"], "2022" if i == 3 else "2021")
                versions.append(result["inventoryRev"])
            q.inventory.control(dict(inv, action="rescan"))
            q.continue_inventory(inv["id"])
            q.pool.submit(lambda: None).result(5)
            current = q.access("/report", key)
            self.assertEqual(q.inventory.read(inv)["job"]["self"], 1)
            self.assertEqual((current["positive"], current["downloaded"], current["items"]), (0, 0, []))
            self.assertEqual((model.call_count, download.call_count), (1, 1))
            prior = q.access("/report", dict(key, rev=versions[0]))
            self.assertFalse(prior["items"])
            self.assertEqual((prior["analyzed"], prior["unavailable"]), (0, 1))
            self.assertEqual(q.access("/report", dict(key, rev=versions[1]))["items"][0]["year"], "2021")
            self.assertFalse(
                next(q.inventory.analysis_rows(q.inventory.read(dict(inv, rev=versions[0]))["job"]))[
                    "urls"
                ]
            )

    def test_indexed_external_does_not_validate_unrelated_quote(self):
        from tests.test_inventory import page, work
        from citetree import insights

        paper = dict(work(1, "B"),doi="10.1234/1", locations=[dict(is_oa=True, pdf_url="https://arxiv.org/pdf/1")])
        text = "Other method [5] was successful."
        answer = dict(
            relation="unrelated",
            quote=text,
            page=1,
            reason="Another work",
            sentiment="positive",
            institutions=[],
        )
        with tempfile.TemporaryDirectory() as path, patch.dict("os.environ", CITETREE_DATA=path), patch(
            "citetree.discovery.resolve", return_value=work(0, "A")
        ), patch("citetree.discovery.citation_page", return_value=page([paper], 1)), patch(
            "citetree.discovery.download", return_value=b"pdf"
        ), patch(
            "citetree.server.infer", return_value=answer
        ):
            q = Queue(analyze, lambda raw: (None, ["Paper 1\nDOI: 10.1234/1\nAbstract\n"+text]))
            q.inventory = Inventory(q.root)
            self.addCleanup(q.inventory.pool.shutdown)
            self.addCleanup(q.pool.shutdown)
            data = dict(
                auto=True, fullText=True, papers=[dict(title="Alpha", authors="A")], model="test"
            )
            inv = q.inventory.submit(data)
            key = q.submit(dict(data, inventoryId=inv["id"]))
            q.pool.submit(lambda: None).result(5)
            report = q.access("/report", key)
            self.assertEqual(q.inventory.read(inv)["job"]["external"], 1)
            self.assertEqual((report["analyzed"], report["positive"], report["external"]), (1, 0, 0))
            row = report["items"][0]
            self.assertEqual(
                (row["modelRelation"], row["attribution"], row["eligible"]),
                ("unrelated", "other", False),
            )
            self.assertFalse(insights.evidence_input([row]))

    def test_other_work_and_ambiguous_excerpt_do_not_count(self):
        from citetree import reporting, insights

        paper = "Other method [5] was successful. It helps [2], but only on sparse graphs."
        other = dict(
            relation="unrelated",
            sentiment="positive",
            quote="Other method [5] was successful.",
            page=1,
            institutions=[],
        )
        for text, quote in [
            (paper, other),
            (
                "It helps [2] on A. It helps [2] on B.",
                dict(other, relation="external", quote="It helps [2]"),
            ),
        ]:
            with patch("citetree.server.infer", return_value=dict(quote)):
                row = analyze(
                    dict(pdf=(None, [text]), model="test", target="T", authors="Other", en=True)
                )
            reporting.effective(row, dict(kind="external", basis="review", evidence="verified"))
            self.assertFalse(row["eligible"])
            self.assertFalse(insights.evidence_input([row]))
            if text != paper:
                self.assertEqual(row["quoteLocation"], "ambiguous")
                self.assertEqual(row["quoteParts"][1], "")
        extra = dict(
            quote="It helps [2]", quoteTarget="target", relation="external", sentiment="neutral", page=1
        )
        with patch("citetree.server.infer", return_value=dict(other, alternatives=[extra])):
            row = analyze(dict(pdf=(None, [paper]), model="test", target="T", authors="Other", en=True))
        reporting.effective(row, dict(kind="external", basis="review"))
        self.assertEqual(
            (row["eligible"], row["quote"], row["sentiment"]), (True, "It helps [2]", "neutral")
        )
        self.assertIn("only on sparse graphs", row["quoteParts"][2])
        for reason, eligible in (("author", True), ("attribution", False)):
            row = dict(other, relation="unknown", unknownReason=reason)
            reporting.effective(row, dict(kind="external", basis="review"))
            self.assertEqual(row["eligible"], eligible)

    def test_manual_only_no_pdf_download(self):
        from unittest.mock import Mock

        with tempfile.TemporaryDirectory() as path, patch.dict("os.environ", CITETREE_DATA=path), patch(
            "citetree.discovery.download"
        ) as get:
            model = Mock(return_value=dict(relation="external"))
            q = Queue(model)
            q.inventory = Inventory(q.root)
            material = dict(name="paper.txt", data="YWJj")
            data = dict(
                papers=[dict(title="Demo", sources=[material, material])],
                auto=False,
                fullText=True,
                model="test",
            )
            key = q.submit(dict(data, inventoryId=q.inventory.submit(data)["id"]))
            q.pool.shutdown()
            q.inventory.pool.shutdown()
            self.assertEqual(q.access("/report", key)["analyzed"], 1)
            get.assert_not_called()
            model.assert_called_once()
