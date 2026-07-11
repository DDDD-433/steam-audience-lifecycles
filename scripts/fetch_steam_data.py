#!/usr/bin/env python3
"""Build a compact, source-backed Steam audience-lifecycle dataset.

Sources
-------
* SteamCharts app pages: monthly average and peak concurrent Steam players.
* Steam Store API: canonical title and release date.

The project intentionally compares the first 12 *complete calendar months*
after each game's release. The launch month is omitted because its partial
coverage would make comparisons inconsistent.
"""

from __future__ import annotations

import csv
import html
import json
import re
import sys
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
PROCESSED_DIR = ROOT / "data" / "processed"


# Editorial comparison groups, not store taxonomy. Each group has four titles
# to make category-level medians meaningful while keeping the project small.
GAMES = [
    {"app_id": 2358720, "category": "Premium single-player", "label": "Black Myth: Wukong"},
    {"app_id": 1771300, "category": "Premium single-player", "label": "Kingdom Come: Deliverance II"},
    {"app_id": 1903340, "category": "Premium single-player", "label": "Clair Obscur: Expedition 33"},
    {"app_id": 2379780, "category": "Premium single-player", "label": "Balatro"},
    {"app_id": 553850, "category": "Persistent multiplayer", "label": "HELLDIVERS 2"},
    {"app_id": 2073850, "category": "Persistent multiplayer", "label": "THE FINALS"},
    {"app_id": 2767030, "category": "Persistent multiplayer", "label": "Marvel Rivals"},
    {"app_id": 2507950, "category": "Persistent multiplayer", "label": "Delta Force"},
    {"app_id": 1966720, "category": "Social / co-op hit", "label": "Lethal Company"},
    {"app_id": 2881650, "category": "Social / co-op hit", "label": "Content Warning"},
    {"app_id": 3164500, "category": "Social / co-op hit", "label": "Schedule I"},
    {"app_id": 3241660, "category": "Social / co-op hit", "label": "R.E.P.O."},
]

USER_AGENT = "Mozilla/5.0 (compatible; SteamAudienceLifecyclePortfolio/1.0)"
MONTH_PATTERN = re.compile(r"^(January|February|March|April|May|June|July|August|September|October|November|December) \d{4}$")


def fetch_text(url: str) -> str:
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"})
    try:
        with urlopen(request, timeout=30) as response:
            return response.read().decode("utf-8", errors="replace")
    except (HTTPError, URLError) as exc:
        raise RuntimeError(f"Could not fetch {url}: {exc}") from exc


def clean_html(value: str) -> str:
    value = re.sub(r"<[^>]+>", " ", value)
    return " ".join(html.unescape(value).replace("\xa0", " ").split())


def parse_optional_float(value: str) -> float | None:
    normalized = value.replace(",", "").replace("%", "").replace("+", "").strip()
    return None if normalized in {"", "-"} else float(normalized)


def parse_monthly_rows(page: str) -> dict[date, dict[str, float | int | None]]:
    """Extract SteamCharts' public monthly table into rows keyed by month."""
    rows: dict[date, dict[str, float | int | None]] = {}
    for row_html in re.findall(r"<tr\b[^>]*>(.*?)</tr>", page, flags=re.IGNORECASE | re.DOTALL):
        cells = [clean_html(cell) for cell in re.findall(r"<td\b[^>]*>(.*?)</td>", row_html, flags=re.IGNORECASE | re.DOTALL)]
        if len(cells) < 5 or not MONTH_PATTERN.match(cells[0]):
            continue
        try:
            month = datetime.strptime(cells[0], "%B %Y").date().replace(day=1)
            average = float(cells[1].replace(",", ""))
            gain = parse_optional_float(cells[2])
            gain_percent = parse_optional_float(cells[3])
            peak = int(cells[4].replace(",", ""))
        except ValueError as exc:
            raise RuntimeError(f"Unexpected SteamCharts monthly row: {cells}") from exc
        rows[month] = {
            "average_players": average,
            "gain_players": gain,
            "gain_percent": gain_percent,
            "peak_players": peak,
        }
    if not rows:
        raise RuntimeError("No monthly rows found; SteamCharts page markup may have changed.")
    return rows


