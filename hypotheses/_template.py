r"""<One paragraph: the event, the move you expect after it, and WHO IS ON THE OTHER SIDE (why the edge exists).>

Start from the counterparty, not from a pattern (wiki/methods/counterparty_map.md): who loses, why, why nobody
arbitrages it away, what harvesting it costs, and when you would stop. Write MECHANISM below BEFORE exploring;
a confirmation is refused without it.

Copy this file to hypotheses/<name>.py (NAME = file name), then:
  .venv\Scripts\botterter.exe screen hypotheses/<name>.py            explore: years of Binance 1m data minus the
                                                                    newest year; repeatable, every run is logged
  .venv\Scripts\botterter.exe screen hypotheses/<name>.py --confirm  ONCE per file version, on the hidden newest year;
                                                                    tests only CONFIRM below; e-LOND decides
Rules: decide CONFIRM from the exploration, before confirming. Never edit a hypothesis after its confirmation to
"try again" without a new mechanism: every attempt raises the bar for every later confirmation.
"""
import numpy as np
import pandas as pd

NAME = "_template"
FAMILY = "other"            # funding_oi | wallet | listing_event | lead_lag | other
HORIZONS = [15, 60, 240]    # minutes after entry to measure (1..10080 = 7 days, at most 6). Horizons > 1 day
                            # are charged funding (coin's Binance rate minus BTC's, the hedge leg) and batched by
                            # ceil(h / 1 day)-day blocks
REFRACTORY_MINUTES = 120    # one event per coin and direction within this window
WARMUP_DAYS = 2             # history events() needs before it can fire
CONFIRM = None              # REQUIRED before the first explore (since 2026-12-09): the ONE test you would confirm,
                            # e.g. {"horizon": 60, "side": "fade"}  (side: follow = trade `direction`, fade = opposite)
# REGIME = {"since": "2025-01-01", "cause": "...", "earlier_years": "...", "post_hoc": "..."}  # only for a dated
#          structural change: then only the years since `since` must be positive in the confirmation queue
ENTRY = "next_bar"          # "next_bar": enter at the close of the bar after the decision (1 minute later).
                            # "hourly": at the close of the first HH:11 bar >= 15 min after the decision, the way the
                            # hourly signal worker would act (use it for announcement events and anything that the
                            # hourly runtime must trade; the forward ledger records such events at that time too)
MECHANISM = {               # REQUIRED before the first explore (the five questions; one or two sentences each)
    "counterparty": "<who is on the other side>",
    "why_they_lose": "<the constraint, mistake or forced flow that makes them pay>",
    "why_not_arbitraged": "<friction, capital, capacity, risk or attention that keeps it alive>",
    "cost_budget_bps": "<round-trip cost + funding over the horizon, and the gross edge needed to clear it>",
    "kill_rule": "<what forward evidence or market change would retire it>",
}
UNIVERSE = "hl"             # "hl": the ~95 coins we can trade on Hyperliquid (default). "all": also every other
                            # Binance USDT perpetual incl. delisted ones (klines only: oi/premium/funding are NaN;
                            # costs = the worst HL tier) - for rare events such as announcements. Slower (~5x).


def events(bars: pd.DataFrame) -> pd.DataFrame:
    """bars: ONE coin's Binance 1m bars on a complete minute grid. Index = bar open time (UTC). Columns:
    open high low close volume quote_volume trades taker_buy_quote_volume  (the bar)
    oi oi_usd taker_buy_sell_ratio top_ls_positions                         (5m metrics, forward-filled)
    premium                                                                 (1m premium index close)
    funding_rate_h                                                          (last settled funding rate, per hour)
    listed_days                                                             (days since the Binance USD-M listing)
    ann_kind ann_source ann_effective_ms   (exchange announcement naming this coin, on the minute it was published;
                                            None / NaN on other bars. Kinds: data/announcements.py KINDS, e.g.
                                            upbit_krw_listing, binance_spot_listing, binance_futures_launch,
                                            upbit_caution, binance_delist; several in one minute are joined by ",")
    btc_close                                                               (BTC close, same minute)

    Decide at the CLOSE of bar t using rows <= t only: rolling windows and shift(+n) are fine; shift(-n), centred
    windows and full-sample statistics are look-ahead (the engine checks by truncating the data and refuses).
    Return a DataFrame indexed by decision bars (a subset of bars.index) with column `direction` (+1 / -1).
    Entry is the next bar's close; markouts are hedged with BTC and charged Hyperliquid taker costs."""
    ret = bars["close"] / bars["close"].shift(15) - 1
    hit = ret.abs() > 0.05
    return pd.DataFrame({"direction": np.sign(ret[hit])}, index=bars.index[hit])
