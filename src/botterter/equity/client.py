"""Thin wrapper over moomoo's OpenQuoteContext (QUOTES ONLY: stage 1 has no order path).

The moomoo SDK (`pip install moomoo-api`) is imported lazily, so the rest of botterter runs without it. Every call
returns plain pandas / Python objects and raises MoomooError when moomoo answers with an error. Tests replace this
class with a fake that has the same methods.

Rate limits (moomoo docs): history K-lines and snapshots about 60 requests per 30 s; snapshots take <= 400 codes.
"""
from __future__ import annotations

import logging
import socket
import time

import pandas as pd

from .markets import KTYPES

log = logging.getLogger(__name__)

SNAPSHOT_CHUNK = 400
MIN_INTERVAL_S = 0.6        # <= 50 requests per 30 s, under moomoo's 60


class MoomooError(RuntimeError):
    pass


def _sdk():
    try:
        import moomoo
    except ImportError as e:  # pragma: no cover - depends on the environment
        raise MoomooError("moomoo SDK not installed: .venv\\Scripts\\python.exe -m pip install moomoo-api") from e
    return moomoo


class MoomooQuote:
    def __init__(self, host: str = "127.0.0.1", port: int = 11111):
        m = _sdk()
        self._m = m
        self._last = 0.0
        # the SDK retries a refused connection forever: check that OpenD listens before handing over to it
        try:
            socket.create_connection((host, int(port)), timeout=3).close()
        except OSError as e:
            raise MoomooError(f"OpenD is not listening at {host}:{port} ({e}); start OpenD and log in") from e
        try:
            self._ctx = m.OpenQuoteContext(host=host, port=int(port))
        except Exception as e:  # pragma: no cover - needs OpenD
            raise MoomooError(f"cannot reach OpenD at {host}:{port} ({e}); is OpenD running and logged in?") from e

    # --- plumbing
    def _wait(self) -> None:
        dt = time.monotonic() - self._last
        if dt < MIN_INTERVAL_S:
            time.sleep(MIN_INTERVAL_S - dt)
        self._last = time.monotonic()

    def _ok(self, ret, data, what: str):
        if ret != self._m.RET_OK:
            raise MoomooError(f"{what}: {data}")
        return data

    def close(self) -> None:
        try:
            self._ctx.close()
        except Exception:  # pragma: no cover
            pass

    # --- queries
    def global_state(self) -> dict:
        ret, data = self._ctx.get_global_state()
        return dict(self._ok(ret, data, "get_global_state"))

    def quota(self) -> tuple[int, int]:
        """(used, remaining) distinct-symbol history K-line quota of the rolling 30 days."""
        ret, data = self._ctx.get_history_kl_quota(get_detail=False)
        used, remain, _ = self._ok(ret, data, "get_history_kl_quota")
        return int(used), int(remain)

    def basicinfo(self, market: str, stock_type: str = "STOCK") -> pd.DataFrame:
        self._wait()
        ret, data = self._ctx.get_stock_basicinfo(getattr(self._m.Market, market),
                                                  getattr(self._m.SecurityType, stock_type))
        return self._ok(ret, data, f"get_stock_basicinfo {market} {stock_type}")

    def snapshots(self, codes: list[str]) -> pd.DataFrame:
        out = []
        for i in range(0, len(codes), SNAPSHOT_CHUNK):
            self._wait()
            ret, data = self._ctx.get_market_snapshot(codes[i:i + SNAPSHOT_CHUNK])
            out.append(self._ok(ret, data, "get_market_snapshot"))
        return pd.concat(out, ignore_index=True) if out else pd.DataFrame()

    def trading_days(self, market: str, start: str, end: str) -> list[dict]:
        self._wait()
        ret, data = self._ctx.request_trading_days(market=getattr(self._m.TradeDateMarket, market), start=start, end=end)
        return list(self._ok(ret, data, f"request_trading_days {market}"))

    def rehab(self, code: str) -> pd.DataFrame:
        """Corporate-action events of `code` (ex-date, split ratio, cash dividend, per-event adjustment factors)."""
        self._wait()
        ret, data = self._ctx.get_rehab(code)
        return self._ok(ret, data, f"get_rehab {code}")

    def history(self, code: str, ktype: str, start: str, end: str, adjusted: bool = False) -> pd.DataFrame:
        """All bars of `code` between local dates start..end (inclusive), paged. adjusted=True = backward-adjusted
        (HFQ: past prices fixed, later prices scaled), else unadjusted. Regular session only, except *_ext bar types:
        every session (moomoo session ALL: overnight, pre, regular, post)."""
        from .markets import is_extended

        kt = getattr(self._m.KLType, KTYPES[ktype][0])
        au = self._m.AuType.HFQ if adjusted else self._m.AuType.NONE
        ext = {"extended_time": True, "session": self._m.Session.ALL} if is_extended(ktype) else {"extended_time": False}
        pages, key = [], None
        while True:
            self._wait()
            ret, data, key = self._ctx.request_history_kline(code, start=start, end=end, ktype=kt, autype=au,
                                                             max_count=1000, page_req_key=key, **ext)
            pages.append(self._ok(ret, data, f"request_history_kline {code} {ktype}"))
            if key is None:
                break
        df = pd.concat(pages, ignore_index=True) if pages else pd.DataFrame()
        return df
