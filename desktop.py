"""Small desktop controller for the local CiteTree server and browser UI."""
import os
import sys
import threading
import tkinter as tk
from tkinter import messagebox, ttk
from pathlib import Path
from urllib.request import Request, urlopen
import webbrowser

RELEASES = "https://github.com/rmpku/CiteTree/releases/latest"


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


def main():
    prepare_runtime()
    test = "--smoke-test" in sys.argv
    root = tk.Tk()
    root.withdraw()
    root.title("CiteTree")
    try:
        from citetree import server as app
        root.title("CiteTree v" + app.VERSION)
        host = app.create_server()
        if host is None:
            if test:
                raise RuntimeError("Test requires a free port")
            app.open_homepage()
            return
        worker = threading.Thread(target=host.serve_forever, daemon=True)
        worker.start()
        try:
            def close():
                with app.projects.lock:
                    busy = any(q.active or q.inventory.active for q in app.projects.groups.values())
                if busy:
                    messagebox.showinfo("CiteTree", "Wait for active tasks to finish or stop them in Tasks & reports.")
                    return
                root.quit()

            pane = ttk.Frame(root, padding=24)
            pane.pack(fill="both", expand=True)
            ttk.Label(pane, text="CiteTree v" + app.VERSION, font=("Helvetica", 23, "bold")).pack(anchor="w")
            ttk.Label(pane, text="Local analysis  ·  " + app.URL).pack(anchor="w", pady=(6,16))
            ttk.Button(pane, text="Open CiteTree", command=app.open_homepage).pack(fill="x")
            ttk.Button(pane, text="Check releases", command=lambda: webbrowser.open(RELEASES)).pack(fill="x", pady=6)
            ttk.Button(pane, text="Quit", command=close).pack(fill="x")
            root.protocol("WM_DELETE_WINDOW", close)
            root.resizable(False, False)
            root.deiconify()
            if test:
                root.update()
                verify(app)
                return
            root.after(150, app.open_homepage)
            root.mainloop()
        finally:
            host.shutdown()
            host.server_close()
            worker.join()
    except (Exception, SystemExit) as exc:
        if test:
            import traceback
            Path("smoke-failure.txt").write_text(traceback.format_exc(), encoding="utf-8")
            return 1
        messagebox.showerror("CiteTree", f"Unable to start CiteTree.\n{exc}")
        return 1
    finally:
        root.destroy()


if __name__ == "__main__":
    sys.exit(main())
