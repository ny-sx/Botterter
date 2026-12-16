# HL builder-code fills (survey #4, 2026-12-16)

- Source: `https://stats-data.hyperliquid.xyz/Mainnet/builder_fills/{lowercase builder address}/{YYYYMMDD}.csv.lz4`
  (docs: trading/builder-codes). Column layout undocumented: run `botterter builder-fills --probe <address>` and
  read `state/builder_fills_probe.md` first. Public access is not stated by the docs (unverified).
- Why: front-end apps attach builder codes, so the files are retail flow tagged by app, backfillable to ~2024-10 (no
  45-day wait). Analogy: Robinhood herding predicts -4.7 % over 20 days (Barber et al. 2022); no crypto test exists.
- Status: downloader, daily update and DuckDB view `builder_fills` built; **no builder address configured yet**.
  Hyperliquid publishes no list of builders: a human adds verified addresses to `builder_fills.builders`
  ({label: address}) in config/settings.yaml, then backfills once with `botterter builder-fills --days 800`.
- First hypothesis to pre-register once data exists: a coin's 24 h builder net buying in the top decile of its own
  history -> short 3 days, judged on same-age excess (survey section 3).
- Not built (survey #4 rest): token unlock calendar (Tokenomist, paid), Bithumb / Coinbase / Robinhood / OKX listing
  notices (would extend data/announcements.parquet; scrapers, human decision on sources).
