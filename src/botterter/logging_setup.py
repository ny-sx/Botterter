from __future__ import annotations

import logging
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

# False when the process has no console (botterterw.exe; cli._windowless_stdio sends stderr to logs/<command>.err.log):
# the log file is then the only handler, so the .err.log holds only what is not logged (tracebacks, warnings).
CONSOLE = True


def setup_logging(log_dir: Path, name: str, level: int = logging.INFO) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    root = logging.getLogger()
    root.setLevel(level)
    root.handlers.clear()
    fh = TimedRotatingFileHandler(log_dir / f"{name}.log", when="midnight", backupCount=14, encoding="utf-8")
    fh.setFormatter(fmt)
    root.addHandler(fh)
    if CONSOLE:
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        root.addHandler(sh)
    for noisy in ("ccxt", "urllib3", "asyncio"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
