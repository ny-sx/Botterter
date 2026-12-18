# 引き継ぎ: MT5 / XM の FX ドメイン 段階1〜3（2026-12-18 作成）

> **読み手**: 運用 PC で人間と対話している Claude Code。人間は「HANDOFF_FX.md を読んで実行して」とだけ伝えます。
> 手順を上から順に進めてください。**STOP** と書いた所では、必ず人間に結果を見せて OK をもらってから先へ進みます。
> 「人間の作業」と書いた所は、人間にやってもらいます。Claude は手順を案内するだけです。
> 無人の研究エージェント（`botterter agent run`）はこのファイルを無視してください。

## 0. 何が起きたか

人間は MT5（ブローカーは XM Trading）でもボットを動かすことにしました。2026-12-18 の人間の決定は次のとおりです。
- ブローカーは XM。**この FX レーンは意図的にハイリスク・ハイリターン**です（HL と株の「着実な収益優先」の例外）。少額の口座（1 万円程度から）で、XM の高いレバレッジを使います。
- レバレッジは**商品ごとに動的に決めます**。戦略のエッジと、その商品のその時のボラティリティからフルケリーを計算します（段階3で実装）。XM の最大 1000 倍は上限の余裕にすぎません。
- 口座タイプ（スタンダードか KIWAMI極か）は、**両方のデモ口座でスプレッドを実測してから決めます**。
- XM が扱う**すべての商品が対象**です（FX、金属、エネルギー、株価指数・個別株・暗号資産の CFD）。
- **運用 PC は平日 24 時間動かします**。
- テストは XM の無料デモ口座で、たくさん取引して行います。
- （同じ日の追加決定）**1 つの口座で、複数の戦略をまとめて動かすエンジン**にします。常駐するエンジンがチャートを監視し、すべての戦略を 1 口座で売買し、資金はポートフォリオ・ケリーで配分します。戦略は**検証済みのコードだけ**（LLM は売買を決めない）、**本番も 1 口座**、**スイング・デイトレから先に**作り、スキャルピングは後です。

- （同じ日の追加決定）指標発表の前後でポジションを整理する、複数の時間足を使えるようにする、**段階2（FX の研究ループとゲート）を作る**。
- （同じ日の追加決定、案 A）**デモ口座を役割で 2 つに分けます**。本番想定の口座（約 1 万円）はゲート合格版と配線確認用の 2 本だけをポートフォリオ・ケリーで売買し、**実験室**の口座（約 100 万円）は、ゲート不合格の版、未検証の試作、総当たりの上位ルールから自動で作った戦略、M5〜M30 の短期戦略を、どれも同じ少額の固定サイズで売買します。実験室では新しいデータだけで戦略ごとに e 値を計算し、十分な証拠（e ≥ 20、20 日以上、30 取引以上）が出たら Discord で知らせ、その先は人間が決めます。

コードだけの clone の PC で段階1（データ収集と、デモ口座での発注テスト、コミット `bd2b815`）、段階3のエンジン（デモ口座のみ）、段階2（ルールの総当たり、FX のゲート、FX の研究エージェント）を作り、**main に push 済み**です。
- 開発 PC ではテストがすべて通りました（FX は `tests/test_fx.py`、`tests/test_fx_engine.py`、`tests/test_fx_gate.py`、`tests/test_fx_indicators.py`、`tests/test_fx_research.py`、`tests/test_fx_lab.py`）。エンジンは偽の MetaTrader5 で、売買・再起動・損失上限・口座停止・ストップ後の扱い・指標発表の前後の決済まで確かめてあります。ゲートは合成データで、本物のエッジを合格させ、エッジなし・未来の参照・短すぎる LOOKBACK を不合格にすることを確かめてあります。
- 本物の MetaTrader5 パッケージで、使う定数がコードの想定と一致すること、ターミナルが無くても bridge が落ちずにエラーを返すことは確かめました。
- **XM の実際のターミナルには一度もつないでいません。** それをこの PC で行います。XM の銘柄名、時刻の設定、約定方式（filling mode）は未確認です。

