"""<Strategy name>: ML combination of the feature library (equity/ml.py). <One paragraph: which families of features
and why this execution point / horizon; what the factor sweep (reports/eq_factors.md) showed; what would kill it.>

Human decision 2026-12-15: ML combination strategies need no single MECHANISM; the gate judges each file version
once (one trial; the newest 365 days are the holdout). Every edit is a new version and raises the bar: pick the
settings before the first recorded run, never tune them on gate results.
  .venv\\Scripts\\botterter.exe eq backtest strategies/eq/<name>.py --dry-run   development window only
  .venv\\Scripts\\botterter.exe eq backtest strategies/eq/<name>.py             the one recorded run (slow: minutes)
Capital is ~USD 620: N_LONG + N_SHORT names must stay above the USD 20 minimum position (10 names x USD 31).
"""
from botterter.equity.ml import MLStrategy


class EqMlTemplate(MLStrategy):
    NAME = "eq_ml_template"
    EXECUTION = "close"          # close | post | pre | open (equity/sessions.py)
    EXIT = None                  # session holding (e.g. "open" with close = overnight only); then HORIZON = 1
    HORIZON = 5                  # label horizon = rebalance period (trading days)
    FEATURES = None              # None = every feature valid at EXECUTION; or a list from equity/features.py
    N_LONG = 5
    N_SHORT = 5
