"""The GOLD EA lane of the MT5 domain (human decision 2026-12-20, wiki/markets/gold_ea.md).

Agent-written MQL5 signal modules (strategies/gold/gold_<idea>.mqh) on a human-owned framework
(mql5/Include/Botterter/Gold/), tested in MT5's strategy tester on XM's real ticks (fx/gold/tester.py), gated once per
file version (fx/gold/gate.py), traded forward by one host EA on a KIWAMI demo account (fx/gold/forward.py) and, after
a human approval on Discord, built for the real account (a human loads it; the system never places real orders).
"""
