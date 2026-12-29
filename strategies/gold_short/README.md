# strategies/gold_short/: the short lane of the GOLD demo

Modules made for the market of now (human decision 2026-12-29, rule in `agents/rules/gold.md`, code in
`src/botterter/fx/gold/short.py`). On the demo only, at most 5 at a time, 13 weeks at most, never on the real account.
**Not for research runs: they do not read this folder.**

A module is written like one in `strategies/gold/` (its `_template.mqh`), as `gold_short_<idea>.mqh`, with these lines
added to the header before `PARAMS`:

```
SHORT: yes
SEEN: yes
WHY_NOW: 今この相場で効く理由と、いつもは効かない理由（日本語。人間が読む）
ENDS_WHEN: 何が起きたら終わりか。見て確かめられる形で（日本語）
ENDS_ON: 2027-02-26
```

`ENDS_ON` only where the reason ends on a day. Every parameter has one value in its grid: nothing chooses between them.

1. Write the reason and the end down before looking at any result, in the header and in `wiki/fx_gold/short_lane.md`.
2. `botterter fx gold lint` and `compile` as often as needed; `fx gold test` and `fx gold gate` refuse these files.
3. `botterter fx gold short add strategies/gold_short/<file>` on the operating PC, not during a GOLD research run: the one
   check of this file version. A version that fails stays out; a changed file is a new version and a new idea in the
   record, not another try at the same one.
4. The same day: the line it prints goes into `wiki/fx_gold/hidden_use.md`, the outcome into `wiki/fx_gold/short_lane.md`.
5. When `ENDS_WHEN` has happened: `botterter fx gold short end <name> --why <日本語>`.
