#!/usr/bin/env python3
"""Build the portable HTML dashboard from the reviewed Steam lifecycle extract.

The output begins with the Data Analytics HTML shell, keeps chart fallbacks as
inline SVG, and emits Recharts payloads for the packaged-runtime upgrade step.
"""

from __future__ import annotations

import csv
import html
import json
import math
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from statistics import median


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data" / "processed"
DIST_DIR = ROOT / "dist"
CATEGORY_ORDER = ["Premium single-player", "Persistent multiplayer", "Social / co-op hit"]
COLORS = {
    "Premium single-player": "#f3b44f",
    "Persistent multiplayer": "#79a7ff",
    "Social / co-op hit": "#d79cff",
}
SHORT_NAMES = {
    "Black Myth: Wukong": "Black Myth",
    "Kingdom Come: Deliverance II": "KCD II",
    "Clair Obscur: Expedition 33": "Expedition 33",
    "Balatro": "Balatro",
    "HELLDIVERS™ 2": "Helldivers 2",
    "THE FINALS": "The Finals",
    "Marvel Rivals": "Marvel Rivals",
    "Delta Force": "Delta Force",
    "Lethal Company": "Lethal Company",
    "Content Warning": "Content Warning",
    "Schedule I": "Schedule I",
    "R.E.P.O.": "R.E.P.O.",
}


# Kept in-repo so a future rebuild does not depend on a local plugin cache.
BASE_CSS = """
  * { box-sizing:border-box; }
  html, body { max-width:100%; overflow-x:clip; }
  body { margin:0; color:var(--text); font:14px/1.55 ui-sans-serif,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif; }
  .shell { width:min(1240px,calc(100% - 32px)); margin:28px auto 56px; overflow:hidden; border:1px solid var(--border); border-radius:24px; }
  .topbar { display:flex; min-height:48px; align-items:center; justify-content:space-between; padding:8px 16px; border-bottom:1px solid var(--border); font-size:12px; font-weight:600; }
  .brand { display:flex; align-items:center; gap:9px; } .mark { width:18px; height:18px; border-radius:6px; } .meta { max-width:50%; overflow:hidden; color:var(--muted); text-overflow:ellipsis; white-space:nowrap; }
  main { padding:56px 48px; } .reading { width:min(900px,100%); margin:0 auto; } .wide { width:100%; margin:20px auto 46px; }
  .kicker { margin-bottom:12px; color:var(--blue); font-size:12px; font-weight:700; letter-spacing:.08em; text-transform:uppercase; }
  h1 { max-width:760px; margin:0; font-size:42px; font-weight:600; letter-spacing:-2.2px; line-height:1.05; } h2 { margin:0 0 10px; font-size:25px; line-height:1.2; letter-spacing:-.8px; } h3 { margin:0; font-size:14px; line-height:1.4; } p,li { line-height:1.55; }
  .deck { max-width:780px; margin:16px 0 30px; color:var(--secondary); font-size:16px; line-height:1.55; }
  .summary { display:grid; grid-template-columns:145px 1fr; gap:24px; margin-bottom:26px; padding:24px 0; border-top:1px solid var(--border-strong); border-bottom:1px solid var(--border-strong); }
  .summary-label { color:var(--muted); font-size:12px; font-weight:700; letter-spacing:.06em; text-transform:uppercase; } .summary-body { display:grid; gap:12px; } .summary-body p { margin:0; color:var(--secondary); } .summary-body strong { color:var(--text); }
  .metrics { display:grid; grid-template-columns:repeat(4,1fr); gap:12px; margin-bottom:46px; } .metric { min-height:126px; padding:16px 20px; border:1px solid var(--border); } .metric-label { color:var(--secondary); font-size:12px; } .metric-value { margin:8px 0 5px; font-size:28px; font-weight:600; font-variant-numeric:tabular-nums; letter-spacing:-1px; line-height:1.1; } .metric-note { margin-top:7px; color:var(--muted); font-size:11px; }
  .narrative { margin:44px 0 20px; } .card { overflow:hidden; border:1px solid var(--border); } figure.card { margin:0; } .card-head { padding:16px 20px 14px; border-bottom:1px solid var(--border); } .card-head p { margin:2px 0 0; color:var(--muted); font-size:12px; }
  .chart-wrap { overflow-x:auto; padding:16px 24px; -webkit-overflow-scrolling:touch; } .chart-fallback { min-width:720px; min-height:320px; } .chart-fallback svg { display:block; width:100%; height:auto; min-height:320px; overflow:visible; } .chart-note { padding:12px 20px 15px; border-top:1px solid var(--border); color:var(--muted); font-size:11px; line-height:1.5; }
  .table-card { margin:12px 0 46px; } .table-scroll { overflow-x:auto; } table { width:100%; border-collapse:collapse; font-size:12px; } th { padding:11px 14px; border-bottom:1px solid var(--border); color:var(--muted); font-weight:700; text-align:right; white-space:nowrap; } td { padding:13px 14px; border-bottom:1px solid var(--border); font-variant-numeric:tabular-nums; text-align:right; white-space:nowrap; } th:first-child,td:first-child { text-align:left; } tbody tr:last-child td { border-bottom:0; }
  .caveat { margin:46px 0 0; padding:16px 18px; border-radius:14px; color:var(--secondary); font-size:12px; line-height:1.6; } .caveat strong { color:var(--text); }
  .source-tooltip { position:relative; display:inline-block; padding:0; border:0; background:none; color:inherit; font:inherit; cursor:help; text-decoration:underline dotted; text-underline-offset:.18em; } .source-tooltip-content { position:absolute; z-index:2; bottom:calc(100% + 8px); left:50%; display:none; width:max-content; max-width:min(360px,80vw); padding:8px 10px; border-radius:8px; background:#171411; color:#fff; font-size:12px; font-weight:400; line-height:1.4; transform:translateX(-50%); white-space:normal; } .source-tooltip:hover .source-tooltip-content,.source-tooltip:focus .source-tooltip-content { display:block; }
  @media (max-width:800px) { .shell { width:100%; margin:0; border:0; border-radius:0; } main { padding:36px 18px; } .metrics { grid-template-columns:1fr 1fr; } .summary,.grid-2,.method-grid,.finding-grid { grid-template-columns:1fr !important; gap:10px; } .chart-wrap { padding:16px 18px; } }
  @media (max-width:520px) { h1 { font-size:32px; } .metrics { grid-template-columns:1fr; } .topbar { gap:12px; } }
"""


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def read_csv(name: str) -> list[dict[str, str]]:
    with (DATA_DIR / name).open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def percent(value: float, digits: int = 1) -> str:
    return f"{value:.{digits}f}%"


