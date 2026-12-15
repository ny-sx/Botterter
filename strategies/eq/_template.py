"""<Strategy name>: <one paragraph: the hypothesis, its confirmation (hypotheses/eq/<name>.py, e value), who pays>.

Equity strategy template (moomoo domain). Copy to strategies/eq/<name>.py and validate with
  .venv\\Scripts\\botterter.exe eq backtest strategies/eq/<name>.py --dry-run   development window only (debugging)
  .venv\\Scripts\\botterter.exe eq backtest strategies/eq/<name>.py             the one recorded run
The equity gate (src/botterter/equity/gate.py) judges ALPHA = return - beta x SPY (a long-only book earns the
market for free), walk-forward over ~12 years, costs x2, 4 of 6 windows positive, deflated Sharpe with all earlier
equity trials of the FAMILY, causality, and the newest 365 days as holdout. Short weights are allowed
(config/moomoo_risk_limits.yaml allow_short: true since 2026-12-15) and pay borrow. Weights are fractions of the bot's capital (gross <= 1, no
leverage); with ~USD 620 of capital, keep the number of names small enough that each position is worth trading.
"""
import pandas as pd

from botterter.strategy import Strategy


class EqTemplate(Strategy):
    NAME = "eq_template"
    FAMILY = "eq_cross_section"     # eq_cross_section | eq_event | eq_timing | eq_pairs | eq_other
    TIMEFRAME = "1d"
    PARAM_GRID = {"lookback": [5]}  # every combination is a trial: keep it tiny
    LOOKBACK_BARS = 60

    def weights(self, md) -> pd.DataFrame:
        """md: EqMarketData. Row t uses rows <= t only; the engine trades it at the close of t+1."""
        ret = md.close / md.close.shift(self.params["lookback"]) - 1
        liquid = md.dollar_volume_median(20) > 1e8
        rank = (-ret).where(liquid).rank(axis=1, ascending=False)
        pick = rank <= 5                                        # the 5 biggest losers
        hold = pick.astype(float).div(pick.sum(axis=1).replace(0, float("nan")), axis=0).fillna(0.0)
        hold.loc[md.index.day_of_week != 4] = float("nan")       # rebalance on Fridays, hold in between
        return hold.ffill().fillna(0.0)
