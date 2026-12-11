# Screen `post_pump_attention_exit` — explore

- version `5be0e48ef24b3b48`, family `other`
- window 2023-12-01 .. 2025-12-10, 106 events on 45 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 166
- entry `hourly`; universe `hl`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: late holders of a pumped old coin waiting for a second leg after the buyers have gone
- **why_they_lose**: with volume back to a third of its peak rate there is no marginal buyer; holders and MM inventory can only sell lower
- **why_not_arbitraged**: looks like fighting a trend; the timing is a volume decay that momentum books ignore
- **cost_budget_bps**: HL taker round trip ~15-25 bps plus 7 d funding (shorts usually receive after a pump); needs > 60 bps gross at 7 d
- **kill_rule**: confirm-year mean net <= 0 at 7 d, or forward mean net < 0 after 30 HL events

| horizon | side | events | batches | coins | net bps mean / median | hit | cost | funding | density | t_day | e | years + | coins + | maker net (t) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1440m | follow | 143 | 79 | 45 | -4.3 / +43.0 | 58% | 19.7 | +0.0 | +0.78 | -0.33 | 0.266 | 2/3 | 33% | +12.3 (-0.11) |
| 1440m | fade | 143 | 79 | 45 | -35.0 / -84.5 | 36% | 19.7 | -0.0 | -0.78 | -0.20 | 0.127 | 0/3 | 67% | -18.3 (+0.02) |
| 4320m | follow | 143 | 72 | 45 | +63.0 / +155.1 | 64% | 19.7 | -2.2 | +4.20 | +0.25 | 0.174 | 2/3 | 50% | +79.7 (+0.35) |
| 4320m | fade | 143 | 72 | 45 | -102.3 / -205.1 | 33% | 19.7 | +2.2 | -4.20 | -0.49 | 0.196 | 0/3 | 50% | -85.7 (-0.39) |
| 10080m | follow | 143 | 52 | 45 | +230.3 / +525.0 | 68% | 19.7 | -8.4 | +12.71 | +0.39 | 0.245 | 3/3 | 67% | +246.9 (+0.46) |
| 10080m | fade | 143 | 52 | 45 | -269.6 / -561.5 | 31% | 19.7 | +8.4 | -12.71 | -0.54 | 0.226 | 0/3 | 33% | -252.9 (-0.48) |

maker net = gross minus maker fees only: optimistic (assumes the entry and exit orders fill at their posted prices). An edge that exists only in this column needs passive execution and must survive the gate and paper with realistic maker fills.

Next confirmation (#2) would need e >= 112.
