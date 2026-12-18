"""Symbol names and asset classes of the MT5 domain.

`mt5_symbol` is the broker's name in one account (XM may add a suffix per account type); `symbol` (canonical) drops
that suffix so the same instrument has one name across accounts and in research. The asset class comes from the
symbol's path in the terminal (`Forex\\Majors\\EURUSD`, ...), its base currency and MT5's calculation mode; XM's
paths are not verified yet, so `botterter fx symbols` prints the result and config/fx.yaml `symbols.class_overrides`
fixes single names.
"""
from __future__ import annotations

from fnmatch import fnmatchcase

CLASSES = ("forex", "metal", "energy", "index", "stock", "crypto", "commodity", "other")
_METAL_CODES = {"XAU", "XAG", "XPT", "XPD"}
_METAL_NAMES = {"GOLD", "SILVER", "PLATINUM", "PALLADIUM"}
# first match wins (crypto before forex: crypto CFDs may use the forex calculation mode)
_PATH_KEYWORDS: list[tuple[str, tuple[str, ...]]] = [
    ("crypto", ("crypto",)),
    ("stock", ("stock", "share", "equit")),
    ("index", ("indic", "index", "indices")),
    ("metal", ("metal", "precious", "gold", "silver")),
    ("energy", ("energ", "oil", "gas")),
    ("commodity", ("commod", "agri", "soft")),
    ("forex", ("forex", "currenc")),
]
_FOREX_CALC_MODES = (0, 5)          # SYMBOL_CALC_MODE_FOREX, SYMBOL_CALC_MODE_FOREX_NO_LEVERAGE
_TRAILING = "#.+-_!"
CURRENCIES = frozenset({"USD", "EUR", "JPY", "GBP", "CHF", "AUD", "CAD", "NZD", "MXN", "ZAR", "TRY", "SGD", "NOK", "SEK",
                        "PLN", "HUF", "HKD", "CNH", "DKK", "CZK", "ILS", "THB", "RUB"})


def fx_pair(name: str) -> tuple[str, str] | None:
    """(base, quote) of a currency pair's canonical name (EURUSD -> EUR, USD); None for anything else."""
    s = name.upper()
    if len(s) == 6 and s[:3] in CURRENCIES and s[3:] in CURRENCIES:
        return s[:3], s[3:]
    return None


def canonical(mt5_symbol: str, suffixes: tuple[str, ...] | list[str] = ()) -> str:
    s = mt5_symbol
    for suf in sorted(suffixes, key=len, reverse=True):
        if suf and s.endswith(suf) and len(s) > len(suf):
            s = s[: -len(suf)]
            break
    return s.rstrip(_TRAILING) or mt5_symbol


def asset_class(name: str, path: str = "", calc_mode: int | None = None, currency_base: str = "",
                overrides: dict[str, str] | None = None) -> str:
    if overrides and name in overrides:
        return overrides[name]
    nm, base = name.upper(), (currency_base or "").upper()
    if base in _METAL_CODES or nm[:3] in _METAL_CODES or canonical(nm) in _METAL_NAMES:
        return "metal"
    p = (path or "").lower()
    for cls, keys in _PATH_KEYWORDS:
        if any(k in p for k in keys):
            return cls
    if calc_mode in _FOREX_CALC_MODES:
        return "forex"
    return "other"


def is_selected(name: str, include: list[str], exclude: list[str]) -> bool:
    return any(fnmatchcase(name, p) for p in include) and not any(fnmatchcase(name, p) for p in exclude)