def compact(value: float) -> str:
    if value >= 1_000_000:
        return f"{value / 1_000_000:.1f}M"
    if value >= 1_000:
        return f"{value / 1_000:.0f}K"
    return f"{value:.0f}"


def pct_value(value: str) -> float:
    return float(value.replace("%", ""))


def baseline_css() -> str:
    return BASE_CSS


def line_svg(rows: list[dict[str, object]]) -> str:
    width, height = 960, 420
    left, right, top, bottom = 68, 172, 30, 60
    plot_w, plot_h = width - left - right, height - top - bottom
    highest = max(float(row["retention_index"]) for row in rows)
    y_max = max(100, math.ceil(highest / 25) * 25)

    def x(month: float) -> float:
        return left + ((month - 1) / 11) * plot_w

    def y(value: float) -> float:
        return top + plot_h - (value / y_max) * plot_h

    parts = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Median first-year Steam concurrent-player index by editorial category">']
    for tick in range(0, y_max + 1, 25):
        yy = y(tick)
        parts.append(f'<line x1="{left}" y1="{yy:.1f}" x2="{left + plot_w}" y2="{yy:.1f}" stroke="#2b2f39" stroke-width="1"/>')
        parts.append(f'<text x="{left - 12}" y="{yy + 4:.1f}" fill="#9aa1b0" text-anchor="end" font-size="11">{tick}</text>')
    for month in range(1, 13):
        xx = x(month)
        parts.append(f'<text x="{xx:.1f}" y="{height - 26}" fill="#9aa1b0" text-anchor="middle" font-size="11">M{month}</text>')
    parts.append(f'<text x="{left}" y="16" fill="#9aa1b0" font-size="11">Median concurrent-player index (M1 = 100)</text>')

    grouped: dict[str, list[dict[str, object]]] = defaultdict(list)
    for row in rows:
        grouped[str(row["category"])].append(row)
    for i, category in enumerate(CATEGORY_ORDER):
        series = sorted(grouped[category], key=lambda row: int(row["month_index"]))
        points = " ".join(f"{x(float(row['month_index'])):.1f},{y(float(row['retention_index'])):.1f}" for row in series)
        color = COLORS[category]
        parts.append(f'<polyline fill="none" stroke="{color}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" points="{points}"/>')
        for row in series:
            parts.append(f'<circle cx="{x(float(row["month_index"])):.1f}" cy="{y(float(row["retention_index"])):.1f}" r="3.2" fill="#13151b" stroke="{color}" stroke-width="2"/>')
        legend_y = 54 + i * 28
        parts.append(f'<line x1="{left + plot_w + 24}" y1="{legend_y}" x2="{left + plot_w + 46}" y2="{legend_y}" stroke="{color}" stroke-width="3"/>')
        parts.append(f'<text x="{left + plot_w + 55}" y="{legend_y + 4}" fill="#e8eaf0" font-size="11">{esc(category)}</text>')
    parts.append('</svg>')
    return "".join(parts)


