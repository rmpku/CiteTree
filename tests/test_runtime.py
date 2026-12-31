"""No network, user credentials or installed CLIs are required for these checks."""

import json
from io import BytesIO
import os
from pathlib import Path
import subprocess
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from citetree import runtime, server


class BrowserTabTests(unittest.TestCase):
    def setUp(self):
        self.clock = 10
        self.jobs = SimpleNamespace(active={}, inventory=SimpleNamespace(active={}))
        project = SimpleNamespace(lock=threading.RLock(), groups={"queue": self.jobs})
        for ctx in (
            patch.object(server, "projects", project, create=True),
            patch.object(server.time, "monotonic", side_effect=lambda: self.clock),
        ):
            ctx.start()
            self.addCleanup(ctx.stop)
        self.tabs = server.BrowserTabs()

    def test_last_tab_only_and_refresh(self):
        self.assertFalse(self.tabs.should_stop())
        self.tabs.disconnected()
        self.clock += 4
        self.assertFalse(self.tabs.should_stop())
        self.assertTrue(self.tabs.begin_request())
        self.clock += 10
        self.assertFalse(self.tabs.should_stop())
        self.tabs.disconnected()
        self.tabs.end_request()
        self.clock += 5
        self.assertTrue(self.tabs.should_stop())
        self.assertFalse(self.tabs.begin_request())

    def test_multiple_browsers_and_active_work(self):
        for _ in range(2):
            self.assertTrue(self.tabs.begin_request())
        self.tabs.disconnected()
        self.tabs.end_request()
        self.clock += 6
        self.assertFalse(self.tabs.should_stop())
        self.assertTrue(self.tabs.begin_request())
        self.tabs.disconnected()
        self.tabs.end_request()
        self.clock += 6
        self.assertFalse(self.tabs.should_stop())
        self.jobs.inventory.active["list"] = True
        self.tabs.end_request()
        self.assertFalse(self.tabs.should_stop())
        self.jobs.inventory.active.clear()
        self.jobs.active["report"] = True
        self.assertFalse(self.tabs.should_stop())
        self.jobs.active.clear()
        self.assertTrue(self.tabs.should_stop())

    def test_connection_loss(self):
        from http.server import ThreadingHTTPServer
        from urllib.request import Request, urlopen

        with ThreadingHTTPServer(("127.0.0.1", 0), server.Handler) as host:
            host.tabs = self.tabs
            origin = "http://127.0.0.1:" + str(host.server_port)
            with patch.object(server, "URL", origin):
                # Use a real loopback socket. No pagehide or explicit close request.
                worker = threading.Thread(target=host.handle_request, daemon=True)
                worker.start()
                req = Request(
                    origin + "/tab",
                    b'{"watch":true}',
                    {"Origin": origin, "Content-Type": "application/json"},
                )
                with urlopen(req, timeout=3) as response:
                    self.assertEqual(response.readline(), b".\n")
                    self.assertFalse(self.tabs.should_stop())
                worker.join(2)
                for _ in range(100):
                    if self.tabs.pending == 0:
                        break
                    threading.Event().wait(0.01)
                self.clock += 5
                self.assertTrue(self.tabs.should_stop())


class LauncherVersionTests(unittest.TestCase):
    @patch("http.server.ThreadingHTTPServer", side_effect=OSError())
    @patch("citetree.server.urlopen")
    def test_only_matching_version_is_reused(self, request, _):
        def response(version):
            return BytesIO(json.dumps(dict(name="CiteTree", version=version)).encode())

        request.side_effect = [response(server.VERSION)]
        self.assertIsNone(server.create_server())
        request.side_effect = [response("0.1.2")]
        with self.assertRaisesRegex(SystemExit, "0.1.2"):
            server.create_server()
        request.side_effect = [OSError(), BytesIO(b'{"Codex":false,"API":false}')]
        with self.assertRaisesRegex(SystemExit, "previous CiteTree"):
            server.create_server()
        request.side_effect = [OSError(), BytesIO(b'{"unknown":true}')]
        with self.assertRaisesRegex(SystemExit, "18763"):
            server.create_server()


