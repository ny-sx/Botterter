# 引き継ぎ: 株と HL の相互取り入れ、収益を高める改善（2026-12-17 作成）

> **読み手**: 運用 PC で人間と対話している Claude Code。人間は「これを読んで実行して」とだけ伝えます。
> このファイルの手順を上から順に進めてください。**STOP** と書いた所では、必ず人間に結果を見せて OK をもらってから先へ進みます。
> 無人の研究エージェント（`botterter agent run`）はこのファイルを無視してください。
>
> **別件（2026-12-18）: MT5 / XM の FX ドメインの手順は `HANDOFF_FX.md` にあります。** このファイルの手順がすでに終わっているかは、末尾の「完了の条件」で人間に確認してください。
>
> **別件（2026-12-19）: 3 領域（HL・株・FX）の設計レビューと、それに基づく改修の手順は `HANDOFF_REVIEW.md` にあります。**

## 0. 何が起きたか

人間の依頼は「株と HL でお互い取り入れたほうがいい仕様」の提案を、**提案の順番どおりにすべて実装すること**でした。
コードだけの clone の PC（`data/` なし）で実装し、ブランチ `feat/cross-domain-adoptions` に push してあります。
- 実装のコミットは `4077c0f`（株 #1・#2）と `6799222`（残り）です。その後に、このファイルと小さな表示修正のコミット、既知の問題を直したコミットがあります。
- 開発 PC ではテストが 429 件すべて通りました。
- **実データではまだ一度も動かしていません。** それをこの PC で行います。

| 順 | 項目 | 主な場所 |
|---|---|---|
| 1 | 株 #1 本番の成績監視。alpha（SPY 連動分を除いたリターン）の CUSUM で、半減→退役→休眠。週次の再 gate | `ops/eq_monitor.py`, `ops/eq_runtime.py`, `equity/signals.py`, `equity/gate.revalidate` |
| 2 | 株 #2 独立レビュアー。`eqpilot` は、ファイルが変わった戦略と reject の戦略を拒否する | `agent/review.py`, `agents/prompts/reviewer_eq.md`, `ops/eq_discord.py` |
| 3 | HL #1 ファクター探査の前向き監視。アラームが出ると paper 専用の `strategies/lead_*.py`（FAMILY `hl_lead`）を作る | `discovery/factor_watch.py`, `discovery/hl_leads.py`, `ops/app.py` |
| 4 | HL #2 探査の拡張。約 35 ファクター、条件付きペア、BTC/ETH タイミング、BH の q による候補判定 | `discovery/factors.py` |
| 5 | HL #3 gate の新チェック `market_alpha`（BTC 連動分を除いた OOS 損益） | `backtest/gate.py`, `config/gate.yaml` の `alpha_check` |
| 6 | 株 #3 paper を alpha の逐次 e 値で判定 | `ops/eq_monitor.paper_sequential`, `config/moomoo_risk_limits.yaml` の `paper_seq_*` |
| 7 | 株 #4 約定コスト分析 → `reports/eq_tca.md` | `ops/tca.run_eq` |

詳しい説明は `wiki/methods/cross_domain_adoptions.md` にあります。CLAUDE.md にも追記しました。

開発中に見つけて直した既存のバグ（運用に効くもの）:
- 本番構成の株ランタイムが `sig_dir` 未指定のとき TypeError で落ちていました。
- もう動いていない株戦略の評価で落ちていました。
- HL の休眠の対象に、人間が Discord で止めた戦略も入っていました。
- HL の休眠メッセージが、registry が拒否する再 gate を勧めていました。

その後に直した既知の問題（4 つ目のコミット。詳しくは wiki ページの「Other fixes」）:
- レビュアーが研究用のデータ期限なしで動いていました（HL・株とも）。今は研究エージェントと同じ期限で動きます。
- Windows で、別のプロセスが開いているファイルへの置き換え（`os.replace`）が失敗することがありました。保存処理 22 か所すべてで、最大 5 秒再試行するようにしました。状態ファイル、シグナルファイル、Parquet が対象です。
  - コレクターの「累計エラー」の一部がこれだった可能性があります（未確認）。
