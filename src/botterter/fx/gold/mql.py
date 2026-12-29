"""MQL5 signal modules of the GOLD EA lane: the header, the lint, and the generated test wrapper.

A module is `strategies/gold/gold_<idea>.mqh` (template `_template.mqh`; one of the short lane, short.py:
`strategies/gold_short/gold_short_<idea>.mqh`): a YAML header in its first comment (`/* botterter-gold ... */`: NAME,
TIMEFRAME, FAMILY, RATIONALE, PARAMS with default and grid) and exactly one class `C<CamelCase NAME>` derived from
CGoldSignal. The lint refuses what a module must never do (orders, files, network,
timers, randomness, wall clocks, account sizing, hard-coded dates, other includes, top-level code besides the class):
the framework owns every order, and the tester must see the same module the live host runs.
"""
from __future__ import annotations

import hashlib
import itertools
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import yaml

from .settings import FAMILIES, TIMEFRAMES, paths

HEADER = re.compile(r"/\*\s*botterter-gold\s*\n(.*?)\*/", re.S)
_NAME = re.compile(r"^gold_[a-z0-9_]{2,40}$")
SHORT_NAME = "gold_short_"          # names of the short lane (short.py), and of no other module
_PARAM = re.compile(r"^[a-z][a-z0-9_]{0,30}$")
FRAMEWORK_FILES = ("Framework.mqh", "Context.mqh", "News.mqh", "Risk.mqh", "Control.mqh")
INCLUDE_OK = re.compile(r'^#include\s*<Botterter/Gold/(Framework|Context|News|Risk)\.mqh>\s*$')

# (pattern on the code without comments and strings, why)
FORBIDDEN: list[tuple[str, str]] = [
    (r"\biCustom\s*\(|\bIND_CUSTOM\b", "iCustom: custom indicators load code the gate never saw"),
    (r"\bWebRequest\s*\(", "network access"),
    (r"\bSocket\w*\s*\(", "network access"),
    (r"\bSend(Mail|Notification|FTP)\s*\(", "messages leave the terminal"),
    (r"\bOrder\w*\s*\(", "orders: the framework sends every order (fill a GoldIntent)"),
    (r"\bPosition\w*\s*\(", "positions: the framework owns them (ctx.position)"),
    (r"\bHistory\w*\s*\(", "trade history: the framework owns it"),
    (r"\bCTrade\b|\bCPositionInfo\b|\bCOrderInfo\b|\bMqlTradeRequest\b|\bMqlTradeResult\b",
     "trade classes: the framework sends every order"),
    (r"\bCGoldFramework\b|\bCGoldRisk\b|\bCGoldNews\b|\bCGoldSlot\b", "framework internals"),
    (r"\bFile\w*\s*\(|\bFolder\w*\s*\(", "files"),
    (r"\bDatabase\w*\s*\(", "files (SQLite)"),
    (r"\bResource\w*\s*\(", "resources"),
    (r"\bGlobalVariable\w*\s*\(", "terminal global variables"),
    (r"\bChart\w*\s*\(|\bObject\w*\s*\(", "charts and chart objects"),
    (r"\bEventSet\w*\s*\(|\bEventKill\w*\s*\(|\bEventChartCustom\s*\(", "timers and events"),
    (r"\bTerminalClose\s*\(|\bExpertRemove\s*\(|\bSleep\s*\(|\bMessageBox\s*\(", "stopping or pausing the EA"),
    (r"\bSignal(Base|Info|Subscribe|Unsubscribe)\w*\s*\(", "signal subscriptions: orders the framework does not see"),
    (r"\bTimeLocal\s*\(|\bTimeGMT\s*\(|\bTimeGMTOffset\s*\(|\bTimeDaylightSavings\s*\(",
     "the PC's clock differs between the tester and live (use ctx.server_time)"),
    (r"\bGetTickCount\w*\s*\(|\bGetMicrosecondCount\s*\(", "wall-clock timers differ between the tester and live"),
    (r"\bMathRand\s*\(|\bMathSrand\s*\(|\brand\s*\(|\bsrand\s*\(", "random numbers do not reproduce"),
    (r"\bMQLInfo\w*\s*\(|\bTerminalInfo\w*\s*\(|\bIsTesting\s*\(|\bTester\w*\s*\(",
     "behaviour that depends on the tester or the terminal"),
    (r"\bCalendar\w*\s*\(", "the calendar is empty in the tester: the framework keeps modules out of the releases"),
    (r"\bAccountInfo\w*\s*\(", "account values: sizing is the framework's job (conviction 0..1)"),
    (r"\bStringToTime\s*\(", "hard-coded dates"),
    (r"\bD'", "hard-coded dates (datetime literal)"),
    (r"(?<![\w.])\d{10,}(?![\w.])", "a number above 1,000,000,000 (a hard-coded time stamp?)"),
    (r"\binput\b|\bsinput\b", "inputs: PARAMS in the header become the wrapper's inputs"),
    (r"\bOn(Init|Deinit|Tick|Timer|Trade|TradeTransaction|Tester|TesterInit|TesterPass|TesterDeinit|Chart"
     r"Event|BookEvent|Calculate|Start)\s*\(", "event handlers belong to the framework's wrapper"),
]


