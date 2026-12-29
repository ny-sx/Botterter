# Wiki index

Shared memory for research agents. **Read this first, then grep `wiki/` for your idea before testing it.**
One short line per page: `- [title](path) — status — one-line takeaway`. Numbers live in the pages.

## Markets
- [Hyperliquid](markets/hyperliquid.md) — reference — fees, funding, limits, data quirks (HL lane stopped since 2026-12-23)
- [HL builder-code fills](markets/hl_builder_fills.md) — data — retail flow by front-end app; 4 builders since 2025-12; first test (R10 fade) dropped
- [moomoo証券 (US equities)](markets/moomoo.md) — reference — US stocks only, costs and data caveats (lane paused since 2026-12-22)
- [MT5 / XM Trading (FX, CFDs)](markets/mt5.md) — reference — bridges, the Python engine and its demo lab, the FX gate (engine and FX research stopped since 2026-12-23)
- [GOLD EA lane](markets/gold_ea.md) — running — MQL5 modules: MT5 tester gate, forward demo, live only by a human; [old plans and reviews](markets/gold_ea_history.md) (not in force); [本番の手順書](markets/gold_live_runbook.md) for the human

## GOLD: where to start
- [Backlog](fx_gold/backlog.md) — queue — untested ideas, ideas on hold, bundle candidates
- [Measured ideas](fx_gold/backlog_done.md) — record, long — grep it before proposing an idea, do not read it whole
- [Technique map](fx_gold/technique_map.md) — checklist — the eight parts of a trade, measured and untested
- [Trader notes](fx_gold/trader_notes.md) — reference — what the human's comments taught
- [Use of the hidden periods](fx_gold/hidden_use.md) — record — whoever looks at hidden days adds a line, no results
- [Bundle v1](fx_gold/bundle_v1.md) — running, record only — 12 modules frozen on 2026-12-27, first look 2027-03-29, nothing in between

## GOLD: modules on the forward demo (12, state of 2026-12-29)
- [gold_level_break_hv](fx_gold/gold_level_break_hv.md) — M5 break of a $50 / H1 swing / prior-day level while volatility is high
- [gold_level_break_vol_be75](fx_gold/gold_level_break_vol_be.md) — M5 break of a $50 / H1 level on a busy bar, H4 trend, break-even exit at 75 % (replaced gold_level_break_vol)
- [gold_round_asia](fx_gold/gold_round_asia.md) — M5 close through a round $50 in Asian hours, both sides
- [gold_asia_follow](fx_gold/gold_asia_follow.md) — 10:00 server, with the Asian net move, up to 8 h
- [gold_asia_impulse](fx_gold/gold_asia_impulse.md) — with a one-hour move beyond 1 sigma at 03-07 server time
- [gold_h1_bb_follow_h](fx_gold/gold_h1_bb_follow_h.md) — first H1 close outside the Bollinger band, followed for up to 6 h, break-even exit (replaced gold_h1_bb_follow)
- [gold_kama_vol](fx_gold/gold_kama_vol.md) — M15 close 0.5 ATR beyond KAMA on a busy bar
- [gold_psar_vol](fx_gold/gold_psar_vol.md) — M15 Parabolic SAR flip in the H4 trend on a busy bar
- [gold_bb_reentry](fx_gold/gold_bb_reentry.md) — M15 close back inside the Bollinger band towards the H4 trend; works in 2026 only
- [gold_lowvol_fade](fx_gold/gold_lowvol_fade.md) — M5 fade of a Bollinger 2.5 sigma close in quiet hours; works in 2026 only
- [gold_week_stretch](fx_gold/gold_week_stretch.md) — M15 close 1.5 / 2 / 2.5 sigma from the one-week mean, followed overnight
- [gold_slow_pool](fx_gold/gold_slow_pool.md) — seven slow follow signals in one module, overnight, break-even exit