- クロスセクションの screen、ファクター探査、前向き監視で、ポジションをゼロにする回の決済コストが計上されていませんでした（まれで、影響は小さい）。
- BTC/ETH タイミングの 0/1 特徴量を、値の種類の数から推測せず、明示するようにしました。
- レビュアーのプロンプトにあった `--dry-run` の説明の誤りを直しました。

その後の追加（5 つ目のコミット。人間の依頼「収益を高める改善のうち、このセッションで実装できるものを全て実装」）:

| 項目 | 中身 | 主な場所 |
|---|---|---|
| 執行レーン 段階1 | 実際の板（5 秒ごとの L2）と約定履歴の上で、指値を出し続けた場合をシミュレーションする。**計測のみで、取引はしない**。スプレッドの取り分、5 秒・60 秒・5 分後のマークアウト（不利な約定の度合い）、手数料後の損益をコイン×日で記録し、前向きの日だけで e-BH のリードを出す | `discovery/quote_sim.py`, `botterter quotesim`, `reports/quote_sim.md`, `wiki/methods/execution_lane.md` |
| 5 秒 L2 の対象を拡大 | 上場から 7 日以内のコインにも 5 秒 L2 を付ける（今までは出来高上位 20 だけ）。人間の判断「C」で、出来高 21〜50 位も 5 秒 L2 に加える（最良価格と 2 段目だけ保存） | `collectors/universe.py`, `collectors/hl_stream.py`, `config/settings.yaml` の `collect.hl_stream.l2_new_listings` / `l2_extra_n` / `l2_extra_depth` |
| キャリー計測 | ヘッジした HL ショートが受け取る funding、HL と Binance の funding 差のペア（固定ルール）。人間の判断（現物レッグ、2 つ目の取引所）の材料 | `discovery/carry.py`, `botterter carry`, `reports/carry.md`, `wiki/methods/carry.md` |
| 研究の向き | 研究エージェントのプロンプトに、HL 固有の情報（ポジション、TWAP、アドレス）、maker で取れるエッジ、計測レポートの使い方を追加 | `agents/prompts/research.md` |
| 戦略の現状 | Discord の戦略チャンネルに執行レーンのリードを表示 | `agent/strategy_status.py` |

毎日の bulk タスク（12:00）が、`newlistings` のあとに `quotesim` と `carry` を実行します。

## 1. 最初に読むもの

1. `CLAUDE.md`（自動で読み込まれます）。今回の追記は 5 か所です: Factor sweep の段落、HL forward watch、Execution lane / Carry、gate の Market alpha、Runtime layout の Equity lifecycle。
2. `wiki/methods/cross_domain_adoptions.md`、`wiki/methods/execution_lane.md`、`wiki/methods/carry.md`。

## 2. 手順

### Step 0: 安全確認

1. 状態を確認します: `git status`, `git branch --show-current`, `git log --oneline -5`。
   - 未コミットの変更があれば、何かを人間に確認します。`git reset --hard`、`git checkout -- .`、`git clean`、`git stash drop` は使わないでください。
2. 研究エージェントが動いていないことを確認します。
   - `schtasks /Query /TN botterter-agent /FO LIST` と `schtasks /Query /TN botterter-agent-eq /FO LIST` を実行し、状態が `Running` でないことを見ます。
   - 理由: 実行中のエージェントは、実行中に変わった保護ファイル（`src/` など）を元に戻します。
   - HL の実行は 04:00 と 16:00、株は 10:00 と 22:00 です。Claude Code の使用中は、新しい実行は待機します。

### Step 1: main にマージしてテストする

```powershell
git fetch origin
git switch main
git pull --ff-only origin main
git merge origin/feat/cross-domain-adoptions
.\.venv\Scripts\python.exe -m pytest -q
```
- 衝突したら次のように解決します。
  - `wiki/index.md`: 両方の行を残します。
  - それ以外: 内容を人間に見せて相談します。
