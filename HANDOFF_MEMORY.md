# 引き継ぎ: 運用PC 常駐プログラムの軽量化（2026-12-20 作成）

> **読み手**: 運用 PC で人間と対話している Claude Code。人間は「これを読んで実行して」とだけ伝えます。
> 上から順に進めてください。**STOP** と書いた所では、必ず人間に結果を見せて OK をもらってから先へ進みます。
> 無人の研究エージェント（`botterter agent run`）はこのファイルを無視してください。

## 0. 何が起きたか

- 運用 PC（RAM 16 GB）で常駐プログラムがメモリを逼迫しています。2026-12-19 には MT5 端末 2 台がページングし、quotes / bars が欠けました（`wiki/research_log.md`）。
- 開発 PC（データもサービスもない clone）で、人間の指示「**計測から入る**」「**集めるデータ・取引・判定を変えない改修だけ**」に沿って作業しました。挙動が変わる案は実装せず、計測結果と一緒に人間が 1 件ずつ判断します（下の「要判断」）。
- 2 段階です。
  - **段階A（計測、main に入っています）**: 約 24 時間のベースラインを取ります。挙動は変わりません。
  - **段階B（軽量化、ブランチ `perf/memory-light`）**: ベースラインを取り終えてから main にマージし、同じ計測で前後を比べます。段階B の手順はそのブランチ版のこのファイルにあります（マージ前に `git fetch origin` の後 `git show origin/perf/memory-light:HANDOFF_MEMORY.md` で読めます）。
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