| 部品 | 中身 | 場所 |
|---|---|---|
| bridge | MT5 ターミナル 1 つにつき 1 プロセス。MetaTrader5 を読み込むのはここだけ。127.0.0.1 だけで待ち受け、**デモ口座以外への注文を拒否** | `src/botterter/fx/bridge.py`, `botterter fx bridge <名前>` |
| 収集 | 気配（10 秒ごと）、足（M1/H1/D1）、銘柄仕様（スワップ、銘柄ごとの最大レバレッジ）を lake へ | `fx/collect.py`, `botterter fx collect` → `fx_quotes`, `fx_bars`, `fx_symbols` |
| 時刻 | MT5 はサーバー時刻（XM は冬 UTC+2、夏 UTC+3）で返すので UTC に直す。ずれは自動で検知 | `fx/servertime.py`, `config/fx.yaml` の `server_time` |
| 長期データ | Dukascopy の bid/ask の足（約 55 銘柄の H1 を 2015 年から、10 銘柄の M1 を 2024 年から）。2 秒間隔で取得し、止まっても続きから再開 | `fx/dukascopy.py`, `botterter fx duka` → `fx_duka` |
| 確認 | `fx status`、`fx check`、`fx symbols`（→ `reports/fx_symbols.md`）、`fx demo-test` | `fx/cli.py` |
| エンジン（段階3） | `strategies/fx/` の全戦略を 1 つのデモ口座で売買。ポートフォリオ・ケリーで配分し、上限・損失上限は `config/fx_risk_limits.yaml`（人間専用）。今ある戦略 2 つ（`seed_*`）は配線確認用で、エッジはありません | `fx/engine.py`, `botterter fx engine` / `engine-status` |
| 経済指標カレンダー | MT5 の中で動く読み取り専用の MQL5 サービスがカレンダーをファイルに書き、エンジンは重要指標の前後でその通貨の銘柄を決済 | `mql5/BotterterCalendar.mq5`, `fx/calendar.py` → `fx_calendar` |
| テクニカル指標ライブラリ（段階2） | 古くから使われる手法を土台にする方針（人間の決定 2026-12-18）。移動平均・MACD・RSI・一目均衡表・パラボリック・ボリンジャー・三尊・三角保ち合い・ローソク足・セッション・通貨の強弱など約 60 種。どれも未来を参照しないことをテストで確認済み。ティック出来高も戦略に渡す | `fx/indicators.py`, `tests/test_fx_indicators.py` |
| ルールの総当たり（段階2） | 約 36 の古典的なルールを、単独と「上位足の方向に限る」「値動きの大きい / 小さい局面に限る」の組み合わせで、時間帯・曜日・月末、相関ペア、通貨の強弱とともに × 銘柄 × 時間足で検定。銘柄を持っているだけの値上がりは差し引く。リードが少ないのが普通。候補であって証拠ではない | `fx/sweep.py`, `botterter fx sweep` → `reports/fx_factors.md` |
| FX のゲート（段階2） | 戦略ファイル 1 版を約 12 年の過去データで判定（期間をずらした検証、XM 並みのスプレッドとスワップ、コスト 2 倍、直近 1 年は研究中に見えない）。合格した版だけがその Sharpe で配分され、不合格の版はエンジンが取引しない | `fx/gate.py`, `botterter fx backtest strategies/fx/<名前>.py` → `state/fx_registry.sqlite`, `reports/fx_backtests/` |
| FX の研究エージェント（段階2） | 毎日 07:00 と 19:00 に無人で戦略を書いてゲートにかけ、日報を FX 用の Discord チャンネルへ | `botterter agent run --domain fx`, `agents/prompts/research_fx.md`, `ops/fx_watch.py` |
| 実験室（デモ口座 2） | ゲートを通っていない版と `strategies/fx/lab/` の戦略を、2 つ目のデモ口座で同じ固定サイズで売買。日々の損益から e 値を計算し、アラームを Discord へ。総当たりの上位ルールは `strategies/fx/lab/sweep_*.py` として自動で作られ、期限が来ると消えます | `fx/lab.py`, `botterter fx engine --lane lab` / `engine-status --lane lab` / `fx lab` → `state/fx/lab/`, `reports/fx_lab.md` |
| タスク登録 | bridge と収集はログオン時に起動し、止まっても 5 分以内に再起動。Dukascopy は毎日 09:30（続けてルールの総当たり）。`-Engine` でエンジンも、`-Lab` で実験室のエンジンも。ターミナルが未インストールの bridge は警告して飛ばします | `scripts/install_fx_tasks.ps1` |