class LintError(ValueError):
    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


@dataclass
class Module:
    path: Path
    name: str
    timeframe: str
    family: str
    rationale: str
    params: dict[str, dict]          # key -> {"default": float, "grid": [float, ...]}
    class_name: str
    version: str                     # sha256 of the file, 12 hex
    sha256: str
    text: str = field(repr=False, default="")
    overnight: bool = False          # header OVERNIGHT: yes (human decision 2026-12-23)
    seen: bool = False               # header SEEN: yes (human decision 2026-12-29): the idea came from looking at the
    #                                  demo's trades or gold's newest 90 days, so the gate's holdout is no evidence for it
    short: bool = False              # header SHORT: yes (human decision 2026-12-29): made for the market of now, only
    #                                  for the short lane of the demo (short.py), with the three below
    why_now: str = ""                # why it works now and would not always
    ends_when: str = ""              # what ends it, in words
    ends_on: date | None = None      # the day it ends, where the reason has one

    @property
    def tf_enum(self) -> str:
        return TIMEFRAMES[self.timeframe]

    def grid(self) -> list[dict[str, float]]:
        keys = sorted(self.params)
        if not keys:
            return [{}]
        return [dict(zip(keys, combo)) for combo in itertools.product(*(self.params[k]["grid"] for k in keys))]

    def defaults(self) -> dict[str, float]:
        return {k: v["default"] for k, v in self.params.items()}


def camel(name: str) -> str:
    return "C" + "".join(p[:1].upper() + p[1:] for p in name.split("_") if p)


def strip_code(text: str) -> str:
    """The code without comments, string and character literals (replaced by spaces; line structure kept)."""
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j < 0 else j
            out.append(" " * (j - i))
            i = j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            out.append(re.sub(r"[^\n]", " ", text[i:j]))
            i = j
        elif c in "\"'":                      # a D'...' datetime literal keeps its D' (the lint refuses it)
            j = i + 1
            while j < n and text[j] != c:
                j += 2 if text[j] == "\\" else 1
            j = min(j + 1, n)
            out.append(c + " " * max(0, j - i - 2) + (c if j - i >= 2 else ""))
            i = j
        else:
            out.append(c)
            i += 1
    return "".join(out)


def hidden_code_problems(text: str, code: str) -> list[str]:
    """What the compiler may read in another way than this lint (code = strip_code output). (2026-12-25) Tried: MetaEditor
    ends a // comment at a lone carriage return and compiles what follows, here it was the rest of the comment. It takes
    no other odd character for a line end and joins no lines at a backslash; no module needs those either."""
    text = text.replace("\r\n", "\n")
    for i, c in enumerate(text):
        if c not in "\t\n" and unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp"):
            line = text[:i].count("\n") + 1
            return [f"line {line}: the character U+{ord(c):04X} is not allowed (plain text only)"]
    m = re.search(r"\\[ \t]*\n", text) or re.search(r"\\", code)
    if m:
        line = m.string[: m.start()].count("\n") + 1
        return [f"line {line}: a backslash at the end of a line, or outside a string, is not allowed"]
    return []


def _num(v, where: str) -> float:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        raise LintError([f"{where} must be a number, got {v!r}"])
    return float(v)


def parse_header(text: str) -> dict:
    m = HEADER.search(text)
    if not m:
        raise LintError(["no header: the file must start with a /* botterter-gold ... */ comment (see "
                         "strategies/gold/_template.mqh)"])
    try:
        h = yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError as e:
        raise LintError([f"the header is not valid YAML: {e}"]) from None
    if not isinstance(h, dict):
        raise LintError(["the header must be a YAML mapping"])
    return h


