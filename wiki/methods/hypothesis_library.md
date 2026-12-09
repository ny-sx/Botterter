# Hypothesis library — mechanisms to draw hypotheses from

An edge exists only if someone systematically loses to it. Start every hypothesis from a **mechanism**: who trades
against you, and why they keep doing it. Pick a mechanism below (or add a new one), write one hypothesis file per
mechanism (`hypotheses/_template.py`), explore it with `botterter screen`, and record the result in
`wiki/hypotheses.md`. Update the **status** column here when a mechanism has been tested.

Data for screens (Binance USD-M, 95 coins that also trade on HL, 1m): `open high low close volume quote_volume
trades taker_buy_quote_volume`, 5m metrics `oi oi_usd taker_buy_sell_ratio top_ls_positions` (from 2024-12),
1m `premium`, and `btc_close`. Exploration sees everything up to one year ago; the newest year is for confirmation.

## Rules for writing hypotheses
- One mechanism per file. Say in the docstring who loses and why they keep doing it.
- Choose thresholds from the mechanism, before looking (round numbers: 2 %, 3 %, 5 %, 2x volume). Exploring
  a hypothesis again with tuned thresholds is allowed (exploration is free) but write down each change and why;
  thresholds tuned to the exploration window are what the confirmation year will punish.
- At least ~10 events per coin-year, ideally hundreds of events in total across coins.
- Our runtime trades hourly (signals at HH:11). An event inside the hour is acted on up to an hour later, so
  horizons of 240–1440 minutes are tradeable now; 5–60 minute effects wait for the event-driven runtime (still
  worth confirming: they are forward-tracked on HL and queue for it).
- Survivorship: the screen universe is coins listed on both exchanges today; delisted coins are missing. Long-side
  and momentum results are optimistic; fades of collapses are pessimistic.
- Costs are HL taker round trips (≈ 10–25 bps). An effect smaller than ~2x cost will not survive execution.

## Mechanisms

