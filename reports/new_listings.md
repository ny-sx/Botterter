# New HL listings — first days (`botterter newlistings`)

_Generated 2026-12-23 03:02 UTC. Listings first seen in the hourly `universe` snapshot; first 7 days each. Conditions only, no forward returns (outcomes are the forward ledger's job). Cost line = 15 bps (taker round trip)._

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
| io:U | 2026-12-16 18:09 | 5 |  /  | 68.0 / 243.6 | 87% | 395 | 23.88 | 3.0M | 0.2M |
| io:U | 2026-12-16 18:09 | 6 |  /  | 8.3 / 83.1 | 30% | 80 | 8.19 | 0.2M | 0.2M |
| io:U | 2026-12-16 18:09 | 7* |  /  | 13.2 / 50.6 | 46% | 75 | 3.47 | 0.1M | 0.2M |
| io:MSFT | 2026-12-18 18:00 | 1 |  /  | 23.0 / 130.3 | 55% | 385 | 2.52 | 0.0M | 0.0M |
| io:MSFT | 2026-12-18 18:00 | 2 |  /  | 19.6 / 59.7 | 60% | 180 | 0.86 | 0.0M | 0.0M |
| io:MSFT | 2026-12-18 18:00 | 3 |  /  | 2.6 / 27.5 | 14% | 70 | 0.82 | 4.2M | 0.2M |
| io:MSFT | 2026-12-18 18:00 | 4 |  /  | 1.7 / 7.3 | 1% | 5 | 1.16 | 1.2M | 0.2M |
| io:MSFT | 2026-12-18 18:00 | 5* |  /  | 1.9 / 8.3 | 1% | 5 | 0.83 | 0.5M | 0.4M |
| xyz:MELI | 2026-12-21 10:55 | 1 |  /  | 4.0 / 21.5 | 17% | 75 | 6.92 | 0.0M | 0.0M |
| xyz:MELI | 2026-12-21 10:55 | 2* |  /  | 0.0 / 24.5 | 17% | 120 | 1.41 | 0.0M | 0.0M |
| xyz:NU | 2026-12-21 13:01 | 1 |  /  | 3.9 / 48.7 | 30% | 170 | 10.52 | 0.0M | 0.0M |
| xyz:NU | 2026-12-21 13:01 | 2* |  /  | 25.1 / 45.0 | 61% | 210 | 17.39 | 0.0M | 0.0M |
| xyz:U | 2026-12-21 15:07 | 1 | 71.9 / 161.0 | 18.2 / 149.7 | 54% | 265 | 11.53 | 0.2M | 0.1M |
| xyz:U | 2026-12-21 15:07 | 2* | 39.2 / 105.9 | 8.5 / 32.3 | 38% | 50 | 8.18 | 0.1M | 0.1M |
| io:TSLA | 2026-12-21 16:11 | 1 |  /  | 0.8 / 13.4 | 5% | 60 | 3.10 | 0.3M | 0.2M |
| io:TSLA | 2026-12-21 16:11 | 2* |  /  | 2.3 / 5.9 | 0% | 0 | 0.26 | 0.1M | 0.3M |
| xyz:TENCENT | 2026-12-22 02:50 | 1 |  /  | 10.0 / 91.3 | 40% | 420 | 7.79 | 0.0M | 0.0M |
| xyz:TENCENT | 2026-12-22 02:50 | 2* |  /  | 3.8 / 7.1 | 0% | 0 | 1.68 | 0.0M | 0.0M |
| xyz:IBIDEN | 2026-12-22 04:57 | 1* |  /  | 0.0 / 213.9 | 38% | 340 | 26.85 | 0.0M | 0.0M |
| xyz:AMEC | 2026-12-22 06:52 | 1* |  /  | 0.0 / 233.0 | 43% | 275 | 19.79 | 0.0M | 0.0M |
| xyz:ADVANTEST | 2026-12-22 07:56 | 1* |  /  | 35.1 / 125.0 | 62% | 195 | 22.20 | 0.0M | 0.0M |

`*` = day still in progress.
