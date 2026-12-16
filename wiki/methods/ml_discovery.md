# Combination family: composite and ML lanes (HL)

Added 2026-12-16 by human decision ("use the equity ML for HL too, in addition to the current discovery") together
with survey proposal #1 ([global survey](../sources/global_survey_2026-12-16.md)). Nothing of the existing
screen / cross / factors / ledger / queue changed: the lanes are ordinary cross hypothesis files with
`FAMILY = "ml"` (the combination family; its trials never mix with the single-signal families in the gate's DSR).

## Why
147 hypotheses explored, 2 confirmations, 1 pass (2026-12-15). Weak signals (explore t ≈ 2–3) die one at a time in
the confirmation queue. Averaging them is the cheapest way to more breadth (forecast-combination puzzle, 1/N);
ML is allowed only as the combiner, after the linear composite (Gu–Kelly–Xiu; short-horizon crypto ML loses after
costs).

## Composite lane (`discovery/combo.py`, `hypotheses/xs_combo_v1.py`)
- **Member rule, fixed before results** — `members_by_rule(cutoff, t_min)`: cross files with CONFIRM and MECHANISM,
  explored at their current version before `cutoff` (00:00 UTC), explore t_day ≥ `t_min` at the pre-registered
  (horizon, side); minus files whose newest-year result was seen (a confirmation before the cutoff, or a gated
  strategy `hypothesis: <name> gate-direct`) and minus combination-family files.
- The file pins `MEMBERS = {name: {version, side}}` and `MEMBER_RULE`. Scoring refuses a member whose file changed;
  `botterter ml check` lists any difference between the pin and the rule. **Never pick members by hand.**
- Score = equal-weight mean of each member's signed cross-sectional rank (rank − 0.5, × −1 for fade); a coin needs
  ≥ 60 % of the members. No weight is fitted.
- v1 (2026-12-16): cutoff 2026-12-16, t ≥ 2 (the handoff's example, fixed before any composite result; the member
  list was looked at once when fixing it): xs_attention_composite, xs_frog_in_pan, xs_funding_stubborn,
  xs_participation_shock, xs_young_supply_overhang (all 7 d follow). Excluded: xs_spot_led_momentum (confirmation #1
  failed), xs_volume_shock_follow (gated).

## ML lane (`discovery/ml.py`, `hypotheses/xs_ml_v1.py`)
Port of `equity/ml.py`:
- Features: the factor-sweep factors restricted to fields the live runtime has (`RUNTIME_FIELDS`: OHLCV, quote
  volume, funding, OI, premium, listing age; not trades / taker flow / L-S ratios / kimchi), plus the pinned members'
  signed ranks; each as a cross-sectional rank among liquid coins (factors.py universe: ≥ $20M/day, ≥ 30 days).
- Rows: one per day (the bar closing 00:00 UTC). Label: forward return rank over the horizon (≥ 1 day enforced).
- **Purged walk-forward**: a model fitted at close r uses rows with label_end ≤ min(r − embargo, TRAIN_END); embargo
  = horizon; refits on fixed UTC days (every 28), so truncation reproduces every earlier model and the screen's
  look-ahead check applies. LightGBM settings = the equity MLStrategy's, deterministic (same model bytes on re-run).
- **Frozen model**: `TRAIN_END_MS` (≤ the explore end) is fixed in the file. `botterter ml train <file>` writes
  `strategies/models/<name>.lgb.txt` (LightGBM text, not pickle) and prints its SHA256; the hypothesis file pins it
  (`MODEL_SHA256`), so rows after TRAIN_END + embargo — the whole confirmation year — are scored by exactly that file.
  A strategy pins the same SHA256 (`ml.load_pinned_model`) and sets `TRAINED_UNTIL_MS`: the approval pins the
  strategy file, the strategy file pins the model; the gate marks the Binance long history n/a (it would be
  in-sample) and the HL gate window lies after TRAIN_END. `ml.panel_from_md` rebuilds the runtime fields from
  MarketData (30-day lookback suffices: no training at runtime).

## Commands
- `botterter screen hypotheses/<file>.py` — explore (net after HL taker costs on turnover, Binance funding, maker net).
- `botterter ml check hypotheses/<file>.py` — explore-only diagnostics → `reports/ml/<name>.md`: daily rank IC (t on
  non-overlapping days) of every member, the composite and the ML walk-forward; PBO by CSCV over them; purged /
  embargoed 5-fold CV; feature importance; pin check. Logged as `ml:<name>` (mode `ml_check`).
- `botterter ml train hypotheses/<file>.py` — the frozen model (refuses a TRAIN_END after the explore end).
- Confirmation: the normal queue rule and `--confirm` (one per file version, fixed bar e ≥ 20).

## Rules for research runs
- One file version = one trial. Do not tune ML settings, features or the member threshold on screen, check or gate
  results; a new version needs a reason that is not a result.
- A new composite needs a new cutoff date and the rule's output pinned as is.
- No horizons under 1 day, no HRP, no meta-labelling, no performance-weighted members (survey traps).

## Development results (worktree, 2026-12-16; explore window 2023-12-01 .. 2025-12-15; not in the real ledger)
| | net bps / 7 d | Sharpe | t_day | e | periods | daily IC (t) |
|---|---|---|---|---|---|---|
| xs_combo_v1 | +140 | 2.62 | 3.70 | 82 | 104 | +0.123 (4.67) |
| xs_ml_v1 | +82 | 1.77 | 2.18 | 1.9 | 79 | +0.096 (4.59) |

Members' daily IC: young_supply_overhang +0.130 (4.04), attention_composite +0.095 (3.80), frog_in_pan +0.061 (2.88),
participation_shock +0.062 (1.75), funding_stubborn +0.029 (1.19). PBO 0.01. ML purged 5-fold CV IC +0.08 … +0.16
in every fold. Explore numbers are biased upward (the members were selected on this window); only the one
confirmation on the hidden year is evidence. The ML did not beat the linear composite (as the survey expected).

**Confirmation #3 (2026-12-17, run 20261216-190108): xs_combo_v1 FAILED** — e 1.67 (needs 20), net +47.0 bps / 7 d on the
hidden newest year (explore +140). Positive but about a third of the explore number: the members' selection on the explore
window inflated it, as warned. The file stays as the record; a v2 needs a new cutoff and a reason that is not this result.
