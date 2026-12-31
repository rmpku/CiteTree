"""Build and smoke-test a self-contained desktop bundle on the target platform."""
import os
from pathlib import Path
import platform
import plistlib
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
VERSION = (ROOT / "citetree/VERSION").read_text(encoding="ascii").strip()
OS = platform.system()
ARCH = platform.machine().lower().replace("amd64", "x86_64")


def main():
    output = ROOT / "dist" / "desktop"
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        temp = Path(tmp)
        dist = temp / "dist"
        cmd = [
            sys.executable, "-m", "PyInstaller", "--noconfirm", "--onedir",
            "--windowed", "--name", "CiteTree", "--distpath", str(dist),
            "--specpath", tmp, "--workpath", str(temp / "build"),
            "--add-data", f"{ROOT / 'citetree/VERSION'}{os.pathsep}citetree",
            "--collect-all", "pypdfium2_raw",
            # python-docx resolves parts/../templates, so parts must exist on disk.
            "--collect-all", "docx",
        ]
        for dependency in ("pypdfium2", "python-docx", "pillow", "lxml", "typing-extensions", "certifi"):
            cmd.extend(["--copy-metadata", dependency])
        license_file = Path(os.__file__).parent / "LICENSE.txt"
        if license_file.exists():
            cmd.extend(["--add-data", f"{license_file}{os.pathsep}python-license"])
        # Use tracked files only. Never package caches or a user's local documents.
        paths = subprocess.check_output(
            ["git", "ls-files", "-z", "web", "rules", "templates", "knowledge"], cwd=ROOT
        ).decode().split("\0")
        for name in paths:
            if not name or name.endswith(".py") or name == "web/demo.js":
                continue
            file = ROOT / name
            if file.is_symlink() or not file.is_file():
                raise ValueError(name)
            cmd.extend(["--add-data", f"{file}{os.pathsep}{Path(name).parent}"])
        subprocess.run([*cmd, str(ROOT / "desktop.py")], cwd=ROOT, check=True)
        if OS == "Darwin":
            bundle = dist / "CiteTree.app"
            plist = bundle / "Contents/Info.plist"
            info = plistlib.loads(plist.read_bytes())
            info.update(CFBundleVersion=VERSION, CFBundleShortVersionString=VERSION, LSUIElement=True)
            plist.write_bytes(plistlib.dumps(info))
            # Changing Info.plist invalidates the outer ad-hoc signature.
            subprocess.run(["codesign", "--force", "--sign", "-", str(bundle)], check=True)
            subprocess.run(["codesign", "--verify", "--deep", "--strict", str(bundle)], check=True)
        executable = {"Darwin": "CiteTree.app/Contents/MacOS/CiteTree",
                      "Windows": "CiteTree/CiteTree.exe", "Linux": "CiteTree/CiteTree"}[OS]
        env = dict(os.environ, CITETREE_DATA=str(temp / "test-data"), PYTHONNOUSERSITE="1")
        for key in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV"):
            env.pop(key, None)
        try:
            subprocess.run([str(dist / executable), "--smoke-test"], cwd=temp, env=env,
                           check=True, timeout=90)
        finally:
            log = temp / "smoke-failure.txt"
            if log.exists():
                print(log.read_text(encoding="utf-8"))
        name = str(output / f"CiteTree-{OS.replace('Darwin', 'macOS')}-{ARCH}")
        if OS == "Darwin":
            subprocess.run(["ditto", "-c", "-k", "--keepParent", str(dist / "CiteTree.app"),
                            name + ".zip"], check=True)
        else:
            shutil.make_archive(name, "zip" if OS == "Windows" else "gztar", dist, "CiteTree")


if __name__ == "__main__":
    main()