| # | mechanism (who loses) | example events | side, horizon | data | status |
|---|---|---|---|---|---|
| F1 | **Liquidation cascades** — forced, price-insensitive closing overshoots | 15m move ≥ 3 % with OI (coins) −3 % | fade, 15m–4h | close, oi | explored 2026-12-07 (`liq_overshoot`): fade @240m +25 bps, t 2.3 — weak; 4h version 2026-12-09 (`squeeze_exhaustion`): fade @12h +46 bps mean but t ≈ 0 — not confirmed |
| F2 | **Stop clusters at obvious levels** — stops just beyond recent extremes / round numbers trigger in a burst | close breaks the 24h high/low by ≥ 0.5 % on ≥ 3x volume | follow 5–60m, fade 4–24h | high, low, volume | explored 2026-12-08 (`stop_break_fade`): gross ≈ 0 at 15m–24h both sides — dead |
| F3 | **Funding settlement flows** — positions closed just before paying funding and reopened after | Binance settlement hours (00/08/16 UTC) with |premium| high | fade premium side before, follow after; 60–240m | premium, ts | explored 2026-12-08 (`settlement_rebound`, follow-after only): gross ±3 bps — dead |
| F4 | **Premium dislocation** — perp traded away from index by one-sided leverage demand | |premium| ≥ 3 sd of its 7d distribution | fade perp, 15–240m | premium | explored 2026-12-08 (`premium_dislocation`): gross ≈ 0 — dead |
| D1 | **BTC → alt diffusion** — slow traders reprice alts after BTC moves | BTC 5m move ≥ 1 %, alt moved < 30 % of beta x BTC | follow BTC direction on the laggard, 5–60m | close, btc_close | ledger: lead_lag scanner (forward); 60m/1–12h version 2026-12-09 (`btc_diffusion_slow`): follow ≈ 0 gross — dead at hourly scale |
| D2 | **Sector propagation** — the sector leader moves first, followers catch up | leader ≥ 3 % in 1h, follower < 1 % | follow, 60–240m | close (needs a sector map) | explored 2026-12-09 as a cross book (`xs_sector_catchup`, hand-made map `research/sectors.py`): gross ≈ 0 at 1–3d, t −3.0 @1d — dead; sector 7d momentum (`xs_sector_momentum`): t ≤ 0 — dead |
| C1 | **Funding/positioning extremes** — the crowded side pays funding and gets squeezed | 8h funding in top 2 % of the coin's history | fade crowd, 1–3 days | funding (HL ledger), premium | ledger: funding_extreme (forward); hourly strategy rejected before (see wiki/failed); 3d premium version 2026-12-09 (`crowded_premium_slow`): gross ≈ 0 — dead; OI+premium chase (`leveraged_chase`): t 0.25, 287 events — inconclusive; premium AGAINST a 3d trend, follow (`shorts_fight_trend`, 2026-12-09): t −2.2 to −3.0 — dead |
| C2 | **Top-trader vs crowd divergence** — accounts with large positions are better informed than the many | `top_ls_positions` rises while price falls (or vice versa) | follow top traders, 4–24h | top_ls_positions, close | explored 2026-12-08 (`top_trader_divergence`): follow −22 bps net, t −2.7 — dead |
| C3 | **Order-flow persistence** — large orders are split over time (TWAP/iceberg) | taker buy share of quote volume ≥ 65 % over 30m on ≥ 2x volume | follow, 15–240m | taker_buy_quote_volume, quote_volume | explored 2026-12-08 (`taker_flow_persist`): gross +4 bps @4h — dead |
| C4 | **OI build-up without price move** — new crowded positions; the eventual break runs the stops of one side | OI +10 % in 24h with |return| < 1 % | follow the break, 4–24h | oi, close | explored 2026-12-08 (`oi_buildup_break`): gross ≈ +4 bps, 663 events — dead |
| B1 | **Retail chasing on volume spikes** — late buyers after attention spikes | 1h volume ≥ 5x its 7d median and 1h return ≥ 5 % | fade, 4–24h | volume, close | ledger: volume_spike (forward) |
| B2 | **Underreaction / time-series momentum** — information is absorbed slowly | 24h return in the top decile of the coin's history with low volume | follow, 24h | close, volume | explored 2026-12-08 (`quiet_momentum`): 84 events, sign reversed (fade +18 bps @12h, t 1.4) — too rare |
| B3 | **Weekend illiquidity** — moves made on thin books revert when liquidity returns | Sat–Sun move ≥ 3 % | fade into Monday, 4–24h | close, ts | explored 2026-12-08 (`weekend_fade`): fade negative, no Monday reversal — dead |
| S1 | **Intraday seasonality** — recurring flows at session opens / funding hours | hour-of-day x sign of the prior hour | follow / fade, 60m | ts, close | explored 2026-12-09 (`daily_close_chase`, daily-close breakout follow): t −1.8 — dead; hour-of-day grid still untested; US→Asia session handover fade 2026-12-09 (`session_handover`): t −2.6 — dead; 7d US-minus-Asia return tilt as a cross book (`xs_session_split`): t ≈ −1 — dead |
| B4 | **Lottery demand** — retail overpays for coins that just jumped (MAX effect) | 24h ≥ +15 % vs BTC | fade, 4–24h | close | explored 2026-12-09 (`lottery_fade`): hit 56 %, median +80 bps @12h, but mean +13 bps, t 2.1, years 1/3 — squeeze tail; stalled-only version 2026-12-09 (`stalled_pump_fade`): t −1.25 — the stall filter does not cut the tail; inv-vol cross book of 7d MAX 2026-12-09 (`xs_max_lottery`): t 0.36 — the tail is not diversified away |
| A1 | **Attention regime shift** — a new narrative brings new buyers over days | 3d volume ≥ 4x prior 30d | follow, 24h | quote_volume, close | explored 2026-12-09 (`volume_regime_shift`): mean +56 bps but median −35, t 1.0 — tail-driven; hourly trade-count burst follow 2026-12-09 (`trade_burst_follow`): t −2.9 @12h — dead; **cross book** 7d/60d volume (`xs_attention_decay`, 2026-12-09): follow @3d Sharpe 2.0, t 2.81, both legs + (short leg 4x) — near-miss, correlated with volume shock (+0.54) and 28d return (+0.52); sweep's exact 1d/30d version pre-registered @7d (`xs_volume_shock_follow`, 2026-12-10): t 3.15, e 6.3 — queue-eligible, held (explore e < 10) |
| I1 | **Large trade size** — few large orders = informed flow | 1h avg trade size ≥ 2x 7d | follow, 4–24h | quote_volume, trades | explored 2026-12-09 (`big_trade_size`): follow negative (t −2.4 @4h) — dead; small-size frenzy fade 2026-12-09 (`retail_frenzy_fade`): fade −157 bps, follow +118 bps but t 1.3 on 102 days — inconclusive, sign reversed |
| X1 | **Flow–price divergence (absorption)** — a patient passive trader absorbs one-sided taker flow | 24h taker buy share ≤ 46 % while price rises ≥ 2 % vs BTC | follow price, 4–24h | taker_buy_quote_volume, close | explored 2026-12-09 (`absorption`): follow −23 bps, t −3.4 — dead |
| X2 | **Relative strength under stress** — coin-specific demand that survives a BTC shock | BTC 24h ≤ −5 %, coin ≥ +5 % vs BTC | follow, 24h | close, btc_close | explored 2026-12-09 (`btc_shock_resilience`): t −0.9 — dead |
| W1 | **Informed wallets (HL only)** — addresses with skill trade ahead of the crowd | wallet_markout flags, top-100 positions changes | follow, 5m–24h | HL trades, positions | ledger: wallet_follow (forward, negative so far) |
| L1 | **Upbit KRW listing pump** — Korean retail chases a one-off attention shock | `ann_kind` upbit_krw_listing | short from HH:11, 1–7 d | ann_*, UNIVERSE all | see counterparty_map.md / hypotheses.md (`ann_krw_listing_fade`) |
| L2 | **New perp short supply** — hedgers / unlock holders can short only after the perp launch | `listed_days` crosses 1 | short, 1–7 d | listed_days, UNIVERSE all | see hypotheses.md (`new_perp_fade`) |
| L3 | **Delisting forced sellers** — holders must exit before the Binance deadline | `ann_kind` binance_delist / binance_futures_delist | short, 1–7 d | ann_* | see hypotheses.md (`ann_delist_follow`) |
| L4 | **Upbit caution designation** — Korean holders leave a flagged coin | `ann_kind` upbit_caution | short, 1–7 d | ann_* | not testable: 8 events in the explore window; with Upbit delistings (`upbit_warning_exit`, 2026-12-09): 6 events / 4 coins — forward only |
| R1 | **Retail clientele** — retail-held coins carry a lottery premium | 28d weekend share of volume (cross) | short retail coins, 3–7 d | quote_volume | explored 2026-12-09 (`xs_retail_clientele`): t 1.0 — weak |
| A2 | **Anchoring to the recent high** — breakeven sellers near the high slow the move | close / 90d high (cross) | follow, 3–7 d | close, high | explored 2026-12-09 (`xs_high_anchor`): t 1.33 — weak |
| L6 | **Binance retail-channel / spot notices, sell the news** — airdrop and Alpha holders exit into new Binance liquidity | `ann_kind` binance_listing_other | short, 1–7 d | ann_*, UNIVERSE all | see counterparty_map.md (`binance_access_follow`: long side −2572 bps @7d; short-side same-age excess +1571 bps, t 5.4, but 2025 only); pooled with L5/L7 as REGIME 2025 file `binance_listing_exit_fade` (2026-12-10): t 4.2, e 20.2, 49 events (< 50, not eligible), HL subset excess ≈ 0 at 1–3d |
| L7 | **Airdrop supply** — zero-cost-basis recipients sell | `ann_kind` binance_launchpool on an existing perp | short, 1–7 d | ann_* | `airdrop_supply_fade`: 24 events, years 1/2 — too few |
| L8 | **Vesting cliff** — 6/12-month unlocks after TGE | perp age crosses 180 / 365 d | short, 1–7 d | listed_days | `unlock_cliff_fade`: same-age excess ≈ 0 = placebo ages — dead |
| P1 | **Nominal price illusion** — retail overpays for coins with a tiny unit price | log unit price (cross) | short cheap coins, 3–7 d | close | explored 2026-12-10 (`xs_unit_bias`): t 1.2, long leg only — weak |
| R2 | **Retail ticket size** — small-account flow overprices its favourites | volume-residualised avg trade size (cross) | short small tickets, 7 d | quote_volume, trades | explored 2026-12-10 (`xs_retail_ticket`): t 0.9 — dead |
| P2 | **Pump-group footprint** — organisers distribute after coordinated bursts | 7d max/mean hourly volume (cross) | short spiky, 3 d | quote_volume | explored 2026-12-10 (`xs_pump_footprint`): t ≤ 0 — dead |
| C5 | **Stock of leverage vs liquidity** — big leveraged books in thin coins get deleveraged | OI_usd / daily volume (cross) | short crowded, 3 d | oi_usd, quote_volume | explored 2026-12-10 (`xs_leverage_crowding`): sign reversed (t −0.9 follow) — dead |
| L5 | **Spot listing, sell the news** — early holders sell into new Binance spot liquidity | `ann_kind` binance_spot_listing | short, 1–7 d | ann_* | see hypotheses.md (`ann_spot_listing_fade`) |

HL-only mechanisms (W1, liquidation prices from `positions`, HL funding every hour) cannot be screened on Binance
history; they are tested forward by the signal ledger. Prefer mechanisms that the screen can test on years of data.
