# 引き継ぎ: 運用PC 常駐プログラムの軽量化（2026-12-20 作成）

> **読み手**: 運用 PC で人間と対話している Claude Code。人間は「これを読んで実行して」とだけ伝えます。
> 上から順に進めてください。**STOP** と書いた所では、必ず人間に結果を見せて OK をもらってから先へ進みます。
> 無人の研究エージェント（`botterter agent run`）はこのファイルを無視してください。

## 0. 何が起きたか

- 運用 PC（RAM 16 GB）で常駐プログラムがメモリを逼迫しています。2026-12-19 には MT5 端末 2 台がページングし、quotes / bars が欠けました（`wiki/research_log.md`）。
- 開発 PC（データもサービスもない clone）で、人間の指示「**計測から入る**」「**集めるデータ・取引・判定を変えない改修だけ**」に沿って作業しました。挙動が変わる案は実装せず、計測結果と一緒に人間が 1 件ずつ判断します（下の「要判断」）。
- 2 段階です。
  - **段階A（計測、main に入っています）**: 約 24 時間のベースラインを取ります。挙動は変わりません。
  - **段階B（軽量化、ブランチ `perf/memory-light`）**: ベースラインを取り終えてから main にマージし、同じ計測で前後を比べます（下の「段階B」）。
- 開発 PC での実測（28 スレッド）: numpy・pandas・pyarrow・duckdb を読み込んだ Python 1 つのコミット（確保済みメモリ）は既定で 807 MB、`OPENBLAS_NUM_THREADS=1` で 67 MB。作業セットはどちらも約 100 MB です。常駐 Python は約 8 個あります。
- 開発 PC での確認: origin/main 26c9e56（2026-12-20 の全体クリーンアップ後）の上で全テスト通過（段階A まで 778 件、段階B まで 813 件）。

## 段階A: ベースラインを取る

### Step A0: 安全確認
1. `git status`, `git branch --show-current`, `git log --oneline -5`。未コミットの変更があれば何かを人間に確認します。`git reset --hard`、`git checkout -- .`、`git clean`、`git stash drop` は使わないでください。
2. 研究エージェントが動いていないこと: `schtasks /Query /TN botterter-agent /FO LIST`、`botterter-agent-eq`、`botterter-agent-fx`、`botterter-agent-gold` が `Running` でないこと（実行中のエージェントは `src/` などの変更を元に戻します）。

### Step A1: pull してテスト
```powershell
git switch main
git pull --ff-only origin main
.\.venv\Scripts\python.exe -m pytest -q
```
- 失敗するテストがあれば全文を人間に見せます。

### Step A2: 常駐プロセスを再起動（管理者の PowerShell）
状態ファイルに `mem` 欄を書くコードを読み込ませるためです。
```powershell
nssm restart botterter-collector
nssm restart botterter-signals
Get-ScheduledTask botterter-fx-engine, botterter-fx-engine-lab -ErrorAction SilentlyContinue | ForEach-Object { Stop-ScheduledTask -InputObject $_; Start-ScheduledTask -InputObject $_ }
```
- コレクターは「いつ上場したか」をプロセス内だけで覚えています。新規上場の直後なら、再起動を少し待ちます（以前からの注意）。
- ops は段階A で変わらないので再起動不要です。
- 数分後に `.\.venv\Scripts\botterter.exe status` に `memory: ws ... private ...` の行、`botterter fx engine-status` に `engine process memory:` の行が出ることを確認します。

