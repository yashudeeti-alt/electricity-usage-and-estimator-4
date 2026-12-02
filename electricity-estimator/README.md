# Electricity Usage Estimator
Python (standard library) backend + HTML/JS frontend. No installs needed.

    python server.py
    open http://localhost:8000

- Data is stored in `data/records.json` (auto-created with 40 sample entries; self-heals if missing/corrupt).
- Features: validated entry form, live cost preview, search + category filter, pagination, summary stats,
  category/month charts, warnings, CSV/Markdown export, CSV import with row-level error log.
- Formula: kWh = watts x quantity x hours/day x days / 1000; cost = kWh x rate.
- Import CSV header: `name,category,watts,hours` (optional `days,quantity,rate,month`).

## Also included
- `python cli.py` - menu-driven terminal app (ANSI colors, validation loops, pagination, search, exports, CSV import).
- `pip install matplotlib` (optional) - enables PNG charts in the web page and `reports/charts.png`.
- `data/sample_data.csv` and `data/sample_data.json` - 42 sample entries including edge cases (0 hours, 10000 W, 24 h).
- `python -m unittest discover tests` - runs the test suite.
- Export formats: CSV, Markdown and plain-text audit log.
