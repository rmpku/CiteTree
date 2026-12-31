"""No network, user credentials or installed CLIs are required for these checks."""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from citetree import runtime, server


class RuntimeTests(unittest.TestCase):
    def test_fallback_path_without_working_directory(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            Path, "home", return_value=Path(tmp)
        ), patch.dict(os.environ, {"PATH": ".", "APPDATA": tmp}):
            name = "codex.cmd" if os.name == "nt" else "codex"
            target = Path(tmp, ".local", "bin", name)
            target.parent.mkdir(parents=True)
            target.touch(mode=0o700)
            self.assertEqual(runtime.codex_path(), str(target))

    @patch("citetree.runtime.codex_path", return_value=None)
    @patch("subprocess.run")
    def test_missing(self, run, _):
        self.assertEqual(runtime.inspect_cli()["state"], "missing")
        run.assert_not_called()

    @patch("citetree.runtime.codex_path", return_value="/bin/codex")
    @patch("subprocess.run")
    def test_login_and_compatibility(self, run, _):
        def result(text, code=0):
            return subprocess.CompletedProcess([], code, text, "")

        flags = "--skip-git-repo-check --ephemeral --sandbox --ignore-user-config"
        version = result("codex-cli 1.2.3")
        for response, login in [
            (result("sensitive account"), "signed_in"),
            (result("Not logged in", 1), "signed_out"),
            (result("sensitive error", 2), "unknown"),
        ]:
            run.side_effect = [version, result(flags), response]
            info = runtime.inspect_cli()
            self.assertEqual(info, dict(state="ready", version="1.2.3", login=login))
            self.assertEqual(run.call_args.args[0][1:], ["login", "status"])
            self.assertNotIn("CITE_KEY", run.call_args.kwargs["env"])
        run.side_effect = [version, result("--sandbox")]
        self.assertEqual(runtime.inspect_cli()["state"], "incompatible")
        run.side_effect = subprocess.TimeoutExpired([], 5)
        self.assertEqual(runtime.inspect_cli()["state"], "timeout")


@patch.dict(os.environ, {"CITE_KEY": "", "CITE_URL": "", "CITE_MODEL": ""})
@patch.object(runtime, "session_api", None)
class ProbeTests(unittest.TestCase):
    form = dict(
        confirm=True,
        model="API",
        url="https://example.invalid/v1/chat/completions",
        modelId="test-model",
        key="temporary-credential",
    )

    @patch("citetree.server.infer")
    def test_reject_incomplete_or_untrusted_input(self, infer):
        for change in (
            dict(confirm=False),
            dict(url="http://example.invalid"),
            dict(key=""),
            dict(url="https://user:pass@example.invalid/"),
            dict(model="wrong"),
        ):
            self.assertNotEqual(server.test_connection({**self.form, **change})["status"], "ok")
        infer.assert_not_called()
        self.assertIsNone(runtime.configured_api())

    @patch("citetree.server.infer")
    def test_api_test_and_no_credential_echo(self, infer):
        infer.return_value = dict(ok=True, content=self.form["key"])
        result = server.test_connection(dict(self.form, prompt="private paper"))
        self.assertEqual(result, {"status": "ok"})
        self.assertNotIn("private paper", infer.call_args.args[0])
        self.assertTrue(server.models()["API"])
        self.assertNotIn(self.form["key"], json.dumps(server.model_options()))
        self.assertEqual(runtime.configured_api().model, self.form["modelId"])
        self.assertNotEqual(server.test_connection(self.form)["status"], "ok")
        infer.assert_called_once()

    @patch("citetree.server.infer")
    def test_failure_never_applies_config(self, infer):
        infer.side_effect = [ValueError(self.form["key"]), TimeoutError(), {"ok": "true"}]
        for status in ("failed", "timeout", "unexpected"):
            self.assertEqual(server.test_connection(self.form), {"status": status})
            self.assertIsNone(runtime.configured_api())

    @patch("citetree.server.infer", return_value={"ok": True})
    def test_cli_selection_and_single_probe(self, infer):
        with patch(
            "citetree.server.model_options", return_value={"Codex": [dict(id="chosen", efforts=[])]}
        ):
            data = dict(model="Codex", modelId="chosen", effort="", confirm=True)
            with server._test_lock:
                self.assertEqual(server.test_connection(data)["status"], "busy")
            self.assertEqual(server.test_connection(data)["status"], "ok")
            self.assertEqual(infer.call_args.args[1:], ("Codex", "chosen", ""))
