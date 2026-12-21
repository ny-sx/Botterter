"""Guidance extracted from earnings press releases by an LLM (design review A, human decision 2026-12-19).

Input: data/eq_text (equity/filing_text.py). Output: data/eq_guidance/part-<ms>.parquet, one row per release:
  accn, symbol, ts (SEC acceptance, UTC ms: usable from here), and per metric m in (rev, eps, opm):
  guid_<m>_action  raised | lowered | maintained | initiated | withdrawn | none
  guid_<m>_period  next_quarter | full_year | long_term | none
  guid_<m>_old_mid, guid_<m>_new_mid   midpoints the text states (NaN when absent)
  guid_<m>_change_pct                  (new - old) / |old| x 100 only when the text states both
  one_time         the release attributes results or guidance to one-time / non-recurring factors
  model, prompt_sha, extracted_ms, truncated, error, raw (the model's JSON)

Contamination control: the model has probably read news written after an old release, so it is asked only to copy
facts the text states (never to predict), and the text it sees is masked: the company's name and ticker become
"the Company" / "TICKER", calendar years become offsets from the release year ("Y", "Y+1", "FY(Y-1)"). Product
names are not masked (no reliable list). Tone scores are deliberately not extracted.

The LLM is called through the Claude Code CLI (`claude -p`, human decision 2026-12-19: pilot of 200 releases first;
no API key), with no tools, no MCP servers, no project settings, from an empty working folder.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import re
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd

from . import filing_text

log = logging.getLogger(__name__)

DIR = "eq_guidance"
METRICS = ("rev", "eps", "opm")
ACTIONS = ("raised", "lowered", "maintained", "initiated", "withdrawn", "none")
PERIODS = ("next_quarter", "full_year", "long_term", "none")
MAX_CHARS = 60_000
_SUFFIX = re.compile(r"(?i)\b(incorporated|inc|corporation|corp|company|co|ltd|limited|plc|n\.?v|s\.?a|ag|se|lp|l\.?p"
                     r"|holdings?|group|companies|the|class [a-c]|common stock|ordinary shares|ads|new)\b\.?,?")

# first words of company names that are ordinary words: never masked alone (it would blank normal text)
COMMON_WORDS = set("""
american general united national international first capital health live digital global public service services
southern northern western eastern pacific atlantic central royal standard universal advanced applied analog bank
best big boston california canadian carnival central charles chicago citizens columbia commercial community
consolidated continental crown delta dollar dominion eagle east edison electronic energy enterprise equity
essential estee evergreen express fidelity fifth financial ford franklin freeport frontier gold golden grand great
hartford home host hudson illinois independence insight intercontinental iron jack key keystone liberty life
lincoln marathon market masco mid ming motor mountain new north old omega pioneer principal progressive prudential
quest regency regions republic river rock rockwell royal sealed simon south southwest sprint star state steel sun
sunrise super texas the travelers trust union us valley vertex vulcan washington waste wells west whole world
""".split())

SYSTEM = """You read one company earnings press release and copy out, as JSON, what it states about forward guidance.
Rules:
- Report only what the text says. Never infer, predict or use outside knowledge of the company or of later events.
- Names are masked ("the Company", "TICKER") and years are written relative to the release year: "Y" is the year of
  the release, "Y+1" the next one, "FY(Y)" the fiscal year labelled with the release year.
- Metrics: rev = revenue / net sales; eps = earnings per share (GAAP or adjusted, whichever the guidance is about);
  opm = operating margin (operating income / revenue, GAAP or adjusted).
- action, compared with the company's previous guidance for the same metric and period:
  raised / lowered = the text says, or shows with old and new numbers, that the range moved up / down
  maintained = reaffirmed or unchanged; initiated = first guidance for that period (e.g. a new fiscal year's outlook,
  or no earlier guidance mentioned and the text does not say it changed); withdrawn = suspended or withdrawn;
  none = the release gives no guidance for that metric.
  If a range is narrowed, use raised / lowered by the move of its midpoint, maintained if the midpoint is unchanged.
