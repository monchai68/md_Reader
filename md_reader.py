"""Markdown Reader – a small desktop app for reading and editing Markdown files.

Run:          python md_reader.py [file.md]
Register:     python md_reader.py --register     (adds it to "Open with" for .md files)
Unregister:   python md_reader.py --unregister
"""

from __future__ import annotations

import codecs
import ctypes
import json
import os
import re
import struct
import subprocess
import sys
import tkinter as tk
import tkinter.font as tkfont
import webbrowser
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from urllib.parse import unquote

import win_assoc
from md_render import (
    BODY_SIZE,
    EDIT_SIZE,
    LIST_RE,
    FontBook,
    MarkdownHighlighter,
    MarkdownRenderer,
    extract_headings,
    pick_family,
)

APP_NAME = "Markdown Reader"
IS_MAC = sys.platform == "darwin"
OPENABLE = (".md", ".markdown", ".mdown", ".mkd", ".txt")
FONT_PT_DEFAULT, FONT_PT_MIN, FONT_PT_MAX = 14, 8, 40  # reading font size, 1 pt per zoom step
BODY_FAMILIES = ("Sarabun", "TH Sarabun New", "Leelawadee UI", "Segoe UI", "Tahoma")
ICON_FAMILIES = ("Segoe Fluent Icons", "Segoe MDL2 Assets")
# icon name -> (glyph in the Windows icon font, plain-text fallback)
GLYPHS = {
    "files": ("\uE8B7", "▤"),
    "toc": ("\uE8FD", "☰"),
    "zoom_in": ("\uE8A3", "+"),
    "zoom_out": ("\uE71F", "−"),
    "up": ("\uE74A", "↑"),
    "folder_open": ("\uE838", "…"),
    "refresh": ("\uE72C", "⟳"),
}
SIDEBAR_DEFAULT, SIDEBAR_MIN, SIDEBAR_MAX = 250, 150, 600
MAX_RECENT = 10
MAX_PIN_ROWS = 8  # more pinned folders than this scroll inside their list
ENCODING_NAMES = {
    "utf-8": "UTF-8",
    "utf-8-sig": "UTF-8 BOM",
    "utf-16": "UTF-16",
    "cp874": "TIS-620",
}

THEMES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#f3f4f8",
        "surface": "#ffffff",
        "sidebar": "#f7f8fb",
        "border": "#e3e6ee",
        "text": "#232938",
        "heading": "#111522",
        "muted": "#6b7385",
        "accent": "#4f5bd5",
        "accent_hover": "#3f4abf",
        "accent_soft": "#e8eafb",
        "accent_text": "#ffffff",
        "hover": "#eef0f5",
        "segment": "#eceef4",
        "segment_hover": "#e1e4ec",
        "code_text": "#c0265e",
        "code_bg": "#f2f3f7",
        "pre_bg": "#f5f6f9",
        "pre_text": "#273043",
        "quote_bg": "#f4f5fb",
        "quote_text": "#4b5468",
        "link": "#3b5bdb",
        "select": "#d3d9fa",
        "find": "#fff0a6",
        "find_current": "#ffc94d",
        "table_head": "#eff1f6",
        "table_row": "#ffffff",
        "table_alt": "#f8f9fb",
        "scroll": "#d3d7e0",
        "scroll_hover": "#b6bcc9",
        "hl_heading": "#3b46c4",
        "success": "#1f8a5b",
        "warning": "#b7791f",
        "danger": "#d64545",
        "tooltip_bg": "#232938",
        "tooltip_fg": "#ffffff",
    },
    "dark": {
        "bg": "#15171c",
        "surface": "#1c1f25",
        "sidebar": "#191b21",
        "border": "#2c3039",
        "text": "#d6dae3",
        "heading": "#f2f4f8",
        "muted": "#8c94a5",
        "accent": "#7f8cff",
        "accent_hover": "#96a1ff",
        "accent_soft": "#2a2f4c",
        "accent_text": "#10121a",
        "hover": "#272a33",
        "segment": "#25282f",
        "segment_hover": "#30343e",
        "code_text": "#ff8fb3",
        "code_bg": "#2a2d36",
        "pre_bg": "#22252c",
        "pre_text": "#d6dae3",
        "quote_bg": "#21242b",
        "quote_text": "#a9b0bf",
        "link": "#8ea0ff",
        "select": "#36406b",
        "find": "#5a4a12",
        "find_current": "#9c7410",
        "table_head": "#262931",
        "table_row": "#1c1f25",
        "table_alt": "#20232a",
        "scroll": "#3a3e49",
        "scroll_hover": "#4b505d",
        "hl_heading": "#9aa6ff",
        "success": "#4cc38a",
        "warning": "#e0a84a",
        "danger": "#ff6b6b",
        "tooltip_bg": "#e9ebf1",
        "tooltip_fg": "#15171c",
    },
}


# --------------------------------------------------------------------------- settings


def _settings_path() -> Path:
    base = os.environ.get("APPDATA")
    if base:
        folder = Path(base)
    elif IS_MAC:
        folder = Path.home() / "Library" / "Application Support"
    else:
        folder = Path.home()
    return folder / "MarkdownReader" / "settings.json"


def load_settings() -> dict:
    path = _settings_path()
    if IS_MAC and not path.exists():  # settings written before the app had macOS support
        path = Path.home() / "MarkdownReader" / "settings.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(data: dict) -> None:
    path = _settings_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


def shortcut_text(text: str) -> str:
    """Name shortcuts the way this platform does (Cmd instead of Ctrl on a Mac)."""
    return text.replace("Ctrl", "Cmd") if IS_MAC else text


def open_external(path: Path) -> None:
    """Open a file or folder with the system's default app."""
    if IS_MAC:
        subprocess.Popen(["open", str(path)])
    else:
        os.startfile(path)  # type: ignore[attr-defined]


def link_path(target: str) -> Path:
    """Local path of a Markdown link target (plain path or file:/// URL)."""
    if target.lower().startswith("file:///"):
        target = target[7:] if IS_MAC else target[8:]  # POSIX paths keep the leading slash
    return Path(unquote(target))


def association_help() -> str:
    """The step the user has to do by hand to open .md files with this app."""
    if not IS_MAC:
        return (
            "คลิกขวาที่ไฟล์ .md > Open with > Choose another app\n"
            "> เลือก Markdown Reader แล้วกด Always"
        )
    steps = (
        "ทำครั้งเดียวใน Finder:\n"
        "1. คลิกไฟล์ .md หนึ่งไฟล์ แล้วกด Cmd+I\n"
        "2. ที่หัวข้อ “เปิดด้วย” (Open with) เลือก MarkdownReader\n"
        "3. กด “เปลี่ยนทั้งหมด…” (Change All…)"
    )
    if not getattr(sys, "frozen", False):
        steps = "ต้องใช้แอปแบบ .app ก่อน (สร้างด้วย python3 build_mac.py แล้วย้ายไปไว้ใน Applications)\n\n" + steps
    return steps


def decode_bytes(raw: bytes) -> tuple[str, str]:
    """Decode file bytes; returns (text, encoding used to write it back)."""
    if raw.startswith(codecs.BOM_UTF8):
        return raw[3:].decode("utf-8", errors="replace"), "utf-8-sig"
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return raw.decode("utf-16", errors="replace"), "utf-16"
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass
    try:
        return raw.decode("cp874"), "cp874"  # Thai Windows / TIS-620
    except UnicodeDecodeError:
        return raw.decode("utf-8", errors="replace"), "utf-8"


def shorten_middle(text: str, limit: int = 70) -> str:
    if len(text) <= limit:
        return text
    keep = (limit - 1) // 2
    return text[:keep] + "…" + text[-keep:]


# --------------------------------------------------------------------------- small widgets


class Tooltip:
    def __init__(self, widget: tk.Widget, app: "MarkdownReader", text: str, side: str = "bottom") -> None:
        self.widget = widget
        self.side = side
        self.app = app
        self.text = shortcut_text(text)
        self.tip: tk.Toplevel | None = None
        self.job: str | None = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _schedule(self, _event: tk.Event) -> None:
        self._hide()
        self.job = self.widget.after(550, self._show)

    def _show(self) -> None:
        self.job = None
        theme = self.app.theme
        tip = tk.Toplevel(self.widget)
        tip.wm_overrideredirect(True)
        tip.attributes("-topmost", True)
        tk.Label(
            tip,
            text=self.text,
            font=self.app.ui_small,
            bg=theme["tooltip_bg"],
            fg=theme["tooltip_fg"],
            padx=self.app.px(8),
            pady=self.app.px(4),
        ).pack()
        tip.update_idletasks()
        if self.side == "right":
            x = self.widget.winfo_rootx() + self.widget.winfo_width() + self.app.px(6)
            y = self.widget.winfo_rooty() + (self.widget.winfo_height() - tip.winfo_height()) // 2
        else:
            x = self.widget.winfo_rootx() + (self.widget.winfo_width() - tip.winfo_width()) // 2
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + self.app.px(6)
        x = max(4, min(x, self.widget.winfo_screenwidth() - tip.winfo_width() - 4))
        tip.wm_geometry(f"+{x}+{y}")
        self.tip = tip

    def _hide(self, _event: tk.Event | None = None) -> None:
        if self.job:
            self.widget.after_cancel(self.job)
            self.job = None
        if self.tip is not None:
            self.tip.destroy()
            self.tip = None