## 1. 最初に読むもの

1. `CLAUDE.md`（自動で読み込まれます）。「Third domain: MT5 / XM Trading」の 1 行が今回の追記です。
2. `wiki/markets/mt5.md`（設計、決定事項、確認すべき点）。
3. `config/fx.yaml`（ターミナルの場所、ポート、時刻の規則、Dukascopy の銘柄と価格の桁）。人間が持つファイルです。変えるときは人間の OK を取ります。

## 2. 手順

### Step 0: 安全確認

1. `git status`、`git branch --show-current`、`git log --oneline -5` で状態を確認します。
   - 未コミットの変更があれば、それが何かを人間に確認します。`git reset --hard`、`git checkout -- .`、`git clean`、`git stash drop` は使わないでください。
2. 研究エージェントが動いていないことを確認します（`schtasks /Query /TN botterter-agent /FO LIST`、`schtasks /Query /TN botterter-agent-eq /FO LIST`、登録済みなら `botterter-agent-fx` も、`Running` でない）。
   - 理由: 実行中のエージェントは、実行中に変わった保護ファイル（`src/`、`config/fx.yaml` など）を元に戻します。

### Step 1: 取り込んでテストする

```powershell
git pull --ff-only origin main
.\.venv\Scripts\python.exe -m pip install -e .[mt5]
.\.venv\Scripts\python.exe -m pytest -q tests/test_fx.py tests/test_fx_engine.py tests/test_fx_gate.py tests/test_fx_indicators.py tests/test_fx_research.py tests/test_fx_lab.py
.\.venv\Scripts\python.exe -m pytest -q
```
- 失敗するテストがあれば、全文を人間に見せます。
- FX の収集とエンジンは既存のサービスと独立して動きます。ただし ops サービスに FX の通知（`ops/fx_watch.py`）が入ったので、Step 10 で Discord のチャンネルを用意したあとに ops サービスを再起動します（それまでは FX の通知はログに残るだけです）。

### Step 2: デモ口座とターミナルの用意（人間の作業）

Claude は次の手順を人間に案内します。**XM のログイン ID やパスワードを、チャット・ファイル・コマンドに書かないでください。** パスワードはターミナルが保存します。
1. XM でデモ口座を 2 つ作る: **MT5**、**スタンダード**と **KIWAMI極**、口座通貨は**円**、レバレッジは**最大**。
2. XM の会員ページから MT5（PC 版）のインストーラーを入手し、**口座ごとに別のフォルダ**へ入れる。
   - `C:\MT5\xm_std_demo\`（スタンダード）と `C:\MT5\xm_kiwami_demo\`（KIWAMI極）。インストーラーの「設定」でフォルダを変えられます。
   - 別の場所に入れた場合は、`config/fx.yaml` の `bridges.*.terminal` を人間の OK のうえで直します。
3. それぞれを **portable モード**で起動する: `C:\MT5\xm_std_demo\terminal64.exe /portable`（KIWAMI 側も同様）。
4. 各ターミナルで次を行う。
   - デモ口座に「パスワードを保存」してログインする。
   - ツール > オプション > エキスパートアドバイザ（Tools > Options > Expert Advisors）で「**アルゴリズム取引を許可**」をオン。
   - 同じ画面の「チャート」タブで「**チャートの最大バー数**」を **Unlimited**（無制限）にする。
   - ツールバーの「アルゴリズム取引」ボタンが緑（オン）であること。
5. ターミナルは開いたままで構いません。bridge は同じ場所のターミナルが動いていればそれにつなぎ、なければ起動します。

### Step 3: 手動で最初の確認 → **STOP**

bridge を手で 1 つずつ起動して確かめます（タスク登録の前に。ポートが重なるため、確認が終わったら止めます）。
```powershell
Start-Process .\.venv\Scripts\botterter.exe -ArgumentList "fx","bridge","xm_std_demo" -PassThru   # 戻り値の Id を控える
.\.venv\Scripts\botterter.exe fx check --bridge xm_std_demo
.\.venv\Scripts\botterter.exe fx demo-test --bridge xm_std_demo
```
1. `fx check` の 1 行目: `DEMO account`、`terminal connected`、`algo trading on` であること。
   - `algo trading OFF` なら Step 2 の 4 をやり直してもらいます。
   - `DOWN - ... initialize(...)` なら、`config/fx.yaml` のパスと Step 2 を確認します。ログは `logs\fx_bridge_xm_std_demo.log` です。
2. `fx check` の 2 行目: サーバー時刻が `ok` であること。
   - **平日に `MISMATCH` が出たら**、表示された実測値（例 `UTC+3`）を人間に伝えます。直し方は `config/fx.yaml` の `server_time` です（`ny_close` = ニューヨーク + 7 時間、`eet` = ギリシャ時間、`fixed:+2` = 固定）。冬の今は `ny_close` も `eet` も UTC+2 なので、UTC+2 以外が出たら規則そのものが違います。人間の OK のうえで直します。
   - 土日は市場が閉まっているので判定できません。平日にやり直します。
3. `fx demo-test`: EURUSD を最小ロットで買い、5 秒後に決済します。期待する出力は次のとおりです。
   - 1 行目が `retcode 10009`（約定）。気配との差（points）、かかった時間、約定方式（filling）が出ます。
   - 2 行目の決済も `retcode 10009`。最後の行が `demo-test positions left: 0`。
   - **`EURUSD not found`** なら、銘柄名に接尾辞が付いています。`fx check` か MT5 の気配値表示で実際の名前を確かめ、`botterter fx demo-test <実際の名前> --bridge xm_std_demo` で試します。末尾の `# . + - _ !` 以外の接尾辞（例 `micro`）なら、`config/fx.yaml` の `symbols.suffixes` に足すことを人間に提案します。
   - 他の retcode（例 10030 = 約定方式の不一致、10018 = 市場が閉まっている、10027 = ターミナルのアルゴ取引がオフ）なら、出力の全文を人間に見せます。コードの直しが要るなら、人間の OK のうえで直し、テストを通してから main に push します。
