# Worldwide automated-trading knowledge survey (human-commissioned, 2026-12-16)

Question from the human: the app discovers edges, turns them into bots and retires them when the edge is gone (HL and,
later, US equities). **What system-level features should be added to raise profit?** Edge ideas themselves were
surveyed already ([edge report](edge_report_2026-12-15.md), [Qiita](qiita_advent_2026.md), [nomi_po4](nomi_po4_2026-12.md));
this page is about the loop around them.

Method: four parallel web surveys (portfolio and lifecycle, HL venue economics, new crypto data, US equities and Japanese
tax). They read abstracts, official docs and practitioner posts, not full papers: check a figure before relying on it.
Grades: A = peer-reviewed or replicated, B = fund or practitioner publication, C = blog or anecdote.

Status: **proposals to the human, nothing adopted.** Most need `src/` or `config/` (human-owned) or a wallet action
(human-only, CLAUDE.md rule 2). Research agents: do not re-run this survey; the items a research run can act on are
marked "agent".

Starting point (funnel 2026-12-15): 147 hypotheses explored, 2 confirmations, 1 pass, 0 live bots. The loop's binding
constraint is that weak signals (t ≈ 2–3) die one at a time, plus costs and data.

## Proposals, ranked by expected effect on net profit

| # | proposal | why (grade) | loop stage | who | effort |
|---|---|---|---|---|---|
| 1 | **Composite lane**: one pre-registered equal-weight composite of the weak-signal pile, confirmed once as one trial; later an ML combiner as its own family | forecast-combination puzzle and 1/N (A); breadth (Grinold–Kahn); WorldQuant alphas avg corr 16 % (B) | discovery, gate | human (src) | L |
| 2 | **Parameter ensembles** instead of picking the best grid point | Hurst–Ooi–Pedersen trend blend (A); Newfound: selection ≈ no gain over the ensemble (B); `tsmom_majors` died of lookback instability | strategy | agent (1-point grid that averages lookbacks) | S |
| 3 | **After-tax routing**: equity edges in NISA / 特定口座 first, after-tax hurdle for HL edges | same pre-tax profit is worth 1.15–2.3× after tax in equities at mid/high income (section 5) | allocation, equity stage 2 | human | S–M |
| 4 | **New backfillable data**: HL builder-code fills, token unlock calendar, more listing notices (Bithumb, Coinbase, Robinhood, OKX) | section 3 | discovery | human (collectors) | M each |
| 5 | **Base yield on idle capital**: HL spot/perp carry as a gated bot, HL Earn, moomoo USD MMF | HL baseline funding 10.95 %/yr to shorts at zero premium (docs); BTC averaged ~11.8 %/yr in H1 2026 (Coin Metrics, B) | new bot type | human (spot leg in ops) | M–H |
| 6 | **Lifecycle fixes**: expect ~50 % of backtest Sharpe live; sequential test instead of repeated z; hibernate retired bots in paper and reactivate on e-values | OOS ≈ 50 % of IS (Falck–Rej–Thesmar, A); factor momentum (Ehsani–Linnainmaa, A); stop-outs over-fire (Bailey–López de Prado, A) | monitor / retire | human (ops) | M |
| 7 | **Portfolio layer** across bots: inverse-vol, cluster caps, portfolio vol target | inverse-vol ≥ HRP with crude covariances (B); Carver handcrafting (B); vol targeting helps momentum (A), mixed elsewhere | sizing | human (ops) | M (worth it at ≥ 3 bots) |
| 8 | **Cost levers**: referral code (−4 % fees), cost model calibrated from own fills (TCA) | HL docs; Qiita maker adverse selection | execution, gate | human (wallet, gate) | S / M |
| 9 | **Safety pack**: `scheduleCancel` heartbeat, `expiresAfter`, API-wallet expiry alarm, OI-cap / delisting / leverage-cut watchers, ADL reconciliation, limit prices on stops, external dead-man check | HL incidents 2025–26 (section 2) | ops | human | M |
| 10 | **Equity stage-2 inputs**: exact moomoo cost model, turnover cap, survivorship-free ETF universe, EDGAR events, long-only until $2,500 | section 4 | equity gate | human | M |