class MacSelectionTests(unittest.TestCase):
    def test_diagnostic_reasons_and_privacy(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp, "Private Folder/Codex.app")

            def diagnostic():
                details = {}
                self.assertIsNone(runtime._mac_cli(Path(tmp), details, app))
                self.assertNotIn(tmp, json.dumps(details))
                return details["reason"]

            self.assertEqual(diagnostic(), "app_missing")
            app.mkdir(parents=True)
            self.assertEqual(diagnostic(), "cli_missing")
            exe = app / "Contents/Resources/codex"
            exe.parent.mkdir(parents=True)
            exe.touch(mode=0o700)
            with patch("os.access", return_value=False):
                self.assertEqual(diagnostic(), "access")
            with patch.object(runtime, "_signed_cli", return_value=False):
                self.assertEqual(diagnostic(), "unverified")
            with patch.object(runtime, "_signed_cli", side_effect=subprocess.TimeoutExpired([], 1)):
                self.assertEqual(diagnostic(), "signature_timeout")

    @patch.object(runtime.sys, "platform", "darwin")
    @patch.object(runtime, "_selected_app", None)
    @patch("subprocess.run")
    def test_picker_precedence_reset_and_rejections(self, run):
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp, "Renamed App.app")
            cli = app / "Contents/Resources/codex"
            cli.parent.mkdir(parents=True)
            cli.touch(mode=0o700)
            run.return_value = subprocess.CompletedProcess([], 0, str(app) + "\n", "")
            with patch.object(runtime, "_signed_cli", return_value=False):
                self.assertEqual(runtime.select_app("choose"), "unverified")
                self.assertFalse(runtime.manual_selection())
            with patch.object(runtime, "_signed_cli", return_value=True):
                self.assertEqual(runtime.select_app("choose"), "selected")
                self.assertEqual(runtime.codex_path(), str(cli))
                self.assertTrue(runtime.manual_selection())
                run.return_value = subprocess.CompletedProcess([], 1, "", "Cancelled (-128)")
                self.assertEqual(runtime.select_app("choose"), "cancelled")
                self.assertEqual(runtime.codex_path(), str(cli))
                self.assertEqual(runtime.select_app("auto"), "auto")
                self.assertFalse(runtime.manual_selection())

    def test_no_path_or_login_output_returned(self):
        with patch.object(
            runtime, "inspect_cli", return_value=dict(state="missing", reason="app_missing")
        ), patch.object(
            runtime,
            "configured_api",
            return_value=runtime.Api("https://private.invalid", "private-key", "private-model"),
        ):
            info = server.runtime_report()
            self.assertNotIn("private", json.dumps(info))
            self.assertEqual(info["version"], server.VERSION)
            self.assertEqual(info["providers"], {"Codex": False, "API": True})


class RuntimeTests(unittest.TestCase):
    def test_mac_app_layouts_and_signature(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            app = home / "Applications/Codex.app"
            for relative in ("codex", "codex-cli/CodexCLI.app/Contents/MacOS/codex"):
                target = app / "Contents/Resources" / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.touch(mode=0o700)
                with patch.object(runtime, "_mac_apps", return_value=[app]), patch.object(
                    runtime, "_signed_cli", return_value=False
                ):
                    self.assertIsNone(runtime._mac_cli(home))
                with patch.object(runtime, "_mac_apps", return_value=[app]), patch.object(
                    runtime, "_signed_cli", return_value=True
                ):
                    self.assertEqual(runtime._mac_cli(home), str(target))
                target.unlink()

    def test_mac_discovery_does_not_launch_app(self):
        home = Path.home()
        moved = home / "Custom Location/Codex.app"
        with patch(
            "subprocess.run", return_value=subprocess.CompletedProcess([], 0, str(moved) + "\n")
        ) as run:
            apps = list(runtime._mac_apps(home))
            self.assertIn(home / "Applications/Codex.app", apps)
            self.assertIn(home / "Applications/ChatGPT.app", apps)
            self.assertIn(moved, apps)
            self.assertIn("URLForApplicationWithBundleIdentifier", run.call_args.args[0][-1])

    @unittest.skipIf(os.name == "nt", "macOS search paths")
    def test_client_only_detection_and_inference_use_same_executable(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            Path, "home", return_value=Path(tmp)
        ), patch.dict(os.environ, {"PATH": "/nonexistent"}), patch.object(
            runtime.sys, "platform", "darwin"
        ):
            app = Path(tmp, "Custom Location/ChatGPT.app")
            exe = app / "Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex"
            exe.parent.mkdir(parents=True)
            exe.touch(mode=0o700)
            flags = "--skip-git-repo-check --ephemeral --sandbox --ignore-user-config"

            def run(args, **kwargs):
                self.assertEqual(args[0], str(exe))
                if "-o" in args:
                    Path(args[args.index("-o") + 1]).write_text('{"ok":true}')
                return subprocess.CompletedProcess(args, 0, "1.2.3 " + flags, "")

            original = Path.is_file
            with patch.object(runtime, "_mac_apps", return_value=[app]), patch.object(
                runtime, "_signed_cli", return_value=True
            ), patch("subprocess.run", side_effect=run), patch.object(
                Path, "is_file", lambda p: p.is_relative_to(tmp) and original(p)
            ):
                self.assertTrue(server.models()["Codex"])
                info = runtime.inspect_cli()
                self.assertEqual(
                    info, dict(source="desktop", state="ready", version="1.2.3", login="signed_in")
                )
                self.assertTrue(server.infer("sample", "Codex")["ok"])
                standalone = Path(tmp, ".codex/packages/standalone/current/bin/codex")
                standalone.parent.mkdir(parents=True)
                standalone.touch(mode=0o700)
                self.assertEqual(runtime.codex_path(), str(standalone))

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