def bar_svg(rows: list[dict[str, object]]) -> str:
    width, height = 960, 540
    left, right, top, bottom = 180, 92, 30, 50
    plot_w = width - left - right
    max_value = max(float(row["month_12_retention"]) for row in rows)
    y_step = 36
    parts = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Month 12 Steam concurrent-player index ranked across twelve games">']
    for tick in range(0, int(math.ceil(max_value / 20) * 20) + 1, 20):
        xx = left + (tick / max_value) * plot_w
        parts.append(f'<line x1="{xx:.1f}" y1="{top}" x2="{xx:.1f}" y2="{height - bottom}" stroke="#2b2f39" stroke-width="1"/>')
        parts.append(f'<text x="{xx:.1f}" y="{height - 25}" fill="#9aa1b0" text-anchor="middle" font-size="11">{tick}%</text>')
    for index, row in enumerate(rows):
        yy = top + index * y_step
        value = float(row["month_12_retention"])
        bar_w = (value / max_value) * plot_w
        color = COLORS[str(row["category"])]
        label = SHORT_NAMES.get(str(row["game"]), str(row["game"]))
        parts.append(f'<text x="{left - 12}" y="{yy + 16}" fill="#e8eaf0" text-anchor="end" font-size="12">{esc(label)}</text>')
        parts.append(f'<rect x="{left}" y="{yy + 4}" width="{bar_w:.1f}" height="20" rx="4" fill="{color}"/>')
        parts.append(f'<text x="{left + bar_w + 8:.1f}" y="{yy + 18}" fill="#d3d7e0" font-size="11">{percent(value)}</text>')
    parts.append('</svg>')
    return "".join(parts)


def scatter_svg(rows: list[dict[str, object]]) -> str:
    width, height = 960, 430
    left, right, top, bottom = 74, 46, 30, 64
    plot_w, plot_h = width - left - right, height - top - bottom
    min_x = math.floor(min(float(row["log10_launch_average"]) for row in rows) * 2) / 2
    max_x = math.ceil(max(float(row["log10_launch_average"]) for row in rows) * 2) / 2
    max_y = max(100, math.ceil(max(float(row["month_12_retention"]) for row in rows) / 25) * 25)

    def x(value: float) -> float:
        return left + ((value - min_x) / (max_x - min_x)) * plot_w

    def y(value: float) -> float:
        return top + plot_h - (value / max_y) * plot_h

    parts = [f'<svg viewBox="0 0 {width} {height}" role="img" aria-label="Relationship between launch audience size and month 12 Steam concurrent-player index">']
    for tick in range(0, max_y + 1, 25):
        yy = y(tick)
        parts.append(f'<line x1="{left}" y1="{yy:.1f}" x2="{left + plot_w}" y2="{yy:.1f}" stroke="#2b2f39" stroke-width="1"/>')
        parts.append(f'<text x="{left - 10}" y="{yy + 4:.1f}" fill="#9aa1b0" text-anchor="end" font-size="11">{tick}%</text>')
    for tick in [min_x, min_x + 0.5, min_x + 1.0, min_x + 1.5, max_x]:
        if tick > max_x:
            continue
        xx = x(tick)
        parts.append(f'<line x1="{xx:.1f}" y1="{top}" x2="{xx:.1f}" y2="{top + plot_h}" stroke="#232731" stroke-width="1"/>')
        parts.append(f'<text x="{xx:.1f}" y="{height - 34}" fill="#9aa1b0" text-anchor="middle" font-size="11">10^{tick:g}</text>')
    parts.append(f'<text x="{left}" y="16" fill="#9aa1b0" font-size="11">Month 12 index</text>')
    parts.append(f'<text x="{left + plot_w / 2:.1f}" y="{height - 10}" fill="#9aa1b0" text-anchor="middle" font-size="11">First complete-month average CCU (log scale)</text>')
    for index, row in enumerate(rows):
        xx = x(float(row["log10_launch_average"]))
        yy = y(float(row["month_12_retention"]))
        color = COLORS[str(row["category"])]
        label = SHORT_NAMES.get(str(row["game"]), str(row["game"]))
        dx = 7 if index % 2 == 0 else -7
        anchor = "start" if dx > 0 else "end"
        dy = -7 if index % 3 else 14
        parts.append(f'<circle cx="{xx:.1f}" cy="{yy:.1f}" r="6" fill="{color}" stroke="#111319" stroke-width="2"><title>{esc(str(row["game"]))}: {percent(float(row["month_12_retention"]))} at month 12</title></circle>')
        if str(row["game"]) in {"Black Myth: Wukong", "Kingdom Come: Deliverance II", "Balatro", "Delta Force", "Lethal Company"}:
            parts.append(f'<text x="{xx + dx:.1f}" y="{yy + dy:.1f}" fill="#d9dde6" text-anchor="{anchor}" font-size="10">{esc(label)}</text>')
    parts.append('</svg>')
    return "".join(parts)


