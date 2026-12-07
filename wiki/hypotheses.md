# Screened hypotheses

One line per hypothesis file in `hypotheses/` (the file's docstring holds the mechanism). Newest first.
`botterter screen --status` shows the live numbers; reports are in `reports/screens/`.
"best explore" = the (horizon, side) with the highest day-clustered t in the latest exploration, after HL costs.
Decision: `dropped` (why), `revised -> <name>`, `confirm #n PASSED/failed`, `strategy <name>`.

| date | hypothesis | mechanism | best explore | decision |
|---|---|---|---|---|
| 2026-12-07 | `liq_overshoot` | F1 liquidation cascade: 15m ≥ 3 % with OI −3 % | fade @240m: +25.2 bps net, t 2.26, years 2/2, coins 54 %, 1112 events / 66 coins | dropped for now: below confirm bar (t < 4); 15m/60m both sides negative after costs |
