"""eq_vol_managed_etf: volatility-managed sector exposure (Moreira-Muir 2017), traded as its active overlay.

hypothesis: eq_vol_managed_etf gate-direct (unconfirmed). Human decision 2026-12-18 (wiki/research_log.md, option (b)
of run eq-20261218-010108): ONE eq_timing strategy on ETFs (SPYM and / or sector SPDRs), volatility-managed, gated
once without a screen.

Mechanism (who pays): volatility clusters (today's realised volatility predicts the next weeks' volatility well), but
expected returns do not rise with it in the short run (Moreira & Muir 2017, "Volatility-Managed Portfolios"; Harvey
et al. 2018 on volatility targeting). Holders of constant exposure carry more risk per unit of expected return in
high-volatility weeks. The counterparty is the constant-weight holder (index and sector funds, balanced mandates,
buy-and-hold retail) that does not cut exposure when risk rises, and the forced sellers whose de-risking comes late,
after the drawdown, rather than at the volatility signal.

Form: the managed long book holds each of 8 sector SPDRs at (1/8) x w_i with w_i = min(1, target_i / sigma_i) (no
leverage). Its alpha vs SPY equals the alpha of the equal-weight sector book plus the alpha of the overlay
(1/8) x (w_i - 1) x sector_i. The equal-weight part is a static composition bet against SPY that has nothing to do
with volatility, so this file trades ONLY the overlay: flat in a sector while it is calm, short that sector by the
amount the managed book would cut while its realised volatility is above its own long-run level. The gate's alpha of
the overlay is the volatility-management alpha itself. In the live account the overlay is the de-risking a holder of
the sectors would do; on its own it is a set of short sector positions held only in that sector's high-volatility
weeks (beta < 0, raw return likely negative: alpha is the test).

Why this form (decided before the recorded run, after --dry-run debugging only):
- v1 of this file (unrecorded, dry-run only) traded the same overlay on SPY alone with a fixed 16 % target. A
  structural count (positions only, no returns) gave 13 de-risking episodes in the out-of-sample span 2016-08..2025-12:
  the gate's min_trades_oos (30, one trade = one uninterrupted same-sign position) could never pass. A long-only
  managed book is worse (always invested = one trade since 2015). Sector volatility episodes are partly independent
  (energy 2015-16 and 2020, financials 2023, technology 2022), so the sector version has genuinely more decisions.
  The v1 dry-run also showed the development window (2015-01..2016-05, training data only): alpha Sharpe -0.86 on
  3 trades. Recorded here so a reader knows what was seen.
- v1's causality check failed on a data artefact, not on look-ahead: 70 % of 2015 daily bars (SPY: 195 days) have
  turnover 0 in eq_klines, so the gate marks them untradable and zeroes them in the full run but not in the truncated
  re-run. This file applies md.tradable() itself (the gate's own threshold) so both runs agree.

Parameters (chosen from the mechanism, one PARAM_GRID point):
- instruments: the 8 sector SPDRs with history since 2015: XLE, XLF, XLI, XLK, XLP, XLU, XLV, XLY (XLB / XLRE are
  not in the data; XLC starts 2018-06 and is left out to keep the book fixed).
- sigma_i: annualised std of the ETF's daily close-to-close returns; the managed weight is the mean of
  min(1, target_i / sigma_L) over L = 10, 21 and 63 trading days (Moreira-Muir use one month; the average of a short,
  the standard and a quarter window avoids picking one).
- target_i = the ETF's own long-run volatility: the trailing 756-day (3-year, at least 252 days) std of daily returns,
  annualised. Moreira-Muir scale each managed portfolio to its own unconditional volatility; a common fixed target
  would keep XLE short and XLP flat for ever.
- scaling by 1 / sigma (volatility targeting), not 1 / sigma^2 (their variance form): less extreme weights.
- no-trade band 0.10 on the per-sector managed weight (1/8 of it in the book): a sector's overlay changes only when
  the new value differs by >= 0.10 and is closed when the managed weight is above 0.95 (commission 0.132 %/side
  makes small daily resizing a pure cost).
EXECUTION close (decided at the close of t, traded at the close of t+1): the volatility signal persists for weeks.
Live sizing: at the full allotment (~USD 6,400) one sector's full cut is ~USD 800; at the pilot size half of it. Sector
SPDRs cost USD 40-250 a share, so small cuts round to zero shares live; the backtest is optimistic there.
"""
import numpy as np
import pandas as pd

from botterter.strategy import Strategy


class EqVolManagedEtf(Strategy):
    NAME = "eq_vol_managed_etf"
    FAMILY = "eq_timing"
    TIMEFRAME = "1d"
    EXECUTION = "close"
    EXIT = None
    PARAM_GRID = {"target_window": [756]}
    LOOKBACK_BARS = 800

    SYMBOLS = ("US.XLE", "US.XLF", "US.XLI", "US.XLK", "US.XLP", "US.XLU", "US.XLV", "US.XLY")
    LOOKBACKS = (10, 21, 63)
    BAND = 0.10
    CLOSE_ABOVE = 0.95
    MIN_DOLLAR_VOLUME = 2e7          # = gate.min_day_dollar_volume (config/moomoo.yaml)

    def _managed(self, r: pd.Series) -> np.ndarray:
        n_t = int(self.params["target_window"])
        target = r.rolling(n_t, min_periods=252).std() * np.sqrt(252.0)
        parts = []
        for n in self.LOOKBACKS:
            sig = r.rolling(n, min_periods=n).std() * np.sqrt(252.0)
            parts.append((target / sig).clip(upper=1.0))
        return pd.concat(parts, axis=1).mean(axis=1, skipna=False).to_numpy()

    def weights(self, md) -> pd.DataFrame:
        """Row t uses each ETF's closes up to t only (trailing rolling windows, a forward-only state loop)."""
        out = pd.DataFrame(0.0, index=md.index, columns=md.symbols)
        syms = [s for s in self.SYMBOLS if s in md.symbols]
        if not syms:
            return out
        trad = md.tradable(self.MIN_DOLLAR_VOLUME)
        slot = 1.0 / len(self.SYMBOLS)
        for s in syms:
            vm = self._managed(md.close[s].pct_change(fill_method=None))
            ok = trad[s].to_numpy()
            held = np.zeros(len(vm))
            cur = 1.0                                   # managed weight held (1 = no overlay)
            for i, x in enumerate(vm):
                if np.isnan(x) or not ok[i] or x > self.CLOSE_ABOVE:
                    cur = 1.0
                elif abs(x - cur) >= self.BAND:
                    cur = float(x)
                held[i] = cur
            out[s] = (held - 1.0) * slot
        return out