## GOLD: modules not on the demo (do not retry the same rule)
- [gold_level_break_vol](fx_gold/gold_level_break_vol.md) — passed, replaced on 2026-12-24 by its break-even version
- [gold_h1_bb_follow](fx_gold/gold_h1_bb_follow.md) — passed, replaced on 2026-12-24 by gold_h1_bb_follow_h
- [gold_h1_stair](fx_gold/gold_h1_stair.md) — gate failed 2026-12-29 — four H1 bars with higher highs and lows on the D1 side
- [gold_h4_pause](fx_gold/gold_h4_pause.md) — gate failed 2026-12-29 — break of an H4 inside bar on the D1 side
- [gold_night_long](fx_gold/gold_night_long.md) — gate failed 2026-12-29 — long overnight after an up day
- [gold_slow_break](fx_gold/gold_slow_break.md) — gate failed 2026-12-25 — 5 / 10-day channel breakout, up to 3 days
- [gold_absorption](fx_gold/gold_absorption.md) — gate failed — busy bar that takes the previous low and closes high, H4 trend
- [gold_bb_vol_break](fx_gold/gold_bb_vol_break.md) — gate failed — first close outside the Bollinger band on a busy bar, H4 trend
- [gold_flow_imbalance](fx_gold/gold_flow_imbalance.md) — gate failed — signed tick volume on a busy bar, H4 trend
- [gold_hour_orb](fx_gold/gold_hour_orb.md) — gate failed — break of the first M15 bar of each hour
- [gold_ichimoku_tk](fx_gold/gold_ichimoku_tk.md) — gate failed — tenkan / kijun cross outside the cloud, H4 trend
- [gold_macd_vol](fx_gold/gold_macd_vol.md) — gate failed — MACD histogram flip on a busy bar, H4 trend
- [gold_round_break](fx_gold/gold_round_break.md) — gate failed — close beyond a $50 / $100 number all day (the Asian version passed)
- [gold_trend_extension](fx_gold/gold_trend_extension.md) — gate failed — first 2-ATR extension followed in the H1 trend
- [gold_trend_overshoot](fx_gold/gold_trend_overshoot.md) — gate failed — 2-ATR overshoot faded in the H1 trend direction
- [gold_week_vwap](fx_gold/gold_week_vwap.md) — not gated — busy bar through / off the week VWAP
- [gold_dual_rsi_fade](fx_gold/gold_dual_rsi_fade.md) — not gated — the human's M1 + M5 RSI fade; too few trades, sensitive to the threshold
- [gold_asia_breakout](fx_gold/gold_asia_breakout.md) — not gated — Asian range broken at the London open; one test, one trade a day
- [gold_round_asia_h](fx_gold/gold_round_asia_h.md) — not gated — gold_round_asia held 180 min: no real difference
- [gold_level_break_vol_x](fx_gold/gold_level_break_vol_x.md) — not gated — other stops / targets: better in Python, worse in the tester
- [gold_level_break_vol_on](fx_gold/gold_level_break_vol_on.md) — not gated — the same entries held overnight: no better than intraday
- [gold_h15_be_20261224](fx_gold/gold_h15_be_20261224.md) — not gated — 1.5x holding time and break-even exit on two modules
- [gold_session_orb](fx_gold/gold_session_orb.md) — failed in Python — London / NY 30-minute opening range
- [gold_trend_pullback](fx_gold/gold_trend_pullback.md) — failed in Python — M5 dip to EMA20 in the H1 trend

## GOLD: studies and tests (closed: do not repeat with other numbers)
On hold, one unchanged look each about 2027-03:
- [Triangle](fx_gold/prereg_20261226_triangle.md) — on hold — break of a line that capped the price; two pass lines missed narrowly
- [Recent past only](fx_gold/prereg_20261227_recent.md) — failed — rules chosen on the last weeks and chosen again: 0 R since 2025; one look planned

