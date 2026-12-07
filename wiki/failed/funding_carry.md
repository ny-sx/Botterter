# funding_carry

- **status**: rejected
- **family**: funding_oi
- **symbols / venue**: Hyperliquid perps 全ユニバース（94 銘柄）、方向性あり（ヘッジなし）
- **created**: 2026-12-06（人間が手書きした、パイプライン疎通用のサンプル戦略）
- **scanner signal that triggered it**: なし（`funding_extreme` の仮説の原型）

## Hypothesis
HL の funding が極端なとき、混雑した側は高い funding を払っている。反対側に立てば funding を受け取れ、混雑の巻き戻しも取れる、という仮説。
エントリーは |年率 funding| > `entry_apr`、エグジットは `exit_apr` を下回るか符号が反転したとき。最大 5 銘柄、等ウェイト 1/5。

## Test
- コード: `strategies/funding_carry.py`
- 期間: 2026-05-20 → 2026-12-06（1h 足）。WFO は 5 分割。
- グリッド: `entry_apr` {0.5, 1, 2} × `exit_apr` {0.1, 0.3} × `smooth` {1, 8} → 12 試行。

## Result（`reports/backtests/funding_carry_20261206-102809.md`）
| 指標 | OOS |
|---|---|
| total return | **−63.8%**（年率 −90%） |
| Sharpe | −2.40 |
| DSR | 0.001 |
| max DD | **−73.7%** |
| trades | 458（勝率 44.8%、平均 −15.5 bps/trade） |

## Decision & reason
**FAIL**。funding を受け取っても、価格の逆行で大きく負ける。funding が極端な銘柄は値動きも極端で、混雑した側が正しい（トレンドが続く）ことも多い。逆張りで方向リスクを丸ごと抱える設計が根本的に悪い。

## 教訓（データ品質）
- HL の funding 履歴が 12 銘柄分しかない段階の試運転では、**+6.6% に見えた**。全銘柄がそろうと −63.8% になった。**データが不完全なまま結論を出さないこと**。
- 改善の方向（パラメータ調整ではなく仮説の変更）としては、ドル中立にする、価格リスクをヘッジする、などがある。ドル中立版は `xs_funding_carry_neutral` で検証済みで、これも FAIL（funding 収入がコストに食われた）。
