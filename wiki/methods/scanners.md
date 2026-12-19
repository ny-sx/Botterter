# Scanners — what each one flags and how to read it

_Code: `src/botterter/scanners/`. Thresholds: `config/scanners.yaml` (agents may propose changes). Runs every 15 min (`botterter scan`). Output: `state/candidates.sqlite` and the inbox `state/candidates/latest.md`._

A candidate is **a lead, not an edge**. Every one must become a falsifiable hypothesis, then a strategy, then go through the gate.

| scanner | family | flags | typical hypotheses to test | caveats |
|---|---|---|---|---|
| funding_extreme | funding_oi | HL funding extreme vs absolute level and own 30d history | carry against the paying side; crowded-side unwind | big directional risk (see rejected `funding_carry`, -42% DD): consider hedges |
| funding_divergence | funding_oi | HL vs Binance/Bybit per-hour funding spread unusual | cross-venue carry; HL price converging to CEX | we can only execute on HL, so the CEX leg is information, not a hedge (for now). The live CEX rate is the venue's *predicted* next settlement (Bybit ticker `fundingRate`), which swings far more than settled rates early in an 8 h interval: on 2026-12-20 Bybit ATOM showed −117 % APR predicted while its last settlements were mostly +0.01 % / 8 h. The interval is read from the venue on every snapshot (checked 2026-12-20, auto-fix: SOL / ATOM / BCH / ADA 8 h, VVV 4 h, matching settlement spacing), so a burst of large negative Bybit spreads is not a normalisation error; compare with the settled `funding` view, not the candidates |
| oi_surge | funding_oi | fast OI change; tagged new longs/shorts, covering, liquidation | follow or fade new positioning | needs days of ctx history before z-scores mean anything |
| liquidation_proxy | listing_event | sharp move + simultaneous OI drop | overshoot mean reversion after forced selling/buying | 60s ctx resolution |
| basis_divergence | lead_lag | HL price dislocated vs Binance beyond its usual basis | convergence trade | check HL book depth: dislocation may be untradeable |
| volume_spike | listing_event | notional burst vs 3d baseline | momentum / news continuation vs fade | |
| lead_lag | lead_lag | Binance 1m return predicts HL next minute | trade HL in Binance's direction | **likely stale last-trade artefacts** in thin minutes; verify with L2 mid and realistic latency before believing |
| new_listing | listing_event | coin first listed on HL within 7d | listing-day drift, funding regimes of new coins | since 2026-12-15 the collector keeps a new listing for `universe.new_listing_days` (7) whatever its volume; its first days' conditions are in `reports/new_listings.md` (`botterter newlistings`, daily) |
| wallet_markout | wallet | taker addresses whose trades are followed by favourable moves, measured **after** their own impact and on independent 15m windows | copy / anticipate the wallet | the t-stat still assumes window independence; check consistency across days before trusting |
| twap_flow (since 2026-12-11) | wallet | a running one-sided HL TWAP order (zero-hash taker slices, ≥ 8 active minutes in 15, last slice ≤ 3 min ago) worth ≥ $100k and ≥ 5% of the coin's volume in the window | front-run the rest of the TWAP (follow) or its end (fade) | zero hash = TWAP slice is inferred from the data, not documented; a TWAP can be cancelled any time and its total size is unknown; bait TWAPs exist. Hits cluster on HYPE/ZEC. Needs minute-level execution: the hourly runtime cannot trade it |
| liq_cluster (since 2026-12-15) | wallet | top-100 accounts' liquidation notional within 1 % of the mark ≥ $250k and ≥ 0.25× the coin's median hourly traded notional (H1b) | follow into the cluster (cascade) or fade it | top-100 accounts only (most liquidation-prone money is smaller); 15-min positions; the denominator is volume, not depth, because our L2 spans ~0.05 % of price. Rare: about 2 coins in 3 days at these thresholds |
| liq_cluster_cleared (since 2026-12-15) | wallet | a cluster that stood an hour earlier was reached by the price and ≥ 50 % of its notional is gone (H1b b) | fade = reversal after the forced flow is done | compares only accounts polled in both rounds (an account that left the top-100 list is unknown, not cleared); "gone" includes voluntary closes and added margin |
| minute_pump (since 2026-12-15) | other | P6: 5-min move ≥ +8 % vs BTC on 5-min quote volume ≥ 30× the prior-24 h mean, coin listed on Binance ≥ 90 d with < $20M/day 30-day mean (Binance 1m) | fade = the confirmed short (`minute_pump_signature_short`), traded by the fast lane | Binance 1m from the collector (HL-universe coins, polled every 5 min, so up to ~5 min late); coins without a Binance listing date are skipped; volume is base volume × close. Same thresholds as the hypothesis file (test: `tests/test_minute_pump_scanner.py`). Rare: ~2 HL events per month |

## Inbox workflow for agents
1. Read `state/candidates/latest.md`.
2. Check `wiki/index.md` and `wiki/failed/` for prior work on the same idea.
3. Pick one: `botterter candidates --set <id> picked --note "<hypothesis>"`.
4. Write the strategy, then backtest it. Mark the candidate `tested` (or `dismissed` with the reason).

## Direction of a hit and the forward ledger (since 2026-12-07)
Every directional hit is also an event in the forward ledger ([discovery](discovery.md)), which measures what happened after it. `direction` (+1 / −1) fixes the sign only; the ledger tests both **follow** (trade in this direction) and **fade** (the opposite):

| scanner | direction +1 means | follow = | fade = |
|---|---|---|---|
| funding_extreme | longs pay (APR > 0) | with the paying crowd | against the crowd (also collects funding) |
| funding_divergence | HL longs pay more than on the CEX | long HL | short HL (convergence + carry) |
| oi_surge | price rose during the OI change | momentum | reversal |
| liquidation_proxy | price rose (shorts liquidated) | continuation | overshoot reversion |
| basis_divergence | HL rich vs Binance | HL keeps richening | convergence |
| volume_spike | price rose during the burst | momentum | fade |
| new_listing | always +1 | long the new coin | short it |
| twap_flow | the TWAP is buying | with the TWAP | against it |
| liq_cluster | shorts' liquidations above the mark | toward the cluster (cascade) | away from it |
| liq_cluster_cleared | the clearing move went up (shorts squeezed) | continuation | reversal (H1b b) |
| lead_lag, wallet_markout | not directional events (0) | — | — (counted, not tested). A flagged wallet's LATER trades are tested as `wallet_follow` (see [discovery](discovery.md)) |
