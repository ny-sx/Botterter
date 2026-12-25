"""Shared fixtures of the GOLD EA lane tests: a project tree in tmp, module files, a fake MT5 tester."""
from __future__ import annotations

import re
import shutil
from copy import deepcopy
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from botterter.fx.gold.mql import camel, framework_hash
from botterter.fx.gold.settings import limits_hash, load_gold_settings
from botterter.fx.gold.tester import LOG_DIR, TRADE_COLS, Launcher, read_text_any, weekdays

ROOT = Path(__file__).resolve().parents[1]


def make_root(tmp: Path) -> Path:
    root = tmp / "proj"
    (root / "config").mkdir(parents=True)
    shutil.copy(ROOT / "config" / "fx_gold_risk_limits.yaml", root / "config")
    for sub in ("Include", "Experts", "Scripts"):
        shutil.copytree(ROOT / "mql5" / sub / "Botterter" / "Gold", root / "mql5" / sub / "Botterter" / "Gold")
    (root / "strategies" / "gold").mkdir(parents=True)
    shutil.copy(ROOT / "strategies" / "gold" / "_template.mqh", root / "strategies" / "gold")
    (root / "research").mkdir()
    write_ideas(root, 0)
    return root


def write_ideas(root: Path, n: int) -> None:
    """The project's list of hypotheses with n GOLD ideas (and lines that are none)."""
    (root / "wiki").mkdir(exist_ok=True)
    (root / "wiki" / "hypotheses.md").write_text(
        "# Screened hypotheses\n\n- fx: 2026-12-21 | not gold\nthe `- gold:` lines are the GOLD ideas\n" +
        "".join(f"- gold: 2026-12-24 | idea {i} | dropped\n" for i in range(n)) + "- eq: 2026-12-20 | not gold\n",
        encoding="utf-8")


def module_text(name: str = "gold_ema_cross", slow_grid=(50, 100), body_extra: str = "") -> str:
    t = (ROOT / "strategies" / "gold" / "_template.mqh").read_text(encoding="utf-8")
    t = t.replace("NAME: gold_template", f"NAME: {name}").replace("CGoldTemplate", camel(name))
    t = re.sub(r"slow:\s*\{[^}]*\}", "slow: {default: %s, grid: [%s]}" % (slow_grid[0], ", ".join(map(str, slow_grid))),
               t, count=1)
    if body_extra:
        t = t.replace("#include <Botterter/Gold/Framework.mqh>", "#include <Botterter/Gold/Framework.mqh>\n" + body_extra)
    return t


def write_module(root: Path, name: str = "gold_ema_cross", **kw) -> Path:
    p = root / "strategies" / "gold" / f"{name}.mqh"
    p.write_text(module_text(name, **kw), encoding="utf-8")
    return p


# what the tests' figures were made for: the lane's first rules, not today's defaults
FIRST = {"symbol": "GOLD", "server_time": None, "holdout_days": 365,
         "tester": {"deposit": 100000, "fixed_lots": 0.10, "history_from": "2022-01-03"},
         "gate": {"required": None}, "budget": {"gates_per_run": 2},
         "forward": {"start_balance": 100000, "restart": False}}   # no terminal is restarted unless a test asks (a fake)


def gold_cfg(tmp: Path, root: Path, gold: dict | None = None, bridges: dict | None = None,
             install: bool = True) -> tuple[dict, dict]:
    mt5 = tmp / "MT5"
    mt5.mkdir(exist_ok=True)
    term, meta = mt5 / "terminal64.exe", mt5 / "MetaEditor64.exe"
    if install:
        term.write_text("", encoding="utf-8")
        meta.write_text("", encoding="utf-8")
    g = deepcopy(FIRST)
    g["tester"].update(terminal=str(term), metaeditor=str(meta), common_files=str(tmp / "common"))
    for k, v in (gold or {}).items():
        g[k] = {**g.get(k, {}), **v} if isinstance(v, dict) else v
    cfg = {"bridges": bridges or {}, "server_time": "ny_close", "gold": g}
    return cfg, load_gold_settings(cfg, root)