def top_level_problems(code: str, class_name: str) -> list[str]:
    """Anything at the top level besides allowed #include lines and the one class (code = strip_code output), and any
    other # wherever it stands (2026-12-25: an #include or a #define inside the class passed, and a macro can spell the
    names that FORBIDDEN looks for)."""
    probs: list[str] = []
    depth, i, n = 0, 0, len(code)
    classes = []
    line_start = True
    while i < n:
        c = code[i]
        if c == "\n":
            line_start = True
            i += 1
            continue
        if c == "#":
            j = code.find("\n", i)
            j = n if j < 0 else j
            line = code[i:j].strip()
            if depth or not line_start or not INCLUDE_OK.match(line):
                probs.append(f"preprocessor line not allowed: {line[:60]!r} (only #include <Botterter/Gold/"
                             "Framework.mqh> and its siblings)")
            i = j
            continue
        if c.isspace():
            i += 1
            continue
        line_start = False
        if depth == 0:
            m = re.match(r"class\s+(\w+)\s*:\s*public\s+CGoldSignal\s*\{", code[i:])
            if m:
                classes.append(m.group(1))
                depth = 1
                i += m.end()
                continue
            j = code.find("\n", i)
            snippet = code[i: (n if j < 0 else j)].strip()
            if snippet and snippet != ";":
                probs.append(f"top-level code outside the class: {snippet[:60]!r}")
            # skip the statement or block
            k, d = i, 0
            while k < n:
                if code[k] == "{":
                    d += 1
                elif code[k] == "}":
                    d -= 1
                    if d <= 0:
                        k += 1
                        break
                elif code[k] == ";" and d == 0:
                    k += 1
                    break
                k += 1
            i = k
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                j = i + 1
                while j < n and code[j].isspace():
                    j += 1
                if j < n and code[j] == ";":
                    i = j
        i += 1
    if len(classes) != 1:
        probs.append(f"exactly one class derived from CGoldSignal is needed, found {len(classes)}")
    elif classes[0] != class_name:
        probs.append(f"the class must be named {class_name} (C + the NAME in CamelCase), not {classes[0]}")
    if depth != 0:
        probs.append("unbalanced braces")
    return probs


def pinned_dir(root: Path | None = None) -> Path:
    """state/fx/gold/modules/: the exact file of every version sent to the gate (the worker builds from it, so a later
    edit of strategies/gold/<name>.mqh cannot change what is tested, forwarded or built live)."""
    return paths(root).state / "modules"


def pin_module(m: "Module", root: Path | None = None) -> Path:
    d = pinned_dir(root)
    d.mkdir(parents=True, exist_ok=True)
    dst = d / f"{m.name}_{m.version}.mqh"
    if not dst.exists():
        dst.write_bytes(m.text.encode("utf-8"))
    if hashlib.sha256(dst.read_bytes()).hexdigest() != m.sha256:
        raise LintError([f"{dst} does not match {m.name} v{m.version}"])
    return dst


def load_pinned(name: str, version: str, root: Path | None = None) -> "Module":
    return load_module(pinned_dir(root) / f"{name}_{version}.mqh", root, pinned=True)


def _short_header(h: dict, name: str, in_short_lane: bool | None, params: dict) -> tuple[dict, list[str]]:
    """The fields of the short lane and what is wrong with them. in_short_lane: the file lies in its folder (None: a
    pinned file, which may be of either)."""
    short = h.get("SHORT", False)
    if not isinstance(short, bool):
        return {}, [f"SHORT must be yes or no, got {short!r}"]
    probs = []
    if short != name.startswith(SHORT_NAME) or in_short_lane not in (None, short):
        probs.append(f"SHORT: yes, a name that begins with {SHORT_NAME} and the folder strategies/gold_short/ go "
                     "together: all three or none")
    if not short:
        return {}, probs
    words = {k: " ".join(str(h.get(k) or "").split()) for k in ("WHY_NOW", "ENDS_WHEN")}
    probs += [f"{k} is missing or too short: say it in Japanese, the human reads it ({what})"
              for k, what in (("WHY_NOW", "why it works in the market of now and would not always"),
                              ("ENDS_WHEN", "what would show that this is over")) if len(words[k]) < 15]
    ends_on = h.get("ENDS_ON")
    if ends_on is not None and type(ends_on) is not date:
        probs.append(f"ENDS_ON must be a day YYYY-MM-DD, got {ends_on!r}")
    if h.get("SEEN") is not True:
        probs.append("a module of the short lane is made from the newest market: SEEN: yes")
    if any(len(v["grid"]) > 1 for v in params.values()):
        probs.append("a module of the short lane has one value per parameter: nothing chooses between them")
    return {"short": True, "why_now": words["WHY_NOW"], "ends_when": words["ENDS_WHEN"], "ends_on": ends_on}, probs