4. 止める: `Stop-Process -Id <控えた Id>`。
5. `xm_kiwami_demo` でも 1〜4 を繰り返します。
6. **STOP**: 両口座の `fx check` と `fx demo-test` の結果を人間に見せます。
   - `demo-test` はデモ口座でも、確認に必要な回数だけ実行します（繰り返しループさせない）。

### Step 4: タスクを登録して常駐させる

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install_fx_tasks.ps1
Get-ScheduledTask botterter-fx-* | Start-ScheduledTask
```
- `botterter-fx-bridge-xm_std_demo`、`botterter-fx-bridge-xm_kiwami_demo`、`botterter-fx-collect`（ログオン時に起動、5 分ごとに生存確認）と `botterter-fx-duka`（毎日 09:30。取得のあとにルールの総当たり `fx sweep`）が登録されます。`Start-ScheduledTask` で Dukascopy の取得も今すぐ始まります（最大 3 時間）。
- 2〜3 分後に `.\.venv\Scripts\botterter.exe fx status` を実行し、次を確認します。
  - 両方の bridge が `DEMO account ... connected`。
  - `collector: ok`、銘柄数、`quotes` が数秒〜数十秒前、`server clock ... ok`。
  - `lake fx_quotes/...` の行が増えていく（最初の書き込みは約 5 分後）。
- ログ: `logs\fx_collect.log`、`logs\fx_bridge_<名前>.log`、`logs\fx_duka.log`。
- **人間の作業（Windows の設定）**: 再起動のあとも自動で動くよう、このユーザーの**自動ログオン**と、**スリープしない**電源設定にしてもらいます。
  - 自動ログオンは、パスワードがレジストリに保存されるという安全面の代償があります。やるかどうかは人間が決めます。方法の例: Sysinternals の Autologon、または `netplwiz`。
  - 自動ログオンしない場合は、PC の再起動後に人間がログオンするまで、FX の収集は止まります。

### Step 5: 1 時間ほど後: 銘柄の一覧 → **STOP**

```powershell
.\.venv\Scripts\botterter.exe fx symbols      # reports\fx_symbols.md を書く
.\.venv\Scripts\botterter.exe fx check
```
人間に次を要約して見せます。
1. 口座ごとの銘柄数と、資産クラスごとの数（forex / metal / energy / index / stock / crypto / commodity / other）。
   - XM の銘柄のフォルダ名（path）は未確認なので、クラス分けを推測で作ってあります。`other` が多い、または明らかな誤り（例: 指数が `other`）があれば、`fx_symbols` の `path` 列を見て原因を報告し、`config/fx.yaml` の `symbols.class_overrides` か `fx/symbols.py` のキーワードを直すことを人間に提案します。
2. クラスごとの最大レバレッジ（`fx check` の `instrument leverage` 行）。FX は 1:1000 近く、金属・指数・個別株は小さいはずです。
3. 2 つの口座で銘柄名が違うか（KIWAMI に接尾辞が付くなど）。違えば `symbols.suffixes` で揃えることを提案します（揃えないと、2 口座のスプレッド比較で同じ銘柄が結び付きません）。
4. 1 日後に、`data\fx_quotes\` の 1 日分のフォルダのサイズを見ます。全銘柄を 10 秒ごとに記録するので、量の見込みがありません。ディスクの空きと合わせて人間に伝え、多すぎれば `quotes.slow_classes` を増やすか、`symbols.exclude` で絞ることを提案します。

### Step 6: エンジンをデモ口座で動かす（段階3） → **STOP**

平日（市場が開いている時間）に行います。エンジンは `config/fx.yaml` の `engine.bridge`（`xm_std_demo`）の**デモ口座だけ**で売買します。
1. `reports\fx_symbols.md` で、配線確認用の戦略が使う銘柄が**この名前で**あるか確かめます: `EURUSD`、`USDJPY`、`GBPUSD`、`AUDUSD`、`EURGBP`。
   - 名前が違う（接尾辞など）と、その戦略は `symbols not at this broker` で止まります。`symbols.suffixes` で揃えることを人間に提案します（戦略ファイルの銘柄名は変えない）。
2. `config/fx_risk_limits.yaml` の値を人間に見せ、このままでよいか確認します（人間専用のファイルです。値の意味はファイル内のコメントにあります）。指標発表の前後の扱い（`event_*`: 重要度「高」の発表の 10 分前から 15 分後まで、その通貨の銘柄を決済）も含みます。
3. 経済指標カレンダーのサービスを入れます。MT5 の Python パッケージにはカレンダーの機能がないので、ターミナルの中で動く MQL5 の「サービス」が、カレンダーをファイルに書き出します（読むだけで、売買はしません）。
   - Claude: `mql5\BotterterCalendar.mq5` を、両方のターミナルの `MQL5\Services\` にコピーします（例 `C:\MT5\xm_std_demo\MQL5\Services\`）。
   - 人間（画面の操作）: ターミナルで F4（MetaEditor）→ `Services\BotterterCalendar.mq5` を開く → F7（コンパイル）。エラーが 0 であること。開発 PC にはコンパイラがないので、**これが最初のコンパイル**です。エラーが出たら全文を Claude に渡してください。
   - 人間: ターミナルのナビゲーター → サービス → BotterterCalendar を右クリック → サービスを追加 → OK。ターミナルを再起動しても自動で動きます。
   - 確認: 1 分以内に `MQL5\Files\botterter_calendar.tsv` ができること。冬時間では、米雇用統計（毎月第 1 金曜）の `time_server` がサーバー時刻 15:30 になっていること（UTC 13:30）。
   - サービスが動いていないと、エンジンは指標の扱いを**オフ**にして売買を続け、`engine-status` に `economic calendar missing` と出ます。
4. 1 回だけ動かします（bridge のタスクが動いていること）:
   ```powershell
   .\.venv\Scripts\botterter.exe fx engine --once
   .\.venv\Scripts\botterter.exe fx engine-status
   ```
   - `seed_trend_h4` は 4 銘柄、`seed_revert_m15` は UTC 12〜16 時だけ EURUSD と EURGBP を持ちます。時間外なら後者は 0 で正常です。
   - `engine-status` に、戦略ごとのケリー倍率、目標ロット、拒否された注文（`!` の行）、カレンダーの状態（`economic calendar on`）と次の重要指標が出ます。MT5 の画面でも、コメント `botterter:eng` のポジションにストップ（SL）が付いていることを確かめます。
   - 注文が拒否されたら（retcode が 10009 以外）、全文を人間に見せます。
5. もう一度 `fx engine --once` を実行し、**注文が増えない**（同じ足では何もしない）ことを確かめます。
6. **STOP**: 結果を人間に見せ、OK なら常駐させます:
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\install_fx_tasks.ps1 -Engine
   Start-ScheduledTask botterter-fx-engine
   ```
   - ログ: `logs\fx_engine.log`。記録: `state\fx\engine.sqlite`（決定、影の収益、注文、口座の推移）。
   - 口座が開始時の 20 % まで減ると、エンジンは全部を決済して止まります。再開は人間が決めたときだけ `botterter fx engine --resume` です。

