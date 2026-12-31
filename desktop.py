"""Open the browser workspace without a separate controller window."""
import json
import os
import sys
from pathlib import Path
from urllib.request import Request, urlopen


def prepare_runtime():
    # Windowed builds have no terminal. HTTP request logging expects a stream.
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    if sys.stdout is None:
        sys.stdout = sys.stderr
    if getattr(sys, "frozen", False):
        import certifi
        os.environ.setdefault("SSL_CERT_FILE", certifi.where())
        if sys.platform.startswith("linux"):
            # Do not pass bundled libraries to the browser or Codex CLI.
            if "LD_LIBRARY_PATH_ORIG" in os.environ:
                os.environ["LD_LIBRARY_PATH"] = os.environ["LD_LIBRARY_PATH_ORIG"]
            else:
                os.environ.pop("LD_LIBRARY_PATH", None)
    if sys.platform == "darwin":
        os.environ["PATH"] = os.pathsep.join([
            str(Path.home() / ".local/bin"), "/opt/homebrew/bin", "/usr/local/bin",
            os.environ.get("PATH", os.defpath),
        ])


def verify(app):
    from citetree import knowledge
    if not knowledge.catalog()[1]:
        raise RuntimeError("Missing catalog")
    for path, marker in [("/", b"local.js"), ("/models", b"Codex"), ("/workspace.js", b"loadTasks")]:
        with urlopen(app.URL + path, timeout=10) as response:
            if marker not in response.read():
                raise RuntimeError(path)
    app.check_running_version()
    for event in ("open", "close"):
        data = json.dumps({"tab": "a" * 32, "event": event}).encode()
        request = Request(app.URL + "/tab", data, {"Origin": app.URL, "Content-Type": "application/json"})
        with urlopen(request, timeout=5) as response:
            if response.status != 200:
                raise RuntimeError("Tab tracking unavailable")
    check = Request(
        app.URL + "/check-runtime", b"{}", {"Origin": app.URL, "Content-Type": "application/json"}
    )
    with urlopen(check, timeout=20) as response:
        if b'"login"' not in response.read():
            raise RuntimeError("Local checks unavailable")
    if not app.word({"example": True, "rows": []}).startswith(b"PK"):
        raise RuntimeError("Word export failed")
    for path in ("templates/priority_template.html", "rules/dimension_rules.json"):
        if not (app.ROOT / path).is_file():
            raise RuntimeError(path)


def show_error(error):
    # A desktop dialog is only needed when the browser cannot show the problem.
    import tkinter as tk
    from tkinter import messagebox

    root = tk.Tk()
    root.withdraw()
    try:
        messagebox.showerror("CiteTree", str(error), parent=root)
    finally:
        root.destroy()


def main():
    prepare_runtime()
    test = "--smoke-test" in sys.argv
    try:
        from citetree import server as app

        def launch():
            if not app.open_homepage():
                show_error(f"Could not open your browser. Open {app.URL} within three minutes.")

        host = app.create_server()
        if host is None:
            if test:
                raise RuntimeError("Test requires a free port")
            launch()
            return
        app.serve(host, launch=launch if not test else None, verify=(lambda: verify(app)) if test else None)
    except (Exception, SystemExit) as exc:
        if test:
            import traceback
            Path("smoke-failure.txt").write_text(traceback.format_exc(), encoding="utf-8")
        else:
            show_error(exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
