# 引き継ぎ: GOLD EA レーン（2026-12-20 作成）

> **読み手**: 運用 PC で人間と対話している Claude Code。人間は「HANDOFF_GOLD.md を読んで実行して」とだけ伝えます。
> 手順を上から順に進めてください。**STOP** と書いた所では、必ず人間に結果を見せて OK をもらってから先へ進みます。
> 「人間の作業」と書いた所は、人間にやってもらいます。Claude は手順を案内するだけです。
> 無人の研究エージェント（`botterter agent run`）はこのファイルを無視してください。

## 0. 何が起きたか

人間は GOLD を長く裁量で取引しています。2026-12-20 の人間の決定で、FX ドメインに **GOLD 専用の EA 開発レーン**を足しました
（設計: `wiki/markets/gold_ea.md`）。毎日の研究で EA 候補を探す → MT5 のストラテジーテスターが XM の実ティックで判定する
（自動。できない時は人間に依頼）→ KIWAMI デモ口座のホスト EA でフォワード → 人間が承認したものだけ本番用にビルド →
**人間が**実口座の端末に載せる（システムは実注文しません）。

- 口座タイプは **KIWAMI極**（テスター・フォワード・本番）。スタイルは **M1〜M15 のスキャル〜デイトレ**、SL/TP 必須、日をまたがない。
- 研究は専用の実行（`botterter agent run --domain gold`、01:00 / 13:00）と専用の Discord チャンネル 2 つ。
- 人間が GOLD チャンネルに書いたコメントはボットが記録し、次の GOLD 研究が必ず読んで答えます。
- フォワードは KIWAMI デモ口座 **10 万円**、本番資金の想定も **10 万円**。

コードだけの clone の PC（MT5 も MetaEditor もない）で作り、ブランチ `feat/gold-ea-lane` に push しました。
- 開発 PC ではテストが 764 件すべて通りました（GOLD は `tests/test_fx_gold.py` 40 件、`tests/test_fx_gold_lane.py` 20 件）。テスターは偽物の端末とコンパイラで、
  ini・.set・ログの取り込み・タイムアウト・手動フォールバック・ジャーナルの照合を、ゲートは合成の取引リストで、
  フォワードは偽のブリッジの約定で確かめてあります。
- **MQL5 は一度もコンパイルしていません**（開発 PC にコンパイラがない）。最初のコンパイルでエラーが出るのは想定内です。
  エラーはこの PC で直してください（`mql5/` は人間所有なので、直す前に人間に見せて OK をもらう）。

| 部品 | 中身 | 場所 |
|---|---|---|
| フレームワーク（MQL5） | ロット計算、サーバー側 SL/TP、スプレッドガード、米指標の窓、日またぎ禁止、損失上限、キルスイッチ、実口座の拒否、取引ログ | `mql5/Include/Botterter/Gold/` |
| テンプレート | テスト用ラッパー（モジュール 1 本）、ホスト（複数本） | `mql5/Experts/Botterter/Gold/*.mq5.tmpl` |
| モジュール | エージェントが書く `strategies/gold/gold_<idea>.mqh`（見本 `_template.mqh`） | `src/botterter/fx/gold/mql.py`（lint と生成） |
| リスク上限 | 人間専用。全ビルドに `#define` とハッシュで埋め込む（**提案値。人間が確認**） | `config/fx_gold_risk_limits.yaml` |
| テスター | ポータブル端末 `C:/MT5/xm_gold_tester/` を CLI で動かす | `fx/gold/tester.py` |
| ゲート | グリッド全点を実ティックで → 期間をずらした検証 → 判定 | `fx/gold/gate.py`, `botterter fx gold gate` |
| フォワード | ホスト EA の生成・再コンパイル、日次評価、本番候補の質問 | `fx/gold/forward.py` |
| ワーカー | 15 分ごと: ジャーナル照合、ゲートのジョブ、ホスト、評価 | `botterter fx gold worker`（タスク `botterter-fx-gold-worker`） |
| Discord | `ops/gold_watch.py`、コメント取り込み、本番候補ボタン | `ops/discord_bot.py` |

## 1. 準備

### Step 0: 安全確認
1. `git status`、`git branch --show-current`、`git log --oneline -5` で状態を見ます。未コミットの変更があれば、それが何かを
   人間に確認します。`git reset --hard`、`git checkout -- .`、`git clean`、`git stash drop` は使わないでください。
2. 研究エージェントが動いていないことを確かめます: `schtasks /Query /TN botterter-agent /FO LIST`（`-eq`、`-fx` も）で
   状態が `Running` でないこと。実行中のエージェントは、実行中に変わった保護ファイル（`src/` など）を元に戻します。

