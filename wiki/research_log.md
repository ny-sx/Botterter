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