### Step 7: XM の過去データ（backfill）

```powershell
.\.venv\Scripts\botterter.exe fx backfill --tf D1,H1
.\.venv\Scripts\botterter.exe fx backfill --tf M1
```
- 銘柄が多いので時間がかかります。バックグラウンドで実行し、終わったら書いた本数を人間に伝えます。
- ターミナルは過去データを要求されてからダウンロードするので、1 回目は少なく返ることがあります。翌日にもう一度実行すれば埋まります（重複は自動で除かれます）。

### Step 8: 翌日: Dukascopy と価格の桁の確認 → **STOP**

1. `logs\fx_duka.log` と `fx status` の `lake fx_duka` 行を確認します。
   - 開発 PC では、短い間隔で取得すると HTTP 503（拒否）が返りました。`stopped: ... 503` で止まっていても、翌日に続きから再開するので正常です。最初の一巡（約 55 銘柄 × 12 年）は数日かかります。毎日少しも進まない場合だけ人間に伝えます。
2. `fx_duka` と `fx_bars` の H1 が両方そろったら、`fx check` の `Dukascopy price scale vs XM` を確認します。
   - `WRONG SCALE` が出た銘柄は、`config/fx.yaml` の `dukascopy.instruments` の桁が違います。表示された比率（10 倍、0.1 倍など）を人間に見せ、OK のうえで直し、その銘柄の `data\fx_duka\tf=*\symbol=<銘柄>\` を消して取り直します。
   - 名前が XM と違う指数・商品（例 `USA500IDXUSD` と XM の S&P 500 CFD、`XAUUSD` と XM の金）は、`dukascopy.xm_map` に対応を書くと比較できます。`fx symbols` の一覧を見て、人間の OK のうえで足します。
   - この対応は段階2でも使います。戦略は XM の名前で書くので、対応がないと、金・指数・原油の戦略はゲートで過去データが見つからず `history` で不合格になります（FX の通貨ペアは名前が同じなので不要）。

### Step 9: 1 週間後: 口座タイプの判断材料とエンジンの様子 → **STOP**

- `botterter fx symbols` を実行し、`reports\fx_symbols.md` の「Measured spread, ... vs ...」の表を要約します。どちらの口座が何銘柄で安いか、中央値の比率、主要銘柄（USDJPY、EURUSD、GOLD、主要指数）のスプレッドです。
- 人間に、選択肢を **A スタンダード / B KIWAMI極** で、スプレッドの差（取引 1 回あたりの円）、ボーナスの有無（KIWAMI は対象外のはず。人間に確認してもらう）、スワップの違いと合わせて示し、推奨を 1 つ添えます。人間が決めたら、`wiki/markets/mt5.md` の「Human decisions」に日付つきで書いて push します。
- エンジンの 1 週間: `botterter fx engine-status` と `state\fx\engine.sqlite` の `orders`（気配との差 = 実際のコスト）、`events`（ストップ、停止、`event_window` = 指標発表での決済）、`marks`（口座の推移）を要約して人間に見せます。指標発表の前後で決済と建て直しが実際に起きたか、その費用（スプレッド）も報告します。拒否された注文やストップの発動が多ければ、原因を報告します。

### Step 10: 段階2: 研究ループを動かす → **STOP**

Dukascopy の H1 が主要銘柄で 4 年以上たまってから行います（ゲートは研究中に見えない直近 1 年に加えて 3 年以上の検証期間を求めます。最初の一巡には数日かかります）。
1. ルールの総当たりを 1 回手で実行します（毎日のタスクでも走ります）:
   ```powershell
   .\.venv\Scripts\botterter.exe fx sweep
   ```
   - `reports\fx_factors.md` の「Leads (N)」と、上位の行を人間に要約して見せます。リードは候補であって証拠ではありません。ゼロでも正常です（検定が約 6 万件あるので、リードには t 値でおよそ 5 が要ります）。
   - 所要時間も伝えます（開発 PC の見積もりでは 52 銘柄で数分。30 分を超えるようなら報告します）。
2. ゲートが動くことを確かめます（記録の残らない `--dry-run` だけ。記録する実行は研究エージェントに任せます）:
   ```powershell
   .\.venv\Scripts\botterter.exe fx backtest strategies/fx/seed_trend_h4.py --dry-run
   ```
   - 開発期間の成績、コストの注記（XM の実測スプレッドとスワップを使った銘柄）、`causality: ok`、`lookback: ok` が出ること。スワップが `NOT charged` なら、`fx_symbols` がまだ無いということです（収集が 6 時間ごとに書きます）。
3. **人間の作業**: Discord に FX 用のチャンネルを 2 つ作り（例: `fx` と `fx-strategy`）、その ID を ops サービスのシークレットに `DISCORD_CHANNEL_FX` と `DISCORD_CHANNEL_FX_STRATEGY` として足し、ops サービスを再起動します。**Claude は `secrets/` を読み書きしません。** 足し方が分からなければ、HL や株のチャンネル（`DISCORD_CHANNEL_EQUITY` など）と同じ場所・同じ書き方だと伝えます。
   - チャンネルが無い間、FX の通知（研究の日報、ゲートの結果、エンジンの口座停止・カレンダー停止・戦略の停止・エンジンの無応答）はログに残るだけで、HL や株のチャンネルには流れません。
4. **STOP**: 1〜3 の結果を人間に見せ、FX の研究エージェントを毎日動かしてよいか確認します（Claude の利用枠を 1 日 2 回分使います）。OK なら登録します:
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\install_agent_task.ps1 -Domain fx
   ```
   - 毎日 07:00 と 19:00（HL の 04:00 / 16:00、株の 10:00 / 22:00 の間）。3 つの研究は 1 つのロックを共有し、重なりません。
   - 研究エージェントが `strategies/fx/` と `strategies/fx/lab/` に書いた戦略は、1 時間以内に実験室の口座で取引されます（Step 10b）。ゲートに合格した版だけが本番想定の口座へ移ります。
   - 最初の回のあと、`reports\fx_daily\` の日報と Discord への投稿を人間と確認します。

### Step 10b: 実験室（デモ口座 2）を動かす → **STOP**

`config/fx.yaml` の `lab:` は設定済み（`lab.bridge: xm_lab_demo`）です。これにより、本番想定のエンジンはゲート合格版と `seed_*` だけを売買し、それ以外は実験室の口座が動き出すまでどこでも取引されません。
1. **人間の作業**: 本番想定の口座（`engine.bridge` = xm_std_demo）の残高が約 1 万円か確かめます。違えば、XM で約 1 万円のデモ口座を開き直してそのターミナルを `engine.bridge` に使います（どうするかは人間が決めます）。
2. **人間の作業**: XM でもう 1 つデモ口座を開きます（MT5、本番想定と同じ口座タイプ、JPY、最大レバレッジ、残高は約 100 万円）。Step 2 と同じ手順で `C:\MT5\xm_lab_demo\` に portable のターミナルを入れ、パスワードを保存してログインし、アルゴ取引をオン、チャートの最大バー数を無制限にします。ログイン情報は Claude に伝えないでください。カレンダーのサービスは不要です（実験室は本番想定のターミナルのカレンダーを読みます）。`config/fx.yaml` では `collect: false` なので、収集はこの口座を読みません。
3. タスクを登録し直し（ターミナルがあると bridge も登録されます）、平日に手で 1 回動かします:
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\install_fx_tasks.ps1 -Engine -Lab
   Get-ScheduledTask botterter-fx-bridge-xm_lab_demo | Start-ScheduledTask
   .\.venv\Scripts\botterter.exe fx check --bridge xm_lab_demo
   .\.venv\Scripts\botterter.exe fx engine --lane lab --once
   .\.venv\Scripts\botterter.exe fx engine-status --lane lab
   .\.venv\Scripts\botterter.exe fx engine-status
   ```
   - `fx check` で DEMO・接続・アルゴ取引オン。`engine-status --lane lab` に実験室の戦略（あれば）と「fixed x0.50」、本番想定の `engine-status` には `seed_*` とゲート合格版だけが出ること。
   - `-Lab` は常駐タスク `botterter-fx-engine-lab` を登録します（ログは `logs\fx_engine_lab.log`）。
