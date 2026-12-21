# GOLD アイデアの待ち行列（backlog）

人間の依頼（2026-12-21「私のフィードバックだけでなく、もっと積極的にいろいろな戦略をどんどんバックテストしましょう」）で作った、GOLD 研究ランが順に試すアイデアの一覧です。各ランは `untested` から先に取り、スクリーニングしたら状態を書き換え、思いついたアイデアを足します。詳細な数字は `wiki/hypotheses.md` の `gold:` 行に書きます。

状態: `untested` | `screened <日付> <結果の一言>` | `module <name>` | `dropped <理由>`

## gold_breakout
- 東京時間（アジア）レンジのロンドン寄りでのブレイク — module gold_asia_breakout（2025-07..2026-07 +13.3R、1日1回で回数不足）
- ロンドン / NY 寄り 30 分 ORB — screened 2026-12-21 -23R、failed（gold_session_orb）
- M15 の 4h / 8h ドンチャン抜け（H1 トレンド方向、スクイーズ条件つき） — screened 2026-12-21 ほぼゼロ、dropped
- 前日高値・安値の初回ブレイク（H4 / D1 トレンド方向のみ） — untested
- NR4 / NR7（前日の値幅が直近で最小）の翌日、当日レンジのブレイク — untested
- M15 のボリンジャー幅が Keltner の内側に縮んだ後（スクイーズ）の放れ — untested
- キリ番（$50 / $100）の明確な抜けとリテスト — untested
- 月曜（週の始まり）の最初の数時間レンジのブレイク — untested

## gold_reversion
- 行き過ぎの逆張り（M5 / M15、EMA20 から k ATR） — screened 2026-12-21 -346R、dropped（トレンド方向のみ module gold_trend_overshoot、ゲート不合格）
- コメント #3 の M1+M5 RSI・乖離の逆張り — module gold_dual_rsi_fade（回数不足、閾値に敏感）
- 2h / 4h 高値・安値のダマシ（sweep）逆張り — screened 2026-12-21 -0.1R/回、dropped
- 東京時間の低ボラ帯でのセッション VWAP 乖離の逆張り — untested
- ADX が低い（レンジ）ときだけの M5 ボリンジャー 2.5σ 逆張り — untested
- 前日高値・安値での反発（日足レベルのダマシ） — untested
- キリ番（$50 / $100）での最初のタッチの反発 — untested
- 東京時間の中でのレンジ上下限の逆張り（レンジ幅が狭い日だけ） — untested

## gold_session
- ロンドン PM フィックス（15:00 London）直前の動きに順張り — screened 2026-12-21 +20.7R / 359回、1日1回で単独では回数不足
- ロンドン AM フィックス（10:30 London）の前後の順張り / 逆張り — untested
- COMEX 寄り（8:20 NY）から 15〜30 分の値動きの順張り — untested
- NY 引け前（サーバー 21:00〜23:00）のポジション整理の逆張り — untested
- 金曜午後の週の値動きの手じまい（週の方向への逆張り） — untested
- 時間帯ごとのドリフト（特定の時刻に入って一定時間持つだけ）の確認 — untested
- 日足の窓（ブレイク明け）の逆張り — screened 2026-12-21 -60R、dropped
- 米重要指標の後の初動の順張り / 逆張り — screened 2026-12-21 不安定、dropped

## gold_trend
- M15 のトレンド方向への伸びの順張り — module gold_trend_extension（ゲート job 2 待ち）
- M5 で EMA20 への押し目（H1 トレンド方向） — screened 2026-12-21 -122R、failed（gold_trend_pullback）
- H1 トレンド方向に決まった時刻で入るだけ（基準線） — screened 2026-12-21 -0.01R/回、エッジなし
- 日中モメンタム: その日の始まりから NY 午後までの値動きの方向に、引けまで乗る（「最後の時間帯」効果） — untested
- ロンドン最初の 1 時間の方向に、その日の NY まで乗る — untested
- M15 の Supertrend / Keltner の順張り（H4 フィルター） — untested
- M15 の EMA クロス（H4 トレンド方向のみ） — untested

## gold_pattern
- M15 / H1 のインサイドバーの放れ — untested
- H1 の高値・安値の水準での包み足 — untested
- M5 の同じ向きの足が N 本続いた後の順張り / 逆張り — untested
- 長いヒゲ（ピンバー）を出した M15 足の反対方向 — untested

## gold_other
- ティックボリュームの急増した足の順張り / 逆張り — untested
- スプレッドが広がった後（流動性の低下）の動き — untested
- ドル（EURUSD、USDJPY）が動いたのに金が動いていないときの追随 — untested（fx_duka の他通貨は 365 日前で切れるので期間が短い）
