"""Text of earnings press releases (8-K item 2.02, exhibit 99.x) from SEC EDGAR (design review A, human decision
2026-12-19): the first text data of the equity domain, read later by an LLM (equity/guidance.py) into numbers.

For every 8-K in data/eq_fund/filings.parquet whose items list 2.02:
  1. https://www.sec.gov/Archives/edgar/data/<cik>/<accn without dashes>/<accn>-index.htm  (the document table:
     index.json has no exhibit types)
  2. the document: EX-99.1, else the largest EX-99.x, else the 8-K itself (some issuers put the release in the body)
  -> plain text (scripts / styles dropped, block tags -> line breaks, table cells -> " | ").

Files (data/eq_text/): part-<epoch ms>.parquet, one per batch, columns
  accn, cik, symbol, ts (SEC acceptance, UTC ms: the release is usable from here), form, company (the filer's name
  on the index page, as of the filing: used to mask it), doc_name, doc_type, chars, text, sha256, fetched_ms, error.
Resumable: an accession already in any part file (with or without error, except transient ones) is not fetched
again; a stopped run loses at most the current batch. The SEC asks for a descriptive User-Agent and <= 10
requests/s: the Sec client of equity/fundamentals.py paces requests (0.15 s).
"""
from __future__ import annotations

import hashlib
import html as html_lib
import logging
import re
import time
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

import pandas as pd

from .fundamentals import DEFAULT_UA, EARNINGS_ITEM, FILINGS, Sec, select_filings

log = logging.getLogger(__name__)

DIR = "eq_text"
ARCHIVE = "https://www.sec.gov/Archives/edgar/data/{cik}/{nodash}/"
COLUMNS = ["accn", "cik", "symbol", "ts", "form", "company", "doc_name", "doc_type", "chars", "text", "sha256",
           "fetched_ms", "error"]
TRANSIENT = ("HTTP Error 5", "timed out", "URLError", "Temporary", "Connection")
_BLOCK = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "section", "article", "ul", "ol"}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "head"):
            self._skip += 1
        elif tag in _BLOCK:
            self.out.append("\n")
        elif tag in ("td", "th"):
            self.out.append(" | ")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "head"):
            self._skip = max(0, self._skip - 1)
        elif tag in _BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if not self._skip:
            self.out.append(data)


def html_to_text(raw: str) -> str:
    """Readable plain text of an EDGAR HTML (or .txt) document."""
    if "<" not in raw[:5000] and "<html" not in raw.lower()[:5000]:
        text = raw
    else:
        p = _Text()
        try:
            p.feed(raw)
            p.close()
            text = "".join(p.out)
        except Exception:                                    # malformed markup: fall back to tag stripping
            text = html_lib.unescape(re.sub(r"(?s)<[^>]+>", " ", re.sub(r"(?is)<(script|style).*?</\1>", " ", raw)))
    text = text.replace("\xa0", " ")
    lines = [re.sub(r"[ \t|]*\|[ \t|]*", " | ", re.sub(r"[ \t]+", " ", ln)).strip(" |") for ln in text.splitlines()]
    out, blank = [], False
    for ln in lines:
        if ln:
            out.append(ln)
            blank = False
        elif not blank:
            out.append("")
            blank = True
    return "\n".join(out).strip()


def parse_index(index_html: str) -> list[dict]:
    """Rows of an EDGAR filing index page's document table: seq, description, name, type, size (bytes)."""
    rows = []
    for tr in re.split(r"(?i)<tr[\s>]", index_html)[1:]:
        cells = re.findall(r"(?is)<td[^>]*>(.*?)</td>", tr)
        a = re.search(r'(?i)href="([^"]+)"', tr)
        if not a or len(cells) < 4:
            continue
        clean = [html_lib.unescape(re.sub(r"(?s)<[^>]+>", "", c)).strip() for c in cells]
        size = re.sub(r"\D", "", clean[4]) if len(clean) > 4 else ""
        rows.append({"seq": clean[0], "description": clean[1], "name": a.group(1).rsplit("/", 1)[-1],
                     "type": clean[3].upper(), "size": int(size) if size else 0})
    return rows


def company_name(index_html: str) -> str | None:
    """The filer's name as of the filing (EDGAR index page: 'CAPITAL ONE FINANCIAL CORP (Filer)')."""
    m = re.search(r'(?i)companyName">\s*([^<(]+?)\s*(?:\(|<)', index_html)
    return html_lib.unescape(m.group(1)).strip() if m else None


def pick_document(rows: list[dict]) -> dict | None:
    """EX-99.1, else the largest EX-99.x, else the 8-K document itself (HTML / text documents only)."""
    docs = [r for r in rows if r["name"].lower().endswith((".htm", ".html", ".txt"))]
    ex = [r for r in docs if r["type"].startswith("EX-99")]
    first = [r for r in ex if re.fullmatch(r"EX-99(\.0?1)?", r["type"])]
    if first:
        return first[0]
    if ex:
        return max(ex, key=lambda r: r["size"])
    main = [r for r in docs if r["type"].startswith("8-K")]
    return main[0] if main else None