4. 翌日の総当たりのあと、`strategies\fx\lab\sweep_*.py`（最大 20 本、git には入りません）ができて実験室で動いていることと、`.\.venv\Scripts\botterter.exe fx lab` の一覧を人間に見せます。
5. **STOP**: 1〜4 の結果を人間に見せます。実験室の判定（e ≥ 20 かつ 20 日以上・30 取引以上でアラーム、昇格は人間が決める）もあらためて伝えます。
   - 注意: XM はしばらく取引のないデモ口座を閉じることがあります。両エンジンは毎日取引しますが、bridge がログインできなくなったらまずそれを疑ってください。

### Step 11: 後片付け

- 結果を人間に日本語で報告します。うまくいかなかったことも正直に書いてください。
- 人間の OK のあと、このファイル（`HANDOFF_FX.md`）を削除し、`HANDOFF.md` の先頭にある `HANDOFF_FX.md` への 1 行も消して push します。
- 次は段階4（実口座）です。昇格の規則、コードの分離、実口座用の Windows ユーザーが要ります。設計は `wiki/markets/mt5.md` にあります。

## 3. 守ること

- **実口座には何もしません。** 実口座のターミナルを作らない、`config/fx.yaml` に実口座を足さない。bridge はデモ以外への注文を拒否しますが、それに頼らないでください。実弾は段階4で、人間の承認と新しいコードが要ります。
- XM のログイン情報、パスワード、`secrets/` には触れません（CLAUDE.md ルール 2）。
- `botterter fx demo-test` はデモ口座で、確認に必要な回数だけ実行します。
- `config/fx.yaml` は人間のファイルです。直すときは人間の OK を取ります（無人の研究エージェントは編集できません）。
- HL と株の無人の研究エージェントは FX を扱いません。FX の研究エージェント（`--domain fx`）は `strategies/fx/` に書いて `fx backtest` を実行しますが、`fx bridge`、`collect`、`backfill`、`duka`、`demo-test`、`engine`、`sweep` は実行しません。
- `config/fx_risk_limits.yaml` は人間専用です。Claude は値を提案するだけで、編集は人間の明示の指示があるときだけです。`fx engine --resume` も人間が決めたときだけ実行します。
- コードを直したら `tests/test_fx.py` と全テストを通し、人間の OK のあと main に push します。