def parse_release_date(value: str) -> date:
    for pattern in ("%d %b, %Y", "%b %d, %Y", "%d %B, %Y", "%B %d, %Y"):
        try:
            return datetime.strptime(value, pattern).date()
        except ValueError:
            continue
    raise RuntimeError(f"Unsupported Steam Store release-date format: {value!r}")


def store_metadata(app_id: int) -> dict[str, str]:
    url = f"https://store.steampowered.com/api/appdetails?appids={app_id}&cc=us&l=en"
    payload = json.loads(fetch_text(url))
    response = payload.get(str(app_id), {})
    if not response.get("success"):
        raise RuntimeError(f"Steam Store API did not return app metadata for {app_id}.")
    data = response["data"]
    release = data.get("release_date", {}).get("date", "")
    return {"name": data.get("name", ""), "release_date": parse_release_date(release).isoformat()}


def first_full_month(release_date: date) -> date:
    if release_date.month == 12:
        return date(release_date.year + 1, 1, 1)
    return date(release_date.year, release_date.month + 1, 1)


def add_months(start: date, count: int) -> date:
    month_number = start.month - 1 + count
    return date(start.year + month_number // 12, month_number % 12 + 1, 1)


def fmt_pct(value: float) -> str:
    return f"{value:.1f}%"


def validate(rows: list[dict[str, object]], games: list[dict[str, object]]) -> dict[str, object]:
    expected_rows = len(games) * 12
    errors: list[str] = []
    game_months: dict[int, list[dict[str, object]]] = defaultdict(list)
    seen_keys: set[tuple[int, int]] = set()

    for row in rows:
        key = (int(row["app_id"]), int(row["month_index"]))
        if key in seen_keys:
            errors.append(f"Duplicate game/month key: {key}")
        seen_keys.add(key)
        game_months[int(row["app_id"])].append(row)
        if float(row["average_players"]) < 0 or int(row["peak_players"]) < 0:
            errors.append(f"Negative player count for {key}")
        if float(row["average_players"]) > int(row["peak_players"]):
            errors.append(f"Monthly average exceeds peak for {key}")

    for game in games:
        app_id = int(game["app_id"])
        game_rows = sorted(game_months[app_id], key=lambda row: int(row["month_index"]))
        if len(game_rows) != 12:
            errors.append(f"Expected 12 complete months for {app_id}, found {len(game_rows)}")
            continue
        indexes = [int(row["month_index"]) for row in game_rows]
        if indexes != list(range(1, 13)):
            errors.append(f"Non-contiguous month indexes for {app_id}: {indexes}")
        if any(not row["month"] for row in game_rows):
            errors.append(f"Missing month label for {app_id}")

    return {
        "status": "pass" if not errors and len(rows) == expected_rows else "fail",
        "expected_rows": expected_rows,
        "actual_rows": len(rows),
        "duplicate_game_month_keys": len(rows) - len(seen_keys),
        "errors": errors,
        "checks": {
            "grain": "one Steam app × one complete calendar month",
            "coverage": "12 consecutive complete months after each release",
            "validity": "non-negative counts; monthly average must not exceed monthly peak",
        },
    }


def main() -> int:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    pulled_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

    raw_rows: list[dict[str, object]] = []
    processed_rows: list[dict[str, object]] = []
    game_rows: list[dict[str, object]] = []

    for game in GAMES:
        app_id = int(game["app_id"])
        chart_url = f"https://steamcharts.com/app/{app_id}"
        metadata_url = f"https://store.steampowered.com/api/appdetails?appids={app_id}&cc=us&l=en"
        print(f"Fetching {game['label']} ({app_id})…", file=sys.stderr)
        metadata = store_metadata(app_id)
        release = date.fromisoformat(metadata["release_date"])
        monthly = parse_monthly_rows(fetch_text(chart_url))
        baseline_month = first_full_month(release)
        months = [add_months(baseline_month, i) for i in range(12)]
        missing = [month.isoformat() for month in months if month not in monthly]
        if missing:
            raise RuntimeError(f"{game['label']} is missing first-year monthly data: {', '.join(missing)}")

        first_average = float(monthly[months[0]]["average_players"])
        for index, month in enumerate(months, start=1):
            values = monthly[month]
            average = float(values["average_players"])
            peak = int(values["peak_players"])
            common = {
                "app_id": app_id,
                "game": metadata["name"],
                "category": game["category"],
                "release_date": release.isoformat(),
                "month": month.isoformat(),
                "month_index": index,
                "average_players": f"{average:.2f}",
                "gain_players": "" if values["gain_players"] is None else f"{float(values['gain_players']):.2f}",
                "gain_percent": "" if values["gain_percent"] is None else f"{float(values['gain_percent']):.2f}",
                "peak_players": peak,
                "steamcharts_url": chart_url,
                "steam_store_api_url": metadata_url,
                "pulled_at": pulled_at,
            }
            raw_rows.append(common)
            processed_rows.append({**common, "retention_index": f"{(average / first_average) * 100:.4f}"})

        month12 = float(monthly[months[-1]]["average_players"])
        month3 = float(monthly[months[2]]["average_players"])
        month6 = float(monthly[months[5]]["average_players"])
        post_launch_gains = [
            float(monthly[months[i]]["average_players"]) / float(monthly[months[i - 1]]["average_players"]) - 1
            for i in range(3, len(months))
            if float(monthly[months[i - 1]]["average_players"]) > 0
        ]
        game_rows.append(
            {
                "app_id": app_id,
                "game": metadata["name"],
                "category": game["category"],
                "release_date": release.isoformat(),
                "first_full_month": baseline_month.isoformat(),
                "month_1_average_players": f"{first_average:.2f}",
                "month_3_retention": fmt_pct((month3 / first_average) * 100),
                "month_6_retention": fmt_pct((month6 / first_average) * 100),
                "month_12_retention": fmt_pct((month12 / first_average) * 100),
                "largest_post_month_3_gain": fmt_pct(max(post_launch_gains) * 100) if post_launch_gains else "n/a",
                "steamcharts_url": chart_url,
            }
        )

    quality = validate(processed_rows, GAMES)
    if quality["status"] != "pass":
        raise RuntimeError(f"Data-quality validation failed: {quality['errors']}")

    def write_csv(path: Path, rows: list[dict[str, object]]) -> None:
        with path.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)

    write_csv(RAW_DIR / "steamcharts_monthly_ccu.csv", raw_rows)
    write_csv(PROCESSED_DIR / "first_year_retention.csv", processed_rows)
    write_csv(PROCESSED_DIR / "game_summary.csv", game_rows)
    (PROCESSED_DIR / "data_quality.json").write_text(json.dumps(quality, indent=2) + "\n", encoding="utf-8")
    (PROCESSED_DIR / "sources.json").write_text(
        json.dumps(
            {
                "pulled_at": pulled_at,
                "primary_metric_source": "SteamCharts public app pages — monthly average and peak concurrent Steam players.",
                "source_methodology_url": "https://steamcharts.com/about",
                "metadata_source": "Steam Store API — canonical title and release date.",
                "metric_definition": "Monthly average concurrent Steam players. Retention index is each month divided by the first complete post-release month.",
                "caveat": "Concurrent Steam players are not sales, unique players, ownership, engagement across other platforms, or a causal measure of game quality.",
                "games": [
                    {
                        "app_id": game["app_id"],
                        "editorial_category": game["category"],
                        "steamcharts_url": f"https://steamcharts.com/app/{game['app_id']}",
                        "steam_store_api_url": f"https://store.steampowered.com/api/appdetails?appids={game['app_id']}&cc=us&l=en",
                    }
                    for game in GAMES
                ],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(f"Wrote {len(raw_rows)} raw rows and {len(processed_rows)} validated first-year rows.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
