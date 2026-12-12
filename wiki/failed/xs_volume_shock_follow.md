# xs_volume_shock_follow

- **status**: rejected（2026-12-12、ゲート不合格: DSR 0.079、sign_flip p 0.238）
- **family**: other（注目度・出来高ショックのクロスセクション）
- **symbols / venue**: Hyperliquid perps のうち Binance 7 日平均出来高 ≥ $20M の銘柄（約 35 銘柄が建玉）、ドル中立ロング・ショート
- **created**: 2026-12-12 by run 20261212-100108
- **scanner signal that triggered it**: なし。`hypothesis: xs_volume_shock_follow gate-direct (unconfirmed)`（人間の判断 2026-12-12、外部レビュー第 3 回: explore e 6.3 < パイロット基準 10 なので confirm せずゲートへ直行）

## Hypothesis
出来高ショック = 直近 24h の Binance 出来高 ÷ 30 日平均日次出来高。上位 20% をロング、下位 20% をショート、7 日保有（事前登録の horizon / side = 7 日 follow）。
**相手方**: 過去 1 か月の注目バーストで買い、フローが枯れた後も持ち続ける後発の買い手（ショート側、explore では利益の約 8 割）。新しい情報フローに売り向かう参加者（ロング側）。
探索（2023-12〜2025-12、Binance 95 銘柄）: 7d follow t_day 3.15、Sharpe 2.24、3/3 年プラス、両レッグプラス（+16 / +97 bps）。ただしファクタースイープ 114 セルの最良セル（事後選択）。

## Test
- コード: `strategies/xs_volume_shock_follow.py`（仮説ファイルのスコアをそのまま使用、Binance 出来高、7 本の日次トランシェを各 7 日保有、グリッド 1 点）
- 期間: HL 1h 2026-05-26 → 2026-10-28、WFO 4 テスト窓（2026-06-26 以降を OOS として連結）
- コスト: HL taker + L2 スリッページ + 1 本遅延 + HL funding。N = 19（family `other` の過去試行 18 + 1）

## Result（`reports/backtests/xs_volume_shock_follow_20261212-100349.md`）
| 指標 | OOS (HL) |
|---|---|
| total return | +3.80%（年率 11.6%、年率ボラ 15.1%） |
| Sharpe | 0.80 |
| DSR | **0.079**（SR/bar 0.0086 vs SR0 0.0344）→ FAIL |
| sign_flip | **p 0.238** → FAIL |
| max DD | −7.15% |
| costs ×2 | +1.09%（PASS） |
| 窓の一貫性 | 3/4 プラス（+3.59 / +0.22 / +3.05 / −2.98%） |
| holdout 45 日 | +1.67%（PASS） |
| trades | 542、平均保有 238 本 |

長期履歴（参考、Binance 1h に HL コスト）: 2.49 年 +172%、Sharpe 2.38、DD −9.0%、6/6 窓プラス。
窓ごと: 2024-05〜 +10.6% / 2024-10〜 +18.6% / 2025-03〜 +35.4% / 2025-07〜 +31.2% / **2025-12〜 +9.9% / 2026-05〜 +6.4%**。
最後の 2 窓は仮説の探索期間（〜2025-12-11）より後 = 仮説にとって初めての未見データで、プラスは保ったが 5 か月あたり 30% 台 → 6〜10% に縮小。

## Decision & reason
不合格。HL の OOS は約 4 か月しかなく、Sharpe 0.8 では N=19 で DSR を越えられない（ランダム方向でも 24% の確率で同等以上）。
エッジ自体は Binance の未見期間でもプラスだったが、探索期間の強さ（事後選択の最良セル）から明らかに減衰している。HL では同期間の Binance（+6.4%）より弱い（+3.8%: HL の銘柄構成とコスト）。
ルールどおりパラメータ変更での再挑戦はしない。この仮説はキューで `gated` になり、今後 confirm もできない。
**再検討に値する条件**: HL データが 1 年以上たまり、同じファイル（未変更）の週次再評価で OOS Sharpe ≥ 1.5 が続く場合。姉妹定義（`xs_participation_shock`、`xs_attention_decay`、`xs_attention_composite`）は同じ因子なので別戦略にしない。

## Live notes
なし（paper に進んでいない）。
