# xs_funding_carry_neutral

- **status**: rejected
- **family**: funding_oi
- **symbols / venue**: Hyperliquid perps（funding 履歴がある約 67 銘柄）、ドル中立のロング・ショート
- **created**: 2026-12-06 by run 20261206-100307
- **scanner signal that triggered it**: funding_extreme（候補 19: XMR +188% APR、12: WLFI −922% APR など）

## Hypothesis
HL のファンディングが継続的に最も高い銘柄はレバロングが混んでいて、保有のために funding を払っている。最も低い銘柄はその逆。
上位 20% をショート、下位 20% をロングにし、ドル中立にすれば funding スプレッドを受け取れて、市場ベータは相殺される。
これは、方向リスクで DD −42% を出して却下された `funding_carry`（単方向）とは仮説が違う（ベータをヘッジしている）。
**相手方**: funding を払ってでも方向性エクスポージャーを持ちたい HL のレバ個人。HL の資本は分断されていて CEX アービトラージで閉じきらない、という前提。

事前チェック（`research/chk_fdiv.py hl`）: L/S の funding スプレッドは年率約 0.39。funding 収入は約 +8.7 bps/日、価格レッグはノイズ（|t|<1）。

## Test
- コード: `strategies/xs_funding_carry_neutral.py`
- 期間: 2026-05-20 → 2026-12-06（1h）、WFO 5 分割（OOS = 2026-06-29 以降）
- コスト: taker 4.5 bps + L2 スリッページ / 5 bps、1 本遅延、funding を計上
- グリッド: `smooth` ∈ {8, 24, 72} × `hold` ∈ {24, 72} × `q` = 0.2 → 6 試行

## Result（`reports/backtests/xs_funding_carry_neutral_20261206-100612.md`）
| 指標 | OOS |
|---|---|
| total return | +5.64%（年率 13.3%、ボラ 22.7%） |
| Sharpe | 0.666 |
| DSR | **0.319**（< 0.5 で FAIL） |
| max DD | −17.94% |
| trades | 811（勝率 51.3%、平均 +0.56 bps/trade） |

ウィンドウ別: −1.02% / **−11.26%** / +6.15% / +13.30%。不安定。
IS（全期間ベスト smooth=72, hold=72）: +9.2%、SR 0.84。**funding 収入 +6.78% に対してコスト 4.99%** で、キャリーの大半を手数料とスリッページが食う。

## Decision & reason
**FAIL（DSR 0.32）**。funding スプレッドは実在する（年率約 6〜7% 相当の受け取り）が、
(1) リバランスのコストでほぼ相殺される。(2) 価格レッグのノイズ（年率ボラ 23%）がキャリーより大きく、8–9 月に −11% の DD を出した。
また `xs_reversal_3d` の結果を見ると、高 funding 銘柄 ≒ 直近の勝ち組なので、両者のエクスポージャーは重なっている可能性がある。

**再検討の条件**: リバランス頻度を大きく下げる（ターンオーバー削減）、あるいは funding スプレッドが極端な銘柄だけにする（閾値型）。いずれも「パラメータの調整」ではなく、仮説を「低ターンオーバーのキャリー」に変えたものとして扱い、理由を書くこと。CEX の funding との差（HL−Binance）を XS で使う版は、事前チェックで funding +3.6 bps/日・価格 −8 bps/24h（t=−0.7）と、さらに弱かった。

## Live notes
—
