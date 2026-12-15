# Screen `minute_pump_signature_short` — confirm

- version `d6fe50adc4597c66`, family `other`
- window 2025-12-15 .. 2026-12-14, 1413 events on 437 coins
- explorations of this hypothesis so far: 1; of all hypotheses: 354
- entry `hourly`; universe `all`
- net = after Hyperliquid round-trip taker cost (and funding for horizons > 1 day); e = anytime-valid evidence on batches (one UTC day, or ceil(h / 1 day) days for longer horizons); t_day = batch-clustered t (reading aid only); density = gross / cost (< 2 rarely survives execution)

## Mechanism memo

- **counterparty**: late chasers (followers, momentum bots, retail) who buy a coordinated minute burst in a thin coin; the organisers distribute into them
- **why_they_lose**: the burst carries no information; once the organisers have sold, demand falls back to its old level and the price round-trips
- **why_not_arbitraged**: thin books (funds cannot size), squeeze risk of a second wave, perp-only shorting, an hourly entry most bots do not wait for
- **cost_budget_bps**: worst HL tier ~30-40 bps round trip, short funding usually received after a pump; needs > 80 bps gross at 3 d
- **kill_rule**: same-age excess t < 2 at 3 d in the explore, or forward mean net < 0 after 20 HL events

## Confirmation #2: PASSED (fixed bar: gate, paper, pilot first)

`minute_pump_signature_short` follow @ 4320m: e = 3.27e+05 vs required 20 (fixed bar, independent of other attempts); mean net +379.5 bps.

Fixed-bar pass: may become a strategy for the gate, paper and a small loss-capped live pilot; full size only after the paper floors.

(Run from a research session: the confirm-window table is kept in state/hypotheses.sqlite for humans only, so the hidden year stays hidden.)

Next confirmation (#3) would need e >= 20.
