# Qiita Advent Calendar 2026「botter/AI投資」 — what it offers edge discovery

Source: https://qiita.com/advent-calendar/2026/botter. Read 2026-12-12, when 23 articles were out (series 1 days 1–12, series 2 days 1–11).
- **Read in full: 21.** The series 2 list itself came back only as a model summary, but every article was fetched directly.
- **Not read: 2.** S1-2 and S1-9 are X posts, which returned HTTP 402.
- **Skipped: S1-4.** It is about prediction markets, which CLAUDE.md rule 3 rules out.
- **Days to revisit when they are published:**
  - **S2-22 (shiokara): a quarterly anomaly.** Untested here; we have no quarter-end or expiry hypothesis yet.
  - **S1-13 (tomo_alpaca): "no alpha left in daily bars".**
  - **S2-18 (sasakureitos): cross-exchange price-gap bot.**
  - **S2-20 (natsume2501): on-chain.**
  - **S1-21 (shiokara): 300 Claude-built bots that lost ¥10M in a week.** It is a failure post-mortem.
  - **S1-22 (Manbosan): spread on an obscure protocol.**

All profit figures in these articles are self-reported and unverified. None of them is evidence here.

## Edge ideas, checked against our record

| # | source | idea | our status |
|---|---|---|---|
| 1 | aobathree S1-3 | **Funding overheat → it keeps rising.** On the first day funding crosses 100 % a year, the coin returned +14.2 % over the next 10 days, against +2.0 % unconditional (n 244, 12 coins, 2019–26, raw returns). Only 44 % of those events fell. Shorting it failed on 96 parameter sets. | Screened as `funding_spike_follow` (2026-12-12): **dropped**. Pre-registered 7 d follow: +14 / median −210 bps, t 0.30. The article's number is a right-skewed tail plus beta, not a reliable drift. |
| 2 | round1129 S2-9 | **Follow HL TWAP buys.** On HL spot at launch, the book was fixed-grid, so the impact was computable. Filter for short-duration, large-notional TWAPs, and drop participants with high cancel rates. The edge decayed once 2–3 competitors took the same flow, and the author's bot was then hunted for losses of tens of thousands of dollars. | The `twap_flow` scanner has been forward-tracked since 2026-12-11. It cannot be tested in research before HL trades become visible (~2027-01-20). The refinement is noted in the hypothesis library (C3). |
| 3 | round1129 S2-9 | **Edge ≈ predictable counterparties × prediction accuracy × flow size × lack of competition.** Predictable means the counterparty has no discretion: stops, liquidations, cancels, TWAPs, deposits and withdrawals. "Point" edges (one counterparty's behaviour) are small and decay. "Surface" edges (premia) are broad. | Same as our counterparty-first rule. Added to the [counterparty map](../methods/counterparty_map.md). |
| 4 | muzineco S1-8, shin S2-2, dera S2-6 | **Fixed-ratio conversion anchors.** PLT→APT swap at 0.00339 APT: long PLT, short APT; the spread was about $38k, but the hedge was liquidated. ENJ's one-way chain migration kept the domestic price about 20 % above overseas: long at a 10 % premium, exit at 20 %; it ended with the delisting in 2026-10. Fractional-NFT ↔ token conversion: the 50 % "spread" was a halted conversion. | Untestable on our data. The announcements file has 23 swap/migration notices, 7 of them with a symbol, almost all 2018–20. HL perps never carry the convertible leg. Recorded, not pursued. The lesson is that a spread a closed arbitrage route leaves open is a trap unless you know the route will reopen. |
| 5 | aobathree S1-3 | An AI picking coins above 3 MAs with RSI ≤ 65 bought coins up ~2× vs alts over 14 d, which then lagged alts by ~5 points over the next 7 d. Its first gain was beta. | Covered: `xs_reversal_3d` (rejected), `post_pump_attention_exit` (t 0.39), `xs_attention_decay`. |
| 6 | aobathree S1-3, chanta S1-12 | **Maker edges vanish once conditioned on your own fill.** Lead-lag maker fills: 3 of 19 signals filled (16 %), mean −27.9 bps on fills, while the unfilled ones moved +8.4 bps the right way. XEMM's +5–6 bps board gap was gone on fills. HL market-making markouts over 45 min: BTC net −2.2 bps after adverse selection; positive only on thin HIP-3 books (para:VST +2.6). | Matches our paper simulator (maker fills only on volume that printed through our price). Treat any screen whose edge exists only in `maker net` as presumptively adverse-selected. See [backtesting](../methods/backtesting.md). |
| 7 | chanta S1-12 | **Score HL wallets on consistency** (months positive, max DD, balance), not one window. The top score of 38.2 belonged to an account with 3 of 24 positive months and a −$3.7M DD, lifted by a +$3.3M recovery in its last 30 days. | Our `wallet_markout` selects on a 24 h markout. A consistency filter needs leaderboard or portfolio history, which is not collected (a src change, human-owned). |
| 8 | aobathree S1-3 | Paper-only HL BTC funding carry (spot long + perp short): 2023 +15.1 %, 2024 +24.1 %, 2025 +10.6 %, 2026 (to Nov) +5.6 % a year. | Decaying. A delta-neutral carry is outside our perp-only runtime. |

## Method lessons (some need human-owned code)
- **3tomcha S2-3, test the checker.** Run the validator on fake events, i.e. shifted dates; they should almost never pass. Known-good signals should pass. Removing one duplicated criterion more than doubled the pass rate for real events. Our screen has no automatic placebo-date run: proposed to the human.
- **3tomcha S2-3, pass shape per type, written down before testing.**
  - Trend: the excess keeps widening with the horizon.
  - Mean reversion: the excess peaks within about 2 weeks and the entry does not dig deep first.
  - Event: a peak at the event that disappears when the same test is anchored on ordinary days.
  
  Added to [discovery](../methods/discovery.md).
- **3tomcha S2-3, minimum detectable annual Sharpe (daily data, 80 % power).** 1.78 with 3 years, 1.38 with 5, 0.97 with 10. This is the same idea as our MinBTL data confidence.
- **Koba S2-7 and irukiti S2-11, LLM research loops.**
  - Keep the proposer separate from a deterministic, hash-pinned scorer.
  - Hide validation and holdout results from the LLM, and log every scored rule.
  - Expect 52–73 % duplicate proposals; track new rules per call instead of fighting duplicates.
  - Switch family after 3 runs in a row on one family, and keep threshold tweaks to ≤ 20 % of attempts.
  - Stop a study when it stagnates.
  
  Ours already has most of these. The family-rotation rule would go in the research prompt (agents/, human-owned).
- **abbamboo S2-10, forward period only to reject.** Use the forward period only as a reason to reject, never to adopt; our holdout works the same way. The author also shuffles year order 40,000 times for the DD distribution, sizes at ¼ Kelly, and runs an external dead-man check: a heartbeat to Google Apps Script every 2 minutes, because a watchdog on the same PC dies with it.
- **irukiti S2-11, monitor data freshness, not process liveness.** Network stalls freeze silently.
- **Kashihara S1-10, no auto size-up after a win streak.** Four of four bots whose lot was auto-raised after a win condition drew down right after. They expect low-frequency edges to decay in 2–3 months.
- **Aikawa S1-6, address blocklists leak.** A blocklist of 568 prediction-market and gambling contracts missed 100+ forks, and asset-ID venues inside exchanges cannot be address-listed. This is relevant to rule 3 if an agent ever touches on-chain venues.
- **okahiro S1-11, keep keys off the agent's machine.** Keep keys and withdrawal-capable API keys off any machine an AI agent runs on.

Nothing transferable: harry_fire (three-fund separation with borrowing ≠ lending rates), Yoru-yuru, noboru (an untested RSI+MACD HL bot), UKI (a survey of X claims), kumi (audit-agent A/B), ageonsen (horse racing; odds as prior, ¼ Kelly).
