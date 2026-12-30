"""Formatting helpers and a small terminal table renderer."""

from __future__ import annotations

import unicodedata


def display_width(text: str) -> int:
    return sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)


def truncate(text: str, width: int) -> str:
    if width <= 0:
        return ""
    if display_width(text) <= width:
        return text
    out = ""
    used = 0
    for ch in text:
        w = 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
        if used + w > width - 1:
            break
        out += ch
        used += w
    return out + "…"


def pad(text: str, width: int, align: str = "left") -> str:
    gap = max(0, width - display_width(text))
    if align == "right":
        return " " * gap + text
    return text + " " * gap


def one_line(text: object) -> str:
    return " ".join(str(text).split())


def fmt_tokens(n: int) -> str:
    if n >= 1_000_000_000:
        return f"{n / 1_000_000_000:.2f}B"
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 1_000:
        return f"{n / 1_000:.1f}K"
    return str(n)


def fmt_cost(value: float) -> str:
    return f"${value:,.2f}"


def render_table(
    headers: list[str],
    rows: list[list[str]],
    aligns: list[str] | None = None,
    footer: list[str] | None = None,
    color: bool = True,
) -> str:
    ncol = len(headers)
    aligns = aligns or ["left"] * ncol
    widths = [display_width(h) for h in headers]
    for row in [*rows, *([footer] if footer else [])]:
        for i in range(ncol):
            widths[i] = max(widths[i], display_width(row[i]))

    dim = "\x1b[2m" if color else ""
    bold = "\x1b[1m" if color else ""
    off = "\x1b[0m" if color else ""

    def border(left: str, mid: str, right: str) -> str:
        return dim + left + mid.join("─" * (w + 2) for w in widths) + right + off

    def line(cells: list[str], style: str = "") -> str:
        body = (dim + "│" + off).join(
            " " + style + pad(cells[i], widths[i], aligns[i]) + off + " " for i in range(ncol)
        )
        return dim + "│" + off + body + dim + "│" + off

    out = [
        border("┌", "┬", "┐"),
        line(headers, bold),
        border("├", "┼", "┤"),
    ]
    for row in rows:
        out.append(line(row))
    if footer:
        out.append(border("├", "┼", "┤"))
        out.append(line(footer, bold))
    out.append(border("└", "┴", "┘"))
    return "\n".join(out)
