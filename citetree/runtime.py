"""Local CLI discovery and optional API credentials for this server process."""

import os
import re
import subprocess
import tempfile
from pathlib import Path
from typing import NamedTuple
from urllib.parse import urlsplit


def codex_path():
    # Never search the working directory implicitly (including on Windows).
    home = Path.home()
    roots = [Path(p) for p in os.get_exec_path() if os.path.isabs(p)]
    roots.extend([home / ".local/bin", home / ".npm-global/bin", home / ".volta/bin"])
    if os.name == "nt":
        if os.getenv("APPDATA"):
            roots.append(Path(os.environ["APPDATA"]) / "npm")
        names = ("codex.exe", "codex.cmd", "codex.bat")
    else:
        roots.extend([Path("/opt/homebrew/bin"), Path("/usr/local/bin")])
        names = ("codex",)
    for folder in dict.fromkeys(roots):
        for name in names:
            path = folder / name
            if path.is_file() and os.access(path, os.X_OK):
                return str(path)
    return None


def cli_options(executable):
    env = os.environ.copy()
    env.pop("CITE_KEY", None)
    env["PATH"] = os.pathsep.join([str(Path(executable).parent), *os.get_exec_path()])
    return dict(env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def inspect_cli():
    """Only inspect local metadata. Never expose command output or account details."""
    exe = codex_path()
    status = dict(state="missing", version="", login="unknown")
    if not exe:
        return status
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
            login = check("login", "status")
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
