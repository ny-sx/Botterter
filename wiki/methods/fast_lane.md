# Fast lane (live under a loss budget) — pre-registration

Decided by the human on 2026-12-15. Code: `src/botterter/ops/fastlane.py`; limits: `config/risk_limits.yaml` `fast_lane`
(human-only); bots: `config/settings.yaml` `events.bots` with `mode: fast` (human-only); status: `botterter fastlane`.

## Why it exists
The main line proves an edge before money goes in: explore, confirm, strategy, gate, review, 21 days of paper, pilot,
live. As of 2026-12-15 that meant 147 hypotheses, 1 confirmation and 0 gate passes, so the first live dollar was far
away by design. The fast lane bounds the cost of learning instead of proving first. A small fixed notional per trade
and a lane-wide dollar budget make it cheap to measure a structurally explained, confirmed event with real fills.
The main line is unchanged.

## Entry conditions for a bot (human judgement, written in the approval message)
1. The counterparty is structural: who pays and why can be written in one line (`counterparty_map.md`).
2. It is executable on HL: the coins trade on HL main dex, and the entry and exit rules are the ones that were confirmed.
3. The loss is bounded in advance by the per-trade notional, the catastrophe stop and the lane budget.

## Rules (fixed before the first trade)
| item | value |
|---|---|
| lane loss budget | $25 (5 % of the $500 base), realised + unrealised; reaching it closes every fast position and stops every fast bot |
| per trade | $15 coin leg plus a BTC leg of the same notional in the other direction (the confirmed return is coin − BTC) |
| concurrent | at most 3 open; one per coin |
| entry | the first HH:11 at least 15 min after the burst (the hypothesis' hourly entry); skipped if more than 60 min late |
| exit | entry + horizon (P6: 4320 min), IOC reduce-only on both legs |
| stop | exchange-side reduce-only stop at +40 % on the coin leg. It guards against ruin only: a tighter stop would change the confirmed pay-off |
| approval | Discord `Start fast lane <bot>`. It pins the scanner's code + config fingerprint (each event carries the fingerprint the worker ran), the bot entry and these limits. Any change stops new entries until re-approved |
| bot stop | the forward ledger `hyp:<hypothesis>@<horizon>m` is significantly against the trade (e_fade ≥ 20), or the lane's own e-process on realised net bps is (e against ≥ 20) |

## Does fast-lane P&L count for the main line? (human answer: conditionally)
- The lane runs the ledger's e-process (`estats.evidence_path`, data-driven scale, upward clipping) on each closed
  trade's realised net bps (both legs, fees, slippage, funding).
- When **all three** hold, ops asks the human on Discord once whether to raise the bot to pilot size (25 % of the
  risk-budget size):
  - ≥ 30 closed trades
  - e ≥ 20
  - median realised coin-leg cost ≤ 1.5 × the ledger's cost model
- Pilot size is raised through `fast_lane.notional_usd` / `loss_budget_usd` and a re-approval. It is not a gate pass
  and never creates a strategy.
- The forward ledger, the confirmation queue and the gate never read fast-lane results. There is no double counting,
  and false-discovery control is unchanged.

## Interaction with the rest of ops
- The hourly `LiveRuntime` subtracts fast-lane positions from the account before planning, reconciling and refreshing
  stops, and never cancels a fast-lane stop.
- The kill switch and the account limits (−20 % drawdown, −5 % per day) still flatten everything, including fast-lane
  legs. The lane books those closes from our fills.
- Funding is booked per leg from the exchange's settled history.

## Bots
| bot | hypothesis | since | notes |
|---|---|---|---|
| `p6_short_3d` | `minute_pump_signature_short` (P6, confirm #2 PASSED 2026-12-15, +380 bps at 3 d) | 2026-12-15 | scanner `minute_pump` (Binance 1m from the collector, HL-universe coins only). About 2 HL events per month. A paper twin `p6_short_3d_paper` (immediate taker entry, no hedge) records the same events for cost comparison only |

The `minute_pump` scanner also enters the forward ledger as `minute_pump@…`. Together with `hyp:minute_pump_signature_short`
this is the same event measured twice (scanner entry ≈ 1 min vs the hypothesis' hourly entry): read them as one
piece of evidence, not two.