class FlatButton(tk.Label):
    """A flat, theme-aware button with hover feedback."""

    def __init__(
        self,
        master: tk.Widget,
        app: "MarkdownReader",
        text: str,
        command,
        *,
        kind: str = "ghost",
        tooltip: str | None = None,
        font: tkfont.Font | None = None,
        padx: int = 11,
        pady: int = 5,
        tooltip_side: str = "bottom",
    ) -> None:
        super().__init__(
            master,
            text=text,
            font=font or app.ui_font,
            padx=app.px(padx),
            pady=app.px(pady),
            bd=0,
            cursor="hand2",
        )
        self.app = app
        self.kind = kind
        self.command = command
        self.selected = False
        self.enabled = True
        self.hover = False
        self.base_font = font or app.ui_font
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<ButtonRelease-1>", self._click)
        app.buttons.append(self)
        if tooltip:
            Tooltip(self, app, tooltip, tooltip_side)

    def _set_hover(self, value: bool) -> None:
        self.hover = value
        self.paint()

    def _click(self, event: tk.Event) -> None:
        if self.enabled and 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height():
            self.command()

    def set_selected(self, value: bool) -> None:
        self.selected = value
        self.paint()

    def set_enabled(self, value: bool) -> None:
        self.enabled = value
        self.configure(cursor="hand2" if value else "")
        self.paint()

    def paint(self) -> None:
        t = self.app.theme
        base = self.master.cget("bg")
        hover = self.hover and self.enabled
        font = self.base_font
        if self.kind == "primary":
            bg, fg = (t["accent_hover"] if hover else t["accent"]), t["accent_text"]
            if not self.enabled:
                bg, fg = t["segment"], t["muted"]
        elif self.kind == "activity":
            if self.selected:
                bg, fg = t["accent_soft"], t["accent"]
            else:
                bg, fg = (t["hover"] if hover else base), (t["text"] if hover else t["muted"])
        elif self.kind == "segment":
            if self.selected:
                bg, fg, font = t["surface"], t["accent"], self.app.ui_bold
            else:
                bg, fg = (t["segment_hover"] if hover else base), t["muted"]
        else:
            bg = t["hover"] if hover else base
            fg = t["text"] if self.enabled else t["muted"]
        self.configure(bg=bg, fg=fg, font=font)


def make_icon(color: str, fg: str = "#ffffff", size: int = 32) -> tk.PhotoImage:
    """Draw a small 'M↓' app icon without any image files."""
    grid = [[color] * size for _ in range(size)]
    transparent: list[tuple[int, int]] = []
    r = 7
    for y in range(size):
        for x in range(size):
            cx = min(x, size - 1 - x)
            cy = min(y, size - 1 - y)
            if cx < r and cy < r and (r - cx - 0.5) ** 2 + (r - cy - 0.5) ** 2 > r * r:
                transparent.append((x, y))

    def rect(x0: int, y0: int, x1: int, y1: int) -> None:
        for yy in range(y0, y1):
            for xx in range(x0, x1):
                grid[yy][xx] = fg

    rect(5, 9, 8, 23)  # M left stem
    rect(15, 9, 18, 23)  # M right stem
    for k in range(4):  # M diagonals
        rect(8 + k, 10 + k, 10 + k, 13 + k)
        rect(13 - k, 10 + k, 15 - k, 13 + k)
    rect(22, 9, 25, 18)  # arrow stem
    for k in range(5):  # arrow head
        rect(19 + k, 17 + k, 28 - k, 18 + k)

    image = tk.PhotoImage(width=size, height=size)
    image.put(" ".join("{" + " ".join(row) + "}" for row in grid))
    for x, y in transparent:
        image.tk.call(image.name, "transparency", "set", x, y, 1)
    return image


def load_icons() -> list[tk.PhotoImage]:
    """The images in assets/app.ico (all PNG), largest first; empty if the file is missing."""
    base = Path(__file__).resolve().parent
    try:
        ico = (base / "assets" / "app.ico").read_bytes()
        images = []
        for n in range(struct.unpack_from("<H", ico, 4)[0]):
            size, offset = struct.unpack_from("<II", ico, 6 + 16 * n + 8)
            images.append(tk.PhotoImage(data=ico[offset : offset + size]))
    except (OSError, struct.error, tk.TclError):
        return []
    return images[::-1]


# --------------------------------------------------------------------------- app


