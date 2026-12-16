# 引き継ぎ: HL への機械学習エッジ探査の追加と収益向上の仕様（2026-12-16 作成）

> **読み手**: 運用 PC で人間と対話している Claude Code。人間は「これを読んで実行して」とだけ伝えます。
> このファイルの手順を上から順に進め、**STOP** と書いた所では必ず人間に見せて OK をもらってから先へ進んでください。
> 無人の研究エージェント（`botterter agent run`）はこのファイルを無視してください。

## 0. 人間の依頼

1. 「株のエッジ探査に取り入れた機械学習を、HL の取引にも流用してください。今のエッジ探査に加える形にして、今の探査も残してください。」
2. 「収益を高めるためにさらに追加すべき仕様がないか、世界中の自動売買のナレッジを集めてください。」
   → **調査は完了**: `wiki/sources/global_survey_2026-12-16.md`（仕様提案 10 件と出典）。

前の PC で終わったことと、この PC で行う理由:
- 前の PC はコードだけの clone でした（`data/` も `.venv` もない）。株の ML のコードはこの PC にあり、push されていないため、依頼 1 は前の PC では着手できませんでした。
- 前の PC では依頼 2 の調査をしました。調査の結果、提案 #1「弱いシグナルの合成レーン（ML はその合成器）」が依頼 1 と同じ場所に入ると分かりました。**依頼 1 と提案 #1 はまとめて設計してください。**
- 現状（`reports/funnel.md`, 2026-12-15）: 仮説 147 本を探索し、確認テスト 2 回、通過 1 本、live の bot 0 本、収益 0。
- push 権限: 2026-12-16 に GitHub アカウント `ryuki-kotake` を `ny-sx/Botterter` のコラボレータに追加し、招待も承諾済みです。この PC が同じアカウントなら push できるはずです。

## 1. 最初に読むもの（この順で）

1. `CLAUDE.md`（自動で読み込まれる。ハードルールを確認）
2. `wiki/sources/global_survey_2026-12-16.md`。特に次の 3 つ:
   - 提案表
   - 「1. Portfolio and lifecycle」の Composite / ML の段落
   - 「Traps」
3. `wiki/methods/discovery.md`（screen / cross / factors / ledger / queue の仕組み）
4. コード:
   - `src/botterter/discovery/`: `screen.py`, `cross.py`, `factors.py`, `queue.py`, `estats.py`, `ledger.py`, `forward.py`
   - `src/botterter/backtest/gate.py`, `src/botterter/ops/live_monitor.py`, `src/botterter/ops/signals.py`
   - `config/settings.yaml` の `discovery:`、`hypotheses/_template_cross.py`
5. `wiki/markets/moomoo.md` と `src/botterter/equity/`
6. 株の ML のコード（場所は Step 1 で特定する）

## 2. 手順

### Step 0: 準備と安全確認

1. 状態を見る: `git status`, `git stash list`, `git branch -a`, `git log --oneline -5`。
   - この checkout には**未コミットの ML 作業がある**はずです。`git reset --hard`、`git checkout -- .`、`git clean`、`git stash drop` は使わないでください。
2. 調査結果を取り込む:
   ```powershell
   git fetch origin
   git merge origin/docs/global-survey-2026-12-16
   ```
   - wiki のページ、`wiki/index.md` の 1 行、このファイルが入ります。
   - `wiki/index.md` が衝突したら、両方の行を残してください。
3. **開発は main の checkout でしない。** 理由は 3 つあります。
   - サービス（`botterter-signals`、ops、collectors、scan task）がこの checkout の `src/` を読んでいます。
   - 無人の研究エージェント（タスク `botterter-agent`）は、実行中に変わった保護ファイル（`src/**/*.py`, `tests/**/*.py` など）を元に戻し、新しいファイルを隔離します（`src/botterter/agent/integrity.py`）。
   - 同じエージェントは、HEAD がいるブランチにコミットします（`src/botterter/agent/gitlog.py`）。