def load_module(path: str | Path, root: Path | None = None, allow_template: bool = False,
                pinned: bool = False) -> Module:
    """Read and lint a module file. Raises LintError with every problem found."""
    p = Path(path)
    lane = paths(root).short_strategies.resolve()
    homes = (pinned_dir(root).resolve(),) if pinned else (paths(root).strategies.resolve(), lane)
    p = (p if p.is_absolute() else (paths(root).root / p)).resolve()
    if p.parent not in homes or p.suffix != ".mqh":
        raise LintError([f"GOLD modules are files strategies/gold/<name>.mqh, got {path}"])
    if p.name.startswith("_") and not allow_template:
        raise LintError([f"{p.name} is a template: copy it to strategies/gold/gold_<idea>.mqh"])
    raw = p.read_bytes()
    text = raw.decode("utf-8")
    sha = hashlib.sha256(raw).hexdigest()
    probs: list[str] = []
    h = parse_header(text)
    name = str(h.get("NAME") or "")
    if not _NAME.match(name):
        probs.append(f"NAME must look like gold_<idea> (lower case, digits, _), got {name!r}")
    elif not p.name.startswith("_") and name != (p.stem.rsplit("_", 1)[0] if pinned else p.stem):
        probs.append(f"NAME {name!r} must equal the file name {p.stem!r}")
    tf = str(h.get("TIMEFRAME") or "")
    if tf not in TIMEFRAMES:
        probs.append(f"TIMEFRAME must be one of {sorted(TIMEFRAMES)} (human decision 2026-12-20), got {tf!r}")
    fam = str(h.get("FAMILY") or "")
    if fam not in FAMILIES:
        probs.append(f"FAMILY must be one of {FAMILIES}, got {fam!r}")
    rationale = str(h.get("RATIONALE") or "").strip()
    if len(rationale) < 40:
        probs.append("RATIONALE is missing or too short: name the classic method and why GOLD")
    overnight = h.get("OVERNIGHT", False)
    if not isinstance(overnight, bool):
        probs.append(f"OVERNIGHT must be yes or no, got {overnight!r}")
        overnight = False
    if overnight and not pinned:             # a gated version is never refused later: with the limit at 0 the
        from .settings import load_gold_limits  # framework simply flattens it before the break like the rest
        try:
            allowed = int(load_gold_limits(root).get("overnight_max_hold_min", 0)) > 0
        except (OSError, ValueError):
            allowed = False
        if not allowed:
            probs.append("OVERNIGHT: yes needs overnight_max_hold_min > 0 in config/fx_gold_risk_limits.yaml (human-only)")
    seen = h.get("SEEN", False)              # also in a pinned file: a mark nobody can read is no "no", the version
    if not isinstance(seen, bool):           # stays ungraded then and cannot become a live candidate
        probs.append(f"SEEN must be yes or no, got {seen!r}")
    elif "SEEN" not in h and any(str(k).strip().upper() == "SEEN" for k in h):
        probs.append("write the mark in capitals: SEEN: yes")
    params: dict[str, dict] = {}
    raw_params = h.get("PARAMS") or {}
    if not isinstance(raw_params, dict):
        probs.append("PARAMS must be a mapping key: {default: x, grid: [..]}")
        raw_params = {}
    for k, v in raw_params.items():
        try:
            if not _PARAM.match(str(k)):
                raise LintError([f"parameter name {k!r}: lower case letters, digits and _"])
            if not isinstance(v, dict) or "default" not in v or "grid" not in v:
                raise LintError([f"PARAMS.{k} needs default and grid"])
            grid = v["grid"] if isinstance(v["grid"], list) else [v["grid"]]
            if not grid:
                raise LintError([f"PARAMS.{k}.grid is empty"])
            vals = [_num(x, f"PARAMS.{k}.grid") for x in grid]
            if len(set(vals)) != len(vals):
                raise LintError([f"PARAMS.{k}.grid repeats a value"])
            params[str(k)] = {"default": _num(v["default"], f"PARAMS.{k}.default"), "grid": vals}
        except LintError as e:
            probs += e.problems
    short, wrong = _short_header(h, name, None if pinned else p.parent == lane, params)
    probs += wrong
    n_grid = 1
    for v in params.values():
        n_grid *= len(v["grid"])
    max_grid = 8                      # human decision 2026-12-20 (config gold.gate.max_grid may only lower it)
    if n_grid > max_grid:
        probs.append(f"PARAMS grid has {n_grid} combinations > {max_grid} (human decision 2026-12-20)")
    cls = camel(name) if name else "C?"
    code = strip_code(text)
    for pat, why in FORBIDDEN:
        m = re.search(pat, code)
        if m:
            line = code[: m.start()].count("\n") + 1
            probs.append(f"line {line}: {m.group(0).strip()!r} is not allowed ({why})")
    probs += hidden_code_problems(text, code) + top_level_problems(code, cls)
    for k in params:
        if f'"{k}"' not in text:
            probs.append(f'PARAMS key {k!r} is never handled: SetParam must test key == "{k}"')
    if not re.search(r"\bOnBar\s*\(", code):
        probs.append("the class must override OnBar(CGoldContext &ctx, GoldIntent &intent)")
    if pinned and p.stem.rsplit("_", 1)[-1] != sha[:12]:
        probs.append(f"{p.name}: the pinned file does not match its version")
    if probs:
        raise LintError(probs)
    return Module(path=p, name=name, timeframe=tf, family=fam, rationale=rationale, params=params,
                  class_name=cls, version=sha[:12], sha256=sha, text=text, overnight=overnight,
                  seen=seen, **short)


