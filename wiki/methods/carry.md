# Carry measurement (base yield)


> **Stopped and code removed on 2026-12-20 (human decision, cleanup).** Shelved on 2026-12-17; the daily run, the CLI command and the extra L2 stream (ranks 21-50) are gone. The text below is kept as a record; restore the code from git (`git show 401e906:src/botterter/discovery/carry.py`) if a human reopens it.
type: reference
Built 2026-12-17 (human request "収益を高める改善を全て実装"; survey proposal #5). Code:
`src/botterter/discovery/carry.py`. Report: `reports/carry.md` (daily bulk update, `botterter carry`). It measures what
delta-neutral funding carry would have earned on our own data. Nothing trades: it is input for two human decisions.

## A. Hedged HL short (short perp + spot)
The short receives HL funding and the spot leg cancels the price move. Shown per coin: funding APR (all days / 90 / 30),
share of negative days, worst 7-day sum, and days of carry to pay one round trip (23 bps for both legs, taker; from the
survey).

Coins with an HL spot market (BTC, ETH, SOL via Unit; HYPE native) can be built on HL alone. With standard margin the
legs do not net, so the return on capital is about half the funding APR. For reference, a public paper test shows
+5.6 % in 2026 (`wiki/sources/qiita_advent_2026.md` #8). Risks:
- negative funding stretches;
- ADL of the short leg (2025-10-10);
- Unit custody;
- margin on the short.

## B. HL vs Binance funding spread (same coin, delta-neutral pair)
The pair is short on the venue that pays more and long on the other. It earns the daily funding spread minus the
change in the price basis ln(HL / Binance).

Fixed rule, not tuned, decided from data up to the previous day:
- Enter when the trailing 7-day mean spread × 7 exceeds one round trip (27 bps, four taker fills).
- Hold while the trailing mean keeps its sign and still covers half a round trip.
- Costs: half a round trip per entry or exit.

Trading it needs an account and API trading on Binance, which only the human can decide (CLAUDE.md rule 2). It also
needs a hedge runtime that keeps both legs equal and a way to move money between venues. The single-venue gate
cannot judge it.

## How it differs from what was rejected
`funding_carry` (directional, DD −74 %) and `xs_funding_carry_neutral` (dollar-neutral across coins, funding eaten by
costs) were perp-only books on one venue. Both measurements here hedge the same coin, so the price risk is the basis,
not the coin. A perp-only version stays rejected.

## Decision inputs for the human
- A: is the HL-spot coins' APR, halved for capital, worth a spot leg in ops? A spot leg means wallet actions and a
  new order type.
- B: is the pooled net per unit notional, after basis and costs, worth a second venue? A second venue means keys and
  a transfer path.
- Neither measurement is a confirmation. Before anything trades, a pre-registered rule and a paper period on the
  chosen setup would follow.

## Human decisions
- 2026-12-17, A (spot leg): not built; kept as a future idea. At 1,000,000 JPY (~$6,700, standard margin) a normal
  year gives ~55,000 JPY (funding 11 %, halved), about 20,000 JPY a year more than HL Earn. It would still need ADL
  re-hedging within minutes, automatic re-balancing after large moves, and the whole sum on one venue. Revisit with
  much more capital (portfolio margin above $10k), in a bull market with high funding, or when this report shows a
  much higher HYPE APR. The measurement keeps running.
- 2026-12-17, B (second venue): not built; kept as a future idea. The human cannot use Binance futures (Japanese
  residents are served by Binance Japan, which has no derivatives). Binance public data is unaffected. Another venue
  (e.g. a perp DEX usable from Japan) would need its own data collection and research first. The measurement keeps
  running as a view of HL's funding against the largest venue.