## 1. Portfolio and lifecycle

**Composite of weak signals.**
- Simple averages usually beat estimated weights (Smith & Wallis 2009, A; Claeskens et al., A). None of 14 optimisers
  consistently beat 1/N; mean-variance needs ~3,000 months for 25 assets (DeMiguel et al. 2009, A,
  https://ideas.repec.org/a/oup/rfinst/v22y2009i5p1915-1953.html).
- Trap: combining the best k of n is almost as biased as the best of nᵏ (best 3 of 20 ≈ best of 1,780; Novy-Marx,
  NBER w21329, https://www.nber.org/papers/w21329).
- Shape that keeps it honest here: membership rule fixed before looking (e.g. "every file with a MECHANISM and explore
  same-age excess t ≥ 2 at its pre-registered side, explored before date D"); signs from each file's pre-registered
  side; equal risk weights; one confirmation on the hidden year as ONE trial. Members were selected on explore data
  only, so the hidden year stays clean. One netted book also cuts turnover (inference).
- Rank new hypotheses by their marginal contribution to the composite, not standalone t (Numerai MMC/TC, B,
  https://docs.numer.ai/numerai-tournament/scoring/meta-model-contribution-mmc).
- The mean of arbitrarily dependent e-values is an e-value (Vovk & Wang 2021, A, https://arxiv.org/abs/1912.06116),
  so the forward ledger could carry a composite e-value without independence assumptions.
- ML: Gu, Kelly & Xiu 2020 (A, https://www.nber.org/papers/w25398) found the value in non-linear interactions of many
  weak characteristics. Short-horizon crypto ML beats chance but loses after costs (Jaquart et al. 2021, A). The
  richmanbtc mlbot tutorial (C, https://github.com/richmanbtc/mlbot_tutorial) itself says it is not profitable as is.
  Use ML only as the combiner, after the linear composite, with purged / combinatorial purged CV and the probability of
  backtest overfitting (Bailey et al., https://papers.ssrn.com/abstract=2326253).
- Backtest Sharpe explained almost nothing of 888 Quantopian algorithms' OOS results (R² < 0.025; Wiecki et al. 2016).

**Parameter ensembles.** Equal-weight 1/3/12-month trend was positive every decade since 1880 (Hurst, Ooi & Pedersen
2017, A). Newfound tested 1,023 trend specifications: picking recent winners gave no consistent gain over the
ensemble (B, https://blog.thinknewfound.com/2019/12/timing-trend-model-specification-with-momentum/). A strategy that
averages its lookbacks with a 1-point PARAM_GRID is one trial, so the deflated-Sharpe bar is lower. Apply to new
hypotheses, not to re-parameterise a rejected strategy.

**Allocation across bots.** Inverse-vol is more robust than HRP or min-variance with crude covariances (Risks 2019, B,
https://mdpi.com/2227-9091/7/3/74). Carver's handcrafting: equal weights within groups of similar rules, Sharpe tilt
0.6–1.4× only (B, https://qoppac.blogspot.com/2018/12/portfolio-construction-through_7.html). Vol targeting: +25 %
Sharpe on the market (Moreira & Muir, A) but usually lower Sharpe in real time across 103 strategies (Cederburg et al.
2020, A), momentum excepted (Barroso & Santa-Clara 2015, A: 0.53 → 0.97). Shrunk Kelly beats raw Kelly when the edge is
estimated (Baker & McHale 2013, A); data confidence already plays that role here.

**Decay and retirement.** 97 predictors: −26 % OOS, −58 % after publication (McLean & Pontiff 2016, A). OOS ≈ 50 % of
IS (Falck, Rej & Thesmar 2022, A, https://arxiv.org/abs/2105.01380). Naive Sharpe stop-outs fire skilled managers up to
3× too often; recovery takes ~3× the loss period (Bailey & López de Prado 2015, A). Factors earn 1 bp/month after a
losing year vs 53 bp after a winning one (Ehsani & Linnainmaa 2022, A, https://www.nber.org/papers/w25551); crypto
factor momentum too (Fieberg et al. 2023, A). Contrarian factor timing fails (Asness et al. 2017, A).
Today `live_monitor.py` compares live to the full backtest with a z-test repeated hourly, and a retired strategy also
leaves paper. Proposal: expected = ~50 % of backtest; CUSUM or an e-process with a set false-alarm rate; retired bots
keep running in paper and come back at pilot size only when an e-value on post-retirement data clears the bar (e-BH
across the retired pool).

**Incubation.** Incubated funds beat others by 3.5 % until launch (Evans 2010, A): select on incubation, then shrink.
The pilot already matches practice; promote pilot → full on a shrunk blend of backtest and pilot, never pilot alone.

## 2. HL venue economics (docs as of 2026-12-16; hyperliquid.gitbook.io/hyperliquid-docs)

- **Fees** (`trading/fees`): base taker 4.5 / maker 1.5 bps; tier 1 needs > $5M 14-day volume (~$10.7M/month).
  Maker rebates need ≥ 0.5 % of exchange maker volume: unreachable. HYPE staking −5 % (>10 HYPE) … −40 % (>500k);
  staking from the trading address needs no link (a linked staking account can sweep the trading account). Referral
  code −4 % for the first $25M (`referrals`; unverified whether it can be set after trading). Moving a round trip from
  taker to maker saves 6 bps, more than every discount. HIP-3 growth mode (since 2025-11) cuts protocol fees 90 %
  (HIP-3 is not traded here). Builder codes add fees on top: no saving for a self-trading bot.
- **Funding**: baseline 0.00125 %/h = 10.95 %/yr simple to shorts at zero premium; cap now 0.5 %/h. HL BTC averaged
  0.00135 %/h in H1 2026, 1.95× as volatile as Binance (Coin Metrics,
  https://coinmetrics.substack.com/p/state-of-the-network-issue-368). Backtests already charge funding (engine.py).
- **Spot/perp carry**: spot legs HYPE (native), uBTC/uETH/uSOL via Unit (2-of-3 MPC, no proof of reserves; BTC
  withdrawals delayed 2025-04). Standard margin does not net spot against the short: 50/50 capital split → ~5–6 %/yr
  on capital, which matches the Qiita paper result for 2026 (+5.6 %). Portfolio margin (beta, accounts > $10k; BTC
  LTV 0.5, HYPE 0.65) nets them; its liquidation order is "not deterministic". Round trip 11 (maker) – 23 (taker) bps.
  Risks: negative funding, ADL of the short leg (2025-10-10 left market makers with naked spot), Unit. Differs from the
  rejected `funding_carry` / `xs_funding_carry_neutral` (perp vs perp); the 2026-12-15 report's "constant carry: not
  adopted" stands until a human decides on a spot leg.
- **Idle USDC**: HL Earn supply ~3.1–3.75 % APY (Oct 2026, https://defillama.com/protocol/hyperliquid-earn).
- **Vaults**: leader 10 % profit share, keeps ≥ 5 %, creation fee raised to 10,000 USDC (~2026-04); HyperCore vaults
  are "legacy". HLP: $604M (2025-09) → ~$146M (2026-12), recent APR ~3.5–7 %, POPCAT −$4.9M (2025-11-12).
- **API safety** (`for-developers/api`): `scheduleCancel` dead man's switch (≥ 5 s ahead, ≤ 10 triggers/day; unverified
  whether it cancels TP/SL triggers: test on testnet first); `expiresAfter`; address rate limit 10k + 1 per $1 traded,
  then 1 request / 10 s (buy more with `reserveRequestWeight`); nonces: one API wallet per process, never reuse a
  deregistered API wallet address; API wallets expire (`valid_until`) and the bot then stops silently; market TP/SL
  allow 10 % slippage (set limit prices on thin coins); `perpsAtOpenInterestCap` rejections. Already used: `cloid`.
- **Venue incidents**: 2025-10-10 first cross-margin ADL in two years, ~$2.1B closed in 12 min
  (https://arxiv.org/abs/2512.01112); JELLY force-settled at $0.0095 vs $0.16–0.50 market; XPL pre-launch 2.5× spike
  (2025-08-26); POPCAT $20M fake bid wall; HIP-3 SK Hynix oracle anomaly −17.9 %, $57–60M liquidated (2026-07-28);
  API outage 2025-07-29 (37 min, $2M refunded); delistings settle at the 1 h oracle TWAP; leverage cuts bite on modify.
- **Latency**: validators in AWS Tokyo; median order-to-fill 884 ms of which ~5 ms network (glassnode, 2026-03).
  Colocation and priority fees do not matter for minute-scale bots.

## 3. New crypto data (none has post-2023 peer-reviewed directional evidence at 1 h–7 d after costs)

- **HL builder-code fills**: daily LZ4 files of all fills routed through each builder (front-end apps = retail flow
  tagged by app, not by address), from ~2024-10-27, free (`trading/builder-codes`; Allium mirror). Analogy: Robinhood
  herding predicts −4.7 % over 20 days (Barber et al., JF 2022, A). No crypto test exists. **Backfillable**, so it does
  not wait out the 45-day holdout. First hypothesis: coin's 24 h builder net buying in the top decile of its own
  history → short 3 d, same-age excess test.
- **Token unlocks**: Keyrock, ~16,000 events / 40 tokens: ~90 % show negative pressure from ~30 d before to ~14 d
  after; team unlocks worst (B, vendor, no costs, https://keyrock.com/from-locked-to-liquidity-what-16000-token-unlocks-teach-us/).
  Data: Tokenomist (paid; trial). The repo's unlock files (`unlock_cliff_fade`, `monthly_unlock_spread`) used proxies,
  not a calendar: a calendar is new data.
- **More listing notices**: Coinbase listings earn more short-term than Binance (Li et al., AFT 2025); Bithumb listed
  144 coins in 2025. Extends `data/announcements.parquet`.
- **Deribit DVOL / skew**: forecasts volatility, not direction (several A papers; a 2026 FRL paper finds no robust
  direction signal). Use for sizing or regime only. Free API.
- **Macro calendar**: BTC's first hour after FOMC has ~2× the absolute return (FRL 2026, A); sign unstable → risk
  filter, not signal.
- Weak or dead: Coinbase premium (kimchi twin; kimchi is dead here), ETF flows (corr 0.09 with next day; the 4 pm ET
  fixing window is an untested angle), stablecoin mints (follow prices), Google Trends (gone under robust SEs), other
  DEX funding (Binance leads), LLM news / X sentiment (look-ahead bias, decay), CME COT.
- **How others say they find edges now** (2025–26): immature venues and listings, venue mechanics (oracle,
  liquidation engine), pre-market tokens; carry fell below 4 % on CEXs by mid-2025 (BitMEX via CoinDesk). UKI's
  survey of Japanese botters: AI agents mass-produce short-term strategies, so alpha is used up faster; risk premia
  hold up better than idiosyncratic alpha.

## 4. US equities: inputs for stage 2 (moomoo Japan)

- Commission 0.132 % per side incl. tax (cap $22); **NISA: no US-stock commission**. FX: manual real-time ~3 sen/USD
  (~2 bps); automatic 25 sen (~16 bps): never automate the conversion. USD can be held.
  (https://www.moomoo.com/jp/support/topic7_184, topic7_176)
- US margin / short: ~1,000 names, long 4.5 %/yr, borrow ≥ 1.5 %/yr, **deposit ≥ $2,500** → the ¥100k start is
  long-only. Fractional shares from $1 (regular hours, not confirmed via API).
- OpenAPI for Japan since 2026-03-13: US stocks and options, 15 orders / 30 s, market orders only in regular hours,
  demo environment (no extended hours). USD MMF since 2025-03-21 (min $5).
- Anomalies after costs: average anomaly ~4 bps/month net (Chen & Velikov, JFQA 2023, A); only < 50 %/month one-side
  turnover survives (Novy-Marx & Velikov, RFS 2016, A). PEAD gone outside microcaps (Martineau 2022); overnight drift
  flat 2021–25 (NY Fed, 2026-07); pre-FOMC drift gone after 2015; S&P additions < 1 % in the 2010s (Greenwood & Sammon,
  JF 2025). Best fit for a small slow account: industry / sector ETF momentum monthly (also avoids the 250-name
  survivorship bias). Free event data: SEC EDGAR 8-K / XBRL, S&P and FTSE Russell change lists.

## 5. Japanese tax and regulation (information only: a 税理士 / lawyer must confirm)

- Listed stocks: 20.315 % separate taxation, 3-year loss carryforward with yearly filing (NTA 1474). NISA growth quota
  ¥2.4M purchases/yr, ¥12M lifetime in it; no tax, no loss offset, no shorting.
- HL crypto today: 雑所得, comprehensive, up to ~55.9 %; no carryforward, no offset with stocks (NTA 2260). The 令和8
  outline (2025-12-19) gives 20 % separate taxation to 特定暗号資産 transferred **to a registered business**, and moves
  their derivatives into the futures regime; expected from 2028-01-01 (FIEA amendment promulgated 2026-07-23). An
  offshore unregistered venue such as HL very likely stays 雑所得 (inference).
- Same ¥1M pre-tax profit after tax: equity 特定口座 ¥797k, NISA ¥1.0M, HL ¥798k / ¥696k / ¥563k / ¥441k at taxable
  income ¥2M / ¥4M / ¥10M / ¥40M+. Above ~¥3.3M taxable income a yen of equity edge is worth 1.15–1.8× a yen of HL edge
  (1.4–2.3× in NISA). Salaried with ≤ ¥200k other income: no national return, resident tax ~10 % still (confirm).
- Regulation: no FSA warning naming HL found; UK FCA (2026-05), MAS (2026-06), HK SFC (2026-11-18) and Malaysia SC have
  acted. The amended FIEA applies crypto unfair-trading rules regardless of venue, DEX included. Managing others' money
  through a vault plausibly needs 投資運用業 registration; unregistered crypto business penalties up to 10 years /
  ¥10M (https://www.businesslawyers.jp/articles/1568).

## Traps (do not adopt)
- Fitting composite weights or stacking ML on the history the members were chosen on (Novy-Marx; 1/N).
- Performance-chasing allocation: bandits (one unreplicated paper), regime switching, auto size-up after a win streak
  (Kashihara, Qiita), re-weighting bots on recent P&L.
- HRP and meta-labeling at ≤ 15 bots; short-horizon crypto ML; daily round-trip US equity strategies (26 bps/day).
- Vault leadership (10k USDC fee, licensing), HLP deposits, builder codes for self-trading, colocation, priority fees.
- HIP-4 outcome markets: prediction markets, CLAUDE.md rule 3.

## Unverified
Referral after trading / self-referral; whether `scheduleCancel` cancels trigger orders; Earn balance as margin outside
portfolio margin; API wallet maximum expiry; HL ETH / HYPE funding averages (compute from the `funding` view); moomoo
NISA and short orders via the API; the 2027 surtax change for separately taxed income; the ¥200k rule for this case.
