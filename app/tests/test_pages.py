"""Verify the boundary between public assets and the local analysis workspace."""
from pathlib import Path
import re
import tempfile
import unittest

from scripts.build_pages import build, ROOT


class PagesTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.site = Path(folder.name) / "pages"
        build(self.site)
        self.demo = self.site / "demo"

    def test_demo_uses_shared_sources_and_blocks_connections(self):
        entry = (self.demo / "index.html").read_text(encoding="utf-8")
        self.assertIn('data-edition="demo"', entry)
        self.assertIn("connect-src 'none'", entry)
        self.assertIn("form-action 'none'", entry)
        self.assertEqual(re.findall(r'<script src="([^"]+)"', entry),
                         ["report.js", "cultivation.js", "app.js", "demo.js"])
        for name in re.findall(r'(?:src|href)="([^"]+)"', entry):
            self.assertEqual((self.demo / name).read_bytes(), (ROOT / "web" / name).read_bytes())
        for script in self.demo.glob("*.js"):
            self.assertNotRegex(script.read_text(encoding="utf-8"), r'\b(?:fetch|XMLHttpRequest|WebSocket)\s*\(')

    def test_local_only_assets_excluded(self):
        for path in self.site.rglob("*"):
            if path.is_file():
                self.assertIn(path.suffix, {".js", ".html", ".css", ".svg", ".webp", ".png", ".xml"})
                self.assertNotIn(path.name, {"inventory.js", "workspace.js", "local.js"})
        local = (ROOT / "web/index.html").read_text(encoding="utf-8")
        self.assertNotIn('data-edition="demo"', local)
        for script in ("local.js", "workspace.js", "inventory.js"):
            self.assertIn(script, local)

    def test_site_links(self):
        for name in ("index.html", "en.html"):
            html = (self.site / name).read_text(encoding="utf-8")
            self.assertIn('href="demo/', html)
            for url in re.findall(r'(?:src|href)="([^"]+)"', html):
                if not url.startswith(("https:", "#")):
                    self.assertTrue((self.site / url.split("#")[0].split("?")[0]).exists(), url)
