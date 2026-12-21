# Hype, Habit, or Comeback?

A concise, source-backed portfolio data visualization comparing the first 12 complete months of concurrent Steam-player activity for 12 recent games.

## Open the report

[View the hosted report](https://huggingface.co/spaces/DDDDD-433/steam-audience-lifecycles) or open the checked-in [standalone HTML](dist/index.html) locally. The report covers 12 games and 144 game-months. M1 is each game's first complete post-release month; M12 compares the average concurrent-player count with that baseline. Expand a title in **Monthly evidence by game** to inspect its calendar window, monthly averages, and source links without leaving the report.

## Rebuild the same report offline

```bash
git clone https://github.com/DDDD-433/steam-audience-lifecycles.git
cd steam-audience-lifecycles
python3 scripts/build_dashboard.py
```

Open `dist/index.html` in a browser. The build reads the checked-in processed data and needs no API key, scraping, or package install. On Windows, use `python` if `python3` is unavailable. For a **new data snapshot**, run `python3 scripts/fetch_steam_data.py` first; that is optional and uses the network.

## Sources and caveats

- SteamCharts public app pages provide the monthly average and peak concurrent-player series.
- Steam Store API provides release dates used to define the first complete post-release month.
- This compares a **Steam concurrent-player audience proxy**, not sales, ownership, unique players, review sentiment, or cross-platform activity.
- The 12 titles are an editorial portfolio sample, not a representative census of all Steam releases.
