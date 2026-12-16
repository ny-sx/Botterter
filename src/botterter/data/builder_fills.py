"""Hyperliquid builder-code fills (survey proposal #4, human decision 2026-12-16).

Every fill routed through a builder (front-end apps, wallets, bots that attach a builder code) is published daily:
  https://stats-data.hyperliquid.xyz/Mainnet/builder_fills/{builder_address}/{YYYYMMDD}.csv.lz4
(docs: trading/builder-codes; the address must be lowercase; public HTTPS as far as the docs say - unverified).
Front-end flow is retail flow tagged by app, and the files reach back to ~2024-10, so a hypothesis on it can be
screened on history instead of waiting out the 45-day holdout (cf. Robinhood herding, Barber et al. 2022).

Builder addresses are NOT listed anywhere by Hyperliquid: a human adds them to `builder_fills.builders`
({label: address}) in config/settings.yaml after checking them (e.g. on a block explorer). Nothing is guessed here.
`botterter builder-fills --probe <address>` downloads one recent day and writes the columns it found to
state/builder_fills_probe.md before any ingestion is relied on.

Files are untrusted data: parsed only as CSV text, never executed. Stored as
data/builder_fills/builder=<label>/<YYYY-MM-DD>.parquet with columns of the file plus `ts` (ms; from the `time`
column when present, else the day) and `builder`. View `builder_fills` (data/query.py), cut like the bulk data.
"""
from __future__ import annotations

import io
import time
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd

URL = "https://stats-data.hyperliquid.xyz/Mainnet/builder_fills/{addr}/{day}.csv.lz4"
DAY = 86_400_000
UA = "Mozilla/5.0 (compatible; research-client)"


def url(address: str, day: str) -> str:
    a = address.strip().lower()
    if not (a.startswith("0x") and len(a) == 42 and all(c in "0123456789abcdef" for c in a[2:])):
        raise ValueError(f"not a 0x-prefixed 20-byte hex address: {address!r}")
    return URL.format(addr=a, day=day)


def fetch(address: str, day: str, timeout: float = 60) -> bytes | None:
    """Raw .csv.lz4 bytes, or None when the day has no file (404 / 403 for a missing key)."""
    req = urllib.request.Request(url(address, day), headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        if e.code in (403, 404):
            return None
        raise


def parse(blob: bytes, day: str, label: str) -> pd.DataFrame:
    import lz4.frame

    raw = lz4.frame.decompress(blob)
    df = pd.read_csv(io.BytesIO(raw), dtype=str)
    df.columns = [str(c).strip() for c in df.columns]
    day_ms = int(pd.Timestamp(day, tz="UTC").value // 1_000_000)
    df["ts"] = day_ms
    if "time" in df.columns:
        # the files carry ISO-8601 UTC strings ("2026-12-14T00:00:03Z", probed 2026-12-16); epoch ms also accepted
        t = pd.to_numeric(df["time"], errors="coerce")
        if t.notna().mean() > 0.5:
            ts = t.where(t > 1e12)
        else:
            ts = pd.Series(pd.to_datetime(df["time"], utc=True, errors="coerce"), index=df.index)
            ts = ts.fillna(pd.Timestamp(day, tz="UTC")).dt.as_unit("ms").astype("int64")
        df["ts"] = ts.fillna(day_ms).astype("int64")
    for c in ("px", "sz", "builder_fee", "builderFee", "fee", "closedPnl"):
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    df["builder"] = label
    return df


def _days(n: int, end: float | None = None) -> list[str]:
    end = end or time.time()
    return [time.strftime("%Y%m%d", time.gmtime(end - d * 86400)) for d in range(1, n + 1)]


def sync(data_dir: Path, builders: dict[str, str], days: int = 30, progress=None) -> dict[str, int]:
    """Download the last `days` days for every configured builder (skips days already stored)."""
    out = {}
    for label, addr in builders.items():
        d = data_dir / "builder_fills" / f"builder={label}"
        d.mkdir(parents=True, exist_ok=True)
        n = 0
        for day in _days(days):
            iso = f"{day[:4]}-{day[4:6]}-{day[6:]}"
            f = d / f"{iso}.parquet"
            if f.exists():
                continue
            blob = fetch(addr, day)
            if blob is None:
                continue
            parse(blob, iso, label).to_parquet(f, index=False)
            n += 1
            if progress:
                progress(label, iso)
        out[label] = n
    return out


def probe(address: str, out: Path, days: int = 7) -> Path:
    """One recent day of one builder: columns and a few rows, as plain text (data only)."""
    lines = [f"# builder fills probe ({time.strftime('%Y-%m-%d %H:%M')})", "", f"- address `{address.lower()}`"]
    for day in _days(days):
        try:
            blob = fetch(address, day)
        except Exception as e:  # noqa: BLE001
            lines.append(f"- {day}: {type(e).__name__}: {str(e)[:200]}")
            continue
        if blob is None:
            lines.append(f"- {day}: no file (403/404)")
            continue
        df = parse(blob, f"{day[:4]}-{day[4:6]}-{day[6:]}", "probe")
        lines += [f"- {day}: {len(blob):,} B compressed, {len(df)} rows", f"- columns: {list(df.columns)}", "",
                  "```", df.head(5).to_csv(index=False), "```"]
        break
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out
