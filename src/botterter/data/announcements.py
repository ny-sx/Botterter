"""Exchange announcements (added 2026-12-09): listings, delistings and warnings that move prices for days.

data/announcements.parquet, one row per (announcement, coin it names):
- ts            publication time, UTC epoch ms (Binance `releaseDate`, Upbit `first_listed_at`)
- source        binance | upbit;  catalog  listing | delisting (Binance) | trade (Upbit)
- kind          rule-based label from the title (see KINDS); `other` when no rule matched
- symbol        canonical (Hyperliquid) coin name, or None when the title names no coin we know
- ticker        the ticker as written in the title
- effective_ms  the date the title announces (delisting / launch day, 00:00 UTC), NaN if none
- title, id
Public endpoints, no key. Binance history reaches 2020 (listing catalog) / about 450 delisting notices; Upbit's
trade notices are in Korean (the research agent reads them; the labels below are only a first pass).
Hypothesis bars get `ann_kind` / `ann_effective_ms` on the minute of publication (discovery/screen.coin_frame).
"""
from __future__ import annotations

import json
import logging
import re
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
from ..fsutil import replace_atomic

log = logging.getLogger(__name__)

BINANCE_URL = ("https://www.binance.com/bapi/composite/v1/public/cms/article/list/query?type=1&catalogId={cat}"
               "&pageNo={page}&pageSize=20")
BINANCE_CATALOGS = {48: "listing", 161: "delisting", 49: "news"}
# the news catalog (since 2026-12-13; it reaches back to 2022-03) is mostly noise: keep only these notices
NEWS_KEEP = re.compile(r"monitoring tag|vote to delist|token swap|rebrand|redenominat|network upgrade|hard fork"
                       r"|migration", re.I)
BINANCE_DETAIL_URL = "https://www.binance.com/bapi/composite/v1/public/cms/article/detail/query?articleCode={code}"
BODY_CACHE = "announcement_bodies.json"      # {id: [tickers]} read from notice bodies (pair removals)
PAIR_RE = re.compile(r"\b([A-Z0-9]{2,15})/(?:USDT|USDC|FDUSD|TUSD|BTC|ETH|BNB|TRY|EUR|BRL|JPY|PLN|UAH|ARS|MXN|COP|ZAR)\b")
UPBIT_URL = "https://api-manager.upbit.com/api/v1/announcements?os=web&page={page}&per_page=20&category=trade"
COLS = ["ts", "source", "catalog", "kind", "symbol", "ticker", "effective_ms", "title", "id"]
# stored after COLS: the Binance article code (to fetch a notice body); not part of the event contract
UA = {"User-Agent": "botterter-announcements/1.0", "Accept": "application/json"}

KINDS = (
    "binance_spot_listing", "binance_futures_launch", "binance_alpha", "binance_launchpool", "binance_listing_other",
    "binance_delist", "binance_futures_delist", "binance_monitoring_tag", "binance_delist_other",
    "binance_monitoring_tag_removed", "binance_vote_delist", "binance_token_swap", "binance_network_upgrade",
    "binance_news_other",
    "upbit_krw_listing", "upbit_listing", "upbit_caution", "upbit_caution_lifted", "upbit_delist", "upbit_other",
)
STOP = {"USDT", "USDC", "USD", "BUSD", "FDUSD", "TRY", "EUR", "BRL", "KRW", "BTC", "ETH", "BNB", "AND", "ON", "THE",
        "API", "NFT", "TO", "OF", "FOR", "IN", "UP", "NEW", "ALL", "WILL", "M", "USDS"}


def path(data_dir: Path) -> Path:
    return data_dir / "announcements.parquet"


def _get(url: str, timeout: float = 30, tries: int = 4) -> dict:
    import urllib.error

    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code != 429 or i == tries - 1:
                raise
            time.sleep(10 * (i + 1))      # rate limited: back off and retry
    return {}


