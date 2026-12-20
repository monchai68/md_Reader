"""Render Markdown into a Tk Text widget, and highlight raw Markdown in the editor.

Only the standard library is used, so the app runs on a plain Python install.
The renderer covers the everyday subset of CommonMark/GFM: headings, paragraphs,
emphasis, inline code, fenced code, block quotes (with GitHub alerts), nested
lists, task lists, tables, rules, links and local PNG/GIF images.
"""

from __future__ import annotations

import math
import re
import string
import tkinter as tk
import tkinter.font as tkfont
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable
from urllib.parse import unquote

# Tk 9 wraps a line after a no-break or thin space that ends a run of one font;
# a word joiner (zero width) after the space prevents it. Tk 8.6 does not need it.
_JOIN = "\u2060" if tk.TkVersion >= 9 else ""
MARKER_GAP = "\u00a0\u00a0" + _JOIN  # between a list marker and its text
CODE_PAD = "\u2009" + _JOIN  # around inline code

BODY_SIZE = 12
CODE_SIZE = 10.5
EDIT_SIZE = BODY_SIZE  # editor uses the body font (Sarabun) at the same size as reading
HEADING_SIZES = {1: 24, 2: 19, 3: 16, 4: 14, 5: 12.5, 6: 12}

FENCE_RE = re.compile(r"^(\s*)(`{3,}|~{3,})\s*([^`\s]*)")
HEADING_RE = re.compile(r"^ {0,3}(#{1,6})(?:[ \t]+(.*?))?[ \t]*$")
HR_RE = re.compile(r"^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$")
LIST_RE = re.compile(r"^(\s*)([-*+]|\d{1,9}[.)])[ \t]+(.*)$")
TASK_RE = re.compile(r"^\[([ xX])\][ \t]+(.*)$")
QUOTE_RE = re.compile(r"^ {0,3}> ?(.*)$")
TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?\s*$")
SETEXT1_RE = re.compile(r"^ {0,3}=+[ \t]*$")
SETEXT2_RE = re.compile(r"^ {0,3}-+[ \t]*$")
ALERT_RE = re.compile(r"^\s*\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]\s*$", re.I)

ALERTS = {
    "NOTE": ("ⓘ  หมายเหตุ", "accent"),
    "TIP": ("✓  เคล็ดลับ", "success"),
    "IMPORTANT": ("!  สำคัญ", "accent"),
    "WARNING": ("⚠  คำเตือน", "warning"),
    "CAUTION": ("⚠  ข้อควรระวัง", "danger"),
}

INLINE_RE = re.compile(
    r"(?P<code>`+)(?P<code_body>.+?)(?P=code)"
    r"|!\[(?P<img_alt>[^\]]*)\]\((?P<img_src><[^>]*>|[^)\s]+)(?:\s+\"[^\"]*\")?\)"
    r"|\[(?P<link_text>[^\]]+)\]\((?P<link_url><[^>]*>|[^)\s]+)(?:\s+\"[^\"]*\")?\)"
    r"|<(?P<auto>(?:https?://|mailto:)[^>\s]+)>"
    r"|(?P<url>https?://[^\s<>\[\]]*[^\s<>\[\].,;:!?'\")])"
    r"|<(?P<u_tag>u|ins)>(?P<u>.+?)</(?P=u_tag)\s*>"
    r"|\*\*\*(?P<bi>.+?)\*\*\*"
    r"|\*\*(?P<bold>.+?)\*\*"
    r"|(?<!\w)__(?P<bold2>.+?)__(?!\w)"
    r"|~~(?P<strike>.+?)~~"
    r"|(?<!\*)\*(?P<em>[^*\s](?:[^*]*?[^*\s])?)\*(?!\*)"
    r"|(?<![\w_])_(?P<em2>[^_\s](?:[^_]*?[^_\s])?)_(?![\w_])"
    r"|\\(?P<esc>[\\`*_{}\[\]()#+\-.!|>~<])"
    r"|(?P<br><br\s*/?>)",
    re.I,
)

_SLUG_PUNCT = re.escape("".join(c for c in string.punctuation if c not in "-_"))


# --------------------------------------------------------------------------- helpers