def source_tip(text: str, source: str) -> str:
    return f'<span class="source-tooltip" tabindex="0">{text}<span class="source-tooltip-content" role="tooltip">{esc(source)}</span></span>'


def game_evidence(row: dict[str, object], series: list[dict[str, object]]) -> str:
    def calendar_month(value: object) -> str:
        return datetime.fromisoformat(str(value)).strftime("%b %Y")

    series = sorted(series, key=lambda point: int(point["month_index"]))
    first, last = series[0], series[-1]
    name = esc(row["game"])
    months = f"{calendar_month(first['month'])} to {calendar_month(last['month'])}"
    monthly_rows = "".join(
        f'<tr><th scope="row">M{point["month_index"]} · {calendar_month(point["month"])}</th>'
        f'<td>{float(point["average_players"]):,.2f}</td>'
        f'<td>{float(point["retention_index"]):.2f}</td></tr>'
        for point in series
    )
    return f"""
    <details class="game-evidence">
      <summary><strong>{name}</strong> <span class="evidence-months">{months}</span></summary>
      <div class="evidence-body">
        <p class="evidence-sources">
          <a href="{esc(first['steamcharts_url'])}">SteamCharts monthly series</a>
          <a href="{esc(first['steam_store_api_url'])}">Steam Store release data (JSON)</a>
        </p>
        <div class="table-scroll">
          <table aria-label="{name}: first-year monthly player data">
            <thead><tr><th scope="col">Month</th><th scope="col">Average CCU</th><th scope="col">Index (M1 = 100)</th></tr></thead>
            <tbody>{monthly_rows}</tbody>
          </table>
        </div>
      </div>
    </details>"""


