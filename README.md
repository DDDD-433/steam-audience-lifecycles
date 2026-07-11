# Hype, Habit, or Comeback?

A concise, source-backed portfolio data visualization comparing the first 12 complete months of concurrent Steam-player activity for 12 recent games.

## Run it

```bash
python3 scripts/fetch_steam_data.py
python3 scripts/build_dashboard.py
```

Then open `dist/index.html` in a browser.

## Sources and caveats

- SteamCharts public app pages provide the monthly average and peak concurrent-player series.
- Steam Store API provides release dates used to define the first complete post-release month.
- This compares a **Steam concurrent-player audience proxy**, not sales, ownership, unique players, review sentiment, or cross-platform activity.
- The 12 titles are an editorial portfolio sample, not a representative census of all Steam releases.