### Step 1: main にマージしてテストする → **STOP**
```powershell
git fetch origin
git switch main
git pull --ff-only origin main
git merge origin/feat/gold-ea-lane
.\.venv\Scripts\python.exe -m pytest -q
```
- 衝突したら: `wiki/index.md` と `HANDOFF.md` は両方の行を残します。それ以外（`CLAUDE.md`、`src/` など）は内容を人間に見せて相談します。
- 失敗するテストがあれば、全文を人間に見せます。
- **STOP**: テスト結果を見せ、main を push してよいか聞きます。OK なら `git push origin main`。
- 続けて、管理者の PowerShell で `nssm restart botterter-ops`（GOLD の投稿とコメント取り込みの新しいコード。
  GOLD のチャンネルが secrets にない間は、GOLD の投稿は捨てられ、メッセージも読みません）。

### Step 2: 端末 2 つと KIWAMI デモ口座（人間の作業）→ **STOP**
1. XM で **KIWAMI極のデモ口座を 2 つ**開きます（どちらも JPY、レバレッジ 1000 倍）。
   - フォワード用: 入金 **100,000 円**。
   - テスター用: 入金額は何でも構いません（テスターの入金額は設定で 100,000 円に固定）。
2. MT5 をポータブルで 2 か所に入れます: `C:/MT5/xm_gold_tester/` と `C:/MT5/xm_gold_fwd/`（`terminal64.exe /portable` で起動、パスワード保存でログイン）。
3. テスター用の端末: **言語を English に**します（View → Languages → English。HTML 報告の項目名を読むため）。気配値表示は GOLD と USDJPY だけにします。
4. 両方の端末で、銘柄名が `GOLD` か `GOLD#` などかを確認します。`GOLD` 以外なら `config/fx.yaml` の `gold.symbol` を直します（人間の OK）。
5. フォワード用の端末で「アルゴリズム取引」をオンにし、ツール → オプション → エキスパートアドバイザで **DLL の使用は許可しない**ままにします。
6. **STOP**: 2 つの口座番号（伏せてよい）、銘柄名、`C:/MT5/xm_gold_*/terminal64.exe` と `MetaEditor64.exe` があることを人間と確認します。
   `config/fx.yaml` の `gold.tester.terminal` / `metaeditor` と `bridges.xm_gold_fwd.terminal` が実際の場所と一致しているかも見ます。

### Step 3: リスク上限の確認（人間の作業）→ **STOP**
`config/fx_gold_risk_limits.yaml` は提案値です（1 回のリスク 1%、同時リスク 3%、モジュールの日次損失 2%、口座の日次損失 5%、
停止ライン 50%、最大 0.10 ロット、スプレッドガード 3 倍 / 80 ポイント、米指標の前後 15 分、日次の手じまい 23:55（サーバー時刻）など）。
XM の GOLD の日次休止の時刻（サーバー時刻）を端末の銘柄仕様で確かめ、`daily_close_*` / `daily_open_*` を合わせます。
**STOP**: 人間が値を確認・修正して OK を出すまで先へ進みません。

## 2. コンパイルとテスター

### Step 4: コンパイル → **STOP**
```powershell
.venv\Scripts\botterter.exe fx gold lint strategies/gold/_template.mqh
copy strategies\gold\_template.mqh strategies\gold\gold_handoff_check.mqh
```
`gold_handoff_check.mqh` の NAME を `gold_handoff_check`、クラス名を `CGoldHandoffCheck` に書き換えてから:
```powershell
.venv\Scripts\botterter.exe fx gold lint strategies/gold/gold_handoff_check.mqh
.venv\Scripts\botterter.exe fx gold compile strategies/gold/gold_handoff_check.mqh
```
- `compiled 0 errors` が出れば OK。エラーなら `C:/MT5/xm_gold_tester/MQL5/Experts/Botterter/Gold/*.compile.log` を読み、
  `mql5/Include/Botterter/Gold/*.mqh` の修正案を作ります（**人間に見せて OK をもらってから直す**）。
- MetaEditor のログに `Result:` 行が出ない場合は、`/log` の扱いが違う可能性があります。`fx/gold/tester.py` の `Launcher.compile` を確認します。
- **STOP**: コンパイル結果を人間に見せます。

### Step 5: 実ティックがいつからあるか（probe）→ **STOP**
```powershell
.venv\Scripts\botterter.exe fx gold probe
```
初回はテスターが XM から実ティックをダウンロードするので時間がかかります（`gold.tester.timeout_min` 120 分）。
年ごとの「実ティックのある日の割合」が出ます。**ほぼ 100 % になる最初の月**を `config/fx.yaml` の `gold.tester.history_from` に
します（人間の OK）。ゲートは直近 365 日より前を 6 つの窓に分けるので、少なくとも 2〜3 年分は欲しいところです。
1 日のティック数の基準 `gold.tester.min_ticks_per_day`（2000）が GOLD に合っているかも、probe の結果を見て人間と決めます。
**STOP**: 結果を人間に見せます。