4. 別の worktree を作る:
   ```powershell
   git worktree add ..\Botterter-ml -b feat/ml-discovery main
   ```
   - worktree に `config/local.yaml`（git 管理外）を作り、`data_dir: <この checkout の絶対パス>/data` と書きます。データは本体のものを読み取り専用で使います。
   - Python の準備はどちらかで行います。
     - worktree に専用の venv を作る: `py -3.12 -m venv .venv`、`.venv\Scripts\pip install -e ".[dev]"`。ML のライブラリも入れます。
     - 本体の venv を使い、`$env:PYTHONPATH = "src"` を設定する。
   - どちらの場合も、`python -c "import botterter; print(botterter.__file__)"` が **worktree の中**を指すことを確かめてください。
   - worktree の `state/` は空です。開発中の実行は本物の append-only 記録（試行回数、確認テスト）に入らないので、それで構いません。
5. エージェントの実行時刻を確認する: `schtasks /Query /TN botterter-agent /V /FO LIST`。
   - Claude Code を使っている間は skip されます（`--skip-if-busy`、最大 120 分待つ）。それでも main の checkout は編集しないでください。

### Step 1: 株の ML コードを特定して要約する → **STOP**

1. 探す場所:
   - `git status` の変更・未追跡ファイル、stash、ローカルブランチ
   - `src/`, `research/`, `hypotheses/`, `strategies/`, notebook
   - 次のキーワードで grep: `lightgbm|sklearn|xgboost|catboost|torch|optuna`
   - 見つからなければ人間に場所を聞いてください。
2. 要約する項目:
   - 目的、使うデータ、特徴量、ラベル（何を予測するか、ホライズン）、モデル
   - 検証方法（walk-forward か、purge / embargo の有無）とコストの扱い
   - 株のパイプラインへの入り方（screen、gate、レポートのどれか）
   - 依存ライブラリ（`pyproject.toml` の変更）、テスト、コミット済みかどうか
3. `CLAUDE.md` には「株は stage 1 = データのみ」と書いてあります。ML のコードはそれより新しい可能性があります。株側が今どの段階かと、`CLAUDE.md` を更新すべきかを人間に確認してください。
4. 先に株の ML を（ブランチに）コミットしておくよう勧めてください。移植元が失われないようにするためです。

### Step 2: 設計を作って人間に見せる → **STOP**

**目的**: HL のエッジ探査に ML のレーンを**追加**すること。screen / cross / factors / ledger / queue の挙動は変えません。

推奨の形（調査の提案 #1。株の ML の中身に合わせて調整する）:

(a) **まず線形の合成レーン**
- メンバーの規則は結果を見る前に固定します。例: 「MECHANISM があり、日付 D 以前に探索され、事前登録した向きで same-age excess t ≥ 2 の仮説ファイルすべて」。
- 符号は各ファイルが事前登録した向きを使い、等リスクで重み付けします。
- 隠された直近 1 年で 1 回だけ確認し、**1 試行**として数えます。

(b) **ML 合成器は独立した系統（family / KIND）にする**
- 特徴量: cross パネルの列、各仮説のシグナル、株の ML の特徴量のうち暗号資産に対応するもの。
- ラベル: 事前登録したホライズン（1 / 3 / 7 日）の、BTC ヘッジ後・HL コスト後の将来リターン。
- 株の ML の仕組み（学習、検証、出力）は、できるだけ共通部品として使い回します。

必ず守る制約（リポジトリのルールと調査の結論から）:
- **データ窓**:
  - 学習とモデル選択は explore 窓（`bulk.confirm_days` より古い Binance bulk）の中だけで行います。
  - 隠された直近 1 年は、バージョンごとに 1 回の確認（`discovery.confirm_e` の固定基準）まで触りません。
  - HL の forward 検証は、後で ledger や paper で行います。
- **リークを防ぐ**:
  - purged / embargoed CV（embargo はホライズン以上）を使い、PBO か CPCV を報告します。
  - 全期間の統計で正規化しません。
  - screen と同じ「データを途中で切って再実行する」look-ahead チェックを入れます。
- **コスト**:
  - 回転率 × 銘柄ごとの HL taker コスト（`screen.hl_costs`）を引きます。
  - funding は `cross.py` と同じく Binance の実績で課金します。
  - maker net は別の列に出します。
- **試行の数え方**:
  - 設定やハイパーパラメータの組ごとに 1 試行として `state/hypotheses.sqlite` に記録します（`factor:<name>` と同じ方式、例: `ml:<name>`）。
  - グリッドは最小にします。事前に固定した既定値が望ましいです。