### Step A3: 24 時間の計測を始める（管理者の PowerShell、ウィンドウを開いたまま）
```powershell
powershell -ExecutionPolicy Bypass -File scripts\mem_watch.ps1 -Hours 24
```
- 5 分ごとに 1 行の要約（コミット / 上限 / 空き / botterter の合計）が出ます。`logs\mem_watch_<日時>.csv` に記録されます。
- 管理者でないと、サービス（collect / signals / ops）のプロセスにラベルが付きません。
- 計測中もいつもどおり使って構いません（研究エージェント、bulk、fx duka + sweep もいつもどおり動かすのがベースラインです）。
- GOLD EA レーン（2026-12-20 に main へ。`-Gold` で forward 端末 `xm_gold_fwd` のブリッジと worker、worker が必要なときだけ起動するテスター端末）は MT5 端末を増やします。段階A・B の計測中はその導入状態を変えないでください。変えたら人間に伝え、その 24 時間は比較に使いません。端末は mem_watch でフォルダ名ごとに分かれて見えます。
- 2026-12-20 から、Discord で autofix の **Merge** を押すと main の push と collector / signals / ops / FX 常駐タスクの再起動が自動で行われます（`ops/post_merge.py`）。再起動されたプロセスの生涯ピーク（`mem` 欄）はそこから数え直しになり、FX タスクの再起動直後は一時的に重くなります。計測中に Merge があったら時刻を控え、Step A4 で人間に伝えます（計測中に Merge を控えるかは人間が決めます）。

### Step A4: 24 時間後にまとめる → **STOP**（人間に見せる）
1. `powershell -ExecutionPolicy Bypass -File scripts\mem_watch.ps1 -Summarize logs\mem_watch_<日時>.csv` の出力（ラベルごとのプライベートと作業セットの中央値・最大、システムのコミット最大と上限、空きメモリの最小）。
2. 各プロセスの生涯ピーク（5 分おきの計測では見えない短いピーク）:
   - 収集: `.\.venv\Scripts\botterter.exe status` の `memory:` 行。
   - シグナルワーカー: `state\signals\_worker.json` の `mem`、`logs\signals.log` の `mem hourly signals` / `mem revalidation` / `mem equity revalidation` / `mem equity signals` 行（どのジョブでピークが上がったか）。
   - FX: `botterter fx engine-status` と `--lane lab` の `engine process memory:`。
3. MT5 端末 2 台について、人間に見てもらう（または読める範囲で確認する）: ツール > オプション > チャート の「チャートの最大バー数」、気配値表示（Market Watch）の銘柄数。
4. 「要判断」（下）の各項目に効きそうな数字を添えて、人間に見せます。**段階B のマージ、要判断の実行は人間の OK の後です。**

## 段階B: 軽量化をマージして前後を比べる（段階A の結果を人間が見て OK を出した後）

### 中身（集めるデータ・取引・判定は変わらない）
| 順 | 改修 | 場所 |
|---|---|---|
| 1 | 常駐系コマンド（`collect` / `signals` / `ops` / `scan` / `fx bridge・collect・engine`）だけ、`OPENBLAS_NUM_THREADS=1` と DuckDB 4 スレッド（`BOTTERTER_DUCKDB_THREADS=4`）。サービス側で値を設定していればそちらが優先。研究・ゲート・スイープは今までどおり | `cli.py`, `data/query.duck()`（`src/` の DuckDB 接続はすべてここ経由） |
| 2 | シグナルワーカーの重い仕事（週次の HL / 株の再ゲート、株シグナル）を短命な子プロセス `python -m botterter signals --revalidate` / `--eq-run STAMP` に移した。期限判定は今までどおり親。子が異常終了・タイムアウト（再ゲート 6 時間、株 2 時間）したら、親が今の例外時と同じ形式のエラー記録を書く（再ゲートは翌週まで再試行しない。株は今までどおり次の分に再試行） | `ops/signals.py`, `equity/signals.py`, `child.py`, `__main__.py`; 子のログは `logs\signals_child.log`、コンソール出力は `logs\signals_child_*.out.log` |
| 3 | コレクターの日次 compaction（00:15 UTC = 09:15 JST）を子プロセス `botterter compact` にし、その間も 60 秒ごとの書き出しを続ける | `collectors/runner.py`; ログ `logs\compact.log`, `logs\compact_child.out.log` |
| 4 | Bybit の ccxt が読み込むマーケットを linear だけに（開発 PC で確認: USDT 無期限 848 件は同一、保持するマーケットは 3,587 → 951） | `adapters/ccxt_ref.py` |
| 5 | FX の常駐タスクを PowerShell ラッパーなしで `botterterw.exe`（コンソールなし）から起動。ログに出ない出力（クラッシュのトレースバック）は `logs\<コマンド>.err.log`。`collect: false` で engine にも lab にも使われないブリッジ（今は `xm_kiwami_demo`）はタスクを登録しない | `scripts/install_fx_tasks.ps1`, `pyproject.toml`（`[project.gui-scripts]`） |
| 6 | ラボ評価の時間別集計を、全バージョン一括でなく 1 バージョンずつ読む（e 値は完全に同じ: テストで確認） | `fx/lab.py` |
| 7 | Discord の Merge 後に FX 常駐タスクを自動で再起動する処理（2026-12-20 に main へ）が、5 の形（`botterterw.exe` を直接起動するタスク）も読めるようにした。前の形（PowerShell ラッパー）も今までどおり読める | `ops/post_merge.py` |
- 「FX sweep のピークを下げる」（計画の 7、余力があれば）は今回は実装していません。

