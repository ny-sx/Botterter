# Wiki index

Shared memory for research agents. **Read this first, then grep `wiki/` for your idea before testing it.**
One line per page: `- [title](path) — status — one-line takeaway`. Keep this index short; details live in pages.

## Markets
- [Hyperliquid](markets/hyperliquid.md) — reference — fees, funding, limits, data quirks
- [HL builder-code fills](markets/hl_builder_fills.md) — data (survey #4, 2026-12-16) — retail flow by front-end app; 4 builders since 2025-12; first test R10 fade dropped (t −1.33, 41 days: little overlap with explore prices); closed_pnl biased up (liquidations not builder-routed)
- [moomoo証券 (US equities)](markets/moomoo.md) — stage 2-4 (research open, paper/live runtime built) — second domain, US stocks only, costs and data caveats
- [MT5 / XM Trading (FX, CFDs)](markets/mt5.md) — stage 1 (data + demo order tests) and the stage-3 engine on a demo account (2026-12-18) — third domain, high-risk lane: bridges to MT5 terminals; one engine runs every strategy on ONE account with portfolio Kelly (leverage per instrument from current vol); FX gate built 2026-12-18 (`botterter fx backtest`)
- [GOLD EA lane (MT5 / XM KIWAMI)](markets/gold_ea.md) — 2026-12-20, human decision: GOLD-only MQL5 EA modules judged by MT5's tester on real ticks, a forward host EA on a KIWAMI demo account, live only by a human; the human's Discord comments feed the GOLD research run ([trader notes](fx_gold/trader_notes.md))
- [GOLD idea backlog](fx_gold/backlog.md) — 2026-12-21, human request: the queue of GOLD ideas each research run screens first (all families), with the status of each
- [gold_trend_overshoot](fx_gold/gold_trend_overshoot.md) — 2026-12-21, GOLD M15 fade of a 2-ATR overshoot only in the H1 trend direction (the human's overshoot-fade method); Python 575 trades +29 R PF 1.09; gate FAIL 2026-12-21 (OOS +17.7 R, holdout -4,579 JPY / 104 trades)
- [gold_trend_extension](fx_gold/gold_trend_extension.md) — 2026-12-21, GOLD M15 follow the first 2-ATR extension from EMA20 in the H1 trend (the breakouts the human skips, comment #3); Python 1,377 trades +62 R PF 1.09; gated (job 2)
- [gold_round_break](fx_gold/gold_round_break.md) — 2026-12-21, GOLD M5 follow a close beyond a $50 / $100 round number (H4 trend option); Python $50+H4 1,037 trades +136 R PF 1.28, every half positive, off-grid placebo -120 R; tester 2024H2 +18.2 R / 127, 2026H1 +30.4 R / 327; gate job 3 FAILED on the holdout (-9,779 JPY / 271 from 2026-07-13)
- [gold_level_break_hv](fx_gold/gold_level_break_hv.md) — 2026-12-21, GOLD M5 break of a $50 / H1 fractal / prior-day level only while M5 ATR(14) > 1.2x its 1-day mean; Python 1,792 trades +120 R PF 1.14, every half positive, 2.75/day; tester 2024H2 -6.3 R / 188, 2026H1 +42.8 R / 240 (matches Python); gate job 4 stopped without a result (tester flake); resubmitted unchanged on the human's request as v0ae80523f831 (tester 2026-03-26..09-21 +16.5 R / 224), gate job 7 PASSED (holdout from 2026-09-23 +8,332 JPY / 128; newest 2 windows +34,707 JPY) -> forward
- [gold_bb_vol_break](fx_gold/gold_bb_vol_break.md) — 2026-12-22, GOLD M5 first close outside BB(20,2) with tick volume > 1.5x its 288-bar median, H4 trend; Python 1,334 trades +76 R PF 1.11; tester 2025-09..2026-03 +20.6 R / 173, 2026-03..09 +6.1 R / 193; gate job 8 FAILED (holdout from 2026-09-23 -4,531 JPY / 19 at vol 2.0; walk-forward 5 of 6, DSR 0.605)
- [gold_psar_vol](fx_gold/gold_psar_vol.md) — 2026-12-22, GOLD M15 Parabolic SAR flip in the H4 trend on a bar with tick volume > 1.2x its 96-bar median; Python 1,032 trades +58.6 R PF 1.13; tester 2026-03..09 +18.1 R / 138 PF 1.35, 2025-09..2026-03 +24.9 R / 126; gate job 10 PASS (holdout +14,777 JPY / 72) -> forward
- [gold_macd_vol](fx_gold/gold_macd_vol.md) — 2026-12-22, GOLD M15 MACD(12,26,9) histogram zero flip in the H4 trend with tick volume > 1.2x; Python 822 trades +45.4 R PF 1.13 (24-30 % overlap with psar_vol); tester 2026-03..09 +16.5 R / 134 PF 1.39, 2025-09..2026-03 +6.1 R / 101; gate job 11 FAIL (holdout -712 JPY / 63)
- [gold_ichimoku_tk](fx_gold/gold_ichimoku_tk.md) — 2026-12-22, GOLD M15 Ichimoku tenkan/kijun cross outside the cloud in the H4 trend (no volume); Python 680 trades +35.3 R PF 1.12, every half positive, but random H4-direction placebos -21..+26 R; tester 2026-03..09 +9.6 R / 110, 2025-09..2026-03 +15.7 R / 110; gate job 12
- [gold_flow_imbalance](fx_gold/gold_flow_imbalance.md) — 2026-12-22, GOLD M15 signed tick volume of its M1 bars beyond +-0.4 / 0.3 on a busy bar (> 1.2x) in the H4 trend; Python 1,224 trades +51 R PF 1.10; tester 2026-03..09 +23.6 R / 160, 2025-09..2026-03 +14.9 R / 158; gate job 13
- [gold_hour_orb](fx_gold/gold_hour_orb.md) — 2026-12-22, GOLD hourly opening range (first M15 of each server hour) broken by a later M15 close with volume and H4; Python 2,054 trades +58 R PF 1.07 (mostly shared with psar_vol / level_break_vol); tester 2026-03..09 +3.8 R / 233, 2025-09..2026-03 +19.4 R / 278; gate job 14
- [gold_lowvol_fade](fx_gold/gold_lowvol_fade.md) — 2026-12-22, GOLD M5 fade of a BB(20,2.5) close while ATR14/ATR288 < 0.9 and ATR > 12 spreads; a 2026-only edge (Python 2024-25 lost); tester 2026-03..09 +14.5 R / 179, 2025-09..2026-03 -14.0 R / 292; gate job 9 PASSED (holdout from 2026-09-23 +5,410 JPY / 99; walk-forward only 1 of 6 windows positive) -> forward
- [gold_level_break_vol](fx_gold/gold_level_break_vol.md) — 2026-12-21, GOLD M5 break of a $50 / H1 fractal level on a bar with tick volume > 1.5x its 288-bar median, H4 trend; Python 965 trades +155 R PF 1.35, every half positive; tester 2024H2 +16.7 R / 187, 2026H1 +24.4 R / 186; job 5 stopped without a result (tester flake); unchanged rules resubmitted as ve4e0663e629b (tester 2026-03-23..09-22 +12.3 R / 178 PF 1.17), gate job 6 PASSED (holdout from 2026-09-22 +24,578 JPY / 96; newest 2 windows +44,467 JPY) -> forward demo since 2026-12-22
- [gold_dual_rsi_fade](fx_gold/gold_dual_rsi_fade.md) — 2026-12-21, the human's M1+M5 RSI / EMA-deviation fade with skips (comment #3), real-tick check only (0.35/day); tester 2025H2 46 trades +8.1 R
- [gold_session_orb](fx_gold/gold_session_orb.md) — 2026-12-20, GOLD M5 London / NY 30-min opening-range breakout; failed 2026-12-21 (Python 2024-26: -23 R, PF 0.96)
- [gold_trend_pullback](fx_gold/gold_trend_pullback.md) — 2026-12-20, GOLD M5 dip to EMA20 in the H1 trend; failed 2026-12-21 (Python 2024-26: -122 R, PF 0.89)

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
- (none)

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
- [Screened hypotheses](hypotheses.md) — one line per hypothesis file: mechanism, best exploration, decision
- [Research log](research_log.md) — dated notes per agent run, incl. quick checks that never reached the gate