- **戦略にする段階**:
  - `strategies/` に置き、gate を通します。`weights(md)` は因果的でなければなりません（各バーではそれ以前のデータで学習したモデルだけを使う）。
  - **重要な設計論点**: 承認は戦略ファイルのコードハッシュに対して行われます。外部の学習済みモデルファイル（pickle）は承認をすり抜けてしまいます。案は二つで、人間に選んでもらってください。
    - 戦略の中で決定的に再学習し、外部のモデルファイルを持たない。
    - モデルのハッシュを承認対象のパラメータに含める。
- **罠**（調査の Traps）:
  - 合成の重みや ML を、メンバーを選んだのと同じ履歴で最適化しない。
  - 1 時間未満のホライズンの ML はコストで消える。
  - HRP やメタラベリングはこの規模では使わない。
- **依存ライブラリ**: `pyproject.toml` は人間の管理物です。株の ML が使っているものに揃えてください。
- **文書**:
  - `wiki/methods/ml_discovery.md` を新しく作り、`wiki/index.md` に 1 行足します。
  - `CLAUDE.md` の追記と、研究エージェントのプロンプト（`agents/`）は人間の管理物です。文案を見せ、OK が出てから編集してください。

人間に見せる内容: 追加・変更するファイル、CLI、データの流れ、検証方法、試行の数え方、エージェントができること・できないこと、テスト計画。

### Step 3: 実装する（Step 2 で OK が出てから）

1. worktree の `feat/ml-discovery` で作業します。テストを `tests/` に追加し（look-ahead の拒否、CV のリーク防止、試行の記録、コストの課金）、`pytest -q` を全部通します。
2. worktree で実データを使って探索を走らせ、結果を人間に見せます。**`screen --confirm` / `--confirm-next` や、新しい戦略の gate バックテストは人間の指示なしに実行しないでください。** 1 回ごとに記録され、隠された 1 年と試行回数を消費します。
3. コミットしてブランチを push します。main へのマージとサービスの再起動（`botterter-signals`、ops）は、人間に確認してから行います。マージ後の正式な初回の探索は main の checkout から実行します。

### Step 4: 提案 #3「税引後の振り分け」を設計する → **STOP**

- 内容:
  - HL のエッジに税引後の上乗せ基準を課します。HL は雑所得（最大約 55.9%）、株は 20.315%、NISA は 0% です（数字は調査ページの section 5）。
  - 株の stage 2 では、NISA と特定口座に振り分けます。
- 置き場所の案: 承認メッセージに税引後の数字を出す、funnel、資金配分の設定（`risk_limits.yaml` / `moomoo_risk_limits.yaml` は人間専用）。
- 人間の課税所得などの個人情報はリポジトリに書かないでください。必要なら `config/local.yaml`（git 管理外）に置くか、人間に聞いてください。
- 税と法律は情報収集の段階です。税理士に確認すべき項目の一覧を添えてください（調査ページの「Unverified」）。

### Step 5: 残りの提案（人間が選ぶ）

調査ページの #2 と #4〜#10 です。それぞれ一行で示し、どれから進めるかを人間に聞いてください。
- #2 パラメータの平均化: 研究エージェントが今すぐ使えます。`wiki/methods/backtesting.md` に指針を足すかどうかを聞いてください。
- #4 builder code の約定データ: HL の S3 アーカイブには既存の `src/botterter/data/hl_archive.py`（extra `archive`）を流用できる可能性があります。
- #5 ベース利回り、#8 の紹介コード、HYPE のステーキング: いずれもウォレットの操作が絡むので、人間しかできません。

## 3. 守ること

- 実際の注文、API キー、ウォレット、`secrets/` には触れません（CLAUDE.md ルール 2）。
- 予測市場（HIP-4 を含む）は扱いません（ルール 3）。
- append-only の記録（screens、confirmations、gate_calls、ledger events）を変えません。
- 前の PC の Claude のメモリは持ってきていません。前の PC のメモリにある「コードだけの clone」という前提は、この PC には当てはまりません。
- 人間への報告は日本語で、失敗やできなかったことも正直に書いてください。

## 4. 完了の条件

- [ ] Step 1 の要約に人間の OK が出た
- [ ] Step 2 の設計に人間の OK が出た
- [ ] ML レーンを実装し、テストがすべて通り、開発中の結果を人間に見せた
- [ ] 人間の OK のあと main にマージした。wiki のページと index の 1 行を足し、`CLAUDE.md` の追記に人間が同意した
- [ ] Step 4 の設計を人間に見せた
- [ ] 最後に、このファイル（`HANDOFF.md`）を削除するコミットを人間に提案した