### Step B0: 安全確認
段階A の Step A0 と同じ（未コミットの変更、研究エージェントが動いていないこと）。

### Step B1: マージしてテスト
```powershell
git fetch origin
git switch main
git pull --ff-only origin main
git merge origin/perf/memory-light
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m pytest -q
```
- `pip install -e .` は `.venv\Scripts\botterterw.exe` を作るためです（`Test-Path .venv\Scripts\botterterw.exe` で確認）。MetaTrader5 などの追加分は入ったままです。
- 衝突したら次のように解決します。
  - `scripts/install_fx_tasks.ps1`（GOLD EA レーンが先に main に入っている場合）: 両方を残します。`role: ea_host` のブリッジを `-Gold` なしで飛ばす処理と、使われないブリッジを飛ばす処理（`role` のあるブリッジは対象外）は両立します。
  - `wiki/research_log.md`, `README.md`: 両方の行を残します。
  - それ以外: 内容を人間に見せて相談します。
- **STOP**: テスト結果を見せ、main を push してよいか聞きます。OK が出たら `git push origin main`。
- このマージは手で行うので、Discord の Merge 後の自動 push・自動再起動（`ops/post_merge.py`）は動きません。B2・B3 の再起動は手で行います。

### Step B2: サービスを再起動（管理者の PowerShell）
```powershell
nssm restart botterter-collector
nssm restart botterter-signals
nssm restart botterter-ops
```
- コレクターの再起動の注意は Step A2 と同じ（新規上場の直後は少し待つ）。
- 数分後に `logs\signals_service.err.log`、`logs\ops_service.err.log`、`logs\collector.log`、`logs\signals.log` に新しいエラーがないこと。

### Step B3: FX タスクを入れ直す（通常の PowerShell、FX タスクを登録したユーザー）
1. 今の登録を確認します: `Get-ScheduledTask botterter-fx-* | Select-Object TaskName, State`。engine / lab のタスクがあれば、前回は `-Engine` / `-Lab` 付きで登録されています（GOLD レーンがマージ済みなら `-Gold` も）。
2. 同じスイッチで入れ直します: `powershell -ExecutionPolicy Bypass -File scripts\install_fx_tasks.ps1 -Engine -Lab`（例）。
   - `bridge xm_kiwami_demo skipped: collect false ...` と出るのが正常です。`task botterter-fx-bridge-xm_kiwami_demo still exists and is enabled` の警告が出たら、人間に確認してから `Disable-ScheduledTask botterter-fx-bridge-xm_kiwami_demo` します（2026-12-19 に止めたもの）。
3. 動いている FX の常駐プロセスを入れ替えます。古いプロセスは PowerShell ラッパー経由で動いており、タスクを止めても子の botterter が残ることがあるので、残りを確かめてから起動します。
   ```powershell
   Get-ScheduledTask botterter-fx-* | Where-Object { $_.TaskName -ne "botterter-fx-duka" -and $_.State -eq "Running" } | Stop-ScheduledTask
   Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'botterter(w)?(\.exe)?["'']?\s+fx\s+(bridge|collect|engine)' } | Select-Object ProcessId, Name, CommandLine
   ```
   - 残っているものがあれば、人間に一覧を見せて OK をもらってから `Stop-Process -Id <PID>` で止めます（MT5 端末そのもの = terminal64.exe は止めません）。
   - その後 `Get-ScheduledTask botterter-fx-* | Where-Object { $_.TaskName -ne "botterter-fx-duka" } | Start-ScheduledTask`。