class MarkdownReader:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.settings = load_settings()
        self.theme_name = self.settings.get("theme") if self.settings.get("theme") in THEMES else "light"
        self.theme = THEMES[self.theme_name]

        body = pick_family(root, BODY_FAMILIES)
        mono = pick_family(root, ("Cascadia Mono", "Consolas", "Menlo", "Courier New"))
        self.fonts = FontBook(root, body, mono)
        pt = self.settings.get("font_pt", FONT_PT_DEFAULT)
        self.font_pt = pt if isinstance(pt, int) and FONT_PT_MIN <= pt <= FONT_PT_MAX else FONT_PT_DEFAULT
        self.fonts.set_scale(self.font_pt / BODY_SIZE)
        self.dpi = self.fonts.dpi
        self.ui_font = tkfont.Font(root, family=body, size=10)
        self.ui_bold = tkfont.Font(root, family=body, size=10, weight="bold")
        self.ui_small = tkfont.Font(root, family=body, size=9)
        self.title_font = tkfont.Font(root, family=body, size=12, weight="bold")
        self.icon_font = tkfont.Font(root, family="Segoe UI Symbol", size=12)
        families = {f.lower() for f in tkfont.families(root)}
        glyph_family = next((f for f in ICON_FAMILIES if f.lower() in families), None)
        self.has_glyphs = glyph_family is not None
        self.glyph_font = tkfont.Font(root, family=glyph_family or "Segoe UI Symbol", size=13)
        self.glyph_small = tkfont.Font(root, family=glyph_family or "Segoe UI Symbol", size=10)

        self.file_path: Path | None = None
        self.has_doc = False
        self.dirty = False
        self.mode = "read"
        self.encoding = "utf-8"
        self.newline = "\n"
        self.mtime: int | None = None
        self.recent: list[str] = [p for p in self.settings.get("recent", []) if isinstance(p, str)]
        self.sidebar_visible = bool(self.settings.get("sidebar", True))
        try:
            sw = float(self.settings.get("sidebar_width", SIDEBAR_DEFAULT))
        except (TypeError, ValueError):
            sw = SIDEBAR_DEFAULT
        self.sidebar_width = min(max(sw, SIDEBAR_MIN), SIDEBAR_MAX)
        self._sidebar_drag_x: int | None = None
        self.outline: list[tuple[int, str, int]] = []
        panel = self.settings.get("sidebar_panel")
        self.sidebar_panel = panel if panel in ("files", "toc") else "toc"
        self.explorer_root: Path | None = None
        self._explorer_paths: dict[str, Path] = {}  # tree item id -> path
        self._explorer_items: dict[str, str] = {}  # normcased path -> tree item id
        self._explorer_syncing = False
        pinned = self.settings.get("pinned_folders")
        self.pinned: list[str] = [p for p in pinned if isinstance(p, str)] if isinstance(pinned, list) else []
        self._pin_paths: dict[str, Path] = {}  # pinned list item id -> path

        self.buttons: list[FlatButton] = []
        self._painted: list[tuple[tk.Widget, dict[str, str]]] = []
        self._jobs: dict[str, str] = {}
        self._flash_job: str | None = None
        self._find_visible = False
        self._matches: list[tuple[str, str]] = []
        self._match_index = -1
        self._last_text: tk.Text | None = None
        self._checking_disk = False
        # The .app has its own icon; setting one here would replace it in the Dock.
        if not (IS_MAC and getattr(sys, "frozen", False)):
            # The .exe does not contain the .ico file, so it draws its window icon.
            self._icons = load_icons() or [make_icon(THEMES["light"]["accent"])]
            root.iconphoto(True, *self._icons)

        root.title(APP_NAME)
        root.minsize(self.px(760), self.px(480))
        self._restore_geometry()
        self._setup_ttk()
        self._build()
        self._bind_keys()
        self.apply_theme()
        self.set_mode("read")
        root.protocol("WM_DELETE_WINDOW", self._close)
        if IS_MAC:
            root.createcommand("::tk::mac::Quit", self._close)  # Cmd+Q must ask about unsaved changes too
            root.createcommand("::tk::mac::OpenDocument", self._open_from_finder)

    # ---- helpers ----------------------------------------------------------

    def px(self, n: float) -> int:
        return round(n * self.dpi)

    def glyph(self, name: str) -> str:
        icon, fallback = GLYPHS[name]
        return icon if self.has_glyphs else fallback

    def _paint(self, widget: tk.Widget, **roles: str) -> tk.Widget:
        self._painted.append((widget, roles))
        return widget

    def _debounce(self, name: str, ms: int, fn) -> None:
        job = self._jobs.pop(name, None)
        if job:
            self.root.after_cancel(job)

        def run() -> None:
            self._jobs.pop(name, None)
            fn()

        self._jobs[name] = self.root.after(ms, run)

    def source(self) -> str:
        return self.editor.get("1.0", "end-1c")

    @property
    def doc_name(self) -> str:
        if self.file_path:
            return self.file_path.name
        return "ไม่มีชื่อ.md" if self.has_doc else "ยังไม่ได้เปิดไฟล์"

    # ---- layout -----------------------------------------------------------

    def _restore_geometry(self) -> None:
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        size = self.settings.get("size")
        if isinstance(size, list) and len(size) == 2 and all(isinstance(v, int) for v in size):
            w, h = size
        else:
            w, h = self.px(1120), self.px(760)
        w, h = min(w, sw - 40), min(h, sh - 80)
        self.root.geometry(f"{w}x{h}+{(sw - w) // 2}+{max(0, (sh - h) // 3)}")
        if self.settings.get("maximized"):
            self.root.state("zoomed")

    def _setup_ttk(self) -> None:
        self.style = ttk.Style(self.root)
        self.style.theme_use("clam")
        self.style.layout(
            "App.Vertical.TScrollbar",
            [
                (
                    "Vertical.Scrollbar.trough",
                    {
                        "sticky": "ns",
                        "children": [("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})],
                    },
                )
            ],
        )
        self.style.layout("Side.Vertical.TScrollbar", self.style.layout("App.Vertical.TScrollbar"))
        self.style.layout("Explorer.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])

    def _style_ttk(self) -> None:
        t = self.theme
        self.style.configure(
            "Explorer.Treeview",
            background=t["sidebar"],
            fieldbackground=t["sidebar"],
            foreground=t["text"],
            bordercolor=t["sidebar"],
            lightcolor=t["sidebar"],
            darkcolor=t["sidebar"],
            borderwidth=0,
            font=self.ui_font,
            rowheight=self.px(26),
            indent=self.px(14),
        )
        self.style.map(
            "Explorer.Treeview",
            background=[("selected", t["accent_soft"])],
            foreground=[("selected", t["accent"])],
        )
        self.explorer.tag_configure("dir", foreground=t["heading"])
        self.pin_list.tag_configure("pin", foreground=t["heading"])
        self.pin_list.tag_configure("current", foreground=t["accent"])
        self.style.configure(
            "Side.Vertical.TScrollbar",
            troughcolor=t["sidebar"],
            background=t["scroll"],
            bordercolor=t["sidebar"],
            lightcolor=t["scroll"],
            darkcolor=t["scroll"],
            arrowsize=self.px(10),
            gripcount=0,
            relief="flat",
        )
        side_active = [("pressed", t["scroll_hover"]), ("active", t["scroll_hover"])]
        self.style.map("Side.Vertical.TScrollbar", background=side_active, lightcolor=side_active, darkcolor=side_active)
        self.style.configure(
            "App.Vertical.TScrollbar",
            troughcolor=t["surface"],
            background=t["scroll"],
            bordercolor=t["surface"],
            lightcolor=t["scroll"],
            darkcolor=t["scroll"],
            arrowsize=self.px(10),
            gripcount=0,
            relief="flat",
        )
        active = [("pressed", t["scroll_hover"]), ("active", t["scroll_hover"])]
        self.style.map("App.Vertical.TScrollbar", background=active, lightcolor=active, darkcolor=active)

    def _build(self) -> None:
        root = self.root
        P = self._paint

        # ---- top bar
        self.topbar = P(tk.Frame(root), bg="surface")
        self.topbar.pack(fill="x")
        bar = P(tk.Frame(self.topbar), bg="surface")
        bar.pack(fill="x", padx=self.px(14), pady=self.px(10))

        logo = P(tk.Label(bar, text="M↓", font=self.title_font, padx=self.px(7), pady=self.px(1)), bg="accent", fg="accent_text")
        logo.pack(side="left")
        titles = P(tk.Frame(bar), bg="surface")
        titles.pack(side="left", padx=(self.px(12), 0), fill="x", expand=True)
        self.name_label = P(tk.Label(titles, font=self.title_font, anchor="w"), bg="surface", fg="heading")
        self.name_label.pack(anchor="w", fill="x")
        self.path_label = P(tk.Label(titles, font=self.ui_small, anchor="w"), bg="surface", fg="muted")
        self.path_label.pack(anchor="w", fill="x")

        actions = P(tk.Frame(bar), bg="surface")
        actions.pack(side="right")

        seg = P(tk.Frame(actions, padx=self.px(3), pady=self.px(3)), bg="segment")
        seg.pack(side="left")
        self.mode_buttons: dict[str, FlatButton] = {}
        for key, label, tip in (
            ("read", "อ่าน", "โหมดอ่าน  (Ctrl+E สลับ)"),
            ("edit", "แก้ไข", "โหมดแก้ไข  (Ctrl+E สลับ)"),
            ("split", "แยกจอ", "แก้ไขพร้อมดูตัวอย่าง  (Ctrl+Shift+E)"),
        ):
            button = FlatButton(seg, self, label, lambda k=key: self.set_mode(k), kind="segment", tooltip=tip, padx=12, pady=3)
            button.pack(side="left")
            self.mode_buttons[key] = button

        def separator() -> None:
            P(tk.Frame(actions, width=1, height=self.px(22)), bg="border").pack(side="left", padx=self.px(10))

        separator()
        FlatButton(actions, self, "ใหม่", self.new_file, tooltip="เอกสารใหม่  (Ctrl+N)").pack(side="left")
        FlatButton(actions, self, "เปิด", self.open_dialog, tooltip="เปิดไฟล์  (Ctrl+O)").pack(side="left", padx=(self.px(2), 0))
        self.btn_save = FlatButton(actions, self, "บันทึก", self.save, kind="primary", tooltip="บันทึก  (Ctrl+S)", padx=14)
        self.btn_save.pack(side="left", padx=(self.px(6), 0))
        self.btn_more = FlatButton(actions, self, "⋯", self._show_more_menu, tooltip="เมนูเพิ่มเติม", font=self.icon_font, padx=8, pady=1)
        self.btn_more.pack(side="left", padx=(self.px(4), 0))
        separator()
        FlatButton(actions, self, "⌕", self.toggle_find, tooltip="ค้นหา  (Ctrl+F)", font=self.icon_font, padx=8, pady=1).pack(side="left")
        FlatButton(actions, self, "◐", self.toggle_theme, tooltip="สลับธีมสว่าง / มืด", font=self.icon_font, padx=8, pady=1).pack(side="left")

        self.topbar_border = P(tk.Frame(root, height=1), bg="border")
        self.topbar_border.pack(fill="x")

        # ---- find bar (hidden until Ctrl+F)
        self.findbar = P(tk.Frame(root), bg="surface")
        inner = P(tk.Frame(self.findbar), bg="surface")
        inner.pack(fill="x", padx=self.px(14), pady=self.px(7))
        P(tk.Label(inner, text="ค้นหา", font=self.ui_font), bg="surface", fg="muted").pack(side="left")
        self.find_var = tk.StringVar()
        self.find_var.trace_add("write", lambda *_: self._find_refresh(jump=True))
        self.find_entry = P(
            tk.Entry(inner, textvariable=self.find_var, font=self.ui_font, relief="flat", width=34, highlightthickness=1),
            bg="bg",
            fg="text",
            insertbackground="text",
            highlightbackground="border",
            highlightcolor="accent",
            selectbackground="select",
            selectforeground="text",
        )
        self.find_entry.pack(side="left", padx=self.px(10), ipady=self.px(4))
        FlatButton(inner, self, "▲", lambda: self._find_step(-1), tooltip="ก่อนหน้า  (Shift+Enter)", padx=7, pady=2).pack(side="left")
        FlatButton(inner, self, "▼", lambda: self._find_step(1), tooltip="ถัดไป  (Enter)", padx=7, pady=2).pack(side="left")
        self.find_count = P(tk.Label(inner, font=self.ui_small, anchor="w"), bg="surface", fg="muted")
        self.find_count.pack(side="left", padx=self.px(10))
        FlatButton(inner, self, "✕", self.hide_find, tooltip="ปิด  (Esc)", padx=7, pady=2).pack(side="right")
        P(tk.Frame(self.findbar, height=1), bg="border").pack(side="bottom", fill="x")
        self.find_entry.bind("<Return>", lambda _e: self._find_step(1))
        self.find_entry.bind("<Shift-Return>", lambda _e: self._find_step(-1))
        self.find_entry.bind("<Escape>", lambda _e: self.hide_find())

        # ---- status bar (packed before main so it never gets squeezed out)
        self.statusbar = P(tk.Frame(root), bg="surface")
        self.statusbar.pack(side="bottom", fill="x")
        P(tk.Frame(self.statusbar, height=1), bg="border").pack(side="top", fill="x")
        sb = P(tk.Frame(self.statusbar), bg="surface")
        sb.pack(fill="x", padx=self.px(14), pady=self.px(5))
        self.mode_chip = P(tk.Label(sb, font=self.ui_small, padx=self.px(8), pady=self.px(1)), bg="accent_soft", fg="accent")
        self.mode_chip.pack(side="left")
        self.stats_label = P(tk.Label(sb, font=self.ui_small), bg="surface", fg="muted")
        self.stats_label.pack(side="left", padx=self.px(10))
        self.message_label = P(tk.Label(sb, font=self.ui_small), bg="surface", fg="accent")
        self.message_label.pack(side="left")
        FlatButton(sb, self, "+", lambda: self.zoom(1), tooltip="ขยาย  (Ctrl + +)", font=self.ui_bold, padx=7, pady=0).pack(side="right")
        self.zoom_label = P(tk.Label(sb, font=self.ui_small, width=5), bg="surface", fg="muted")
        self.zoom_label.pack(side="right")
        self.zoom_label.bind("<Button-1>", lambda _e: self.zoom(0))
        FlatButton(sb, self, "−", lambda: self.zoom(-1), tooltip="ย่อ  (Ctrl + −)", font=self.ui_bold, padx=7, pady=0).pack(side="right")
        self.enc_label = P(tk.Label(sb, font=self.ui_small), bg="surface", fg="muted")
        self.enc_label.pack(side="right", padx=self.px(12))
        self.pos_label = P(tk.Label(sb, font=self.ui_small), bg="surface", fg="muted")
        self.pos_label.pack(side="right")

        # ---- main area: outline sidebar + editor/preview panes
        main = P(tk.Frame(root), bg="bg")
        main.pack(fill="both", expand=True)

        # ---- activity bar: vertical strip of icons on the far left
        self.activity = P(tk.Frame(main, width=self.px(48)), bg="sidebar")
        self.activity.pack(side="left", fill="y")
        self.activity.pack_propagate(False)
        P(tk.Frame(main, width=1), bg="border").pack(side="left", fill="y")

        def activity_button(name: str, command, tip: str) -> FlatButton:
            button = FlatButton(
                self.activity, self, self.glyph(name), command, kind="activity", tooltip=tip,
                font=self.glyph_font, padx=0, pady=7, tooltip_side="right",
            )
            button.pack(fill="x", padx=self.px(5), pady=(self.px(5), 0))
            return button

        self.panel_buttons: dict[str, FlatButton] = {
            "files": activity_button("files", lambda: self.show_panel("files"), "ไฟล์ในเครื่อง  (Ctrl+Shift+X)"),
            "toc": activity_button("toc", lambda: self.show_panel("toc"), "สารบัญ  (Ctrl+Shift+O)"),
        }
        P(tk.Frame(self.activity, height=1), bg="border").pack(fill="x", padx=self.px(10), pady=(self.px(10), self.px(5)))
        activity_button("zoom_in", lambda: self.zoom(1), "เพิ่มขนาดตัวอักษร 1 pt  (Ctrl + +)")
        self.pt_label = P(tk.Label(self.activity, font=self.ui_small, cursor="hand2"), bg="sidebar", fg="muted")
        self.pt_label.pack(fill="x", pady=(self.px(3), 0))
        self.pt_label.bind("<Button-1>", lambda _e: self.zoom(0))
        Tooltip(self.pt_label, self, f"ขนาดตัวอักษร — คลิกเพื่อกลับเป็น {FONT_PT_DEFAULT} pt  (Ctrl+0)", "right")
        activity_button("zoom_out", lambda: self.zoom(-1), "ลดขนาดตัวอักษร 1 pt  (Ctrl + −)")

        self.sidebar = P(tk.Frame(main, width=self.px(self.sidebar_width)), bg="sidebar")
        self.sidebar.pack_propagate(False)
        # drag handle between the sidebar and the panes: a wider grab area with a 1px line
        self.sidebar_border = P(
            tk.Frame(main, width=self.px(6), cursor="sb_h_double_arrow"), bg="sidebar"
        )
        self.sidebar_border.pack_propagate(False)
        grip_line = P(tk.Frame(self.sidebar_border, width=1, cursor="sb_h_double_arrow"), bg="border")
        grip_line.pack(side="right", fill="y")
        for w in (self.sidebar_border, grip_line):
            w.bind("<Button-1>", self._sidebar_drag_start)
            w.bind("<B1-Motion>", self._sidebar_drag)
            w.bind("<ButtonRelease-1>", self._sidebar_drag_end)
            w.bind("<Double-Button-1>", self._sidebar_reset_width)

        # ---- sidebar panel: table of contents
        self.toc_panel = P(tk.Frame(self.sidebar), bg="sidebar")
        P(tk.Label(self.toc_panel, text="สารบัญ", font=self.ui_bold, anchor="w"), bg="sidebar", fg="muted").pack(
            fill="x", padx=self.px(18), pady=(self.px(16), self.px(8))
        )
        self.outline_empty = P(
            tk.Label(self.toc_panel, text="ไม่มีหัวข้อในเอกสารนี้", font=self.ui_small, anchor="w"), bg="sidebar", fg="muted"
        )
        self.outline_list = P(
            tk.Listbox(self.toc_panel, activestyle="none", bd=0, highlightthickness=0, font=self.ui_font, exportselection=False),
            bg="sidebar",
            fg="text",
            selectbackground="accent_soft",
            selectforeground="accent",
        )
        self.outline_list.pack(fill="both", expand=True, padx=(self.px(16), self.px(6)), pady=(0, self.px(10)))
        self.outline_list.bind("<<ListboxSelect>>", self._on_outline_select)

        # ---- sidebar panel: file explorer
        self.files_panel = P(tk.Frame(self.sidebar), bg="sidebar")
        head = P(tk.Frame(self.files_panel), bg="sidebar")
        head.pack(fill="x", padx=(self.px(18), self.px(8)), pady=(self.px(12), 0))
        P(tk.Label(head, text="ไฟล์", font=self.ui_bold, anchor="w"), bg="sidebar", fg="muted").pack(side="left")
        for name, command, tip in (
            ("refresh", self._explorer_refresh, "รีเฟรช"),
            ("folder_open", self._explorer_choose, "เลือกโฟลเดอร์…"),
            ("up", self._explorer_up, "ขึ้นไปโฟลเดอร์ก่อนหน้า"),
        ):
            FlatButton(head, self, self.glyph(name), command, tooltip=tip, font=self.glyph_small, padx=6, pady=4).pack(side="right")
        self.explorer_label = P(tk.Label(self.files_panel, font=self.ui_small, anchor="w"), bg="sidebar", fg="muted")
        self.explorer_label.pack(fill="x", padx=self.px(18), pady=(self.px(2), self.px(8)))
        # pinned folders, shown only when there are any
        self.pin_box = P(tk.Frame(self.files_panel), bg="sidebar")
        P(tk.Label(self.pin_box, text="ปักหมุด", font=self.ui_small, anchor="w"), bg="sidebar", fg="muted").pack(
            fill="x", padx=self.px(16)
        )
        self.pin_list = ttk.Treeview(self.pin_box, style="Explorer.Treeview", show="tree", selectmode="browse", height=1)
        self.pin_list.pack(fill="x", padx=(self.px(8), self.px(6)))
        P(tk.Frame(self.pin_box, height=1), bg="border").pack(fill="x", padx=self.px(12), pady=self.px(6))
        self.pin_list.bind("<ButtonRelease-1>", self._pin_on_click)
        self.pin_list.bind("<Return>", self._pin_on_return)
        self.tree_box = P(tk.Frame(self.files_panel), bg="sidebar")
        self.tree_box.pack(fill="both", expand=True, padx=(self.px(8), 0), pady=(0, self.px(10)))
        self.explorer = ttk.Treeview(self.tree_box, style="Explorer.Treeview", show="tree", selectmode="browse")
        explorer_scroll = ttk.Scrollbar(self.tree_box, style="Side.Vertical.TScrollbar", command=self.explorer.yview)
        self.explorer.configure(yscrollcommand=explorer_scroll.set)
        explorer_scroll.pack(side="right", fill="y")
        self.explorer.pack(side="left", fill="both", expand=True)
        self.explorer.bind("<<TreeviewOpen>>", self._explorer_on_open)
        self.explorer.bind("<<TreeviewSelect>>", self._explorer_on_select)
        self.explorer.bind("<ButtonRelease-1>", self._explorer_on_click)
        self.explorer.bind("<Return>", self._explorer_on_return)
        for tree in (self.explorer, self.pin_list):
            tree.bind("<Button-3>", self._explorer_context_menu)
            if IS_MAC:  # right button is 2 in Tk 8.6, 3 in Tk 9; Ctrl+click counts as a right click too
                tree.bind("<Button-2>", self._explorer_context_menu)
                tree.bind("<Control-Button-1>", self._explorer_context_menu)
        self._explorer_set_root(self._explorer_start_dir())
        (self.files_panel if self.sidebar_panel == "files" else self.toc_panel).pack(fill="both", expand=True)

        self.paned = P(
            tk.PanedWindow(main, orient="horizontal", bd=0, sashwidth=self.px(6), sashrelief="flat", opaqueresize=True),
            bg="border",
        )
        if self.sidebar_visible:
            self.sidebar.pack(side="left", fill="y")
            self.sidebar_border.pack(side="left", fill="y")
        self.paned.pack(side="left", fill="both", expand=True)

        text_roles = dict(
            bg="surface",
            fg="text",
            insertbackground="text",
            selectbackground="select",
            selectforeground="text",
            inactiveselectbackground="select",
        )
        self.editor_frame = P(tk.Frame(self.paned), bg="surface")
        self.editor = P(
            tk.Text(
                self.editor_frame,
                wrap="word",
                undo=True,
                maxundo=-1,
                bd=0,
                relief="flat",
                highlightthickness=0,
                padx=self.px(26),
                pady=self.px(20),
                width=1,
                height=1,
                font=self.fonts.get(EDIT_SIZE),
                spacing2=self.px(2),
                insertwidth=self.px(2),
            ),
            **text_roles,
        )
        editor_scroll = ttk.Scrollbar(self.editor_frame, style="App.Vertical.TScrollbar", command=self.editor.yview)
        self.editor.configure(yscrollcommand=editor_scroll.set)
        editor_scroll.pack(side="right", fill="y")
        self.editor.pack(side="left", fill="both", expand=True)

        self.preview_frame = P(tk.Frame(self.paned), bg="surface")
        self.preview = P(
            tk.Text(
                self.preview_frame,
                wrap="word",
                bd=0,
                relief="flat",
                highlightthickness=0,
                padx=self.px(40),
                pady=self.px(30),
                width=1,
                height=1,
                cursor="arrow",
                font=self.fonts.get(BODY_SIZE),
                spacing2=self.px(3),
            ),
            **text_roles,
        )
        preview_scroll = ttk.Scrollbar(self.preview_frame, style="App.Vertical.TScrollbar", command=self.preview.yview)
        self.preview.configure(yscrollcommand=preview_scroll.set)
        preview_scroll.pack(side="right", fill="y")
        self.preview.pack(side="left", fill="both", expand=True)

        self.renderer = MarkdownRenderer(self.preview, self.fonts, self.theme, self._open_link)
        self.highlighter = MarkdownHighlighter(self.editor, self.fonts)

        # ---- text widget behaviour
        self.editor.bind("<<Modified>>", self._on_editor_modified)
        self.editor.bind("<KeyRelease>", lambda _e: self._update_position(), add="+")
        self.editor.bind("<ButtonRelease-1>", lambda _e: self._update_position(), add="+")
        self.editor.bind("<Return>", self._editor_return)
        self.editor.bind("<Tab>", self._editor_tab)
        modifiers = ("Control", "Command") if IS_MAC else ("Control",)
        for mod in modifiers:
            self.editor.bind(f"<{mod}-b>", lambda _e: self._wrap_selection("**"))
            self.editor.bind(f"<{mod}-i>", lambda _e: self._wrap_selection("*"))
        self.preview.bind("<Button-1>", lambda _e: self.preview.focus_set(), add="+")
        self.preview.bind("<Configure>", self._on_preview_configure)
        for text in (self.editor, self.preview):
            for mod in modifiers:
                text.bind(f"<{mod}-a>", lambda e: self._select_all(e.widget))
            text.bind("<FocusIn>", lambda e: setattr(self, "_last_text", e.widget), add="+")

    def _bind_keys(self) -> None:
        def bind(sequences: tuple[str, ...], handler) -> None:
            def wrapped(event: tk.Event) -> str:
                handler(event)
                return "break"

            if IS_MAC:  # Cmd is the usual modifier; Ctrl keeps working too
                sequences += tuple(s.replace("Control", "Command") for s in sequences if "Control" in s)
            for widget in (self.root, self.editor, self.preview):
                for seq in sequences:
                    widget.bind(seq, wrapped)

        def shift(event: tk.Event) -> bool:
            return bool(event.state & 0x0001)

        bind(("<Control-o>", "<Control-O>"), lambda e: self.toggle_sidebar() if shift(e) else self.open_dialog())
        bind(("<Control-n>", "<Control-N>"), lambda e: self.new_file())
        bind(("<Control-Shift-X>", "<Control-Shift-x>"), lambda e: self.show_panel("files"))
        bind(("<Control-s>", "<Control-S>"), lambda e: self.save_as() if shift(e) else self.save())
        bind(
            ("<Control-e>", "<Control-E>"),
            lambda e: self.set_mode("split" if shift(e) else ("read" if self.mode != "read" else "edit")),
        )
        bind(("<Control-f>", "<Control-F>"), lambda e: self.toggle_find())
        bind(("<F3>",), lambda e: self._find_step(1))
        bind(("<Shift-F3>",), lambda e: self._find_step(-1))
        bind(("<F5>",), lambda e: self.reload())
        bind(("<Control-plus>", "<Control-equal>", "<Control-KP_Add>"), lambda e: self.zoom(1))
        bind(("<Control-minus>", "<Control-KP_Subtract>"), lambda e: self.zoom(-1))
        bind(("<Control-0>", "<Control-KP_0>"), lambda e: self.zoom(0))
        bind(("<Control-MouseWheel>",), lambda e: self.zoom(1 if e.delta > 0 else -1))
        self.root.bind("<Escape>", lambda _e: self.hide_find())
        self.root.bind("<FocusIn>", self._check_disk_changes)

    # ---- theme ------------------------------------------------------------

    def apply_theme(self) -> None:
        self.theme = THEMES[self.theme_name]
        for widget, roles in self._painted:
            widget.configure(**{option: self.theme[role] for option, role in roles.items()})
        for button in self.buttons:
            button.paint()
        self._style_ttk()
        for text in (self.editor, self.preview):
            text.tag_configure("find", background=self.theme["find"])
            text.tag_configure("find_current", background=self.theme["find_current"])
        self.highlighter.configure(self.theme)
        self.highlighter.highlight()
        self.renderer.theme = self.theme
        if self.mode != "edit":
            self.render_preview()
        self._color_outline()
        self._update_chrome()
        self._set_titlebar_dark(self.theme_name == "dark")

    def toggle_theme(self) -> None:
        self.theme_name = "dark" if self.theme_name == "light" else "light"
        self.apply_theme()
        self._save_settings()

    def _set_titlebar_dark(self, dark: bool) -> None:
        if sys.platform != "win32":
            return
        try:
            self.root.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
            value = ctypes.c_int(1 if dark else 0)
            for attribute in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (new, old)
                if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value)) == 0:
                    break
        except Exception:
            pass

    # ---- modes & rendering -----------------------------------------------

    def set_mode(self, mode: str) -> None:
        if mode != "read" and not self.has_doc:
            self._start_new_doc()
        self.mode = mode
        for pane in self.paned.panes():
            self.paned.forget(pane)
        if mode in ("edit", "split"):
            self.paned.add(self.editor_frame, stretch="always", minsize=self.px(260))
        if mode in ("read", "split"):
            self.paned.add(self.preview_frame, stretch="always", minsize=self.px(260))
        if mode == "split":
            self.root.after_idle(self._center_sash)
        if mode == "read":
            self.render_preview()
            self.preview.focus_set()
        else:
            if mode == "split":
                self.render_preview()
            self.editor.focus_set()
            self.editor.see("insert")
        self._update_chrome()
        if self._find_visible:
            self._find_refresh(jump=False)

    def _center_sash(self) -> None:
        width = self.paned.winfo_width()
        if len(self.paned.panes()) == 2 and width > 1:
            self.paned.sash_place(0, width // 2, 0)

    def render_preview(self) -> None:
        y = self.preview.yview()[0]
        source = self.source() if self.has_doc else self._welcome_markdown()
        self.preview.configure(state="normal")
        self.renderer.render(source, self.file_path.parent if self.file_path else None)
        self.preview.configure(state="disabled")
        self.preview.yview_moveto(y)
        if self._find_visible:
            self._find_refresh(jump=False)

    def _on_preview_configure(self, _event: tk.Event | None = None) -> None:
        width = self.preview.winfo_width()
        column = round(780 * self.fonts.unit)
        pad = max(self.px(28), (width - column) // 2)
        if int(float(str(self.preview.cget("padx")))) != pad:
            self.preview.configure(padx=pad)
        self.renderer.update_widths()

    def _welcome_markdown(self) -> str:
        head = [
            "# ยินดีต้อนรับสู่ Markdown Reader",
            "",
            "อ่านและแก้ไขไฟล์ Markdown ได้อย่างสบายตา — กด **Ctrl+O** เพื่อเปิดไฟล์ "
            "หรือ **Ctrl+N** เพื่อเริ่มเอกสารใหม่",
            "",
        ]
        recent = [p for p in self.recent if Path(p).is_file()][:8]
        files: list[str] = []  # kept apart: paths must not go through shortcut_text
        if recent:
            files += ["## ไฟล์ล่าสุด", ""]
            files += [f"- [{Path(p).name}](<{p}>)  `{shorten_middle(str(Path(p).parent), 60)}`" for p in recent]
            files += ["", ""]
        register = "ดูวิธีตั้งค่าบน Mac" if IS_MAC else "คลิกที่นี่เพื่อลงทะเบียนกับ Windows"
        lines = [
            "## คีย์ลัด",
            "",
            "| คีย์ลัด | การทำงาน |",
            "|---|---|",
            "| `Ctrl+O` | เปิดไฟล์ |",
            "| `Ctrl+N` | เอกสารใหม่ |",
            "| `Ctrl+S`  ·  `Ctrl+Shift+S` | บันทึก  ·  บันทึกเป็น |",
            "| `Ctrl+E` | สลับโหมดอ่าน / แก้ไข |",
            "| `Ctrl+Shift+E` | แก้ไขพร้อมดูตัวอย่าง (แยกจอ) |",
            "| `Ctrl+F`  ·  `F3` | ค้นหา  ·  ผลถัดไป |",
            "| `Ctrl+B`  ·  `Ctrl+I` | ตัวหนา  ·  ตัวเอียง (ขณะแก้ไข) |",
            f"| `Ctrl +` `−` `0` | เพิ่ม · ลดขนาดตัวอักษรทีละ 1 pt  ·  กลับเป็น {FONT_PT_DEFAULT} pt |",
            "| `Ctrl+Shift+X` | แสดง / ซ่อนแผงไฟล์ในเครื่อง |",
            "| `Ctrl+Shift+O` | แสดง / ซ่อนสารบัญ |",
            "| `F5` | โหลดไฟล์ใหม่จากดิสก์ |",
            "",
            "> [!TIP]",
            "> ต้องการดับเบิลคลิกไฟล์ `.md` แล้วเปิดด้วยแอปนี้? "
            f"[{register}](app:register)",
        ]
        return shortcut_text("\n".join(head)) + "\n" + "\n".join(files) + shortcut_text("\n".join(lines))

    def _update_chrome(self) -> None:
        dirty = "●  " if self.dirty else ""
        self.name_label.configure(text=dirty + self.doc_name)
        if self.file_path:
            where = shorten_middle(str(self.file_path.parent), 90)
        elif self.has_doc:
            where = "ยังไม่ได้บันทึก"
        else:
            where = "เปิดไฟล์ Markdown เพื่อเริ่มอ่าน"
        self.path_label.configure(text=where)
        self.root.title(f"{dirty}{self.doc_name} — {APP_NAME}" if self.has_doc else APP_NAME)
        for key, button in self.mode_buttons.items():
            button.set_selected(key == self.mode)
        self.btn_save.set_enabled(self.has_doc)
        self.mode_chip.configure(text={"read": "โหมดอ่าน", "edit": "โหมดแก้ไข", "split": "แก้ไข + ตัวอย่าง"}[self.mode])
        self._update_stats()
        self._update_position()
        self.enc_label.configure(text=ENCODING_NAMES.get(self.encoding, self.encoding.upper()) if self.has_doc else "")
        self.zoom_label.configure(text=f"{self.font_pt} pt")
        self.pt_label.configure(text=f"{self.font_pt} pt")
        self._update_panel_buttons()

    def _update_stats(self) -> None:
        if not self.has_doc:
            self.stats_label.configure(text="")
            return
        text = self.source()
        lines = text.count("\n") + 1 if text else 0
        self.stats_label.configure(text=f"{lines:,} บรรทัด  ·  {len(text):,} ตัวอักษร")

    def _update_position(self) -> None:
        if self.mode == "read" or not self.has_doc:
            self.pos_label.configure(text="")
            return
        line, col = self.editor.index("insert").split(".")
        self.pos_label.configure(text=f"บรรทัด {line}, คอลัมน์ {int(col) + 1}")

    def _flash(self, message: str, color: str = "accent") -> None:
        self.message_label.configure(text=f"·  {message}", fg=self.theme[color])
        if self._flash_job:
            self.root.after_cancel(self._flash_job)
        self._flash_job = self.root.after(3500, lambda: self.message_label.configure(text=""))

    # ---- outline ----------------------------------------------------------

    def refresh_outline(self) -> None:
        self.outline = extract_headings(self.source()) if self.has_doc else []
        lb = self.outline_list
        lb.delete(0, "end")
        top = min((level for level, _, _ in self.outline), default=1)
        for level, text, _ in self.outline:
            lb.insert("end", "     " * (level - top) + (text or "(ไม่มีชื่อ)"))
        if self.outline or not self.has_doc:
            self.outline_empty.pack_forget()
        else:
            self.outline_empty.pack(fill="x", padx=self.px(18), before=lb)
        self._color_outline()

    def _color_outline(self) -> None:
        top = min((level for level, _, _ in self.outline), default=1)
        for i, (level, _, _) in enumerate(self.outline):
            self.outline_list.itemconfigure(i, fg=self.theme["heading" if level == top else "text" if level == top + 1 else "muted"])

    def _on_outline_select(self, _event: tk.Event) -> None:
        selection = self.outline_list.curselection()
        if not selection:
            return
        _, _, line = self.outline[selection[0]]
        if self.mode != "edit":
            mark = self.renderer.mark_for_line(line)
            if mark:
                self.preview.yview(mark)
        if self.mode != "read":
            self.editor.mark_set("insert", f"{line + 1}.0")
            self.editor.yview(f"{line + 1}.0")
            self._update_position()

    def toggle_sidebar(self) -> None:
        self.show_panel("toc")

    def show_panel(self, name: str) -> None:
        """Icon-bar click: switch the sidebar to a panel, or hide it if that panel is already showing."""
        if self.sidebar_visible and self.sidebar_panel == name:
            self.sidebar_visible = False
            self.sidebar.pack_forget()
            self.sidebar_border.pack_forget()
        else:
            if self.sidebar_panel != name:
                self.sidebar_panel = name
                self.toc_panel.pack_forget()
                self.files_panel.pack_forget()
                (self.files_panel if name == "files" else self.toc_panel).pack(fill="both", expand=True)
            if not self.sidebar_visible:
                self.sidebar_visible = True
                self.sidebar.pack(side="left", fill="y", before=self.paned)
                self.sidebar_border.pack(side="left", fill="y", before=self.paned)
            if name == "files":
                self.explorer.focus_set()
        self._update_panel_buttons()
        self._save_settings()

    def _update_panel_buttons(self) -> None:
        for key, button in self.panel_buttons.items():
            button.set_selected(self.sidebar_visible and key == self.sidebar_panel)

    # ---- file explorer ----------------------------------------------------

    def _explorer_start_dir(self) -> Path:
        candidates = [self.settings.get("explorer_root")]
        candidates += [str(Path(p).parent) for p in self.recent]
        for candidate in candidates:
            if isinstance(candidate, str) and candidate and Path(candidate).is_dir():
                return Path(candidate)
        return Path.home()

    def _explorer_set_root(self, folder: Path) -> None:
        self.explorer_root = folder
        self.explorer_label.configure(text=shorten_middle(str(folder), 42))
        self._pins_update()
        self.explorer.delete(*self.explorer.get_children())
        self._explorer_paths.clear()
        self._explorer_items.clear()
        self._explorer_fill("", folder)

    def _explorer_fill(self, parent: str, folder: Path) -> None:
        """List one folder level: sub-folders first, then files the app can open."""
        try:
            entries = list(os.scandir(folder))
        except OSError:
            return
        dirs, files = [], []
        for entry in entries:
            if entry.name.startswith((".", "$", "__pycache__")):
                continue
            try:
                if entry.is_dir():
                    dirs.append(entry)
                elif os.path.splitext(entry.name)[1].lower() in OPENABLE:
                    files.append(entry)
            except OSError:
                continue
        for entry in sorted(dirs, key=lambda e: e.name.lower()):
            iid = self.explorer.insert(parent, "end", text="  " + entry.name, tags=("dir",))
            self.explorer.insert(iid, "end", text="", tags=("placeholder",))  # gives it an expand arrow
            self._explorer_paths[iid] = Path(entry.path)
            self._explorer_items[os.path.normcase(entry.path)] = iid
        for entry in sorted(files, key=lambda e: e.name.lower()):
            iid = self.explorer.insert(parent, "end", text="  " + entry.name, tags=("file",))
            self._explorer_paths[iid] = Path(entry.path)
            self._explorer_items[os.path.normcase(entry.path)] = iid

    # pinned folders (like Quick access in Windows Explorer)

    def _is_pinned(self, folder: Path) -> bool:
        return os.path.normcase(str(folder)) in map(os.path.normcase, self.pinned)

    def _pins_update(self) -> None:
        """Show the pinned folders above the tree, or hide the list when there are none."""
        self.pin_list.delete(*self.pin_list.get_children())
        self._pin_paths.clear()
        if not self.pinned:
            self.pin_box.pack_forget()
            return
        paths = [Path(p) for p in self.pinned]
        names = [p.name or str(p) for p in paths]
        for path, name in zip(paths, names):
            label = f"{name}  ({path.parent.name or path.parent})" if names.count(name) > 1 else name
            tags = ("current",) if path == self.explorer_root else ("pin",)
            self._pin_paths[self.pin_list.insert("", "end", text="★  " + label, tags=tags)] = path
        self.pin_list.configure(height=min(len(paths), MAX_PIN_ROWS))
        self.pin_box.pack(fill="x", before=self.tree_box)

    def _set_pinned(self, folder: Path, pinned: bool) -> None:
        key = os.path.normcase(str(folder))
        self.pinned = [p for p in self.pinned if os.path.normcase(p) != key]
        if pinned:
            self.pinned.append(str(folder))
        self._pins_update()
        self._save_settings()
        self._flash(f"ปักหมุด {folder.name} แล้ว" if pinned else f"เลิกปักหมุด {folder.name} แล้ว")

    def _explorer_go(self, folder: Path) -> None:
        """Show this folder in the tree."""
        if not folder.is_dir():
            self._flash(f"ไม่พบโฟลเดอร์: {folder.name}", "danger")
            return
        self._explorer_set_root(folder)
        self._explorer_reveal()
        self._save_settings()

    def _pin_on_click(self, event: tk.Event) -> None:
        if IS_MAC and event.state & 0x0004:  # end of a Ctrl+click, which opened the menu
            return
        path = self._pin_paths.get(self.pin_list.identify_row(event.y))
        if path:
            self._explorer_go(path)

    def _pin_on_return(self, _event: tk.Event) -> None:
        path = self._pin_paths.get(self.pin_list.focus())
        if path:
            self._explorer_go(path)

    def _explorer_context_menu(self, event: tk.Event) -> str:
        tree = event.widget
        iid = tree.identify_row(event.y)
        if tree is self.pin_list:
            path = self._pin_paths.get(iid)
        else:
            path = self._explorer_paths.get(iid) if "dir" in tree.item(iid, "tags") else None
        if path is None:
            return "break"
        tree.selection_set(iid)
        pinned = self._is_pinned(path)
        menu = tk.Menu(self.root, tearoff=False)
        menu.add_command(label="ไปที่โฟลเดอร์นี้", command=lambda: self._explorer_go(path))
        menu.add_command(
            label="เลิกปักหมุด" if pinned else "ปักหมุดไว้ด้านบน",
            command=lambda: self._set_pinned(path, not pinned),
        )
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()
        return "break"

    def _explorer_expand(self, iid: str) -> None:
        children = self.explorer.get_children(iid)
        if len(children) == 1 and "placeholder" in self.explorer.item(children[0], "tags"):
            self.explorer.delete(children[0])
            self._explorer_fill(iid, self._explorer_paths[iid])
        self.explorer.item(iid, open=True)

    def _explorer_on_open(self, _event: tk.Event) -> None:
        iid = self.explorer.focus()
        if iid in self._explorer_paths:
            self._explorer_expand(iid)

    def _explorer_on_click(self, event: tk.Event) -> None:
        # a click anywhere on a folder row (not just its arrow) opens / closes it
        if IS_MAC and event.state & 0x0004:  # end of a Ctrl+click, which opened the menu
            return
        iid = self.explorer.identify_row(event.y)
        if not iid or "dir" not in self.explorer.item(iid, "tags"):
            return
        if "indicator" in self.explorer.identify_element(event.x, event.y):
            return
        if self.explorer.item(iid, "open"):
            self.explorer.item(iid, open=False)
        else:
            self._explorer_expand(iid)

    def _explorer_on_return(self, _event: tk.Event) -> None:
        iid = self.explorer.focus()
        if iid and "dir" in self.explorer.item(iid, "tags"):
            if self.explorer.item(iid, "open"):
                self.explorer.item(iid, open=False)
            else:
                self._explorer_expand(iid)

    def _explorer_on_select(self, _event: tk.Event) -> None:
        if self._explorer_syncing:
            return
        selection = self.explorer.selection()
        if not selection or "file" not in self.explorer.item(selection[0], "tags"):
            return
        path = self._explorer_paths[selection[0]]
        if self.file_path and os.path.normcase(str(path)) == os.path.normcase(str(self.file_path)):
            return
        if not self.load_file(path):
            self._explorer_reveal()  # cancelled or failed: point back at the open file

    def _explorer_reveal(self, follow: bool = False) -> None:
        """Select the open file in the tree, expanding folders down to it.

        If the file is outside the shown folder, ``follow`` switches to the file's folder;
        otherwise the tree stays where the user put it.
        """
        self._explorer_syncing = True
        try:
            if self.explorer.selection():
                self.explorer.selection_remove(*self.explorer.selection())
            if not self.file_path or self.explorer_root is None:
                return
            try:
                rel = self.file_path.relative_to(self.explorer_root)
            except ValueError:
                if not follow:
                    return
                self._explorer_set_root(self.file_path.parent)
                rel = Path(self.file_path.name)
            folder, parent = self.explorer_root, ""
            for part in rel.parts[:-1]:
                folder = folder / part
                parent = self._explorer_items.get(os.path.normcase(str(folder)), "")
                if not parent:
                    return
                self._explorer_expand(parent)
            iid = self._explorer_items.get(os.path.normcase(str(self.file_path)))
            if iid:
                self.explorer.selection_set(iid)
                self.explorer.focus(iid)
                self.explorer.see(iid)
        finally:
            self.explorer.update_idletasks()
            self._explorer_syncing = False

    def _explorer_choose(self) -> None:
        folder = filedialog.askdirectory(parent=self.root, title="เลือกโฟลเดอร์", initialdir=str(self.explorer_root or Path.home()))
        if folder:
            self._explorer_set_root(Path(folder))
            self._explorer_reveal()
            self._save_settings()

    def _explorer_up(self) -> None:
        if self.explorer_root and self.explorer_root.parent != self.explorer_root:
            self._explorer_set_root(self.explorer_root.parent)
            self._explorer_reveal()
            self._save_settings()

    def _explorer_refresh(self) -> None:
        if self.explorer_root is None:
            return
        open_dirs = [self._explorer_paths[i] for i in self._explorer_paths if self.explorer.item(i, "open")]
        self._explorer_set_root(self.explorer_root)
        for folder in sorted(open_dirs, key=lambda p: len(p.parts)):
            iid = self._explorer_items.get(os.path.normcase(str(folder)))
            if iid:
                self._explorer_expand(iid)
        self._explorer_reveal()

    def _sidebar_drag_start(self, event: tk.Event) -> None:
        self._sidebar_drag_x = self.sidebar.winfo_rootx()

    def _sidebar_drag(self, event: tk.Event) -> None:
        if self._sidebar_drag_x is None:
            return
        width = (event.x_root - self._sidebar_drag_x) / self.dpi
        # keep room for the document panes
        avail = (self.root.winfo_width() - self.px(300)) / self.dpi
        width = min(max(width, SIDEBAR_MIN), SIDEBAR_MAX, max(avail, SIDEBAR_MIN))
        self.sidebar_width = width
        self.sidebar.configure(width=self.px(width))

    def _sidebar_drag_end(self, _event: tk.Event) -> None:
        if self._sidebar_drag_x is not None:
            self._sidebar_drag_x = None
            self._save_settings()

    def _sidebar_reset_width(self, _event: tk.Event) -> None:
        self.sidebar_width = SIDEBAR_DEFAULT
        self.sidebar.configure(width=self.px(SIDEBAR_DEFAULT))
        self._save_settings()

    # ---- editor -----------------------------------------------------------

    def _on_editor_modified(self, _event: tk.Event) -> None:
        if not self.editor.edit_modified():
            return
        self.editor.edit_modified(False)
        if not self.has_doc:
            return
        if not self.dirty:
            self.dirty = True
            self._update_chrome()
        self._debounce("highlight", 150, self.highlighter.highlight)
        self._debounce("sync", 350, self._after_edit)

    def _after_edit(self) -> None:
        self.refresh_outline()
        self._update_stats()
        if self.mode == "split":
            self.render_preview()

    def _set_editor_text(self, text: str) -> None:
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", text)
        self.editor.edit_reset()
        self.editor.edit_modified(False)
        self.editor.mark_set("insert", "1.0")
        self.editor.yview_moveto(0)

    def _editor_return(self, _event: tk.Event) -> str | None:
        t = self.editor
        if t.tag_ranges("sel"):
            return None
        line = t.get("insert linestart", "insert")
        item = LIST_RE.match(line)
        if not item:
            indent = re.match(r"^[ \t]*", line).group(0)
            if indent and line.strip():
                t.insert("insert", "\n" + indent)
                t.see("insert")
                return "break"
            return None
        indent, marker, body = item.groups()
        if body.strip() in ("", "[ ]", "[x]", "[X]"):  # empty item ends the list
            t.delete("insert linestart", "insert")
            return "break"
        if marker[0].isdigit():
            marker = f"{int(marker[:-1]) + 1}{marker[-1]}"
        prefix = f"{indent}{marker} "
        if re.match(r"^\[[ xX]\]\s", body):
            prefix += "[ ] "
        t.insert("insert", "\n" + prefix)
        t.see("insert")
        return "break"

    def _editor_tab(self, _event: tk.Event) -> str:
        self.editor.insert("insert", "    ")
        return "break"

    def _wrap_selection(self, marker: str) -> str:
        t = self.editor
        if t.tag_ranges("sel"):
            start, end = t.index("sel.first"), t.index("sel.last")
            text = t.get(start, end)
            t.delete(start, end)
            t.insert(start, f"{marker}{text}{marker}")
            t.tag_add("sel", start, f"{start}+{len(text) + 2 * len(marker)}c")
        else:
            t.insert("insert", marker * 2)
            t.mark_set("insert", f"insert-{len(marker)}c")
        return "break"

    @staticmethod
    def _select_all(widget: tk.Text) -> str:
        widget.tag_add("sel", "1.0", "end-1c")
        return "break"

    # ---- files ------------------------------------------------------------

    def _confirm_unsaved(self) -> bool:
        if not (self.has_doc and self.dirty):
            return True
        answer = messagebox.askyesnocancel(
            "บันทึกการแก้ไข?",
            f"ต้องการบันทึกการแก้ไขใน “{self.doc_name}” ก่อนหรือไม่?",
            parent=self.root,
            icon="warning",
        )
        if answer is None:
            return False
        return self.save() if answer else True

    def _initial_dir(self) -> str | None:
        if self.file_path:
            return str(self.file_path.parent)
        for path in self.recent:
            if Path(path).parent.is_dir():
                return str(Path(path).parent)
        return None

    def open_dialog(self) -> None:
        if not self._confirm_unsaved():
            return
        selected = filedialog.askopenfilename(
            parent=self.root,
            title="เปิดไฟล์ Markdown",
            initialdir=self._initial_dir(),
            filetypes=[("Markdown", "*.md *.markdown *.mdown *.mkd"), ("ไฟล์ข้อความ", "*.txt"), ("ทุกไฟล์", "*.*")],
        )
        if selected:
            self.load_file(Path(selected), confirm=False)

    def load_file(self, path: Path, confirm: bool = True) -> bool:
        if confirm and not self._confirm_unsaved():
            return False
        path = Path(path)
        try:
            raw = path.read_bytes()
        except OSError as error:
            messagebox.showerror("เปิดไฟล์ไม่สำเร็จ", f"{path}\n\n{error}", parent=self.root)
            self._forget_recent(path)
            return False
        text, encoding = decode_bytes(raw)
        self.newline = "\r\n" if "\r\n" in text else "\n"
        text = text.replace("\r\n", "\n").replace("\r", "\n")

        self.has_doc = True
        self._set_editor_text(text)
        self.file_path = path.resolve()
        self.dirty = False
        self.encoding = encoding
        self.mtime = self._stat(self.file_path)
        self._remember(self.file_path)

        self.highlighter.highlight()
        self.refresh_outline()
        if self.mode != "edit":
            self.render_preview()
            self.preview.yview_moveto(0)
        self._update_chrome()
        self._explorer_reveal(follow=True)
        self._flash(f"เปิด {path.name} แล้ว")
        return True

    def _open_from_finder(self, *paths: str) -> None:
        """macOS passes files opened from Finder as an event instead of argv."""
        if paths:
            self.root.after_idle(lambda: self.load_file(Path(paths[0])))

    def reload(self, force: bool = False) -> None:
        if not self.file_path:
            return
        if not force and self.dirty and not messagebox.askyesno(
            "โหลดใหม่?", "ทิ้งการแก้ไขที่ยังไม่บันทึก แล้วโหลดไฟล์จากดิสก์ใหม่หรือไม่?", parent=self.root
        ):
            return
        preview_y, editor_y = self.preview.yview()[0], self.editor.yview()[0]
        cursor = self.editor.index("insert")
        if self.load_file(self.file_path, confirm=False):
            self.preview.yview_moveto(preview_y)
            self.editor.yview_moveto(editor_y)
            self.editor.mark_set("insert", cursor)
            self._flash("โหลดไฟล์ใหม่แล้ว")

    def new_file(self) -> None:
        if not self._confirm_unsaved():
            return
        self._start_new_doc()
        self.set_mode("edit" if self.mode == "read" else self.mode)

    def _start_new_doc(self) -> None:
        self.has_doc = True
        self._set_editor_text("")
        self.file_path = None
        self.dirty = False
        self.encoding = "utf-8"
        self.newline = "\n"
        self.mtime = None
        self.highlighter.highlight()
        self.refresh_outline()
        self._update_chrome()

    def save(self) -> bool:
        if not self.has_doc:
            return False
        if self.file_path is None:
            return self.save_as()
        return self._write(self.file_path)

    def save_as(self) -> bool:
        if not self.has_doc:
            return False
        selected = filedialog.asksaveasfilename(
            parent=self.root,
            title="บันทึกเป็น",
            initialdir=self._initial_dir(),
            initialfile=self.file_path.name if self.file_path else "ไม่มีชื่อ.md",
            defaultextension=".md",
            filetypes=[("Markdown", "*.md"), ("ไฟล์ข้อความ", "*.txt"), ("ทุกไฟล์", "*.*")],
        )
        if not selected:
            return False
        path = Path(selected).resolve()
        if not self._write(path):
            return False
        self.file_path = path
        self.mtime = self._stat(path)
        self._remember(path)
        self._update_chrome()
        self._explorer_refresh()
        if self.mode != "edit":
            self.render_preview()
        return True

    def _write(self, path: Path) -> bool:
        text = self.source()
        if self.newline != "\n":
            text = text.replace("\n", self.newline)
        try:
            try:
                path.write_text(text, encoding=self.encoding, newline="")
            except UnicodeEncodeError:
                # e.g. emoji in a TIS-620 file: fall back to UTF-8 rather than lose text
                self.encoding = "utf-8"
                path.write_text(text, encoding="utf-8", newline="")
                messagebox.showinfo(
                    "เปลี่ยนการเข้ารหัส",
                    "ไฟล์มีอักขระที่การเข้ารหัสเดิมไม่รองรับ จึงบันทึกเป็น UTF-8 แทน",
                    parent=self.root,
                )
        except OSError as error:
            messagebox.showerror("บันทึกไฟล์ไม่สำเร็จ", f"{path}\n\n{error}", parent=self.root)
            return False
        self.dirty = False
        if path == self.file_path:
            self.mtime = self._stat(path)
        self._update_chrome()
        self._flash(f"บันทึก {path.name} แล้ว  ✓", "success")
        return True

    @staticmethod
    def _stat(path: Path) -> int | None:
        try:
            return path.stat().st_mtime_ns
        except OSError:
            return None

    def _check_disk_changes(self, _event: tk.Event | None = None) -> None:
        if self.file_path is None or self._checking_disk:
            return
        mtime = self._stat(self.file_path)
        if mtime is None or mtime == self.mtime:
            return
        self.mtime = mtime
        if not self.dirty:
            self.reload(force=True)
            self._flash("ไฟล์ถูกแก้ไขจากภายนอก — โหลดใหม่แล้ว", "warning")
            return
        self._checking_disk = True
        try:
            if messagebox.askyesno(
                "ไฟล์ถูกแก้ไขจากภายนอก",
                f"“{self.doc_name}” ถูกเปลี่ยนโดยโปรแกรมอื่น\n"
                "ต้องการโหลดใหม่และทิ้งการแก้ไขของคุณหรือไม่?",
                parent=self.root,
            ):
                self.reload(force=True)
        finally:
            self._checking_disk = False

    def _remember(self, path: Path) -> None:
        key = str(path)
        self.recent = [key] + [p for p in self.recent if os.path.normcase(p) != os.path.normcase(key)]
        del self.recent[MAX_RECENT:]
        self._save_settings()

    def _forget_recent(self, path: Path) -> None:
        key = os.path.normcase(str(path.resolve()))
        self.recent = [p for p in self.recent if os.path.normcase(p) != key]
        self._save_settings()

    # ---- links & menu -----------------------------------------------------

    def _open_link(self, url: str) -> None:
        if url == "app:register":
            self._register_association()
            return
        if url.startswith("#"):
            slug = unquote(url[1:]).lower()
            for heading in self.renderer.headings:
                if heading.slug == slug:
                    self.preview.yview(heading.mark)
                    return
            return
        if re.match(r"^(https?|mailto|ftp):", url, re.I):
            webbrowser.open(url)
            return
        target, _, fragment = url.partition("#")
        path = link_path(target)
        if not path.is_absolute() and self.file_path:
            path = self.file_path.parent / path
        if path.suffix.lower() in OPENABLE and path.is_file():
            if self.load_file(path) and fragment:
                self._open_link("#" + fragment)
        elif path.exists():
            open_external(path)
        else:
            self._flash(f"ไม่พบไฟล์: {path.name}", "danger")

    def _show_more_menu(self) -> None:
        menu = tk.Menu(self.root, tearoff=False)
        has_file = "normal" if self.file_path else "disabled"
        menu.add_command(label="บันทึกเป็น…", accelerator=shortcut_text("Ctrl+Shift+S"), command=self.save_as,
                         state="normal" if self.has_doc else "disabled")
        menu.add_command(label="โหลดไฟล์ใหม่", accelerator="F5", command=self.reload, state=has_file)
        recent_menu = tk.Menu(menu, tearoff=False)
        for path in self.recent:
            recent_menu.add_command(label=shorten_middle(path, 80), command=lambda p=path: self.load_file(Path(p)))
        if self.recent:
            recent_menu.add_separator()
            recent_menu.add_command(label="ล้างรายการ", command=self._clear_recent)
        menu.add_cascade(label="ไฟล์ล่าสุด", menu=recent_menu, state="normal" if self.recent else "disabled")
        menu.add_separator()
        menu.add_command(label="เปิดโฟลเดอร์ที่เก็บไฟล์", command=self._reveal_file, state=has_file)
        menu.add_command(label="คัดลอกตำแหน่งไฟล์", command=self._copy_path, state=has_file)
        menu.add_separator()
        menu.add_command(label="ตั้งให้เปิดไฟล์ .md ด้วยแอปนี้…", command=self._register_association)
        x = self.btn_more.winfo_rootx()
        y = self.btn_more.winfo_rooty() + self.btn_more.winfo_height() + self.px(4)
        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()

    def _clear_recent(self) -> None:
        self.recent = []
        self._save_settings()
        if not self.has_doc:
            self.render_preview()

    def _reveal_file(self) -> None:
        if not self.file_path:
            return
        if IS_MAC:
            subprocess.Popen(["open", "-R", str(self.file_path)])
        else:
            subprocess.Popen(["explorer", f"/select,{self.file_path}"])

    def _copy_path(self) -> None:
        if self.file_path:
            self.root.clipboard_clear()
            self.root.clipboard_append(str(self.file_path))
            self._flash("คัดลอกตำแหน่งไฟล์แล้ว")

    def _register_association(self) -> None:
        if IS_MAC:  # the .app declares its file types itself; only the user can pick the default
            messagebox.showinfo(APP_NAME, association_help(), parent=self.root)
            return
        try:
            win_assoc.register_association(Path(__file__))
        except OSError as error:
            messagebox.showerror("ลงทะเบียนไม่สำเร็จ", str(error), parent=self.root)
            return
        messagebox.showinfo(
            APP_NAME,
            "ลงทะเบียนกับไฟล์ .md แล้ว\n\n"
            "ขั้นตอนสุดท้าย (ทำครั้งเดียว):\n" + association_help(),
            parent=self.root,
        )

    # ---- find -------------------------------------------------------------

    def toggle_find(self) -> None:
        if self._find_visible and self.root.focus_get() is self.find_entry:
            self.hide_find()
            return
        target = self._find_target()
        if target.tag_ranges("sel"):
            selected = target.get("sel.first", "sel.last")
            if selected and "\n" not in selected:
                self.find_var.set(selected)
        if not self._find_visible:
            self.findbar.pack(fill="x", after=self.topbar_border)
            self._find_visible = True
        self.find_entry.focus_set()
        self.find_entry.select_range(0, "end")
        self._find_refresh(jump=True)

    def hide_find(self) -> None:
        if not self._find_visible:
            return
        self.findbar.pack_forget()
        self._find_visible = False
        for text in (self.editor, self.preview):
            text.tag_remove("find", "1.0", "end")
            text.tag_remove("find_current", "1.0", "end")
        self._find_target().focus_set()

    def _find_target(self) -> tk.Text:
        if self.mode == "read":
            return self.preview
        if self.mode == "edit":
            return self.editor
        return self._last_text or self.editor

    def _find_refresh(self, jump: bool) -> None:
        for text in (self.editor, self.preview):
            text.tag_remove("find", "1.0", "end")
            text.tag_remove("find_current", "1.0", "end")
        self._matches, self._match_index = [], -1
        query = self.find_var.get()
        if not self._find_visible or not query:
            self.find_count.configure(text="")
            return
        target = self._find_target()
        count = tk.IntVar()
        index = "1.0"
        while len(self._matches) < 5000:
            pos = target.search(query, index, stopindex="end", nocase=True, count=count)
            if not pos or not count.get():
                break
            end = f"{pos}+{count.get()}c"
            target.tag_add("find", pos, end)
            self._matches.append((pos, end))
            index = end
        target.tag_raise("find")
        target.tag_raise("find_current")
        target.tag_raise("sel")
        if not self._matches:
            self.find_count.configure(text="ไม่พบ", fg=self.theme["danger"])
            return
        if jump:
            top = target.index("@0,0")
            first = next((i for i, (pos, _) in enumerate(self._matches) if target.compare(pos, ">=", top)), 0)
            self._match_index = first - 1
            self._find_step(1)
        else:
            self.find_count.configure(text=f"{len(self._matches)} รายการ", fg=self.theme["muted"])

    def _find_step(self, step: int) -> None:
        if not self._find_visible:
            self.toggle_find()
            return
        if not self._matches:
            return
        target = self._find_target()
        self._match_index = (self._match_index + step) % len(self._matches)
        pos, end = self._matches[self._match_index]
        target.tag_remove("find_current", "1.0", "end")
        target.tag_add("find_current", pos, end)
        target.see(pos)
        self.find_count.configure(text=f"{self._match_index + 1} / {len(self._matches)}", fg=self.theme["muted"])

    # ---- zoom & lifecycle -------------------------------------------------

    def zoom(self, direction: int) -> None:
        """Change the reading font size by one point (0 = back to the default)."""
        if direction == 0:
            pt = FONT_PT_DEFAULT
        else:
            pt = min(max(self.font_pt + (1 if direction > 0 else -1), FONT_PT_MIN), FONT_PT_MAX)
        if pt == self.font_pt:
            return
        self.font_pt = pt
        self.fonts.set_scale(pt / BODY_SIZE)
        self.highlighter.configure(self.theme)
        self._on_preview_configure()
        if self.mode != "edit":
            self.render_preview()
        self._update_chrome()
        self._flash(f"ขนาดตัวอักษร {pt} pt")
        self._save_settings()

    def _save_settings(self) -> None:
        data = dict(self.settings)
        data.pop("zoom", None)  # replaced by font_pt
        data.update(
            theme=self.theme_name,
            font_pt=self.font_pt,
            sidebar=self.sidebar_visible,
            sidebar_panel=self.sidebar_panel,
            explorer_root=str(self.explorer_root) if self.explorer_root else None,
            sidebar_width=round(self.sidebar_width),
            recent=self.recent,
            pinned_folders=self.pinned,
        )
        try:
            maximized = self.root.state() == "zoomed"
            data["maximized"] = maximized
            if not maximized and self.root.winfo_width() > 1:
                data["size"] = [self.root.winfo_width(), self.root.winfo_height()]
        except tk.TclError:
            pass
        self.settings = data
        save_settings(data)

    def _close(self) -> None:
        if self._confirm_unsaved():
            self._save_settings()
            self.root.destroy()


# --------------------------------------------------------------------------- entry point


def _prepare_windows_process() -> None:
    if sys.platform != "win32":
        return
    try:  # crisp text on high-DPI screens
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass
    try:  # own taskbar icon/group instead of Python's
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MarkdownReader.App")
    except Exception:
        pass


def main() -> None:
    args = sys.argv[1:]
    _prepare_windows_process()
    if args and args[0] in ("--register", "--unregister"):
        if IS_MAC:
            print(association_help())
            return
        if args[0] == "--register":
            win_assoc.register_association(Path(__file__))
            message = "ลงทะเบียน Markdown Reader สำหรับไฟล์ .md แล้ว\n\n" + association_help()
        else:
            win_assoc.unregister_association()
            message = "ยกเลิกการลงทะเบียนไฟล์ .md แล้ว"
        root = tk.Tk()
        root.withdraw()
        messagebox.showinfo(APP_NAME, message, parent=root)
        root.destroy()
        return

    root = tk.Tk()
    app = MarkdownReader(root)
    if args:
        app.load_file(Path(args[0]), confirm=False)
    root.mainloop()


if __name__ == "__main__":
    main()