### Step 6: 1 か月のテストと突き合わせ → **STOP**
```powershell
.venv\Scripts\botterter.exe fx gold test strategies/gold/gold_handoff_check.mqh --from 2026-10-01 --to 2026-11-01
```
- 取引回数・純損益が出て、`WARNING: the trade log does not match the tester` が**出ない**こと
  （CSV の合計と、テスター自身の `TesterStatistics`・HTML 報告の純損益・取引回数が一致）。
- `C:/MT5/xm_gold_tester/reports/gold_<run>.htm` を開いて、数字が同じことを目でも確かめます。
- 「real-tick days」が 95 % 前後以上であること。
- テスター端末を手で開いたまま実行すると「terminal is open」で止まります（正しい動作）。
- **STOP**: 結果を人間に見せます。終わったら `strategies/gold/gold_handoff_check.mqh` は消します（git に入れない）。

## 3. フォワード

### Step 7: ブリッジとワーカーを登録し、ホストを載せる → **STOP**
```powershell
powershell -ExecutionPolicy Bypass -File scripts\install_fx_tasks.ps1 -Gold
```
（-Engine / -Lab を使っている場合は、同じ実行に付けます: `-Engine -Lab -Gold`。）
1. `.venv\Scripts\botterter.exe fx gold worker` を一度手で実行します。ゲート合格がまだないので、ホストは「0 modules」で
   `C:/MT5/xm_gold_fwd/MQL5/Experts/Botterter/Gold/GoldHostFwd.mq5` が作られコンパイルされます（ログを確認）。
2. **人間の作業**: フォワード用の端末で GOLD の M1 チャートを 1 枚開き、ナビゲーターの `Botterter/Gold/GoldHostFwd` を載せます。
   エキスパートタブに `botterter gold: ... live chart` が出ることを確認します。
3. **再コンパイルで読み直されるか**: `fx gold worker` がホストを作り直したとき（モジュールが加わったとき）、チャートの EA が
   自動で読み直されることを、最初の合格が出た時に確認します（エキスパートタブに再初期化の行が出る）。読み直されない場合は
   端末の再起動が必要です。その時は人間と相談します。
4. **約定の読み取り**: `.venv\Scripts\python.exe -c "from botterter.fx.client import FxBridge; from botterter.fx.settings import load_fx_settings; import time; b = FxBridge.from_cfg(load_fx_settings(), 'xm_gold_fwd'); t = int(time.time()) + 3*3600; print(len(b.deals(t - 7*86400, t)))"`
   がエラーなく数を返すこと（ブリッジの `POST /deals`）。
5. **キルスイッチ**: `.venv\Scripts\botterter.exe fx gold kill` → エキスパートタブに kill の行が出て EA が止まること →
   `.venv\Scripts\botterter.exe fx gold kill --off` → EA を載せ直す。
6. **STOP**: 1〜5 の結果を人間に見せます。

## 4. Discord と研究

### Step 8: Discord（人間の作業）→ **STOP**
1. Discord に GOLD 用のチャンネルを 2 つ作ります（日報・コメント用と、状況用）。
2. Developer Portal → Bot → **Message Content Intent をオン**にします（コメントを読むため）。
3. secrets に `DISCORD_CHANNEL_GOLD` と `DISCORD_CHANNEL_GOLD_STRATEGY` を入れ（`scripts/setup_secrets.ps1` の手順。Claude は secrets を読みません）、ops サービスを再起動します。
4. GOLD チャンネルに管理者が何か書くと ✅ が付き、`reports/fx_gold/comments.md` に出ること。
   （Intent がオフのままだと、alerts に「Message Content Intent がオフ」と出て、コメントなしで動きます。）
5. **STOP**: 人間と確認します。

### Step 9: GOLD 研究を 1 回、手で最後まで → **STOP**
```powershell
.venv\Scripts\botterter.exe agent run --domain gold
```
- 日報が `reports/fx_gold/daily/` にでき、GOLD チャンネルに投稿されること。コメントがあれば「コメントへの回答」があること。
- 研究中にワーカーが記録を書かないこと（`state/fx/gold/research.lock` が実行中だけある）。
- **STOP**: 日報を人間に見せ、毎日動かしてよいか確認します（Claude の利用枠を 1 日 2 回分使います）。OK なら:
```powershell
powershell -ExecutionPolicy Bypass -File scripts\install_agent_task.ps1 -Domain gold
```

## 完了の条件
- Step 4〜9 がすべて OK。`botterter-fx-gold-worker` と `botterter-agent-gold` のタスクが登録済み。
- 人間が決めること（後で）: 本番の置き場所（MetaQuotes VPS か運用 PC か）と読み取り専用の監視。最初の本番候補が出た時に決めます。