def main() -> None:
    retention = read_csv("first_year_retention.csv")
    summary = read_csv("game_summary.csv")
    sources = json.loads((DATA_DIR / "sources.json").read_text(encoding="utf-8"))
    quality = json.loads((DATA_DIR / "data_quality.json").read_text(encoding="utf-8"))
    if quality.get("status") != "pass":
        raise RuntimeError("Refusing to build dashboard: data-quality checks did not pass.")

    for row in retention:
        row["month_index"] = int(row["month_index"])
        row["average_players"] = float(row["average_players"])
        row["peak_players"] = int(row["peak_players"])
        row["retention_index"] = float(row["retention_index"])
    for row in summary:
        row["month_1_average_players"] = float(row["month_1_average_players"])
        row["month_12_retention"] = pct_value(row["month_12_retention"])
        row["month_3_retention"] = pct_value(row["month_3_retention"])
        row["month_6_retention"] = pct_value(row["month_6_retention"])

    category_month_rows: list[dict[str, object]] = []
    for category in CATEGORY_ORDER:
        category_rows = [row for row in retention if row["category"] == category]
        for month_index in range(1, 13):
            values = [float(row["retention_index"]) for row in category_rows if int(row["month_index"]) == month_index]
            category_month_rows.append({"category": category, "month_index": month_index, "retention_index": round(median(values), 4), "games_in_group": len(values)})

    by_game: dict[str, list[dict[str, object]]] = defaultdict(list)
    for row in retention:
        by_game[str(row["game"])].append(row)
    for row in summary:
        series = sorted(by_game[str(row["game"])], key=lambda item: int(item["month_index"]))
        row["month_12_retention"] = float(series[-1]["retention_index"])
        row["log10_launch_average"] = round(math.log10(float(row["month_1_average_players"])), 4)
        row["short_game"] = SHORT_NAMES.get(str(row["game"]), str(row["game"]))

    ranked = sorted(summary, key=lambda row: float(row["month_12_retention"]), reverse=True)
    highest_retention = ranked[0]
    largest_launch = max(summary, key=lambda row: float(row["month_1_average_players"]))
    category_m12 = {
        category: median([float(row["month_12_retention"]) for row in summary if row["category"] == category])
        for category in CATEGORY_ORDER
    }
    strongest_category = max(category_m12, key=category_m12.get)
    post_m3_gains = []
    for game, rows in by_game.items():
        rows = sorted(rows, key=lambda row: int(row["month_index"]))
        gain = max(
            float(rows[i]["average_players"]) / float(rows[i - 1]["average_players"]) - 1
            for i in range(3, len(rows))
            if float(rows[i - 1]["average_players"]) > 0
        )
        post_m3_gains.append((gain, game))
    comeback_gain, comeback_game = max(post_m3_gains)

    metric_source = "SteamCharts public monthly table; snapshot pulled " + sources["pulled_at"]
    source_note = (
        "SteamCharts supplies the monthly average and peak concurrent Steam-player series; Steam Store API supplies release dates. "
        "Values are a Steam-only, third-party hourly-sampled activity proxy."
    )
    quality_note = f"Validated {quality['actual_rows']} game-month rows: no duplicate keys, no missing first-year months, and no invalid average/peak relationships."

    table_rows = "".join(
        "<tr>"
        f"<td><a href=\"{esc(str(row['steamcharts_url']))}\" target=\"_blank\" rel=\"noreferrer\">{esc(row['game'])}</a></td>"
        f"<td>{esc(row['category'])}</td>"
        f"<td>{compact(float(row['month_1_average_players']))}</td>"
        f"<td>{percent(float(row['month_3_retention']))}</td>"
        f"<td>{percent(float(row['month_6_retention']))}</td>"
        f"<td class=\"accent\">{percent(float(row['month_12_retention']))}</td>"
        "</tr>"
        for row in ranked
    )
    evidence = "".join(game_evidence(row, by_game[str(row["game"])]) for row in ranked)
    category_legend = "".join(
        f'<span class="legend-item"><i style="background:{COLORS[category]}"></i>{esc(category)}</span>'
        for category in CATEGORY_ORDER
    )

    dashboard_css = """
      :root { --surface:#12141a; --bg:#090a0e; --surface-tertiary:#1a1e27; --text:#f3f5f8; --secondary:#b6bdca; --muted:#7f8999; --border:rgba(255,255,255,.10); --border-strong:rgba(255,255,255,.17); --grid:#2b2f39; --blue:#79a7ff; --blue-dark:#79a7ff; --purple:#d79cff; --green:#7ee0c3; --warning:#f3b44f; --positive:#7ee0c3; --positive-bg:#153d36; --warning-bg:#432f14; }
      body { background: radial-gradient(circle at 10% 0%, #1b2340 0, transparent 29rem), var(--bg); }
      .shell { max-width: 1240px; margin-top: 28px; background: rgba(18,20,26,.94); box-shadow: 0 28px 100px rgba(0,0,0,.35); }
      .topbar { background: rgba(255,255,255,.015); }
      .mark { background: linear-gradient(145deg, #79a7ff, #d79cff); }
      .brand { letter-spacing: .02em; }
      main { padding: 56px 48px; }
      .reading { width: min(900px,100%); }
      .wide { margin-top: 20px; }
      .hero-stats { display:flex; gap:10px; flex-wrap:wrap; margin:0 0 24px; }
      .hero-stat { border:1px solid var(--border); border-radius:999px; padding:6px 10px; color:var(--secondary); font-size:12px; }
      .hero-stat strong { color:var(--text); font-weight:600; }
      .metrics { grid-template-columns: repeat(4, 1fr); }
      .metric { background:linear-gradient(145deg, rgba(255,255,255,.035), rgba(255,255,255,.01)); border-radius:18px; }
      .metric-value { font-size:28px; }
      .card { border-radius:18px; background:rgba(255,255,255,.018); }
      .card-head { display:flex; justify-content:space-between; align-items:start; gap:16px; }
      .card-head h3 { font-size:15px; }
      .legend { display:flex; gap:12px; flex-wrap:wrap; margin:20px 0 0; }
      .legend-item { color:var(--secondary); font-size:11px; display:inline-flex; align-items:center; gap:6px; }
      .legend-item i { width:8px; height:8px; border-radius:50%; display:inline-block; }
      [data-recharts-live] .recharts-legend-wrapper { display:none !important; }
      .grid-2 { display:grid; grid-template-columns: 1fr 1fr; gap:18px; margin-top:18px; }
      .grid-2 .chart-wrap { padding-left:32px; }
      .grid-2 [data-recharts-chart], .grid-2 [data-recharts-live], .grid-2 .chart-fallback { min-height:370px; }
      .finding-grid { display:grid; grid-template-columns:repeat(3,1fr); gap:12px; margin:22px 0 34px; }
      .finding { padding:16px; border:1px solid var(--border); border-radius:14px; background:rgba(255,255,255,.018); }
      .finding .num { margin:6px 0; color:var(--text); font-size:21px; font-weight:600; letter-spacing:-.5px; }
      .finding p { margin:0; color:var(--secondary); font-size:12px; line-height:18px; }
      a { color:#a9c4ff; text-underline-offset:3px; }
      .accent { color:#7ee0c3; font-weight:600; }
      .method-grid { display:grid; grid-template-columns:1.05fr .95fr; gap:14px; margin-top:20px; }
      .method-grid section { padding:18px; border:1px solid var(--border); border-radius:14px; }
      .method-grid h3 { margin-bottom:8px; }
      .method-grid p, .method-grid li { color:var(--secondary); font-size:12px; line-height:19px; }
      .method-grid p { margin:0; }
      .method-grid ul { margin:8px 0 0; padding-left:18px; }
      .evidence { margin:0 0 46px; }
      .evidence-list { padding:0 20px; }
      .game-evidence + .game-evidence { border-top:1px solid var(--border); }
      .game-evidence summary { padding:12px 0; cursor:pointer; }
      .game-evidence summary::marker { color:var(--blue); }
      .game-evidence summary:hover strong { color:var(--blue); }
      .game-evidence summary:focus-visible { outline:2px solid var(--blue); outline-offset:3px; }
      .evidence-months { float:right; color:var(--secondary); font-size:12px; }
      .evidence-body { margin:0 0 14px; border:1px solid var(--border); border-radius:9px; background:var(--surface); }
      .evidence-sources { display:flex; flex-wrap:wrap; gap:6px 16px; margin:0; padding:10px 14px; border-bottom:1px solid var(--border); font-size:12px; }
      .evidence-body tbody th { color:var(--secondary); font-weight:500; }
      .evidence-body tbody tr:last-child th { border-bottom:0; }
      .evidence-body td, .evidence-body th { padding:6px 10px; }
      @media (max-width:600px) { .evidence-months { float:none; display:block; padding-left:16px; } .evidence-list { padding:0 14px; } }
      .chart-note { color:var(--muted); }
      @media (max-width:800px) { main { padding:36px 18px; } .grid-2,.method-grid,.finding-grid { grid-template-columns:1fr; } .metrics { grid-template-columns:1fr 1fr; } .grid-2 .chart-wrap { padding-left:18px; } }
      @media (max-width:600px) { .chart-wrap { -webkit-overflow-scrolling:touch; } [data-recharts-chart][data-recharts-ready=\"true\"] [data-recharts-fallback] { display:block !important; } [data-recharts-chart][data-recharts-ready=\"true\"] [data-recharts-live] { display:none !important; } }
      @media (max-width:520px) { .metrics { grid-template-columns:1fr; } .card-head { display:block; } .legend { margin-top:12px; } }
    """

    html_page = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="dark">
  <link rel="icon" href="data:,">
  <title>Hype, Habit, or Comeback? | Steam audience lifecycles</title>
  <style>{baseline_css()}{dashboard_css}</style>
