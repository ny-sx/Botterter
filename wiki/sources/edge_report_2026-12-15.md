# Edge-source survey of profitable botters (human-commissioned report, 2026-12-15)

Source: `tmp/Botterter エッジ調査レポート.html` (not committed). It surveys Japanese and international crypto botters through
X, note, Qiita and HL wallet trackers. X itself was not read directly: every X post comes from a quote inside a note.

**Evidence grades.** Grade A means a public HL wallet whose PnL a third party can recompute. Grade B means repeated monthly reports plus third-party recognition. Grades C–E are recognition only, self-report, or anecdote.
- Except for the HL wallets, **every profit figure in the report is self-reported**. None of it is evidence here.
- Counter-examples carry the same weight:
  - shinshin: "Oct 2025: almost every crypto bot edge stopped working, < 10 % survived". The author left crypto for equities.
  - まっすん: −$480k in 10 minutes on 2025-10-11.
  - James Wynn: $90M → −$22M lifetime, 272 liquidations.
  - Only 48 of the all-time HL top 100 were positive over the last 30 days.

## Ideas and what we did with them

| # | report idea (priority) | our record before | decision 2026-12-15 |
|---|---|---|---|
| 1 | Forced-flow map: liquidation and stop clusters, cascade follow vs fade after clearing (P1) | F1 `liq_overshoot` t 2.3, F1c dead after an hourly delay, `stop_break_fade` and `round_number_cross` dead. H1 waits for `positions` (visible ~2027-01-25). | H1 extended in the [library](../methods/hypothesis_library.md) as **H1b**: cluster density ÷ L2 depth, with follow-untouched and fade-after-clearing as two separate CONFIRMs. Liquidation mechanics are in the [HL constants ledger](../markets/hyperliquid.md) (20 % steps, 30 s cooldown above $100k). |
| 2 | TWAP: remaining size vs depth, time left, spot vs perp, anti-exploitation (P2) | `twap_flow` paper bots run (follow 15 m, fade 60 m; 25 closed trades each, below the 30-trade cost decision). The remaining size and end time are not public. | C3b row amended: perp only, at most 3 strata, and "being hunted" added to kill_rule. The paper evaluation stays as pre-registered (`event_runtime.md`). |
| 3 | Extreme funding × OI, directional (P3) | About 15 funding/OI crowding variants are dead on Binance (`funding_spike_follow`, `record_short_fuel`, `trapped_longs_short`, `leveraged_chase`, `carry_exhaustion_short`, `xs_leverage_crowding` …). `funding_extreme` and `oi_surge` are forward scanners. | **Not adopted.** No new file: the grid is exhausted. Wait for the forward ledger. |
| 4 | Winning-wallet cohort net flow, not copying; losing-cohort contrarian (P4) | `wallet_follow` (copy, 60 s delay) is negative so far. W2 forensics is waiting for HL trades. | Pre-registered as **W3** (persistent-cohort net position change) and **W4** (losing-cohort contrarian) in the library. Files are written once `positions` has history. |
| 5 | New-market / thin-market monitor: new HL listings, HIP-3 (P5) | Only 5 HL listings fall inside our data, so it is untestable. The `new_listing` scanner is non-directional. | Proposed to the human: a record-only scanner (src, human-owned). |
| 6 | Mark–oracle divergence and a rule-constants ledger (P6) | The Binance `premium_dislocation` is dead. | Constants ledger written. HL mark–oracle check **dead**: the half-life is 3.8 min, and the perp leads the oracle. |
| 7 | Conditional limit orders evaluated by markout (P7) | Paper maker fills already require volume printed through our price. Qiita: maker edges vanish once conditioned on your own fill. | Proposed to the human: a limit-order simulation with pessimistic queue position and 60 s / 5 m markouts in event paper (src, human-owned). |
| 8 | HL-only LLM wide search plus a ledger of dead hypotheses (P8) | Research runs are already HL/Binance-only. Dead ideas are scattered across free-text tables. | **Do-not-re-propose index** added at the top of [hypotheses.md](../hypotheses.md). Open on-chain search is out of scope (hard rule 3; aikawa's 568-contract blocklist still leaked forks). |
| 9 | Subsidies, points, builder fees, HLP (low) | — | Not adopted: ToS / clawback risk (Injective), off the HL-perp mainline. |
| 10 | Naive MM, constant funding carry (low) | `funding_carry` DSR 0.001, `xs_funding_carry_neutral` DSR 0.32. Public tests of naive MM lose to adverse selection (−3 to −15 bps 60 s markout). | Not adopted. |

## Method lessons kept
- **Write the forced counterparty and the time in one line before anything else** (磯野, Qiita "forced trades"). A signal whose forced counterparty and timing you cannot write down is market colour, not an edge. Qiita and Hoheto both report that crowd L/S ratios work loosely at long horizons and not at trading horizons; our `retail_contrarian`, `top_trader_divergence` (t −2.7) and `whale_concentration_follow` agree. Added to the [counterparty map](../methods/counterparty_map.md).
- **Size from the crash day first.** Look at the strategy's P&L on the largest crash days before setting any leverage or size: まっすん lost 4 months of profit in 10 minutes. Our crash-day check is `research/chk_crash_days.py`.
- **Profits concentrate on event days** (top 2–3 days ≈ half a month for several botters). A "wide net, rare catch" distribution is normal. Do not demand smooth daily P&L from an event strategy, but do demand enough events.
- **Published edges are mostly gone.** The value of a dead edge is its shape (counterparty / constraint / wall), which can recur on a new venue or market. It is not the parameters.
- **A ledger of what failed** (aikawa: about 3,000 of 14,000 wiki pages are "could not take") is what stops re-digging the same ground. This is our `hypotheses.md` plus its new index.
