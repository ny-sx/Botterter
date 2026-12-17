# Live lifecycle, portfolio layer, costs and venue safety (survey #6-#9, 2026-12-16)

Human decision 2026-12-16 ("implement every proposal"); source: [global survey](../sources/global_survey_2026-12-16.md).
Everything that changes live behaviour has a config switch; the defaults below are what runs.

## #6 Lifecycle (`ops/live_monitor.py`, `config/risk_limits.yaml` `live_monitor`)
- **Expected live return = 50 % of the backtest** (`expected_haircut: 0.5`): OOS Sharpe roughly halves live
  (Falck, Rej & Thesmar 2022). The monitor judges a bot against that, not against the full backtest.
- **CUSUM instead of a repeated z test** (`rule: cusum`, `cusum_k: 0.5`, `cusum_h: 5`): on each complete day the
  standardized shortfall (expected - realized) / daily sd minus k is accumulated (floored at 0); above h the bot is
  halved, still above `persist_hours` later it is retired. The old rule (`rule: z`) tested the cumulative z every
  hour, which fires far more often than its nominal 2.5 % (Bailey & Lopez de Prado 2015). With k = 0.5, h = 5 a bot
  that performs exactly as expected alarms on average once in ~930 days (~2.5 years); a shortfall of one daily sd
  every day alarms after ~10 days on average (standard CUSUM run lengths).
- **Hibernation** (`paper.hibernate_days: 180`): a bot the monitor retired keeps running in paper on a separate book
  (`<name>#hib`). When that post-retirement paper shows an edge again (e >= 1 / `paper_seq_alpha` = 20 on complete
  days), Discord asks the human once; reactivation = re-run the gate on the same file, then the pilot path. Never
  automatic. A human retirement or a reject is final. (Factor momentum: losers keep losing, Ehsani & Linnainmaa.)

## #7 Portfolio layer (`portfolio_enabled: false` until there are >= 3 live bots)
- Inverse-volatility tilt across live bots from their daily live returns (last 60 days, >= 14 needed), clipped to
  [0.6, 1.4]; bots correlated above 0.7 share weight (/ sqrt(group size)). It only multiplies each bot's size; all
  risk limits apply afterwards. Not HRP / mean-variance (too noisy at this scale), not performance chasing.
- Turn it on in `config/risk_limits.yaml` (human) when the third bot goes live.

## #8 Costs
- `reports/tca.md`, written daily by the ops service (the ledgers in secrets/runtime are SYSTEM-only; `botterter tca` from a normal account says so): per ledger (paper / live), strategy and coin, measured one-way cost (slippage
  vs mid + fee, notional-weighted) vs half the gate's modelled round trip. Ratio > 1 = the gate is optimistic for that
  coin; a human recalibrates the cost tiers.
- Referral code (-4 % fees on the first $25M) is a wallet action: human only (see "Actions only a human can take").

## #9 Venue safety (`ops/venue_watch.py`, task `venue_watch` in the ops service; `config/settings.yaml` `live`)
- Hourly, read-only: our API wallet's `validUntil` (alarm `agent_expiry_warn_days` = 14 days before; an expired API
  wallet stops the bot silently), and for every coin we hold or manage: delisting, max-leverage cuts, open-interest
  cap (`perpsAtOpenInterestCap`). Each change is reported once.
- `stop_order: market` (default) | `limit`: market stops can fill with up to 10 % slippage on thin books; a stop-limit
  caps it but may not fill in a gap (the position then stays open). Kept market until a human decides.
- `schedule_cancel_seconds: 0` (off): dead man's switch via `scheduleCancel`, refreshed every minute while live is
  enabled. **Unverified whether it also cancels trigger orders (our protective stops).** Before enabling: on testnet,
  open a small position with a stop, set scheduleCancel 10 s ahead, stop refreshing, and check whether the stop
  survives. If it cancels stops, leave it off.
- ADL: the hourly ledger-vs-exchange reconciliation already alerts on any position the exchange changed (an ADL
  shows up as such a mismatch).

## Actions only a human can take (CLAUDE.md rule 2: no wallets, keys or orders for agents)
- **#5 Base yield on idle capital**: HL Earn supply (~3-4 % APY, Oct 2026); moomoo USD MMF (min $5) for idle USD;
  HL spot/perp carry (spot leg HYPE or Unit uBTC/uETH + short perp, ~5-6 %/yr on capital under standard margin; risks:
  negative funding, ADL of the short leg, Unit custody). A spot leg needs new ops code and a human decision first.
  Human decision 2026-12-17: spot leg not built, kept as a future idea (see [carry](carry.md)).
- **#8 Referral code**: set on the trading account (unverified whether it can be set after the account has traded).
- **HYPE staking** for fee discounts (-5 % above 10 HYPE): only worth it at much larger volume.
- Human decision 2026-12-17 on #8 and staking: kept as future ideas only. Steady profit comes first, and at the current
  volume either discount is worth cents a month. Revisit when monthly fees exceed about $100 (e.g. a live quoting bot).
- **External dead-man check**: a ping from the ops service to an outside monitor (e.g. a healthcheck service) that
  alerts when pings stop; needs an account the human creates.

## Equity (2026-12-17)
The equity runtime now has the same lifecycle (CUSUM on alpha vs 50 % of the gate, halve -> retire, hibernation, weekly
re-validation) plus the independent reviewer and sequential paper e-values: see [cross-domain adoptions](cross_domain_adoptions.md).
The HL gate also checks market alpha vs BTC since 2026-12-17.
