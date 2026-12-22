"""The GOLD EA lane of the MT5 domain (human decision 2026-12-20, wiki/markets/gold_ea.md).

Agent-written MQL5 signal modules (strategies/gold/gold_<idea>.mqh) on a human-owned framework
(mql5/Include/Botterter/Gold/), tested in MT5's strategy tester on XM's real ticks (fx/gold/tester.py), gated once per
file version (fx/gold/gate.py), traded forward by one host EA on a KIWAMI demo account (fx/gold/forward.py) and, after
a human approval on Discord, built into the live host EA on the real account's own terminal by the worker
(fx/gold/live.py, since 2026-12-22; the EA trades, Python never sends an order or connects to the real account).
"""
