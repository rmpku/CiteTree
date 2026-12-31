"""Local CLI discovery and optional API credentials for this server process."""

import os
import re
import subprocess
import sys
import tempfile
import threading
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple
from urllib.parse import urlsplit

# macOS can put the CLI inside either application without adding it to PATH.
# Query Launch Services for renamed/moved installs without opening the client.
_MAC_LOOKUP = (
    'ObjC.import("AppKit"); '
    'const app = $.NSWorkspace.sharedWorkspace.URLForApplicationWithBundleIdentifier("com.openai.codex"); '
    'app.isNil() ? "" : ObjC.unwrap(app.path)'
)
_MAC_LAYOUTS = (
    "codex-cli/CodexCLI.app/Contents/MacOS/codex",
    "codex",
    "codex-cli/bin/codex",
    "codex-cli",
)
_mac_lock = threading.Lock()


def _mac_apps(home):
    for folder in (Path("/Applications"), home / "Applications"):
        for name in ("Codex.app", "ChatGPT.app"):
            yield folder / name
    try:
        lookup = subprocess.run(
            ["/usr/bin/osascript", "-l", "JavaScript", "-e", _MAC_LOOKUP],
            capture_output=True,
            text=True,
            timeout=3,
        )
        app = Path(lookup.stdout.strip())
        if not lookup.returncode and app.is_absolute() and app.suffix == ".app":
            yield app
    except (OSError, subprocess.TimeoutExpired):
        pass


@lru_cache(maxsize=12)
def _signed_cli(path, identity):
    # The file identity invalidates the result when a client updates in place.
    result = subprocess.run(
        [
            "/usr/bin/codesign",
            "--verify",
            '-R=anchor apple generic and certificate leaf[subject.OU] = "2DC432GLL2"',
            str(path),
        ],
        capture_output=True,
        timeout=10,
    )
    return result.returncode == 0


# A manually selected app is used only by this server process.
_selected_app = None
_picker_lock = threading.Lock()
_PICK_APP = (
    'choose file of type {"com.apple.application-bundle"} '
    'with prompt "Choose Codex.app or ChatGPT.app" default location (path to applications folder)\n'
    "return POSIX path of result"
)


def _mac_cli(home, details=None, selected=None):
    """Check known CLI layouts, never the app's GUI or an arbitrary executable."""
    reasons = [
        "app_missing",
        "cli_missing",
        "access",
        "signature_error",
        "signature_timeout",
        "unverified",
    ]
    failures = {"app_missing"}
    apps = [selected] if selected else _mac_apps(home)
    with _mac_lock:
        seen = set()
        for app in apps:
            if app in seen:
                continue
            seen.add(app)
            try:
                if not app.is_dir():
                    continue
                failures.add("cli_missing")
                resources = app / "Contents/Resources"
                for layout in _MAC_LAYOUTS:
                    candidate = resources / layout
                    if not candidate.is_file():
                        continue
                    if not os.access(candidate, os.X_OK):
                        failures.add("access")
                        continue
                    st = candidate.stat()
                    identity = (st.st_dev, st.st_ino, st.st_ctime_ns, st.st_size)
                    try:
                        if _signed_cli(candidate, identity):
                            return str(candidate)
                        failures.add("unverified")
                    except subprocess.TimeoutExpired:
                        failures.add("signature_timeout")
                    except OSError:
                        failures.add("signature_error")
            except OSError:
                failures.add("access")
    if details is not None:
        details["reason"] = max(failures, key=reasons.index)
    return None


def manual_selection():
    return _selected_app is not None


def select_app(action):
    """Receive the path only from the system picker, never from an HTTP parameter."""
    global _selected_app
    if sys.platform != "darwin" or action not in ("choose", "auto"):
        return "unsupported"
    if not _picker_lock.acquire(blocking=False):
        return "busy"
    try:
        if action == "auto":
            _selected_app = None
            return "auto"
        choice = subprocess.run(
            ["/usr/bin/osascript", "-e", _PICK_APP],
            capture_output=True,
            text=True,
            timeout=120,
        )
        if choice.returncode:
            return "cancelled" if "-128" in choice.stderr else "picker_error"
        app = Path(choice.stdout.rstrip("\n"))
        if not app.is_absolute() or app.suffix.lower() != ".app":
            return "cli_missing"
        details = {}
        if not _mac_cli(Path.home(), details, app):
            return details["reason"]
        _selected_app = app
        return "selected"
    except (OSError, subprocess.TimeoutExpired):
        return "picker_error"
    finally:
        _picker_lock.release()


