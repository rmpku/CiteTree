"""Regression coverage for author checks, model choices and revision history."""

import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from citetree import server
from citetree.inventory import Inventory, authors, compare


def work(name, uid="", orcid="", org="", key="W2"):
    return dict(
        id=key,
        title="Test",
        authorships=[
            dict(
                author=dict(display_name=name, id=uid, orcid=orcid),
                institutions=[dict(display_name=org)],
            )
        ],
    )


class AuthorTests(unittest.TestCase):
    def test_matching(self):
        target = authors(work("José Lane", "A1", "https://orcid.org/01", "College"))
        for source, expected in [
            (work("Lane, J.", "A2", "01"), ("self", "orcids")),
            (work("José Lane", "A1", "02"), ("unknown", "conflict")),
            (work("Jose Lane", "A2", org="College"), ("unknown", "context_match")),
            (work("Lane José", "A2"), ("unknown", "name_match")),
            (work("J. Lane", "A2"), ("unknown", "name_match")),
            (work("Other Person", "A2"), ("external", "openalex_names")),
            (work("Other Person", "A9999999999"), ("external", "names")),
            (work("O. Person"), ("unknown", "incomplete")),
            (dict(work("Other Person", "A2"), is_authors_truncated=True), ("unknown", "incomplete")),
        ]:
            with self.subTest(source=source):
                self.assertEqual(compare(target, authors(source)), expected)

    def test_review_precedence_and_snapshots(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        store = Inventory(Path(tmp.name))
        self.addCleanup(store.pool.shutdown)
        with patch("citetree.discovery.resolve", return_value=work("Alice Lane", "A1", key="W1")), patch(
            "citetree.discovery.citation_page",
            return_value=dict(results=[work("A. Lane", "A2")], meta=dict(next_cursor=None, count=1)),
        ):
            key = store.submit(dict(papers=[dict(title="Test")], auto=True))
            store.pool.submit(lambda: None).result(5)
        j = store.read(key)["job"]
        self.assertEqual(j["unknown"], 1)
        saved = store.read(key, True)
        item = dict(relation="external", quote="As shown in [1].", reason="Author evidence", page=1)
        outcomes = {(0, "W2"): item}
        store.reconcile(key["id"], {(0, "W2"): dict(item, reason="", authorEvidence="Anna Lane")})
        self.assertEqual(store.read(key)["job"]["rev"], j["rev"])
        store.reconcile(key["id"], outcomes)
        self.assertEqual(store.read(key)["job"]["rev"], j["rev"])
        item.update(authorEvidence="Anna Lane", page=0)
        store.reconcile(key["id"], outcomes)
        self.assertEqual(store.read(key)["job"]["rev"], j["rev"])
        item.update(page=1)
        store.reconcile(key["id"], outcomes)
        store.reconcile(key["id"], outcomes)
        latest = store.read(key)
        self.assertEqual(latest["job"]["rev"], j["rev"] + 1)
        self.assertEqual(latest["job"]["external"], 1)
        self.assertEqual(latest["rows"][0]["basis"], "model")
        self.assertEqual(store.read(dict(key, rev=j["rev"]), True), saved)
        self.assertEqual(store.csv_path(latest["job"]).read_bytes(), store.read(key, True))
        store.control(
            dict(
                key,
                action="check",
                rev=j["rev"] + 1,
                kind="unknown",
                scope=0,
                source="W2",
                note="needs review",
            )
        )
        store.reconcile(key["id"], outcomes, recheck=True)
        self.assertEqual(store.read(key)["job"]["unknown"], 1)
        self.assertEqual(store.read(key)["rows"][0]["basis"], "review")

    def test_name_match_requires_text_evidence(self):
        args = dict(
            target="Target",
            authors="Alice Lane",
            en=True,
            model="Codex",
            pdf=(None, ["Anna Lane et al. See [1]."]),
            identity=dict(ambiguous=[dict(target="Alice Lane", source="A. Lane")]),
        )
        result = dict(
            relation="external",
            quote="See [1].",
            reason="Distinct names",
            institutions=[],
            sentiment="neutral",
        )
        for evidence, kind in [("Invented name", "unknown"), ("Anna Lane", "external")]:
            with patch("citetree.server.infer", return_value=dict(result, authorEvidence=evidence)):
                self.assertEqual(server.analyze(args)["relation"], kind)


class ModelTests(unittest.TestCase):
    def test_analysis_defaults_and_explicit_overrides(self):
        expected = dict(model="Codex", modelId="gpt-6.3-astra", effort="medium")
        for choice in [{}, {"model": "Codex"}, dict(model="Codex", modelId="", effort="")]:
            self.assertEqual(server.analysis_settings(choice), expected)
        for explicit in [
            dict(expected, effort=""),
            dict(expected, effort="high"),
            dict(expected, modelId="other", effort="low"),
            dict(model="API", modelId="api-a", effort=""),
        ]:
            self.assertEqual(server.analysis_settings(explicit), explicit)
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, CODEX_HOME=directory):
            self.assertEqual(server.model_options()["defaults"], expected)
            server.validate_selection(expected)

    def test_validate_catalog(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, CODEX_HOME=directory):
            catalog = dict(
                models=[
                    dict(
                        slug="model-a",
                        visibility="list",
                        supported_reasoning_levels=[dict(effort="low")],
                    ),
                    dict(slug="hidden", visibility="hide"),
                ]
            )
            Path(directory, "models_cache.json").write_text(json.dumps(catalog))
            self.assertEqual(server.model_options()["Codex"], [dict(id="model-a", efforts=["low"])])
            args = dict(model="Codex", modelId="model-a", effort="low")
            server.validate_selection(args)
            with self.assertRaises(ValueError):
                server.validate_selection(dict(args, effort="high"))
            with self.assertRaises(ValueError):
                server.validate_selection(dict(args, modelId="hidden"))

    @patch("citetree.runtime.codex_path", return_value="/bin/codex")
    def test_cli_runtime_from_header_only(self, _):
        def run(cmd, **kwargs):
            Path(cmd[cmd.index("-o") + 1]).write_text('{"runtime":{"modelId":"fake"}}')
            return SimpleNamespace(
                returncode=0, stderr="model: actual\nreasoning effort: medium\nuser\nmodel: fake\n"
            )

        with patch("citetree.server.subprocess.run", side_effect=run) as execute:
            result = server.infer("hello", "Codex", "selected", "high")
            cmd = execute.call_args.args[0]
            self.assertEqual(cmd[cmd.index("--model") + 1], "selected")
            self.assertIn('model_reasoning_effort="high"', cmd)
            self.assertEqual(result["runtime"], dict(modelId="actual", effort="medium"))
            server.infer("hello", "Codex")
            self.assertNotIn("--model", execute.call_args.args[0])
            self.assertNotIn("-c", execute.call_args.args[0])

    @patch.dict(
        os.environ,
        CITE_MODEL="api-a",
        CITE_MODELS="api-b",
        CITE_REASONING_EFFORTS="low,medium",
        CITE_KEY="dummy-secret",
        CITE_URL="https://example.invalid",
    )
    @patch("citetree.server.urlopen")
    def test_api_runtime(self, request):
        request.return_value.__enter__.return_value.read.return_value = json.dumps(
            dict(choices=[dict(message=dict(content="{}"))], model="actual")
        )
        self.assertNotIn("dummy-secret", json.dumps(server.model_options()))
        server.validate_selection(dict(model="API", modelId="api-b", effort="medium"))
        result = server.infer("hello", "API", "api-b", "medium")
        body = json.loads(request.call_args.args[0].data)
        self.assertEqual((body["model"], body["reasoning_effort"]), ("api-b", "medium"))
        self.assertEqual(result["runtime"], dict(modelId="actual", effort=None))
        server.infer("hello", "API")
        self.assertNotIn("reasoning_effort", json.loads(request.call_args.args[0].data))
