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
- **How to test** (human decision 2026-12-19, option (a)): no exploration on the HL period. Write one strategy per idea
  from its mechanism alone (parameters fixed in the docstring), gate it once as the first test (gate-direct,
  unconfirmed), then judge it by the gate holdout, the forward ledger and paper. See wiki/research_log.md 2026-12-19.
- Status (2026-12-20): 7 builders configured (human-approved), backfilled 365 days. **The daily sync is off since
  2026-12-20** (human decision, cleanup: no live user of the data; `builder_fills.sync: false`); data until that day,
  `botterter builder-fills` syncs by hand. Earlier status (2026-12-16): 4 builders. Found by sampling 300 random
  small traders from `trades` (median fill < $5k, last 3 days) and counting `info approvedBuilders`: 201/300 had
  approved a builder; the top 7 all serve daily files (probe 2026-12-14: 13k-64k fills/day). Taken: 0x557e (33 of 300),
  0xb841 (28; probably Loris's #1 builder by routed volume, address truncated there), 0x2a2b (20), 0x9598 (15). Added
  2026-12-17 (human request): 0xad9b (14), 0x5af1 (12), 0xe95a (11). App names unconfirmed. Columns: time (ISO UTC), user, coin, side
  (Bid/Ask), px, sz, crossed, special_trade_type, tif, is_trigger, counterparty, closed_pnl, twap_id, builder_fee.
  Coins include HIP-3 (`xyz:KIOXIA`).
  Hyperliquid publishes no list of builders: a human adds verified addresses to `builder_fills.builders`
  ({label: address}) in config/settings.yaml, then backfills once with `botterter builder-fills --days 800`.
- First hypothesis to pre-register once data exists: a coin's 24 h builder net buying in the top decile of its own
  history -> short 3 days, judged on same-age excess (survey section 3).
- Not built (survey #4 rest): token unlock calendar (Tokenomist, paid), Bithumb / Coinbase / Robinhood / OKX listing
  notices (would extend data/announcements.parquet; scrapers, human decision on sources).

## Data notes (run 20261216-190108, 2026-12-17; counts / descriptive only)
- Visible to research: 2025-12-16 .. 2026-11-01 (HL holdout). bb841 13.6M fills / $27 bn / 139k users; b557 11.6M fills but
  only $5.2 bn and **tiny before 2026-04** (< 600 users / month until March, 6.7k in April, 39k in July); b2a2b from
  2026-06-05 ($5.0 bn); b9598 from 2026-09-25 ($0.05 bn). 99.4 % of fills are `crossed` (taker); `special_trade_type`
  is always `Na`; coins with `:` are HIP-3.
- Builder fee ≈ 5 bps of notional at bb841, ≈ 3.5 bps at b557: app users pay ~2x the base taker fee.
- `closed_pnl` summed over app users is **positive every month** (bb841 +$1–5M / month). Do not read this as "app retail
  wins": liquidations are executed by the protocol, not routed through the builder, so the worst losses never appear in
  builder fills (survivorship by construction). Builder fees eat ~30–60 % of the realised closes.
- App retail is **contrarian at the day scale**: the 3-day builder net taker imbalance has a mean daily rank correlation
  of −0.22 with the coin's prior 3-day return (they buy dips), as Kaniel et al. found for equity retail.
- **Research overlap problem**: Binance bulk 1m ends a year ago (2025-12-17) and HL candles start 2026-05-10, so only
  Binance 1h `candles_1h` (≈ 68 symbols) prices the builder history before the HL gate window. Days with ≥ 20 builder
  coins ($300k / 3 d) on those symbols: 41 in Dec–Apr. Any explore there has little power; exploring on the HL window
  instead would contaminate the gate's walk-forward. First test (R10 fade, `research/chk_builder_flow.py`): t −1.33, dropped.
- A strategy can read the view through `md.con` (cut at `md.end_ms` for causality), but live it would need the daily
  files to reach the signal worker on time; any builder strategy must lag its signal by ≥ 1 day.
