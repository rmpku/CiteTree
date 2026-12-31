"""Build the self-contained preview without including user data."""

from pathlib import Path
from base64 import b64encode

root = Path(__file__).resolve().parents[1]
web = root / "web"
html = (web / "index.html").read_text(encoding="utf8")
for name in ("style.css", "workspace.css", "report.css"):
    css = (web / name).read_text(encoding="utf8")
    html = html.replace(
        f'<link rel="stylesheet" href="{name}">', f"<style>{css}</style>"
    )
for name in ("report.js", "cultivation.js", "app.js", "local.js", "inventory.js", "workspace.js"):
    js = (web / name).read_text(encoding="utf8")
    html = html.replace(f'<script src="{name}"></script>', f"<script>{js}</script>")
for name, mime in (("tree.svg", "image/svg+xml"), ("masters.webp", "image/webp")):
    art = b64encode((web / name).read_bytes()).decode()
    html = html.replace(f'"{name}"', f'"data:{mime};base64,{art}"')
(root / "dist").mkdir(exist_ok=True)
(root / "dist" / "CiteTree.html").write_text(html, encoding="utf8")
