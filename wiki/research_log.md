# Research log

Dated notes per agent run. Newest at the bottom.

## 2026-12-06 (run 20261206-100307)
- **Data**: `candles_1h` / `funding` cover 2026-05-10 → 2026-12-06 (HL 94 coins with bars, 67 with funding). `market_ctx`, 1m `candles`, `l2` and `trades` only start on 2026-12-06, so any 1m, OI or wallet idea is **untestable for now**. Revisit lead_lag / oi_surge / wallet_markout after a few weeks of collection.
- **Gotcha**: `md.index` is `datetime64[us, UTC]`, not ns. `index.asi8 // 3.6e12` silently gives the wrong hours. Use `(md.index - epoch) // pd.Timedelta(hours=1)`.
- **Gotcha (pandas)**: `df[bool_df].stack()` keeps NaN in this pandas version; add `.dropna()` before counting or taking the std.
- Tested `xs_funding_carry_neutral` → REJECTED (OOS +5.6%, SR 0.67, DSR 0.32). The funding spread is real (~+6.8% over 200d IS), but costs (~5%) eat it.
- Tested `xs_reversal_3d` → PASS/paper (OOS +19.2%, SR 2.04, DSR 0.68, DD −8.8%). PnL comes from the **short leg** (fading the top-quintile 72h winners: +42% gross vs long leg −14%), concentrated in pumped small caps. Positive net in both the Aug–Sep rally and the Oct–Dec decline.
- Quick checks that did not reach the gate (scripts in `research/`):
  - HL−Binance funding spread, XS quintiles: price leg −8 bps/24h (t=−0.7), funding +3.6 bps/day → too weak.
  - HL vs Binance 1h basis deviation (vs 72h rolling median): with a 1-bar delay the convergence is ~0–5 bps (|t|<1). With no delay it is +22 bps, so the dislocation closes **within the same hour**. Only sub-minute execution could use it.
  - 1h volume spikes (>5–10× the 72h median, |ret| > 2–5%): no follow-through and no reversal at 4/12/24h (|t|<1.7).
  - XS momentum 24–336h lookback: always slightly negative (i.e. reversal), strongest at 72h.
- **Ideas not done yet**:
  1. A short-only "fade the pump" version of the reversal: short only the top quintile and hedge with BTC/ETH. It isolates the leg that works. This is a new hypothesis, not a tweak, but check overlap with xs_reversal_3d.
  2. Low-turnover funding carry: enter only when the XS funding spread is extreme, and hold longer.
  3. Interaction: reversal conditioned on funding (winners with high funding = crowded longs → stronger fade?).

## 2026-12-06 (run 20261206-180001)
- **Inbox**: 1 picked (138), 38 dismissed (all the inbox rows). Almost every scanner hit (oi_surge, liquidation_proxy, lead_lag, wallet_markout) needs ctx/1m/trades history, which only starts on 2026-12-06, so they are untestable. Funding_divergence, basis and volume_spike hits repeat ideas already checked in the previous run.
- Tested `fade_pump_top2` (short the top-2 trailing winners at 0.5 each, long BTC 1.0) → REJECTED: OOS −15.2%, SR 0.49, DSR 0.38, DD −72%, skew −1.0, kurt 16. Win rate is 63%, but squeezes dominate. **The XS reversal edge needs diversification. Concentrating it into 1–2 names for the $25 live constraint kills it.** IS funding was −15.6% on this book (not decomposed; the BTC hedge leg may also pay).
- Tested `tsmom_majors` (sign of trailing return, BTC+ETH ±0.5) → REJECTED: OOS −5.7%, SR −0.04, DSR 0.17. IS full-period +43%, but WFO picked L72/H72 three windows running and lost in all three. With only ~200d and one big decline, trend evidence is unreliable.
- Quick checks that did not reach the gate:
  - Funding-conditioned fade (`research/chk_fund_rev.py`): among top-quintile 72h winners, shorting the highest-funding name (+163 bps/72h vs BTC, t=0.94) is no better than shorting the lowest-funding name (+188, t=1.18). **Funding level adds nothing to the crowded-winner signal.** Idea 3 from the previous run is closed.
  - HL drift around Binance 8h settlements (`research/chk_settle.py`): 24 hour×sign cells, only one |t|>2.4 (15 UTC, pos funding, +42 bps, n=62). Nothing consistent → noise. Note Binance mostly uses **4h** intervals now (64k rows vs 27k at 8h).
  - New-listing drift: only 5 HL coins were listed after the data start (XTEN, USELESS, PONS, CASHCAT, GRAM), so it cannot be tested.
