"""Build a static site from a fixed list of public assets, without the local app."""
from pathlib import Path
import shutil
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SITE = (
    "index.html", "en.html", "tree.svg", "canopy.svg", "site.css", "site.js",
    "report-preview.png", "scholars.png", "citation-evidence.png", "sitemap.xml",
)
DEMO = (
    "tree.svg", "masters.webp", "style.css", "report.css", "workspace.css",
    "report.js", "cultivation.js", "app.js", "demo.js",
)


def build(out):
    out.mkdir()
    demo = out / "demo"
    demo.mkdir()
    for source, target, names in ((ROOT.parent / "docs", out, SITE), (ROOT / "web", demo, DEMO)):
        for name in names:
            path = source / name
            if path.is_symlink() or not path.is_file():
                raise ValueError(path)
            shutil.copyfile(path, target / name)

    html = (ROOT / "web/index.html").read_text(encoding="utf-8")
    local = ''.join(f'<script src="{name}.js"></script>' for name in ("local", "inventory", "workspace"))
    if html.count(local) != 1 or '<html lang="zh-CN">' not in html:
        raise ValueError("Unexpected application entry point")
    policy = ("default-src 'none'; script-src 'self' 'unsafe-inline'; "
              "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
              "connect-src 'none'; form-action 'none'; base-uri 'none'")
    html = html.replace(local, '<script src="demo.js"></script>')
    html = html.replace('<html lang="zh-CN">', '<html lang="zh-CN" data-edition="demo">')
    html = html.replace('<head>', f'<head><meta http-equiv="Content-Security-Policy" content="{policy}">')
    (demo / "index.html").write_text(html, encoding="utf-8")


if __name__ == "__main__":
    dist = ROOT / "dist"
    dist.mkdir(exist_ok=True)
    target = dist / "pages"
    with tempfile.TemporaryDirectory(dir=dist) as tmp:
        stage = Path(tmp) / "pages"
        build(stage)
        if target.exists():
            shutil.rmtree(target)
        stage.rename(target)
