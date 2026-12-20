# Execution lane (passive quoting) — stage 1 measurement, stage 2 plan


> **Stopped and code removed on 2026-12-20 (human decision, cleanup).** Shelved on 2026-12-17; the daily run, the CLI command and the extra L2 stream (ranks 21-50) are gone. The text below is kept as a record; restore the code from git (`git show 401e906:src/botterter/discovery/quote_sim.py`) if a human reopens it.
type: reference
Decided by the human on 2026-12-17 ("収益を高める改善を全て実装"). Code: `src/botterter/discovery/quote_sim.py`;
report: `reports/quote_sim.md` (daily bulk update, `botterter quotesim`); state: `state/quote_sim/` (daily rows,
registration, summary). Nothing in this lane trades.

## Why it exists
The discovery loop finds hour-to-week signals and proves them on a year of data. After 158 hypotheses it had one
confirmation and no live bot. Profitable small bots mostly earn from structure instead: spread capture, forced flows,
carry, thin new markets. A quoting edge has two properties the main line lacks:
- Evidence comes in days. A coin-day gives hundreds of fills, so a forward test needs weeks, not years.
- Its main risk can be measured directly. Adverse selection is the fills you get being the ones informed flow wanted;
  it shows up as the markout after each fill.

Naive market making is known to lose. The 2026-12-15 edge report (#10) cites public tests at −3 to −15 bps 60 s
markouts. So stage 1 measures **where and when** our spread capture beats the adverse selection, before anything is
built to trade it.

## Stage 1: the simulator (pessimistic on purpose)
- **Book**: the collector's 5 s L2 snapshots. These cover the `l2_top_n` (20) largest coins and, since 2026-12-17,
  young listings (`collect.hl_stream.l2_new_listings`) and the next `l2_extra_n` (30) coins by volume with
  `l2_extra_depth` (2) levels. The human chose the extra ranks on 2026-12-17 ("C"): the top coins are the market
  makers' most contested books, mid-size coins are where a small quoter has a chance, and the simulator reads only
  levels 0-1 (about 15 % more 5 s rows than the top 20 at depth 20). Coins with only 5-min REST books are skipped. A coin-day needs
  `min_snapshots` (2000) snapshots.
- **Quotes**: after each snapshot, a post-only bid and ask of one clip ($15 at the day's first mid, fixed in coins
  for the day), placed `latency_ms` (1000) later, at the policy's level.
  - Each new order joins behind the whole displayed size at its price.
  - If the next snapshot still shows our price, the order keeps its place. The queue ahead becomes min(what is left,
    the displayed size): only cancellations the book proves can move us forward.
- **Fills**:
  - Only the opposite aggressor's prints count (a seller hitting our bid).
  - An order fills when a print goes through our price, or when prints at our price exceed the queue ahead plus our
    size.
  - Partial fills count as none. At most one fill per side per 5 s interval.
- **Inventory**:
  - At most `max_clips` (1) clip long or short.
  - `touch_flat5m` closes inventory older than 5 minutes with a taker order.
  - Each day starts flat and is marked to the last mid.
  - Funding on the inventory is ignored.
- **Fees**: maker 1.5 / taker 4.5 bps. No rebates, because they need ≥ 0.5 % of exchange maker volume.
- **Policies** (fixed; `quote_sim.policies` in config may replace the list, which registers new cells):

  | policy | quote level | taker flatten |
  |---|---|---|
  | `touch` | best price | none |
  | `touch_flat5m` | best price | after 5 minutes |
  | `level2` | one level behind | none |

**Columns in the report**
- capture = side × (mid / fill − 1) at the fill.
- mo5 / mo60 / mo300 = the same against the mid 5 s, 60 s and 5 min later.
- capture − mo = adverse selection.
- P&L = cash plus inventory at the last mid, after fees.
- orders / day and orders / $ (added 2026-12-17, human decision for the stage-2 plan): order actions per day and per
  dollar traded. Placing, moving to a new price (one modify), cancelling and a taker flatten count one each; a fill
  removes an order for free. HL's address budget grows by one request per $1 traded after an initial 10,000 (then
  one request per 10 s; more can be bought with `reserveRequestWeight`). Above 1, a stage-2 bot at this clip would
  run out of requests unless it requotes less often. Counted on the 5 s grid, so a bot that reacts to every book
  change sends more.

## Evidence rule (pre-registered)
- A **cell** is (coin, policy). Each policy also has two pools: `*all` (every measured coin) and `*new` (coins whose
  day starts within 7 days of their listing).
- A cell is **registered** by the first run that measures it. Backfilled days (`backfill_days`, 14) are explore.
  Only data days on or after the registering run's date count as forward evidence.
- Forward daily P&L is tested with `estats.self_scaled_e` (H0: mean ≤ 0; burn-in 5 days).
- **Leads** come from e-BH at `lead_alpha` (5 %), over every cell with ≥ `lead_min_days` (14) forward days.
- A lead appears in the report and in the strategy status (Discord). It is a reason for a stage-2 design, never a
  trade or a gate pass.
- Holdout: the report shows recent days. That data is microstructure (markouts within 5 minutes), not a directional
  forecast. Research agents may read it, but never write strategies that trade these cells.

## Stage 2 (not built; human decision)
Human decision 2026-12-17: decide when a lead appears; nothing is built before that. The simulator counts order
actions now, so the request budget is known for each lead before a design starts.

A small, loss-capped live quoting bot for one lead, modelled on the fast lane (`wiki/methods/fast_lane.md`). At a $15
clip it collects evidence, not money: daily P&L = fills x clip x net bps (300 fills at +1 bp = $0.45 a day). It needs:
1. A quoting runtime in ops: post-only orders with `cloid`, cancel / replace on book changes, an inventory cap,
   `scheduleCancel` (test on testnet first) and a kill rule on the markout.
2. A lane loss budget in `config/risk_limits.yaml` (human-only) and a Discord approval pinned to the runtime's code.
3. Pre-registered success: ≥ N fills, realised markout and P&L inside the stage-1 estimate's interval, e ≥ 20 on
   daily P&L. The evidence comes from the bot's own fills, not the simulator.
4. Request budget: the lead's orders / $ at or below 1 at the chosen clip, or a slower requote rule, or bought
   request weight priced into the P&L.
5. Latency: HL validators run in AWS Tokyo (median order-to-fill 884 ms, glassnode 2026-03). Seconds-scale
   quoting from the operating PC is fine for the measured policies. A Tokyo VPS only matters for sub-second requoting.

## What would change the plan
- `*new` or one coin shows leads at `level2` (deeper quotes, less adverse selection): build stage 2 for that cell first.
- Every pool stays negative after a month of forward days: quoting at our size has no edge on HL. Record it in
  `wiki/failed/` and stop the lane.
