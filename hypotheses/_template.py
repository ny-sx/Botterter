r"""<One paragraph: the event, the move you expect after it, and WHO IS ON THE OTHER SIDE (why the edge exists).>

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
HORIZONS = [15, 60, 240]    # minutes after entry to measure (1..1440, at most 6)
REFRACTORY_MINUTES = 120    # one event per coin and direction within this window
WARMUP_DAYS = 2             # history events() needs before it can fire
CONFIRM = None              # e.g. {"horizon": 60, "side": "fade"}  (side: follow = trade `direction`, fade = opposite)


def events(bars: pd.DataFrame) -> pd.DataFrame:
    """bars: ONE coin's Binance 1m bars on a complete minute grid. Index = bar open time (UTC). Columns:
    open high low close volume quote_volume trades taker_buy_quote_volume  (the bar)
    oi oi_usd taker_buy_sell_ratio top_ls_positions                         (5m metrics, forward-filled)
    premium                                                                 (1m premium index close)
    funding_rate_h                                                          (last settled funding rate, per hour)
    listed_days                                                             (days since the Binance USD-M listing)
    btc_close                                                               (BTC close, same minute)

    Decide at the CLOSE of bar t using rows <= t only: rolling windows and shift(+n) are fine; shift(-n), centred
    windows and full-sample statistics are look-ahead (the engine checks by truncating the data and refuses).
    Return a DataFrame indexed by decision bars (a subset of bars.index) with column `direction` (+1 / -1).
    Entry is the next bar's close; markouts are hedged with BTC and charged Hyperliquid taker costs."""
    ret = bars["close"] / bars["close"].shift(15) - 1
    hit = ret.abs() > 0.05
    return pd.DataFrame({"direction": np.sign(ret[hit])}, index=bars.index[hit])
