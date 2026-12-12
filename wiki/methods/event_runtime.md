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

## Paper-only exceptions (strategies)
`paper.human_paper_only` entries carry their own pre-registered decision: `regate_on` (one re-gate of the same code on
that date; ops alerts on Discord), `stop_drawdown` (paper drawdown that ends the exception: flatten + alert).
xs_volume_shock_follow: re-gate 2027-01-15, stop at -14.3 % (2 x its backtest drawdown 7.15 %). At the $500 base its
full size is deployable but a pilot (25 %) is not: a pass would need more capital for a pilot.
