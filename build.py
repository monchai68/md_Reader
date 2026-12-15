"""Build MarkdownReader.exe with PyInstaller.

Usage:  python build.py
Output: dist/MarkdownReader.exe
"""

from __future__ import annotations

import shutil
import struct
import subprocess
import sys
import tempfile
import tkinter as tk
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ICON = ROOT / "assets" / "app.ico"
ICON_SIZES = (16, 24, 32, 48, 64, 128, 256)
ACCENT = "#4f5bd5"
WHITE = "#ffffff"


def draw_icon(size: int) -> tk.PhotoImage:
    """The 'M↓' logo (same design as the in-app icon), drawn at any size."""
    k = size / 32
    grid = [[ACCENT] * size for _ in range(size)]
    r = 7 * k

    def rect(x0: float, y0: float, x1: float, y1: float) -> None:
        for y in range(round(y0 * k), round(y1 * k)):
            for x in range(round(x0 * k), round(x1 * k)):
                grid[y][x] = WHITE

    rect(5, 9, 8, 23)
    rect(15, 9, 18, 23)
    steps = max(4, size // 4)
    for i in range(steps):  # smooth diagonals at large sizes
        t = i / steps * 4
        rect(8 + t, 10 + t, 10 + t, 13 + t)
        rect(13 - t, 10 + t, 15 - t, 13 + t)
    rect(22, 9, 25, 18)
    for i in range(steps + 1):
        t = i / steps * 5
        rect(19 + t, 17 + t, 28 - t, 18 + t)

    image = tk.PhotoImage(width=size, height=size)
    image.put(" ".join("{" + " ".join(row) + "}" for row in grid))
    for y in range(size):
        for x in range(size):
            cx, cy = min(x, size - 1 - x), min(y, size - 1 - y)
            if cx < r and cy < r and (r - cx - 0.5) ** 2 + (r - cy - 0.5) ** 2 > r * r:
                image.tk.call(image.name, "transparency", "set", x, y, 1)
    return image


def make_ico(path: Path) -> None:
    """Write a multi-size .ico made of PNG images (supported since Windows Vista)."""
    root = tk.Tk()
    root.withdraw()
    pngs: list[bytes] = []
    with tempfile.TemporaryDirectory() as tmp:
        for size in ICON_SIZES:
            png = Path(tmp) / f"{size}.png"
            draw_icon(size).write(str(png), format="png")
            pngs.append(png.read_bytes())
    root.destroy()

    header = struct.pack("<HHH", 0, 1, len(pngs))
    offset = len(header) + 16 * len(pngs)
    entries, data = b"", b""
    for size, png in zip(ICON_SIZES, pngs):
        dim = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png), offset + len(data))
        data += png
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(header + entries + data)


def main() -> None:
    make_ico(ICON)
    print(f"icon  -> {ICON}")
    for folder in ("build", "dist"):
        shutil.rmtree(ROOT / folder, ignore_errors=True)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--noconfirm",
            "--clean",
            "--onefile",
            "--windowed",
            "--name",
            "MarkdownReader",
            "--icon",
            str(ICON),
            str(ROOT / "md_reader.py"),
        ],
        cwd=ROOT,
        check=True,
    )
    (ROOT / "MarkdownReader.spec").unlink(missing_ok=True)
    print(f"exe   -> {ROOT / 'dist' / 'MarkdownReader.exe'}")


if __name__ == "__main__":
    main()
