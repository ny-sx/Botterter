"""What the AI trader is shown: bars, levels, indicators, the other markets, releases and how near gold is to the usual
entry forms. Only collected files (fx_quotes, fx_bars, the exported calendar) are read, and only what was there by then."""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from ...data.query import duck
from ..indicators import atr, parabolic_sar, rsi
from ..servertime import offset_s, server_to_utc_ms, utc_to_server_ms
from .clock import DAY_MS, JST, MIN_MS
from .paper import Quotes, charged_half
from .vault import refuse_inside_research

TFS = {"M5": (5, 36), "M15": (15, 48), "H1": (60, 48), "H4": (240, 42), "D1": (1440, 25)}     # minutes, bars shown
JA = {"M5": "5 分足", "M15": "15 分足", "H1": "1 時間足", "H4": "4 時間足", "D1": "日足"}


def _files(data_dir: Path, dataset: str, exchange: str, from_ms: int, to_ms: int) -> list[str]:
    base = data_dir / dataset / f"exchange={exchange}"
    days = pd.date_range(pd.Timestamp(from_ms, unit="ms").normalize(), pd.Timestamp(to_ms, unit="ms").normalize(), freq="D")
    return [p.as_posix() for d in days for p in sorted((base / f"date={d:%Y-%m-%d}").glob("*.parquet"))]


def _read(files: list[str], cols: str, where: str, keys: str) -> pd.DataFrame:
    """One row for each `keys`, the one of the newest file (data/compact.py's rule). In the weeks when the lake's clock
    is an hour off the server's, the collector writes the forming bar as a closed one and corrects it with later files."""
    if not files:
        return pd.DataFrame(columns=cols.split(", "))
    con = duck()
    try:
        return con.execute(f"select {cols} from (select *, row_number() over (partition by {keys} order by filename desc) as _rn from "
                           f"read_parquet({files!r}, union_by_name=true, filename=true) where {where}) where _rn = 1 order by ts").df()
    finally:
        con.close()


def _own_clock(ts: np.ndarray, stored: str, real: str) -> np.ndarray:
    """The lake was written with config/fx.yaml server_time; XM's server follows the EU. Different only in the weeks when
    one of the two is on summer time."""
    if stored == real or not len(ts):
        return ts
    return server_to_utc_ms(utc_to_server_ms(ts, stored), real)


class Lake:
    def __init__(self, data_dir: Path, c: dict, stored_clock: str):
        refuse_inside_research()
        self.dir, self.c, self.stored = data_dir, c, stored_clock

    def quotes(self, symbols: list[str], from_ms: int, to_ms: int) -> pd.DataFrame:
        d = self.c["data"]
        q = _read(_files(self.dir, "fx_quotes", d["exchange"], from_ms - DAY_MS, to_ms), "ts, symbol, bid, ask",
                  f"symbol in ({', '.join(repr(s) for s in symbols)}) and ts >= {from_ms - 7_200_000}", "symbol, ts")
        q["ts"] = _own_clock(q["ts"].to_numpy(dtype="int64"), self.stored, d["server_time"])
        return q[(q.ts >= from_ms) & (q.ts <= to_ms)].drop_duplicates(["symbol", "ts"], keep="last").reset_index(drop=True)

    def gold(self, from_ms: int, to_ms: int) -> Quotes:
        q = self.quotes([self.c["data"]["symbol"]], from_ms, to_ms)
        b, a = q.bid.to_numpy(float), q.ask.to_numpy(float)
        return Quotes(q.ts.to_numpy("int64"), (a + b) / 2, charged_half(b, a, self.c["costs"]))

    def hours(self, symbol: str, from_ms: int, to_ms: int) -> pd.DataFrame:
        """Closed hourly bars. MT5 draws them from the bid: the caller moves them to the middle."""
        d = self.c["data"]
        b = _read(_files(self.dir, "fx_bars", d["exchange"], from_ms - DAY_MS, to_ms), "ts, open, high, low, close",
                  f"symbol = '{symbol}' and tf = 'H1' and ts >= {from_ms - 7_200_000}", "ts")
        b["ts"] = _own_clock(b["ts"].to_numpy(dtype="int64"), self.stored, d["server_time"])
        return b[(b.ts >= from_ms) & (b.ts + 3_600_000 <= to_ms)].drop_duplicates("ts", keep="last").reset_index(drop=True)