def plain_text(text: str) -> str:
    """Strip inline Markdown markup, e.g. for the outline and for measuring."""
    s = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text)
    s = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", s)
    s = re.sub(r"`+([^`]*)`+", r"\1", s)
    s = re.sub(r"<(u|ins)>(.+?)</\1\s*>", r"\2", s, flags=re.I)
    s = re.sub(r"(\*\*\*|\*\*|__|~~)(.+?)\1", r"\2", s)
    s = re.sub(r"(?<!\*)\*([^*\s](?:[^*]*?[^*\s])?)\*(?!\*)", r"\1", s)
    s = re.sub(r"\\([\\`*_{}\[\]()#+\-.!|>~<])", r"\1", s)
    return s.strip()


def slugify(text: str) -> str:
    """GitHub-style anchor for a heading (keeps Thai characters)."""
    s = re.sub(f"[{_SLUG_PUNCT}]", "", plain_text(text).lower())
    return re.sub(r"\s", "-", s.strip())


def front_matter_end(lines: list[str]) -> int:
    """Index of the first line after a YAML front-matter block, or 0."""
    if not lines or lines[0].strip() != "---":
        return 0
    for i in range(1, min(len(lines), 200)):
        if lines[i].strip() in ("---", "..."):
            return i + 1
    return 0


def _closing_fence(fence: str) -> re.Pattern[str]:
    return re.compile(rf"^\s*{re.escape(fence[0])}{{{len(fence)},}}\s*$")


def _clean_heading(text: str | None) -> str:
    return re.sub(r"[ \t]+#+[ \t]*$", "", text or "").strip()


def _starts_block_line(line: str) -> bool:
    return bool(
        FENCE_RE.match(line)
        or HEADING_RE.match(line)
        or HR_RE.match(line)
        or QUOTE_RE.match(line)
        or LIST_RE.match(line)
        or line.lstrip().startswith("<!--")
    )


def _is_table(items: list[tuple[int, str]], i: int) -> bool:
    return (
        "|" in items[i][1]
        and i + 1 < len(items)
        and "|" in items[i + 1][1]
        and bool(TABLE_SEP_RE.match(items[i + 1][1]))
    )


def _starts_block(items: list[tuple[int, str]], i: int) -> bool:
    return _starts_block_line(items[i][1]) or _is_table(items, i)


