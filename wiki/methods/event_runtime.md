# Event runtime: evaluation rules (pre-registered 2026-12-12, human decision)

The event runtime (src/botterter/ops/events.py, config `events`) trades scanner events minutes after they fire. Phase 3a is
paper only. These rules were fixed **before any event-bot result existed**, so that nobody picks a winner by looking at
paper averages (a multiple-testing problem in disguise).

## Who decides what
| question | decided by | not by |
|---|---|---|
| Is there an edge? | the forward ledger: promotion of the bot's `scanner@horizon` with the same side, under e-BH at FDR 10 % over every scanner x horizon (follow 15 m and fade 60 m of twap_flow are already two separate hypotheses there) | paper win rate, paper mean bps, paper P&L |
| Can it be traded at its cost? | paper: >= `min_closed` (30) closed trades whose **median realized round trip** (fees + entry and exit slippage vs mid) is within `max_cost_ratio` (1.5) x the ledger's cost model for the same trades | backtests |
| Trade it live? | the human, after both of the above (pilot approval on Discord) | the agent |

`botterter events` prints, per bot: realized cost vs the ledger model and their ratio, the ledger status, and
`live-ready: yes/no (reasons)`. Paper outcomes are printed for information only.

## What paper records
Each trade keeps the scanner's numeric metrics (twap_flow: `share`, `net_usd`, `coin_usd`, `n_addresses`,
`top_active_min`) and the ledger's cost model at the event, so later work can ask *which* TWAPs (long-running,
large share, one address) carry the effect. Detection happens 8-23 min after a TWAP starts (8 active minutes inside
a 15-minute window, 15-minute scan grid); the remaining size and duration of a TWAP are unknown, and decoy TWAPs
exist. Any condition-based rule found in this data is a NEW hypothesis: it has to be pre-registered and earn its own
ledger promotion; it cannot be applied to the trades it was found in.

## Shadow limit order (since 2026-12-15, measurement only)
Next to every taker entry, ops records a hypothetical post-only order at our best price (bid for a long, ask for a short).
- **Queue position is pessimistic.** The order sits behind the whole displayed size at that price, and nobody ahead of it cancels.
- **Fill rule.** It counts as filled only if, within `events.limit_wait_seconds` (120 s), a print goes *through* our price, or prints *at* our price exceed the queue plus our size.
- **What is recorded.** The 60 s and 5 min markouts after the limit fill and after the taker entry. Markouts use the last trade price, and the window ends 420 s after entry.
- **How to read it.** `botterter events` shows the fill rate, the markouts, and the net a limit entry would have made on the trades it filled. Beside it are the taker net on the filled trades and on the unfilled ones; the gap is the selection a limit entry makes.
- **What it is not.** These numbers change neither the bot's trades nor the live requirements above. A limit-entry bot would be a new pre-registered bot. Expect adverse selection: Qiita measured maker fills on HL losing 2–15 bps within a minute.

## Paper-only exceptions (strategies)
`paper.human_paper_only` entries carry their own pre-registered decision: `regate_on` (one re-gate of the same code on
that date; ops alerts on Discord), `stop_drawdown` (paper drawdown that ends the exception: flatten + alert).
xs_volume_shock_follow: re-gate 2027-01-15, stop at -14.3 % (2 x its backtest drawdown 7.15 %). At the $500 base its
full size is deployable but a pilot (25 %) is not: a pass would need more capital for a pilot.

## Fast lane (since 2026-12-15)
Bots with `mode: fast` are traded live by `ops/fastlane.py` under a lane-wide loss budget, not by EventPaper; rules and the
pre-registered evidence rule are in `fast_lane.md`. This does not change the phase 3b requirements for ledger-promoted bots.