4. 確認: `.\.venv\Scripts\botterter.exe fx status`、`fx engine-status`、`fx engine-status --lane lab` が正常で、プロセスが `botterterw.exe` / `pythonw.exe` になっていること。`logs\fx_*.err.log` に何も出ていない（または空）こと。

### Step B4: 動作確認
- `state\signals\_worker.json` が毎時更新される。
- 再ゲートの期限が来たら `logs\signals.log` に `revalidation due ... child process` と `revalidation child done`、`state\revalidation\` が更新される（live の戦略がなければ何も起きないのが正常）。
- 株のデータ更新の後に `logs\signals.log` に `equity signals child done`、`state\signals\eq\` が更新される（paper / live の株戦略がなければ何も起きない）。
- 速度（DuckDB を 4 スレッドにしたので、遅くなっていないか）: 同じ時間帯に 2 回、
  `$env:BOTTERTER_DUCKDB_THREADS="0"; .\.venv\Scripts\botterter.exe scan --dry-run`（DuckDB の既定 = 全コア）と、
  `Remove-Item Env:BOTTERTER_DUCKDB_THREADS; .\.venv\Scripts\botterter.exe scan --dry-run`（4 スレッド）を実行し、スキャナーごとの秒数を比べます。
  `botterter events` のイベントボットの `delay`（エントリーまでの秒数）が段階A のころより大きくなっていないかも見ます。
  大きく遅くなっていたら数字を人間に見せます（サービスごとに `nssm set <サービス> AppEnvironmentExtra BOTTERTER_DUCKDB_THREADS=8` などで戻せます。決めるのは人間）。
- 次の 09:15 JST 以降に `botterter status` の `compact` が ok、`data\<dataset>\exchange=*\date=<前日>\` が `compact-*.parquet` 1 本になっている。

### Step B5: 24 時間の比較 → **STOP**（人間に見せる）
- Step A3 と同じ `scripts\mem_watch.ps1 -Hours 24`、24 時間後に `-Summarize`。
- 段階A の要約と並べて、ラベルごとの最大プライベート・最大作業セット、システムのコミット最大値・空きメモリの最小値を比べます。
- 子プロセス（`botterter signals --revalidate` / `--eq-run`、`botterter compact`）は短命なので 5 分おきの計測に写らないことがあります。そのピークは `logs\signals_child.log` / `logs\signals.log` の `child done: ... (peak ...)` 行と `logs\compact.log` で見ます。
- その結果を添えて、下の「要判断」を 1 件ずつ人間に確認します。

## 要判断（実装していない。計測結果と一緒に人間に 1 件ずつ確認する）
1. MT5「チャートの最大バー数」を有限にする（Standard 100,000 / ラボ 30,000）。今の設定上の最大取得量は収まる。端末で最大の効果が見込める。
2. 株 CFD 1,417 銘柄の M1 バーをやめる（読んでいるコードがない）。60 秒ごとのクオートは残す。
3. 株 CFD を収集対象と Market Watch から外す（12/18 の「全銘柄」判断を戻すことになる）。
4. DuckDB の memory_limit と spill 先（常駐系のみ、値は計測から決める）。
5. スケジュールの重なり: 09:30 の fx duka + sweep、10:00 の株研究、12:00 の bulk、07:00 の FX 研究の延長、Claude CLI の同時起動。
6. RAM 増設（16 GB → 32 GB）。

## 完了の条件
- 段階A: 24 時間分の CSV とその要約、各 `mem` 欄の値を人間に見せた。
- 段階B: ブランチ版のこのファイルの手順で、マージ後 24 時間の比較を人間に見せた。