def _cells(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", s)]


def extract_headings(source: str) -> list[tuple[int, str, int]]:
    """(level, text, 0-based line) for every heading, skipping code blocks."""
    lines = source.replace("\t", "    ").split("\n")
    out: list[tuple[int, str, int]] = []
    i, n = front_matter_end(lines), len(lines)
    prev_blank = True
    while i < n:
        line = lines[i]
        fence = FENCE_RE.match(line)
        if fence:
            close = _closing_fence(fence.group(2))
            i += 1
            while i < n and not close.match(lines[i]):
                i += 1
            i += 1
            prev_blank = True
            continue
        if line.lstrip().startswith("<!--"):
            while i < n and "-->" not in lines[i]:
                i += 1
            i += 1
            continue
        m = HEADING_RE.match(line)
        if m:
            out.append((len(m.group(1)), plain_text(_clean_heading(m.group(2))), i))
            i += 1
            prev_blank = True
            continue
        if (
            prev_blank
            and line.strip()
            and i + 1 < n
            and (SETEXT1_RE.match(lines[i + 1]) or SETEXT2_RE.match(lines[i + 1]))
            and not _starts_block_line(line)
        ):
            level = 1 if lines[i + 1].strip().startswith("=") else 2
            out.append((level, plain_text(line.strip()), i))
            i += 2
            prev_blank = True
            continue
        prev_blank = not line.strip()
        i += 1
    return out


def pick_family(root: tk.Misc, candidates: tuple[str, ...]) -> str:
    available = {f.lower(): f for f in tkfont.families(root)}
    for name in candidates:
        if name.lower() in available:
            return available[name.lower()]
    return candidates[-1]


# --------------------------------------------------------------------------- fonts


class FontBook:
    """Shared, zoomable fonts. Every font scales together with ``set_scale``."""

    def __init__(self, root: tk.Misc, body_family: str, mono_family: str) -> None:
        self.root = root
        self.body_family = body_family
        self.mono_family = mono_family
        self.dpi = root.winfo_fpixels("1i") / 96.0
        self.scale = 1.0
        self._fonts: dict[tuple, tkfont.Font] = {}

    @property
    def unit(self) -> float:
        """Pixels per design pixel (screen DPI × zoom)."""
        return self.dpi * self.scale

    def get(self, size: float, bold: bool = False, italic: bool = False, mono: bool = False) -> tkfont.Font:
        key = (size, bold, italic, mono)
        font = self._fonts.get(key)
        if font is None:
            font = tkfont.Font(
                self.root,
                family=self.mono_family if mono else self.body_family,
                size=self._points(size),
                weight="bold" if bold else "normal",
                slant="italic" if italic else "roman",
            )
            self._fonts[key] = font
        return font

    def _points(self, size: float) -> int:
        return max(1, round(size * self.scale))

    def set_scale(self, scale: float) -> None:
        self.scale = scale
        for key, font in self._fonts.items():
            font.configure(size=self._points(key[0]))


# --------------------------------------------------------------------------- renderer


@dataclass(frozen=True)
class Style:
    size: float = BODY_SIZE
    bold: bool = False
    italic: bool = False
    mono: bool = False
    fg: str = "text"
    bg: str | None = None
    strike: bool = False
    underline: bool = False


@dataclass(frozen=True)
class Ctx:
    indent: int = 0
    quote: bool = False


@dataclass
class RenderedHeading:
    level: int
    text: str
    slug: str
    line: int
    mark: str


class MarkdownRenderer:
    """Draws Markdown into a (read-only) Text widget using tags."""

    def __init__(
        self,
        text: tk.Text,
        fonts: FontBook,
        theme: dict[str, str],
        on_link: Callable[[str], None],
    ) -> None:
        self.text = text
        self.fonts = fonts
        self.theme = theme
        self.on_link = on_link
        self.base_dir: Path | None = None
        self.headings: list[RenderedHeading] = []
        self.links: dict[str, str] = {}
        self._tags: dict[tuple, str] = {}
        self._rules: list[tuple[tk.Frame, int]] = []
        self._images: list[tk.PhotoImage] = []
        self._cursor = text.cget("cursor")

        text.tag_configure("link")
        text.tag_bind("link", "<Enter>", lambda _e: text.configure(cursor="hand2"))
        text.tag_bind("link", "<Leave>", lambda _e: text.configure(cursor=self._cursor))
        text.tag_bind("link", "<ButtonRelease-1>", self._click)

    # ---- public -----------------------------------------------------------

    def s(self, n: float) -> int:
        """Scale a design pixel value by DPI and zoom."""
        return max(0, round(n * self.fonts.unit))

    def render(self, source: str, base_dir: Path | None = None) -> None:
        t = self.text
        for frame, _ in self._rules:
            frame.destroy()
        self._rules.clear()
        self._images.clear()
        t.delete("1.0", "end")
        for name in list(self._tags.values()) + list(self.links):
            t.tag_delete(name)
        self._tags.clear()
        self.links.clear()
        self.headings.clear()
        for mark in t.mark_names():
            if mark.startswith("h:"):
                t.mark_unset(mark)
        self.base_dir = base_dir

        lines = source.replace("\t", "    ").split("\n")
        items = list(enumerate(lines))
        start = front_matter_end(lines)
        if start:
            self._code([line for _, line in items[1 : start - 1]], Ctx(), fg="muted")
        self._blocks(items[start:], Ctx())

    def update_widths(self) -> None:
        for frame, indent in self._rules:
            frame.configure(width=self._content_width(indent))

    def mark_for_line(self, line: int) -> str | None:
        best = None
        for heading in self.headings:
            if heading.line > line:
                break
            best = heading.mark
        if best is None and self.headings:
            best = self.headings[0].mark
        return best

    # ---- tags -------------------------------------------------------------

    def _style_tag(self, st: Style) -> str:
        key = ("s", st)
        name = self._tags.get(key)
        if name is None:
            name = f"md{len(self._tags)}"
            self._tags[key] = name
            opts: dict[str, object] = {
                "font": self.fonts.get(st.size, st.bold, st.italic, st.mono),
                "foreground": self.theme[st.fg],
            }
            if st.bg:
                opts["background"] = self.theme[st.bg]
            if st.strike:
                opts["overstrike"] = True
            if st.underline:
                opts["underline"] = True
            self.text.tag_configure(name, **opts)
            self.text.tag_lower(name, "sel")
        return name

    def _block(
        self,
        ctx: Ctx,
        lm1: int,
        lm2: int | None = None,
        sp1: int = 0,
        sp3: int = 0,
        bg: str | None = None,
        tabs: tuple[int, ...] = (),
    ) -> str:
        if lm2 is None:
            lm2 = lm1
        if bg is None and ctx.quote:
            bg = "quote_bg"
        key = ("b", lm1, lm2, sp1, sp3, bg, tabs)
        name = self._tags.get(key)
        if name is None:
            name = f"md{len(self._tags)}"
            self._tags[key] = name
            opts: dict[str, object] = {
                "lmargin1": lm1,
                "lmargin2": lm2,
                "spacing1": sp1,
                "spacing3": sp3,
            }
            if bg:
                opts.update(background=self.theme[bg], lmargincolor=self.theme[bg], rmargin=self.s(14))
            if tabs:
                opts["tabs"] = tabs
            self.text.tag_configure(name, **opts)
            self.text.tag_lower(name)
        return name

    def _start(self) -> str:
        return self.text.index("end-1c")

    def _end_line(self, start: str, block: str, st: Style) -> None:
        self.text.insert("end", "\n", (self._style_tag(st),))
        self.text.tag_add(block, start, "end-1c")

    def _emit(self, text: str, st: Style, extra: tuple[str, ...] = ()) -> None:
        if text:
            self.text.insert("end", text, (self._style_tag(st), *extra))

    def _content_width(self, indent: int) -> int:
        width = self.text.winfo_width()
        if width <= 1:
            width = self.s(860)
        pad = int(float(str(self.text.cget("padx"))))
        return max(self.s(40), width - 2 * pad - indent - self.s(6))

    # ---- blocks -----------------------------------------------------------

    def _base(self, ctx: Ctx) -> Style:
        return Style(fg="quote_text" if ctx.quote else "text")

    def _blocks(self, items: list[tuple[int, str]], ctx: Ctx) -> None:
        i, n = 0, len(items)
        while i < n:
            no, line = items[i]
            if not line.strip():
                i += 1
                continue

            fence = FENCE_RE.match(line)
            if fence:
                close = _closing_fence(fence.group(2))
                width = len(fence.group(1))
                body: list[str] = []
                i += 1
                while i < n and not close.match(items[i][1]):
                    raw = items[i][1]
                    body.append(raw[min(width, len(raw) - len(raw.lstrip(" "))) :])
                    i += 1
                i += 1
                self._code(body, ctx)
                continue

            if line.lstrip().startswith("<!--"):
                while i < n and "-->" not in items[i][1]:
                    i += 1
                i += 1
                continue

            m = HEADING_RE.match(line)
            if m:
                self._heading(len(m.group(1)), _clean_heading(m.group(2)), no, ctx)
                i += 1
                continue

            if HR_RE.match(line):
                self._rule(ctx, self.s(14), self.s(20))
                i += 1
                continue

            if _is_table(items, i):
                rows = [_cells(line)]
                i += 2
                while i < n and "|" in items[i][1] and items[i][1].strip():
                    rows.append(_cells(items[i][1]))
                    i += 1
                self._table(rows, ctx)
                continue

            if QUOTE_RE.match(line):
                inner: list[tuple[int, str]] = []
                while i < n:
                    q = QUOTE_RE.match(items[i][1])
                    if not q:
                        break
                    inner.append((items[i][0], q.group(1)))
                    i += 1
                self._quote(inner, ctx)
                continue

            if LIST_RE.match(line):
                i = self._list(items, i, ctx)
                continue

            para: list[str] | None = [line]
            i += 1
            while i < n:
                nxt = items[i][1]
                if not nxt.strip():
                    break
                if len(para) == 1 and (SETEXT1_RE.match(nxt) or SETEXT2_RE.match(nxt)):
                    level = 1 if nxt.strip().startswith("=") else 2
                    self._heading(level, para[0].strip(), no, ctx)
                    para = None
                    i += 1
                    break
                if _starts_block(items, i):
                    break
                para.append(nxt)
                i += 1
            if para:
                self._paragraph(para, ctx)

    def _paragraph(self, lines: list[str], ctx: Ctx, st: Style | None = None) -> None:
        parts: list[str] = []
        for idx, raw in enumerate(lines):
            hard = raw.endswith("  ") or raw.rstrip().endswith("\\")
            line = raw.strip()
            if line.endswith("\\"):
                line = line[:-1]
            parts.append(line)
            if idx < len(lines) - 1:
                parts.append("\n" if hard else " ")
        st = st or self._base(ctx)
        start = self._start()
        self._inline("".join(parts), st)
        self._end_line(start, self._block(ctx, ctx.indent, sp3=self.s(12)), st)

    def _heading(self, level: int, text: str, line: int, ctx: Ctx) -> None:
        first = self.text.index("end-1c") == "1.0"
        st = Style(size=HEADING_SIZES[level], bold=True, fg="muted" if level == 6 else "heading")
        mark = f"h:{len(self.headings)}"
        start = self._start()
        self.text.mark_set(mark, start)
        self.text.mark_gravity(mark, "left")
        self._inline(text, st)
        top = 0 if first else self.s({1: 30, 2: 26, 3: 20}.get(level, 16))
        self._end_line(start, self._block(ctx, ctx.indent, sp1=top, sp3=self.s(6)), st)
        if level <= 2:
            self._rule(ctx, 0, self.s(14))
        else:
            self._gap(ctx, self.s(2))
        self.headings.append(RenderedHeading(level, plain_text(text), slugify(text), line, mark))

    def _rule(self, ctx: Ctx, sp1: int, sp3: int) -> None:
        start = self._start()
        frame = tk.Frame(
            self.text,
            height=max(1, self.s(1)),
            width=self._content_width(ctx.indent),
            bg=self.theme["border"],
            bd=0,
            highlightthickness=0,
        )
        self.text.window_create("end", window=frame, align="center")
        self._rules.append((frame, ctx.indent))
        self._end_line(start, self._block(ctx, ctx.indent, sp1=sp1, sp3=sp3), Style(size=1))

    def _gap(self, ctx: Ctx, px: int) -> None:
        start = self._start()
        self._end_line(start, self._block(ctx, ctx.indent, sp3=px), Style(size=1))

    def _code(self, lines: list[str], ctx: Ctx, fg: str = "pre_text") -> None:
        st = Style(size=CODE_SIZE, mono=True, fg=fg)
        lines = lines or [""]
        margin = ctx.indent + self.s(18)
        pad = self.s(12)
        last = len(lines) - 1
        for idx, line in enumerate(lines):
            start = self._start()
            self._emit(line, st)
            block = self._block(
                ctx,
                margin,
                sp1=pad if idx == 0 else 0,
                sp3=pad if idx == last else 0,
                bg="pre_bg",
            )
            self._end_line(start, block, st)
        self._gap(ctx, self.s(14))

    def _quote(self, inner: list[tuple[int, str]], ctx: Ctx) -> None:
        sub = Ctx(indent=ctx.indent + self.s(20), quote=True)
        self._gap(sub, self.s(10))
        if inner and (alert := ALERT_RE.match(inner[0][1])):
            label, color = ALERTS[alert.group(1).upper()]
            st = Style(bold=True, fg=color)
            start = self._start()
            self._emit(label, st)
            self._end_line(start, self._block(sub, sub.indent, sp3=self.s(6)), st)
            inner = inner[1:]
        self._blocks(inner, sub)
        self._gap(ctx, self.s(12))

    def _list(self, items: list[tuple[int, str]], i: int, ctx: Ctx) -> int:
        entries: list[tuple[int, str, list[str]]] = []
        stack: list[int] = []
        n = len(items)
        while i < n:
            line = items[i][1]
            m = LIST_RE.match(line)
            if m and not HR_RE.match(line):
                indent = len(m.group(1))
                if not stack:
                    stack = [indent]
                elif indent >= stack[-1] + 2:
                    stack.append(indent)
                else:
                    while len(stack) > 1 and indent < stack[-1]:
                        stack.pop()
                entries.append((len(stack) - 1, m.group(2), [m.group(3)]))
                i += 1
                continue
            if not line.strip():
                j = i + 1
                while j < n and not items[j][1].strip():
                    j += 1
                if j < n and (LIST_RE.match(items[j][1]) or items[j][1].startswith("  ")):
                    i = j
                    continue
                break
            if entries and (line.startswith(" ") or not _starts_block(items, i)):
                entries[-1][2].append(line.strip())
                i += 1
                continue
            break

        counters: dict[int, int] = {}
        base = self._base(ctx)
        for level, marker, parts in entries:
            for deeper in [k for k in counters if k > level]:
                del counters[deeper]
            text = " ".join(parts)
            st = base
            if marker[0].isdigit():
                number = counters[level] + 1 if level in counters else int(marker[:-1])
                counters[level] = number
                bullet, bullet_style = f"{number}.", replace(base, fg="muted")
                hang = self.s(28)
            else:
                counters.pop(level, None)
                bullet, bullet_style = "•◦▪"[level % 3], replace(base, fg="accent", bold=True)
                hang = self.s(22)
            task = TASK_RE.match(text)
            if task:
                done = task.group(1).lower() == "x"
                bullet = "☑" if done else "☐"
                bullet_style = replace(base, fg="accent" if done else "muted", size=BODY_SIZE + 1)
                text = task.group(2)
                if done:
                    st = replace(base, fg="muted", strike=True)
                hang = self.s(26)
            # The marker is right-aligned against the text with non-breaking
            # spaces (no tab), so Tk never wraps between marker and text.
            left = ctx.indent + self.s(6) + level * self.s(24)
            lead = bullet + MARKER_GAP
            font = self.fonts.get(bullet_style.size, bullet_style.bold, bullet_style.italic, bullet_style.mono)
            first = max(ctx.indent, left + hang - font.measure(lead))
            start = self._start()
            self._emit(lead, bullet_style)
            self._inline(text, st)
            block = self._block(ctx, first, left + hang, sp1=self.s(2), sp3=self.s(4))
            self._end_line(start, block, st)
        self._gap(ctx, self.s(10))
        return i

    def _table(self, rows: list[list[str]], ctx: Ctx) -> None:
        ncol = max(len(r) for r in rows)
        rows = [r + [""] * (ncol - len(r)) for r in rows]
        widths = [0] * ncol
        for ri, row in enumerate(rows):
            for c, cell in enumerate(row):
                widths[c] = max(widths[c], self._measure(cell, bold=ri == 0))
        gap = self.s(32)
        left = ctx.indent + self.s(14)
        stops: list[int] = []
        x = left
        for w in widths[:-1]:
            x += w + gap
            stops.append(x)
        base = self._base(ctx)
        for ri, row in enumerate(rows):
            st = replace(base, bold=True, fg="heading") if ri == 0 else base
            bg = "table_head" if ri == 0 else ("table_alt" if ri % 2 == 0 else "table_row")
            start = self._start()
            for c, cell in enumerate(row):
                if c:
                    self._emit("\t", st)
                self._inline(cell, st)
            pad = self.s(6)
            self._end_line(start, self._block(ctx, left, sp1=pad, sp3=pad, bg=bg, tabs=tuple(stops)), st)
        self._gap(ctx, self.s(14))

    def _measure(self, cell: str, bold: bool) -> int:
        """Approximate rendered width of a table cell (code spans use the mono font)."""
        text_font = self.fonts.get(BODY_SIZE, bold=bold)
        code_font = self.fonts.get(round(BODY_SIZE * 0.9, 1), bold, False, True)
        total, pos = 0, 0
        for m in re.finditer(r"(`+)(.+?)\1", cell):
            total += text_font.measure(plain_text(cell[pos : m.start()]))
            total += code_font.measure(CODE_PAD + m.group(2) + CODE_PAD)
            pos = m.end()
        return total + text_font.measure(plain_text(cell[pos:]))

    # ---- inline -----------------------------------------------------------

    def _inline(self, text: str, st: Style, extra: tuple[str, ...] = ()) -> None:
        pos = 0
        for m in INLINE_RE.finditer(text):
            if m.start() > pos:
                self._emit(text[pos : m.start()], st, extra)
            pos = m.end()
            g = m.group
            if g("code") is not None:
                body = g("code_body")
                if len(body) > 2 and body[0] == " " and body[-1] == " ":
                    body = body[1:-1]
                code = replace(st, mono=True, size=round(st.size * 0.9, 1), fg="code_text", bg="code_bg")
                self._emit(CODE_PAD + body + CODE_PAD, code, extra)
            elif g("img_src") is not None:
                self._image(g("img_src").strip("<>"), g("img_alt"), st, extra)
            elif g("link_url") is not None:
                self._link(g("link_text"), g("link_url").strip("<>"), st, extra)
            elif g("auto") is not None:
                self._link(g("auto"), g("auto"), st, extra, literal=True)
            elif g("url") is not None:
                self._link(g("url"), g("url"), st, extra, literal=True)
            elif g("u") is not None:
                self._inline(g("u"), replace(st, underline=True), extra)
            elif g("bi") is not None:
                self._inline(g("bi"), replace(st, bold=True, italic=True), extra)
            elif g("bold") is not None or g("bold2") is not None:
                self._inline(g("bold") if g("bold") is not None else g("bold2"), replace(st, bold=True), extra)
            elif g("strike") is not None:
                self._inline(g("strike"), replace(st, strike=True), extra)
            elif g("em") is not None or g("em2") is not None:
                self._inline(g("em") if g("em") is not None else g("em2"), replace(st, italic=True), extra)
            elif g("esc") is not None:
                self._emit(g("esc"), st, extra)
            elif g("br") is not None:
                self._emit("\n", st, extra)
        if pos < len(text):
            self._emit(text[pos:], st, extra)

    def _link(self, label: str, url: str, st: Style, extra: tuple[str, ...], literal: bool = False) -> None:
        name = f"lnk{len(self.links)}"
        self.links[name] = url
        tags = (*extra, "link", name)
        link_style = replace(st, fg="link")
        if literal:
            self._emit(label, link_style, tags)
        else:
            self._inline(label, link_style, tags)

    def _resolve(self, src: str) -> Path | None:
        if re.match(r"^[a-z][a-z0-9+.-]+:", src, re.I) and not re.match(r"^[a-z]:[\\/]", src, re.I):
            return None
        path = Path(unquote(src))
        if not path.is_absolute() and self.base_dir is not None:
            path = self.base_dir / path
        return path

    def _image(self, src: str, alt: str, st: Style, extra: tuple[str, ...]) -> None:
        path = self._resolve(src)
        if path is not None and path.suffix.lower() in (".png", ".gif") and path.is_file():
            try:
                image = tk.PhotoImage(master=self.text, file=str(path))
            except tk.TclError:
                image = None
            if image is not None:
                limit = max(self.s(120), self._content_width(0))
                if image.width() > limit:
                    image = image.subsample(math.ceil(image.width() / limit))
                self._images.append(image)
                self.text.image_create("end", image=image)
                return
        self._emit(f"[ภาพ: {alt or src}]", replace(st, fg="muted", italic=True), extra)

    def _click(self, event: tk.Event) -> None:
        for tag in self.text.tag_names(f"@{event.x},{event.y}"):
            if tag in self.links:
                self.on_link(self.links[tag])
                return


# --------------------------------------------------------------------------- editor highlighting


class MarkdownHighlighter:
    """Light syntax colouring for the raw Markdown editor."""

    ORDER = (
        "hl_pre",
        "hl_quote",
        "hl_h",
        "hl_bold",
        "hl_em",
        "hl_strike",
        "hl_underline",
        "hl_link",
        "hl_url",
        "hl_code",
        "hl_list",
        "hl_mark",
    )

    def __init__(self, text: tk.Text, fonts: FontBook) -> None:
        self.text = text
        self.fonts = fonts

    def configure(self, theme: dict[str, str]) -> None:
        f, t = self.fonts, self.text
        t.tag_configure("hl_pre", background=theme["pre_bg"], foreground=theme["pre_text"])
        t.tag_configure("hl_quote", foreground=theme["quote_text"], font=f.get(EDIT_SIZE, italic=True))
        t.tag_configure("hl_h", foreground=theme["hl_heading"], font=f.get(EDIT_SIZE, bold=True))
        t.tag_configure("hl_bold", font=f.get(EDIT_SIZE, bold=True))
        t.tag_configure("hl_em", font=f.get(EDIT_SIZE, italic=True))
        t.tag_configure("hl_strike", overstrike=True)
        t.tag_configure("hl_underline", underline=True)
        t.tag_configure("hl_link", foreground=theme["link"])
        t.tag_configure("hl_url", foreground=theme["muted"])
        t.tag_configure("hl_code", foreground=theme["code_text"], background=theme["code_bg"])
        t.tag_configure("hl_list", foreground=theme["accent"], font=f.get(EDIT_SIZE, bold=True))
        t.tag_configure("hl_mark", foreground=theme["muted"])
        for tag in self.ORDER:
            t.tag_raise(tag)
        t.tag_raise("sel")

    def highlight(self) -> None:
        t = self.text
        for tag in self.ORDER:
            t.tag_remove(tag, "1.0", "end")
        lines = t.get("1.0", "end-1c").split("\n")
        close: re.Pattern[str] | None = None
        for no, line in enumerate(lines, start=1):

            def add(tag: str, a: int, b: int) -> None:
                if b > a:
                    t.tag_add(tag, f"{no}.{a}", f"{no}.{b}")

            if close is not None:
                t.tag_add("hl_pre", f"{no}.0", f"{no + 1}.0")
                if close.match(line):
                    close = None
                    add("hl_mark", 0, len(line))
                continue
            fence = FENCE_RE.match(line)
            if fence:
                close = _closing_fence(fence.group(2))
                t.tag_add("hl_pre", f"{no}.0", f"{no + 1}.0")
                add("hl_mark", 0, len(line))
                continue
            heading = HEADING_RE.match(line)
            if heading:
                add("hl_h", 0, len(line))
                add("hl_mark", 0, heading.end(1))
                continue
            if HR_RE.match(line):
                add("hl_mark", 0, len(line))
                continue
            quote = QUOTE_RE.match(line)
            if quote:
                add("hl_quote", 0, len(line))
                add("hl_mark", 0, quote.start(1))
            item = LIST_RE.match(line)
            if item:
                add("hl_list", item.start(2), item.end(2))
                task = TASK_RE.match(item.group(3))
                if task:
                    add("hl_list", item.start(3), item.start(3) + 3)
            if line.lstrip().startswith("|"):
                for pipe in re.finditer(r"\|", line):
                    add("hl_mark", pipe.start(), pipe.end())
            for m in INLINE_RE.finditer(line):
                a, b = m.start(), m.end()
                if m.group("code") is not None:
                    add("hl_code", a, b)
                elif m.group("link_url") is not None or m.group("img_src") is not None:
                    split = line.index("](", a) + 1
                    add("hl_link", a, split)
                    add("hl_url", split, b)
                elif m.group("auto") is not None or m.group("url") is not None:
                    add("hl_link", a, b)
                elif any(m.group(k) is not None for k in ("bi", "bold", "bold2")):
                    add("hl_bold", a, b)
                    width = 3 if m.group("bi") is not None else 2
                    add("hl_mark", a, a + width)
                    add("hl_mark", b - width, b)
                elif m.group("strike") is not None:
                    add("hl_strike", a, b)
                elif m.group("u") is not None:
                    open_len = len(m.group("u_tag")) + 2
                    add("hl_underline", a + open_len, m.end("u"))
                    add("hl_mark", a, a + open_len)
                    add("hl_mark", m.end("u"), b)
                elif m.group("em") is not None or m.group("em2") is not None:
                    add("hl_em", a, b)
                    add("hl_mark", a, a + 1)
                    add("hl_mark", b - 1, b)