How research and the bars work:
- [old_years_20261224](fx_gold/old_years_20261224.md) — the modules on 2015-2020: fast ones made nothing, slow trend following did
- [prereg_20261228_robust_gate](fx_gold/prereg_20261228_robust_gate.md) — in force — new ideas must be stable instead of high; up to 364 days on the demo
- [prereg_20261227_funnel](fx_gold/prereg_20261227_funnel.md) — how strict each gate condition is; short windows mostly measure luck; two "who loses" ideas failed
- [prereg_20261227_design](fx_gold/prereg_20261227_design.md) — why a bundle is judged on new days instead of single modules
- [external_review_20261225](fx_gold/external_review_20261225.md) — another AI's review checked: the modules bet on movement in either direction; at most 3 live modules
- [prereg_20261225](fx_gold/prereg_20261225.md) — form of a preregistration to reuse (the eleven outside ideas)
- [roadmap_20261223](fx_gold/roadmap_20261223.md) — finished — plan of 2026-12-23 (exits, releases, screen, overnight, silver)

Exits, sizing, management:
- [early_exit_20261224](fx_gold/early_exit_20261224.md) — failed — 28 early cuts / early profits and letting winners run
- [hold_through_releases_20261225](fx_gold/hold_through_releases_20261225.md) — failed — keeping positions through US releases
- [prereg_20261227_small_target](fx_gold/prereg_20261227_small_target.md) — failed — small targets and wider stops
- [prereg_20261228_exit_judgement](fx_gold/prereg_20261228_exit_judgement.md) — failed — a score for each trade, exits at chart levels; weak lead for size: the day after a quiet day
- [prereg_20261228_double_entry](fx_gold/prereg_20261228_double_entry.md) — failed — a second position when another signal is lit
- [prereg_20261229_hours](fx_gold/prereg_20261229_hours.md) — failed — the 12 modules only in their good hours
- [prereg_20261227_sides](fx_gold/prereg_20261227_sides.md) — failed — longs and shorts chosen apart; both sides offset each other

Entries, patterns, filters:
- [prereg_20261226_zones](fx_gold/prereg_20261226_zones.md) — failed — horizontal zone, then rejection candle, then indicator
- [prereg_20261226_patterns](fx_gold/prereg_20261226_patterns.md) — failed — 10 chart patterns x timeframes; breaks beat bounces, the shape adds little
- [prereg_20261226_combo](fx_gold/prereg_20261226_combo.md) — failed — capped lines / triangles added to gold_slow_pool and be75
- [prereg_20261226_pullback](fx_gold/prereg_20261226_pullback.md) — failed — the human's trend dip buying in 72 forms, and six untested techniques
- [prereg_20261226_volume](fx_gold/prereg_20261226_volume.md) — failed — 17,556 volume / indicator conditions, as many hits as chance
- [prereg_20261226_bundle](fx_gold/prereg_20261226_bundle.md) — failed — bundles of rare rules picked for a high win rate
- [prereg_20261227_trade_review](fx_gold/prereg_20261227_trade_review.md) — failed — near misses reviewed trade by trade; how to do such a review
- [prereg_20261227_wait_indicators](fx_gold/prereg_20261227_wait_indicators.md) — failed — waiting for indicators, other views, a bundle of strict versions
- [prereg_20261229_reeval](fx_gold/prereg_20261229_reeval.md) — closed — 69 near misses against the new bar: about as many pass as by luck
- [prereg_20261228_human_eye](fx_gold/prereg_20261228_human_eye.md) — not shown — the human's eye on 160 hidden charts
- [prereg_20261229_ai_eye](fx_gold/prereg_20261229_ai_eye.md) — not shown — the AI's eye on 320 hidden charts

