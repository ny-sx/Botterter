# GOLD アイデアの待ち行列（backlog）

人間の依頼（2026-12-21「私のフィードバックだけでなく、もっと積極的にいろいろな戦略をどんどんバックテストしましょう」）で作った、GOLD 研究ランが順に試すアイデアの一覧です。各ランは `untested` から先に取り、スクリーニングしたら状態を書き換え、思いついたアイデアを足します。詳細な数字は `wiki/hypotheses.md` の `gold:` 行に書きます。

状態: `untested` | `screened <日付> <結果の一言>` | `module <name>` | `dropped <理由>`

## gold_breakout
- 東京時間（アジア）レンジのロンドン寄りでのブレイク — module gold_asia_breakout（2025-07..2026-07 +13.3R、1日1回で回数不足）
- ロンドン / NY 寄り 30 分 ORB — screened 2026-12-21 -23R、failed（gold_session_orb）
- M15 の 4h / 8h ドンチャン抜け（H1 トレンド方向、スクイーズ条件つき） — screened 2026-12-21 ほぼゼロ、dropped
- 前日高値・安値の初回ブレイク（H4 / D1 トレンド方向のみ） — screened 2026-12-21 D1 トレンド方向 315回 +40R PF 1.23（2025H1 頼み、回数やや不足）、候補
- NR4 / NR7（前日の値幅が直近で最小）の翌日、当日レンジのブレイク — screened 2026-12-21 NR7 -17R、dropped
- M15 のボリンジャー幅が Keltner の内側に縮んだ後（スクイーズ）の放れ — screened 2026-12-21 -23R（H4 方向 +15R だが 2026H1 -20R）、dropped
- キリ番（$50 / $100）の明確な抜けの順張り — module gold_round_break（Python $50＋H4 トレンド 1,037回 +136R、全半期プラス、プラセボ -120R。テスター未実行）
- 月曜（週の始まり）の最初の数時間レンジのブレイク — untested

## gold_reversion
- 行き過ぎの逆張り（M5 / M15、EMA20 から k ATR） — screened 2026-12-21 -346R、dropped（トレンド方向のみ module gold_trend_overshoot、ゲート不合格）
- コメント #3 の M1+M5 RSI・乖離の逆張り — module gold_dual_rsi_fade（回数不足、閾値に敏感）
- 2h / 4h 高値・安値のダマシ（sweep）逆張り — screened 2026-12-21 -0.1R/回、dropped
- 東京時間の低ボラ帯でのセッション VWAP 乖離の逆張り — screened 2026-12-21 -312R、dropped
- ADX が低い（レンジ）ときだけの M5 ボリンジャー 2.5σ 逆張り — screened 2026-12-21（効率比 < 0.3）-229R、dropped
- 前日高値・安値での反発（日足レベルのダマシ） — screened 2026-12-21 -49R、dropped
- キリ番（$50 / $100）での最初のタッチの反発 — screened 2026-12-21 -134R、dropped（キリ番は守られるより抜ける）
- 東京時間の中でのレンジ上下限の逆張り（レンジ幅が狭い日だけ） — untested

## gold_session
- ロンドン PM フィックス（15:00 London）直前の動きに順張り — screened 2026-12-21 +20.7R / 359回、1日1回で単独では回数不足
- ロンドン AM フィックス（10:30 London）の前後の順張り / 逆張り — screened 2026-12-21 順張り -39R、逆張り -2R、dropped
- COMEX 寄り（8:20 NY）から 15〜30 分の値動きの順張り — screened 2026-12-21 15分 233回 +22R（1日0.36回）、PM フィックスと組み合わせる候補
- NY 引け前（サーバー 20:00〜23:00）のポジション整理の逆張り — screened 2026-12-21 -2〜-11R、dropped
- 金曜午後の週の値動きの手じまい（週の方向への逆張り） — screened 2026-12-21 -20R、dropped
- 時間帯ごとのドリフト（特定の時刻に入って一定時間持つだけ）の確認 — screened 2026-12-21 どの時刻も ±0.02R 以内、dropped
- 日足の窓（ブレイク明け）の逆張り — screened 2026-12-21 -60R、dropped
- 米重要指標の後の初動の順張り / 逆張り — screened 2026-12-21 不安定、dropped

## gold_trend
- M15 のトレンド方向への伸びの順張り — module gold_trend_extension（ゲート job 2 待ち）
- M5 で EMA20 への押し目（H1 トレンド方向） — screened 2026-12-21 -122R、failed（gold_trend_pullback）
- H1 トレンド方向に決まった時刻で入るだけ（基準線） — screened 2026-12-21 -0.01R/回、エッジなし
- 日中モメンタム: その日の始まりから NY 午後までの値動きの方向に、引けまで乗る（「最後の時間帯」効果） — screened 2026-12-21 -9R / +7.5R（回数少）、dropped
- ロンドン最初の 1 時間の方向に、その日の NY まで乗る — screened 2026-12-21 -28R、dropped
- M15 の Supertrend / Keltner の順張り（H4 フィルター） — screened 2026-12-21 Keltner +45R（gold_trend_extension と同系）
- M15 の EMA クロス（H4 トレンド方向のみ） — screened 2026-12-21 -61R、dropped

## gold_pattern
- M15 / H1 のインサイドバーの放れ — screened 2026-12-21 H1 -15R、dropped
- H1 の高値・安値の水準での包み足 — untested
- M5 の同じ向きの足が N 本続いた後の順張り / 逆張り — screened 2026-12-21 N=5 -216R / -366R、dropped
- 長いヒゲ（ピンバー）を出した M15 足の反対方向 — screened 2026-12-21 -78R、dropped

## gold_other
- ティックボリュームの急増した足の順張り / 逆張り — screened 2026-12-21 -33R / -111R、dropped
- スプレッドが広がった後（流動性の低下）の動き — untested
- ドル（EURUSD、USDJPY）が動いたのに金が動いていないときの追随 — untested（fx_duka の他通貨は 365 日前で切れるので期間が短い）

## 新しく足したアイデア（2026-12-21）
- キリ番ブレイクの派生: $100 と $50 が重なる水準だけ、ロンドン / NY 時間だけ、抜けた後のリテストで入る形 — untested
- 前日高値・安値ブレイク＋キリ番ブレイクを1つのモジュールにまとめて回数を増やす — untested
- ロンドン PM フィックス順張り＋COMEX 寄り 15 分順張りの組み合わせ（セッション系、1日1回ずつ） — untested