def codex_path(details=None):
    # Never search the working directory implicitly (including on Windows).
    home = Path.home()
    selected = _selected_app
    if sys.platform == "darwin" and selected:
        return _mac_cli(home, details, selected)
    roots = [Path(p) for p in os.get_exec_path() if os.path.isabs(p)]
    roots.extend([home / ".local/bin", home / ".npm-global/bin", home / ".volta/bin"])
    if os.name == "nt":
        if os.getenv("APPDATA"):
            roots.append(Path(os.environ["APPDATA"]) / "npm")
        names = ("codex.exe", "codex.cmd", "codex.bat")
    else:
        roots.extend([Path("/opt/homebrew/bin"), Path("/usr/local/bin")])
        if sys.platform == "darwin":
            roots.append(home / ".codex/packages/standalone/current/bin")
        names = ("codex",)
    for folder in dict.fromkeys(roots):
        for name in names:
            path = folder / name
            if path.is_file() and os.access(path, os.X_OK):
                return str(path)
    return _mac_cli(home, details) if sys.platform == "darwin" else None


def cli_options(executable):
    env = os.environ.copy()
    env.pop("CITE_KEY", None)
    env["PATH"] = os.pathsep.join([str(Path(executable).parent), *os.get_exec_path()])
    return dict(env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def inspect_cli():
    """Only inspect local metadata. Never expose command output or account details."""
    status = dict(state="missing", version="", login="unknown")
    exe = codex_path(status)
    if not exe:
        return status
    if sys.platform == "darwin" and _selected_app:
        status["source"] = "manual"
    elif sys.platform == "darwin" and ".app/Contents/Resources/" in exe:
        status["source"] = "desktop"
    status["state"] = "error"
    try:
        with tempfile.TemporaryDirectory() as tmp:

            def check(*args):
                return subprocess.run(
                    [exe, *args],
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    encoding="utf-8",
                    errors="replace",
                    cwd=tmp,
                    timeout=5,
                    **cli_options(exe)
                )

            version = check("--version")
            if version.returncode:
                return status
            match = re.search(r"\b\d+\.\d+\.\d+\b", version.stdout)
            if match:
                status["version"] = match[0]
            help_text = check("exec", "--help")
            flags = ("--skip-git-repo-check", "--ephemeral", "--sandbox", "--ignore-user-config")
            if help_text.returncode or not all(flag in help_text.stdout for flag in flags):
                status["state"] = "incompatible"
                return status
            status["state"] = "ready"
            try:
                login = check("login", "status")
            except (subprocess.TimeoutExpired, OSError):
                return status
            if login.returncode == 0:
                status["login"] = "signed_in"
            elif "not logged in" in (login.stdout + login.stderr).lower():
                status["login"] = "signed_out"
    except subprocess.TimeoutExpired:
        status["state"] = "timeout"
    except OSError:
        status["state"] = "error"
    return status


class Api(NamedTuple):
    url: str
    key: str
    model: str


session_api = None


def configured_api():
    config = Api(*(os.getenv("CITE_" + k, "").strip() for k in ("URL", "KEY", "MODEL")))
    return config if all(config) else session_api


def api_form(data):
    """Accept a new credential only together with its own endpoint and model."""
    api = Api(*(data[k].strip() for k in ("url", "key", "modelId")))
    parts = urlsplit(api.url)
    local = parts.hostname in ("localhost", "127.0.0.1", "::1")
    if (
        not all(api)
        or not parts.hostname
        or parts.username is not None
        or parts.fragment
        or (parts.scheme != "https" and not (local and parts.scheme == "http"))
        or any(re.search(r"[\x00-\x20\x7f]", s) for s in api)
    ):
        raise ValueError("Invalid API settings")
    return api