# ------------------------------------------------------------------------------------------------ labelling
def label(source: str, catalog: str, title: str) -> str:
    t = title.lower()
    if source == "binance":
        if catalog == "listing":
            if "futures" in t and ("launch" in t or "perpetual" in t):
                return "binance_futures_launch"
            if "alpha" in t:
                return "binance_alpha"
            if "launchpool" in t or "hodler airdrop" in t or "megadrop" in t:
                return "binance_launchpool"
            if "will list" in t or "binance lists" in t:
                return "binance_spot_listing"
            return "binance_listing_other"
        if catalog == "news":
            if "monitoring tag" in t:
                return "binance_monitoring_tag"     # per coin: added vs removed, see monitoring_tag_tickers()
            if "vote to delist" in t:
                return "binance_vote_delist"
            if "network upgrade" in t or "hard fork" in t:
                return "binance_network_upgrade"
            if any(k in t for k in ("token swap", "rebrand", "redenominat", "migration")):
                return "binance_token_swap"
            return "binance_news_other"
        if "monitoring tag" in t:
            return "binance_monitoring_tag"
        if "futures" in t and ("delist" in t or "perpetual" in t):
            return "binance_futures_delist"
        if "will delist" in t and "margin" not in t and "alpha" not in t:
            return "binance_delist"
        return "binance_delist_other"
    if "유의 종목" in title and "해제" in title:
        return "upbit_caution_lifted"
    if "유의 종목" in title:
        return "upbit_caution"
    if "거래지원 종료" in title:
        return "upbit_delist"
    if "krw" in t and ("추가" in title or "신규" in title):
        return "upbit_krw_listing"
    if "신규 거래지원" in title or "디지털 자산 추가" in title:
        return "upbit_listing"
    return "upbit_other"


def tickers(title: str) -> list[str]:
    """Tickers a title names: (XYZ), XYZUSDT, or a comma list after Delist / Include / Remove."""
    out: list[str] = []
    out += re.findall(r"\(([A-Z0-9]{2,15})\)", title)
    out += [re.sub(r"^1000+", "", m) for m in re.findall(r"\b([A-Z0-9]{2,20})USDT\b", title)]
    m = re.search(r"(?:Delist|Include|Remove|Tag on|Tag to)\s+(.+?)(?:\s+on\s|\s+from\s|\s*\(|\s*$)", title)
    if m:
        out += re.findall(r"\b([A-Z][A-Z0-9]{1,14})\b", m.group(1))
    seen, res = set(), []
    for x in out:
        if x not in STOP and x not in seen:
            seen.add(x)
            res.append(x)
    return res


_TAG_END = r"(?=(?:,\s*|\s+)(?:and\s+)?(?:Remove\b|the Seed)|\s+on\s+20\d\d|\s*$)"
_TAG_ADD = re.compile(r"Extend the Monitoring Tag to (?:Include )?(.+?)" + _TAG_END)
_TAG_DEL = re.compile(r"Remove the Monitoring Tag (?:for|from) (.+?)" + _TAG_END)


def _coin_list(s: str) -> list[str]:
    """'BANK, INIT, THE & ZIL' -> coins. No STOP list here: THE, ONE and D are real coins in these titles."""
    return [x for x in re.findall(r"\b([A-Z0-9]{1,15})\b", s) if not x.isdigit()]


def monitoring_tag_tickers(title: str) -> tuple[list[str], list[str]]:
    """(coins the Monitoring Tag is added to, coins it is removed from) in one Binance notice. Seed Tag changes in
    the same title are ignored. Example: 'Extend the Monitoring Tag to Include COS, WIF, Remove the Monitoring Tag
    for FLOW, and Remove the Seed Tag for ONDO on 2026-02-..' -> ([COS, WIF], [FLOW])."""
    add = [c for m in _TAG_ADD.findall(title) for c in _coin_list(m)]
    rem = [c for m in _TAG_DEL.findall(title) for c in _coin_list(m)]
    return add, rem