</head>
<body>
  <div class="shell">
    <header class="topbar">
      <div class="brand"><span class="mark" aria-hidden="true"></span>Steam audience lifecycles</div>
      <div class="meta">A data story, not a product dashboard · 12 games · 144 game-months</div>
    </header>
    <main data-report-audience="portfolio reviewer">
      <article class="reading">
        <div class="kicker">Steam launch life cycles</div>
        <header data-contract-section="title"><h1>Hype, habit, or comeback?</h1></header>
        <p class="deck">Steam launch charts tell you who got attention that day. They rarely show what stuck. This project puts the first twelve complete months of twelve recent games in one frame—without confusing concurrent players with sales or total players.</p>
        <div class="hero-stats" aria-label="Scope summary"><span class="hero-stat"><strong>12</strong> games</span><span class="hero-stat"><strong>3</strong> editorial groups</span><span class="hero-stat"><strong>12</strong> complete months per game</span><span class="hero-stat"><strong>144</strong> observations</span></div>
        <section class="summary" data-contract-section="executive-summary">
          <div class="summary-label">The premise</div>
          <div class="summary-body"><p>Each game starts at an index of <strong>100</strong> in its first complete calendar month after release. Later values show the monthly average concurrent Steam players relative to that first-month average. These are aggregate counts, not a measure of whether the same people returned.</p><p>The useful comparison is <strong>audience shape</strong>, not raw popularity: a smaller launch can stay closer to its own first-month baseline than a blockbuster debut.</p></div>
        </section>
        <section class="metrics" aria-label="Key metrics">
          <div class="metric"><div class="metric-label">Highest month-12 index</div><div class="metric-value">{source_tip(percent(float(highest_retention['month_12_retention'])), metric_source)}</div><div class="metric-note">{esc(highest_retention['game'])}</div></div>
          <div class="metric"><div class="metric-label">Largest first-full-month audience</div><div class="metric-value">{source_tip(compact(float(largest_launch['month_1_average_players'])), metric_source)}</div><div class="metric-note">{esc(largest_launch['game'])} average CCU</div></div>
          <div class="metric"><div class="metric-label">Strongest category median at M12</div><div class="metric-value">{source_tip(percent(category_m12[strongest_category]), metric_source)}</div><div class="metric-note">{esc(strongest_category)}</div></div>
          <div class="metric"><div class="metric-label">Largest later-month lift</div><div class="metric-value">{source_tip(percent(comeback_gain * 100), metric_source)}</div><div class="metric-note">{esc(comeback_game)} · descriptive, not causal</div></div>
        </section>
      </article>

      <div class="wide">
        <figure class="card source-figure">
          <div class="card-head"><div><h3>Typical first-year audience shape by game type</h3><p>Median normalized average concurrent players for four games in each editorial group.</p></div></div>
          <div class="legend">{category_legend}</div>
          <div class="chart-wrap"><div data-recharts-chart="category-trajectory"><div class="chart-fallback" data-recharts-fallback>{line_svg(category_month_rows)}</div><div data-recharts-live aria-hidden="true"></div></div></div>
          <figcaption class="chart-note">M1 is the first complete calendar month after release. A category median keeps one extreme launch from becoming the story for its entire group.</figcaption>
        </figure>
      </div>

      <article class="reading">
        <section class="narrative" data-contract-section="key-findings"><h2>What the first year reveals</h2></section>
        <div class="finding-grid">
          <div class="finding"><p>Launch scale is not staying power.</p><div class="num">{compact(float(largest_launch['month_1_average_players']))} → {percent(float(largest_launch['month_12_retention']))}</div><p>{esc(largest_launch['game'])} had the largest initial monthly audience, but its month-12 average was a small fraction of its first-month average.</p></div>
          <div class="finding"><p>Longevity can emerge from a smaller start.</p><div class="num">{percent(float(highest_retention['month_12_retention']))}</div><p>{esc(highest_retention['game'])} led the selected games at month 12, despite not having the largest initial audience.</p></div>
          <div class="finding"><p>Later lifts are visible, causes are not proven.</p><div class="num">+{percent(comeback_gain * 100)}</div><p>{esc(comeback_game)} had the largest month-over-month gain after month 3. This chart does not attribute that movement to an update or event.</p></div>
        </div>
      </article>

      <div class="wide grid-2">
        <figure class="card source-figure">
          <div class="card-head"><div><h3>Which games were closest to their launch-month baseline at month 12?</h3><p>Ranked by monthly average CCU relative to each game's M1 average.</p></div></div>
          <div class="legend">{category_legend}</div>
          <div class="chart-wrap"><div data-recharts-chart="month-12-ranking"><div class="chart-fallback" data-recharts-fallback>{bar_svg(ranked)}</div><div data-recharts-live aria-hidden="true"></div></div></div>
          <figcaption class="chart-note">Direct ranking answers the "staying power" question; category colors are an editorial grouping, not a performance tier.</figcaption>
        </figure>
        <figure class="card source-figure">
          <div class="card-head"><div><h3>Launch attention vs. staying power</h3><p>First complete-month average CCU in log10 form compared with M12 index.</p></div></div>
          <div class="legend">{category_legend}</div>
          <div class="chart-wrap"><div data-recharts-chart="launch-vs-retention"><div class="chart-fallback" data-recharts-fallback>{scatter_svg(summary)}</div><div data-recharts-live aria-hidden="true"></div></div></div>
          <figcaption class="chart-note">The x-axis reports log10 CCU (for example, 5 = 100K) so games with 9K and 333K launch audiences can coexist. Each point is one game.</figcaption>
        </figure>
      </div>

      <article class="reading">
        <section class="card table-card">
          <div class="card-head"><div><h3>Comparison at a glance</h3><p>Click a title to inspect SteamCharts, or <a href="#monthly-evidence">see the monthly evidence below</a>.</p></div></div>
          <div class="table-scroll"><table><thead><tr><th>Game</th><th>Editorial group</th><th>M1 average CCU</th><th>M3 index</th><th>M6 index</th><th>M12 index</th></tr></thead><tbody>{table_rows}</tbody></table></div>
        </section>
        <section class="card evidence" id="monthly-evidence" aria-labelledby="monthly-evidence-title">
          <div class="card-head"><div><h3 id="monthly-evidence-title">Monthly evidence by game</h3><p>Open a game to see the calendar months and average concurrent players used in the report. Each index is relative to that game's M1, not a count of returning players.</p></div></div>
          <div class="evidence-list">{evidence}</div>
        </section>
        <section class="narrative" data-contract-section="methodology"><h2>Read this before judging the chart</h2><div class="method-grid"><section><h3>Metric and window</h3><p><strong>Concurrent-player index</strong> = monthly average concurrent Steam players ÷ the first complete post-release month's average × 100.</p><ul><li>Partial launch months are excluded.</li><li>Each game has 12 consecutive complete months.</li><li>Category lines are medians of four selected games.</li></ul></section><section><h3>Sources and validation</h3><p>{esc(source_note)}</p><ul><li><a href="https://steamcharts.com/about" target="_blank" rel="noreferrer">SteamCharts methodology</a></li><li><a href="https://partner.steamgames.com/doc/webapi/isteamuserstats" target="_blank" rel="noreferrer">Steam’s current-player API documentation</a></li><li>{esc(quality_note)}</li></ul></section></div></section>
        <section class="caveat" data-contract-section="caveats-and-assumptions"><strong>This is not a sales chart.</strong> Steam concurrent players are not sales, ownership, unique people, review scores, player hours, or activity on consoles and other PC storefronts. SteamCharts is a third-party hourly-sampled source, so its figures can be revised. The selected 12 games are an intentional portfolio sample—not a representative census of all releases.</section>
      </article>
    </main>
  </div>
  <!-- DATA_ANALYTICS_HTML_REPORT_RUNTIME -->
