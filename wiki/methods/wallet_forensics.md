# Wallet forensics: turn a winning HL wallet into a testable trigger

Source: [nomi_po4 2026-12](../sources/nomi_po4_2026-12.md) ("monitor winning wallets, analyse their edge, take it"; skill `bot-tx-forensics`). Mechanism W2 in the [hypothesis library](hypothesis_library.md). Script: `research/wallet_forensics.py`.

**Why not just copy the wallet (W1)?** Copying a wallet's trades 60–120 s late is negative on the forward ledger so far (`wallet_follow`). A fast wallet's edge is spent before we enter. Its *trigger* is different: if the trigger is a market state we can observe ourselves, we can trade that state at our own speed. We can also screen it on Binance history, which the wallet itself never touched.

**When:** in research sessions, once HL trades are visible (~2027-01-20; `positions` from ~2027-01-25). Before then the script prints "no HL trades visible".

## Steps
1. **Pick wallets.** Run `python research\wallet_forensics.py --top 10 --days 14`. It ranks takers by wallet_markout's 15 m post-impact markout and keeps only those positive in both halves of the window. Or pass `--address` for addresses from `state/candidates` (`wallet:` hits) or from the `positions` top 100.
2. **Read the profile.**
   - Taker share near 0 means a market maker, which cannot be copied as a trigger. Skip it.
   - Note the coins and the hour-of-day concentration.
   - Note the holding time:
     - Minutes: a latency edge. Out of reach for our 15 m grid and hourly runtime, so stop here.
     - Hours to days: worth going on.
3. **Check that it is skill, not luck.** The markout must be the same sign in both halves at the wallet's own horizon. One half carrying everything means stop.
4. **Find the trigger.** Read the feature table. A feature is a trigger candidate only when **both** hold:
   - `|x| ratio` ≥ 1.5: the wallet acts in unusual states of that feature.
   - `aligned` ≥ 65 % or ≤ 35 %: it consistently follows or fades the feature.

   Features:
   - `ret_5m`, `ret_60m`, `ret_24h`: momentum or reversal.
   - `bn_lead_5m`: trades the Binance→HL lag.
   - `basis_bps`, `premium_bps`, `funding_bps_h`: dislocation or carry.
   - `oi_ch_60m`: positioning.
   - `vol_15m_vs_24h`: attention or volume shock.
5. **Write the trigger as a mechanism.** Ask who pays the wallet, using the [counterparty map](counterparty_map.md). Without a counterparty, a feature pattern is a curve fit.
6. **Turn it into a hypothesis file** that uses only Binance-available fields (close, volume, taker flow, premium, funding, OI, ls ratios). Pre-register `CONFIRM` and `MECHANISM` **from the forensics result**, then explore on Binance history as usual. Most of these files will be screened on data the wallet never saw, which makes this the clean test.
7. **Record it** in `wiki/hypotheses.md`. Use the hypothesis name. Never put a raw address in the wiki: an address is not a mechanism, and it changes.

## Pitfalls
- **Selection bias, twice over.** Wallets are picked on the same window as their profile. The table then tests about 10 features × N wallets. A |t| of 3 in this table is not evidence. Only a Binance screen and a confirmation count.
- **Hidden inventory.** The script sees only fills in the window. A position opened earlier is invisible, so holding times and round trips are approximate. Use the `positions` table, when visible, to check the wallet's real position.
- **Several addresses, one operator.** Large traders split across addresses (sub-accounts, vaults). Two flagged wallets with the same trigger and coins are one observation, not two.
- **TWAP slices.** Zero-hash fills are TWAP children (see the `twap_flow` scanner). A wallet that "wins" on them may simply be a large TWAP that moved the price itself. The script uses post-impact markouts, but check the hash anyway.
- **Bait.** A visible winning wallet can be a lure: it builds a record, then trades against its copiers (round1129 in [qiita_advent_2026](../sources/qiita_advent_2026.md)). This is one more reason to trade the trigger and not the wallet.
- **Decay.** If the wallet's edge is public enough for us to find, others have found it too. Rely on the forward ledger's kill rule, not on the in-sample size.
- **Holdout.** Run the script only inside research sessions. They respect `BOTTERTER_RESEARCH_CUTOFF_MS`. A profile drawn from the last 45 days leaks the gate's holdout.
