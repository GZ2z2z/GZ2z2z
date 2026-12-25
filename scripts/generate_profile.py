#!/usr/bin/env python3
"""Generate dual-theme (dark/light) heatmap-focused SVGs for GZ2z2z's GitHub profile.

Uses only Python stdlib and reads GitHub's public anonymized contributions HTML
(`https://github.com/users/<username>/contributions`). When "Include private
contributions on my profile" is enabled in GitHub settings, anonymized private
counts are included automatically without needing any PAT secret.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import math
import pathlib
import re
import urllib.request
from dataclasses import dataclass

WIDTH = 860
DEFAULT_USER = "GZ2z2z"

DISPLAY_NAME = "Miles"
ROLE_LINE_1 = "Embedded systems & software engineer."
ROLE_LINE_2 = "Firmware in C · Practical tooling in Python, TypeScript & Rust."
TIMEZONE_LABEL = "UTC+8"
STACK_ITEMS = ["C", "Python", "TypeScript", "Rust", "C#", "Vue"]

FONT_SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Inter', Helvetica, Arial, sans-serif"
FONT_MONO = "'JetBrains Mono', ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace"

THEMES: dict[str, dict[str, object]] = {
    "dark": {
        "bg": "#0d1117",
        "bg_alt": "#111720",
        "surface": "#161b22",
        "surface_subtle": "#131922",
        "border": "#262d36",
        "border_soft": "#1f2630",
        "text": "#e6edf3",
        "text_secondary": "#9aa6b2",
        "text_muted": "#6e7681",
        "chip_bg": "#18202a",
        "chip_border": "#2b3440",
        "chip_text": "#c9d1d9",
        "accent": "#39d353",
        "accent_soft": "#143521",
        "grid_line": "#1d242e",
        "glow": "#2ea043",
        "glow_opacity": "0.18",
        "plate_top": "#131922",
        "plate_left": "#0f141b",
        "plate_right": "#0a0e14",
        "plate_edge": "#26303c",
        "pin_line": "#39d353",
        "pin_bg": "#122119",
        "pin_border": "#2ea043",
        "levels": [
            "#1b222c",  # 0
            "#0e4429",  # 1
            "#006d32",  # 2
            "#26a641",  # 3
            "#39d353",  # 4
        ],
        # (top, left, right) face shades for isometric blocks
        "iso_levels": [
            ("#1c2430", "#161d27", "#11161f"),  # 0
            ("#156139", "#0f472a", "#0a331e"),  # 1
            ("#168e46", "#0e6b34", "#094e25"),  # 2
            ("#2ec44f", "#20993b", "#16702b"),  # 3
            ("#56e870", "#32be4b", "#208f35"),  # 4
        ],
        "bevel": "rgba(255,255,255,0.14)",
    },
    "light": {
        "bg": "#ffffff",
        "bg_alt": "#f8fafc",
        "surface": "#f6f8fa",
        "surface_subtle": "#f3f6f8",
        "border": "#d8dee4",
        "border_soft": "#e5eaef",
        "text": "#1f2328",
        "text_secondary": "#57606a",
        "text_muted": "#6e7781",
        "chip_bg": "#f3f6f8",
        "chip_border": "#d0d7de",
        "chip_text": "#24292f",
        "accent": "#1a7f37",
        "accent_soft": "#dafbe1",
        "grid_line": "#eaeef2",
        "glow": "#2da44e",
        "glow_opacity": "0.14",
        "plate_top": "#eef2f6",
        "plate_left": "#dfe5ec",
        "plate_right": "#ced6e0",
        "plate_edge": "#c5ced8",
        "pin_line": "#1a7f37",
        "pin_bg": "#ecfdf0",
        "pin_border": "#2da44e",
        "levels": [
            "#e7edf3",  # 0
            "#9be9a8",  # 1
            "#40c463",  # 2
            "#30a14e",  # 3
            "#216e39",  # 4
        ],
        "iso_levels": [
            ("#e6ecf2", "#d6dfe8", "#c7d2dd"),  # 0
            ("#a7edb4", "#82d492", "#63ba74"),  # 1
            ("#4fd172", "#36b358", "#279144"),  # 2
            ("#32a852", "#258740", "#1b6b31"),  # 3
            ("#227a3d", "#185d2e", "#104320"),  # 4
        ],
        "bevel": "rgba(255,255,255,0.45)",
    },
}


@dataclass(frozen=True)
class DayEntry:
    date: dt.date
    week_idx: int
    day_idx: int  # 0=Sun .. 6=Sat
    level: int
    count: int


def esc(text: str) -> str:
    return html.escape(text, quote=True)


def fetch_contributions_html(username: str) -> str:
    url = f"https://github.com/users/{username}/contributions"
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "GZ2z2z-profile-heatmap/1.0",
            "Accept": "text/html",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read().decode("utf-8", errors="replace")


def parse_contributions(raw_html: str) -> list[DayEntry]:
    tooltips: dict[str, int] = {}
    for m in re.finditer(
        r'<tool-tip[^>]*\bfor="([^"]+)"[^>]*>(.*?)</tool-tip>',
        raw_html,
        flags=re.DOTALL,
    ):
        el_id = m.group(1)
        body = re.sub(r"<[^>]+>", "", m.group(2)).strip()
        if body.lower().startswith("no contribution"):
            tooltips[el_id] = 0
        else:
            cm = re.search(r"([\d,]+)\s+contribution", body)
            tooltips[el_id] = int(cm.group(1).replace(",", "")) if cm else 0

    entries: list[DayEntry] = []
    for m in re.finditer(r"<td\b([^>]*\bContributionCalendar-day\b[^>]*)>", raw_html):
        attrs = dict(re.findall(r'([\w-]+)="([^"]*)"', m.group(1)))
        date_str = attrs.get("data-date")
        if not date_str:
            continue
        el_id = attrs.get("id", "")
        level = int(attrs.get("data-level", "0"))
        week_idx = int(attrs.get("data-ix", "0"))
        row_match = re.search(r"contribution-day-component-(\d+)-(\d+)", el_id)
        if row_match:
            day_idx = int(row_match.group(1))
            week_idx = int(row_match.group(2))
        else:
            d = dt.date.fromisoformat(date_str)
            day_idx = (d.weekday() + 1) % 7
        count = tooltips.get(el_id, 0)
        entries.append(
            DayEntry(
                date=dt.date.fromisoformat(date_str),
                week_idx=week_idx,
                day_idx=day_idx,
                level=max(0, min(4, level)),
                count=count,
            )
        )

    entries.sort(key=lambda e: (e.date, e.week_idx, e.day_idx))
    if not entries:
        raise ValueError("No contribution calendar days found in HTML")
    return entries


def compute_stats(days: list[DayEntry]) -> dict[str, object]:
    total = sum(d.count for d in days)
    active_days = sum(1 for d in days if d.count > 0)
    peak_day = max(days, key=lambda d: (d.count, d.date))

    longest = 0
    running = 0
    for d in days:
        if d.count > 0:
            running += 1
            longest = max(longest, running)
        else:
            running = 0

    # Current streak allows today (the last entry) to be 0 if not yet committed today.
    current = 0
    idx = len(days) - 1
    if idx >= 0 and days[idx].count == 0:
        idx -= 1
    while idx >= 0 and days[idx].count > 0:
        current += 1
        idx -= 1

    # Last 12 distinct calendar months ending with the latest day's month.
    last_date = days[-1].date
    months: list[tuple[int, int]] = []
    y, m = last_date.year, last_date.month
    for _ in range(12):
        months.append((y, m))
        m -= 1
        if m == 0:
            m = 12
            y -= 1
    months.reverse()
    month_totals = {ym: 0 for ym in months}
    for d in days:
        ym = (d.date.year, d.date.month)
        if ym in month_totals:
            month_totals[ym] += d.count

    # Weekday totals: Mon(0)..Sun(6)
    weekday_totals = [0] * 7
    weekday_active = [0] * 7
    for d in days:
        wd = d.date.weekday()
        weekday_totals[wd] += d.count
        if d.count > 0:
            weekday_active[wd] += 1

    # Last 16 weeks mini heatmap for hero visual.
    max_week = max(d.week_idx for d in days)
    min_hero_week = max(0, max_week - 15)
    hero_cells = [d for d in days if d.week_idx >= min_hero_week]

    return {
        "total": total,
        "active_days": active_days,
        "total_days": len(days),
        "longest_streak": longest,
        "current_streak": current,
        "peak_day": peak_day,
        "months": [(ym, month_totals[ym]) for ym in months],
        "weekday_totals": weekday_totals,
        "weekday_active": weekday_active,
        "avg_active": (total / active_days) if active_days else 0.0,
        "last_date": last_date,
        "first_date": days[0].date,
        "hero_cells": hero_cells,
        "hero_min_week": min_hero_week,
        "max_week": max_week,
    }


def level_for_ratio(ratio: float) -> int:
    if ratio <= 0:
        return 0
    if ratio <= 0.25:
        return 1
    if ratio <= 0.52:
        return 2
    if ratio <= 0.80:
        return 3
    return 4


def fmt_short_date(d: dt.date) -> str:
    return d.strftime("%b ") + str(d.day)


def render_hero(username: str, stats: dict[str, object], theme_name: str) -> str:
    t = THEMES[theme_name]
    levels: list[str] = t["levels"]  # type: ignore[assignment]
    hero_cells: list[DayEntry] = stats["hero_cells"]  # type: ignore[assignment]
    min_w = int(stats["hero_min_week"])
    total = int(stats["total"])
    peak_day: DayEntry = stats["peak_day"]  # type: ignore[assignment]

    height = 212
    parts: list[str] = [
        (f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" '
        f'viewBox="0 0 {WIDTH} {height}" fill="none" role="img" '
        f'aria-label="{esc(DISPLAY_NAME)} GitHub thermal profile header">'),
        "<defs>",
        f'  <radialGradient id="heroGlow-{theme_name}" cx="78%" cy="46%" r="52%">',
        f'    <stop offset="0%" stop-color="{t["glow"]}" stop-opacity="{t["glow_opacity"]}"/>',
        f'    <stop offset="100%" stop-color="{t["glow"]}" stop-opacity="0"/>',
        "  </radialGradient>",
        (f'  <linearGradient id="accentBar-{theme_name}" x1="0" y1="0" x2="1" y2="0">'),
        f'    <stop offset="0%" stop-color="{levels[2]}" stop-opacity="0"/>',
        f'    <stop offset="30%" stop-color="{levels[2]}" stop-opacity="0.85"/>',
        f'    <stop offset="72%" stop-color="{levels[4]}" stop-opacity="0.95"/>',
        f'    <stop offset="100%" stop-color="{levels[4]}" stop-opacity="0"/>',
        "  </linearGradient>",
        f'  <clipPath id="cardClip-{theme_name}"><rect x="0.5" y="0.5" width="{WIDTH - 1}" height="{height - 1}" rx="14"/></clipPath>',
        "</defs>",
        "<style>",
        f"  .sans {{ font-family: {FONT_SANS}; }}",
        f"  .mono {{ font-family: {FONT_MONO}; }}",
        "  @keyframes pulseDot { 0%, 100% { opacity: 1; transform: scale(1); } 50% { opacity: 0.45; transform: scale(0.86); } }",
        "  @keyframes cellGlow { 0%, 100% { opacity: 1; } 50% { opacity: 0.62; } }",
        "  .pulse-dot { transform-box: fill-box; transform-origin: center; animation: pulseDot 2.8s ease-in-out infinite; }",
        "  .hot-a { animation: cellGlow 3.6s ease-in-out infinite; }",
        "  .hot-b { animation: cellGlow 4.4s ease-in-out 1.2s infinite; }",
        "  .hot-c { animation: cellGlow 5.1s ease-in-out 0.6s infinite; }",
        "</style>",
        f'<g clip-path="url(#cardClip-{theme_name})">',
        f'  <rect x="0.5" y="0.5" width="{WIDTH - 1}" height="{height - 1}" rx="14" fill="{t["bg"]}"/>',
        f'  <rect x="0" y="0" width="{WIDTH}" height="2.5" fill="url(#accentBar-{theme_name})"/>',
        f'  <rect x="0.5" y="0.5" width="{WIDTH - 1}" height="{height - 1}" rx="14" fill="url(#heroGlow-{theme_name})"/>',
    ]

    # Subtle ambient background dots across right edge
    for gx in range(520, WIDTH - 20, 18):
        for gy in range(20, height - 16, 18):
            dist = math.hypot((gx - 690) / 170, (gy - 102) / 96)
            if dist < 1.35:
                op = max(0.0, (1.35 - dist) * 0.22)
                parts.append(
                    f'  <circle cx="{gx}" cy="{gy}" r="1.15" fill="{t["border"]}" opacity="{op:.2f}"/>'
                )

    # Left content column
    parts.append(f'  <circle class="pulse-dot" cx="38" cy="39" r="4" fill="{t["accent"]}"/>')
    parts.append(
        f'  <text x="50" y="43" class="mono" font-size="11.5" font-weight="500" '
        f'letter-spacing="0.08em" fill="{t["text_muted"]}">@{esc(username)} · {TIMEZONE_LABEL} · THERMAL PROFILE</text>'
    )
    parts.append(
        f'  <text x="34" y="88" class="sans" font-size="40" font-weight="700" '
        f'letter-spacing="-0.03em" fill="{t["text"]}">{esc(DISPLAY_NAME)}</text>'
    )
    parts.append(
        f'  <text x="36" y="116" class="sans" font-size="14" font-weight="500" '
        f'fill="{t["text_secondary"]}">{esc(ROLE_LINE_1)}</text>'
    )
    parts.append(
        f'  <text x="36" y="137" class="sans" font-size="13.5" font-weight="400" '
        f'fill="{t["text_muted"]}">{esc(ROLE_LINE_2)}</text>'
    )

    # Stack chips
    chip_x = 36
    chip_y = 158
    for label in STACK_ITEMS:
        w = max(36, len(label) * 7.6 + 18)
        parts.append(
            f'  <rect x="{chip_x:.1f}" y="{chip_y}" width="{w:.1f}" height="24" rx="6" '
            f'fill="{t["chip_bg"]}" stroke="{t["chip_border"]}" stroke-width="1"/>'
        )
        parts.append(
            f'  <text x="{chip_x + w / 2:.1f}" y="{chip_y + 16}" class="mono" font-size="11" '
            f'font-weight="500" text-anchor="middle" fill="{t["chip_text"]}">{esc(label)}</text>'
        )
        chip_x += w + 7

    # Right panel: live 16-week thermal matrix readout
    panel_x, panel_y, panel_w, panel_h = 540, 24, 290, 164
    parts.append(
        f'  <rect x="{panel_x}" y="{panel_y}" width="{panel_w}" height="{panel_h}" rx="11" '
        f'fill="{t["surface"]}" stroke="{t["border"]}" stroke-width="1" opacity="0.96"/>'
    )
    parts.append(
        f'  <text x="{panel_x + 17}" y="{panel_y + 23}" class="mono" font-size="10.2" '
        f'font-weight="600" letter-spacing="0.08em" fill="{t["text_muted"]}">RECENT 16 WEEKS</text>'
    )
    parts.append(
        f'  <text x="{panel_x + panel_w - 17}" y="{panel_y + 23}" class="mono" font-size="10.2" '
        f'font-weight="600" text-anchor="end" fill="{t["accent"]}">{total} / yr</text>'
    )

    cell_size = 11.0
    cell_gap = 4.6
    total_grid_w = 16 * cell_size + 15 * cell_gap
    grid_x = panel_x + (panel_w - total_grid_w) / 2
    grid_y = panel_y + 34
    cell_lookup = {(d.week_idx, d.day_idx): d for d in hero_cells}
    anim_classes = ["hot-a", "hot-b", "hot-c"]
    for col in range(16):
        w_idx = min_w + col
        for row in range(7):
            entry = cell_lookup.get((w_idx, row))
            lvl = entry.level if entry else 0
            cx = grid_x + col * (cell_size + cell_gap)
            cy = grid_y + row * (cell_size + cell_gap)
            cls = ""
            if lvl >= 3:
                cls = f' class="{anim_classes[(col + row) % 3]}"'
            title_txt = (
                f"{entry.date.isoformat()}: {entry.count}" if entry else ""
            )
            title_el = f"<title>{esc(title_txt)}</title>" if title_txt else ""
            parts.append(
                f'  <rect{cls} x="{cx:.1f}" y="{cy:.1f}" width="{cell_size}" height="{cell_size}" '
                f'rx="2.6" fill="{levels[lvl]}">{title_el}</rect>'
            )

    # Bottom footer inside right panel: peak badge + mini thermal scale
    foot_y = panel_y + panel_h - 11
    parts.append(
        f'  <text x="{panel_x + 17}" y="{foot_y}" class="mono" font-size="9.6" '
        f'fill="{t["text_muted"]}">PEAK {peak_day.count} · {fmt_short_date(peak_day.date).upper()}</text>'
    )
    lx = panel_x + panel_w - 73
    for i, c in enumerate(levels):
        parts.append(
            f'  <rect x="{lx + i * 11.5:.1f}" y="{foot_y - 8}" width="8.5" height="8.5" rx="2" fill="{c}"/>'
        )

    parts.append("</g>")
    parts.append(
        f'<rect x="0.5" y="0.5" width="{WIDTH - 1}" height="{height - 1}" rx="14" '
        f'stroke="{t["border"]}" stroke-width="1"/>'
    )
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def iso_project(
    week_idx: float,
    day_idx: float,
    z: float,
    ox: float,
    oy: float,
    ax: float,
    ay: float,
    bx: float,
    by: float,
) -> tuple[float, float]:
    x = ox + week_idx * ax + day_idx * bx
    y = oy + week_idx * ay + day_idx * by - z
    return x, y


def poly_pts(pts: list[tuple[float, float]]) -> str:
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)


def render_terrain(username: str, days: list[DayEntry], stats: dict[str, object], theme_name: str) -> str:
    t = THEMES[theme_name]
    levels: list[str] = t["levels"]  # type: ignore[assignment]
    iso_levels: list[tuple[str, str, str]] = t["iso_levels"]  # type: ignore[assignment]
    max_week = int(stats["max_week"])
    num_weeks = max_week + 1
    peak_day: DayEntry = stats["peak_day"]  # type: ignore[assignment]
    max_count = max(1, peak_day.count)
    first_date: dt.date = stats["first_date"]  # type: ignore[assignment]
    last_date: dt.date = stats["last_date"]  # type: ignore[assignment]

    height = 392
    # Custom oblique-isometric basis: wide sweeping landscape fit inside 860px.
    ax, ay = 12.15, 2.75
    bx, by = -11.4, 9.6
    # Center the 53x7 baseplate horizontally inside WIDTH
    min_x = 0 * ax + 7 * bx
    max_x = num_weeks * ax + 0 * bx
    plate_center_x = (min_x + max_x) / 2
    ox = WIDTH / 2 - plate_center_x
    oy = 114.0

    # Tile footprint slightly inset for crisp architectural gap between pillars
    pad = 0.13
    tw = 1.0 - 2 * pad
    plate_depth = 16.0

    parts: list[str] = [
        (f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" '
        f'viewBox="0 0 {WIDTH} {height}" fill="none" role="img" '
        f'aria-label="3D isometric contribution heatmap terrain for {esc(username)}">'),
        "<defs>",
        f'  <radialGradient id="terrainGlow-{theme_name}" cx="54%" cy="56%" r="54%">',
        f'    <stop offset="0%" stop-color="{t["glow"]}" stop-opacity="0.14"/>',
        f'    <stop offset="100%" stop-color="{t["glow"]}" stop-opacity="0"/>',
        "  </radialGradient>",
        f'  <clipPath id="terrainClip-{theme_name}"><rect x="0.5" y="0.5" width="{WIDTH - 1}" height="{height - 1}" rx="14"/></clipPath>',
        "</defs>",
        "<style>",
        f"  .sans {{ font-family: {FONT_SANS}; }}",
        f"  .mono {{ font-family: {FONT_MONO}; }}",
        "  @keyframes peakBeacon { 0%, 100% { opacity: 1; } 50% { opacity: 0.35; } }",
        "  .peak-beacon { animation: peakBeacon 2.4s ease-in-out infinite; }",
        "</style>",
        f'<g clip-path="url(#terrainClip-{theme_name})">',
        f'  <rect x="0.5" y="0.5" width="{WIDTH - 1}" height="{height - 1}" rx="14" fill="{t["bg"]}"/>',
        f'  <rect x="0.5" y="0.5" width="{WIDTH - 1}" height="{height - 1}" rx="14" fill="url(#terrainGlow-{theme_name})"/>',
        # Header bar
        (f'  <text x="30" y="34" class="mono" font-size="11" font-weight="600" letter-spacing="0.09em" '
        f'fill="{t["text_muted"]}">3D CONTRIBUTION TERRAIN</text>'),
        (f'  <text x="30" y="53" class="sans" font-size="13.5" font-weight="500" '
        f'fill="{t["text_secondary"]}">{first_date.strftime("%b %Y")} — {last_date.strftime("%b %Y")} · Isometric heat elevation</text>'),
    ]

    # Top-right legend
    leg_x = WIDTH - 148
    parts.append(
        f'  <text x="{leg_x - 8}" y="38" class="mono" font-size="9.8" text-anchor="end" fill="{t["text_muted"]}">COOL</text>'
    )
    for i, c in enumerate(levels):
        parts.append(
            f'  <rect x="{leg_x + i * 14}" y="29" width="10" height="10" rx="2.4" fill="{c}"/>'
        )
    parts.append(
        f'  <text x="{leg_x + 5 * 14 + 4}" y="38" class="mono" font-size="9.8" fill="{t["text_muted"]}">HOT</text>'
    )

    # Architectural baseplate (extends -0.55..num_weeks+0.55, -0.55..7.55)
    px0, px1 = -0.65, num_weeks + 0.55
    py0, py1 = -0.65, 7.55
    b_back = iso_project(px0, py0, 0, ox, oy, ax, ay, bx, by)
    b_right = iso_project(px1, py0, 0, ox, oy, ax, ay, bx, by)
    b_front = iso_project(px1, py1, 0, ox, oy, ax, ay, bx, by)
    b_left = iso_project(px0, py1, 0, ox, oy, ax, ay, bx, by)

    bl_front = (b_front[0], b_front[1] + plate_depth)
    bl_left = (b_left[0], b_left[1] + plate_depth)
    bl_right = (b_right[0], b_right[1] + plate_depth)

    # Soft shadow under baseplate
    sh_off = 10
    parts.append(
        f'  <polygon points="{poly_pts([(bl_left[0], bl_left[1] + sh_off), (bl_front[0], bl_front[1] + sh_off), (bl_right[0], bl_right[1] + sh_off), (b_back[0], b_back[1] + plate_depth + sh_off)])}" '
        f'fill="#000000" opacity="{0.22 if theme_name == "dark" else 0.06}"/>'
    )
    # Plate left-front skirt (facing southwest)
    parts.append(
        f'  <polygon points="{poly_pts([b_left, b_front, bl_front, bl_left])}" fill="{t["plate_left"]}"/>'
    )
    # Plate right-front skirt (facing southeast)
    parts.append(
        f'  <polygon points="{poly_pts([b_front, b_right, bl_right, bl_front])}" fill="{t["plate_right"]}"/>'
    )
    # Plate top deck
    parts.append(
        f'  <polygon points="{poly_pts([b_back, b_right, b_front, b_left])}" '
        f'fill="{t["plate_top"]}" stroke="{t["plate_edge"]}" stroke-width="1"/>'
    )

    # Month markers along the unobstructed front-bottom edge (below baseplate skirt)
    seen_months: set[tuple[int, int]] = set()
    month_anchors: list[tuple[dt.date, int]] = []
    for d in days:
        ym = (d.date.year, d.date.month)
        if ym not in seen_months:
            seen_months.add(ym)
            # Skip tiny partial leading stub (e.g. Dec 21..31 of prior year) so labels start cleanly
            if d.week_idx == 0 and d.date.day > 14:
                continue
            month_anchors.append((d.date, d.week_idx))

    last_label_week = -10
    for m_date, w_idx in month_anchors:
        if w_idx - last_label_week >= 3 and w_idx <= num_weeks - 1:
            mx, my = iso_project(w_idx + 0.5, 8.6, -plate_depth - 4.0, ox, oy, ax, ay, bx, by)
            parts.append(
                f'  <text x="{mx:.1f}" y="{my:.1f}" class="mono" font-size="9.6" '
                f'text-anchor="middle" fill="{t["text_muted"]}">{m_date.strftime("%b")}</text>'
            )
            last_label_week = w_idx

    # Painter's algorithm sort: strictly back-to-front
    sorted_days = sorted(days, key=lambda e: (e.week_idx + e.day_idx, e.day_idx, e.week_idx))
    peak_top_center: tuple[float, float] | None = None

    for d in sorted_days:
        wx = d.week_idx + pad
        wy = d.day_idx + pad
        if d.count == 0:
            z = 2.6
        else:
            # Square-root curve keeps moderate days expressive beside huge peaks.
            ratio = d.count / max_count
            z = 9.0 + math.sqrt(ratio) * 62.0

        c_top, c_left, c_right = iso_levels[d.level]

        # Base corners
        p00_b = iso_project(wx, wy, 0, ox, oy, ax, ay, bx, by)
        p10_b = iso_project(wx + tw, wy, 0, ox, oy, ax, ay, bx, by)
        p11_b = iso_project(wx + tw, wy + tw, 0, ox, oy, ax, ay, bx, by)
        p01_b = iso_project(wx, wy + tw, 0, ox, oy, ax, ay, bx, by)

        # Top corners
        p00_t = (p00_b[0], p00_b[1] - z)
        p10_t = (p10_b[0], p10_b[1] - z)
        p11_t = (p11_b[0], p11_b[1] - z)
        p01_t = (p01_b[0], p01_b[1] - z)

        title_el = f"<title>{d.date.isoformat()}: {d.count} contribution{'s' if d.count != 1 else ''}</title>"
        parts.append("  <g>")
        parts.append(f"    {title_el}")
        # Visible front-left face (wy + tw side)
        parts.append(
            f'    <polygon points="{poly_pts([p01_t, p11_t, p11_b, p01_b])}" fill="{c_left}"/>'
        )
        # Visible front-right face (wx + tw side)
        parts.append(
            f'    <polygon points="{poly_pts([p11_t, p10_t, p10_b, p11_b])}" fill="{c_right}"/>'
        )
        # Top face
        parts.append(
            f'    <polygon points="{poly_pts([p00_t, p10_t, p11_t, p01_t])}" fill="{c_top}"/>'
        )
        if d.count > 0:
            # Subtle specular ridge along front top edges
            parts.append(
                f'    <polyline points="{poly_pts([p01_t, p11_t, p10_t])}" '
                f'fill="none" stroke="{t["bevel"]}" stroke-width="0.7"/>'
            )
        parts.append("  </g>")

        if d == peak_day and d.count > 0:
            cx = (p00_t[0] + p11_t[0]) / 2
            cy = (p00_t[1] + p11_t[1]) / 2
            peak_top_center = (cx, cy)

    # Floating callout pin on the highest peak
    if peak_top_center is not None:
        px, py = peak_top_center
        pin_top_y = max(72.0, py - 34.0)
        label = f"PEAK  {peak_day.count} · {fmt_short_date(peak_day.date).upper()}"
        pill_w = len(label) * 6.5 + 22
        pill_x = min(WIDTH - 24 - pill_w, max(24.0, px - pill_w + 18))
        pill_y = pin_top_y - 24
        parts.append(
            f'  <line x1="{px:.1f}" y1="{py:.1f}" x2="{px:.1f}" y2="{pin_top_y:.1f}" '
            f'stroke="{t["pin_line"]}" stroke-width="1.2" stroke-dasharray="2.5 2.5"/>'
        )
        parts.append(
            f'  <circle class="peak-beacon" cx="{px:.1f}" cy="{py:.1f}" r="3.4" fill="{t["accent"]}"/>'
        )
        parts.append(
            f'  <rect x="{pill_x:.1f}" y="{pill_y:.1f}" width="{pill_w:.1f}" height="22" rx="6" '
            f'fill="{t["pin_bg"]}" stroke="{t["pin_border"]}" stroke-width="1"/>'
        )
        parts.append(
            f'  <text x="{pill_x + pill_w / 2:.1f}" y="{pill_y + 14.5}" class="mono" '
            f'font-size="10" font-weight="600" letter-spacing="0.04em" text-anchor="middle" '
            f'fill="{t["accent"]}">{esc(label)}</text>'
        )

    # Subtle bottom-left axis indicator + note (clear below baseplate shadow)
    parts.append(
        f'  <text x="30" y="{height - 17}" class="mono" font-size="9.8" fill="{t["text_muted"]}">'
        f'53 WEEKS × 7 DAYS · HEIGHT ∝ √(DAILY COUNT)</text>'
    )
    parts.append(
        f'  <text x="{WIDTH - 30}" y="{height - 17}" class="mono" font-size="9.8" '
        f'text-anchor="end" fill="{t["text_muted"]}">BACK → FRONT · SUN → SAT</text>'
    )

    parts.append("</g>")
    parts.append(
        f'<rect x="0.5" y="0.5" width="{WIDTH - 1}" height="{height - 1}" rx="14" '
        f'stroke="{t["border"]}" stroke-width="1"/>'
    )
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def render_telemetry(username: str, stats: dict[str, object], theme_name: str) -> str:
    t = THEMES[theme_name]
    levels: list[str] = t["levels"]  # type: ignore[assignment]
    total = int(stats["total"])
    active_days = int(stats["active_days"])
    total_days = int(stats["total_days"])
    longest = int(stats["longest_streak"])
    current = int(stats["current_streak"])
    peak_day: DayEntry = stats["peak_day"]  # type: ignore[assignment]
    avg_active = float(stats["avg_active"])
    months: list[tuple[tuple[int, int], int]] = stats["months"]  # type: ignore[assignment]
    weekday_totals: list[int] = stats["weekday_totals"]  # type: ignore[assignment]
    last_date: dt.date = stats["last_date"]  # type: ignore[assignment]

    height = 286
    parts: list[str] = [
        (f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" '
        f'viewBox="0 0 {WIDTH} {height}" fill="none" role="img" '
        f'aria-label="Thermal analytics dashboard for {esc(username)}">'),
        "<defs>",
        f'  <clipPath id="telClip-{theme_name}"><rect x="0.5" y="0.5" width="{WIDTH - 1}" height="{height - 1}" rx="14"/></clipPath>',
        "</defs>",
        "<style>",
        f"  .sans {{ font-family: {FONT_SANS}; }}",
        f"  .mono {{ font-family: {FONT_MONO}; }}",
        "</style>",
        f'<g clip-path="url(#telClip-{theme_name})">',
        f'  <rect x="0.5" y="0.5" width="{WIDTH - 1}" height="{height - 1}" rx="14" fill="{t["bg"]}"/>',
    ]

    # Top row: 4 KPI tiles
    kpi_y = 20
    kpi_h = 74
    kpi_gap = 12
    kpi_pad_x = 24
    kpi_w = (WIDTH - 2 * kpi_pad_x - 3 * kpi_gap) / 4

    active_pct = (active_days / total_days * 100.0) if total_days else 0.0
    kpis = [
        ("CONTRIBUTIONS", f"{total:,}", f"avg {avg_active:.1f} / active day", t["text"]),
        ("ACTIVE DAYS", f"{active_days}", f"{active_pct:.1f}% of past year", t["text"]),
        ("LONGEST STREAK", f"{longest}d", f"current streak: {current}d", t["accent"]),
        ("PEAK OUTPUT", f"{peak_day.count}", fmt_short_date(peak_day.date), t["text"]),
    ]

    for i, (label, value, sub, val_color) in enumerate(kpis):
        kx = kpi_pad_x + i * (kpi_w + kpi_gap)
        parts.append(
            f'  <rect x="{kx:.1f}" y="{kpi_y}" width="{kpi_w:.1f}" height="{kpi_h}" rx="10" '
            f'fill="{t["surface"]}" stroke="{t["border_soft"]}" stroke-width="1"/>'
        )
        parts.append(
            f'  <text x="{kx + 16:.1f}" y="{kpi_y + 21}" class="mono" font-size="9.8" '
            f'font-weight="600" letter-spacing="0.08em" fill="{t["text_muted"]}">{esc(label)}</text>'
        )
        parts.append(
            f'  <text x="{kx + 16:.1f}" y="{kpi_y + 49}" class="sans" font-size="25" '
            f'font-weight="700" letter-spacing="-0.02em" fill="{val_color}">{esc(value)}</text>'
        )
        parts.append(
            f'  <text x="{kx + 16:.1f}" y="{kpi_y + 64}" class="mono" font-size="9.8" '
            f'fill="{t["text_muted"]}">{esc(sub)}</text>'
        )

    # Bottom split panels
    pan_y = 110
    pan_h = 144
    left_x = 24
    left_w = 500
    right_x = left_x + left_w + 14
    right_w = WIDTH - 24 - right_x

    # Left panel: Monthly Thermal Spectrum (12 months of stacked heat cells)
    parts.append(
        f'  <rect x="{left_x}" y="{pan_y}" width="{left_w}" height="{pan_h}" rx="10" '
        f'fill="{t["surface"]}" stroke="{t["border_soft"]}" stroke-width="1"/>'
    )
    parts.append(
        f'  <text x="{left_x + 18}" y="{pan_y + 22}" class="mono" font-size="10" '
        f'font-weight="600" letter-spacing="0.08em" fill="{t["text_muted"]}">MONTHLY THERMAL SPECTRUM</text>'
    )
    max_month = max((val for _, val in months), default=1)
    max_month = max(1, max_month)

    slot_w = (left_w - 40) / 12
    bar_w = 24
    max_segments = 8
    seg_h = 7.2
    seg_gap = 2.5
    base_y = pan_y + pan_h - 28

    for idx, ((y, m), val) in enumerate(months):
        bx = left_x + 20 + idx * slot_w + (slot_w - bar_w) / 2
        month_abbr = dt.date(y, m, 1).strftime("%b")
        ratio = val / max_month
        filled = 0 if val == 0 else max(1, round(ratio * max_segments))

        for s in range(max_segments):
            sy = base_y - (s + 1) * seg_h - s * seg_gap
            if s < filled:
                seg_lvl = level_for_ratio((s + 1) / max_segments * ratio / max(0.35, ratio) * 0.99)
                # Ramp from cool green at base up to hotter green near month peak
                if filled <= 2:
                    seg_lvl = 1 if s == 0 else 2
                else:
                    seg_lvl = max(1, min(4, 1 + int((s / (max_segments - 1)) * 3.4)))
                fill_color = levels[seg_lvl]
            else:
                fill_color = levels[0]
            parts.append(
                f'  <rect x="{bx:.1f}" y="{sy:.1f}" width="{bar_w}" height="{seg_h}" '
                f'rx="2" fill="{fill_color}"/>'
            )
        if val > 0:
            top_sy = base_y - filled * seg_h - max(0, filled - 1) * seg_gap - 5
            parts.append(
                f'  <text x="{bx + bar_w / 2:.1f}" y="{top_sy:.1f}" class="mono" font-size="9.2" '
                f'font-weight="600" text-anchor="middle" fill="{t["text_secondary"]}">{val}</text>'
            )
        parts.append(
            f'  <text x="{bx + bar_w / 2:.1f}" y="{pan_y + pan_h - 11}" class="mono" font-size="9.4" '
            f'text-anchor="middle" fill="{t["text_muted"]}">{month_abbr}</text>'
        )

    # Right panel: Weekday Rhythm
    parts.append(
        f'  <rect x="{right_x}" y="{pan_y}" width="{right_w}" height="{pan_h}" rx="10" '
        f'fill="{t["surface"]}" stroke="{t["border_soft"]}" stroke-width="1"/>'
    )
    parts.append(
        f'  <text x="{right_x + 18}" y="{pan_y + 22}" class="mono" font-size="10" '
        f'font-weight="600" letter-spacing="0.08em" fill="{t["text_muted"]}">WEEKDAY RHYTHM</text>'
    )
    wd_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    max_wd = max(weekday_totals) if any(weekday_totals) else 1
    track_x = right_x + 52
    track_w = right_w - 102
    row_y0 = pan_y + 38
    row_step = 14.2
    for i, wd in enumerate(wd_names):
        ry = row_y0 + i * row_step
        cnt = weekday_totals[i]
        ratio = cnt / max_wd
        lvl = level_for_ratio(ratio)
        parts.append(
            f'  <text x="{right_x + 18}" y="{ry + 7.5:.1f}" class="mono" font-size="9.8" '
            f'fill="{t["text"] if cnt == max_wd and cnt > 0 else t["text_muted"]}">{wd}</text>'
        )
        parts.append(
            f'  <rect x="{track_x}" y="{ry:.1f}" width="{track_w}" height="8.5" rx="3" fill="{levels[0]}"/>'
        )
        if cnt > 0:
            fw = max(6.0, ratio * track_w)
            parts.append(
                f'  <rect x="{track_x}" y="{ry:.1f}" width="{fw:.1f}" height="8.5" rx="3" fill="{levels[lvl]}"/>'
            )
        parts.append(
            f'  <text x="{right_x + right_w - 18}" y="{ry + 7.5:.1f}" class="mono" font-size="9.6" '
            f'text-anchor="end" fill="{t["accent"] if cnt == max_wd and cnt > 0 else t["text_muted"]}">{cnt}</text>'
        )

    # Bottom caption strip
    parts.append(
        f'  <text x="26" y="{height - 13}" class="mono" font-size="9.5" fill="{t["text_muted"]}">'
        f'DATA · {last_date.isoformat()} · ANONYMIZED CALENDAR</text>'
    )
    parts.append(
        f'  <text x="{WIDTH - 26}" y="{height - 13}" class="mono" font-size="9.5" text-anchor="end" '
        f'fill="{t["text_muted"]}">AUTO-UPDATED DAILY VIA GITHUB ACTIONS</text>'
    )

    parts.append("</g>")
    parts.append(
        f'<rect x="0.5" y="0.5" width="{WIDTH - 1}" height="{height - 1}" rx="14" '
        f'stroke="{t["border"]}" stroke-width="1"/>'
    )
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate heatmap-themed GitHub profile SVGs.")
    parser.add_argument("--user", default=DEFAULT_USER, help="GitHub username")
    parser.add_argument("--html-file", type=pathlib.Path, help="Optional cached contributions HTML file")
    parser.add_argument("--out-dir", type=pathlib.Path, default=pathlib.Path("assets"), help="Output SVG directory")
    args = parser.parse_args()

    raw_html = (
        args.html_file.read_text(encoding="utf-8")
        if args.html_file
        else fetch_contributions_html(args.user)
    )
    days = parse_contributions(raw_html)
    stats = compute_stats(days)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    for theme_name in ("dark", "light"):
        (args.out_dir / f"hero-{theme_name}.svg").write_text(
            render_hero(args.user, stats, theme_name), encoding="utf-8"
        )
        (args.out_dir / f"terrain-{theme_name}.svg").write_text(
            render_terrain(args.user, days, stats, theme_name), encoding="utf-8"
        )
        (args.out_dir / f"telemetry-{theme_name}.svg").write_text(
            render_telemetry(args.user, stats, theme_name), encoding="utf-8"
        )

    peak_day: DayEntry = stats["peak_day"]  # type: ignore[assignment]
    print(
        f"Generated 6 SVGs in {args.out_dir} | user={args.user} | days={stats['total_days']} | "
        f"total={stats['total']} | active={stats['active_days']} | "
        f"longest={stats['longest_streak']}d | current={stats['current_streak']}d | "
        f"peak={peak_day.count} ({peak_day.date.isoformat()})"
    )


if __name__ == "__main__":
    main()
