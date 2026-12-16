# HL builder-code fills (survey #4, 2026-12-16)

- Source: `https://stats-data.hyperliquid.xyz/Mainnet/builder_fills/{lowercase builder address}/{YYYYMMDD}.csv.lz4`
  (docs: trading/builder-codes). Column layout undocumented: run `botterter builder-fills --probe <address>` and
  read `state/builder_fills_probe.md` first. Public access is not stated by the docs (unverified).
- Why: front-end apps attach builder codes, so the files are retail flow tagged by app, backfillable to ~2024-10 (no
  45-day wait). Analogy: Robinhood herding predicts -4.7 % over 20 days (Barber et al. 2022); no crypto test exists.
- **Cutoff** (human decision 2026-12-16): research sessions see builder fills up to `holdout_days` (45) before now,
  like HL-collected data, NOT the bulk data's reserved year (history starts 2025-12: a reserved year would leave
  nothing). So `screen --confirm` cannot test a builder-flow hypothesis on unseen data: judge it by the gate holdout,
  the forward ledger and paper. Backfilled (2026-12-16): bb841 and b557 from 2025-12-16 (31M fills), b2a2b from
  2026-06-05, b9598 from 2026-09-25 (the builders started then).
- Status (2026-12-16): 4 builders configured (human-approved), backfilled 365 days. Found by sampling 300 random
  small traders from `trades` (median fill < $5k, last 3 days) and counting `info approvedBuilders`: 201/300 had
  approved a builder; the top 7 all serve daily files (probe 2026-12-14: 13k-64k fills/day). Taken: 0x557e (33 of 300),
  0xb841 (28; probably Loris's #1 builder by routed volume, address truncated there), 0x2a2b (20), 0x9598 (15). Not
  yet: 0xad9b (14), 0x5af1 (12), 0xe95a (11). App names unconfirmed. Columns: time (ISO UTC), user, coin, side
  (Bid/Ask), px, sz, crossed, special_trade_type, tif, is_trigger, counterparty, closed_pnl, twap_id, builder_fee.
  Coins include HIP-3 (`xyz:KIOXIA`).
  Hyperliquid publishes no list of builders: a human adds verified addresses to `builder_fills.builders`
  ({label: address}) in config/settings.yaml, then backfills once with `botterter builder-fills --days 800`.
- First hypothesis to pre-register once data exists: a coin's 24 h builder net buying in the top decile of its own
  history -> short 3 days, judged on same-age excess (survey section 3).
- Not built (survey #4 rest): token unlock calendar (Tokenomist, paid), Bithumb / Coinbase / Robinhood / OKX listing
  notices (would extend data/announcements.parquet; scrapers, human decision on sources).