def synthetic_trades(from_d: date, to_d: date, edge_r: float, per_day: int = 2, seed: int = 0,
                     late_edge: float | None = None, late_from: date | None = None, sd: float = 1.0,
                     spread_cost: float = 30.0, risk: float = 1000.0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for d in weekdays(from_d, to_d):
        e = late_edge if (late_from is not None and d >= late_from) else edge_r
        for k in range(per_day):
            side = "buy" if k % 2 == 0 else "sell"
            r = float(rng.normal(e, sd))
            ot = datetime(d.year, d.month, d.day, 9 + 4 * k, 0, 0)
            rows.append({"run_id": "x", "module": "m", "version": "v", "magic": 78000, "position_id": len(rows) + 1,
                         "side": side, "lots": 0.1, "conviction": 1.0, "signal_time": ot,
                         "signal_bid": 2000.0, "signal_ask": 2000.3, "open_time": ot,
                         "open_price": 2000.3 if side == "buy" else 2000.0, "sl": 0.0, "tp": 0.0, "sl_dist": 5.0,
                         "risk_money": risk, "spread_cost": spread_cost, "close_time": ot + timedelta(minutes=30),
                         "close_price": 2001.0, "close_reason": "tp" if r > 0 else "sl", "profit": r * risk,
                         "commission": 0.0, "swap": 0.0, "net": r * risk, "r": r, "hold_min": 30.0})
    d = pd.DataFrame(rows, columns=TRADE_COLS)
    return d


def write_outputs(common: Path, run_id: str, version: str, root: Path, trades: pd.DataFrame, from_d: date,
                  to_d: date, tester_net: float | None = None, tester_trades: int | None = None,
                  ticks: int = 5000, build_hash: str | None = None, end: str = "1") -> None:
    d = Path(common) / LOG_DIR
    d.mkdir(parents=True, exist_ok=True)
    t = trades.copy()
    for c in ("signal_time", "open_time", "close_time"):
        t[c] = pd.to_datetime(t[c]).dt.strftime("%Y.%m.%d %H:%M:%S")
    t["run_id"] = run_id
    t.to_csv(d / f"{run_id}.csv", index=False)
    days = weekdays(from_d, to_d)
    (d / f"{run_id}_daily.csv").write_text("day,ticks\n" + "".join(f"{x:%Y.%m.%d},{ticks}\n" for x in days),
                                           encoding="utf-8")
    net = float(trades["net"].sum()) if len(trades) else 0.0
    kv = {"run_id": run_id, "module": "m", "version": version,
          "build_hash": build_hash or f"{version}/{framework_hash(root)}", "framework_version": "1",
          "limits_hash": limits_hash(root), "probe": "0", "days": str(len(days)), "trades": str(len(trades)),
          "net": f"{net:.2f}", "tester_net": f"{net if tester_net is None else tester_net:.2f}",
          "tester_trades": str(len(trades) if tester_trades is None else tester_trades), "violations": "0",
          "skip_spread": "3", "end": end}
    (d / f"{run_id}_summary.csv").write_text("key,value\n" + "".join(f"{k},{v}\n" for k, v in kv.items()),
                                             encoding="utf-8")


def write_agent_journal(term_dir: Path, expert: str, run_id: str, from_d: date, to_d: date, symbol: str,
                        real_from: date | None) -> None:
    """Append one run to the tester agent's journal as MT5 writes it (UTF-16 LE): the testing line, the RunId input
    and, when the broker has real ticks, "<symbol> : real ticks begin from"."""
    p = Path(term_dir) / "Tester" / "Agent-127.0.0.1-3000" / "logs" / "20261220.log"
    p.parent.mkdir(parents=True, exist_ok=True)
    old = read_text_any(p) if p.exists() else ""
    lines = [f"CS\t0\t10:00:00.000\tTester\t{symbol},M5: testing of Experts\\{expert} from {from_d:%Y.%m.%d} 00:00 to "
             f"{to_d:%Y.%m.%d} 00:00 started with inputs:",
             f"CS\t0\t10:00:00.000\tTester\t  RunId={run_id}"]
    if real_from is not None:
        lines.append(f"CS\t0\t10:00:01.000\tTicks\t{symbol} : real ticks begin from {real_from:%Y.%m.%d} 00:00:00")
    p.write_bytes(b"\xff\xfe" + (old + "\n".join(lines) + "\n").encode("utf-16-le"))


def parse_ini(ini: Path) -> dict:
    out = {}
    for line in Path(ini).read_text(encoding="utf-8").splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    return out


class FakeLauncher(Launcher):
    """MetaEditor and the tester terminal, faked: compile writes the .ex5; a run reads the ini and the .set and writes
    the framework's logs from trades_fn(params, from, to)."""

    def __init__(self, root: Path, common: Path, trades_fn=None, mode: str = "ok",
                 compile_out: str = "Result: 0 errors, 0 warnings, 1 ms elapsed", tester_net_delta: float = 0.0,
                 real_from: date | str | None = "window", symbol: str = "GOLD", fail_runs: int = 0,
                 compile_outs: list[str] | None = None):
        """real_from: the first day of real ticks the fake journal reports ("window" = the run's FromDate, None = no
        "real ticks begin" line, as when the broker has none)."""
        self.root, self.common = root, Path(common)
        self.real_from, self.symbol = real_from, symbol
        self.symbols, self.created, self.imported_files = [], [], []
        self.open, self.closed = [], 0             # the pids of the open tester terminal; how many close() ended
        self.trades_fn = trades_fn or (lambda p, f, t: synthetic_trades(f, t, 0.3))
        self.mode, self.compile_out, self.delta = mode, compile_out, tester_net_delta
        self.compiles, self.runs = [], []
        self.fail_runs = fail_runs                 # the first n runs: the tester agent never starts (no outputs)
        self.compile_outs = list(compile_outs or [])   # successive compile outputs before compile_out

    def compile(self, metaeditor, mq5, inc, log_path, timeout_s):
        if not Path(metaeditor).exists():
            from botterter.fx.gold.tester import TesterUnavailable

            raise TesterUnavailable(f"MetaEditor not found: {metaeditor}")
        self.compiles.append(Path(mq5))
        out = self.compile_outs.pop(0) if self.compile_outs else self.compile_out
        self.last_rc = 4 if not out else 1
        if re.search(r"Result:\s*0 errors", out):
            Path(mq5).with_suffix(".ex5").write_bytes(b"ex5")
        return out

    def run_terminal(self, terminal, ini, timeout_s):
        self.runs.append(Path(ini))
        if self.mode == "timeout":
            return "timeout"
        if self.mode == "no_output":          # the tester ran but the EA never wrote its logs
            return "ok"
        if "[StartUp]" in Path(ini).read_text(encoding="utf-8"):
            return self._import(Path(terminal).parent, parse_ini(ini))
        if self.fail_runs > 0:
            self.fail_runs -= 1
            logs = Path(terminal).parent / "Tester" / "logs"
            logs.mkdir(parents=True, exist_ok=True)
            now = datetime.now()
            with open(logs / f"{now:%Y%m%d}.log", "a", encoding="utf-8") as fh:
                fh.write(f"JI\t2\t{now:%H:%M:%S}.129\tCore 01\ttester agent authorization error\n")
            return "ok"
        c = parse_ini(ini)
        set_path = Path(terminal).parent / "MQL5" / "Profiles" / "Tester" / c["ExpertParameters"]
        inputs = dict(l.split("=", 1) for l in read_text_any(set_path).splitlines() if "=" in l)
        params = {k[2:]: float(v) for k, v in inputs.items() if k.startswith("P_")}
        version = re.search(r"_([0-9a-f]{12})\.ex5$", c["Expert"]).group(1)
        f = datetime.strptime(c["FromDate"], "%Y.%m.%d").date()
        t = datetime.strptime(c["ToDate"], "%Y.%m.%d").date() + timedelta(days=1)
        trades = self.trades_fn(params, f, t)
        net = float(trades["net"].sum()) if len(trades) else 0.0
        write_outputs(self.common, inputs["RunId"], version, self.root, trades, f, t, tester_net=net + self.delta)
        self.symbols.append(c.get("Symbol"))
        write_agent_journal(Path(terminal).parent, c["Expert"], inputs["RunId"], f, t, c.get("Symbol", self.symbol),
                            f if self.real_from == "window" else self.real_from)
        return "ok"

    def _import(self, term_dir: Path, c: dict) -> str:
        """GoldImportTicks.mq5, faked: reads the manifest and each day file's tick count, writes the result."""
        from botterter.fx.gold.history import IMPORT_DIR

        sp = term_dir / "MQL5" / "Presets" / c["ScriptParameters"]
        manifest = dict(l.split("=", 1) for l in read_text_any(sp).splitlines() if "=" in l)["Manifest"]
        d = self.common / IMPORT_DIR.replace("\\", "/")
        out = []
        for line in (d / manifest).read_text(encoding="ascii").splitlines():
            f = line.split("\t")
            if f[0] == "SYMBOL":
                self.created.append((f[1], f[2]))
            elif f[0] == "DAY":
                raw = (d / f[1]).read_bytes()
                n = int(np.frombuffer(raw[:4], "<i4")[0])
                ticks = np.frombuffer(raw[4:4 + 8 * n], "<i8")
                assert ticks[0] == int(f[2]) and ticks[-1] == int(f[3])
                self.imported_files.append(f[1])
                out.append(f"OK\t{f[1]}\t{n if self.mode != 'short_import' else n - 1}\t10")
        if self.mode != "no_end":
            out.append("END")
        (d / manifest.replace(".txt", ".result.txt")).write_text("\r\n".join(out) + "\r\n", encoding="ascii")
        return "ok"

    def pids(self, terminal):
        return list(self.open)

    def close(self, terminal, wait_s=60.0):
        n, self.open = len(self.open), []
        self.closed += n
        return n

    def free_mb(self):
        return float("inf")