Outside gold's own prices:
- [world_survey_20261225](fx_gold/world_survey_20261225.md) — failed — eleven ideas from options, COT, rates, ETF flows, other markets; data warnings
- [cross_asset_20261224](fx_gold/cross_asset_20261224.md) — failed — dollar, stocks, silver as filters
- [other_markets_20261225](fx_gold/other_markets_20261225.md) — slow_pool / week_stretch rules on 49 other markets: no better than random
- [prereg_20261227_transfer](fx_gold/prereg_20261227_transfer.md) — failed — the 12 modules adjusted to 26 XM markets
- [fomc_text_prereg_20261226](fx_gold/fomc_text_prereg_20261226.md) — failed — wording of Fed statements
- [fomc_minutes_speeches_prereg_20261226](fx_gold/fomc_minutes_speeches_prereg_20261226.md) — failed — wording of minutes and chair speeches

## Other XM markets (Python research only)
- [Nikkei 225 ideas](jp225/ideas.md) — running since 2026-12-28 — queue and results; [data and design](fx_gold/jp225_data_design_20261227.md)
- [Major currencies ideas](majors/ideas.md) — running since 2026-12-29 — queue and results; [data and design](fx_gold/fx_majors_design_20261228.md)
- [xm_symbols_20261226](fx_gold/xm_symbols_20261226.md) — survey — which XM markets fit daily AI research
- [oil_prereg_20261226](fx_gold/oil_prereg_20261226.md) — failed — crude oil, ten rules on stocks, rigs and positions
- [tech_markets_prereg_20261226](fx_gold/tech_markets_prereg_20261226.md) — failed — trend pullbacks and breakouts on 39 markets
- [trend_wide_prereg_20261227](fx_gold/trend_wide_prereg_20261227.md) — failed — slow trend following over 34 markets as one portfolio

## Methods
- [Backtesting & gate](methods/backtesting.md) — reference — timing, costs, WFO, DSR, known biases
- [Scanners](methods/scanners.md) — reference — the 13 scanners, caveats, and the inbox workflow
- [Discovery](methods/discovery.md) — reference — screen hypotheses on 3y Binance history (explore free, confirm once against a fixed bar e ≥ 20), forward ledger on HL (e-values, e-BH), sequential paper, funnel
- [Event runtime](methods/event_runtime.md) — reference — minute-scale paper event bots (phase 3a) and their pre-registered evaluation
- [Hypothesis library](methods/hypothesis_library.md) — reference — mechanisms (who loses) to draw hypotheses from, with test status
- [Counterparty map](methods/counterparty_map.md) — reference — start from who pays (five questions, MECHANISM memo); map 1 = listing/delisting events (L1–L5); map 2 (2026-12-18) = venue rules, rule-first entry + boundary (published rules only, never defects / manipulation), candidates VR1–VR7
- [Fast lane](methods/fast_lane.md) — reference — live under a $25 lane loss budget before the gate (human decision 2026-12-15): rules, evidence rule, bots (P6)
- [Live lifecycle & safety](methods/live_safety_and_lifecycle.md) — reference — survey #5-#9 (2026-12-16): 50 % haircut + CUSUM monitor, hibernation, portfolio layer, `botterter tca`, venue watch (API wallet expiry, delistings, OI caps), human-only actions
- [Combination family](methods/ml_discovery.md) — reference — composite of weak cross hypotheses (fixed member rule) and LightGBM combiner with a pinned frozen model (human decision 2026-12-16): `botterter ml check|train`
- [Cross-domain adoptions](methods/cross_domain_adoptions.md) — reference — 2026-12-17: equity live monitor / hibernation / re-validation / reviewer, paper e-values, eq TCA; HL factor forward watch (hl_lead), broader sweep with BH q, gate market alpha
- [Execution lane](methods/execution_lane.md) — reference — 2026-12-17: passive quotes simulated on the real HL book / tape (`botterter quotesim`, measurement only), forward e-BH leads; stage 2 (live quoting bot) = human decision
- [Carry measurement](methods/carry.md) — reference — 2026-12-17: hedged HL short funding and the HL − Binance funding spread (`botterter carry`); input for the spot-leg / second-venue decisions
- [Equity research](methods/equity_research.md) — procedure — moomoo domain: eq screen / eq backtest, alpha vs SPY, shorts allowed (since 2026-12-15), who pays in US stocks
- [Wallet forensics](methods/wallet_forensics.md) — procedure — W2: find a winning HL wallet's *trigger* with `research/wallet_forensics.py`, then screen it on Binance; usable from ~2027-01-20