def effective_ms(title: str) -> float:
    m = re.search(r"(20\d\d-\d\d-\d\d)", title)
    if not m:
        return np.nan
    try:
        return float(datetime.strptime(m.group(1), "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp() * 1000)
    except ValueError:
        return np.nan


def canonical(ticker: str, known: set[str]) -> str | None:
    if ticker in known:
        return ticker
    if "k" + ticker in known:
        return "k" + ticker
    return None


# ------------------------------------------------------------------------------------------------ fetching
def fetch_binance(max_pages: int = 130, pause: float = 0.4, stop_before_ms: float | dict | None = None) -> list[dict]:
    """stop_before_ms: one cutoff for every catalog, or {catalog: cutoff} (a catalog missing from the dict is read in
    full: how a newly added catalog backfills its history)."""
    rows = []
    for cat, catalog in BINANCE_CATALOGS.items():
        stop = stop_before_ms.get(catalog) if isinstance(stop_before_ms, dict) else stop_before_ms
        for page in range(1, max_pages + 1):
            try:
                arts = (_get(BINANCE_URL.format(cat=cat, page=page)).get("data") or {}).get("catalogs") or []
            except Exception as e:
                log.warning("binance announcements %s page %s: %s", catalog, page, e)
                break
            arts = arts[0].get("articles") if arts else []
            if not arts:
                break
            for a in arts:
                if catalog == "news" and not NEWS_KEEP.search(a.get("title") or ""):
                    continue
                rows.append({"ts": int(a["releaseDate"]), "source": "binance", "catalog": catalog,
                             "id": f"binance:{a['id']}", "title": a.get("title") or "", "code": a.get("code")})
            if stop and min(int(a["releaseDate"]) for a in arts) < stop:
                break
            time.sleep(pause)
    return rows


def fetch_upbit(max_pages: int = 60, pause: float = 0.4, stop_before_ms: float | None = None) -> list[dict]:
    rows = []
    for page in range(1, max_pages + 1):
        try:
            notices = (_get(UPBIT_URL.format(page=page)).get("data") or {}).get("notices") or []
        except Exception as e:
            log.warning("upbit announcements page %s: %s", page, e)
            break
        if not notices:
            break
        for n in notices:
            when = n.get("first_listed_at") or n.get("listed_at")
            ts = int(datetime.fromisoformat(when).timestamp() * 1000)
            rows.append({"ts": ts, "source": "upbit", "catalog": "trade", "id": f"upbit:{n['id']}",
                         "title": n.get("title") or ""})
        if stop_before_ms and min(r["ts"] for r in rows[-len(notices):]) < stop_before_ms:
            break
        time.sleep(pause)
    return rows


def body_tickers(code: str, tries: int = 4) -> list[str]:
    """Base assets of the trading pairs a Binance notice body lists (e.g. "Notice of Removal of Spot Trading
    Pairs": the coins are only in the body; review round 2: 116 of 121 such rows had no symbol)."""
    d = _get(BINANCE_DETAIL_URL.format(code=code), tries=tries).get("data") or {}
    seen, out = set(), []
    for m in PAIR_RE.findall(str(d.get("body") or "")):
        b = re.sub(r"^1000+", "", m)
        if b not in STOP and b not in seen:
            seen.add(b)
            out.append(b)
    return out


def needs_body(r: dict) -> bool:
    return (r.get("source") == "binance" and r.get("catalog") == "delisting" and not tickers(r.get("title") or "")
            and label("binance", "delisting", r.get("title") or "") == "binance_delist_other")


def body_tickers_cached(data_dir: Path, raw: list[dict], pause: float = 1.5,
                        max_fetch: int = 30) -> dict[str, list[str]]:
    """{id: tickers from the body} for notices whose title names no coin; fetched once, cached in BODY_CACHE."""
    cp = data_dir / BODY_CACHE
    cache = json.loads(cp.read_text(encoding="utf-8")) if cp.exists() else {}
    changed, n = False, 0
    for r in raw:
        code = r.get("code")
        if r["id"] in cache or not needs_body(r) or not isinstance(code, str) or not code:
            continue
        if n >= max_fetch:          # the rest on later runs (the 15-minute scan also refreshes announcements)
            break
        n += 1
        try:
            cache[r["id"]] = body_tickers(code, tries=1)
            changed = True
        except Exception as e:      # throttled (429) or down: stop here, keep what we have, retry next run
            log.warning("notice body %s: %s (remaining bodies on a later run)", r["id"], e)
            break
        time.sleep(pause)
    if changed:
        tmp = cp.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(cache), encoding="utf-8")
        replace_atomic(tmp, cp)
    return cache


def build(raw: list[dict], known: set[str], body: dict[str, list[str]] | None = None) -> pd.DataFrame:
    rows = []
    for r in raw:
        kind = label(r["source"], r["catalog"], r["title"])
        eff = effective_ms(r["title"])
        if kind == "binance_monitoring_tag":    # one notice adds some coins and removes others: a kind per coin
            add, rem = monitoring_tag_tickers(r["title"])
            per = [(t, "binance_monitoring_tag") for t in add] + [(t, "binance_monitoring_tag_removed") for t in rem]
        else:
            per = [(t, kind) for t in (tickers(r["title"]) or list((body or {}).get(r["id"], [])))]
        syms = [(t, canonical(t, known), k) for t, k in per] or [(None, None, kind)]
        for t, s, kind in syms:
            rows.append({"ts": r["ts"], "source": r["source"], "catalog": r["catalog"], "kind": kind, "symbol": s,
                         "ticker": t, "effective_ms": eff, "title": r["title"], "id": r["id"],
                         "code": r.get("code") if isinstance(r.get("code"), str) else None})
    df = pd.DataFrame(rows, columns=COLS + ["code"])
    return df.drop_duplicates(["id", "ticker"]).sort_values("ts").reset_index(drop=True)


def refresh(data_dir: Path, known: set[str], full: bool = False) -> int:
    """Fetch announcements and rewrite data/announcements.parquet. Incremental unless `full` or no file yet:
    then only pages newer than the newest stored announcement (minus a day) are read."""
    p = path(data_dir)
    # stored rows are always merged back: a full re-read cut short by rate limiting (HTTP 429) must not drop
    # older notices from the file
    old = pd.read_parquet(p) if p.exists() else None
    since = float(old["ts"].max()) - 86_400_000 if old is not None and len(old) and not full else None
    # per Binance catalog: a catalog with no stored rows yet (news, added 2026-12-13) is read in full once
    per_cat = None
    if since is not None:
        newest = old[old["source"] == "binance"].groupby("catalog")["ts"].max()
        per_cat = {c: float(v) - 86_400_000 for c, v in newest.items()}
    raw = fetch_binance(stop_before_ms=per_cat) + fetch_upbit(stop_before_ms=since)
    if old is not None:     # re-label old rows too (rules or the coin list may have changed)
        ids = {r["id"] for r in raw}
        cols = [c for c in ("ts", "source", "catalog", "id", "title", "code") if c in old.columns]
        keep = old.drop_duplicates("id")[cols]
        raw += [r for r in keep.to_dict("records") if r["id"] not in ids]
        if len({r["id"] for r in raw}) < old["id"].nunique():
            raise RuntimeError("announcements: refusing to write fewer notices than stored")
    df = build(raw, known, body_tickers_cached(data_dir, raw))
    tmp = p.with_suffix(".parquet.tmp")
    df.to_parquet(tmp, index=False)
    replace_atomic(tmp, p)
    return int(df["id"].nunique())


def refresh_known(data_dir: Path, full: bool = False, min_age_s: float = 0.0) -> int | None:
    """refresh() with the coin list of the bulk history and the listing calendar. Skipped (None) when the file is
    younger than min_age_s: the 15-minute scan calls it so that the hourly signal worker and the forward ledger see
    a notice within ~15 minutes instead of a day (since 2026-12-09)."""
    p = path(data_dir)
    if min_age_s and not full and p.exists() and time.time() - p.stat().st_mtime < min_age_s:
        return None
    from ..discovery.screen import bulk_coins
    from .listings import load as load_listings

    known = set(bulk_coins(data_dir, "all")) | set(load_listings(data_dir)["coin"].dropna())
    return refresh(data_dir, known, full=full)


def load(data_dir: Path) -> pd.DataFrame:
    p = path(data_dir)
    return pd.read_parquet(p) if p.exists() else pd.DataFrame(columns=COLS)


def for_coin(data_dir: Path, coin: str, _cache: dict = {}) -> pd.DataFrame:
    """Announcements naming one coin (cached per file mtime)."""
    p = path(data_dir)
    if not p.exists():
        return load(data_dir)
    key = (str(p), p.stat().st_mtime)
    if _cache.get("key") != key:
        _cache.clear()
        _cache["key"], _cache["df"] = key, load(data_dir)
    df = _cache["df"]
    return df[df["symbol"] == coin]
