"""Mapping between canonical coin names (Hyperliquid naming) and other venues' markets."""
from __future__ import annotations


def candidate_bases(coin: str) -> list[str]:
    """Possible base-asset names on CEXs for a Hyperliquid coin.

    Hyperliquid prefixes 1000x contracts with 'k' (kPEPE = 1000 PEPE); Binance/Bybit use '1000PEPE'.
    """
    cands = [coin]
    if len(coin) > 1 and coin[0] == "k" and coin[1:].isupper():
        cands = ["1000" + coin[1:], coin[1:], coin]
    return cands


def linear_usdt_symbol(base: str) -> str:
    """ccxt unified symbol of a USDT-margined perpetual."""
    return f"{base}/USDT:USDT"


def prices_match(a: float | None, b: float | None, max_mismatch: float) -> bool:
    if not a or not b or a <= 0 or b <= 0:
        return False
    return abs(a / b - 1.0) <= max_mismatch


def resolve_reference_symbols(
    hl_marks: dict[str, float],
    ref_markets: dict[str, dict],
    ref_marks: dict[str, float],
    max_mismatch: float,
) -> dict[str, str]:
    """Map canonical coin -> ccxt symbol on a reference venue.

    A candidate is accepted only if it is an active linear USDT perp and its mark price agrees with
    Hyperliquid's (protects against same-ticker-different-asset and 1000x scale mismatches).
    """
    out: dict[str, str] = {}
    for coin, hl_px in hl_marks.items():
        for base in candidate_bases(coin):
            sym = linear_usdt_symbol(base)
            m = ref_markets.get(sym)
            if not m or not m.get("active", True):
                continue
            if prices_match(hl_px, ref_marks.get(sym), max_mismatch):
                out[coin] = sym
                break
    return out
