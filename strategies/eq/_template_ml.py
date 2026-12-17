"""<Strategy name>: ML combination of the feature library (equity/ml.py). <One paragraph: which families of features
and why this execution point / horizon; what the factor sweep (reports/eq_factors.md) showed; what would kill it.>

Human decision 2026-12-15: ML combination strategies need no single MECHANISM; the gate judges each file version
once (one trial; the newest 365 days are the holdout). Every edit is a new version and raises the bar: pick the
settings before the first recorded run, never tune them on gate results.
  .venv\\Scripts\\botterter.exe eq backtest strategies/eq/<name>.py --dry-run   development window only
  .venv\\Scripts\\botterter.exe eq backtest strategies/eq/<name>.py             the one recorded run (slow: minutes)
Capital is ~USD 620 and the first live stage trades pilot_fraction (0.5) of it, in whole shares: with 2 + 2 names a
name gets ~USD 77, and AFFORDABLE keeps only stocks with a share price below that (~60 of 250 today; 5 + 5 names
leaves ~15). Choose few names; raising capital_jpy is the human's decision.
"""
from botterter.equity.ml import MLStrategy


class EqMlTemplate(MLStrategy):
    NAME = "eq_ml_template"
    EXECUTION = "close"          # close | post | pre | open (equity/sessions.py)
    EXIT = None                  # session holding (e.g. "open" with close = overnight only); then HORIZON = 1
    HORIZON = 5                  # label horizon = rebalance period (trading days)
    FEATURES = None              # None = every feature valid at EXECUTION; or a list from equity/features.py
    N_LONG = 2
    N_SHORT = 2
    AFFORDABLE = True            # universe = stocks whose whole share fits a name's slice (md.affordable)
    MIN_SHARES = 1