## Edges (live / paper / candidate)
- GOLD: the modules on the forward demo above. Other domains: none
- [ann_krw_listing_fade: next step](decisions/ann_krw_next.md) — decision material of 2026-12-09 for the human (HL lane, stopped)

## Failed / rejected ideas
- [fx_index_dip_buy](failed/fx_index_dip_buy.md) — rejected 2026-12-20 — FX: 指数CFD 9本の押し目買い（RSI14 が低い日から数日買い、逆ボラ配分、買いのみ）。OOS +74 %（レバレッジなし）、SR 0.49、DSR 0.62、5/6 期間、直近1年 +9.1 %、401 回だが、ランダム売買比較 p 0.054 で不合格。ゲートは指数 CFD のスワップを課金しておらず（年 3 % 前後の負担）実際はさらに弱い
- [bf_attention_herding_fade](failed/bf_attention_herding_fade.md) — rejected 2026-12-19 — HL ビルダー約定（アプリ個人）の注意集中（ユーザーシェアの急増）をショート、5日保有、gate-direct（option a）。OOS −9.5 %, SR −1.94, DSR 0.13, 4窓中1窓, コスト2倍 −13.3 %, 対BTCアルファ −0.08。注意が集まった銘柄はむしろ上がった
- [eq_accruals_ls](failed/eq_accruals_ls.md) — rejected 2026-12-16 — 米国株 E10 アクルーアル long-short（未確認: confirm e 0.89）。alpha +25 %/10年, alpha SR 0.21, DSR 0.76, holdout +21 %; sign-flip p 0.14, 4/6 windows で FAIL
- [eq_ml_shortflow_21d](failed/eq_ml_shortflow_21d.md) — rejected 2026-12-16 — 米国株 ML（LightGBM、生存者バイアス系の特徴量を除外した短期フロー・決算・ピア特徴量のみ、21日 5/5 long-short）。alpha −0.25, alpha SR −0.15, DSR 0.32, max DD −54 %, 3/6 windows で FAIL（holdout +0.40 のみプラス）
- [eq_announcement_volume_premium](failed/eq_announcement_volume_premium.md) — rejected 2026-12-17 — 米国株 E9 決算前プレミアム（過去の決算日に出来高が膨らんだ銘柄、5日買い、未確認: 探索 t 1.42）。SPY 超過 +0.50, 安定度 0.26, 合格確率 0.80 だが、最大下落 −33 %、コスト2倍で −0.10、4/6 期間、直近1年 −4.9 % で FAIL
- [eq_vol_managed_etf](failed/eq_vol_managed_etf.md) — rejected 2026-12-18 — 米国株 eq_timing：セクターETF 8本のボラティリティ管理の「減らす部分」だけを空売りする上乗せ（人間承認のゲート直行、未確認）。SPY 超過 +0.16/10年、安定度 0.32、合格確率 0.85、5/6 期間・直近1年・コスト2倍はプラスだが、符号反転 p 0.13 と生の最大下落 −28.7 %（空売り上乗せの形が原因）で FAIL
- [pump_signature_short](failed/pump_signature_short.md) — rejected 2026-12-15 — implements `minute_pump_signature_short` (confirm #2 PASSED, fixed bar). HL OOS +35.1%, SR 2.0, 4/4 windows, costs×2 +29.6%, but DSR 0.23 and 45-day holdout −5.2%; Binance 2.5y −9% (2025 −24%/−24%). The 1h translation (+8% hour on 2.5x volume) is not the minute burst; the hypothesis stays forward-tracked.
- [xs_volume_shock_follow](failed/xs_volume_shock_follow.md) — rejected 2026-12-12 — gate-direct (unconfirmed) attention factor, 7d follow. HL OOS +3.8%, SR 0.80, DSR 0.08, sign-flip p 0.24 (4 months too short). Binance 2.5y +172% (6/6 windows), but the post-explore windows shrank to +10% / +6% per 5 months: real but decaying.
- [xs_reversal_3d](failed/xs_reversal_3d.md) — rejected 2026-12-07 — 3-day XS reversal. Passed the old gate (+17.9%), but with a point-in-time universe and the fixed gate: OOS −0.5%, DSR 0.11, costs×2 −8.4%, 45-day holdout −1.1%, Binance 2.6y −55%. The edge came from today's-universe small caps and one recent regime.
- [funding_carry](failed/funding_carry.md) — rejected — directional funding carry, OOS −63.8%, DD −74%. Extreme-funding coins trend against you. A partial-data dry run had looked like +6.6%.
- [xs_funding_carry_neutral](failed/xs_funding_carry_neutral.md) — rejected — dollar-neutral XS funding carry: funding +6.8% eaten by 5% costs, DSR 0.32
- [fade_pump_top2](failed/fade_pump_top2.md) — rejected — short the top-2 winners vs BTC: OOS −15.2%, DSR 0.38, DD −72%. Wins 63% of trades but squeezes kill it; the reversal edge does not survive concentration.
- [tsmom_majors](failed/tsmom_majors.md) — rejected — BTC/ETH time-series momentum: OOS −5.7%, SR −0.04, DSR 0.17. IS +43%, but the best lookback keeps changing, so WFO picks the wrong one.
- [fx_us_preholiday](failed/fx_us_preholiday.md) — rejected 2026-12-21 — FX: 米国指数 CFD 3 本を米国の祝日前の最後の営業日だけ買う。OOS +3.2 %（レバレッジなし）、SR 0.13、DSR 0.68、5/6 期間、369 回、ランダム売買比較 p 0.005 だが、コスト 2 倍で −11.3 %、直近1年 −0.08 % で不合格（1 回 約 15 bps の値上がりをスプレッドとスワップ 約 12 bps が食う）
- [fx_btc_breakout](failed/fx_btc_breakout.md) — rejected 2026-12-23 — FX: BTCUSD の CFD を高値更新（20 / 55 日）で買うだけの順張り。OOS +1984 %（12 年、レバレッジなし）、SR 1.14、DSR 0.999、71 回だが、直近1年 -6.27 % と 4/6 期間で不合格。利益の大半は 2020 年ごろまで

## Sources
- [Qiita Advent Calendar 2026 botter](sources/qiita_advent_2026.md) — read 2026-12-12 — 21 articles checked against our record; one new screen (`funding_spike_follow`, dropped); maker-fill adverse selection and placebo-date ideas; S2-22 quarterly anomaly pending
- [Edge-source survey of botters (report 2026-12-15)](sources/edge_report_2026-12-15.md) — read 2026-12-15 — 10 ideas checked against our record: funding×OI, naive MM and carry not adopted (dead); HL constants ledger written; mark–oracle dead; H1b, W3 and W4 pre-registered for `positions`; do-not-re-propose index added to hypotheses.md
- [Worldwide automated-trading survey (2026-12-16)](sources/global_survey_2026-12-16.md) — read 2026-12-16 — system-level proposals to the human (composite lane, parameter ensembles, after-tax routing, backfillable data, base yield, lifecycle, portfolio layer, cost, safety); nothing adopted; agents may use parameter ensembles now
- [nomi_po4 2026-12 (X + note)](sources/nomi_po4_2026-12.md) — read 2026-12-15 — "take over watched wallets' edges" → W2 wallet forensics adopted; oracle-lag, backrun and liquidation ideas already covered or out of scope; exploration returns are falling

## Logs
- [Screened hypotheses](hypotheses.md) — one line per hypothesis: mechanism, best exploration, decision
- [Research log](research_log.md) — dated notes per agent run, incl. quick checks that never reached the gate
<<<<<<< HEAD
=======
- [gold_h1_bb_follow_h](fx_gold/gold_h1_bb_follow_h.md) — 2026-12-24, GOLD gold_h1_bb_follow entries with holding 240 / 360 min x break-even exit; tester 2026-03..09 +13.2 R / 125 (today +11.7 R / 124), 2025-09..2026-03 +2.6 R / 130; gate job 23
- [gold_round_asia_h](fx_gold/gold_round_asia_h.md) — 2026-12-24, GOLD gold_round_asia held 180 instead of 120 min; one year +99.2 R against +95.6 R, not gated (no real difference)
- [GOLD horizontal zones 2026-12-26](fx_gold/prereg_20261226_zones.md) — human's idea: zone, then a rejection candle, then an indicator; 0 of 16 cells passed, the zones beat shifted places in 2015-2020 only
- [GOLD ascending triangle 2026-12-26](fx_gold/prereg_20261226_triangle.md) — human's chart: break of a line that capped the price; 72 settings tuned, the chosen one +0.38 R / 149 since 2025 but two pass lines missed narrowly: on hold until about 2027-03
- [GOLD chart patterns 2026-12-26](fx_gold/prereg_20261226_patterns.md) — human's request: 10 patterns x 4 timeframes x 11 break / bounce judgements x 2 exits; 0 of the 3 chosen passed; breaks beat bounces, longer bars beat shorter ones, the shape adds little
- [GOLD volume and indicators 2026-12-26](fx_gold/prereg_20261226_volume.md) — human's request: 19 volume and 37 indicator conditions, alone, in pairs and learned together, on line breaks, patterns, gold_slow_pool and be75 (17,556 combinations); 0 passed, as many good-looking ones as chance gives; nothing on 49 other markets either; compare inside era x side, not inside a quarter
- [GOLD: design of the search itself 2026-12-27](fx_gold/prereg_20261227_design.md) — human's request, five sessions discussed it: judge an equal bundle of 5 kinds of bets only on prices after a freeze date, not single modules; component checks with rules fixed before; even the bundle needs years when its edge is modest; a proposal, nothing changed
- [GOLD: longs and shorts apart 2026-12-27](fx_gold/prereg_20261227_sides.md) — human's idea, 0 of 5 passed: choosing, shaping or dropping a side apart does not beat both sides together; net of the market the shorts of bundle v1 are about as good as its longs and offset them (weekly corr -0.3)
- [GOLD の束 v1](fx_gold/bundle_v1.md): 2026-12-27 に固定した 12 本の束。12-28 の週から採点（記録だけ）、初回の判定は 2027-03-29
- [GOLD の基準の厳しさ](fx_gold/prereg_20261227_funnel.md): 2026-12-27 の見直し。関門ごとの本物と偽物の通過率、短い期間の条件 2 つは運の方が大きい。「損をする人」の案 2 つは不合格
- [GOLD modules on other XM markets 2026-12-27](fx_gold/prereg_20261227_transfer.md) — human's idea: the 12 modules adjusted (clock, bar length, round step, costs) to 26 markets incl. BTC / ETH: 412 versions, 2 BTC pairs kept, both failed the one confirmation; before costs almost nothing; gold's own idle time measured (26.5 % of its open hours)
- [GOLD rebuilt on the recent past 2026-12-27](fx_gold/prereg_20261227_recent.md) — human's idea: choose rules on the last weeks only, trade, choose again; 13 / 4 weeks made 0.000 R since 2025, shorter windows are worse, re-tuning slow_pool and be75 lost to leaving them alone
- [GOLD: near misses reviewed trade by trade 2026-12-27](fx_gold/prereg_20261227_trade_review.md) — human's request: 108 trades of 4 near misses looked at on charts, 14 ideas to wait, skip, leave or enter again counted on 2015-17 + 2024; 2 confirmed once on the other years, 0 passed; waiting loses more winners than losers; how to do such a review again
- [GOLD: waiting for indicators, other views, a bundle of strict versions 2026-12-27](fx_gold/prereg_20261227_wait_indicators.md) — human's request: 38 waiting signals and 21 views (other markets, rates, calendar, place) on 4 near misses, 502 versions: signals no better than waiting the same time without them; 0 of 3 confirmed; 8 strict versions as one bundle: a little better than the four rules, not beyond chance (t 0.76), acts like 4 of 8
- [GOLD: small targets and wider stops 2026-12-27](fx_gold/prereg_20261227_small_target.md) — human's idea: 1 in 5 stopped trades would have won with a 3x stop, but the bigger losses cancel it (14,560 stops, difference 0.00); small targets raise the win rate and shorten losing runs but cut the total; exits 0 of 2, 7 new small-target entries 0 of 7
- [GOLD: chance of each trade, chart levels for exits 2026-12-28](fx_gold/prereg_20261228_exit_judgement.md) — human's two ideas: a 15-item score does not tell winners from losers (win rate 50 % in every third), stops / targets at swings, lines and Fibonacci no better than any line at the same distance (64 forms); 0 of 3 passed; a weak lead for size: trades after a quiet day
- [GOLD: second position when another signal is lit 2026-12-28](fx_gold/prereg_20261228_double_entry.md) — human's idea on the 12 modules: cloud break alone just missed (t 2.49), two or more of three signals passed (t 3.66, +0.055 R a trade) but in yen at the same drawdown no better than now; the one look at 2021-2023 (9 suitable modules, pass / fail only) FAILED: closed
- [GOLD: the 12 modules only in their good hours 2026-12-29](fx_gold/prereg_20261229_hours.md) — human's idea: bands picked by past win rate or mean R, costly hours dropped, London / New York opens only: 5 of 5 failed (t -0.01 to +0.88, needed 2.7); the best band's win rate falls from 55.7 % to 50.5 % in the next quarter. Closed
- [GOLD: dip buying after a confirmed turn 2026-12-29](fx_gold/prereg_20261229_turn_dip.md) — human's request, rule of an outside page (M5 with H1 and H4, low not renewed + band or line + firm candle, stop beyond the low): failed, beats 17 % of random entries; waiting for the confirmations made it worse on both eras; closed
- [GOLD: the human's own eye on hidden charts 2026-12-28](fx_gold/prereg_20261228_human_eye.md) — 160 past entries of the 12 modules rated "runs" / "doubtful": 85 right (needed 91), not shown; answers stable (16 of 20), a momentum view; a copy of the answers is a weak lead for size (+0.08 R between thirds)
- [GOLD: the AI's eye on hidden charts 2026-12-29](fx_gold/prereg_20261229_ai_eye.md) — 320 past entries of the 12 modules read by the AI as a discretionary trader: 161 right (needed 175), not shown; do not rerun with another prompt or model
- [GOLD: stable instead of high, 52 weeks on the demo 2026-12-28](fx_gold/prereg_20261228_robust_gate.md) — human's decision: a new idea needs 70 % of the random draws (was 90 %), two thirds of its half years above 0 and neighbouring settings with a mean t above 0.5; a version may stay 364 days on the demo (was 120 / 180); evidence from 34,776 rules (+0.012 R a trade against the old bar, expect half) and its weak points
- [GOLD: near misses against the new bar 2026-12-29](fx_gold/prereg_20261229_reeval.md) — human's request: 69 near misses once more, 28 pass, but 26 would by luck after the same selection; 20 are the trades we already have; left: night long after an up day (239), z288, ATR jump, flag (bundle); do not repeat, human decides about the demo
- [GOLD: use of the hidden periods](fx_gold/hidden_use.md) — how often the newest 90 days and 2021-2023 were looked at outside the gate's own count, one line each, no results; whoever looks adds a line
>>>>>>> main
