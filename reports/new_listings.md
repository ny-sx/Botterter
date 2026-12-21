# New HL listings — first days (`botterter newlistings`)

_Generated 2026-12-21 03:02 UTC. Listings first seen in the hourly `universe` snapshot; first 7 days each. Conditions only, no forward returns (outcomes are the forward ledger's job). Cost line = 15 bps (taker round trip)._

Columns: spread = L2 level-0 ask/bid − 1 (median / p90); div = |ln(mark / oracle)| (median / p95, share of samples above the cost, longest run above it in minutes); funding = max |hourly rate| (bp/h); volume = traded USD. Empty cells = not collected that day (before 2026-12-15 a listing below the volume floor was not collected). HIP-3 (builder dexes, record only since 2026-12-15) samples every 5 min; its oracle is the builder's (`data/hip3_dexs.json`). Listed = first snapshot where the coin is not delisted: assets seen only as delisted (HIP-3 halted slots: no book, mark = oracle, no volume) are left out.

## Main HL perp dex

No listing in the window yet (universe history starts 2026-12-11).

## HIP-3 builder dexes

| coin | listed (UTC) | day | spread med / p90 | div med / p95 | div > cost | longest run | funding max | volume | OI end |
|---|---|---|---|---|---|---|---|---|---|
| io:U | 2026-12-16 18:09 | 1 |  /  | 12.1 / 178.0 | 45% | 145 | 12.97 | 0.4M | 0.1M |
| io:U | 2026-12-16 18:09 | 2 |  /  | 25.3 / 192.4 | 69% | 195 | 21.14 | 0.2M | 0.0M |
| io:U | 2026-12-16 18:09 | 3 |  /  | 5.5 / 345.6 | 38% | 490 | 5.29 | 0.2M | 0.1M |
| io:U | 2026-12-16 18:09 | 4 |  /  | 240.9 / 363.3 | 100% | 1375 | 5.00 | 0.0M | 0.1M |
| io:U | 2026-12-16 18:09 | 5* |  /  | 139.8 / 243.3 | 93% | 395 | 23.88 | 2.5M | 0.1M |
| io:MSFT | 2026-12-18 18:00 | 1 |  /  | 23.0 / 130.3 | 55% | 385 | 2.52 | 0.0M | 0.0M |
| io:MSFT | 2026-12-18 18:00 | 2 |  /  | 19.6 / 59.7 | 60% | 180 | 0.86 | 0.0M | 0.0M |
| io:MSFT | 2026-12-18 18:00 | 3* |  /  | 9.2 / 38.8 | 36% | 70 | 0.82 | 4.1M | 0.0M |

`*` = day still in progress.