</body>
</html>
"""

    payload = {
        "charts": [
            {
                "id": "category-trajectory",
                "height": 360,
                "type": "line",
                "dataset": {
                    "id": "category-trajectory",
                    "title": "Typical first-year audience shape by game type",
                    "data": category_month_rows,
                    "chart_spec": {
                        "id": "category-trajectory",
                        "dataset": "category-trajectory",
                        "title": "Typical first-year audience shape by game type",
                        "type": "line",
                        "encodings": {
                            "x": {"field": "month_index", "type": "quantitative", "label": "Months since first full month"},
                            "y": {"field": "retention_index", "type": "quantitative", "label": "Median concurrent-player index"},
                            "color": {"field": "category", "type": "nominal"},
                        },
                        "xAxisTitle": "Months since first full month",
                        "yAxisTitle": "Median concurrent-player index (M1 = 100)",
                        "valueFormat": "number",
                    },
                },
            },
            {
                "id": "month-12-ranking",
                "height": 500,
                "type": "bar",
                "dataset": {
                    "id": "month-12-ranking",
                    "title": "Month 12 index ranking",
                    "data": ranked,
                    "chart_spec": {
                        "id": "month-12-ranking",
                        "dataset": "month-12-ranking",
                        "title": "Month 12 index ranking",
                        "type": "bar",
                        "encodings": {
                            "x": {"field": "game", "type": "nominal", "label": "Game"},
                            "y": {"field": "month_12_retention", "type": "quantitative", "label": "M12 index"},
                            "color": {"field": "category", "type": "nominal"},
                        },
                        "settings": {"orientation": "horizontal", "groupMode": "grouped"},
                        "xAxisTitle": "",
                        "yAxisTitle": "M12 index (%)",
                        "valueFormat": "number",
                    },
                },
            },
            {
                "id": "launch-vs-retention",
                "height": 370,
                "type": "scatter",
                "dataset": {
                    "id": "launch-vs-retention",
                    "title": "Launch attention versus month 12 index",
                    "data": summary,
                    "chart_spec": {
                        "id": "launch-vs-retention",
                        "dataset": "launch-vs-retention",
                        "title": "Launch attention versus month 12 index",
                        "type": "scatter",
                        "encodings": {
                            "x": {"field": "log10_launch_average", "type": "quantitative", "label": "First-month average CCU (log10; 5 = 100K)"},
                            "y": {"field": "month_12_retention", "type": "quantitative", "label": "M12 index"},
                            "color": {"field": "category", "type": "nominal"},
                        },
                        "xAxisTitle": "First complete-month average CCU (log10; 5 = 100K)",
                        "yAxisTitle": "M12 index (%)",
                        "valueFormat": "number",
                    },
                },
            },
        ]
    }

    DIST_DIR.mkdir(exist_ok=True)
    (DIST_DIR / "dashboard-shell.html").write_text(html_page, encoding="utf-8")
    (DIST_DIR / "dashboard-payload.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    (DIST_DIR / "index.html").write_text(html_page, encoding="utf-8")
    (DIST_DIR / "README.md").write_text(
        """---
title: Steam Audience Lifecycles
emoji: 🎮
colorFrom: purple
colorTo: blue
sdk: static
pinned: false
---

# Hype, Habit, or Comeback?

A small data story about what happens after a Steam launch spike. The project compares the first twelve complete months of concurrent-player activity for twelve recent games.

It is intentionally about audience shape, not sales. Steam concurrent players are not ownership, unique players, or activity on other platforms.

Sources: [SteamCharts](https://steamcharts.com/about) for the monthly player series and the Steam Store API for release dates.
""",
        encoding="utf-8",
    )
    print("Wrote dist/index.html, dashboard-shell.html, and dashboard-payload.json")


if __name__ == "__main__":
    main()
