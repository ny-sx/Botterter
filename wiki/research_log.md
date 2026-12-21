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
- **Change (human-approved, 2026-12-09 night, review round 2)**: confirmations now go through a fixed queue (`botterter screen --queue`, `--confirm-next`; rule in config `discovery.queue`, the same numbers as before). New hypothesis files must pre-register `CONFIRM` and `MECHANISM` before their first explore (event and cross). `REGIME` makes "every year positive" apply only to the years since a dated change. Blocked names (config, human-only): `new_perp_fade`, `unlock_cliff_fade`, `ann_delist_follow`, `binance_access_follow` (re-test only as a new REGIME file). The first queue had 0 eligible of 41 files. `ann_krw_listing_fade`: decision material in `wiki/decisions/ann_krw_next.md` (do not pool with USDT-market listings; the "1.6x sigma" claim was not reproduced at 7 d).
- **Change (human-approved, 2026-12-09 night, review round 2, stage 2)**:
  - **Forward watch, evidence only**: `discovery.watch` (config, human-only) lists unconfirmed hypotheses the ledger records on HL as `watch:<name>` (now `ann_krw_listing_fade` @7d, `upbit_warning_exit` @1d). They are never promoted and never count as a confirmation: a confirmation still needs the hidden year and the e-LOND bar. Humans see them in `botterter ledger`; research sessions do not.
  - **Pair-removal coins (Next item 3)**: notice bodies are now read (Binance article detail API, cached in `data/announcement_bodies.json`, at most 30 per run because Binance throttles). First run: 34 of 140 removal notices got coins (191 rows on known coins); the rest fill in over the next runs. `pair_removal_fade` stays **not testable** until the bodies are complete; re-explore it then as a new version.
  - `upbit_warning_exit` stays **not testable** on Binance history (6 events / 4 coins); it is forward-only, now via the watch.
  - `screen --pending` runs extended-universe files last, each in its own process, within `--budget-min` (default 15); files not started are listed.
  - Gate reports show the family's explore screens next to the deflated Sharpe's N (not added to N).