- period: the longest-horizon guidance given for that metric among next_quarter (the coming quarter), full_year
  (the current or coming fiscal year), long_term (several years); none if action is none.
- new_mid / old_mid: midpoint of the new / previous range for that period in the units the text uses (dollars per
  share for eps, the stated currency unit for rev - write millions as millions, e.g. 1.2 billion = 1200 with
  unit "millions" -, percent for opm). Use null when the text does not state the number. Never compute an old
  value the text does not state.
- one_time: true if the release attributes the quarter's results or the guidance change to one-time,
  non-recurring or unusual items (e.g. a litigation charge, a hurricane, an accounting change).
Answer with the JSON object only."""

SCHEMA = {
    "type": "object",
    "properties": {
        **{m: {"type": "object", "properties": {
            "action": {"type": "string", "enum": list(ACTIONS)},
            "period": {"type": "string", "enum": list(PERIODS)},
            "old_mid": {"type": ["number", "null"]},
            "new_mid": {"type": ["number", "null"]},
            "unit": {"type": ["string", "null"]},
            "evidence": {"type": ["string", "null"], "description": "the sentence the answer rests on, <= 300 chars"},
        }, "required": ["action", "period", "old_mid", "new_mid"]} for m in METRICS},
        "one_time": {"type": "boolean"},
    },
    "required": [*METRICS, "one_time"],
}


MASK_VERSION = 2       # 1: pilot of 2026-12-19 (multi-word names only); 2: + distinctive first words, hyphen forms


def prompt_sha() -> str:
    """Version of what the model is shown and asked: the instructions, the schema and the masking rules."""
    return hashlib.sha256((SYSTEM + json.dumps(SCHEMA, sort_keys=True) + f"mask{MASK_VERSION}").encode("utf-8")
                          ).hexdigest()[:16]


# ------------------------------------------------------------------------------------------------ masking
def name_variants(name: str | None, ticker: str | None) -> list[str]:
    """Spellings of the company to mask: the full name, the name without legal suffixes, and that name shortened
    word by word down to two words ("CAPITAL ONE FINANCIAL CORP" -> "Capital One Financial", "Capital One"); a
    one-word name is kept ("INSMED INC" -> "Insmed"), but a longer name is never cut to its first word alone
    ("General", "First" ...). Matching is case-insensitive. The ticker is masked separately (case-sensitive)."""
    out = []
    if name:
        n = re.sub(r"\s+", " ", re.sub(r"/[A-Za-z]{2,3}/?|/", " ", name)).strip()     # "AMPHENOL CORP /DE/"
        out.append(n)
        core = re.sub(r"\s+", " ", _SUFFIX.sub(" ", n)).strip(" ,.&-")
        words = core.split()
        if len(words) == 1 and len(core) >= 3:
            out.append(core)
        for k in range(len(words), 1, -1):
            out.append(" ".join(words[:k]).strip(" ,.&-"))
            out.append("-".join(words[:k]).strip(" ,.&-"))             # "KIMBERLY CLARK" -> "Kimberly-Clark"
        first = re.split(r"[\s\-]", core)[0].strip(" ,.&")
        if len(words) > 1 and len(first) >= 4 and first.lower() not in COMMON_WORDS:
            out.append(first)                                          # "ADOBE SYSTEMS" -> "Adobe" alone too
    if ticker:
        out.append(ticker)
    return sorted({v for v in out if v}, key=len, reverse=True)


def mask(text: str, year: int, name: str | None = None, ticker: str | None = None) -> str:
    for v in name_variants(name, None):
        text = re.sub(rf"(?i)\b{re.escape(v)}(?:'s|’s)?\b", "the Company", text)
    if ticker:
        text = re.sub(rf"\b{re.escape(ticker)}\b", "TICKER", text)

    def rel(y: int) -> str:
        k = y - year
        return "Y" if k == 0 else f"Y{k:+d}"

    # FY24 / FY2024 / fiscal '24 -> FY(Y+k)
    text = re.sub(r"(?i)\bFY\s?'?(\d{2}(?:\d{2})?)\b",
                  lambda m: f"FY({rel(int(m.group(1)) if len(m.group(1)) == 4 else 2000 + int(m.group(1)))})", text)
    text = re.sub(r"(?i)\b(fiscal(?: year)?|calendar(?: year)?)\s+'(\d{2})\b",
                  lambda m: f"{m.group(1)} {rel(2000 + int(m.group(2)))}", text)
    # four-digit years 1990 .. 2049 that are not parts of larger numbers or amounts
    text = re.sub(r"(?<![\d$.,])(19[9]\d|20[0-4]\d)(?![\d,.]\d)", lambda m: rel(int(m.group(1))), text)
    return text


# ------------------------------------------------------------------------------------------------ the LLM call
def claude_cmd(claude: str, model: str) -> list[str]:
    return [claude, "-p", "--output-format", "json", "--model", model, "--tools", "", "--strict-mcp-config",
            "--setting-sources", "", "--no-session-persistence", "--system-prompt", SYSTEM,
            "--json-schema", json.dumps(SCHEMA)]


# the Claude CLI's answer when the plan's usage window is used up (seen 2026-12-19: "api_error":"usage_limit_reached",
# "You've hit your 5-hour limit"); every call fails at once until the window resets
USAGE_LIMIT = re.compile(r"usage_limit_reached|hit your [\w-]+ limit", re.I)


def call_llm(cmd: list[str], text: str, timeout_s: float = 300) -> tuple[dict | None, str | None, str | None]:
    """(answer, model id, error). Runs from an empty temporary folder so no project file is read."""
    with tempfile.TemporaryDirectory() as tmp:
        try:
            r = subprocess.run(cmd, input=text, capture_output=True, text=True, encoding="utf-8", cwd=tmp,
                               timeout=timeout_s)
        except subprocess.TimeoutExpired:
            return None, None, "timeout"
    if r.returncode != 0:
        return None, None, f"exit {r.returncode}: {(r.stderr or r.stdout)[-300:]}"
    try:
        out = json.loads(r.stdout)
    except json.JSONDecodeError:
        return None, None, f"not json: {r.stdout[-300:]}"
    model = ",".join(sorted((out.get("modelUsage") or {}).keys())) or None
    ans = out.get("structured_output")
    if ans is None:
        res = str(out.get("result") or "")
        m = re.search(r"\{.*\}", res, re.S)
        try:
            ans = json.loads(m.group(0)) if m else None
        except json.JSONDecodeError:
            ans = None
    if not isinstance(ans, dict):
        return None, model, f"no answer: {str(out.get('result'))[-300:]}"
    return ans, model, None


def _num(v) -> float:
    try:
        f = float(v)
        return f if math.isfinite(f) else np.nan
    except (TypeError, ValueError):
        return np.nan


def flatten(ans: dict | None) -> dict:
    row = {}
    for m in METRICS:
        a = (ans or {}).get(m) or {}
        act = a.get("action") if a.get("action") in ACTIONS else ("none" if ans else None)
        per = a.get("period") if a.get("period") in PERIODS else ("none" if ans else None)
        old, new = _num(a.get("old_mid")), _num(a.get("new_mid"))
        row[f"guid_{m}_action"] = act
        row[f"guid_{m}_period"] = per
        row[f"guid_{m}_old_mid"] = old
        row[f"guid_{m}_new_mid"] = new
        row[f"guid_{m}_unit"] = (str(a.get("unit")) if a.get("unit") else None) if ans else None
        row[f"guid_{m}_change_pct"] = ((new - old) / abs(old) * 100) if np.isfinite(old) and np.isfinite(new) and old \
            else np.nan
    row["one_time"] = bool((ans or {}).get("one_time")) if ans else None
    return row


# ------------------------------------------------------------------------------------------------ batch run
def load(data_dir: Path, end_ms: int | None = None) -> pd.DataFrame:
    parts = sorted((data_dir / DIR).glob("part-*.parquet"))
    if not parts:
        return pd.DataFrame()
    d = pd.concat([pd.read_parquet(p) for p in parts], ignore_index=True)
    d = d.sort_values("extracted_ms").drop_duplicates(["accn", "prompt_sha", "model"], keep="last")
    if end_ms is not None:
        d = d[d["ts"] <= end_ms]
    return d.sort_values("ts").reset_index(drop=True)


def run(data_dir: Path, claude: str, model: str = "haiku", accns: list[str] | None = None, limit: int | None = None,
        workers: int = 4, batch: int = 20, caller=call_llm, since_ms: int | None = None,
        deadline: float | None = None) -> dict:
    """Extract every fetched release not yet extracted with this prompt and model (or only `accns`, or only those
    accepted from `since_ms`), oldest first; no new call starts after `deadline` (time.time())."""
    texts = filing_text.load(data_dir)
    texts = texts[texts["text"].notna()]
    if since_ms is not None:
        texts = texts[texts["ts"] >= since_ms]
    if accns is not None:
        texts = texts[texts["accn"].isin(set(accns))]
    sha = prompt_sha()
    done = load(data_dir)
    if not done.empty:
        prev = done[(done["prompt_sha"] == sha) & (done["model_alias"] == model) & done["error"].isna()]
        texts = texts[~texts["accn"].isin(set(prev["accn"]))]
    if limit is not None:
        texts = texts.head(limit)
    cmd = claude_cmd(claude, model)
    out_dir = data_dir / DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    n_err = 0
    t0 = time.monotonic()
    # 2026-12-21 auto-fix: once the CLI reports its usage limit, start no new call. Before, the run kept going and
    # wrote an instant error for every remaining release (12-19: all of 2019-2021) until the limit reset mid-run,
    # so later years were read before earlier ones and "oldest first" broke. The skipped ones stay pending.
    stop = threading.Event()

    def one(r) -> dict | None:
        if stop.is_set() or (deadline is not None and time.time() > deadline):
            return None
        year = pd.Timestamp(int(r.ts), unit="ms").year
        ticker = str(r.symbol).split(".", 1)[-1]
        body = mask(r.text, year, getattr(r, "company", None), ticker)
        trunc = len(body) > MAX_CHARS
        ans, mid, err = caller(cmd, body[:MAX_CHARS])
        if err and USAGE_LIMIT.search(err):
            stop.set()
        return {"accn": r.accn, "symbol": r.symbol, "ts": int(r.ts), **flatten(ans), "model": mid,
                "model_alias": model, "prompt_sha": sha, "extracted_ms": int(time.time() * 1000), "truncated": trunc,
                "error": err, "raw": json.dumps(ans, ensure_ascii=False) if ans is not None else None}

    def flush():
        if rows:
            pd.DataFrame(rows).to_parquet(out_dir / f"part-{int(time.time() * 1000)}.parquet", index=False)
            rows.clear()

    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(one, r) for r in texts.itertuples(index=False)]
        for i, f in enumerate(as_completed(futs), 1):
            row = f.result()
            if row is None:
                continue
            n_err += row["error"] is not None
            rows.append(row)
            if len(rows) >= batch:
                flush()
                log.info("guidance: %d / %d (%d errors, %.0f s)", i, len(futs), n_err, time.monotonic() - t0)
    flush()
    done_n = sum(1 for f in futs if f.result() is not None)
    return {"extracted": done_n, "pending": len(texts) - done_n, "errors": n_err,
            "seconds": round(time.monotonic() - t0), "prompt_sha": sha,
            **({"stopped": "usage limit"} if stop.is_set() else {})}


def daily(data_dir: Path, cfg: dict | None = None, claude: str | None = None) -> dict:
    """The daily step (`eq update`, `eq fundamentals`): fetch the texts of earnings releases accepted in the last
    `fetch_days` and extract the ones not read yet. The full history is backfilled separately (run())."""
    import shutil

    cfg = cfg or {}
    if not cfg.get("enabled", False):
        return {"skipped": "guidance.enabled is false"}
    since = int((time.time() - float(cfg.get("fetch_days", 60)) * 86400) * 1000)
    fetched = filing_text.update(data_dir, since_ms=since)
    exe = claude or cfg.get("claude_path") or shutil.which("claude")
    if not exe:
        return {"fetched": fetched, "extracted": "claude CLI not found"}
    res = run(data_dir, exe, model=str(cfg.get("model", "haiku")), workers=int(cfg.get("workers", 2)), since_ms=since)
    return {"fetched": fetched, **res}


# ------------------------------------------------------------------------------------------------ research view
# numeric fields md.guidance(field) serves (equity/data.py): per metric m in METRICS
#   <m>_dir    +1 raised, -1 lowered or withdrawn, 0 maintained or initiated; NaN when the release gives none
#   <m>_chg    (new - old) / |old| x 100 when the text states both midpoints in level units (dollars, millions...);
#              NaN for growth-rate guidance ("percent") and when either number is missing
#   <m>_new    1 when the release starts guidance for a period (initiated), 0 when it updates / keeps one, NaN none
# and dir = the sign of eps_dir + rev_dir (opm ignored), one_time (1 / 0; loose: auxiliary only).
DIR_SCORE = {"raised": 1.0, "lowered": -1.0, "withdrawn": -1.0, "maintained": 0.0, "initiated": 0.0}
FIELDS = tuple(f"{m}_{k}" for m in METRICS for k in ("dir", "chg", "new")) + ("dir", "one_time")


def _level_unit(u) -> bool:
    return not (isinstance(u, str) and re.search(r"(?i)percent|%|growth|basis point|bps", u))


def table(data_dir: Path, end_ms: int | None = None, model: str | None = None) -> pd.DataFrame:
    """One row per release (accn): the numeric FIELDS, from the newest error-free extraction made with the current
    prompt (and `model` alias if given), else with any earlier prompt. Cut at SEC acceptance end_ms."""
    d = load(data_dir, end_ms)
    if d.empty:
        return pd.DataFrame(columns=["accn", *FIELDS])
    d = d[d["error"].isna()]
    if model:
        d = d[d["model_alias"] == model]
    d = d.assign(_cur=(d["prompt_sha"] == prompt_sha()).astype(int))
    d = d.sort_values(["_cur", "extracted_ms"]).drop_duplicates("accn", keep="last")
    out = pd.DataFrame({"accn": d["accn"].to_numpy()})
    for m in METRICS:
        act = d[f"guid_{m}_action"]
        out[f"{m}_dir"] = act.map(DIR_SCORE).to_numpy(dtype=float)
        unit = d[f"guid_{m}_unit"] if f"guid_{m}_unit" in d else d["raw"].map(
            lambda r, m=m: (json.loads(r).get(m) or {}).get("unit") if isinstance(r, str) else None)
        lvl = unit.map(_level_unit).to_numpy(dtype=bool)
        out[f"{m}_chg"] = np.where(lvl, d[f"guid_{m}_change_pct"].to_numpy(dtype=float), np.nan)
        out[f"{m}_new"] = act.map({"initiated": 1.0, "raised": 0.0, "lowered": 0.0, "maintained": 0.0,
                                   "withdrawn": 0.0}).to_numpy(dtype=float)
    both = out[["eps_dir", "rev_dir"]]
    out["dir"] = np.where(both.notna().any(axis=1), np.sign(both.fillna(0).sum(axis=1)), np.nan)
    out["one_time"] = d["one_time"].map({True: 1.0, False: 0.0}).to_numpy(dtype=float)
    return out


def attach(filings: pd.DataFrame | None, data_dir: Path, end_ms: int | None = None) -> pd.DataFrame | None:
    """Filings with the guidance FIELDS of their release joined by accession (prefixed guid_). A release is known
    from its filing's SEC acceptance, so the filing rows' own cut and alignment apply unchanged."""
    if filings is None or filings.empty:
        return filings
    try:
        g = table(data_dir, end_ms)
    except Exception:  # noqa: BLE001 - a broken extraction file must not stop the market data
        log.exception("guidance table unreadable: md.guidance() will be empty")
        return filings
    if g.empty:
        return filings
    g = g.rename(columns={f: f"guid_{f}" for f in FIELDS})
    return filings.merge(g, on="accn", how="left")