- **Ideas not done yet**:
  1. xs_reversal_3d with a tail cut: skip names still making new highs in the last 1–6h (squeeze in progress), or cap single-name loss. A new structure, not a param tweak.
  2. Once ~2–4 weeks of `market_ctx` exist: oi_surge "new longs" fade, using OI change as the crowding measure instead of funding.
  3. Pair/stat-arb on 2 highly correlated names (e.g. ETH vs SOL residual reversal). Concentrated and deployable at $25.

## 2026-12-08 (run 20261208-040107)
- **Leads / post-mortems**: no promoted leads, no retired strategies. No strategy gated this run (nothing with evidence to build from; scanner hits are already forward-tested by the ledger).
- **Screened 8 new hypotheses, one per untested mechanism** (F2, F3, F4, C2, C3, C4, B2, B3): all dead. Details in `wiki/hypotheses.md`, raw tables in `research/screens_20261208.txt` and `reports/screens/*_20261208-*.md`. No confirmation attempts (none came close to t ≥ 4; next #1 still needs e ≥ 36).
- **Learned**: on Binance 1m with a 1-bar delay and BTC hedging, the high-frequency "microstructure" mechanisms (premium extremes, settlement flows, taker-flow bursts, 24h-range breakouts) have **gross** markouts within ±5 bps of zero across 15m–24h. They are not "real but too small for costs" — they are absent. Whatever overshoot exists is gone within the first minute. Do not spend more slots on 1m price/flow triggers without a new information source.
- **Learned**: top-trader L/S position divergence (C2) is mildly *wrong-way* at 4h (fade gross +5 bps) and ~0 at 24h: Binance "top trader" ratios are not an informed-flow signal.
- **Data/tooling concern**: `screen` charges every coin the worst HL cost tier (mean_cost = 25.0 bps everywhere, vs 20.2 for liq_overshoot on 12-07). `hl_costs()` reads HL `market_ctx` for the 2 days before *now*, which the research holdout hides, so all coins fall back to the default. This makes screens ~5 bps too pessimistic inside research sessions (no verdict here would change; gross ≈ 0). Needs a human fix in `src/botterter/discovery/screen.py` (e.g. use the latest volume visible before the cutoff).
- **Next mechanisms worth a slot** (prefer slower / structural ones, the fast ones are exhausted):
  1. D2 sector propagation (needs a hand-made sector map in the hypothesis file; 60–240m, follow laggards).
  2. Slow funding/positioning: multi-day cumulative funding or OI-weighted crowding with 1–3 day holds (C1 at daily scale, not hourly), conditioning on price *not* reverting yet.
  3. Event-type ideas with a natural "forced" counterparty: Binance delisting/listing announcements are not in data; a proxy is a coin's volume regime change (30d volume ×5 vs prior 90d) → drift over days.

## 2026-12-09 (run 20261208-180108)
- **Leads / post-mortems**: no promoted leads, no retired strategies, no confirmed hypotheses. No strategy gated: nothing had evidence behind it, and a gate run without evidence only raises the family trial counts.
- **Screened 8 new hypotheses** (one per mechanism, all slower 4–24h variants or new information sources): `btc_diffusion_slow` (D1), `squeeze_exhaustion` (F1 4h), `leveraged_chase` (C1/C4), `crowded_premium_slow` (C1 3d), `volume_regime_shift` (A1, new), `big_trade_size` (I1, new; 1 revision 3x→2x because 44 events was too few), `lottery_fade` (B4, new), `daily_close_chase` (S1). All dropped; no confirmation attempts (best t_day 2.1). Tables in `research/scr_*.txt` and `reports/screens/*_20261209-*.md`.
- **Cost fix works**: mean_cost is now 18.5–20 bps (was 25 for everything on 12-08), after commit 5f73f2f.
- **Learned**: big-move fades (`squeeze_exhaustion`, `leveraged_chase`, `lottery_fade`) all show the same shape: hit rate 55 %+, a large positive median (+17 to +99 bps at 12h) and 65–77 % of coins positive, but the mean is thin and the day-clustered t ≈ 0–2 because a few squeeze days carry huge losses. The reversal after big moves is real "on a typical event", but its left tail makes it unconfirmable as a per-event markout. A strategy would need a tail control (stop or small size on many names), not a sharper trigger. This matches xs_reversal_3d / fade_pump_top2.
- **Learned**: the slow positioning signals carry no price information on Binance: a 3-day sustained premium (gross ≈ 0 both sides) and laggard alts after a BTC hour (gross ≈ 0).
- **Learned**: a jump in average trade size is mildly *wrong-way* (follow −50 bps @4h, t −2.4): big prints on a move mark its exhaustion, not informed flow. Possible fade idea, but only 788 events and the median is negative.
- **Next**:
  1. Big-move fade with a *tail-defining* condition fixed in advance, e.g. fade only if the move has already stalled (no new high in the last 2h) — the squeeze risk is in moves still running. A new mechanism condition (exhaustion confirmed), not threshold tuning.
  2. D2 sector propagation still untested (needs a sector map in the hypothesis file; events() only sees one coin + BTC, so it needs a different screen input — ask a human whether the screen can expose other coins' closes).
  3. Hour-of-day × prior-hour-sign grid (S1 proper) is still untested.

## 2026-12-09 (run 20261209-040108)
- **Leads / post-mortems**: no promoted leads, no retired strategies, no confirmed hypotheses. No strategy gated (nothing with evidence; a gate run without evidence only raises family trial counts). New scanner inbox rows left for the ledger (directional hits are forward-tested automatically).
- **Screened 7 new hypotheses** (1 revision): `absorption` (X1 new: taker flow vs price divergence), `stalled_pump_fade` (B4 + exhaustion filter suggested by the previous run), `retail_frenzy_fade` (B1 via small trade size; rev 1 0.6x→0.8x for event count), `shorts_fight_trend` (C1, premium against a 3d trend), `session_handover` (S1, US→Asia), `btc_shock_resilience` (X2 new), `trade_burst_follow` (A1 hourly, post-hoc from retail_frenzy's follow side, labelled as such). All dropped; best t_day 1.26. No confirmations. Tables in `research/scr_*.txt` and `reports/screens/*_20261209-13*.md`.
- **Learned**: the exhaustion filter ("no new 24h extreme in the last 4h") does NOT fix the big-move fade: median stays strongly positive (+64 bps @12h) but t_day drops to −1.25. The losing tail is not "squeezes still running" — stalled moves re-accelerate too. A tail control would have to be a stop-loss / sizing rule in a strategy, which the per-event screen cannot express.
- **Learned**: 24h taker-flow imbalance against price (absorption) is mildly wrong-way for price-follow and ≈ 0 for fade: Binance taker share at the daily scale is noise for direction.
- **Learned**: retail_frenzy_fade's follow side (+118 bps @12h, 79 % coins, 3/3 years) came from 335 events on 102 days; dropping the trade-size condition (`trade_burst_follow`, 8.4k events) gives t −2.9. Small clustered subsets produce big means; do not chase them.
- **Tooling**: `botterter candidates` crashes with a cp932 UnicodeEncodeError on Windows console output (e.g. "×", "↓" in notes) unless `PYTHONIOENCODING=utf-8` is set. Needs a human fix in `src/botterter/cli.py` (reconfigure stdout to utf-8).
- **State of the search**: 32 hypotheses explored over 3 runs on Binance per-event markouts, none near t 4. Per-coin, BTC-hedged, 4–24h event markouts after ~19 bps taker cost look exhausted for price/volume/flow/premium/OI triggers. **Suggestion for the human**: the remaining promising structure is cross-sectional and portfolio-level (diversified reversal with a tail control), which the event screen cannot test; it would need either a cross-sectional screen mode (events() seeing all coins, which would also unlock D2 sector propagation) or gate runs, which cost trials.
- **Next**:
  1. Wait for ledger promotions (funding_divergence 212 events, volume_spike 163) before spending gate trials.
  2. If the screen gains a cross-sectional input: D2 sector propagation, and XS reversal restricted to stalled names with an equal-risk basket.
  3. HL-only mechanisms via `positions` (liquidation-price clusters of top-100 accounts) once ≥ 4 weeks of positions exist (since 2026-12-07) — ad hoc check only, as a `research/` script, then a strategy if strong.

## 2026-12-09 (interactive, human + Claude): external review "from pattern search to counterparty search"
- **Review checked against the repo** (plan: counterparty map first, listing/delisting events chosen by the human):
  - *Correct*: all 23 screened hypotheses were Binance 1m price/volume/OI/premium/flow triggers; the counterparty was asserted in docstrings, never observed; gross ≈ 0 or tail-carried; 0 confirmation attempts; factor sweep 0/114.
  - *Inaccurate*: "xs_reversal_3d died because ~1 bps net vs 10–20 bps cost". The +1.17 bps/trade was already net; it was rejected for a point-in-time universe (OOS −0.5 %) and regime dependence (Binance 3y −55 %).
  - *Not supported*: "the gate kills weak true edges, make live the experiment". Nothing has reached the gate or a confirmation. Free forward experiments already exist (ledger) and so does the pilot (25 %, $12.5 loss cap). Not implemented.
  - *Deferred*: portfolio-level evaluation of weak, uncorrelated edges (there is no edge to combine yet).
  - *Conflict*: "narrow to fit $500" contradicts the human's 2026-12-09 decision; only "thin / new coins and timed events" was adopted.
  - *Adopted*: five questions per hypothesis → `MECHANISM` memo, required for `--confirm`; edge density column; counterparty map (`methods/counterparty_map.md`).
- **Framework** (human-approved): event horizons up to 7 days with funding, ceil(h/1d)-day batches, `ENTRY = "hourly"`, HL forward frames with `ann_*` / `listed_days` (announcement hypotheses had silently never fired forward), the confirmed horizon measured by the ledger, announcements refreshed by every scan, and `listed_days` for the ~550 extended-universe coins (from bulk_extra.json).
- **Lesson — alt bleed**: a BTC-hedged short of a random alt over 7 days in the explore window earned **+250 bps** on average (+95 bps for old HL coins, +680 bps for coins < 30 days old; `research/chk_base_rate_alt_bleed.py`). Every multi-day short-side event screen is inflated by this base rate. Always compare with same-age alts over the same days (`research/chk_listing_excess.py`) before reading a multi-day short result.
- **Screens (counterparty map 1)**:
  - `ann_krw_listing_fade` is a lead: t 4.1 @7d, and it beats same-age alts by +1315 bps (t 5.5).
  - `new_perp_fade` is the alt-bleed base rate, dropped.
  - `ann_delist_follow` is real but only 1 HL coin, parked.
  - `ann_spot_listing_fade` is weak.
- **Statistics gap found**: for multi-day horizons the screen's predicted sigma (1m vol × √h, measured at the event minute) overstates the 7-day SD about 10× on announcement events, and the e-process can only widen its scale. So multi-day event hypotheses cannot reach a confirmation bar however strong they are. A daily-vol sigma prototype gives L1 explore e 10.6, with placebos 0/20. Not adopted yet (human decision: it changes how confirmations are judged).
- **Next**: human decision on the long-horizon sigma, then (maybe) confirm `ann_krw_listing_fade` @10080 follow. Map 2 candidates: HL liquidation-prone traders (forward-only), Upbit caution (forward-only).
- **Decision (human, 2026-12-09)**: the long-horizon sigma was adopted (daily SD × √(h/1d) × 1.25; tests in `tests/test_screen.py`). `ann_krw_listing_fade` re-explored: e 5.7 @7d (t 4.07). The confirmation is **held**: it would likely fail and spend attempt #1. L1 stays an unconfirmed lead (about 8 HL events a year). Next: map 2 (HL liquidation-prone traders, forward-only until about 4 weeks of `positions` exist).

## 2026-12-09 (run 20261209-101610)
- **Leads / post-mortems**: no promoted leads, no retired strategies, no confirmed hypotheses → no strategy gated (a gate run without evidence only raises trial counts). Scanner inbox (50 new) left to the ledger.
- **Screened 13 new hypotheses** (5 event, 8 cross; 1 bug-fix revision of `xs_session_split` before any result). No confirmation attempts: nothing met the bar. Outputs `research/scr_*.txt`, `reports/screens/*_20261209-19*/20*.md`.
  - Event (counterparty map L4, L6–L9): `upbit_warning_exit` (6 events — untestable), `upbit_usdt_market_fade` (21 events, median excess ≈ 0), `unlock_cliff_fade` (alt bleed: excess = placebo ages), `pair_removal_fade` (untestable: notices have no coin symbol), `binance_access_follow` (sign reversed, see below), `airdrop_supply_fade` (24 events, years 1/2).
  - Cross: `xs_sector_catchup` (D2, dead), `xs_sector_momentum` (dead), `xs_max_lottery` (dead), `xs_attention_decay` (near-miss t 2.81), `xs_session_split` (dead), `xs_high_anchor` (t 1.3), `xs_retail_clientele` (t 1.0).
- **Learned — a 2025 new-token sell-the-news regime**: short young coins after Binance retail-channel / spot-service notices (`binance_listing_other`) beats same-age alts by +1571 bps @7d (t 5.4, 119 events), but 2024 was negative (−442) and 2025 strongly positive (+2443). Airdrop notices (L7) show the same 2025 shape. Plausible structural cause: Binance Alpha (2025) and HODLer airdrops created many zero-cost-basis holders who exit at the Binance spot listing. Not confirmable under "positive in every year"; the confirm year (2025-12..2026-12) would show whether it persists. **For a human**: worth deciding whether a regime-specific mechanism with a dated structural cause may be confirmed on the newest year alone.
- **Learned — the HL problem of listing events**: L1, L6, L7 are strong on the extended Binance universe but have 2–22 events on HL coins, where the effect is weak at 1–3 d. HL lists many new tokens itself, so the forward ledger is the real test; the explore data mostly measures coins we could not have traded.
- **Learned — cross-sectional textbook books on the 95 HL coins stay flat**: sector catch-up, sector momentum, MAX lottery, session split, anchoring and retail clientele all at |t| ≤ 1.3 except attention decay (t 2.8, mostly the short leg, which is the sweep's volume shock + momentum).
- **Data issues**: (1) `binance_delist_other` rows have no symbol (116/121): removal notices list coins only in the body. (2) The long-horizon sigma (daily hedged SD × √(h/1d) × 1.25) was in the working tree when this run started and was committed during it (85f4436; the human held the L1 confirmation in 39daaaa); every screen in this run used it. Under it `ann_krw_listing_fade` explores at e 5.71 @7d. (3) `screen --pending` re-explored `ann_krw_listing_fade` (twice?) and took > 20 min for 3 extended-universe files; run extended-universe files one by one in the background.
- **Next**:
  1. Human decision (L1 is held, CONFIRM pre-registered): whether 2025-regime listing effects (L6/L7) may be confirmed.
  2. If allowed: a post-hoc-labelled `binance_listing_exit_fade` (binance_listing_other + binance_spot_listing + binance_launchpool, short, 7d) with the 2024 failure stated in the docstring.
  3. Fix the pair-removal symbol parsing, then retest L9; Upbit caution remains forward-only.
- **Decision (human, 2026-12-09 evening)**: regime-specific mechanisms with a dated structural cause **may be confirmed on the newest year**. Rule in `agents/prompts/research.md` (confirm step, "Regime exception"): every year since the dated change positive, the earlier failing years and any post-hoc choice (here: the side was flipped from long to short after exploring) stated in the docstring, at most one such confirmation per run. Go ahead with `binance_listing_exit_fade` (Next item 2). Not adopted from the same review: pooling Upbit USDT-market listings with KRW listings (a weaker, different event), and counting explore screens in the gate's DSR N (explore and gate use disjoint data).