## 4. 完了の条件

- [ ] main を取り込み、`pip install -e .[mt5]` のあとテストがすべて通った
- [ ] 人間が 2 つのデモ口座と 2 つの portable ターミナルを用意した
- [ ] 両口座で `fx check` が DEMO・接続・アルゴ取引オン・サーバー時刻 ok
- [ ] 両口座で `fx demo-test` が約定と決済まで通り、残りのポジションが 0
- [ ] タスクを登録し、`fx status` で bridge 2 つと collector が ok、lake に行が増えている
- [ ] 自動ログオンとスリープなしを、人間が決めて設定した（しない判断も可）
- [ ] `fx symbols` の結果（クラス分け、レバレッジ、銘柄名の違い、1 日のデータ量）を人間に見せた
- [ ] カレンダーのサービスを両ターミナルでコンパイルして追加し、`botterter_calendar.tsv` の時刻を確認した
- [ ] エンジンを `--once` で 2 回動かし（2 回目は注文なし）、人間の OK のあと常駐させた
- [ ] backfill を実行した
- [ ] Dukascopy の取得が進み、価格の桁を確認した
- [ ] 本番想定の口座が約 1 万円であることを人間が確かめた
- [ ] 人間が実験室のデモ口座（約 100 万円）とターミナルを用意し、`fx engine --lane lab --once` と `engine-status --lane lab` を確認した
- [ ] 1 週間のスプレッド比較で、人間が口座タイプを決めた。エンジンの 1 週間を報告した
- [ ] `fx sweep` と `fx backtest --dry-run` が動き、結果を人間に見せた
- [ ] 人間が FX 用の Discord チャンネルを作り、ops サービスを再起動した
- [ ] 人間の OK のあと、FX の研究エージェントのタスクを登録し、最初の日報を確認した
- [ ] `HANDOFF_FX.md` を削除した
