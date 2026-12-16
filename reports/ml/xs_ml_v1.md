# ML / composite check: xs_ml_v1

- version `bcb368d925059ba4`, explore window 2023-12-01 .. 2025-12-15, 53.5 s
- diagnostics only (explore data): the screen decides the net result after costs; the one confirmation on the hidden newest year decides the evidence.

- pinned frozen model: matches the final model

## Daily rank IC at the pre-registered horizon (t on non-overlapping days)

| candidate | mean IC | t | days |
|---|---|---|---|
| member:xs_attention_composite | +0.0950 | +3.80 | 729 |
| member:xs_frog_in_pan | +0.0614 | +2.88 | 710 |
| member:xs_funding_stubborn | +0.0291 | +1.19 | 724 |
| member:xs_participation_shock | +0.0616 | +1.75 | 729 |
| member:xs_young_supply_overhang | +0.1301 | +4.04 | 736 |
| composite | +0.1227 | +4.67 | 729 |
| ml | +0.0959 | +4.59 | 551 |

PBO (CSCV, 252 splits over 7 candidates): **0.01** (best in-sample overall: member:xs_young_supply_overhang)
(near 0.5 or above: choosing among these on explore data is no better than chance)

## Purged / embargoed 5-fold CV of the ML model

| fold | test | mean IC | t | days | train rows |
|---|---|---|---|---|---|
| 0 | 2023-12-04 .. 2024-04-29 | +0.0824 | +3.02 | 148 | 574 |
| 1 | 2024-04-30 .. 2024-09-23 | +0.0820 | +2.08 | 147 | 561 |
| 2 | 2024-09-24 .. 2025-02-17 | +0.1471 | +3.53 | 147 | 561 |
| 3 | 2025-02-18 .. 2025-07-14 | +0.0981 | +1.98 | 147 | 561 |
| 4 | 2025-07-15 .. 2025-12-08 | +0.1643 | +3.41 | 147 | 575 |

## Feature importance (gain share, frozen model)

- young_listing: 0.148
- low_beta: 0.089
- m:xs_young_supply_overhang: 0.089
- size_liquidity: 0.060
- m:xs_funding_stubborn: 0.057
- near_30d_high: 0.047
- m:xs_frog_in_pan: 0.043
- low_max_ret: 0.042
- mom_28d: 0.041
- m:xs_participation_shock: 0.041
- mom_7d: 0.041
- low_vol: 0.040
- oi_to_volume: 0.036
- mom_28d_skip7: 0.034
- funding_carry: 0.030
- premium_level: 0.029
- resid_mom_7d: 0.028
- volume_shock: 0.023
- mom_3d: 0.022
- m:xs_attention_composite: 0.018
- funding_change: 0.017
- oi_change_3d: 0.013
- mom_1d: 0.012
