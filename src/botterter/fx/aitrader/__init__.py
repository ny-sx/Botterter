"""The AI trader on paper (human decision 2026-12-29, wiki/fx_gold/prereg_20261229_ai_trader.md): a model reads gold's
market and the news, chooses its own entries, and is judged against the same trade at the same clock on other days.

Nothing here can send an order: the package reads collected files only and imports neither a bridge or its client nor an
engine, the lab or an EA part (tests/test_ai_trader.py). Its records are kept from the research runs (state/aitrader/,
denied in agents/*_settings.json), because it sees the newest days, which they must not."""
