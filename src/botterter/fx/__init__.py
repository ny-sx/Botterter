"""FX / CFD domain on MetaTrader 5 (broker: XM Trading), stage 1 = data only plus order-path tests on DEMO accounts.

Layout (wiki/markets/mt5.md):
- bridge.py   the only module that imports MetaTrader5: one local HTTP bridge per MT5 terminal (user session)
- client.py   HTTP client of a bridge (what every other process uses)
- servertime.py  MT5 server clock <-> UTC (MT5 reports server wall-clock time as if it were UTC)
- symbols.py  canonical names, asset classes, the include / exclude filter
- collect.py  quotes / bars / symbol specs -> the Parquet lake (fx_quotes, fx_bars, fx_symbols)
- dukascopy.py  long free history (bid / ask candles) -> data/fx_duka (the explore / confirm data)
"""
