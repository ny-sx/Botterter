# Screened hypotheses

One line per hypothesis file in `hypotheses/` (the file's docstring holds the mechanism). Newest first.
`botterter screen --status` shows the live numbers; reports are in `reports/screens/`.
"best explore" = the (horizon, side) with the highest day-clustered t in the latest exploration, after HL costs.
Decision: `dropped` (why), `revised -> <name>`, `confirm #n PASSED/failed`, `strategy <name>`.

| date | hypothesis | mechanism | best explore | decision |
|---|---|---|---|---|
| 2026-12-09 | `big_trade_size` | new: avg trade size (quote/trade) over 1h ≥ 2x its 7d avg with ≥ 1 % hedged move, follow informed size (rev 1: 3x gave only 44 events) | fade @240m: +23.2 / −7.1 bps, t −0.3, 788 events / 60 coins; follow −52 to −64 bps, t −2.4 @240m | dropped: sign opposite to mechanism, median < 0 on both sides |
| 2026-12-09 | `volume_regime_shift` | A1 attention regime: 3d volume ≥ 4x prior-30d 3d avg and \|3d hedged ret\| ≥ 5 %, follow | follow @1440m: +55.9 / −34.9 bps, t 1.0, years 3/3, coins 67 %, 342 events / 57 coins | dropped: mean from a few long-tail continuations (median < 0); follow results are survivorship-optimistic |
| 2026-12-09 | `daily_close_chase` | S1 daily-candle flows: UTC day ≥ 7 % vs BTC closing in top/bottom 10 % of range, follow | follow @1440m: +3.9 / −26.3 bps, t −1.8, 1196 events | dropped: no after-close flow |
| 2026-12-09 | `lottery_fade` | B4 lottery demand: 24h ≥ +15 % vs BTC, fade | fade @720m: +13.2 / +80.3 bps, t 2.1, hit 56 %, years 1/3, coins 53 %, 1736 events / 64 coins | dropped: high hit rate but squeeze tail eats the mean; years 1/3 |
| 2026-12-09 | `crowded_premium_slow` | C1 slow: 3d mean premium ≥ 5 bps while the crowd has not gained over 3d, fade | both sides −15 to −22 bps net (gross ≈ 0), 7.6k events | dropped: sustained premium carries no price information |
| 2026-12-09 | `leveraged_chase` | C1/C4: 24h ≥ 10 % vs BTC with OI +20 % and premium on the same side, fade | fade @720m: +96.7 / +99.0 bps, t 0.25, years 1/2, coins 77 %, 287 events / 56 coins | dropped: huge dispersion, day-clustered t ≈ 0, too few events |
| 2026-12-09 | `squeeze_exhaustion` | F1 slow: 4h ≥ 5 % vs BTC with OI −5 %, fade | fade @720m: +45.7 / +17.4 bps, t −0.08, years 2/2, coins 74 %, 1662 events / 65 coins | dropped: mean/median positive but day-clustered t ≈ 0 (a few busy days carry it) |
| 2026-12-09 | `btc_diffusion_slow` | D1 slow: BTC 60m ≥ 2 %, coin moved < 30 % of it, follow BTC on the laggard | follow @240m: −6.8 / −14.9 bps, t 0.0, 3536 events / 66 coins | dropped: laggards do not catch up at 1–12h |
| 2026-12-08 | `settlement_rebound` | F3 funding settlement flows: at 00/08/16 UTC with |1h premium| ≥ 5 bps, follow the paying side's rebound | fade @240m: −21.6 bps net (cost 25), t −7.9, 40.9k events / 66 coins; gross within ±3 bps at all horizons | dropped: no settlement effect on Binance 1m |
| 2026-12-08 | `quiet_momentum` | B2 underreaction: 24h move vs BTC ≥ 3 sd on below-median volume, follow | fade @720m: +18.0 / +49.1 bps, t 1.45, but only 84 events / 41 coins; follow side negative (opposite of hypothesis) | dropped: too rare, and the sign is the reverse of the mechanism |
| 2026-12-08 | `weekend_fade` | B3 weekend illiquidity: Fri→Sun move vs BTC ≥ 3 %, fade on Monday | follow @240m: +12.5 / −23.6 bps, t −0.24, 2317 events; fade side −14 to −63 bps | dropped: no Monday reversal (mean driven by a few continuations) |
| 2026-12-08 | `oi_buildup_break` | C4 OI +10 %/24h with |ret| < 1 %, then 1h break ≥ 2 %, follow | follow @720m: −21.0 / −21.7 bps, t +0.54, 663 events / 61 coins; gross ≈ +4 bps | dropped: break follow-through ≈ 0 gross |
| 2026-12-08 | `taker_flow_persist` | C3 order-flow persistence: 30m taker share ≥ 65 % on ≥ 2x volume, follow | follow @240m: −21.1 bps, t −6.5, 15.7k events; gross +4 bps @240m, fade +2 bps @15–60m | dropped: flow footprint carries ~no information after 1m delay |
| 2026-12-08 | `top_trader_divergence` | C2 top-trader L/S positions ±10 %/24h against a ≥ 3 % move, follow top traders | follow @1440m: −22.2 / −11.6 bps, t −2.7, 9.0k events, years 0/2, coins 44 %; fade @240m gross +5 bps | dropped: top traders are not better informed at 4–24h |
| 2026-12-08 | `premium_dislocation` | F4 premium ≥ 3 sd from its 7d distribution, fade | fade @720m: −26.4 bps, t −4.7, 52.7k events; gross ≈ 0 (|gross| < 1.5 bps at every horizon) | dropped: premium extremes do not predict hedged price moves |
| 2026-12-08 | `stop_break_fade` | F2 stop clusters: close ≥ 0.5 % beyond prior 24h high/low on 15m volume ≥ 3x, fade 4–24h | fade @1440m: −27.3 / −3.3 bps, t −1.0, 28.5k events; gross ≈ ±2 bps | dropped: no post-breakout overshoot after 1m delay |
| 2026-12-07 | `liq_overshoot` | F1 liquidation cascade: 15m ≥ 3 % with OI −3 % | fade @240m: +25.2 bps net, t 2.26, years 2/2, coins 54 %, 1112 events / 66 coins | dropped for now: below confirm bar (t < 4); 15m/60m both sides negative after costs |
