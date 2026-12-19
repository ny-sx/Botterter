# HL short-term leads (2026-12-19)

Forward watch of 116 factor-sweep tests (discovery/factor_watch.py): each is judged only on HL data after its registration (book on HL prices, HL taker costs and funding). False-alarm budget 6 per year across all tests. Only alarms are listed (other tests' forward results stay hidden from research). Alarmed tests run as paper leads `strategies/lead_*.py` (FAMILY hl_lead): never edit or gate those files; to trade a lead, write your own strategy for it and gate it (gate-direct).

| alarm | factor | horizon | side | forward n | mean net bps | statistic / threshold | watched since |
|---|---|---|---|---|---|---|---|
| - | none yet | | | | | | |