## 2026-12-10 (run 20261209-160107)
- **Leads / post-mortems**: no promoted leads, no retired strategies, no confirmed hypotheses → no strategy gated (same reasoning as the last run: a gate run without evidence only raises the family's trial count). Scanner inbox (50 new: funding_divergence 17, volume_spike 14, ...) left to the forward ledger.
- **Screened 6 new hypotheses** (1 regime event file, 5 cross). 0 confirmation attempts. Outputs `research/scr_pending_20261210a.txt`, `reports/screens/*_20261210-01*.md`.
  - `binance_listing_exit_fade` (the human-approved Next item 2 of the last run; REGIME since 2025-01-01, kinds binance_listing_other + binance_spot_listing + binance_launchpool, short @7d): t 4.22, e 20.2, 76 % hit. **Not eligible: 49 events < 50** (listing_event bar). Pooling added no events: the spot-listing and airdrop notices fall within 7 days of a "new trading pairs" notice on the same coin, so the pool is L6 with a different first date. Not widened. Same-age control (`research/chk_exit_pool_excess.py`): 2025 excess +2181 bps @7d (n 60), 2024 −163; **HL-tradeable subset n 16: excess +114 @7d, −339 @1d, −564 @3d**. So even a confirmation would not give a tradeable HL strategy: the effect lives in Binance-only young coins.
  - Titles checked: `binance_listing_other` in 2024+ is mostly "Notice on New Trading Pairs & Trading Bots Services on Binance Spot" (106) and "Binance Margin Will Add New Pairs" (~30), not retail-channel notices. Events see only `ann_kind`, not the title, so the margin notices (a short-sale-constraint mechanism, Miller 1977) cannot be separated without a new kind label. **For a human**: a `binance_margin_add` kind in data/announcements.py would make that testable.
  - `xs_volume_shock_follow` (post hoc, the sweep's best cell, exact definition): t 3.15, Sharpe 2.24, years 3/3, **e 6.27**. It is the queue's only eligible entry. **Held, not confirmed**, by a rule written in its docstring before exploring (confirm only if explore e >= 10). With e 6 on two years, one hidden year almost surely misses e >= 36 (or 10) and would spend attempt #1. **For a human**: confirm with `screen --confirm-next` if you think attempt #1 is worth spending on it.
  - New cross mechanisms, all dead: nominal price illusion `xs_unit_bias` (t 1.2), retail ticket size `xs_retail_ticket` (t 0.9), pump footprint `xs_pump_footprint` (t ≤ 0), leverage stock OI/volume `xs_leverage_crowding` (sign reversed).
- **Learned**: (1) on the 95 HL coins, 11 cross books built on clientele / attention / positioning mechanisms are now flat (|t| ≤ 1.3) except the volume-shock / attention family (t 2.8–3.2, short leg). The one robust cross-sectional fact in this data is "coins whose attention faded keep bleeding". (2) The listing-event effects (L1, L6, L7) are real on Binance's young coins, but on coins HL actually lists the 1–3 day excess is ≈ 0 or negative. HL lists new tokens fast, so the forward watch on HL is the real test.
- **Process note**: `screen --pending` re-explored `ann_krw_listing_fade` again (unchanged file). Harmless but costs ~5 min per run.
- **Next**:
  1. A human decision on `xs_volume_shock_follow` (eligible, e 6.3, held).
  2. Split the `binance_listing_other` label (margin add vs new trading pairs vs retail channels), then test margin access as a short-constraint mechanism (it needs the label, not a title filter in the hypothesis).
  3. Map 2 (HL liquidation-prone accounts from `positions`) once ~4 weeks of data exist (from about 2027-01-04).

## 2026-12-10 (run 20261209-220107)
- **Leads / post-mortems**: no promoted leads, no retired strategies → no strategy gated. Scanner inbox left to the forward ledger.
- **Announcement space on explore data is nearly exhausted**: untested kinds have too few explore-window events with coins. Pair removals with coins: 2024 = 2, 2025 = 3 (the 321 parsed ones are 2026, i.e. the hidden year); monitoring tags = 4 (all 2026); `binance_alpha` notices are "Alpha and Binance Futures" launches (= L2, blocked); Upbit caution lifted 21. Pair removal and monitoring tags become testable only as forward evidence (or once 2026 leaves the confirm window).
- **Screened 10 new hypotheses** (3 event, 7 cross), all pre-registered. Outputs `research/scr_pending_20261210b.txt`, `reports/screens/*_20261210-07*.md`.
  - `xs_spot_led_momentum` (new, funding_oi): rank(14d return) − rank(7d funding). Explore @7d t 3.10, e 21.7, Sharpe 2.2, years 3/3, both legs +. Score = momentum and −funding in equal parts (uncorrelated; vol-shock ρ 0.29). **Confirmation #1 (the first ever) FAILED**: hidden-year e 1.32, net +44 bps per period (positive, but far below e 10). Frozen.
  - Near-misses not confirmed: `xs_frog_in_pan` (t 2.80), `xs_participation_shock` (t 3.31, e 5.5, held: it is the attention factor again, e < 10).
  - Dead: `round_number_cross`, `xs_quiet_reversal`, `xs_realized_skew`, `xs_weekday_seasonality`.
  - Alt bleed (same-age control, `research/chk_young_excess.py`): `young_attention_exit` (explore e 18.0!, excess −82 bps @7d), `listing_anchor_breakeven` (t 3.03, excess +18 bps @3d).
- **Learned**:
  1. **Explore e roughly halves in log on the one-year confirm window**: e 21.7 on ~2 years went to 1.32 on the hidden year (net still +44 bps). A rough rule: expect confirm log-e ≈ explore log-e × (1 year / explore years), so explore e must be ≳ 100 (strict ~36 needs ≳ 1300) for a pass to be likely. Files with explore e 5–20 will mostly fail; holding `xs_volume_shock_follow` (e 6.3) was right.
  2. **The queue rule cannot see the alt bleed**: two young-coin shorts reached t 3.0 / e 18 on the base rate alone, and `listing_anchor_breakeven` is queue-eligible. Short-side young-coin files need the same-age control before anyone confirms them (for a human: a same-age-excess check in the queue, or block the name).
  3. On the 95 HL coins, the cross books that clear t ≈ 3 are all slow (7d) blends of trend and attention: volume shock, participation shock, frog-in-pan, spot-led momentum (t 2.8–3.3, Sharpe 2.0–2.4). They are likely one weak common factor (alt trend persistence), not four edges.
- **Next**:
  1. A combined trend/attention book (one file, pre-registered) is the natural next cross test, but only if a human accepts that it is post hoc from four near-misses; otherwise stop adding variants of this factor.
  2. Map 2 (HL liquidation-prone accounts from `positions`) from about 2027-01-04.
  3. Pair-removal / monitoring-tag notices: forward evidence only (their coin lists start in 2026).

## 2026-12-10 (run 20261210-040107)
- **Leads / post-mortems**: no promoted leads, no retired strategies, no confirmed hypotheses → no strategy gated (a gate run without evidence only raises a family's trial count). Scanner inbox (50 new, mostly wallet_markout / volume_spike) left to the forward ledger.
- **Data checks before writing files** (no hypothesis spent on them):
  - Binance funding-interval switches (8h → 4h when funding hits its cap) are a dated forced-flow event, but `bn_funding` shows only 4 switches on the bulk coins in 2024-25 → not testable.
  - Perp launches for coins with mature Binance spot (> 180 d, the Miller short-sale constraint without the TGE confound): 12 + 11 events in 2024-25 → too few.
  - `binance_delist_other` = mostly "Notice of Removal of Spot / Margin Trading Pairs" (symbols in the body, see the pair-removal note); `upbit_other` = Upbit "investment caution" notices (유의 촉구), few on HL coins. The announcement space on the explore window stays exhausted.
- **Screened 5 new hypotheses** (2 extended-universe event, 1 HL event, 2 cross), all pre-registered, 0 confirmation attempts. Outputs `research/scr_pending_20261210c.txt`, `research/scr_xs_downside_asymmetry.txt`, `reports/screens/*_20261210-13*.md`.
  - `crash_overshoot_rebound` (new F5): BTC 24h <= -5 %, alt >= 8 points worse → long 1 d: +148 / +96 bps, t 2.54, years 3/3, coins + 80 %, fade negative at every horizon. Consistent sign, but 855 events fall on only 67 days, and the day-level check (`research/chk_crash_days.py`) shows a median crash day of +30 bps gross, with 3 V-shaped days (2025-02-03, 2024-12-20, 2025-10-10) carrying the mean. Not eligible (t < 3).
  - `delist_risk_short` (new L11): old perp, 30d volume first < $3M → short 7 d: +176 / +270 bps, t 2.02, e 5.3, 150 events / 100 coins. Not eligible; the old-coin base rate is uncontrolled.
  - Dead: `monthly_unlock_spread` (self-controlled monthly vesting test, 8k events, t -1.7: no monthly-anniversary effect), `xs_dilution_drift` (90d momentum as a dilution proxy, t 0.7), `xs_downside_asymmetry` (downside-beta premium, t ≈ 0).
- **Queue**: 2 eligible (`xs_volume_shock_follow` e 6.3, `xs_participation_shock` e 5.5, both held), next attempt #2 needs e >= 112. By the last run's rule (confirm log-e ≈ explore log-e / explore years) an explore e of ~10 000 would be needed for a likely strict pass. **No confirmation is realistic from 2-year explore files with t ≈ 2.5-3.5**; spending attempts would only raise the bar.
- **Learned**:
  1. **Self-controlled event design** (emit the event short and a same-coin placebo date long in one file, so the pooled follow mean is half the excess over the placebo) removes the alt-bleed confound without a separate script. Use it for any young-coin calendar idea. With it, monthly unlocks show nothing (gross ≈ -2.5 bps).
  2. In market-wide crashes, the alts that over-fall rebound on most crash days, but the mean comes from a few V-shaped days. It is a tail bet on recovery, not a steady premium, and the weekly cross version (downside beta) has no premium at all.
  3. Old coins drifting into the delisting zone keep falling (+176 bps @7d short), but with t 2 on 150 events it is a lead, not evidence.
- **Next**:
  1. A human decision on the confirm bar: with e-LOND at attempt #2 = 112, no realistic explore result qualifies. Either accept that confirmations are rare, or let near-misses (`crash_overshoot_rebound`, `delist_risk_short`, the trend/attention cross family) collect evidence via `discovery.watch` (human-only config) on HL.
  2. Map 2 (HL liquidation-prone accounts from `positions`) from about 2027-01-04: forward evidence on F5 (crash-day overshoot) from real HL liquidation prices.
  3. Pair-removal / monitoring-tag notices: forward evidence only (their coin lists start in 2026).

## 2026-12-10 (run 20261210-100107)
- **Leads / post-mortems**: no promoted leads, no retired strategies, no confirmed hypotheses → no strategy gated (a gate run without evidence only raises a family's trial count). Scanner inbox left to the forward ledger.
- **Announcement space re-checked**: on coins with a Binance perp, the explore window has only 12 `upbit_other`, 8 `upbit_caution`, 5 `upbit_delist` and 5 `binance_delist_other` events. No futures-side notices (leverage / margin-tier / funding-cap changes) exist in the catalog. Nothing new is testable there before 2026 data leaves the confirm window.
- **Screened 4 new hypotheses** (1 event, 3 cross), all pre-registered, 0 confirmation attempts. Outputs `research/scr_pending_20261210d.txt`, `research/scr_xs_bab_leverage_price.txt`, `reports/screens/*_20261210-190*.md`.
  - `neg_funding_supply_short` (C7: follow the payer of deep negative funding, hedger-supply angle): @3d gross ≈ −18 bps, funding −47 → net −85, t −0.7. Dead.
  - `xs_stress_reversal` (R4, Nagel: reversal only in BTC vol spikes): gross ≈ 0 on 127 active days. Dead.
  - `xs_oi_confirmed_trend` (C8: follow moves made on new OI, fade moves made on closing): t 0.2 @3d. Dead.
  - `xs_bab_leverage_price` (B6: betting against beta only when funding is high): +49 bps per 3 d, Sharpe 1.5, t 1.3, both legs +, fade negative everywhere. The pattern the mechanism predicts is there (≈ +49 active vs ≈ +11 inactive by subtraction from the sweep's unconditional low_beta), but t ≪ 3.
- **Queue**: unchanged, 2 eligible (`xs_volume_shock_follow` e 6.3, `xs_participation_shock` e 5.5), both still held; attempt #2 needs e >= 112.
- **Learned**:
  1. Deep negative funding on Binance carries no price information over 1–7 d: the shorts paying it are not informed sellers ahead of supply, and following them just pays the funding. With the two failed carry strategies, both directions of funding extremes are now dead at the coin level.
  2. On HL coins, conditioning short-horizon (1–3 d) cross-sectional signals on market state (vol spikes, OI flow) does not create gross edge: gross stays ≈ 0, as for the unconditional versions. Only slow (3–7 d) books show anything, and only weakly (BAB t 1.3, attention t 3.2).
  3. The number of fresh, mechanism-backed ideas that can be screened on the 95 HL coins with the current panel fields is running out. The next real gains need new data: HL `positions` (map 2), the 2026 notice bodies (pair removals, monitoring tags), or fields the cross panel lacks (Binance `ls_accounts` / `top_ls_accounts` are in `bn_metrics`, but only `top_ls_positions` reaches event bars and none reach the cross panel).
- **Next**:
  1. For a human: exposing `ls_accounts` (retail account long/short ratio) on event bars and in the cross panel would allow a retail-crowding test (short coins where most retail accounts are long). That is a mechanism with no prior test here, and the data exists from 2024-12.
  2. Map 2 (HL liquidation-prone accounts from `positions`) from about 2027-01-04.
  3. A human decision on whether the held, queue-eligible attention files are worth attempt #2 (needs e >= 112; unlikely).

## 2026-12-11 (run 20261210-160107)
- **Leads / post-mortems**: no promoted leads, no retired strategies, no confirmed hypotheses → no strategy gated. Scanner inbox left to the forward ledger.
- **Screened 6 new hypotheses** (4 event incl. 1 extended-universe, 2 cross), all pre-registered, 0 confirmation attempts. Outputs `research/scr_pending_20261210e.txt`, `research/scr_month_end_marking.txt`, `research/scr_xs_beta_overshoot_reversal.txt`, `reports/screens/*_20261211-01*.md`.
  - New counterparties, dead: grid bots as range liquidity (`grid_range_break`, t 0.7, tail-driven), vol-targeting de-risking (`xs_vol_target_pressure`, sign reversed, t −2.6), month-end NAV marking (`month_end_marking`, self-controlled vs a mid-month placebo, t −0.5).
  - `capitulation_low_long` (UNIVERSE all): event mean +587 bps @3d, median +808, hit 71 %, but batch-clustered t −0.96. **The batch-weighted mean is negative**: single-coin capitulations at a 90-day low keep falling; the positive event mean comes from a few batches where many coins capitulate together (market-wide crash days).
  - `long_flush_rebound` (F1 at days, BTC calm, OI −20 %): +363 / +335 bps @3d, t 1.38, only 110 events (OI history starts 2024-12). Weak but consistent; forward-only.
  - `xs_beta_overshoot_reversal` (post hoc from the capitulation result, stated): +74 bps per 3 d, Sharpe 2.6, t 1.6, 47 active periods, long leg only.
- **Queue**: unchanged, 2 eligible (`xs_volume_shock_follow` e 6.3, `xs_participation_shock` e 5.5), both still held (attempt #2 needs e >= 112).
- **Learned**:
  1. **When event mean and t_day disagree in sign, the events are clustered**: t_day is the mean of batch means, so a big crash day with 40 coins counts once. Read both. Here it separated two mechanisms: market-wide overshoot rebounds (F5), idiosyncratic capitulation does not (it behaves like news, i.e. continues).
  2. Volatility spikes, like volume spikes, are followed by a week of **outperformance**, not de-risking pressure (`xs_vol_target_pressure` fade @7d t 2.0, years 3/3). It is the same attention factor (`volume_shock`, `participation_shock`) seen from a third angle, not a new edge.
  3. Calendar ideas with ~24 dates in the explore window (month-end) have no power under day clustering; only test them if the expected effect is very large.
- **Next**:
  1. Same as the previous runs: the remaining fresh mechanisms need new data. `positions` (map 2, from about 2027-01-04), retail `ls_accounts` in the panel (human), 2026 notice bodies (pair removals, monitoring tags).
  2. F1/F5 (`crash_overshoot_rebound`, `long_flush_rebound`) are consistent in sign but rare; forward evidence via `discovery.watch` (human-only config) is the realistic way to accumulate them.
  3. A human decision on whether the attention factor (now seen in volume, trade count, frog-in-pan, vol spikes) deserves one combined, explicitly post-hoc file and a confirmation attempt.

## 2026-12-11 (run 20261210-220107)
- **Leads / post-mortems**: no promoted leads, no retired strategies, no confirmed hypotheses → no strategy gated. Scanner inbox left to the forward ledger.
- **Announcement space**: the untested `binance_listing_other` templates (margin enablement, new quote pairs, trading-bot services; ~250 notices) carry no coin symbol in `announcements.parquet` (1 margin row in the explore window has one), so they are not testable, same as the pair removals.
- **Screened 5 new hypotheses** (3 extended-universe event, 1 HL event, 1 cross), all pre-registered, 0 confirmation attempts. Outputs `research/scr_pending_20261211a.txt`, `research/scr_listing_day1_absorption.txt`, controls `research/chk_zombie_control.txt`, `research/chk_day1_absorption.txt`, `research/chk_ath_reclaim.txt`.
  - `zombie_pump_fade` (new P3): old (>= 365 d), illiquid (< $5M/day) Binance perps that burst +25 % vs BTC on 8x volume give it all back: short @3d +1089 / +1368 bps, hit 80 %, t 4.8; vs all old coins on the same days excess +1214 bps (t 5.3), control ≈ +60. **The strongest and cleanest effect found so far, and not tradeable for us**: 1 of 69 coins is on HL (our HL universe has 110 coins; only 3 overlap the 554 extended coins). Mostly 2025 (27 of 32 daily-approximation events).
  - `listing_day1_absorption` (new L13): queue-eligible (t 3.68, years 3/3) but confounded. 187 of 238 events are on the short side, so the pooled follow mean is the young-coin bleed; the long side (strong day-1 close) underperforms same-age coins too (−395 bps @7d). **Not confirmed**; human asked to block it.
  - `young_ath_reclaim` (new L12): sign reversed (long −909 bps @3d); the fade lives in the first hours after the wick through the listing high and is gone by the day's close (excess ≈ 0).
  - Dead: `record_short_fuel` (C9, t 0.76, mean mostly funding), `xs_wick_supply` (X3, bar shape, t 0.98).
- **Queue**: 3 eligible (`xs_volume_shock_follow` e 6.3, `xs_participation_shock` e 5.5, `listing_day1_absorption` e 2.8); attempt #2 needs e >= 112. Held, as in earlier runs: the attention files' sibling `xs_spot_led_momentum` already failed attempt #1 with e 1.3, and `listing_day1_absorption` is the bleed.
- **Learned**:
  1. **Self-controlled long/short files must be balanced.** Pooling long and short events cancels a base rate only if the two sides have similar counts; with 187 vs 51 the pooled mean is mostly the base rate. Check the side counts (or run the per-side same-age control) before reading the pooled t.
  2. **The screen's long-horizon e-value is inflated when an event changes the volatility regime**: the sigma comes from the 30 daily returns before the event, and a zombie coin is quiet before its pump, so `zombie_pump_fade` shows e 2.95e4 with t 4.8. The reverse of the KRW-listing problem (sigma too large at the pump minute). For such events, t_day and the controls are the evidence, not e.
  3. **The cleanest anomalies sit in coins HL does not list** (delisting notices L3, zombie pumps P3): the forced or manipulated flows are strongest in the illiquid tail that HL never lists or delists first. Capacity is our advantage only where our venue has the coin.
- **Next**:
  1. For a human: put `zombie_pump_fade` on `discovery.watch` if HL lists old, thin coins that fit it (forward evidence on HL); otherwise keep it as a reference.
  2. For a human: block `listing_day1_absorption` in `discovery.queue.blocked` (alt bleed, like `listing_anchor_breakeven`).
  3. Same as earlier runs: new data is needed for fresh tradeable mechanisms (`positions` map 2 from about 2027-01-04; 2026 notice bodies; retail `ls_accounts` in the panel).

## 2026-12-11 (run 20261211-040107)
- **Leads / post-mortems**: no promoted leads, no retired strategies, no confirmed hypotheses → no strategy gated. Scanner inbox left to the forward ledger (directional hits are forward-tested automatically).
- **Screened 8 new hypotheses** (5 HL event, 1 extended-universe event, 2 cross), all pre-registered, 0 confirmation attempts. Outputs `research/scr_pending_20261211b.txt`, `research/scr_pending_20261211c.txt`, `research/scr_post_pump_attention_exit.txt`, control `research/chk_breakout_control.py/.txt`.
  - New counterparties, all dead: news-crash continuation (`idio_crash_follow`, t −0.6), one-off block seller impact after an hourly delay (`minute_dump_absorption`, t 0.15), Grinblatt–Han capital-gains overhang (`xs_capital_gains_overhang`, t 1.15), within-cohort strength of young coins (`xs_young_cohort_strength`, t −0.2), breakeven supply at the 90d VWAP of old coins (`vwap_breakeven_old`, t 0.5).
  - `thin_pump_fade_hl` answers last run's question for the human: **P3 (zombie pump fade) does not transfer to HL-listed coins**. Only 10 qualifying pumps in two years, and the short lost ~ −970 bps @3d (they kept rising). Do not put `zombie_pump_fade` on `discovery.watch` for HL.
  - `old_coin_breakout` (UNIVERSE all): the pre-registered long lost −664 bps @7d (t −3.4); the short looked strong (t 4.35 @3d). The same-day control shows it is the **alt-season top of 2024-11/12** (142 of 236 events): excess over all old coins on the same days +219 bps @7d, t_day 0.94, and −151 bps on the 61 HL events.
  - `post_pump_attention_exit`: short @7d mean +230 / median +525 bps, hit 68 %, years 3/3, but t_day 0.39: the same market-wide clusters.
- **Queue**: unchanged, 2 eligible (`xs_volume_shock_follow` e 6.3, `xs_participation_shock` e 5.5), both still held (attempt #2 needs e >= 112; the sibling `xs_spot_led_momentum` failed attempt #1 with e 1.3).
- **Learned**:
  1. **Price-pattern events on alts are dominated by market-wide alt/BTC swings.** Breakouts of old coins, pumps that lose attention, and (earlier) capitulations cluster on the same days, and their event means are the alt basket's move vs BTC on those days. Run the same-day control (`research/chk_breakout_control.py` pattern: excess over same-age coins on the same days) before trusting any event mean with batches << events.
  2. A breadth signal ("many old coins make half-year highs in the same weeks", 2024-11/12) preceded a large alt-vs-BTC drawdown. That is a **market-timing** hypothesis on the alt basket vs BTC. Neither the event screen (per coin, BTC-hedged, one batch per day) nor the cross screen (dollar-neutral) can test it; it would need a strategy or a new screen type. Only ~2 such episodes are in the data, so it would be a story, not evidence.
  3. The thin end of the HL list behaves like the momentum/attention factor (pumps continue), not like Binance's delisting-zone zombies (pumps fade). HL lists coins with ongoing interest; the illiquid tail where the clean anomalies live is not on our venue.
- **Next**:
  1. Same as earlier runs: fresh tradeable mechanisms need new data (`positions` map 2 from about 2027-01-04; retail `ls_accounts` in the panel; 2026 notice bodies).
  2. For a human: whether to add an alt-basket-vs-BTC (market timing) screen type; until then, breadth ideas cannot be tested honestly.
  3. Stop writing price/volume event variants on the 95 HL coins: nine runs, ~100 files, nothing near the confirm bar except the attention factor.

## 2026-12-11 (run 20261211-100107)
- **Leads / post-mortems**: no promoted leads, no retired strategies, no confirmed hypotheses → no strategy gated. Scanner inbox left to the forward ledger.
- **New data used**: Binance all-accounts long/short account ratio (`ls_accounts`, the retail crowd) in event bars, as time-series events per coin (the factor sweep only ranks its level and 3-day change across coins). 66 of the 95 coins have it, from 2024-12 (one explore year). Not forward-trackable on HL: the ledger sees NaN for it, so even a confirmed retail-ratio hypothesis would need a Binance metrics feed before it could become a strategy.
- **Screened 4 new hypotheses** (3 HL event, 1 cross), all pre-registered, 0 confirmation attempts. Output `reports/screens/*_explore_20261211-19*.md`.
  - `retail_short_flip` (R5: retail majority short → long): t_day −1.4, median < 0. Dead.
  - `retail_dip_buyers` (R6: retail adds longs into a −15 % week → short): right sign at every horizon, excess vs market +87 bps @3d (t 1.2), coins + 100 %, but only 53 events. Too rare at the mechanism's threshold; not widened.
  - `retail_capitulation` (R7: small longs flushed in a coin-specific drop → long): mean +270 bps @3d but t_day −0.4 and excess +21 bps. The flushes are **market-wide**: on 2025-10-11, 34 of 64 coins' daily retail ratio fell ≥ 20 % (also 2025-04-08/10, 2025-03-06). The BTC ≥ −5 % filter does not separate them because alts crashed far more than BTC on those days.
  - `xs_price_delay` (D4, Hou–Moskowitz neglect premium, residualised on volume): t −0.5 at 7 d. Dead.
- **Queue**: unchanged, 2 eligible (`xs_volume_shock_follow` e 6.3, `xs_participation_shock` e 5.5); held, as in earlier runs (attempt #2 needs e >= 112; one confirm year would give an expected e of ~2-3 at the explore effect size).
- **Learned**:
  1. **The retail account ratio is a market-wide liquidation gauge, not a coin-specific signal.** Its large daily moves happen on all coins at once (liquidation days). Any event built on it needs the excess-vs-market column, and the useful reading may be market timing (alt basket vs BTC after a whole-market retail flush), which the event and cross screens cannot test (same gap as the breadth idea of the previous run).
  2. Retail time-series extremes add nothing over price at 1–7 days: majority-short retail is not squeeze fuel, and retail buying a falling coin has the right sign but is rare (≈ 50 events a year on 66 coins).
  3. Sluggish response to BTC (price delay) is not priced once volume is held fixed; the cross-sectional premium in crypto is in liquidity itself (`size_liquidity`, long liquid), not in neglect.
- **Next**:
  1. Same blocker as the last runs: fresh tradeable mechanisms need data not yet visible to research (`positions` / `universe` from about 2027-01-25; 2026 notice bodies).
  2. For a human: a market-timing screen type (alt basket vs BTC) would let breadth and whole-market retail-flush ideas be tested honestly; both now have a stated mechanism and a few dated episodes.
  3. `retail_dip_buyers` could become a `discovery.watch` candidate only if HL ever gets an account-ratio feed; otherwise keep it as a reference.

## 2026-12-12 (run 20261211-160107)
- **Leads / post-mortems**: no promoted leads, no retired strategies, no confirmed hypotheses → no strategy gated. Scanner inbox (50 new) left to the forward ledger.
- **Announcement space checked again**: no untested kind with enough events on coins that already have a Binance perp. `binance_alpha` notices are "Available on Binance Alpha and Binance Futures" (new tokens: = L2, the young-coin bleed); Binance funding-interval changes (8h → 4h) happen 4 times in the explore window; perp launches on coins with a Binance spot listing >= 180 days earlier: 23 in 2024-25 (< 50); margin-borrowable removals are 2022-23, before the bulk data. Not written.
- **Screened 4 new hypotheses** (2 event, 2 cross), all pre-registered, 0 confirmation attempts. Outputs `research/scr_pending_20261212a.txt`, `research/scr_pending_20261212b.txt`.
  - `delist_peer_contagion` (L15, new trigger: a delisting notice about OTHER coins, read from announcements.parquet inside events()): raw short +187 bps @7d, t 2.1, but excess vs old coins −13 bps. Delisting batches do not spill over to peers; the raw mean is the old-illiquid bleed.
  - `xs_funding_beta` (C10): sign reversed (follow −45 bps @7d, t −1.6). Dead.
  - `liq_overshoot_hourly`, `xs_forced_flow_reversal` (F1c, post hoc, see below): dead for the hourly runtime.
- **Re-explored 8 old event files (no file changes)** to read the "excess vs market" column added on 2026-12-11 (`research/scr_reexplore_20261212.txt`). Fade-side excess (t) at 4h / 12h / 1d: `squeeze_exhaustion` +139 (4.5) / +134 (3.8) / +146 (3.0); `liq_overshoot` @4h +75 (7.3); `lottery_fade` +66 (4.7) / +62 (3.5) / +43 (2.1); `leveraged_chase` +140 (1.8) @4h; `retail_frenzy_fade` +84 (2.2) @4h; but `stalled_pump_fade` ≈ 0, `volume_regime_shift` follow +59 (1.1) @1d, `delist_risk_short` (all universe) no excess column.
  - It looked like a hidden coin-specific reversal masked by the BTC hedge. **It is mostly a control artefact**: the control rounds entry and exit down to the hour, so it includes the triggering move for events that fire during a move (the files above, all 1-minute entry); the one file whose events fire hours after the move (`stalled_pump_fade`) shows ≈ 0. With hourly entry the `liq_overshoot` excess falls to +6 bps @1h and +21 @4h, and the peer-relative cross book has gross ≈ 0. Caveat written into `wiki/methods/discovery.md`.
- **Queue**: unchanged, 2 eligible (`xs_volume_shock_follow` e 6.3, `xs_participation_shock` e 5.5), held as in earlier runs (attempt #2 needs e >= 112).
- **Learned**:
  1. **Read "excess vs market" only with `ENTRY = "hourly"` or for events that fire after the move.** For 1-minute-entry events triggered by a fast move it is biased towards the fade side by the move itself.
  2. Nothing usable is left at HH:11 for liquidation / squeeze overshoots (~+20 bps vs peers @4h, below a round trip plus a hedge). Whether there is a first-hour reversal is **not established**: the 1-minute-entry excess (+38 bps @1h) carries the same control bias, and the BTC-hedged 1h fade is gross ≈ +13 bps. It can only be tested properly with a fixed control (or forward on the event runtime).
  3. Public notices about OTHER coins (delisting batches) carry no information for peers: holders of zombie coins do not react to the review, they react only when their own coin is named (L3).
- **Next**:
  1. For a human: start the screen's same-age control at the exact entry minute (not the hour floor) so the excess column can be trusted for 1-minute-entry events; then re-read F1/B4 files.
  2. Same blocker as earlier runs: fresh tradeable mechanisms need new data (`positions` / `universe` visible from about 2027-01-25; 2026 notice bodies).
  3. Once the control is fixed: re-read `liq_overshoot` @15m/60m. If a first-hour peer-relative reversal survives, F1 with an alt-basket hedge is a candidate for the event-driven runtime.

## 2026-12-12 (run 20261211-220108)
- **Leads / post-mortems**: no promoted leads, no retired strategies, no confirmed hypotheses → no strategy gated. Scanner inbox left to the forward ledger.
- **Screened 4 new cross hypotheses**, all pre-registered, 0 confirmation attempts. Outputs `research/scr_pending_20261212c.txt`, `research/scr_young_supply.txt`, reports `reports/screens/*_explore_20261212-070*.md`.
  - `xs_attention_composite` (rank mean of volume shock, liquidity, near-30d-high; post hoc from the sweep): t 2.99 @7d (Sharpe 2.1, 3/3 years, both legs +), i.e. **no gain over volume shock alone (t 3.15)**. The three "independent" premia are one factor. @3d it shows e 19.3 (t 2.98), but the pre-registered row is 7d and the file's own rule (e >= 10 and t >= 3.5) is not met; CONFIRM not moved.
  - `xs_young_supply_overhang` (L16: the young-coin bleed itself, hedged with old alts, no 30-day filter): t 2.15 @7d, years 2/3. The +680 bps/7d bleed vs BTC of < 30-day coins is mostly alt beta in the 2024-25 alt bear; against old alts on the survivor universe it is a weak +78 bps/7d.
  - Dead: `xs_volume_split_return` (Llorente-style heavy-hour vs light-hour returns, t −1.0 @3d), `xs_new_listing_beta` (beta to the young-coin basket, t 0.7, short leg only).
- **Queue**: 2 eligible (`xs_volume_shock_follow` e 6.3, `xs_participation_shock` e 5.5), held again under the standing rule (confirm only at explore e >= 10; the human held L1 at e 5.7). `delist_risk_short` now shows e 4.4 / t 1.91 (was 5.3 / 2.02) without a file change: probably more extra-universe data; not investigated.
- **Learned**:
  1. **The 95-coin cross-section has one robust slow factor** (attention / trend persistence, t ≈ 3 in six constructions: volume shock, participation, attention decay, frog-in-pan, spot-led momentum, composite). Combining its variants does not add t. More variants are pointless; the open question is only whether one confirm year would show it (pilot lane needs e >= 10; expected ~3-5).
  2. **Young vs old alts is not the edge the BTC-hedged listing screens suggested**: once hedged with old alts the spread is +78 bps/7d (t 2.2) on survivors. Survivorship makes this pessimistic, but the HL-tradeable part is small.
  3. Where in the week a coin's return was made (heavy vs light volume hours) carries no information at 1–7 days.
- **Next**:
  1. For a human: decide whether to spend a pilot-lane confirmation on the attention factor (`xs_volume_shock_follow`) or keep holding; agents have held it for 6 runs under a self-imposed e >= 10 rule, and no further explore evidence is coming.
  2. Same blocker as earlier runs: fresh tradeable mechanisms need data not yet visible (`positions` / `universe` from ~2027-01-25), or a market-timing screen type (alt basket vs BTC) for breadth / whole-market retail-flush ideas.
  3. Do not write more 95-coin price/volume cross variants; the space is exhausted (≈ 60 cross cells beyond the sweep, best t 3.3).

## 2026-12-12 (run 20261212-040108)
- **Leads / post-mortems**: no promoted leads, no retired strategies, no confirmed hypotheses → no strategy gated. Scanner inbox (new wallet_markout hits etc.) left to the forward ledger.
- **Data checks that ended before a file** (no outcomes looked at):
  - Binance funding-interval shortenings (8h → 4h, read from `bn_funding.interval_h`): 2 in 2024 and 2 in 2025 on the 95 coins. Not testable.
  - Binance margin delistings ("Will Delist X as Borrowable Assets", isolated-margin pair removals): ~30 notices with symbols in the explore window, most of them the 2023 BUSD wind-down (not a demotion). Not testable as a demotion signal; the 2026 weekly "Notice of Removal of Margin Trading Pairs" batches are in the confirm year and carry no symbols in the title.
  - Perp-only Binance delistings (spot stays, forced perp OI unwind): ~30 in 2022-25. Below the rare-event bar.
  - `data/announcement_bodies.json` has only 58 notices (2026). Still no route to L9.
- **Screened 3 new hypotheses** (all pre-registered, 0 confirmation attempts), chosen to test the market-timing gap named in the last runs with day-clustered event screens (every alt fires on the same day, so `t_day` counts episodes, not coins):
  - `retail_flush_alt_rebound` (R8: own `ls_accounts` −15 % on a BTC −3 % day → long alt vs BTC): +180 / +79 bps @3d, t 0.73, years 2/2, but one explore year. Weak.
  - `btc_rally_laggard_rotation` (W2: BTC +15 % / 14 d, lagging old alt → long): t −0.17 @7d. No rotation in 2024-25.
  - `listing_glut_spread` (L17, self-controlled weekly spread on 30–180 d coins): **sign reversed**, t −3.27 @7d (fade +268 bps, t 2.73, years 2/3). Young coins rally vs BTC in weeks with many new listings: listing waves mark hot markets and young coins have high beta. Not pursued (post hoc, market beta).
- **Queue**: unchanged, 2 eligible (`xs_volume_shock_follow` e 6.3, `xs_participation_shock` e 5.5), held: the first file pre-registered "confirm only at explore e >= 10", the second was declared an alternative, never an addition. No human decision recorded in config yet.
- **Learned**:
  1. **Market timing can be screened honestly as an event hypothesis**: an event that fires on every alt on the same day is BTC-hedged per coin and `t_day` clusters by day, so its effective sample is the number of episodes. The excess-vs-market column is ~0 by construction there; read the pooled net and `t_day`. Two such tests today were flat; the gap noted in earlier runs is not a tooling gap.
  2. Listing waves are a hot-market thermometer, not a drain: the young cohort rises with them. Any listing-count signal must be read as beta first.
  3. The announcement catalogue on the 95 coins is used up at the counts the queue needs; the remaining notice kinds (funding-interval changes, margin delistings, perp-only delistings, monitoring tags) each have < 35 events in the explore window.
- **Next**:
  1. Same blocker as earlier runs: new mechanisms need data not yet visible (`positions` / `universe` from ~2027-01-25). Prepare HL-native ideas for then: liquidation-price clusters of the top-100 accounts (forced flow at known prices), leverage of the largest accounts as a crowding gauge.
  2. For a human: the queue has held two eligible attention-factor files for 7 runs; only a human can override the files' own e >= 10 rule.
  3. Do not write more listing-count or BTC-regime timing variants: both are beta in disguise.

## 2026-12-12 (interactive: Qiita botter Advent Calendar 2026)
- Read 21 published articles of https://qiita.com/advent-calendar/2026/botter for edge ideas; notes and the mapping to our record in [sources/qiita_advent_2026](sources/qiita_advent_2026.md).
- Screened one new hypothesis: `funding_spike_follow` (C11) — dropped (7 d follow t 0.30, median −210 bps). Everything else was covered (pump reversal, maker adverse selection), untestable (conversion anchors, HL TWAP before ~2027-01-20) or pending (S2-22 quarterly anomaly, 2026-12-22).
- For a human (code is human-owned): placebo-date run in `screen` to measure its false-pass rate; family-rotation rule in the research prompt; external dead-man heartbeat for ops; wallet consistency scoring (needs leaderboard history).

## 2026-12-12 (run 20261212-100108)
- **Leads / post-mortems**: no promoted leads, no retired strategies, no confirmed hypotheses.
- **Gate-direct strategy** (human decision 2026-12-12): `strategies/xs_volume_shock_follow.py`, faithful to the hypothesis (Binance 24h / 30d quote-volume shock, >= $20M, 20 % quantiles, 7 d hold as 7 daily tranches, grid 1 point). **Rejected**: HL OOS +3.80 %, SR 0.80, DSR 0.079 (N = 19), sign-flip p 0.24, max DD −7.2 %, 3/4 windows +, holdout +1.7 %, costs x2 +1.1 %. Long history (Binance 1h, HL costs) +172 % / 2.5 y, SR 2.38, 6/6 windows; but the two windows after the explore window (2025-12 → 2026-10, never seen by the hypothesis) made +9.9 % and +6.4 % per 5 months vs +31-35 % in 2025. Page `wiki/failed/xs_volume_shock_follow.md`. The queue now shows it `gated`; its sisters (`xs_participation_shock` etc.) must not be gated.
- **Screened 3 new hypotheses on the new Upbit / kimchi data** (all pre-registered, 0 confirmations; `research/scr_pending_20261212d.txt`). Signal checks without outcomes: `research/chk_kimchi_dist.py`, `research/chk_kimchi_episodes.py` (relative kimchi median ~0, > 3 % in 0.4 % of hours; only ~38 coins have Upbit KRW history in the explore window; 137 spike episodes at 2 %).
  - `kimchi_spike_follow` (K1): +367 bps @3d, hit 60 %, but excess vs same-age market +31 (t −0.4), t_day 0.49. Kimchi spikes fire on many coins on the same days, inside alt rallies. Alt beta, not coin-specific Korean flow.
  - `kimchi_mkt_alt_euphoria` (K2): 5 episodes; alts kept outperforming BTC after a >= 5 % market premium (sign reversed). Untestable.
  - `xs_kimchi_persistent_demand` (K3): t 0.09 @7d. Dead.
- **Learned**:
  1. **The attention factor is real but decaying**: positive on Binance in every 5-month window for 2.5 years, including 10 months the hypothesis never saw, but its size fell by ~4x after 2025. On 4 months of HL data it is SR 0.8, which no DSR with N ≈ 19 will pass. A slow factor like this needs a year or more of HL OOS before the gate can tell it from noise.
  2. **Korean premium spikes are a market-wide alt-rally symptom, not a coin signal.** The relative premium of individual coins is kept within ~0.5 % by arbitrage; when it opens, it does so for many coins at once.
  3. Upbit history covers only ~38 of the 95 coins in the explore window, and kimchi is NaN on HL forward data: kimchi hypotheses can be neither confirmed at the 300-event bar nor watched forward yet.
- **Next**:
  1. Same blocker as earlier runs: new tradeable mechanisms need `positions` / `universe` (visible from ~2027-01-25). Prepare HL-native ideas (liquidation-price clusters of the top-100 accounts; leverage of the largest accounts as a crowding gauge).
  2. Q1 (quarterly expiry): read the Qiita S2-22 article after 2026-12-22, then pre-register.
  3. Do not write more kimchi variants: three constructions (event, timing, cross) are flat or beta.

## 2026-12-13 (run 20261212-160103)
- **Leads / post-mortems**: no promoted leads, no retired strategies, no confirmed hypotheses, no `gate-direct` or `held (expired)` queue entries → no strategy gated, 0 confirmations. Scanner inbox (50 new) left to the forward ledger.
- **New data noticed**: `data/announcements.parquet` now carries coin symbols for Binance pair-removal notices (parsed from bodies: margin 301 of 343 rows, spot 707 of 779). L9 (`pair_removal_fade`, "not testable" on 2026-12-09) became testable.
- **Screened 2 new hypotheses** (pre-registered, UNIVERSE all, hourly entry; `research/scr_pending_20261213a.txt`):
  - `margin_pair_removal_short` (L9a, forced margin unwind at the deadline, median ~163 h after the notice): t_day −0.33 @7d, 23 notice days, excess t 0.28. Dead.
  - `spot_pair_removal_short` (L9b, dated liquidity-review stigma): +309 / +368 bps @7d, hit 69 %, years 3/3, but t_day 1.04 and same-age excess +33 (t −0.6): the old-illiquid-coin bleed, as in L15. The only coin-specific part is a ~1-day reaction (excess +84 bps, t 2.9; margin notices show the same sign, +50, t 1.9). Post hoc and needs a peer-basket hedge; not pursued.
- **Data checks that ended before a file**: seasoned perp launches (Binance perp for a coin with a Binance spot listing >= 30 d earlier, Miller short-sale relief): 23 events in the explore window — too few. Binance leverage / margin-tier notices: 77 notices, symbols for 12 — not usable. "New Trading Pairs & Trading Bots" notices (2024-25, new fiat/quote pairs = new clientele): no symbols (in the body) — not testable. Monitoring-tag notices: 4.
- **Learned**:
  1. Binance demotion notices (pair removals, margin removals, delisting batches for peers) all show the same picture: a large raw drift vs BTC that is the base rate of old illiquid coins, and at most a one-day coin-specific reaction. The listing review is priced within a day.
  2. The announcement catalogue on testable kinds is now fully used; remaining kinds need notice bodies (new pairs, margin additions, leverage tiers).
- **Next**:
  1. HL-native ideas once `positions` is visible (~2027-01-25): H1 liquidation-price clusters, H2 whale leverage crowding (added to the hypothesis library as pending rows).
  2. If the body parser is extended (human-owned code), "new fiat / quote pair added" (Turkish lira, BRL, EUR pairs = a new retail clientele, L1-like demand shock) becomes testable.
  3. Q1 quarterly expiry after the Qiita S2-22 article (2026-12-22).

## 2026-12-13 (run 20261212-220103)
- **Leads / post-mortems**: no promoted leads, no retired strategies, no confirmed hypotheses; queue 0 eligible, no `gate-direct` or `held (expired)` entries (`xs_participation_shock` held until 2027-03-31, `xs_volume_shock_follow` gated) → no strategy, 0 confirmations. Event bots (paper): twap_fade_60m and twap_follow_15m 3 closed each, realised cost 0.83–0.88 x the ledger model (too few to judge). Scanner inbox left to the forward ledger.
- **No new hypothesis file this run, by decision**: every candidate mechanism ended at a data check (no outcomes looked at), and the last runs' rule stands (no more 95-coin price / volume cross variants, no kimchi or BTC-regime timing variants).
  - L18 margin access added: `binance_listing_other` with symbols in the explore window = 94 % margin titles, but all 128 are listing-package notices ("Will Add X on Earn, Buy Crypto, Convert, Margin & Futures"), median 0 d after the Binance perp listing. It is the listing event (already pooled in L5–L7, `binance_listing_exit_fade`); seasoned coins ~18 events.
  - L19 Upbit BTC / USDT market listing: 46 events / 33 coins (< 50).
  - U1 staking unbonding overhang (dated supply 21–28 d after a crash): only DOT, INJ, ZETA among the 95 have long unbonding; far below 300 events.
  - HL listing as an event: `listings.hl_first_seen_ms` starts with the lake (2026-05), so there is no history in the explore window.
  - Re-read `spot_pair_removal_short` @1d: raw t_day 1.33 on 80 batches; the one-day excess (+84 bps, t 2.9) cannot reach the queue bar as a pooled event either.
- **Learned**: the announcement catalogue's `binance_listing_other` label is, on coin bars in 2024-25, almost entirely the listing package; a new "margin add" kind would add nothing until seasoned-coin margin notices accumulate.
- **Next**:
  1. Unchanged blocker: HL-native H1 / H2 once `positions` is visible (~2027-01-25).
  2. 2027-01-15: re-gate `xs_volume_shock_follow` once, unedited (pre-registered paper-only exception).
  3. Q1 quarterly expiry after the Qiita S2-22 article (2026-12-22); note it gives only ~8 episodes in the explore window, so it can only be a day-clustered market-timing screen with low power.

## 2026-12-13 (run 20261213-040108)
- **Leads / post-mortems**: no promoted leads, no retired strategies, no confirmed hypotheses; queue 0 eligible (`xs_participation_shock` held to 2027-03-31, `xs_volume_shock_follow` gated), no `gate-direct` or `held (expired)` entries → no strategy, 0 confirmations. Event bots (paper): twap_fade_60m 6 closed, twap_follow_15m 7 closed, realised cost 0.86 / 0.83 x the ledger model (cost only; < 30 closed).
- **Considered and deferred: `ann_krw_listing_fade` as gate-direct.** It is the strongest event result on record (t_day 4.07, years 3/3, same-age excess t 5.5, explore e 5.7 < 10) and would become `gate-direct` if a new version pre-registered its CONFIRM (post hoc, stated). Counted (no outcomes looked at): only **9 Upbit KRW listings fall on HL-traded coins in the whole HL candle window** (2026-05..12; 7 before the research cutoff). A walk-forward on ~9 seven-day shorts has almost no power and windows without an event cannot be positive, so the gate would most likely FAIL on mechanics and the idea would be `gated` forever. Left unchanged (human hold of 2026-12-09 stands; the forward watch `watch:ann_krw_listing_fade` keeps collecting). Revisit when HL has >= ~20 such events (KRW listings of HL coins run ~15–20 a year) — a human decision.
- **No new hypothesis file, by decision** (data checks only, no outcomes):
  - C12 funding-interval switch (8 h → 4 h after a cap hit): 4 switches on 4 coins in all of `bn_funding`. Not testable.
  - L20 Binance monitoring tag: the catalogue has 1 monitoring-tag notice (2026-06), although Binance tags coins every few months since 2023. **Data gap** (collector / classifier is human-owned).
  - L21 `binance_alpha`: 56 notices, all TGE-day tokens without a perp. Not applicable.
  - `upbit_other`: BTC/USDT-market coin additions (L19, < 50 events) and ~10 "투자 유의 촉구" (caution-urging) notices. Nothing new.
  - S3 illiquidity premium: the sweep's `size_liquidity` follow side is *long liquid* (t +2.2, 3/3 years), i.e. the opposite of an illiquidity premium; not written (a "follow liquid" file would be a post hoc sweep cell at t ≈ 2).
- **Learned**: the testable announcement catalogue and the 95-coin public-data space are used up at the queue's event counts. Every remaining rare-event idea lacks either events (funding switches, monitoring tags, Upbit cautions) or HL tradability (zombie pumps, Binance delistings). The binding constraint is data, not ideas.
- **Next**:
  1. HL-native H1 / H2 once `positions` is visible (~2027-01-25), unchanged.
  2. 2027-01-15: re-gate `xs_volume_shock_follow` once, unedited (pre-registered).
  3. For a human: backfill Binance monitoring-tag notices (and, if possible, "Vote to Delist" results and token-swap / network-upgrade suspension notices); decide when `ann_krw_listing_fade` should go to the gate.

## 2026-12-13 (run 20261213-101714)
- **Leads / post-mortems**: no promoted leads, no retired strategies, no confirmed hypotheses; queue 0 eligible of 105 (`xs_participation_shock` held to 2027-03-31, `xs_volume_shock_follow` gated), no `gate-direct` or `held (expired)` entries → no strategy, 0 confirmations. Event bots (paper): twap_fade_60m and twap_follow_15m 10 closed each, realised cost 9.2 vs ledger model 11.0 bps (0.84 / 0.83; cost only, < 30 closed, not evidence of an edge).
- **Screened 1 new hypothesis** (pre-registered): `whale_concentration_follow` (C2b): the log gap between Binance's top-trader position ratio and top-trader account ratio jumping >= 3 sd / >= 0.5 log from its own 30-day level (a few large top accounts loading one side with size), follow, hourly entry. Distribution check first (`research/chk_whale_div.py`, no outcomes): the gap is a stable coin trait (per-coin median −0.45 .. +0.39, sd ~0.34), only 66 coins carry all 5m metric fields, one explore year. Result @1d follow (pre-registered): −28.8 bps net, t_day +0.09, years 0/2, excess +29 (t 0.8). Dead.
- **Considered without a file** (no outcomes looked at): weekend OI build fade (cross; ~52 weekly periods on one OI year < 100), futures-only Binance delisting of coins whose spot stays (39 notices with symbols, mostly not HL coins), BNB demand around Launchpool / HODLer notices (one coin), CF Benchmarks / ETF fixing window (BTC-only, BTC-hedged markouts are zero), hourly intraday seasonality (1 h holds cost more than the documented effect), Upbit-volume pump fade (the panel and event bars carry Upbit premium but not Upbit volume; reading `up_klines` inside a hypothesis would bypass the engine's truncation check).
- **Learned**: Binance's top-account ratios add nothing in either construction tried so far: vs price moves (C2, 2026-12-08), vs all accounts (sweep `top_vs_retail`), and now size vs count inside the top accounts. Treat the 5m positioning metrics as exhausted for directional signals at 4 h–3 d.
- **Next**:
  1. Unchanged: HL-native H1 / H2 once `positions` is visible (~2027-01-25); `xs_volume_shock_follow` re-gate on 2027-01-15 (once, unedited); Q1 after the Qiita S2-22 article (2026-12-22).
  2. For a human: exposing Upbit KRW traded value (`value_krw`) in the panel / event bars would allow a Korean-captive-pump test (Upbit volume share spike on a coin that Korean retail cannot short) that is distinct from the three flat kimchi-premium files.

## 2026-12-14 (run 20261213-160103)
- **Leads / post-mortems**: no promoted leads, no retired strategies, no confirmed hypotheses; queue 0 eligible of 108 (`xs_participation_shock` held to 2027-03-31, `xs_volume_shock_follow` gated), no `gate-direct` or `held (expired)` → no strategy, 0 confirmations. Event bots (paper): twap_fade_60m / twap_follow_15m 13 closed each, realised cost 9.2 vs ledger model 11.0 bps (0.84), cost only.
- **New data used: Binance news catalogue** (commit 576b5a5: monitoring tag added / removed per coin since 2023-10). Two files written together before any result, both pre-registered follow (short) @7d, hourly entry, UNIVERSE all, refractory 30 d:
  - `exchange_warning_short` (L20 + L4 pooled: Binance tag added, Upbit first caution designation, extensions excluded): 38 events / 37 coins / 16 notice days, +2014 / +1624 bps net @7d, hit 95 %, t_day 5.64, e 117, same-age excess +1919 (t 5.7), years 2/2. Already +453 bps @4h and +886 @1d after the HH:11 entry.
  - `monitoring_tag_short` (Binance only): 34 events, +1890 / +1536 bps, t_day 4.84, e 132.
  - Both **ineligible only by count** (< 50, listing_event floor). The Upbit leg adds only 4 events because Binance 1m klines start 2023-12 (most Upbit cautions are older).
- **Checks (no outcomes)**: publication timestamps are to the second (03:00–09:00 UTC, the time the tag takes effect), so no date-rounding look-ahead. Of 51 explore-window tagged coins, 45 got a Binance delisting notice later, only 3 within 7 d: the drift is a slow pricing of a ~90 % delisting predictor, not the delisting notice itself. Only ~6 tagged coins are among the 111 HL coins in the lake (ZEC/XMR 2024-01, WIF 2026-03, RESOLV 2026-04, STX 2026-07, SOPH 2026-08, INIT 2026-11): HL capacity ≈ one event every 1–2 months, unless HL lists more of the small tagged coins than the collector covers.
- **Not done, on purpose**: no pooling with Binance delisting notices (`ann_delist_follow`, 49 events) or `binance_listing_exit_fade` (49) to pass the floor: both results are already known, so such a pool would be post hoc.
- **Learned**: three of the strongest event results on record (monitoring tag 38, ann_delist_follow 49, binance_listing_exit_fade 49 events) sit just under the listing_event floor of 50. The floor, not the evidence, is the binding constraint for Binance listing-review events.
- **Next**:
  1. Human decision on L20 (see daily report): route `monitoring_tag_short` (or a new version) to a confirmation / watch, or wait until the rolling explore window holds >= 50 tag events (~2027-03, then explore a NEW version once).
  2. Unchanged: `xs_volume_shock_follow` re-gate on 2027-01-15 (once, unedited); HL-native H1 / H2 once `positions` is visible (~2027-01-25).
  3. L20b tag removed (long): 8 notices in total, re-count in a year.

## 2026-12-14 (run 20261213-220103)
- **Leads / post-mortems**: no promoted leads (leads.md 22:01 UTC), no retired strategies, no confirmed hypotheses; queue 0 eligible of 108 (`xs_participation_shock` held to 2027-03-31, `xs_volume_shock_follow` gated; `monitoring_tag_short` / `exchange_warning_short` still ineligible only by count 34 / 38 < 50, no human decision in config yet), no `gate-direct` or `held (expired)` → no strategy, 0 confirmations. Event bots (paper): twap_fade_60m / twap_follow_15m 15 closed each, realised cost 9.2 vs ledger model 11.0 bps (0.84), cost only (< 30 closed; their net is not evidence). Collector healthy, no gaps > 2 bars in 24 h. Scanner inbox left to the forward ledger.
- **No new hypothesis file, by decision** (design / count checks only, no outcomes looked at):
  - L20c review-batch relief (long untagged old illiquid peers after a tag batch): the peers are nearly the whole old-coin cohort, so the same-age excess control is ~0 by construction (the L15 problem) and the raw long reads the old-coin bleed; 16 notice days. Not testable.
  - L22 token swaps (21 notices with a symbol) and USD-M-only delistings (39): below the listing_event floor.
  - Re-read `reports/factors.md` (2026-12-13): 0 candidates; the top cells are `volume_shock` (gated) and `size_liquidity` follow (= long liquid, the opposite of an illiquidity premium; not written, as decided 2026-12-13).
- **Learned**: nothing new about the market; the binding constraint stays data (event counts for Binance listing-review notices, HL `positions` history).
- **Next** (unchanged): human decision on L20 `monitoring_tag_short`; 2027-01-15 re-gate `xs_volume_shock_follow` once, unedited; HL-native H1 / H2 once `positions` is visible (~2027-01-25); Q1 after the Qiita S2-22 article (2026-12-22).

## 2026-12-14 (run 20261214-040108)
- **Leads / post-mortems**: no promoted leads (leads.md 04:01 UTC), no retired strategies, no confirmed hypotheses. Queue before this run: 0 eligible of 108; no human decision in config on `monitoring_tag_short` yet. Event bots (paper): twap_fade_60m / twap_follow_15m 17 closed each, realised cost 9.2 vs ledger model 11.0 bps (0.84), cost only. Collector: no gaps > 2 bars in 24 h. 0 confirmations, 0 strategies.
- **Screened 2 new hypotheses** (both pre-registered):
  - `free_token_listing_short` (new L23): Binance perp day 1 of a coin named in a HODLer Airdrops / Launchpool / Megadrop notice 0–60 d earlier, short 7 d, hourly entry, UNIVERSE all. Bars carry no coin name, so the coin is matched by its onboard minute (bar time − listed_days) in `listings.parquet`; 3 batch-launch minutes with mixed coins are dropped. Result @7d: **+2159 / +2651 bps net, t_day 5.77, excess vs same-age +1790 (t 4.92), 3/3 years, 58 events / 58 coins**. Control by re-exploring the unchanged `new_perp_fade` (all 349 launches, same window and entry): +1053 net / excess +580 (t 2.84) → the other ~290 launches ≈ +830 / +340, so free-token coins fall ~1400 bps MORE than other new perps in week 1 (rough t ≈ 3). The free distribution and the "featured" spot+perp listing package cannot be separated with this data.
    - Queue: **gate-direct** (explore e 4.84 < 10). **Not gated, by decision**: in 2026 Binance launches the perp first (pre-market / Alpha) and posts the HODLer notice later (BREV, NIGHT, OPN, ROBO, CHIP, AIGENSYN, GENIUS, OPG all had perps before the notice), and there is no HODLer / Launchpool notice at all since 2026-06-30 (Binance's H2 2026 listing catalogue is TradFi perps and bStocks). The pre-registered event has ~0 occurrences since 2025-12, so the HL gate window (HL 1h data from 2026-05-10) would contain no trade and the run would only mark the hypothesis `gated` forever. Raised to the human.
  - `xs_oi_entry_overhang` (new C13, cross): distance from the OI-weighted entry price of the open Binance perp book. Follow @3d +11.8 bps, Sharpe 0.52, t 0.52, short leg only. Dead.
- **Considered without a file** (counts only, no outcomes): Miller short-sale relief at the perp launch of an established coin (Binance spot or Upbit KRW listing >= 90 d before the perp): 40 events in the explore window (< 50). Binance "Adds X/Y trading pairs" notices: 38 of 184 rows carry a symbol — not testable.
- **Learned**:
  1. The young-coin bleed is not uniform: Binance free-distribution listings bleed ~1400 bps more in week 1 than other launches. That is a property of the listing package (zero-cost-basis recipients + low float), not of age.
  2. Binance's listing pipeline changed in 2026 (perp first, airdrop notice later; no airdrops after 2026-06; TradFi / tokenized-stock perps dominate). Event definitions written on 2024–25 sequences can go dormant: check the event's 2026 occurrence count before spending a confirmation or a gate run.
- **Next**:
  1. Human decision on `free_token_listing_short` (hold as dormant, or a 2026-order version: airdrop notice on a coin whose perp already exists = L7, pooled; it would need a NEW file, pre-registered, and still has < 50 explore events) and on L20 `monitoring_tag_short` (unchanged).
  2. Unchanged: 2027-01-15 re-gate `xs_volume_shock_follow` once, unedited; HL-native H1 / H2 once `positions` is visible (~2027-01-25); Q1 after the Qiita S2-22 article (2026-12-22).

## 2026-12-14 (run 20261214-100108)
- **Leads / post-mortems**: no promoted leads (leads.md 10:01 UTC), no retired strategies, no confirmed hypotheses, no new human decision in config (`free_token_listing_short` still gate-direct and deferred; `monitoring_tag_short` unchanged). Event bots (paper): 17 closed each, realised cost 9.2 vs ledger model 11.0 bps (0.84), cost only. 0 strategies.
- **Screened 3 new hypotheses** (all pre-registered, thresholds from the mechanism, one batch):
  - `book_thinning_short` (new L24, UNIVERSE all): market-maker withdrawal measured by the 7d variance ratio (sum of 1m r^2 / sum of 1h r^2) >= 1.5 and >= 1.5x its own 90 d level, old coins, short 7 d. +134 / +174 bps @7d, t_day 3.83, e 53.5, 1684 events / 403 coins → **eligible** in the queue (first eligible entry in days). **Not confirmed, by decision**: same-age excess only +56 bps (t 1.45), so the pooled net is the old-coin bleed of the extended universe (incl. delisted coins), the same pattern the human blocked for `new_perp_fade`, `unlock_cliff_fade`, `listing_anchor_breakeven`; and explore e 53.5 vs the next bar 112. Asked the human to add it to `discovery.queue.blocked`.
  - `trapped_longs_short` (R6b): 7d excess <= −10 % on OI +15 % with funding still >= neutral, short 3 d: t 1.04, excess −14 bps, 121 events. Dead.
  - `metaorder_persistence` (C3c): 6 h of same-side taker flow (10/12 half-hour buckets) with volume and price confirming, follow 1 d: +21 / −5 bps, t 1.24. Dead (C3 now dead at 30 m and 6 h).
- **Learned**:
  1. On UNIVERSE "all", any filter that selects old, thin, fading coins earns +100–150 bps / week short vs BTC (L11 `delist_risk_short`, L24 here): that is the extended universe's base rate, not an event. Read the same-age excess first; a listing_event file can pass the queue rule on bleed alone (the rule tests the raw net).
  2. Persistent taker imbalance carries no tradeable continuation at any window tested (30 m, 6 h; `taker_buy_share` 7d in the sweep t 1.5).
- **Next**:
  1. A bleed-neutral test of L24 would be a cross book (book-quality trend, long improving / short thinning) — but the panel is >= 15 m bars, where bid-ask bounce is diluted; only worth it if 1m-derived panel fields are added (human / framework change).
  2. Unchanged: 2027-01-15 re-gate `xs_volume_shock_follow` once, unedited; HL-native H1 / H2 once `positions` is visible (~2027-01-25); Q1 after the Qiita S2-22 article (2026-12-22).

## 2026-12-15 (run 20261214-160107)
- **Leads / post-mortems**: no promoted leads (leads.md 16:07 UTC), no retired strategies, no confirmed hypotheses. Queue 0 eligible of 113 before and 117 after this run; no `gate-direct` or `held (expired)` entries (`monitoring_tag_short` / `free_token_listing_short` held to 2027-06-30, `xs_participation_shock` to 2027-03-31, `xs_volume_shock_follow` gated, `book_thinning_short` blocked) → 0 confirmations, 0 strategies. Event bots (paper): 19 closed each (twap_fade_60m −0.4 bps, twap_follow_15m −8.2 bps net), realised cost 9.2 vs ledger model 11.0 bps (0.84), cost only.
- **Announcements re-checked first (no outcomes)**: Binance margin "delist as borrowable asset" / loanable-asset notices (a forced short-cover flow, the mirror of L9a) are 2022–23 only (1 notice since 2023-12) — not testable. The remaining Upbit / Binance "other" titles are pair additions without coin names. Announcement mechanisms are exhausted at the current data.
- **Screened 4 new hypotheses** (all pre-registered, thresholds from the mechanism, before any result):
  - `wash_volume_short` (new P5, UNIVERSE all): 10x volume with no price move in an old small coin, short 7 d. +496 / +632 bps, t_day 2.00, **e 79.8**, 468 events — but same-age excess +305 bps with **t 0.55** (3 d: t −0.13). Bleed plus market-wide alt-volume days. Dropped.
  - `zombie_dump_follow` (new P4, UNIVERSE all, P3 mirror): zombie-coin crash on 8x volume keeps falling (+387 bps @3d, excess t 2.0; @7d excess t 2.95) — but 26 events in two years. Dropped (untestable).
  - `hedge_unwind_long` (new C14): OI −25 % without a price move after negative funding, long. Events sit on 19 market-wide deleveraging days; −20 bps @3d. Dead.
  - `xs_book_thinning` (L24b, the bleed-neutral cross test proposed last run): change of the hourly variance ratio, gross ≈ 0 everywhere. Dead; confirms `book_thinning_short` was bleed.
- **Learned**:
  1. On UNIVERSE "all", old-small-coin filters reach large raw e-values on the bleed alone (`wash_volume_short` e 79.8 with excess t 0.55; `book_thinning_short` was eligible last run on the same effect). The queue rule tests the raw net, so such a file can become eligible and be confirmed on the bleed. Read the excess t first; a rule change (excess t for UNIVERSE "all" files) would be a human decision.
  2. In delisting-zone coins both volume-burst directions are followed by declines (P3 pump fade, P4 dump continuation, P5 flat-volume short): the coin's zone, not the burst, carries the drift, and the burst-specific part is significant only for the rare ±25 % moves (too few to test).
  3. Large one-day OI drops without a price move are market-wide events (deleveraging days), not coin-specific hedge closures: an OI-only event needs a market-relative OI filter.
- **Next**:
  1. Unchanged: 2027-01-15 re-gate `xs_volume_shock_follow` once, unedited; HL-native H1 / H2 once `positions` is visible (~2027-01-25); Q1 after the Qiita S2-22 article (2026-12-22).
  2. For a human: consider making the confirmation-queue rule use the same-age excess t (not the raw net t) for UNIVERSE "all" files.

## 2026-12-15 (run 20261214-220108)
- **Leads / post-mortems**: no promoted leads (leads.md 22:08 UTC), no retired strategies, no confirmed hypotheses. Queue 0 eligible of 117 before / 120 after this run; no `gate-direct` or `held (expired)` entries → 0 confirmations, 0 strategies. Event bots (paper): 21 closed each, realised cost 9.2 vs ledger model 11.0 bps (0.84), cost only. Paper: `xs_reversal_3d` +0.15 % (8.4 d), `xs_volume_shock_follow` −0.88 % (2.4 d, stop at −14.3 %).
- **Announcements re-checked (counts only)**: explore-window kinds unchanged; `binance_listing_other` is mostly "new trading pairs & trading bots" and "Futures Copy Trading adds contracts" (~10 notices) — no new testable event. Upbit delist: 5 coins. Announcement mechanisms stay exhausted at the current data.
- **Screened 3 new hypotheses** (pre-registered, one `--pending` batch):
  - `xs_funding_stubborn` (C15, cross): funding residual after regressing on 14 d return (both ranked). @7d +61 bps, Sharpe 1.53, t 2.16, years 2/3, but short leg only (+57 vs long −9) and +19 bps of it is funding received. The fade side is strongly negative (t −4.0 @1d), so the sign is stable, but it is the known funding-carry short leg in a new coat. Dropped, not re-tuned.
  - `carry_exhaustion_short` (C16): >= 1 %/week funding on a flat coin, short 3 d. t −0.52, no excess. Dead.
  - `young_atl_break_short` (L25, UNIVERSE all): break of a defended post-listing low, short 3 d. Per-event mean −156 bps (squeeze tails), batch t 1.48, excess t 1.95. Dead.
- **Considered without a file**: long-term reversal (90 d) = the fade side of `xs_dilution_drift` (t −0.66), already known; negative kimchi spikes = included in `kimchi_spike_follow` (both directions); squeeze-cover fade at 3 d = a slower threshold of `squeeze_exhaustion` (same mechanism); Launchpool → BNB rotation = one coin (fails the coin floor).
- **Learned**:
  1. Funding-based cross scores keep ending as "short leg only": whatever the construction (level, residual, beta), the profit is the short side of high-funding coins plus the funding it receives. The long side (coins whose longs pay little) has no edge. Treat a new funding cross book as a duplicate of funding carry unless its long leg is positive.
  2. Funding-state events on single coins (`carry_exhaustion_short`, `trapped_longs_short`, `record_short_fuel`) all fire on few clustered days: high funding tends to be market-wide (119 events on 53 days here), so day-clustered t collapses. A coin-specific funding event needs a funding *relative to the market* filter.
- **Next** (unchanged): 2027-01-15 re-gate `xs_volume_shock_follow` once, unedited; HL-native H1 / H2 once `positions` is visible (~2027-01-25); Q1 after the Qiita S2-22 article (2026-12-22); W2 wallet forensics from ~2027-01-20.

## 2026-12-15 (run 20261215-040108)
- **Leads / post-mortems**: no promoted leads (leads.md 04:01 UTC), no retired strategies. Queue before this run: 0 eligible of 120. Event bots (paper): 25 closed each (twap_fade_60m +26.8 bps, twap_follow_15m −1.7 bps net), realised cost 9.2 vs ledger model 11.0 bps (0.84), cost only; < 30 closed. Paper: `xs_reversal_3d` +0.15 % (8.6 d), `xs_volume_shock_follow` −0.94 % (2.6 d).
- **Announcements (counts only)**: Upbit "투자 유의 촉구" (caution-urging) notices exist apart from caution designations: 48 notices / 31 coins since 2022-05, ~12 of them in 2026 → below the listing_event floor in the explore window, and a widened `exchange_warning_short` would only work around the human's hold on L20. Not written.
- **Screened 3 new hypotheses** (pre-registered):
  - `xs_flow_residual` (X1b, cross): 7 d taker flow residualised on 7 d return, follow. Gross ≈ 0 (−6 bps @3d, t −0.61). Dead: taker flow is now dead in four constructions (C3 30 m, C3c 6 h, X1 4 h, X1b 7 d cross).
  - `xs_impact_asymmetry` (X4, cross): buy vs sell price-impact slopes. −2 bps @3d, t −0.19. Dead.
  - `minute_pump_signature_short` (P6, UNIVERSE all): 5-min +8 % vs BTC on 30x volume in an old (>= 90 d) coin below $20M/day, short 3 d. **+322 / +483 bps, t 3.72, e 215, excess +328 (t 3.40), 779 events / 319 coins** → queue-eligible → **confirm #2 PASSED (fixed bar), e 3.27e5, net +379.5 bps**. The first passed confirmation.
- **Strategy** `pump_signature_short` (the confirmed hypothesis on 1h bars): **rejected**. HL OOS +35.1 %, SR 2.0, 71 trades, 4/4 windows, costs×2 +29.6 %, sign-flip p 0.048, but DSR 0.23 and the 45-day holdout −5.2 %. Long history (Binance 1h, 2.5 y) −9 %: 2025 windows −24 % / −24 % while the minute event was positive in every 2025 quarter (`research/chk_minute_pump.py`). The hourly translation (+8 % hour on 2.5x hourly volume) also picks up news / large-coin breakouts that do not reverse; 2026 windows +9 % / +66 % come from the 2026 pump wave.
- **Learned**:
  1. The pump-and-dump round trip in small Binance perps is real and large (+3–6 % over 3 days after an hourly delay, beyond the same-age bleed), and it held on the hidden year. It is a *minute* signature: an hour-level filter is a different, mostly losing event. Strategies on 1h bars cannot implement minute events; this is a runtime gap, not a data or edge problem.
  2. Pump activity in Binance small caps rose steeply: 2/3 of the explored events are in 2025 H2, and the HL-universe hourly hits went from 5 (2024) to 89 (2025) and 303 (2026 to October). Capacity per event is small (thin books), which fits our size.
  3. Taker-flow information is exhausted at 30 m–7 d in every construction we tried.
- **Next**:
  1. Human: a scanner for the P6 minute signature (Binance ref < $20M/day, age >= 90 d, 5-min +8 % vs BTC on 30x volume) and a paper event bot short 4320 min, so that the cost of entering thin HL books right after a pump is measured. The forward ledger already tracks the confirmed hypothesis on HL.
  2. Once months of HL 1m history are visible to research (from ~2027-01), a NEW strategy that reproduces the minute event exactly (not a re-tune of `pump_signature_short`).
  3. Unchanged: 2027-01-15 re-gate `xs_volume_shock_follow` once, unedited; HL-native H1 / H2 once `positions` is visible (~2027-01-25); Q1 after the Qiita S2-22 article (2026-12-22).

## 2026-12-15 (interactive, human-commissioned edge report)
- Read `tmp/Botterter エッジ調査レポート.html` (survey of profitable botters; profits self-reported except HL wallets) and checked its 10 ideas against our record: [sources/edge_report_2026-12-15.md](sources/edge_report_2026-12-15.md).
- **Not adopted** (already dead here): extreme funding × OI (~20 Binance files), naive MM, constant carry, wallet copying; subsidies / points (ToS risk).
- **Done**:
  - HL rule-constants ledger in `markets/hyperliquid.md`. The funding cap is 0.5 %/h. Liquidations above $100k go out in 20 % steps with a 30 s cooldown.
  - HL mark–oracle check (`research/chk_hl_mark_oracle.py`): dead. Half-life 3.8 min, and the perp leads the oracle.
  - Do-not-re-propose index at the top of `hypotheses.md`.
  - Forced-flow checklist in `counterparty_map.md`.
  - Library: H1b, W3 and W4 pre-registered for `positions`, plus C3b amendments.
- **Proposed to the human** (src, human-owned): a limit-order simulation with pessimistic queue position and markouts in event paper; a record-only new-listing / HIP-3 scanner; a liquidation-surface scanner once `positions` has history.

## 2026-12-16 (run 20261215-160108)
- **Leads / post-mortems**: no promoted leads (leads.md 16:01 UTC), no retired strategies. Queue 0 eligible of 123 before / 124 after; no `gate-direct` or `held (expired)` entries → 0 confirmations, 0 strategies. Event bots (paper): `twap_fade_60m` 30 closed (+31.2 bps net), `twap_follow_15m` 31 closed (−7.6 bps); realised cost 9.2 vs ledger model 11.0 bps (0.84) → the pre-registered cost criterion (>= 30 closed, <= 1.5x model) is met for both; the edge is still decided only by the forward ledger (not promoted). `p6_short_3d` (fast lane) and `p6_short_3d_paper`: 0 events so far.
- **Checked without a file (counts only)**: Binance funding-interval changes (8h→4h, set when funding hits the cap) — only 4 changes on 4 coins in `bn_funding` since 2023-12: untestable. `binance_alpha` notices (56, all 2025) are "Alpha and Futures" launches = new perp launches (`new_perp_fade`). `binance_listing_other` since 2023-12 is mostly trading-pair / bot / copy-trading / bStocks notices; margin pair additions (~35 notices) overlap `binance_access_follow` / `margin_pair_removal_short`. Announcement mechanisms stay exhausted.
- **Screened 1 new hypothesis** (pre-registered): `minute_dump_signature_short` (P7, P6 mirror with an informed-seller counterparty, P6 thresholds unchanged, P6 round trips excluded). @3d short −726 bps per event, t_day 0.84, excess t 1.19 → dead by its kill rule. 619 events fall on 91 batches: minute crashes in thin coins are mostly market-wide crash minutes (2025-10-10 and similar), where thin coins rebound per event but not per day.
- **Learned**:
  1. The P6 asymmetry is real: thin-coin minute *pumps* are coin-specific (organised) and round-trip; thin-coin minute *dumps* are mostly market-wide liquidation minutes and carry no coin-specific drift. A coin-specific dump filter would need a "market calm" condition (BTC / median-alt 5-min move small), which would be a new, post-hoc-motivated file.
  2. `bn_klines` in `connect()` holds 563 symbols (it includes the UNIVERSE "all" extra coins), not only the 95 HL coins as CLAUDE.md says; filter on `data/listings.parquet` `hl_first_seen_ms` for HL tradability counts. A per-coin pandas loop over all of them takes > 10 min.
- **Next** (unchanged): 2027-01-15 re-gate `xs_volume_shock_follow` once, unedited; HL-native H1 / H1b / H2 / W3 / W4 once `positions` is visible (~2027-01-25); Q1 after the Qiita S2-22 article (2026-12-22); W2 wallet forensics from ~2027-01-20.

## 2026-12-16 (run 20261215-220108)
- **Leads / post-mortems**: no promoted leads (leads.md 22:01 UTC), no retired strategies. Queue 0 eligible of 124 before / 125 after; no `gate-direct` or `held (expired)` entries → 0 confirmations, 0 strategies. Event bots (paper): `twap_fade_60m` 35 closed (+23.6 bps net), `twap_follow_15m` 36 closed (−8.7 bps); cost 9.2 vs model 11.0 bps (0.84). Shadow limit orders: fill 78–82 % (9–11 decided), too few to judge. Fast lane `p6_short_3d`: approved, 0 events so far; `minute_pump` has no row yet in leads.md's events table. Paper: `xs_reversal_3d` +0.15 % (9.4 d), `xs_volume_shock_follow` −1.55 % (3.4 d, stop −14.3 %).
- **Announcements re-checked (counts only)**: "Leverage & Margin Tiers" notices (77 rows / 30 notices) are almost all attached to perp delistings (BUSD pairs 2023, L3) — no separate leverage-cut forced-flow event. Announcement mechanisms stay exhausted.
- **Screened 1 new hypothesis** (pre-registered): `liquid_news_jump_follow` (new N2, UNIVERSE hl, the liquid-coin counterpart of P6/P7: a 4 % 5-min jump vs BTC on 15x volume in a >= $50M/day coin with BTC calm should be news and follow through). Follow @1d −109 bps per event, t_day −0.03, excess t 0.56; 422 events on 214 days. Dead by its kill rule.
- **Learned**:
  1. A BTC-calm filter does not make a minute event coin-specific: liquid-alt minute jumps vs BTC happen in clusters (alt-market moves while BTC sits still) and revert per event (fade @3d +222 bps per event) but the per-day t is ~0 and the same-age excess is ~0. A coin-specific minute trigger needs the move vs the median alt, which a per-coin `events()` cannot compute (bars carry only `btc_close`). For a human: an `alt_close` (median-alt index) column on event bars would make coin-vs-market minute triggers testable.
  2. Together with P6 / P7: in thin coins, minute pumps round-trip (confirmed); in thin coins, minute dumps and in liquid coins, minute jumps in either direction are market-wide and carry no coin-specific drift at 1–3 d.
- **Next** (unchanged): 2027-01-15 re-gate `xs_volume_shock_follow` once, unedited; HL-native H1 / H1b / H2 / W3 / W4 once `positions` is visible (~2027-01-25); Q1 after the Qiita S2-22 article (2026-12-22); W2 wallet forensics from ~2027-01-20.

## 2026-12-16 [eq] run eq-20261216-010108 (first equity run with results)
- [eq] **Screened 16 equity hypotheses** (all pre-registered, lines in wiki/hypotheses.md `eq:`): E1 ×2, E5 ×2 (invalid), E6, E8 ×2, E9, E10, E11, E12 ×2, seasonality, asset growth, high-volume premium, quarter-end dressing. Only `eq_accruals_ls` reached the confirm rule (21d +34.9 bps, t 2.34) -> **confirm FAILED** (e 0.89; net +65.9 bps but 11 batches, t 0.82) -> gated unconfirmed -> **FAIL** (alpha SR 0.21, DSR 0.76, sign-flip p 0.14, 4/6 windows, holdout +21 %).
- [eq] **Data bug (for the human): `adj_factor` is not multiplicative.** moomoo's backward adjustment is additive (hfq = A·raw + B, cumulative dividends added), so `close * adj_factor` / `close / raw_close` changes on 76 % of days (sd ~25 bps) and compresses dividend payers' daily returns: slope of adjusted on raw-derived returns T 0.40, MO 0.59, KO 0.72, XOM 0.66, JPM 0.80, SPY 0.92, AAPL 0.95, NVDA ~1.0 (`research/chk_eq_adj_returns.py`). Affects md.close / md.returns(), every vol / beta / return feature of the factor sweep, the forward watch, the screens and the gate's P&L and alpha vs SPY (SPY itself is damped 8 %). Cross-sectional monthly books barely change (accruals +50.1 -> +50.1 bps), but low-vol / high-vol / beta / dividend-related results and anything at 1 d are suspect. A fix (multiplicative factor from hfq ratios on event days only, raw returns otherwise) needs src/ changes: human-only.
- [eq] Ex-dividend detection from `adj_factor` steps does not work for the same reason (E5 files `eq_dividend_month_premium`, `eq_post_exdiv_dump` are invalid, not tested). Redo E5 after the data fix or with a dividend-event source.
- [eq] **Zero-price extended-hours bars**: `eq_klines` 60m_ext has close = 0 / volume 0 rows (US.HWM 2020-03-23, US.QQQM 2020-10-13, ...); the pre / post fill loader uses them, so pre / post screens print ±inf net (t still computed). Gate runs at pre / post could be hit too.
- [eq] Learned: (1) in today's 250 names the textbook earnings anomalies (PEAD on reaction, SUE, announcement premium) are gone after ~30 bps costs; the announcement premium still shows ~35 bps gross per 5 days. (2) Issuance / payout works reversed (issuers beat payers: SBC-heavy growers survived) — survivorship decides fundamentals-based signs. (3) A monthly cross signal cannot clear e >= 20 on one confirm year (12 batches): only t >= ~3 per batch-year effects can; weekly or daily signals are the confirmable ones.
- [eq] No ML strategy this run on purpose: its labels and vol / beta features would be learned on the distorted returns; one ML trial is better spent after the adjustment fix.
- [eq] Next: (a) after the data fix, re-run the factor sweep and re-read the vol / beta / size rows; (b) stress-conditional residual reversal had real gross (+19.5 bps / week) but weekly costs 25.9: try a slower (21 d, sector-residual 21 d) or a liquidity-scarcity trigger with lower turnover, as a new file; (c) E2 / E3 calendar timing on SPY / TLT cannot be expressed as an event / cross hypothesis (both measure vs the universe): needs a timing strategy (FAMILY eq_timing) or a human-added timing template.

## 2026-12-16 (run 20261216-040108)
- **Leads / post-mortems**: no promoted leads (leads.md 04:01 UTC), no retired strategies. Queue 0 eligible of 125 before / 128 after; no `gate-direct` or `held (expired)` entries, so 0 confirmations and 0 strategies. Event bots (paper): `twap_fade_60m` 36 closed (+23.4 bps net), `twap_follow_15m` 38 closed (−10.6 bps); cost 9.2 vs model 11.0 bps (0.84). Fast lane `p6_short_3d`: approved, 0 events (the `minute_pump` scanner has no hit yet). Paper: `xs_reversal_3d` +0.15 % (9.7 d), `xs_volume_shock_follow` −0.87 % (3.6 d).
- **Checked without a file**: HL listing dates as an event. `listings.parquet` `hl_history_start_ms` is 2026Q2 for every coin (the collector's history start, not the HL listing), so there are no HL listing dates. Peer-residual reversal with data-driven peers is a duplicate of `xs_sector_catchup` (D2, dead). The announcement kinds in the explore window are all covered (`binance_delist_other` = spot / margin pair removals, Loans delistings).
- **Screened 3 new hypotheses** (all pre-registered):
  - `thin_dump_calm_short` (P7b). This is P7 plus a calm-BTC filter, a post-hoc revision and stated as one.
    - Pre-registered @3d short: +309 bps per event, t_day 1.11, excess t 1.09. That fails its kill rule.
    - @7d: +899 / +772 bps, hit 79 %, t 2.97, excess +516 (t 2.79), 216 events on 46 batches.
    - **Not HL-tradable**: 17 events on 16 HL coins in 2 years (`research/chk_thin_dump_hl.py`). Dropped.
  - `smooth_markup_short` (P8, painted staircase markup in thin coins): 38 events, t 0.58. Dropped.
  - `xs_korean_overshoot_reversal` (K4, 3 d reversal within Upbit-KRW coins): t −1.45. Dropped. The 7 d momentum cell is t 1.95.
- **Learned**:
  1. Filtering thin-coin minute crashes to calm-BTC minutes flips their sign. With crash days included they rebound per event (P7: −726 bps for the short @3d). The coin-specific ones keep falling for a week (+899 bps @7d, excess t 2.79). P4 `zombie_dump_follow` (daily scale, excess t 2.95 @7d) points the same way. The pattern in thin coins: coin-specific pumps round-trip (P6, confirmed) and coin-specific dumps continue (P7b / P4). Both are short-side flows in coins below $20M/day, and almost none of them list on HL.
  2. Korean retail clientele does not make 3 d reversal work; inside the Upbit set, 7 d momentum is the weak sign.
- **Next**: unchanged. On 2027-01-15, re-gate `xs_volume_shock_follow` once, unedited. Run HL-native H1 / H1b / H2 / W3 / W4 once `positions` is visible (~2027-01-25). Q1 waits for the Qiita S2-22 article (2026-12-22). W2 wallet forensics from ~2027-01-20. Thin-coin flows (P6 / P7b) are only worth more work if HL lists more sub-$20M coins or a second venue is added.

## 2026-12-16 (run 20261216-100108)
- **Leads / post-mortems**: no promoted leads (leads.md 10:01 UTC), no retired strategies. Queue 0 eligible of 128 before / 132 after; no `gate-direct` or `held (expired)` entries → 0 confirmations, 0 strategies. Event bots (paper): `twap_fade_60m` 36 closed (+23.4 bps), `twap_follow_15m` 38 closed (−10.6 bps); cost 9.2 vs model 11.0 bps. Fast lane `p6_short_3d`: 0 events. Paper: `xs_reversal_3d` +0.15 % (9.9 d), `xs_volume_shock_follow` −1.22 % (3.9 d, stop −14.3 %).
- **Checked without a file**: announcement kinds in the explore window re-counted: `binance_network_upgrade` 3 notices, `binance_monitoring_tag_removed` 4 notices / 6 coins, token swap 21 with a symbol — all far below any floor. Upbit KRW **volume share** (Korean pump as volume, not premium) would be new, but event bars / cross panels carry only `kimchi` / `kimchi_mkt`, not Upbit volume; a hypothesis reading `up_klines` itself is not safe under the confirm cut. For a human: an `upbit_value_share` column on bars/panels would make it testable.
- **Screened 4 new hypotheses** (all pre-registered, all dead):
  - `xs_downside_beta_premium` (B9): t −0.82 @7d — beta asymmetry is not priced in Binance alts.
  - `xs_retail_ticket_shift` (R9, trade count): +28.7 bps @7d, t 0.92, short leg only.
  - `crash_resilience_follow` (F7): sign reversed — coins green on a −5 % BTC day give it back (follow @7d −233 bps, t −2.10; fade t 1.83, years 1/3).
  - `liquid_dump_continuation` (P4c): HL-tradable test of P4 / P7b. @7d −307 bps, t −0.38; liquid calm-market dumps rebound weakly @3d (+437 / median +52, t 1.73).
- **Learned**:
  1. The thin-vs-liquid asymmetry now holds on both sides: in sub-$20M coins coin-specific pumps round-trip (P6) and dumps continue (P4 / P7b); in liquid HL coins pumps continue (P3b) and dumps rebound (P4c). Liquid coins have enough two-sided capital to absorb a one-off seller; thin coins do not. The thin-coin flow edge is structurally unavailable on HL until HL lists such coins.
  2. Counter-market moves on BTC crash / rally days mean-revert within a week instead of revealing patient orders: a day-scale relative-strength signal during market stress is mostly noise or a squeeze.
- **Next** (unchanged): 2027-01-15 re-gate `xs_volume_shock_follow` once, unedited; HL-native H1 / H1b / H2 / W3 / W4 once `positions` is visible (~2027-01-25); Q1 after the Qiita S2-22 article (2026-12-22); W2 wallet forensics from ~2027-01-20. The Binance price / volume / announcement space is exhausted for HL-tradable coins: until the HL data arrives, runs should be short.

## 2026-12-16 [eq] run eq-20261216-130110 (first equity run after the adj_factor fix)
- [eq] **Screened 15 equity hypotheses** (all pre-registered; lines in wiki/hypotheses.md `eq:`): E5 ×2 redone with `md.dividends()`, E1 slow sector-residual reversal, connected-firm (peer) momentum, 52-week-high anchoring, tug of war (intraday − overnight), gross profitability, retail attention (extended-hours volume), peer earnings read-through (+ a post hoc larger-threshold variant), habitual beaters (E9 + announcement-return persistence), IPO lock-up, buyback window, insider/SBC window, sector-ETF momentum. **None reached the confirm rule** (best pre-registered rows: read-through big +1.6 bps t 0.03; read-through gross +23 / net −9.6). No confirmation attempted.
- [eq] Gated one ML strategy `eq_ml_shortflow_21d` (eq_ml family's first trial; survivorship-prone features excluded on purpose): **FAIL** (alpha −0.25, alpha SR −0.15, DSR 0.32, max DD −54 %, 3/6 windows, holdout alpha +0.40). wiki/failed/eq_ml_shortflow_21d.md.
- [eq] **Survivorship decides the sign of level signals.** Four textbook factors came out reversed exactly where the survivor list predicts: 52-week high (far-below-high names recovered), gross profitability (past unprofitable growers won), SBC issuers after earnings (rallied, not sold off), dividend payers before ex-dates (lagged). The factor sweep's top candidates (amihud_21 high, log_dv / log_mcap low, vol / idio vol / beta high at 5-21 d) are the same artifact: a name that was small, illiquid or volatile in the past and is in today's top-250 grew by selection. The confirm year is probably the MOST biased (selected on volume at its end). Do not build hypotheses or ML on those features; neutralise to log_dv / volatility or use ETF-only universes.
- [eq] Costs: a weekly rebalance of a 21-day cross signal still turns over ~40 %/week (~13 bps/week cost), a monthly ML book of 10 names 67 %/month. Events pay ~31 bps per round trip: gross effects found today (ex-div unwind +9, buyback window +6, read-through +23-35 bps per 5 d) all sit below it.
- [eq] **Implementation defect (for the human)**: `MLStrategy` / `_template_ml.py` with 5 + 5 names gives ~USD 31 per position; `execution.target_shares` trades whole shares only, so any stock above ~USD 31 gets 0 shares and the book hits SkipDay. ML strategies need a price cap in `universe()` (eq_accruals_ls used <= USD 90 with 6 + 6 names) or a larger allotment.
- [eq] Next: (a) ETF-only universes (sector, country, bond, commodity ETFs: no survivorship) for cross / timing ideas, e.g. E2 month-end rebalancing on SPY vs TLT as an `eq_timing` strategy; (b) any stock cross signal neutralised to size / liquidity / volatility terciles (rank within buckets) so the survivor drift cancels; (c) the earnings read-through has real gross (~23-35 bps / 5 d): only a cheaper execution (fewer, larger events, or combining it with E9 in one position) could clear costs, not another threshold.

## 2026-12-17 [eq] run eq-20261216-150302
- [eq] **Screened 14 equity hypotheses** (all pre-registered; lines in wiki/hypotheses.md `eq:`), built to be survivorship-neutral: cross signals ranked within thirds of liquidity (and of momentum / volatility / growth level), ETF events, calendar events, 8-K item events. **None reached the confirm rule; no confirmation, no strategy gated** (decision: gating a negative exploration only spends a trial and raises the family bar).
- [eq] **Neutralised cross signals have ~zero gross in today's 250 names.** Once ranked inside liquidity / volatility / level buckets, textbook anomalies give −20 .. +11 bps gross per month (frog-in-the-pan, MAX, residual momentum, revenue acceleration, rate beta), below the 15-30 bps monthly cost of a 0.5 / 0.5 long-short book. The positive "factor" results in reports/eq_factors.md are the level/size/volatility survivor drift, not anomalies.
- [eq] Survivorship again sets the sign of "bad news" events: dividend cutters, late reporters and equity issuers (8-K 3.02) all did BETTER than the universe afterwards. Do not short "bad-signal" stocks on this backtest universe; the forward universe will not have the survivor tailwind.
- [eq] Recurring real gross effects that stay below one round trip (~29-31 bps): pre-release run-up ~26-35 bps / 5 d (E9, three files now), month-end bond-vs-stock rebalancing ~9 bps / 5 d, crash-day residual rebound ~9 bps / 5 d, post-deal (8-K 2.01) +24 bps / 21 d. The commission (0.132 %/side) is the binding constraint for every event idea in large caps.
- [eq] 8-K item codes are a usable dated-event source (counts in the data: 5.02 5838, 1.01 2736, 5.07 2298, 2.03 1508, 3.02 338, 2.01 311, 2.05 147, 2.06 54). Hypotheses read them through `md._filings` (cut at the research cutoff like md.earnings()); a public `md.filings(items)` accessor would be cleaner (human-owned code).
- [eq] Screen caveat: a cross hypothesis whose scores are NaN between rebalances (calendar books) is charged only the change versus the previous book, not the exit and re-entry; write calendar ideas as events (round trip per event), as done here.
- [eq] Next: (a) the only gross effect seen in three independent files is the pre-release run-up (E9): a strategy that holds it ~2-3 weeks per quarter per name with very low turnover is the one cost-feasible form; test it as ONE gate-direct strategy only if a new angle raises gross above ~40 bps per position; (b) ETF-only timing (eq_timing family) needs a strategy file, not a hypothesis; (c) stop testing level-type fundamental signals on this universe until a point-in-time universe exists (eq_universe snapshots started 2026-12).

## 2026-12-17 (run 20261216-190108)
- **Leads / post-mortems**: no promoted leads (leads.md 19:01 UTC), no retired strategies, no gate-direct or held (expired)
  entries. Event bots (paper): `twap_fade_60m` 38 closed (+20.1 bps), `twap_follow_15m` 40 closed (−10.5 bps); cost 9.2
  vs model 11.0 bps (0.84). Fast lane `p6_short_3d`: 0 events. Paper: `xs_reversal_3d` +0.15 % (10.3 d),
  `xs_volume_shock_follow` −1.65 % (4.2 d, DD −1.8 %).
- **Confirmation #3**: the queue had one eligible entry, the human-written composite `xs_combo_v1` (explore e 82, t 3.70).
  `--confirm-next` → **FAILED**, e 1.67, net +47.0 bps / 7 d on the hidden year (explore +140). The composite kept a third
  of its explore edge: member selection on the explore window inflated it.
- **New data tried: HL builder-code fills** (R10, `research/chk_builder_flow.py`, pre-registered before running, no file
  because a screen cannot read builder fills and the explore window has no overlap with them). Fade of 3 d app-retail net
  taker imbalance on Dec–Apr (Binance 1h prices, HL gate window untouched): −16.7 bps/day, HAC t −1.33, 41 days. Dropped.
  Data notes added to wiki/markets/hl_builder_fills.md (b557 tiny before April; closed_pnl biased up because
  liquidations are not builder-routed; app retail buys dips, corr −0.22).
- **Checked without a file**: factor sweep has 0 candidates; funding-interval switches and the announcement kinds were
  already counted out (4 switches since 2023-12). No new Binance hypothesis file this run: every family in the
  do-not-re-propose index needs new data, and the only new data (builder fills) does not overlap the explore window.
- **Learned**: (1) a composite of five t ~ 2–3 members confirmed at e 1.7: weak signals selected on one window do not
  add up to e ≥ 20 on the next year, even with PBO 0.01 on the explore window; (2) builder-flow research needs either
  HL-window exploration (which then contaminates the gate) or the gate as the first test: the human should decide which
  (see 懸念 in the daily report).
- **Next** (unchanged): 2027-01-15 re-gate `xs_volume_shock_follow` once, unedited; HL-native H1 / H1b / H2 / W3 / W4 once
  `positions` is visible (~2027-01-25); Q1 after the Qiita S2-22 article (2026-12-22); W2 wallet forensics from ~2027-01-20.
## 2026-12-17 [eq] run eq-20261217-010108
- [eq] **3 hypotheses, 1 confirmation, 1 gate run** (lines in wiki/hypotheses.md `eq:`). Deliberately few: after ~45 failed large-cap anomalies, only mechanisms with a new angle on the cost problem were tested.
- [eq] `eq_levetf_decay_short` (short both legs of TQQQ/SQQQ and SOXL/SOXS vs near-cash ETFs, survivorship-free): explore +10.4 bps/week net, t 2.91, 7/9 years; **confirm FAILED** (e 0.26, newest year −3.5 bps/week, t −0.18). Not gated: the gate holdout is that same year, and the model's 1.5 %/yr borrow is far below the real fee on inverse ETFs (often 5-15 %/yr), which would eat ~8 bps/week. Do not re-version it without a borrow quote from moomoo (human question).
- [eq] `eq_announcement_volume_premium` (E9 restricted to names whose past releases drew heavy volume, Frazzini-Lamont): gross per 5 d doubled to +64.5 bps (all names: 26-35), net +33.1, t 1.42. Gated once unconfirmed (as the previous run pre-decided for gross > 40): **FAIL** (alpha +0.50 over 10 y, alpha SR 0.26, DSR 0.80, sign-flip p 0.03, but max DD −33 %, costs x2 −0.10, 4/6 windows, holdout −4.9 %). The premium is real but a 5-day event pays one ~30 bps round trip each; costs x2 kill it. E9 is closed for this account unless commissions fall.
- [eq] `eq_distracted_pead` (PEAD only on busy reporting days): gross +68.6 bps / 21 d vs +1.3 for all reaction days: the distraction split is large, but net +32.0, t 0.94 (event noise over 21 d). Lead, not evidence.
- [eq] Learned: attention conditioning (past release volume, busy days) is the one lens that consistently raises gross in these 250 names (E9 x2, E8 x50 vs unconditioned); both still sit at about 1-2 round trips of gross. Short-vol carry (leveraged-ETF decay) is the only survivorship-free positive result so far, but its cost is borrow, not commission.
- [eq] Next: (a) attention-conditioned drift with fewer, larger events (e.g. busy-day AND high-past-volume reactions, or a monthly cross book of distracted-day reactions to cut the event noise) as ONE new file with its own mechanism, not a threshold sweep; (b) ask the human for moomoo's borrow fee / availability on SQQQ, SOXS, TQQQ, SOXL before anything else on decay; (c) eq_event family now has 1 trial (DSR N grows).

## 2026-12-17 (run 20261217-070108)
- **Leads / post-mortems**: no promoted leads (leads.md 07:01 UTC), no retired strategies, confirmation queue 0 eligible of 135
  (only held / gated entries), so no confirmation and no strategy this run. Event bots (paper): `twap_fade_60m` 43 closed
  (+6.6 bps), `twap_follow_15m` 46 closed (−9.1 bps), cost 9.2–9.3 vs model 11.0 bps (0.84); fast lane `p6_short_3d` 0 events.
  Paper: `xs_reversal_3d` +0.15 % (10.8 d), `xs_volume_shock_follow` −0.84 % (4.7 d, DD −1.8 %).
- **Searched the announcement catalogue again for an untested notice kind** (aggregated titles): `binance_listing_other` is
  quote-pair additions, margin pairs (L18, not separable) and "Notice on New Trading Pairs & Trading Bots"; fiat-pair notices
  (TRY/EUR/BRL…) have no parsed symbol and are mostly pre-2023; leverage-tier notices are the 2023 BUSD perp delistings;
  `upbit_other` holds ~35 KRW listings without a coin in the title (cannot be used) and a few "유의 촉구" (caution-urging)
  notices. **No unused notice kind with enough HL-tradable events remains.**
- L2b (old spot coin gets its first Binance perp: holders can hedge for the first time): 23 of 180 launches, **0 on HL** →
  not written.
- D5 `xs_decoupled_residual_follow` (follow the BTC-hedged residual only where the coin decoupled from BTC): t 0.99 @7d →
  dropped. Plain or conditioned residual momentum in liquid alts is ~10 bps/day gross, under costs.
- **Data / scanner note**: `funding_extreme` printed z = −3.2e18 for NOT (a new HL coin with an almost constant funding
  history: `robust_z` divides by a MAD of ~0). Directional hits still enter the ledger; a MAD floor or a minimum history
  length would stop this (human-owned code).
- **State of the search**: with today's data, every Binance-side family in the do-not-re-propose index is dead or waiting
  for events (monitoring tag, free-token listings). New families need new data, not new thresholds. Data that would open
  one (human decisions): (a) Upbit KRW turnover (`up_klines.value_krw`) on event bars / cross panels = Korean share of a
  coin's turnover (Korean retail clientele by volume, not price: K1–K3 only used the premium); (b) a token-unlock calendar
  (L8 was tested only with placebo ages); (c) other venues' listing notices (Coinbase / OKX / Bybit) to widen L1 / L5 beyond
  Binance and Upbit; (d) HL trades and `positions` in research (planned ~2027-01-20 / -25).
- **Next**: unchanged — 2027-01-15 re-gate `xs_volume_shock_follow` once, unedited; H1 / H1b / H2 / W3 / W4 once
  `positions` is visible (~2027-01-25); Q1 after the Qiita S2-22 article (2026-12-22); W2 wallet forensics from ~2027-01-20.

## 2026-12-17 [eq] run eq-20261217-130110
- [eq] **7 hypotheses explored, 0 confirmations, 0 gate runs** (lines in wiki/hypotheses.md `eq:`). Three attention lenses on PEAD (Friday reactions, market-distraction days, quiet stocks), the pre-planned E9 + read-through combination, intraday follow-through after earnings gaps (open -> close), cross-asset ETF momentum (survivorship-free), and overnight retail sentiment before releases. No pre-registered row had net > 0 with t >= 2.
- [eq] No strategy gated on purpose: the strongest row (`eq_readthrough_premium_combo`, +13.3 bps net / 5 d, t 0.37) would spend an eq_event trial (raising the DSR bar for every later event strategy) with almost no chance to pass; eq_announcement_volume_premium (gross +64.5) already failed the gate on costs x2.
- [eq] Learned: (1) attention lenses are not reliable in this universe: busy days (+68.6 gross / 21 d) and past-volume (+64.5 / 5 d) raised gross, but Friday, market-distraction and quiet-stock lenses gave −54 .. +22; the two earlier positives may be chance among ~8 attention cuts. (2) Two premia in one position do not add (E9 26-35 + read-through 23 -> 45 gross): they overlap. (3) Intraday after earnings gaps the regular session neither continues nor reverses (gross −4.8 bps): the opening print is efficient for large caps.
- [eq] Not testable with the data (recorded so nobody re-plans it): leveraged-ETF rebalancing reversal (E4) happens close of t -> open of t+1, which no execution point can hold (entries are at t+1 close / open / pre, or post of t at x4 spread). Short VXX / UVXY (volatility premium) has the same borrow problem as eq_levetf_decay_short plus catastrophic spikes (Feb 2018): unsuitable for a USD 620 account.
- [eq] Next: (a) the 21-d row of `eq_overnight_sentiment_earnings` (+70 gross, t 0.81) and `eq_distracted_pead` share one thing: 21-d holds after the release window; a new file must state why 21 d before exploring, not borrow it from these rows; (b) with ~55 large-cap anomaly files failed, the honest next steps are structural, not another anomaly: wait for the point-in-time `eq_universe` (since 2026-12) or a cheaper commission tier, and consider asking the human whether the equity research cadence (2 runs/day) still earns its cost; (c) if one more ML trial is spent, use horizon 21 with event / earnings / session features only (low turnover), once.

## 2026-12-18 (run 20261217-190107)
- **Leads / post-mortems**: no promoted leads (leads.md 19:01 UTC), no factor-watch alarms, no retired strategies; confirmation
  queue 0 eligible of 137 (held / gated only) → no confirmation, no strategy. Event paper: `twap_fade_60m` 54 closed
  (+4.2 bps), `twap_follow_15m` 56 closed (−13.3 bps); both now pass the cost half of the pre-registered rule (>= 30 closed,
  realized 9.2-9.4 vs model 11.0 bps, ratio 0.85); the edge half still waits for the forward ledger. Fast lane P6: 0 events.
- **K5 / K6 tested on the new Upbit traded-value data** (only new data since the last run). Counts first
  (`research/chk_korea_share_dist.py`): 41 Upbit KRW coins in the explore window; median 24 h Korean share 5 % (BSV 32 %,
  ZETA 26 %, XRP / ONDO 16 %); 645 first-in-7-day share spikes (>= 3x the 7 d median, >= 10 %) with |kimchi| < 1 % but only
  **4 with kimchi >= +2 %**: the arbitrage keeps the price gap closed even when Korean volume triples, so K6's "chase" arm is
  untestable and the premium is not a useful filter.
  - `korea_volume_spike_fade` (fade the 24 h move at a Korean-volume spike, 1 d): **t −2.24, wrong sign**. The mirror follow
    has mean +33 / excess +48 (t 1.94) but a negative median: a few continuations, not a tradeable drift.
  - `xs_korea_abnormal_share_fade` (Korean share vs the coin's own 30 d baseline, cross 3 d): t −1.74, nothing in any cell.
  - Learned: Korean retail by volume is not a contrarian signal at hours to days in these 41 coins, by level (sweep), change
    (sweep) or abnormal share (this run). Together with K1-K4 the Korean family is closed (do-not-re-propose row updated).
    korea_share stays useful as a descriptive field (who trades a coin), e.g. inside an announcement event.
- **Not written (checked, no data)**: market-wide Korean activity as alt timing (K2 by volume): an event file sees one coin
  only and a cross book is dollar-neutral, so it cannot be screened with the current tools; it would be ~20 episodes anyway.
- **State of the search**: unchanged from the previous run: Binance-side families are mined out; the next real inputs are
  HL trades (~2027-01-20) and `positions` (~2027-01-25) in research, the Q1 article (2026-12-22) and the
  `xs_volume_shock_follow` re-gate on 2027-01-15.

## 2026-12-18 [eq] run eq-20261218-010108
- [eq] **5 hypotheses explored, 0 confirmations, 0 gate runs** (lines in wiki/hypotheses.md `eq:`): revenue-confirmed SUE at the 10-Q filing, SUE vs price disagreement at the 10-Q, non-earnings 8-K news (items 1.01 / 7.01 / 8.01) with a > 2 σ reaction, volume-confirmed earnings reactions, and 3-year reversal across 25 sector / country equity ETFs (survivorship-free). No pre-registered row had net > 0 with t >= 2; the best was `eq_8k_news_reaction_follow` (gross +52 / net +15 bps per 21 d, t 0.35). No unconfirmed strategy gated: it would only spend an eq_event trial.
- [eq] **Data finding**: fundamental fields (`_sue`, `_q`, ...) update when the 10-Q / 10-K is filed, a median 2 days after the 8-K earnings release (25 % >= 9 days). Earlier SUE tests on reaction days were partly stale; noted in wiki/methods/equity_research.md. Re-tested at the filing day: still no drift (gross −3 bps / 21 d).
- [eq] Learned: when the filed EPS surprise and the post-release price disagree, the price was right (fade gross +73 bps / 21 d, post hoc): the market prices something the statements do not show (guidance). Fundamental surprise signals without consensus or guidance data are not usable in these 250 names.
- [eq] Sizing note for any future ETF timing strategy: SPY (~USD 670) is one share of the whole allotment; `US.SPYM` (S&P 500, ~USD 79, data since 2017-10) and sector SPDRs (USD 43-155) are the affordable instruments.
- [eq] Next: the anomaly route in this universe is exhausted (~60 files, 0 confirmations). Honest options: (a) wait for a point-in-time universe (`eq_universe` snapshots since 2026-12) before any level signal; (b) one `eq_timing` strategy on affordable ETFs (e.g. volatility-managed SPYM exposure, Moreira-Muir) as a single gate-direct trial in a fresh family, only if the human agrees that gate-direct timing without a screen is acceptable; (c) human question: is twice-daily equity research still worth running at the current commission (0.132 %/side)?

## 2026-12-18 (interactive session with the human, no agent run)
- **New entry point: venue rules ("rule-first")**, human request. Counterparty-first stays the frame; rules are a second way in, because the forced party is whoever a published rule constrains. Procedure and the boundary (published rules only; never software defects, manipulation, wash trading or vault gaming) in [counterparty map 2](methods/counterparty_map.md). Candidates VR1–VR7 in the [hypothesis library](methods/hypothesis_library.md): VR1 liquidation clip schedule and VR2 funding pinned at the cap are the main ones; VR3 is a data-quality check of `funding_extreme`; VR4 (OI cap / leverage cut) needs a human collector decision; VR5–VR7 are low-priority or measurement-only.
## 2026-12-18 [eq] human decision (interactive session)
- [eq] **Human approved option (b) of run eq-20261218-010108**: implement ONE `eq_timing` strategy on affordable ETFs (volatility-managed exposure, Moreira-Muir style, e.g. `US.SPYM` and / or sector SPDRs) in `strategies/eq/` and gate it once, gate-direct without a screen (`hypothesis: eq_vol_managed_etf gate-direct (unconfirmed)` in the docstring). Rules: choose the volatility window, target and instruments from the mechanism before running anything (prefer one PARAM_GRID point that averages a few pre-chosen lookbacks); `--dry-run` only for debugging; one recorded `botterter eq backtest` run; if it fails, do not tweak and re-gate (record it in wiki/failed/ like any other). Respect whole-share sizing (`md.affordable`).
- [eq] **Allotment raised to 1,000,000 JPY** (human decision 2026-12-18, `capital_jpy` in config/moomoo_risk_limits.yaml): about USD 6,400; the smallest live size (x pilot_fraction 0.5) is ~USD 3,200, i.e. ~USD 800 per name in a 2 + 2 book. `md.affordable()` now keeps most of the 250 names, and SPY (~USD 670) fits as one instrument: the "USD 620 / ~USD 77 per name" figures in older notes (and in CLAUDE.md) are out of date. The gate-direct ETF timing strategy above may use SPY or sector ETFs freely.

## 2026-12-18 (run 20261218-070108)
- **Leads / post-mortems**: no promoted leads (leads.md 07:01 UTC), no factor-watch alarms, no retired strategies;
  confirmation queue 0 eligible of 137 (held / gated / ineligible only) → no confirmation, no strategy. Factor sweep:
  the only candidates are `volume_trend_7d` @1/3/7 d (q 0.068), a sister of the gated `xs_volume_shock_follow`
  (attention): not written (one strategy per idea; `xs_participation_shock` is held for the same reason). Event paper:
  `twap_fade_60m` 62 closed +6.5 bps, `twap_follow_15m` 64 closed −13.2 bps (cost ratio 0.84–0.85; the ledger decides
  the edge). Quote simulator: no leads, all pools −5.5 to −5.8 bps.
- **Venue rules (map 2), first pass on what is testable today**:
  - VR2 (funding pinned at the cap): **not testable** — the per-coin maximum |settled rate| occurs once per coin on the
    95 bulk coins (APE twice); Binance caps do not bind on these coins, HL's 4 %/h never.
  - VR3 (HL dead band; HL `funding` 2026-05..11 is visible): funding exactly at the 0.00125 %/h baseline in 64–75 % of
    coin-hours, **78 % of coin-weeks have funding MAD 0**; |rate| >= 5 bps/h is rare (0.04–0.38 % of hours) and comes
    with 2–13x the median hourly move, so not single-sweep artefacts. Lesson: any z-score of HL funding measures
    "left the dead band"; read `funding_extreme` HL hits that way.
  - VR5: no HL coin stops printing funding in the visible window — nothing to count until `universe` is visible.
  - Seed-tag spot listings (Binance restricts retail access): 76 notices, 29 of 109 coins on HL, and spot-listing
    events of coins with a perp were only 20 in L5 → not written.
- **P6 mechanism check `round_hour_pump_fade`** (the only new file): P6 events whose event minute is 00–05 of an hour
  = **154 of 779 (20 % in 10 % of the minutes)**; @3d +463 / +744 bps, same-age excess +395 (t 3.97) vs P6 overall
  +322 / +328 (implied off-hour rest ≈ +287). Scheduled pump-group bursts are over-represented and fade more: the
  organiser story behind the P6 fast-lane bot holds. Sister of P6: never confirmed or gated (154 < 300 anyway).
- S3 (Amihud illiquidity premium) answered by the sweep without a file: long-illiquid is negative (t −2.2 to −2.5).
- **State of the search**: unchanged. Binance-side families mined out; every new rule-first idea testable today is
  either not binding (VR2) or descriptive (VR3, VR5). Real inputs: HL trades (~2027-01-20) and `positions`
  (~2027-01-25) for VR1 / H1 / H1b / C3b, `venue_limits` (~2027-02-01) for VR4, Q1 article (2026-12-22),
  `xs_volume_shock_follow` re-gate on 2027-01-15.

## 2026-12-18 [eq] run eq-20261218-130108
- [eq] **0 hypotheses explored, 0 confirmations, 1 gate run** (the human-approved gate-direct eq_timing strategy). No new hypothesis files: the remaining untested event ideas (8-K 2.03 debt issuance, buyback cuts) are bad-news shorts, which survivorship reversed in every earlier file; survivorship-free ETF ideas left need beta-scaled books the screen cannot express. Sweep candidates unchanged (amihud / log_dv / log_mcap survivor drift); no forward-watch alarms.
- [eq] `eq_vol_managed_etf` (Moreira-Muir on 8 sector SPDRs, traded as the overlay = short each sector by the cut a managed book would make): **FAIL** — alpha +0.161 / 10 y, alpha SR 0.32, DSR 0.847, 5/6 windows, holdout +0.003, costs x2 +0.136, 165 trades; failed sign-flip (p 0.134) and raw max DD (−28.7 %). wiki/failed/eq_vol_managed_etf.md.
- [eq] **Structural: volatility management cannot pass the equity gate in either form.** An always-invested managed book is ONE trade (sign run) since 2015 → min_trades_oos 30 fails (SPY-only overlay: 13 OOS episodes); the overlay form has many trades but bleeds raw return in a bull market (beta < 0), and the drawdown check uses raw P&L, not alpha. My mistake: I did not foresee the raw-DD effect before the recorded run. Re-test only if the human changes a rule (trade count for eq_timing, or DD on alpha for overlays); do not re-version the file.
- [eq] **Data problem**: 70 % of 2015 daily bars in eq_klines have turnover 0 (SPY 195 days; 2016 208 bars, later ~0). The gate's tradable filter (20-d median dollar volume ≥ USD 20 M) zeroes those days in the full run but `check_causality` re-runs the strategy unmasked → a false "look-ahead" for any strategy holding a name on such days. Work-around: apply `md.tradable(2e7)` inside weights(). Human: refill 2015 turnover (or compute it from volume × close) and/or mask in the causality re-run.
- [eq] Next: (a) nothing new is worth a trial until the point-in-time universe has history or the human answers the gate-rule question above; (b) the vol-managed alpha was positive in 5/6 windows (a weak but consistent sign): if the human changes the rule, the same file can be re-gated as a new decision, not tuned; (c) the open human question from eq-20261218-010108 (research cadence at 0.132 %/side commission) still stands.

## 2026-12-19 (run 20261218-190108)
- **Leads / post-mortems**: no promoted leads (leads.md 19:01 UTC), no factor-watch alarms, no retired strategies;
  confirmation queue 0 eligible of 138 → no confirmation, no strategy, no gate run. Factor-sweep candidates unchanged
  (`volume_trend_7d` @1/3/7 d, sister of the gated `xs_volume_shock_follow`: not written). Quote simulator: no leads.
  HL-collected trades / market_ctx / candles are still not visible to research (view ends 2026-11-04, the collector
  started later); only the HL funding backfill (2026-05-10..) and builder fills (2025-12-16..2026-11-03) are.
- **VR8 (new benchmark rule): US spot-ETF fixing window 15:00–16:00 ET** — dead. No drift into the window and no
  reversal after it on BTC / ETH / SOL (fade +0.1 bps @1h, +5 @4h, weekends alike). Quick check, no file: the event
  screen hedges every markout with BTC, so BTC / ETH timing cannot be screened.
- **T1, post hoc from the placebo hours: weekday 17:00–18:00 New York time is up** — BTC +8.2 bps (t 3.8), ETH +13.1
  (t 4.0) per hour, the top of 96 clock cells (24 h x weekday / weekend x 2 coins; Bonferroni p ≈ 0.006–0.014). It follows
  US daylight saving (21 UTC in summer, 22 UTC in winter), is flat on weekends and weak on Fridays (Mon–Thu 8–15 /
  11–20 bps, Fri 1 / 7): the shape of the CME Globex daily halt (17:00–18:00 ET Mon–Thu, the weekend from Friday 17:00),
  not of the Asia open. Both explore years positive but decaying (BTC 10 → 6, ETH 17 → 10). As the hourly runtime would
  trade it (17:11 → 18:11 ET) BTC +8.5, ETH +13.5 gross vs ~9 bps HL taker round trip (maker-first ~3).
  Not evidence: found by looking, mechanism unproven, and no tool confirms single-asset clock timing. Raised to the
  human (one pre-registered cell on the unseen year: long BTC + ETH 17:11 → 18:11 ET Mon–Thu).
- L9c (Binance stops lending a coin on margin → forced short buy-in): 66 coins, but all in 2022–2023 (1 coin row in
  2024): nothing inside the 1m explore window. Not testable.
- Lesson for the next run: hour-of-day structure tied to TradFi schedules (US close, CME halt) is the one family the
  tools cannot test, because every screen hedges with BTC and removes the market move. Do not write event files for it.
- **State of the search**: unchanged. Real inputs: HL trades (~2027-01-20), `positions` (~2027-01-25),
  `venue_limits` (~2027-02-01), Q1 article (2026-12-22), `xs_volume_shock_follow` re-gate on 2027-01-15.

## 2026-12-19 [eq] run eq-20261219-010109
- [eq] **3 hypotheses explored, 0 confirmations, 0 gate runs** (lines in wiki/hypotheses.md `eq:`): cash-flow surprise at the 10-Q filing (`eq_10q_cash_gap`), sector Halloween rotation on SPDRs (`eq_halloween_sector_rotation`, survivorship-free), gold-miner catch-up GDX vs GLD (`eq_gold_miner_catchup`, survivorship-free). No pre-registered row had net > 0 with t >= 2. Two more ideas (S&P 500 eligibility proxy, dividend initiations) were dropped after an event count (19 / ~24 events) before any return was read.
- [eq] No strategy gated on purpose: the strongest row (`eq_gold_miner_catchup` +23 bps net / 21 d, t 0.62) would spend a trial with almost no chance at the gate, as in eq-20261217-130110.
- [eq] Learned: (1) the Halloween sector effect ran the wrong way in 2015-2025 (defensives did not win the summers; 2/11 years positive). (2) Again a 21-d event lens shows ~+40-45 bps gross (cash gap +44, gold pair +43) with t < 1: in this universe 21-day event noise (~8 % per name) needs thousands of independent events or ~3x the gross to reach t 2. (3) Event counts for "rare corporate firsts" (first profit, first dividend) are 20-30 in 250 names over 11 years: not testable here.
- [eq] Next: (a) unchanged from the last two runs: the anomaly route is exhausted; real new inputs are the point-in-time universe (`eq_universe` since 2026-12) and the human's answers (gate rule for eq_timing trade counts, borrow fees on leveraged ETFs, research cadence); (b) if a run must explore, prefer survivorship-free ETF books with >= 10 genuinely traded names (sector / country) so the noise falls; (c) the 2015 turnover-0 data problem from eq-20261218-130108 is still open (human).

## 2026-12-19 human decisions (interactive session)
- [eq] **2015 turnover-0 problem fixed** (commit c7e4d6d, human decision): `EqMarketData.dollar_volume` falls back to volume x unadjusted close where moomoo's turnover is 0 (2015 tradable share 24 % -> 89 %), and the gate's causality re-run (`dev_check`, `evaluate_equity`) now applies the same tradable mask as the gate's weights. Strategies no longer need `md.tradable(2e7)` inside weights() as a work-around. 2015 figures of earlier equity screens / gate runs shift slightly; do not re-gate a failed file because of it.
- [eq][hl] **Research cadence stays at 2 runs per day** for both HL and equity (human decision, asked by eq-20261217..20261219 and HL 20261218-070108): do not raise it again unless something new (e.g. the research cost or yield changes materially).
- [hl] **T1 (weekday 17:00-18:00 ET drift in BTC / ETH) dropped** (human decision): no confirmation, no gate-direct strategy, no clock-hour cells in the factor sweep. Do not re-propose it without new evidence from outside the explore window.
- [hl] **Builder-flow hypotheses: option (a)** of HL run 20261217 (human decision): do not explore builder fills on the HL period; write ONE strategy per idea from its mechanism alone (pre-registered in the docstring: signal, lookback, horizon, side, universe), gate it once as the first test (`hypothesis: <name> gate-direct (unconfirmed)`), then judge it by the gate holdout, the forward ledger and paper. The usual rules apply: no tweaking after the recorded run, small PARAM_GRID (prefer one point averaging pre-chosen lookbacks).
- [eq] **eq_timing trade-count rule unchanged** (human decision): `min_trades_oos` keeps counting sign runs for timing books too, and the drawdown check stays on raw P&L. `eq_vol_managed_etf` failed on sign flip (p 0.134) and raw DD anyway, so no rule change would have passed it; do not re-gate it and do not raise the rule question again.

## 2026-12-19 (run 20261219-070108)
- **Leads / post-mortems**: no promoted leads (leads.md 07:01 UTC), no factor-watch alarms, no retired strategies
  (registry: all 7 HL strategies rejected); confirmation queue 0 eligible of 139 → no confirmation. Factor sweep
  candidates unchanged (`volume_trend_7d` / `volume_shock`, sisters of the gated `xs_volume_shock_follow`: not written).
- **Builder flow, first strategy under the human's option (a)**: `bf_attention_herding_fade` (Barber et al. 2022
  herding on HL builder fills: share of distinct app users per coin, 1 d + 3 d spike vs 30 d mean, short top 20 % /
  long bottom 20 %, 5-day tranches, data of day d used from d+2 06:00 UTC). Written from the mechanism only, gated once:
  **FAIL** — OOS −9.54 %, SR −1.94, DSR 0.13, 1/4 windows, costs x2 −13.3 %, alpha vs BTC −0.08 (beta −0.05),
  holdout +1.3 %. Coins that drew the app crowd went UP over the next 5 days, the opposite of Robinhood herding.
  Do not flip the side (that would be tuning to the gate). Consistent with the descriptive note that app retail buys
  dips (a herding day is often a dip-buying day before a rebound).
- Builder ideas NOT written after this result, on purpose: Kaniel-style "retail provides liquidity" (follow the app
  net imbalance) and "app clientele level" (short coins with a high app share). Their side would now be chosen with
  correlated information (this gate result and the R10 Dec–Apr check, fade t −1.33). If a later run writes one, it
  must say so in the docstring; better to wait for a forward / paper record of something pre-registered.
- **C17 funding-volatility disagreement** (`xs_funding_disagreement`, new trigger in the dead funding family): follow
  @7d −32 bps, t −1.11, years 0/3 — dead. Funding volatility adds nothing to the funding family.
- Search state: the Binance announcement catalogue is fully mined (re-counted today: leverage-tier updates 30 titles /
  12 coins, seed-tag removals 2, pre-market perps 29, auto-invest 3 — all below the event floors). Real new inputs
  remain HL trades (~2027-01-20), `positions` (~2027-01-25), `venue_limits` (~2027-02-01), the Q1 article
  (2026-12-22), and the `xs_volume_shock_follow` re-gate on 2027-01-15.
- Gate note (reported to the human): the long-history re-run of a builder-flow strategy counts 2.5 evidence years
  although builder fills start 2025-12-16 (the strategy is "active" before HL history from 2026-01, so the n/a rule
  does not trigger). Pass/fail was unaffected (reference only), but data confidence / live sizing would be overstated
  for a builder strategy that passes.

## 2026-12-19 (design review of the three domains, HANDOFF_REVIEW.md; interactive session, measurement only)
- Measured first (`research/design_review_check.md`): the recorded HL gate run ignored the 45-day holdout since 2026-12-07 (`respect_cutoff` inverted in `cmd_backtest`) -> fixed and pushed (915034a, human decision 2026-12-19). The gate's `--days 200` gave 160 OOS days (required annual SR 2.87 at N = 20).
- **human decision 2026-12-19 (B1)**: the HL gate window is all HL 1h history (`history_days: 0`; 178 days today, 365 in 2027-08). B2 (Binance after the explore window as evidence) not built: research sessions see Binance `candles_1h` / `funding` up to 45 days ago and HL data overlaps the confirm year, so that year is only half hidden (also for `--confirm`). Queued in reports/decisions.md (`confirm-year-visible-to-research`).
- **human decision 2026-12-19 (A)**: equity guidance read from earnings press releases by the Claude Code CLI (Haiku; no API key), pilot 200 then the full history between research runs. Pilot: action agreement 133 / 134 with blind hand labels. `md.guidance()`, features `guid_*`, daily step in `eq update` / `eq fundamentals`.
- **human decision 2026-12-19 (C, data)**: Dukascopy stalled (HTTP 503) -> XM's own bars stand in (`data/fx_xm_hist`: D1 since ~2007, H1 since 2021-12).
- **human decision 2026-12-19 (C, sweep)**: portfolio tests (one rule as a basket per asset class and over all instruments, vol-sized, + time-series momentum), own BH family; the lab trades basket cells.
- **human decision 2026-12-19 (C, release rule)**: H1 and faster flatten at high-importance releases; H4 / D1 keep their position and add nothing (engine and gate by the strategy's timeframe). Measured cost of flattening an always-held book: ~11-20 % a year. Takes effect when config/fx_risk_limits.yaml (human-only) gets `event_scale_slow` / `event_slow_min_tf_hours`.
- **human decision 2026-12-19 (D)**: research prompts and CLAUDE.md follow A-C; the research frequency (twice a day) is unchanged.

## 2026-12-19 [eq] run eq-20261219-130108
- [eq] **0 hypotheses explored, 2 pre-registered, 0 confirmations, 0 gate runs.** The only genuinely new input since the last run is the guidance read from earnings press releases (`md.guidance()`, human decision 2026-12-19). Its research view holds only the pilot: 107 releases with a `dir` label (2015-2025, 3-22 per year), 32 with a direction (22 raised, 10 lowered / withdrawn); `eps_chg` 24 and `rev_chg` 17 values; `opm_dir` 19. Not testable yet.
- [eq] Pre-registered two guidance hypotheses BEFORE any guidance return was read (only event counts): `eq_guidance_revision_drift` (follow the outlook direction 21 d) and `eq_guidance_price_disagree` (outlook vs reaction-day price disagree, follow the outlook 21 d; a subset of the first: confirm at most one). **Explore trigger (fixed now): the first run that counts >= 500 releases with dir != 0 in the view** (`.venv\Scripts\python.exe research/eq_run/guid_events_count_20261219.py`, counts only) explores both once, unchanged; below that, do not explore (a noisy first look tempts edits). Read the long side separately (survivorship biases the lowered-guidance shorts).
- [eq] Not registered on purpose: a pre-market version (`pending_guidance` at EXECUTION pre). The move-based after-hours files (eq_ah_earnings_follow, eq_earn_gap_intraday_follow) failed, and live readiness depends on the LLM reading the release between the 20:40 JST `eq fundamentals` task (06:40 ET) and the 08:00 ET trade. Revisit only if the close-execution drift exists.
- [eq] Sweep candidates (2026-12-18) unchanged: all 32 are size / liquidity / volatility (amihud_21, log_dv, log_mcap, idio_vol, range_21) = today's-survivor signature; accruals (low) at 1 d is the only other (eq_accruals_ls already failed the gate). No leads in reports/eq_leads.md.

## 2026-12-19 [fx] human decision: collect on Standard only
- [fx] The KIWAMI demo account is no longer collected (`collect: false` in config/fx.yaml; terminal closed, bridge task disabled). Cause: with 16 GB of RAM, two MT5 terminals loading every instrument's M1 plus other apps sent both terminals into paging, and quotes / bars were missing 22:30 .. 23:20. Standard is the trading account; KIWAMI only if swap-based strategies stop mattering.

## 2026-12-19 (run 20261219-190103)
- **Leads / post-mortems**: no promoted leads (leads.md 19:01 UTC), no factor-watch alarms, no retired strategies
  (all 8 HL strategies rejected), confirmation queue 0 eligible of 139 (no held entry expired) → no confirmation, no
  gate run. Factor sweep candidates unchanged (only `volume_trend_7d` / `volume_shock`, sisters of the gated
  `xs_volume_shock_follow`).
- **No hypothesis file written, on purpose.** HL-collected data (trades, l2, market_ctx, positions) is still entirely
  inside the 45-day holdout (research view: HL `funding` and `candles_1h` only, to 2026-11-04), and exploring HL-period
  data would contaminate the gate's walk-forward. Every Binance-bulk family is in the do-not-re-propose index. Three
  remaining announcement angles were counted before any file: seed-tag spot listings on coins with a perp (25 events),
  launch-leverage split of new perps (23 low-leverage launches; 2025 titles omit leverage), BNB staking demand at
  Launchpool / Megadrop (one coin). None can reach the queue floors.
- **Learned (L26, descriptive)**: BNB beats BTC by +229 bps (t 4.0) in the 72 h BEFORE Launchpool / Megadrop notices
  (HODLer control +25), and does nothing after them (+44 @1d, t 1.2; ≈ 0 @3–7 d). Binance launches farms when BNB is
  strong, or the demand front-runs the notice; either way the notice is not a tradable signal.
- **State of the search**: unchanged. Real new inputs: HL trades (~2027-01-20), `positions` (~2027-01-25),
  `venue_limits` (~2027-02-01), HIP-3 (~2027-01-29), the `xs_volume_shock_follow` re-gate on 2027-01-15. Until then a
  run that writes no file is the honest outcome; do not refill the queue with dead-family variants.

## 2026-12-20 [fx] run fx-20261219-220103 (first FX research run; no strategy gated)
- [fx] Data actually available in the research view: XM's own D1 bars for 52 instruments (forex 2006-12 .. 2025-12,
  indices 2011-, BRENT / NGAS 2017-, BTC 2013-) and XM H1 2021-12 .. 2025-12. Dukascopy has only EURUSD, and only
  2015-01-01 .. 2015-02-26 (984 H1 / 41 D1 bars). `FxHistory.raw` keeps that Dukascopy stub instead of XM's EURUSD
  because its fallback rule compares only start dates: **EURUSD is unusable in strategies until fixed** (concern filed).
  The 2026-12-19 09:44 sweep (163 tests, all EURUSD H1 on those two months) predates the XM fallback (20:41): ignore it.
- [fx] XM bars in the research view have spread 0 (every symbol, H1 and D1): `FxHistory._xm` takes `point` from
  `fx_symbols`, which the research cut hides until ~2027-02-01. Research scripts must use the class floors / the
  measured spreads in `reports/fx_symbols.md`; the recorded gate run (no cut) sees points, swaps and fx_quotes.
- [fx] **Swaps decide most multi-day ideas on XM Standard.** reports/fx_symbols.md: GOLD long -74.84 points/day
  (~7 %/yr), USDJPY short -29.59 (~7 %/yr), AUDJPY short -16.59, AUDNZD short -12.76; credits are not counted by the
  gate. A diversified D1 basket at gross 1 has ~5 % vol, so ~3 %/yr of paid swaps is a Sharpe drag of ~0.6. Holds
  that end before the server midnight pay nothing: intraday (H1, flat by 21:00 UTC) or few-day holds are where an FX
  edge has to live here; the H1 history is only 2021-12+ (~4 years in view).
- [fx] Measured (research/fx/: trend.py, ideas1.py, xs.py, xs2.py, tom.py, meusd.py, gotobi.py, intra.py,
  ldnbrk.py): 11 classic ideas, none with gross Sharpe above ~0.4 that is stable; lines in wiki/hypotheses.md.
  Closest: gotobi yen-weak at 8-9 JST (+2.0 bps/day, t 3.2, but = one spread round trip) and weekly currency
  reversal (gross SR 0.2-0.4, phase-fragile, swap-negative).
- [fx] Next: (1) once EURUSD is fixed and the next sweep runs on XM history for all instruments, read its leads and
  portfolio tests first; (2) swap-free intraday ideas on H1 with the tightest Standard spreads (USDJPY, EURJPY,
  GBPUSD, GOLD 1.4 bps, US500 1.1, GER40 1.1, JP225 1.5): e.g. the London 16:00 fix reversal, the NY-session
  reversal of the London move, index overnight gap fade; (3) KIWAMI's lower spreads would change the gotobi
  arithmetic (USDJPY 0.8 bps) but the human decided Standard only (2026-12-19).
## 2026-12-20 [eq] run eq-20261220-010103
- [eq] **2 hypotheses explored, 0 confirmations, 0 gate runs.** `eq_preannouncement_follow` (off-cycle 8-K 2.02 = pre-announcements, follow 21 d: 83 positions, follow t −1.20, fade leaning) and `eq_buyback_accel_drift` (actual buyback acceleration / cut at the 10-Q, follow 21 d: t −1.63, gross −15) both dropped. A third idea (10-Q filed late vs the firm's habit) was dropped on its event count (253, ~23 / year) before any return was read.
- [eq] Guidance trigger not reached: the research view holds 228 releases with dir != 0 (149 raised / 79 lowered; 12-19: 32), so `eq_guidance_revision_drift` / `eq_guidance_price_disagree` stay unexplored (trigger 500, `research/eq_run/guid_events_count_20261219.py`). The backfill grows it fast: re-count first thing next run.
- [eq] Sweep (2026-12-18) unchanged: candidates are size / liquidity / volatility / beta (survivor signature), accruals (failed gate), share_change high (issuers win = survivor). No forward-watch alarms.
- [eq] Learned: off-cycle earnings releases are rare in large caps once monthly-sales reporters are removed (~50 / year before the σ filter, ~8 / year with a >2 σ move); a 2 σ threshold cuts event studies here by ~8x, so plan counts with it. Buyback amounts are in `buybacks_q` (positive USD; GS has no `revenue` field at all).
- [eq] Next: (a) re-run the guidance count; at >= 500 explore both pre-registered guidance files unchanged; (b) otherwise nothing new merits a trial until `eq_universe` has history.

## 2026-12-20 (run 20261220-070108)
- **Leads / post-mortems**: no promoted leads (leads.md 07:01 UTC), no factor-watch alarms, no retired strategy (all 8
  HL strategies rejected), confirmation queue 0 eligible of 139 (no held entry expired: monitoring_tag_short /
  free_token_listing_short until 2027-06-30, xs_participation_shock until 2027-03-31) → no confirmation, no gate run.
  Sweep candidates unchanged (volume_trend_7d ×3, volume_shock @7d = sisters of the gated xs_volume_shock_follow).
- **No hypothesis file, on purpose** (same reasoning as 12-19): HL-collected data is inside the holdout and every
  Binance-bulk family is in the do-not-re-propose index. Announcement kinds re-counted (binance_futures_delist 67 /
  39 coins is already in `ann_delist_follow`; binance_alpha = new-perp launches; upbit_listing = L19 < 50 events).
- **VR4 pre-registered blind** (hypothesis_library row): we cannot open on a capped coin either, so only the cap
  exit (fade the spell's HL−Binance basis, 4 h) and max-leverage cuts (fade the crowded funding side, 24 h) are
  tradable; count floor >= 20 events / 8 coins, kill rule excess t < 2. Run it first thing once `venue_limits` is
  visible (~2027-02-01), without changing thresholds.
- **Inbox clue**: `basis_divergence` #2342 PNUT "HL rich +1319 bps (usual +2169)": the scanner compares HL 1m
  last-trade closes with Binance, so an OI-capped thin coin (PNUT was capped on the first venue_limits poll; quote
  sim spread 68 bps) shows a 72 h median HL premium of ~22 %. Either a stale last trade or a real capped-market
  dislocation (HL funding would then sit near its cap). Filed as a concern; PNUT has no HL candles / funding in the
  research view (HL `candles_1h` covers 111 coins), so it could not be checked here.
- Wiki inconsistency noted, not resolved (no web): `markets/hyperliquid.md` gives HL's funding cap as 0.5 %/h,
  the VR2 row says 4 %/h. Whoever next reads HL's docs should fix one of them.
- Event paper cost check (measurement, not edge): twap_fade_60m 86 closed, realized round trip 9.4 vs model 11.0 bps
  (0.85); twap_follow_15m 89 closed, 9.2 vs 11.0 (0.84) — both under the 1.5x cost bar; the edge waits for the ledger.

## 2026-12-20 (design re-review of 9b27bb5..ea473c2; interactive session, code only, no data on this PC)
- **human decision 2026-12-20 (FX research cut)**: research sessions see `fx_bars` / `fx_quotes` only up to the bulk cutoff (newest 365 days hidden), like `fx_duka`. XM's backfilled bars became the FX gate's history and holdout year on 2026-12-19, and research still saw them up to 45 days ago, so the holdout year leaked. `fx_symbols` keeps the 45-day cut with `price` / `notional_1lot` / `margin_1lot` NULL in research (specs, swaps and leverage stay). `data/query.py`.
- **human decision 2026-12-20 (FX sweep swaps)**: the sweep charges swaps as the gate does (newest `fx_symbols` snapshot of the gate's bridge, paid swaps only, credits not counted, per rollover crossed, x3 on the triple day, on the side traded; column `swap_bps`, in `net`). Lead counts in `reports/fx_factors.md` will drop for carry and crypto-CFD cells held for days: compare the next sweep with the last one before reading leads. The lab's shadow returns still exclude swaps. `fx/sweep.py`, helpers shared with `fx/backtest.py`.
- **human decision 2026-12-20 (HL evidence years)**: the long history counts as evidence only its OOS bars from the strategy's first position (and the Sharpe over the same bars). Fixes the builder-flow overstatement reported on 2026-12-19 (2.5 years claimed for fills that start 2025-12-16). The pass / fail reference check is unchanged; the rules hash is unchanged (gate.yaml untouched). `backtest/gate.py`.
- **human decision 2026-12-20 (equity gate-direct)**: `config/moomoo.yaml` `research.gate_direct` lists hypotheses that are never confirmed (the confirm year holds ~200 directional guidance releases: t ~ 1.8 at a plausible effect, so e >= 20 almost surely fails and burns the file version). First entries: `eq_guidance_revision_drift`, `eq_guidance_price_disagree` (gate at most one). Explore as pre-registered (the >= 500 releases trigger of 2026-12-19 stands); if net > 0 and t >= 2 at 21 d, write ONE strategy with `hypothesis: <name> gate-direct (unconfirmed)` and gate it. `--confirm` refuses listed or gated names; `eq screen --status` and the strategy status show the route. `equity/screen.py`, `agent/strategy_status.py`.
- Tests: `tests/test_rereview_fixes.py` (7). Still open for the human / the operating PC: `confirm-year-visible-to-research` missing from reports/decisions.md although the 2026-12-19 entry above says it was queued; the guidance backfill; XM bar `spread` semantics and CFD roll gaps; 310 tracked files are stored with CRLF in git (265 under reports/, 24 hypotheses, 7 src, 7 wiki incl. this log; the rest LF): agents on the operating PC write CRLF and nothing normalizes it. A `.gitattributes` (`* text=auto eol=lf`) plus one `git add --renormalize .` on the operating PC would settle it.

## 2026-12-20 operating-PC memory (interactive session, code only; plan approved by the human)
- Cause: 16 GB RAM; on 2026-12-19 both MT5 terminals paged and quotes / bars went missing (KIWAMI collection stopped, entry above). Human instructions: **measure first**; implement only changes that keep the collected data, the trading and the judging identical; anything that changes behaviour is listed for a decision one by one, with the measurements.
- Measured on the development PC (28 threads): importing numpy + pandas + pyarrow + duckdb commits **807 MB** (working set 99 MB); with `OPENBLAS_NUM_THREADS=1` **67 MB** (97 MB). OpenBLAS reserves ~27 MB of commit per CPU thread in every process that imports numpy; there are ~8 resident Python processes. This fills the commit limit and the page file more than physical memory.
- Stage A (measurement, behaviour unchanged): `scripts/mem_watch.ps1` (5-minute CSV per process + system commit), `src/botterter/memstat.py` (`mem` with lifetime peaks in `data/_status.json`, `state/signals/_worker.json` + per-job `mem` log lines, the FX engines' `engine_status.json`). Next: ~24 h baseline on the operating PC (HANDOFF_MEMORY.md).
- Stage B (behaviour-neutral slimming, branch `perf/memory-light`, merged only after the baseline): BLAS 1 thread and DuckDB 4 threads in resident commands, the signal worker's heavy jobs and the collector's daily compaction in short-lived child processes, Bybit markets loaded for linear only, FX tasks started without PowerShell wrappers and no task for a bridge nothing uses, the lab evaluation read leaner.
- For a decision after the measurements (not implemented): MT5 "Max bars in chart" finite; no M1 bars for the stock CFDs; stock CFDs out of collection / Market Watch (reverses the 2026-12-18 "every instrument" decision); DuckDB memory_limit + spill directory for resident commands; schedule overlaps (09:30 fx duka + sweep, 10:00 equity research, 12:00 bulk, an overrunning 07:00 FX research, concurrent Claude CLIs); RAM 16 -> 32 GB.

## 2026-12-20 [fx] run fx-20261220-100107 (one strategy gated: fx_index_dip_buy FAIL)
- [fx] The 10:19 sweep is the first on XM history for every instrument (EURUSD fallback fixed: XM H1 2021-12+ / D1 2007+). 118 single leads + 8 portfolio leads. **55 of the single leads are hour_18 (reversed) / hour_21 / hour_22 on CHF / NZD / GBP crosses: the bid-close rollover artefact** (research/fx/rollover.py: bid closes fall 1.5-3.5 bps into the 21:00 / 22:00 UTC closes and recover; scales with each cross's rollover widening; XM's bar `spread` under-states it). The lab now trades 11 generated `sweep_hour_*` files built from them: expect them to lose on real spreads. Concern filed. Ignore hour leads at 18-23 UTC until the sweep scores them on mid / the rollover spread.
- [fx] Portfolio leads are all index-basket reversion in calm regimes (D1, 5 d). In absolute terms the L/S version dies after 2021 (short leg loses the drift; the sweep's "beyond holding" score hides this). Long-only dip buying (RSI(14) < level, hold n, inverse vol, 9 index CFDs) is the honest form: gated as `fx_index_dip_buy` -> FAIL on sign-flip only (p 0.054); OOS +74 % unlevered, SR 0.49, DSR 0.62 (N 6), 5/6 windows, holdout +9.1 %, 401 trades. Family fx_reversion now has 6 trials.
- [fx] **The gate charged no swaps for the 9 index CFDs** ("fx_symbols missing" note) although reports/fx_symbols.md lists them (US500Cash long -1.31, US30Cash -9.06 per lot per night; ~2.5 bps/day at today's prices, ~the whole index drift). Probably `swap_rates` (fx/backtest.py:122) returns None for the index CFDs' swap mode (it handles modes 1, 5, 6 only); the note's wording does not distinguish "no rows" from "unsupported mode". Concern filed. Until fixed, any multi-day index / CFD strategy's gate result is optimistic by ~2.5 bps per unit-day held long.
- [fx] Index CFD arithmetic at XM Standard: always long nets Sharpe ~0.07 (drift ~2.8 bps/day vs swap ~2.5); after RSI dips the drift is 6-9 bps/day. Shorts receive small credits that the gate does not count.
- [fx] London 16:00 fix reversal (H1, 9 majors + GOLD): <= 1 bps, dropped. USDTRY and the FX H4 1-bar reversion cells: dropped on costs / exotic risk without measuring further.
- [fx] Next: (1) once index swaps are charged, nothing to re-gate from today (a new idea needs a new mechanism, not new params); (2) H1 history is 2021-12+, so the gate's 3-year OOS is tight for H1 / H4: prefer D1 ideas or wait; (3) candidates: a D1 reversion rule whose short side is restricted to below-SMA200 markets (trend-filtered both ways), metals / energy dip buying only if their swaps are visible in the gate's costs, and the month-end GBPUSD / USDCHF fix flow when more month-ends exist (n 42 now).
- [gold] 2026-12-20 (gold-20261220-120515) **No GOLD data in the research views**: fx_duka has only EURUSD H1 2015-01..2017-03 (no XAUUSD; Dukascopy refuses this PC since 2026-12-20 10:18), fx_quotes has no GOLD# rows before the cut, `fx gold profile` is empty. Exploration this run used the tester only.
- [gold] 2026-12-20 Tester: 1 of 5 runs worked (t20261220120919bdfa); the next 4 (two modules, two windows) ended "framework wrote no summary" within ~30 s each. Budget 5 of 10 used; stopped testing. Version vbfbd2874d789 of gold_session_orb got "no Result: line" from MetaEditor (not counted); inlining a method declared after its call and renaming `or_*` variables compiled -> likely a compile error that the runner reports as "tester cannot run here".
- [gold] 2026-12-20 Gate arithmetic: the walk-forward covers 2025-01..2026-07 (~18 months, ~16 out of sample); >= 200 out-of-sample trades needs >= ~0.6 trades per trading day. One-chance-a-day designs (gold_asia_breakout: ~115/year) cannot pass; design for >= 1 trade a day.
- [gold] 2026-12-20 Next: (1) gold_session_orb first test on 2024 (outside the gate period) once the tester works; (2) gold_trend_pullback on 2025 H2, fail it if PF <= 1.1; (3) ask the human (comment #1 answer) which hours / levels they trade by hand.
- [gold] 2026-12-21 (gold-20261220-160108) **Python data now exists**: `fx_gold_m1` has 892,817 XM GOLD# M1 bars 2024-01-02 .. 2026-07-10 (bid OHLC, spread in points, median 18). Helpers in `research/gold_lib.py` (load with server time, resample, `simulate` = next-M1-open entry, SL first when both hit in one bar, US release mask). Its numbers matched the tester twice (gold_trend_overshoot: 112 vs 123 trades / -6.8 vs -5 R; 110 vs 119 / +5.5 vs +8 R): explore in Python first, spend tester runs only to confirm.
- [gold] 2026-12-21 Costs: M5 ATR median 1.5 (2024) / 2.7 (2025) / 5.8 (2026) USD vs ~0.2-0.25 spread -> a 1-ATR stop on M5 pays ~0.1-0.15 R per trade. M15 is the shortest timeframe where the cost hurdle is small. ctx.Atr is a simple mean of TR (not Wilder): use the same in Python (Wilder made the overshoot fade look twice as good).
- [gold] 2026-12-21 GOLD intraday trends: plain overshoot fades, sweep reversals, gap fades, shallow pullbacks all lose in every half year; only deep (2 ATR) moves against the H1 trend snap back. Hours: server 15-22 (NY) carries most edges; Tokyo 2-6 is the weakest.
- [gold] 2026-12-21 Next: (1) read gate job 1 (gold_trend_overshoot); (2) a NY-hours deep-overshoot module (depth > 3 ATR, conviction by depth) needs a second trigger for count (London PM fix follow, +20.7 R / 359) - only as a new idea, never a re-fit of job 1; (3) ask the human for one concrete overshoot example (screenshot) to test their exact entry rule.

## 2026-12-20 [eq] run eq-20261220-130107
- [eq] **2 hypotheses explored, 0 confirmations, 0 gate runs.** `eq_gross_margin_surprise` (gross-margin change at the 10-Q, follow 21 d: gross +27, net −9.7, t −0.26) and `eq_earnings_disagreement_volume` (heavy earnings-day volume with a flat price, long 21 d: net −36.6, t −0.62) both dropped. No strategy gated on purpose: no explore row had net > 0, so a gate run would only spend a trial.
- [eq] Guidance trigger not reached: still 228 releases with dir != 0 in the research view (149 raised / 79 lowered), **unchanged since the 01:01 run**. The daily `eq fundamentals` step reads only the last 60 days (`guidance.fetch_days`), which never enter the research view (cut 365 days); the view grows only through the separate full-history run (`equity/guidance.run()`), which apparently did not run between the two research runs. Asked in the 日報's 懸念. Do not lower the 500 trigger.
- [eq] Learned: the 10-Q statement lines (EPS/revenue SUE, cash gap, buyback change, now gross margin) all show 0 to +45 bps gross at 21 d with t < 1 in this universe: the "slow reading of the 10-Q" lens is exhausted here; do not try more lines of the statement.
- [eq] Next: (a) re-count guidance first; explore both pre-registered files unchanged at >= 500; (b) otherwise nothing new merits a trial until `eq_universe` has history; (c) sweep (2026-12-18) still lists only size / liquidity / volatility survivor rows and accruals; no forward-watch alarms.
- [eq] Data note (not filed): the 2026-12-19 07:50 `eq update` got `usdjpy: HTTP Error 403: Forbidden` from FRED (`equity/refdata.py`, User-Agent set); 12-17 / 12-18 worked. One failure, likely transient (the rate is only used for JPY sizing, one stale day is harmless). File it if `logs/eq.log` shows it again on the next weekday update.

## 2026-12-21 (run 20261220-190108)
- **Leads / post-mortems**: no promoted leads (leads.md 2026-12-20 19:01 UTC), no factor-watch alarms, no retired strategy (all 8 HL strategies rejected), confirmation queue 0 eligible of 139, no held entry expired -> no confirmation, no gate run. Sweep candidates unchanged (volume_trend_7d x3, volume_shock @7d = sisters of the gated xs_volume_shock_follow).
- **No hypothesis file, third run in a row, on purpose.** Unused announcement kinds counted (no returns read): margin enables are the bundled "Earn, Buy Crypto, Convert, Margin" notices of coins listed < 1 day earlier (= `binance_access_follow`); new fiat / quote pairs 14 notices, no symbols; Upbit "유의 촉구" (caution urging, not a designation) ~10 notices; token swaps 11 coins; network upgrades 3. VR6 (oracle input change): 0 Binance delistings on coins with visible HL 1h history. Every Binance-bulk family is in the do-not-re-propose index, HL trades / positions / venue_limits are inside the holdout until ~2027-01-20 / 01-25 / 02-01. Writing threshold variants now would only add noise to the record.
- **Fast lane runs on HL testnet**: `logs/ops.log` shows every live / fast-lane call going to `api.hyperliquid-testnet.xyz` (latest 2026-12-20 23:08), and the 2026-12-18 P6 event on kFLOKI was skipped as "not tradable on this network" (`ops/fastlane.py:288`: kFLOKI is not in testnet's `all_mids` / meta). Testnet prices and books are not mainnet's, so fast-lane fills, markouts and the cost ratio say nothing about the P6 edge or mainnet costs. Asked the human (daily report).
- Event paper measurement (cost only, not edge): the shadow post-only entry fills 83-87 % of TWAP events, and the filled ones mark out ~2-3 bps worse than a taker entry after 60 s (adverse selection), yet still net ~4 bps better per filled event (twap_fade -14.6 vs -18.6, twap_follow -9.1 vs -13.1 bps). Maker-first entry is worth ~4 bps on minute-scale events; it does not create an edge.
- `liq_overshoot` (2026-12-12 explore) fade @4h: net +25 (t 2.25), maker net +42 (t 3.1), excess +75 (t 7.3, but 1-minute-entry excess was biased before the control fix): the passive cascade-fade the human suggested is already in the forward ledger as `liquidation_proxy` (50 events); let the ledger decide, then an event bot. Do not write a sister file.
- Next: (1) nothing new on Binance bulk merits a trial; (2) from ~2027-01-20 HL trades with addresses become visible: C3b TWAP refinement, W2 forensics, then H1b / W3 / W4 on positions (~01-25), VR4 on venue_limits (~02-01), all pre-registered in the library; (3) xs_volume_shock_follow re-gate on 2027-01-15 (same file, no edits).

## 2026-12-21 [fx] run fx-20261220-220108 (one strategy gated: fx_us_preholiday FAIL)
- [fx] No new sweep since the last run (reports/fx_factors.md is still 2026-12-20 10:19), so nothing new from the leads; worked on dated calendar flows instead (11 ideas, research/fx/run3.py, preholiday.py, fomc.py, opex.py).
- [fx] **Index swaps are now charged by the gate** (cost note "swaps from the newest fx_symbols snapshot for US500Cash ..."; the mode-3 auto-fix is in main). But `swap_rates` (src/botterter/fx/backtest.py:122) divides today's money-per-lot swap by the *historical* close: US500 -1.31 a lot a night is 1.9 bps at 6800 but 10.4 bps at 2011's 1258 (and x3 on the triple day). Same formula for points-per-lot (mode 1: GOLD -74.84 points = 1.7 bps at 4300, ~6.8 at 2015's 1100). Old years are charged 3-5x today's swap: conservative, but it can fail a real short-hold index / gold idea. Concern filed.
- [fx] `fx_us_preholiday` (long the 3 US index CFDs only the session before a NYSE holiday): the effect is sharp in research (+15 bps vs +5, only the last session, 12/15 years) but at the gate costs were 15.1 % of a ~18 % gross over 13 years -> FAIL on costs x2 (-11.3 %) and holdout (-0.08 %). SR 0.13, DSR 0.68 (N 1, first fx_session trial), sign-flip p 0.005. Lesson: a ~15 bps once-a-fortnight edge cannot carry a round trip plus an overnight (often triple) index swap at the gate's cost x2.
- [fx] FOMC-day drift on US indices is visible (+22..+42 bps on the decision day, t 1.1-1.8; the day after -27) but not tradeable as a strategy: FxBars has no calendar and future FOMC dates are not rule-based.
- [fx] Dead on this data (measured): trend-filtered two-sided index reversion (the SMA200 filter removes the best dips), safe-haven yen / CHF after US500 shocks (signs mixed), commodity -> currency lead-lag on D1 (next-day corr ~0), FX trend pullbacks on G10 D1, NR7 breakouts, OpEx week, Monday after a Friday drop.
- [fx] `reports/fx_lab.md` does not exist and `fx engine-status` says the engine has never started (no state/fx/engine_status.json), although 20 generated sweep_* files sit in strategies/fx/lab/.
- [fx] Next: (1) when the sweep reruns, read its leads again (index swaps now in its net); (2) intraday (H1) index ideas that avoid the overnight swap are limited by H1 history 2021-12+ (gate needs 3 years OOS): wait or use the lab; (3) a calendar input for strategies (FOMC / NFP dates) would be a human decision.

## 2026-12-21 [eq] run eq-20261221-010107
- [eq] **5 hypotheses explored, 0 confirmations, 0 gate runs.** The guidance trigger was met (584 releases with dir != 0, 439 raised / 145 lowered; `research/eq_run/guid_events_count_20261219.py`), so both pre-registered guidance files were explored unchanged: `eq_guidance_revision_drift` follow @21d net −12.5 (t −0.20), `eq_guidance_price_disagree` follow @21d net −104.8 (t −1.81). Neither meets the gate-direct bar (net > 0, t >= 2): no strategy. Also `eq_guidance_raise_long` (net −88.0, t −1.26), `eq_guidance_lower_short` (post hoc, net +123.5, t 1.37, 116 positions) and `eq_sector_etf_1m_momentum` (net −74.9, t −2.66: sector ETFs reverse at 1 month). 8-K items 2.05 / 2.06 / 4.01 / 4.02 dropped on event counts (127 / 48 / 35 / 8).
- [eq] **Guidance coverage is year-lumpy** (`research/eq_run/guid_coverage_20261221.py`, counts only): labelled / all 2.02 reaction days = 2015 464/774, 2016 376/646, 2017 375/628, 2018 253/648, 2019 7/661, 2020 12/690, 2021 8/696, 2022 408/720, 2023 33/713, 2024 3/721, 2025 10/728 (1,949 / 7,625 = 26 %). Today's guidance explores are really 2015-2018 + 2022 tests. **Rule fixed now (before more data): re-explore `eq_guidance_revision_drift`, `eq_guidance_price_disagree` and `eq_guidance_lower_short` ONCE, unchanged, when every year 2015-2025 has >= 80 % of its releases labelled; if a pre-registered row still fails, close the guidance-drift idea for good.** Do not re-explore at intermediate counts (optional stopping).
- [eq] Learned: (1) raised guidance does NOT drift up in large caps (raise-long 21 d gross −56); whatever drift exists is on the lowered / withdrawn side (+168 gross, only 116 events; Kasznik-Lev / Hong-Lim-Stein "bad news travels slowly"), and it shows up only at 21 d (1 d / 5 d ≈ 0). (2) When guidance and the day-1 price disagree, the price wins again (fade +71 gross), as with the filed SUE on 12-18: the reaction day already prices the outlook. (3) Sector ETFs reverse rather than continue at the 1-month lag (10/11 years).
- [eq] Ops note: `logs/eq.log` on 12-20 and 12-21 07:30 JST: "OpenD is not listening at 127.0.0.1:11111" (US weekend, so no data lost yet); the equity paper runtime (Mon ET close = Tue ~05:50 JST) needs OpenD. The usdjpy 403 of 12-19 has not recurred (no weekday update since).
- [eq] Next: (a) nothing new merits a gate trial until the guidance backfill completes (then the one-shot re-explore above); (b) `eq_universe` point-in-time history for any level signal; (c) the 8-K item route is exhausted except via text (5.02 CEO exits need the filing text, which only 2.02 releases are read for).
- [gold] 2026-12-21 (gold-20261221-040109) Gate job 1 `gold_trend_overshoot` FAILED only on the holdout: OOS +17.7 R / 258 trades, 5 of 6 windows, DSR 0.94, but 2026-07-13..12-20 -4,579 JPY / 104 trades (Oct -5.8 R, Nov -3.3 R). Thin trend-aligned edges (~0.05 R/trade) can vanish in the newest months: expect the same risk for job 2.
- [gold] 2026-12-21 Comment #3 (M1+M5 RSI + EMA deviation, skip sudden moves / likely breakouts): mechanised it loses unless H1-trend-aligned (+14.5 R / 257, 0.4/day); RSI 25 vs 30 flips +15 R to -44 R. M1 agreement halves losses. The breakouts the human skips, followed in the H1 trend (M15 first close > 2 ATR from EMA20), gave +62 R / 1,377 -> `gold_trend_extension`, gate job 2 (vbf77890c29a1).
- [gold] 2026-12-21 **Worker taint race**: the worker (every 15 min at :00:46/:15:46/:30:46/:45:46 local, task botterter-fx-gold-worker) scans the tester journal; a research test still running at that moment is not yet in the registry and gets its version tainted (v69e802841f69, t202612210412478b5d). Until fixed: start tests just after a worker run (`Get-ScheduledTaskInfo botterter-fx-gold-worker`) so they end before the next one.
- [gold] 2026-12-21 **Never wrap `fx gold test` in `timeout`**: killing it skips the record and the lock release -> the version is tainted at the next scan and state/fx/gold/tester.lock stays until stale (4.5 h; created 13:39 JST, free ~18:09), delaying the worker's gate jobs. Tests on M5 with M1 indicators over 6 months take > 6 min.
- [gold] 2026-12-21 Tester flake again: gold_dual_rsi_fade vac82924b9f0b, same window, first run "framework wrote no summary" in 40 s, second run fine (counts against the budget).
- [gold] 2026-12-21 Next: (1) read gate job 2; (2) ask/await the human's exact RSI period/threshold and MA type for comment #3 before rebuilding the fade; (3) London PM fix follow (+20.7 R / 359) combined with a second trigger for count.
- [gold] 2026-12-21 (interactive session, human request: explore broadly, not only the comments) Broad Python screen of 19 backlog ideas (wiki/hypotheses.md, wiki/fx_gold/backlog.md). Standout: **$50 round-number break** (+127 R / 1,776; H4 trend +136 R / 1,037, every half positive; placebo off the grid -120 R) -> `strategies/gold/gold_round_break.mqh` v7a1e80bbb00a, lint ok, **not tested yet** (gate job 2 held the tester). Next run: test it on 2-3 stretches (e.g. 2024H2, 2025H2, 2026H1) and gate it if the tester matches Python. Second: prior-day high/low break with the D1 trend (+40 R / 315). Everything else in the screen lost or was flat.
- [gold] 2026-12-21 (gold-20261221-062711) `gold_round_break` v7a1e80bbb00a: tester matches Python (2024H2 127 trades +18.2 R PF 1.40 vs Python 128 / +19 R; 2026H1 327 +30.4 R PF 1.26 vs 447 / +47 R) -> gated, job 3. In 2026H1 the framework skipped 171 entries on the daily loss limit (fixed 0.01 lots, 2026 ATR ~2-4x 2024): the gate's fixed-lot runs censor trades on big days, so Python counts in 2026 overstate what the tester can trade.
- [gold] 2026-12-21 Screen of 15 ideas (research/gold_screen_20261221b.py, _c.py, gold_pmfix_20261221.py): nothing new holds up. Round-number break stays the only robust edge (any session, $50 and $100 alike); adding prior-day / prior-week levels dilutes it (PF 1.28 -> 1.18). Retest entries, magnets toward levels, RSI(2), vol-breakout, strong-H1-close, Tokyo edge fades all lose. Low-count positives: prior-week break + D1 trend (91, +22 R), Monday range break (164, +12 R), PM fix follow (366, +17 R but ~0.03 R/trade).
- [gold] 2026-12-21 Comment #4 (nanpin): `gold_lib.simulate_scale` simulates a 2-leg average-down with a common stop. It raises the win rate but not the edge: 2-leg trades carry the losses (-86 R on the H1-trend k2 fade). Only deep (3 ATR) trend-aligned entries improve slightly (117 trades). The framework allows one position per module; not asked to change it.
- [gold] 2026-12-21 Tester flake: the first 2026H1 run (t202612210631269976) got "tester agent authorization error, 2,954 MB free", then "framework wrote no summary"; it counted against the run budget (status showed 2 of 10 after one good run) despite decision gold-nosummary-test-budget (a). The retry 6 minutes later worked. gold_lib now has bars_sma / htf_map / first_per_day / run_sig: use them instead of copying the wide-screen helpers.
- [gold] 2026-12-21 Next: (1) read gate jobs 2 (gold_trend_extension) and 3 (gold_round_break); (2) if job 3 passes, untested round-break follow-ups from the backlog only as new ideas (conviction when a prior-day / week level breaks in the same bar: 86 trades +0.33 R/trade diag); (3) new families still untried: cross-asset (silver / indices if a view exists), the first round break of the week after the Monday gap.
- [gold] 2026-12-21 (interactive session) High-frequency survey: M1-level rules from commercial gold scalpers (bursts, micro-range breaks, momentum-loss fades) lose every half year even before costs; rising volatility only shrinks the cost share. What volatility does help is **level breaks**: they win when the M5 ATR is above its recent level and lose below it. New module `strategies/gold/gold_level_break_hv.mqh` v30e22b5ccfd3 (round $50 + H1 fractal + prior-day break, ATR(14)/ATR(288) > 1.2, ~2.75 trades/day), lint ok, **not tested yet**: test it on 2024H2 / 2025H2 / 2026H1 and gate it if the tester matches Python. Gate job 2 (gold_trend_extension) FAILED on the holdout (-39,839 JPY / 232 trades) like job 1: the H1-trend modules have lost in 2026-07..12.
- [gold] 2026-12-21 (gold-20261221-100107) Gate job 2 `gold_trend_extension` FAILED (DSR 0.446, holdout -39,839 JPY / 232) like job 1: both H1-trend M15 modules lost in 2026-07..12. Do not build more H1-trend-following M15 modules without a new reason.
- [gold] 2026-12-21 Screen of 18 ideas in 5 families (research/gold_screen_20261221d/e/f/g.py; `gold_lib.m5_context` now gives the M5 bars, ATR ratio, H4 trend and the three level-break flags). New edge: **tick volume confirms level breaks** (round $50 or H1 fractal, M5 tick count > 1.5x its 288-bar median, H4 trend: 965 trades +155 R PF 1.35, every half positive), while volume surges away from levels are ~0 (-46 R / 3,478) and volume climaxes do not reverse (all fades negative). Everything else lost or was rare: M15 round breaks, Monday gap, London-close fade, NY equity open, double tops, inside bars, compression, low-vol level fades (-265 R: never fade levels).
- [gold] 2026-12-21 Tester matched Python for both level-break modules: `gold_level_break_hv` 2024H2 -6.3 R / 188 (Python -1 / 199), 2026H1 +42.8 R / 240 (Python +40 / 288) -> gate job 4; `gold_level_break_vol` vd11ecc68eab3 2024H2 +16.7 R / 187 (Python +16 / 193), 2026H1 +24.4 R / 186 (Python +37 / 204) -> gate job 5. ~70 % of their signal bars overlap: if both pass, running both doubles the same trades.
- [gold] 2026-12-21 Tester: one more "framework wrote no summary" (t20261221103948959d, vol 2026H1); the immediate rerun worked. It counted against the run budget (status 4 of 10 after 3 good runs): `registry.count_tests` only skips status 'not_run'. A test can also be refused when free memory < 3,000 MB (refusals are not recorded); research/gold_test_retry.sh retries refusals only (never kills a running test).
- [gold] 2026-12-21 Next: (1) read gate jobs 3 (round_break), 4 (level_break_hv), 5 (level_break_vol); (2) the level-break family is now well covered (3 gated versions): spend the next run on other families (session / reversion / pattern ideas not yet tried, e.g. post-release drift by release type, the Asian-session high/low as targets for London, intraday seasonality around the COMEX close 13:30 NY); (3) untested: trailing exits in high volatility, hour-of-day conviction for volume-confirmed breaks.
