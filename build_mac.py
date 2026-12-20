"""Build MarkdownReader.app with PyInstaller (macOS; build.py is the Windows one).

Usage:  python build_mac.py
Output: dist/MarkdownReader.app

The icon, assets/app.icns, is drawn by assets/make_icon.swift.
"""

from __future__ import annotations

import importlib.util
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ICON = ROOT / "assets" / "app.icns"
BUNDLE_ID = "com.markdownreader.app"
VENV_PYTHON = ROOT / ".venv" / "bin" / "python"


def declare_file_types(app: Path) -> None:
    """Tell Finder which files the app opens, then sign again (the edit breaks the signature)."""
    plist = app / "Contents" / "Info.plist"
    info = plistlib.loads(plist.read_bytes())
    markdown = "net.daringfireball.markdown"
    info["CFBundleDisplayName"] = "Markdown Reader"
    info["CFBundleDocumentTypes"] = [
        {
            "CFBundleTypeName": "Markdown Document",
            "CFBundleTypeRole": "Editor",
            "LSHandlerRank": "Default",
            "LSItemContentTypes": [markdown],
        },
        {
            "CFBundleTypeName": "Text Document",
            "CFBundleTypeRole": "Editor",
            "LSHandlerRank": "Alternate",
            "LSItemContentTypes": ["public.plain-text"],
        },
    ]
    info["UTImportedTypeDeclarations"] = [
        {
            "UTTypeIdentifier": markdown,
            "UTTypeDescription": "Markdown Document",
            "UTTypeConformsTo": ["public.plain-text"],
            "UTTypeTagSpecification": {"public.filename-extension": ["md", "markdown", "mdown", "mkd"]},
        }
    ]
    plist.write_bytes(plistlib.dumps(info))
    subprocess.run(["codesign", "--force", "--deep", "--sign", "-", str(app)], check=True)


def find_python() -> str:
    """A Python that has PyInstaller: the one running this script, or the project's .venv."""
    if importlib.util.find_spec("PyInstaller"):
        return sys.executable
    if VENV_PYTHON.exists():
        check = subprocess.run([str(VENV_PYTHON), "-c", "import PyInstaller"], capture_output=True)
        if check.returncode == 0:
            return str(VENV_PYTHON)
    sys.exit(
        "ไม่พบ PyInstaller ติดตั้งก่อนด้วยคำสั่ง:\n"
        "  python3.12 -m venv .venv\n"
        "  .venv/bin/pip install pyinstaller"
    )


def main() -> None:
    if sys.platform != "darwin":
        sys.exit("build_mac.py runs on macOS only; use build.py on Windows")
    python = find_python()  # before anything is deleted
    app = ROOT / "dist" / "MarkdownReader.app"
    work = ROOT / "build" / "macos"  # apart from the Windows build, which stays untouched
    for folder in (app, work):
        shutil.rmtree(folder, ignore_errors=True)
    command = [python, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--windowed"]
    command += ["--name", "MarkdownReader", "--icon", str(ICON)]
    command += ["--osx-bundle-identifier", BUNDLE_ID]
    command += ["--workpath", str(work), "--specpath", str(work)]
    subprocess.run([*command, str(ROOT / "md_reader.py")], cwd=ROOT, check=True)
    shutil.rmtree(ROOT / "dist" / "MarkdownReader", ignore_errors=True)  # same files as inside the .app
    declare_file_types(app)
    print(f"app   -> {app}")


if __name__ == "__main__":
    main()