class Fetcher:
    """Raw documents through the pacing of fundamentals.Sec (same User-Agent, same minimum interval)."""

    def __init__(self, sec: Sec | None = None):
        self.sec = sec or Sec(DEFAULT_UA)

    def get(self, url: str) -> str:
        s = self.sec
        for attempt in range(s.retries):
            wait = s.min_interval - (time.monotonic() - s._last)
            if wait > 0:
                time.sleep(wait)
            s._last = time.monotonic()
            req = urllib.request.Request(url, headers={"User-Agent": s.ua, "Accept-Encoding": "identity"})
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    raw = r.read()
                    enc = r.headers.get_content_charset() or "utf-8"
                return raw.decode(enc, "replace")
            except urllib.error.HTTPError as e:
                if e.code == 404 or attempt == s.retries - 1:
                    raise
                time.sleep(2.0 * (attempt + 1))
            except (urllib.error.URLError, TimeoutError):
                if attempt == s.retries - 1:
                    raise
                time.sleep(2.0 * (attempt + 1))
        raise RuntimeError("unreachable")


def fetch_one(f: Fetcher, cik: int, accn: str) -> dict:
    base = ARCHIVE.format(cik=int(cik), nodash=accn.replace("-", ""))
    page = f.get(f"{base}{accn}-index.htm")
    doc = pick_document(parse_index(page))
    if doc is None:
        return {"company": company_name(page), "doc_name": None, "doc_type": None, "text": None,
                "error": "no document in the index"}
    text = html_to_text(f.get(base + doc["name"]))
    return {"company": company_name(page), "doc_name": doc["name"], "doc_type": doc["type"], "text": text,
            "error": None}


def load(data_dir: Path, end_ms: int | None = None, columns: list[str] | None = None) -> pd.DataFrame:
    """Every fetched release (newest fetch per accession), cut at SEC acceptance end_ms. `columns` limits what is
    read (accn, ts and fetched_ms are always read)."""
    parts = sorted((data_dir / DIR).glob("part-*.parquet"))
    cols = None if columns is None else list(dict.fromkeys(["accn", "ts", "fetched_ms", *columns]))
    if not parts:
        return pd.DataFrame(columns=cols or COLUMNS)
    d = pd.concat([pd.read_parquet(p, columns=cols) for p in parts], ignore_index=True)
    d = d.sort_values("fetched_ms").drop_duplicates("accn", keep="last")
    if end_ms is not None:
        d = d[d["ts"] <= end_ms]
    return d.sort_values("ts").reset_index(drop=True)


def _done(data_dir: Path) -> set[str]:
    d = load(data_dir, columns=["accn", "error", "fetched_ms"])
    if d.empty:
        return set()
    transient = d["error"].fillna("").map(lambda e: any(t in e for t in TRANSIENT))
    return set(d.loc[~transient, "accn"])


def pending(data_dir: Path, symbols: list[str] | None = None, since_ms: int | None = None) -> pd.DataFrame:
    """Earnings 8-Ks (item 2.02) not fetched yet, oldest first."""
    p = data_dir / FILINGS
    if not p.exists():
        return pd.DataFrame(columns=["ts", "symbol", "cik", "accn", "form"])
    fl = select_filings(pd.read_parquet(p), items=(EARNINGS_ITEM,))
    if symbols:
        fl = fl[fl["symbol"].isin(symbols)]
    if since_ms is not None:
        fl = fl[fl["ts"] >= since_ms]
    fl = fl.drop_duplicates("accn")
    return fl[~fl["accn"].isin(_done(data_dir))].sort_values("ts").reset_index(drop=True)


def update(data_dir: Path, limit: int | None = None, symbols: list[str] | None = None, since_ms: int | None = None,
           sample: int | None = None, seed: int = 0, batch: int = 50, fetcher: Fetcher | None = None,
           budget_s: float | None = None) -> dict:
    """Fetch pending releases (all, the first `limit`, or a random `sample`); writes one part file per batch."""
    todo = pending(data_dir, symbols, since_ms)
    if sample is not None and len(todo) > sample:
        todo = todo.sample(sample, random_state=seed).sort_values("ts")
    if limit is not None:
        todo = todo.head(limit)
    f = fetcher or Fetcher()
    out_dir = data_dir / DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    buf: list[dict] = []
    n = errors = 0
    t0 = time.monotonic()

    def flush():
        if buf:
            pd.DataFrame(buf, columns=COLUMNS).to_parquet(out_dir / f"part-{int(time.time() * 1000)}.parquet",
                                                          index=False)
            buf.clear()

    for r in todo.itertuples(index=False):
        if budget_s is not None and time.monotonic() - t0 > budget_s:
            break
        try:
            got = fetch_one(f, int(r.cik), str(r.accn))
        except Exception as e:  # noqa: BLE001 - recorded per filing; transient ones are retried next run
            got = {"company": None, "doc_name": None, "doc_type": None, "text": None, "error": repr(e)[:300]}
        text = got["text"]
        errors += got["error"] is not None
        buf.append({"accn": r.accn, "cik": int(r.cik), "symbol": r.symbol, "ts": int(r.ts), "form": r.form,
                    "company": got["company"], "doc_name": got["doc_name"], "doc_type": got["doc_type"], "chars": len(text) if text else 0,
                    "text": text, "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest() if text else None,
                    "fetched_ms": int(time.time() * 1000), "error": got["error"]})
        n += 1
        if len(buf) >= batch:
            flush()
            log.info("eq_text: %d / %d fetched (%d errors)", n, len(todo), errors)
    flush()
    return {"fetched": n, "errors": errors, "pending_before": len(todo), "seconds": round(time.monotonic() - t0)}


def status_line(data_dir: Path) -> str:
    d = load(data_dir, columns=["accn", "error", "fetched_ms", "ts"])
    if d.empty:
        return "earnings releases (SEC text): none fetched"
    ok = d["error"].isna().sum()
    return f"earnings releases (SEC text): {ok} with text, {len(d) - ok} errors, newest {pd.to_datetime(d['ts'].max(), unit='ms'):%Y-%m-%d}"
