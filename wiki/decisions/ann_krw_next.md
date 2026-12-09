# Decision material: next step for `ann_krw_listing_fade` (2026-12-09, review round 2, P0-3)

Status: **for the human to decide. No confirmation was spent and nothing was pooled.**
All numbers are on the explore window (Binance 1m, older than 365 days), recomputed 2026-12-09 from the ledger
(`state/hypotheses.sqlite`) and `research/chk_event_excess_r2.txt`; nothing here looked at the confirm year.

## The lead
Upbit KRW-market listing notice → short the coin (entry at the hourly runtime, `ENTRY = "hourly"`).

| horizon | events | mean / median net bps | t_day | explore e | years + |
|---|---|---|---|---|---|
| 1 d | 63 | +800 / +979 | +2.82 | 0.37 | 3/3 |
| 3 d | 63 | +1057 / +1100 | +2.88 | 1.12 | 3/3 |
| 7 d | 63 | +1687 / +1894 | +4.07 | 5.71 | 3/3 |

Excess over same-age alts @7d: +1315 bps (t 5.5), so it is not just alt bleed (wiki/research_log.md).
On HL-tradable coins only 17 events: 1 d −405, 7 d +622 bps (review round 2). About 8 HL events a year.

## Option (b): pool with Upbit USDT/BTC-market listings — not recommended
| | KRW listing | USDT/BTC-market listing (`upbit_usdt_market_fade`) |
|---|---|---|
| events (explore) | 63 | 21 |
| shape | grows to 7 d (+800 → +1057 → +1687) | peaks at 3 d (+720), fades by 7 d (+336, t 0.46) |
| excess over same-age alts | +1315 @7d, t 5.5 | @3d mean +722 but **median +15**, t 1.0; @7d median +164, t 1.1 |
| HL-tradable events | 17 | 3 (excess −167 @3d, −424 @7d) |

- The counterparty differs in size: a KRW market opens the coin to Korean retail in won (the buying pressure that the
  short fades); a USDT/BTC market adds a crypto-quoted pair that retail mostly does not use.
- Their time profiles differ (7 d vs 3 d), so a pooled file would need one pre-registered horizon that fits neither.
- The USDT-market effect is carried by a few large fades (median excess ≈ 0): pooling adds noise, not evidence.
- If pooled anyway, the MECHANISM must argue the same counterparty, and the file is post hoc (both were explored).

## Sigma check (review claim: "Upbit events understated about 1.6×, close to the 2× where it breaks")
Realised SD of gross markouts ÷ the screen's predicted sigma (z SD; 1 = right, > 1 = sigma too small):

| horizon | KRW listing | USDT-market listing |
|---|---|---|
| 1 d | 0.60 | 0.34 |
| 3 d | **1.25** | 0.50 |
| 7 d | 0.86 | 0.58 |

Not reproduced at the pre-registrable 7 d horizon: there the predicted sigma is slightly *larger* than realised,
so e 5.7 is not inflated by the scale. At 3 d it is understated 1.25× (inside the 1.25 safety factor). The 1 d
sigma still comes from 1-minute volatility at the event minute and is far too large (conservative).
Caveat: 63 events; a z SD from 63 heavy-tailed draws has a wide interval.

## Options
| option | cost | what we would learn |
|---|---|---|
| (a) wait for the HL forward ledger | nothing now | ~8 events a year: 1–2 years before it says anything. Needs a forward-only watch path for unconfirmed hypotheses, which does not exist yet (research_log: "Not implemented") |
| (c) confirm on the extended Binance universe now | spends attempt #1 (needs e ≥ ~36; the pilot lane needs e ≥ 10) | explore e is 5.7; a pass would need the newest year to be about twice as strong. Likely a failed attempt that raises the bar for everything after it |
| (d) keep holding, revisit when the explore e of a NEW, better-specified version clears 10 | nothing | the honest default |

Recommendation: (d) now, plus (a) only if the human wants the forward watch path built (see the round-2 reply).
Do not pool (b).