def group(ts: np.ndarray, minutes: int, rule: str) -> np.ndarray:
    """The start of each row's bar; four-hour and daily bars begin on the server's clock."""
    ms = minutes * MIN_MS
    if minutes <= 60:
        return ts // ms * ms
    return server_to_utc_ms(utc_to_server_ms(ts, rule) // ms * ms, rule)


def bars(ts: np.ndarray, o: np.ndarray, h: np.ndarray, lo: np.ndarray, cl: np.ndarray, minutes: int, rule: str) -> pd.DataFrame:
    d = pd.DataFrame({"k": group(ts, minutes, rule), "open": o, "high": h, "low": lo, "close": cl})
    return d.groupby("k", sort=True).agg(open=("open", "first"), high=("high", "max"), low=("low", "min"),
                                         close=("close", "last")).rename_axis("ts").reset_index()


def with_lines(b: pd.DataFrame) -> pd.DataFrame:
    b = b.copy()
    b["ma20"], b["ma75"] = b.close.rolling(20).mean(), b.close.rolling(75).mean()
    b["rsi"], b["atr"] = rsi(b.close, 14), atr(b.high, b.low, b.close, 14)
    return b


class View:
    """Gold as it looked at `now`: every timeframe with its unfinished last bar."""

    def __init__(self, lake: Lake, now_ms: int):
        c = lake.c
        rule = c["data"]["server_time"]
        self.c, self.now = c, now_ms
        q = lake.gold(now_ms - 11 * DAY_MS, now_ms)
        if not len(q.ts):
            raise LookupError("no gold quote in the lake")
        self.last_ts, self.price = int(q.ts[-1]), float(q.mid[-1])
        h1 = lake.hours(c["data"]["symbol"], now_ms - 190 * DAY_MS, now_ms)
        shift = float(np.median(q.half)) / c["costs"]["spread_of_recorded"]          # bid -> middle on the Standard account
        h1[["open", "high", "low", "close"]] += shift
        new = q.ts >= (int(h1.ts.iloc[-1]) + 3_600_000 if len(h1) else 0)
        t = np.concatenate([h1.ts.to_numpy("int64"), q.ts[new]])
        parts = [np.concatenate([h1[k].to_numpy(float), q.mid[new]]) for k in ("open", "high", "low", "close")]
        self.tf = {}
        for name, (mins, _) in TFS.items():
            self.tf[name] = with_lines(bars(q.ts, q.mid, q.mid, q.mid, q.mid, mins, rule) if mins < 60 else bars(t, *parts, mins, rule))
        done = self.tf["H1"].iloc[:-1]
        self.atr_h1 = float(done.atr.iloc[-1])
        self.h1_age_min = (now_ms - int(h1.ts.iloc[-1]) - 3_600_000) / MIN_MS if len(h1) else np.inf
        self.others = lake.quotes(c["data"]["others"], now_ms - 6 * DAY_MS, now_ms)

    def stale(self) -> str | None:
        age = (self.now - self.last_ts) / MIN_MS
        if age > self.c["data"]["stale_min"]:
            return f"the newest quote is {age:.0f} min old"
        if len(self.tf["H1"]) < 200 or not np.isfinite(self.atr_h1):
            return "too few hourly bars"
        return None

    # ---- text
    def text(self) -> str:
        return "\n\n".join([self._head(), self._levels(), self._forms(), self._others(), *(self._table(k) for k in TFS)])

    def _head(self) -> str:
        t = datetime.fromtimestamp(self.now / 1000, JST)
        return (f"今: {t:%Y-%m-%d}（{'月火水木金土日'[t.weekday()]}）{t:%H:%M} 日本時間\n"
                f"GOLD の値段（買値と売値の真ん中）: {self.price:.2f} ドル（{(self.now - self.last_ts) / MIN_MS:.0f} 分前の値）\n"
                f"1 時間足の ATR(14): {self.atr_h1:.2f} ドル")

    def _levels(self) -> str:
        d = self.tf["D1"]
        day, prev = d.iloc[-1], d.iloc[-2]
        wk = pd.to_datetime(utc_to_server_ms(d.ts.to_numpy("int64"), self.c["data"]["server_time"]), unit="ms").to_period("W-SUN")
        this, last = d[wk == wk[-1]], d[wk == wk[-1] - 1]
        rng = (d.high - d.low).iloc[-21:-1].mean()
        near = round(self.price / 50) * 50
        rows = [("今日", day.high, day.low), ("前日", prev.high, prev.low), ("今週", this.high.max(), this.low.min())]
        rows += [("先週", last.high.max(), last.low.min())] if len(last) else []
        rows += [("20 日", d.high.iloc[-21:-1].max(), d.low.iloc[-21:-1].min())]
        return "\n".join(["## 節目", *(f"- {n}: 高値 {h:.2f}、安値 {lo:.2f}" for n, h, lo in rows),
                          f"- 前日の終値 {prev.close:.2f}、今日の始値 {day.open:.2f}、近い 50 ドル刻みの値 {near}",
                          f"- 1 日の値幅: 20 日平均 {rng:.2f}、今日はここまで {day.high - day.low:.2f}"])

    def _forms(self) -> str:
        """Where gold stands against the entry forms named in the instructions; no form is called good or bad."""
        m5, m15, h1, d1 = (self.tf[k] for k in ("M5", "M15", "H1", "D1"))
        z = lambda s, n: float((s.iloc[-1] - s.iloc[-n:].mean()) / s.iloc[-n:].std(ddof=0)) if len(s) >= n else np.nan
        way = parabolic_sar(m15.high, m15.low)[1].to_numpy()
        flips = np.nonzero(np.diff(way[1:]) != 0)[0] + 2
        hour = h1.close.diff()
        er = abs(h1.close.iloc[-1] - h1.close.iloc[-47]) / h1.close.diff().abs().iloc[-46:].sum()
        rows = [("5 分足の終値の、20 本平均からのずれ（標準偏差の何倍か）", z(m5.close, 20)), ("15 分足の、同じもの", z(m15.close, 20)),
                ("1 時間足の、同じもの", z(h1.close, 20)), ("15 分足の、約 1 週間（460 本）の平均からのずれ", z(m15.close, 460)),
                ("日足の、20 日平均からのずれ", z(d1.close, 20)), ("直近 1 時間の動き ÷ ふだんの 1 時間の動きの標準偏差（5 日）", float((self.price - m5.close.iloc[-13]) / hour.iloc[-116:].std())),
                ("5 分足の値動きの大きさ（ATR）÷ この 1 日の平均", float(m5.atr.iloc[-1] / m5.atr.iloc[-288:].mean())), ("2 日間の動きのまっすぐさ（0 から 1）", float(er))]
        out = ["## 入り方の例に対する今の位置", *(f"- {n}: {v:.2f}" for n, v in rows if np.isfinite(v))]
        out.append(f"- 15 分足のパラボリック SAR: {'上' if way[-1] > 0 else '下'}向き"
                   + (f"、{len(m15) - 1 - flips[-1]} 本前に反転" if len(flips) else ""))
        return "\n".join(out)

    def _others(self) -> str:
        out = ["## ほかの市場（今の値と、その時からの変化 %）", "市場,今,1時間,4時間,24時間,5日"]
        for s in self.c["data"]["others"]:
            q = self.others[self.others.symbol == s]
            if q.empty or self.now - q.ts.iloc[-1] > 3 * 3_600_000:
                out.append(f"{s},休場か更新なし,,,,")
                continue
            mid, ts = ((q.bid + q.ask) / 2).to_numpy(), q.ts.to_numpy("int64")
            ch = []
            for h in (1, 4, 24, 120):
                j = int(np.searchsorted(ts, self.now - h * 3_600_000, side="right")) - 1
                ch.append(f"{(mid[-1] / mid[j] - 1) * 100:+.2f}" if j >= 0 else "")
            out.append(f"{s},{mid[-1]:.5g},{','.join(ch)}")
        return "\n".join(out)

    def _table(self, name: str) -> str:
        b, fmt = self.tf[name].iloc[-TFS[name][1]:], "%m-%d" if name == "D1" else "%m-%d %H:%M"
        num = lambda v, k=2: "" if not np.isfinite(v) else f"{v:.{k}f}"
        rows = [",".join([(datetime.fromtimestamp(r.ts / 1000, JST)).strftime(fmt), *(num(v) for v in (r.open, r.high, r.low, r.close, r.ma20, r.ma75)),
                          num(r.rsi, 0)]) for r in b.itertuples()]
        return "\n".join([f"## {JA[name]}（古い順。最後の行は作りかけ）", "始まり,始値,高値,安値,終値,MA20,MA75,RSI", *rows])


def releases_text(cal: pd.DataFrame | None, now_ms: int) -> str:
    """The last day's and the next 36 hours' releases, with results where they are out."""
    head = "## 経済指標（日本時間。重要度 2 = 中、3 = 高。結果の数字は取れないので空のまま）"
    if cal is None or cal.empty:
        return head + "\n予定表を読めませんでした。"
    lo, hi = now_ms - DAY_MS, now_ms + int(1.5 * DAY_MS)
    q = cal[(cal.time_mode == 0) & (cal.ts >= lo) & (cal.ts <= hi) & (((cal.currency == "USD") & (cal.importance >= 2)) | (cal.importance >= 3))]
    v = lambda x: "" if not np.isfinite(x) else f"{x:g}"
    rows = [f"{datetime.fromtimestamp(r.ts / 1000, JST):%m-%d %H:%M},{r.currency},{r.importance},{str(r.name).replace(',', ' ')},{v(r.actual) if r.ts <= now_ms else ''},{v(r.forecast)},{v(r.prev)}"
            for r in q.sort_values("ts").itertuples(index=False)]
    return "\n".join([head, "時刻,通貨,重要度,名前,結果,予想,前回", *(rows[:60] or ["（なし）"])])