- この PC の `.venv` に lightgbm などが揃っていることは、テストで確かめられます。
- 失敗するテストがあれば、全文を人間に見せます。以前は Windows のファイルロック（`os.replace` の PermissionError）でまれに落ちていましたが、今回の修正で起きないはずです。起きたら報告してください。
- **STOP**: テスト結果を見せ、main を push してよいか聞きます。OK が出たら `git push origin main` を実行します。

### Step 2: サービスを再起動する（管理者の PowerShell）

```powershell
nssm restart botterter-signals
nssm restart botterter-ops
nssm restart botterter-collector
```
- コレクターの再起動は、5 秒 L2 の対象を広げる設定（`l2_new_listings`、`l2_extra_n`、`l2_extra_depth`）を読み込むためです。
  - 再起動後のログ（`logs\` のコレクターのログ）に「universe v… (l2: …; reduced depth: 30 more)」が出ることを確認します。30 より少ないのは、出来高の下限を超えるコインが 50 未満のときで、正常です。
  - 注意: コレクターは「いつ上場したか」をプロセスの中だけで覚えています。再起動すると、その時点で上場 7 日以内のコインも「既存」扱いになり、出来高の下限未満なら収集から外れます（以前からの挙動です）。新規上場の直後は再起動を避けてください。
- 数分待ってから、次のログに新しいエラーが出ていないかを見ます。
  - `logs\ops_service.err.log`
  - `logs\signals_service.err.log`
  - `logs\` の ops のログ
- ops の新しい処理は 3 つです。毎分の監視ループに `check_factor_watch` が入り、`check_tca` は日次で株の分も書きます。株ランタイムの引け後の処理には、`paper_shortfall_alerts` と `monitor_live` が入ります。
- 管理者権限がなければ、人間にこの 2 行を実行してもらいます。

### Step 3: 実データで確認する → **STOP**（結果をまとめて人間に見せる）

1. **ファクター探査（HL #2）**: `.\.venv\Scripts\botterter.exe factors` を実行します。
   - セル数は以前の約 120 から大きく増えます。種類は single、conditional（条件付きペア）、timing（BTC/ETH のタイミング）です。
   - かかった秒数を記録します。毎日の bulk タスク（12:00）の所要時間が延びるためです。
   - `reports/factors.md` の候補（q ≤ 0.10）と、各セクションの上位を要約します。
2. **前向き監視（HL #1）**: `.\.venv\Scripts\botterter.exe factor-watch` を実行します。
   - 初回は、テストを登録するだけでアラームは出ないのが正常です。監視するのは登録後のデータだけです。
   - `state\discovery\factor_watch.json` の `tests` の件数と、`reports\factor_leads.md` を確認します。
   - 以後は毎日の bulk 更新が `factors` のあとにこれを実行します。アラームが出ると、HL の日報チャンネルへの通知と `strategies\lead_*.py` の自動生成（最大 3 本、paper のみ）が起きます。
3. **約定コスト分析（株 #4）**: `.\.venv\Scripts\botterter.exe tca` を実行します。
   - `reports\tca.md`（HL）と `reports\eq_tca.md`（株）の内容を確認します。
   - 通常アカウントからは live の台帳が読めないので、「読めません」と出ても正常です。本番用のファイルは ops サービスが毎日書きます。
   - 株の paper 約定（SIMULATE）は moomoo のシミュレーションなので、実際より有利に出る可能性があります。
4. **HL の gate（HL #3）**: `.\.venv\Scripts\botterter.exe registry` を実行し、paper / pilot / live の HL 戦略を一覧にします。
   - `config/gate.yaml` を変えたので、ルールのハッシュが変わりました。それ以前に合格した戦略は「judged under older rules」となり、**再 gate するまでパイロットにも承認にも進めません**。
   - 再 gate は `botterter backtest strategies/<name>.py` です。実行は記録に残り、不合格なら rejected になります。**人間の指示なしに実行しないでください。** 戦略ごとに再 gate するかを人間に聞きます。
   - 例外があります。`xs_volume_shock_follow`（人間の paper-only 例外）は、事前登録どおり 2027-01-15 以降の最初の研究実行で一度だけ再 gate します。今回の変更で前倒ししないでください。
   - live の HL ボットがあれば、週次の再検証に `market_alpha` が加わります。BTC の値動きに乗っているだけのボットは、不合格が Discord に届く可能性があります（自動では止まりません）。
5. **株のランタイム（株 #1・#3）**: 次の米国営業日の引け後（16:20 ET 以降の評価）に確認します。
   - 株チャンネルと `logs\` の ops のログに、エラーがないこと。特に「benchmark mark … failed」が出ていないこと。SPY の値は今は SIMULATE の評価でも記録され、paper の alpha に使われます。
   - 株ランタイムの状態ファイルは `secrets\runtime\eq_runtime.json` にあり、SYSTEM 専用です。**開かないでください**（`secrets/` は禁止）。
   - 株の paper 戦略があれば、承認の判定が alpha の e 値で出ること。例: 「逐次検定 e(エッジあり) …」。判定文は株チャンネルの承認依頼や停止の通知に出ます。paper の日数と建玉は `.\.venv\Scripts\botterter.exe eq paper` で見られます。
6. **株のレビュアー（株 #2）**: 次の株の研究実行（10:00 / 22:00）で、paper に上がった株戦略にレビューが付くかを確認します。
   - レポートは `eq-` で始まる名前で出ます。
   - 上がる戦略がなければ、確認は次の機会に持ち越します。
7. **執行レーン（段階1）**: `.\.venv\Scripts\botterter.exe quotesim` を実行します。
   - 初回は過去 14 日分を計測します（開発 PC の合成データでは、1 コイン×1 日×1 方針で約 0.35 秒でした。20 コイン×14 日×3 方針で数分の見込み）。かかった時間を記録します。
   - 出来高 21〜50 位のコインは、コレクターの再起動後から 5 秒 L2 が貯まり始めます。初回の計測には入らず、翌日以降に加わります。毎日の計測は 50 コインで 1 分前後の見込みです。
   - 初回に計測したセルはすべて「探索」扱いで、前向きの日は 0 が正常です。翌日以降の bulk タスクが 1 日ずつ前向きの日を足します。
   - `reports\quote_sim.md` を要約します: 計測できたコイン数、方針ごとのプールの損益、スプレッドの取り分（capture）と 60 秒後のマークアウト（mo60）の差が小さいコイン、方針ごとの取引 $1 あたりの注文回数（orders / $。1 を超えると HL の注文回数の枠が足りない）。
   - 1 日もコインが計測されなければ、`l2` の 5 秒データ（`data\l2\exchange=hyperliquid\`）があるかを確認します。
   - 1 日後に `data\l2` の 1 日分のサイズを、以前の日と比べます。上場直後のコインと 21〜50 位の分で、15〜20% 程度増えるのが見込みです（行数からの見積もり）。大きく違えば、実測値とディスクの空き容量を人間に伝えます。
8. **キャリー計測**: `.\.venv\Scripts\botterter.exe carry` を実行し、`reports\carry.md` を要約します。
   - A 表（ヘッジした HL ショート）: HL に現物がある BTC・ETH・SOL・HYPE の APR と、損益分岐の日数。
   - B 表（HL と Binance の funding 差）: 純損益が正のコイン数と、全体（Pooled）の年率。
   - どちらも計測です。取引には人間の判断が要ります（下の「人間の判断が必要なもの」）。

### Step 4: 後片付け

- 結果を人間に日本語で報告します。うまくいかなかったことも正直に書いてください。
- 人間の OK のあと、次を行います。
  - このファイル（`HANDOFF.md`）を削除するコミットを作って push する。
  - ブランチ `feat/cross-domain-adoptions` を削除する（ローカルとリモート）。

## 2.5 人間の判断が必要なもの（Claude は実行しない。人間に一覧で伝えるだけ）

収益を高める改善のうち、コードでは決められないものです。2026-12-17 に開発 PC で人間がすべて判断しました（各項目の「→」）。運用 PC では、判断済みであることを伝えるだけで構いません。
- **リファラルコード**（手数料 −4%、最初の $25M まで）と **HYPE のステーキング**（10 HYPE 超で手数料 −5%）。どちらもウォレットの操作です。
  → 2026-12-17 人間が判断：将来のアイデアとして残すだけ（着実に収益が出る仕組みを優先。今の取引高では月に数十セントの差）。手数料が月 $100 を超えたら見直します。
- **現物レッグ**（HL の現物−先物キャリー）を ops に入れるか。`reports/carry.md` の A 表が材料です。
  → 2026-12-17 人間が判断：見送り（将来のアイデア）。100 万円で試算すると平常の年で年 5.5 万円ほどで、HL Earn に置くだけとの差は年 2 万円前後でした。一方で ADL、急騰時の組み直し、取引所リスクへの対策が要ります。`carry` の計測は毎日続けます。
- **2 つ目の取引所**（Binance）の口座と API 取引。`reports/carry.md` の B 表が材料です。
  → 2026-12-17 人間が判断：見送り（将来のアイデア）。Binance の先物は人間が使えません。Binance の公開データは今まで通り使います。研究エージェントのプロンプトに「キャリーの仮説・戦略は書かない」と追記しました。
- **執行レーン 段階2**（小さな損失枠で実際に指値を出す bot）を作るか。`reports/quote_sim.md` にリードが出てからの判断です。設計の条件は `wiki/methods/execution_lane.md` にあります。
  → 2026-12-17 人間が判断：リードが出てから判断する（先に作らない）。判断材料として、シミュレーションに注文回数（1 日あたり、取引 $1 あたり）を追加しました。HL の注文回数の枠は「最初の 1 万回＋取引 $1 につき 1 回」なので、取引 $1 あたり 1 回を超える方針は、そのままでは段階 2 で枠が足りません。
- `collect.hl_stream.l2_top_n`（5 秒 L2 の対象、今は上位 20）を増やすか。計測できるコインが増える代わりに、ディスクの使用量が増えます。
  → 2026-12-17 人間が判断：案 C。上位 20 は 20 段のまま、21〜50 位を 2 段で 5 秒 L2 に追加しました（実装済み）。Step 3 の 7 でディスクの増え方を確認します。

## 3. 守ること

- 実際の注文、API キー、ウォレット、`secrets/` には触れません（CLAUDE.md ルール 2）。
- `config/risk_limits.yaml` と `config/moomoo_risk_limits.yaml` の値は人間が決めます。今回は新しいキーを足しただけです。
- `screen --confirm` / `--confirm-next`、gate の本実行（`backtest`、`eq backtest`）は、人間の指示なしに実行しません。
- append-only の記録（screens、confirmations、gate_calls、ledger events）を変えません。
- 自動生成された `strategies/lead_*.py`（`hl_lead`）と `strategies/eq/lead_*.py`（`eq_lead`）は、編集も gate もしません。

## 4. 完了の条件

- [ ] main にマージしてテストがすべて通り、人間の OK のあと push した
- [ ] signals と ops を再起動し、エラーがない
- [ ] `factors`、`factor-watch`、`tca` を実データで実行し、結果を人間に見せた
- [ ] paper 中の HL 戦略を再 gate するかどうか、人間が決めた
- [ ] 株ランタイムの引け後の処理（bench、paper の判定）を確認した
- [ ] collector を再起動し、`quotesim` と `carry` を実データで実行して、結果を人間に見せた
- [ ] 「人間の判断が必要なもの」を人間に伝えた
- [ ] `HANDOFF.md` を削除し、ブランチを片付けた