def framework_hash(root: Path | None = None) -> str:
    d = paths(root).mql5 / "Include" / "Botterter" / "Gold"
    h = hashlib.sha256()
    for f in FRAMEWORK_FILES:
        h.update(f.encode() + b"\0" + (d / f).read_bytes())
    return h.hexdigest()[:12]


def module_file_name(m: Module) -> str:
    """The module's file in a terminal: pinned to its version (a later edit never changes a built EA)."""
    return f"{m.name}_{m.version}.mqh"


def _fmt(v: float) -> str:
    return repr(float(v))


def render_test_wrapper(m: Module, fixed_lots: float, root: Path | None = None) -> str:
    tmpl = (paths(root).mql5 / "Experts" / "Botterter" / "Gold" / "GoldTest.mq5.tmpl").read_text(encoding="utf-8")
    keys = sorted(m.params)
    inputs = "\n".join(f"input double P_{k} = {_fmt(m.params[k]['default'])};" for k in keys)
    sets = "\n".join(f'   if(!sig.SetParam("{k}", P_{k}))\n     {{\n      Print("botterter gold: unknown parameter '
                     f'{k}");\n      delete sig;\n      return INIT_PARAMETERS_INCORRECT;\n     }}' for k in keys)
    return (tmpl.replace("{{NAME}}", m.name).replace("{{VERSION}}", m.version)
            .replace("{{MODULE_FILE}}", module_file_name(m)).replace("{{MODULE_HASH}}", m.version)
            .replace("{{FRAMEWORK_HASH}}", framework_hash(root)).replace("{{FIXED_LOTS}}", _fmt(fixed_lots))
            .replace("{{INPUTS}}", inputs).replace("{{CLASS}}", m.class_name).replace("{{SETPARAMS}}", sets)
            .replace("{{TF_ENUM}}", m.tf_enum).replace("{{OVERNIGHT}}", "true" if m.overnight else "false"))


def test_expert_name(m: Module) -> str:
    return f"GoldTest_{m.name}_{m.version}"


def set_file_text(params: dict[str, float], run_id: str, fixed_lots: float, probe: bool = False) -> str:
    """The tester's .set file (inputs of one run)."""
    lines = [f"RunId={run_id}", f"FixedLots={_fmt(fixed_lots)}", f"ProbeOnly={'true' if probe else 'false'}"]
    lines += [f"P_{k}={_fmt(v)}" for k, v in sorted(params.items())]
    return "\n".join(lines) + "\n"


def parse_params(spec: str | None, m: Module) -> dict[str, float]:
    """`k=v,k=v` -> the module's defaults with those values; every key must be a PARAMS key."""
    out = m.defaults()
    if not spec:
        return out
    for part in spec.split(","):
        if not part.strip():
            continue
        if "=" not in part:
            raise ValueError(f"--params: {part!r} is not key=value")
        k, v = (x.strip() for x in part.split("=", 1))
        if k not in m.params:
            raise ValueError(f"--params: {k!r} is not a PARAMS key of {m.name} ({sorted(m.params)})")
        out[k] = float(v)
    return out
