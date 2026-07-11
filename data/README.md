# Steam audience-lifecycle data

This folder supports the portfolio project **Hype, Habit, or Comeback?**

## Sources

- [SteamCharts](https://steamcharts.com/) supplies each game's publicly visible monthly average and peak concurrent Steam-player counts.
- The [Steam Store API](https://store.steampowered.com/api/appdetails?appids=2358720&cc=us&l=en) supplies the canonical title and release date.

## Grain and period

`processed/first_year_retention.csv` contains one row per game and complete calendar month. It begins with the first full month after release and includes 12 consecutive months. This avoids comparing partial launch months.

## Metric

`retention_index = monthly average concurrent players / month-one average concurrent players × 100`

This is a Steam concurrent-player audience proxy. It must not be interpreted as sales, unique players, ownership, cross-platform activity, or causal proof that an event changed player behavior.
