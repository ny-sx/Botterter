# botterter

市場のエッジを発見してbot化し、劣化したら退役させて次を探す、というループを自動化するシステムです。
全体設計と決定ログはプランファイルにあります（D1〜D10）。エージェント向けのルールは [CLAUDE.md](CLAUDE.md) にまとめています。

## 現在の状態（2026-12-29）
- **動いているのは GOLD の EA レーン**（MT5 / XM の KIWAMI極）です。毎日 3 回の研究 → MT5 テスターのゲート → デモ口座のフォワード（12 本）→ 人間が承認したものだけ本番、という流れです。本番口座で動いている戦略はまだありません。設計は [wiki/markets/gold_ea.md](wiki/markets/gold_ea.md)。
- **研究だけ**（注文なし）: 日経225（毎日 8:30）と主要通貨（毎日 10:30）。
- **2026-12-22〜23 から止めている**: Hyperliquid、米国株、MT5 の Python 戦略の研究とデータ収集。下の説明は、これらを再開するときのためのものです。

## データ基盤（Hyperliquid・Binance・Bybit、停止中）
- Hyperliquid：1分足（10分ごとに増分を取得）、資金調達率・OI・価格（60秒ごと）、全約定（買い手・売り手のアドレス付き）、上位20銘柄の板（5秒ごと・20段）
- Binance USD-M / Bybit linear：1分足（5分ごと）、資金調達率・OI（5分ごと）
- 保存先：`data/<dataset>/exchange=<ex>/date=<YYYY-MM-DD>/*.parquet`（zstd圧縮）。前日分は毎日00:15 UTC以降に自動で圧縮統合
- 欠損の自己修復：前回保存した最後の足以降をまとめて取得します（HLのAPIで遡れるのは約3.5日まで）

## セットアップ
```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest -q
```

## 使い方
```powershell
.\.venv\Scripts\botterter.exe collect      # 収集を開始（常駐）
.\.venv\Scripts\botterter.exe status       # 各コンポーネントの稼働状況
.\.venv\Scripts\botterter.exe gaps         # 直近24hの1分足の欠損
.\.venv\Scripts\botterter.exe sql "select exchange, count(*) from candles group by 1"
```

## 24時間稼働（D4）
1. 管理者のPowerShellで `winget install NSSM.NSSM` を実行する
2. `powershell -ExecutionPolicy Bypass -File scripts\install_service.ps1` を実行する（ログオン前でも自動起動し、落ちても自動で再起動する）
3. Windowsの電源設定でスリープを「なし」にする。Windows Updateのアクティブ時間を設定する

## 実行サービスの構成（2026-12-07 レビュー後）
| サービス | 実行アカウント | 役割 |
|---|---|---|
| `botterter-collector` | 既存のまま | データ収集（`universe` と上位100アカウントの `positions` も追加） |
| `botterter-signals` | `NT SERVICE\botterter-signals`（低権限） | **戦略コードを実行する唯一のプロセス**。毎時HH:11に `state/signals/<name>.json` を書き、live戦略の週次再検証も行う |
| `botterter-ops` | LocalSystem（秘密情報を保持） | paper・live・監視・Discord。戦略コードは実行せず、シグナルファイルの数値だけを読む |

導入手順（管理者のPowerShell）:
```powershell
powershell -ExecutionPolicy Bypass -File scripts\install_signal_service.ps1
nssm restart botterter-ops
.\.venv\Scripts\botterter.exe signals --once   # 手動で1回だけシグナルを計算して確認
```
- live の承認は、ゲートに合格した時点のファイル（コードハッシュ）とパラメータに紐づきます。ファイルが変わると live は止まり、Discord で再承認が必要です。
- 執行はメイカー優先です（post-only で120秒待ち、残りをIOC）。取引所側に reduce-only の逆指値（既定15%）を置きます。

## メモリ計測（2026-12-20）
運用PC（RAM 16 GB）の常駐プログラムのメモリを測る道具です。測るだけで、何も止めたり変えたりしません。
- `scripts\mem_watch.ps1`（**管理者の** PowerShell で実行）: 5 分ごとに、botterter の各プロセス（`botterter <サブコマンド>` のラベル付き）、MT5 端末、OpenD、Claude、PowerShell ラッパーと、プライベート（コミット）上位 15 件の作業セットとプライベートを、システム全体のコミット・コミット上限・空きメモリとともに `logs\mem_watch_<日時>.csv` に書きます。
  ```powershell
  powershell -ExecutionPolicy Bypass -File scripts\mem_watch.ps1 -Hours 24
  powershell -ExecutionPolicy Bypass -File scripts\mem_watch.ps1 -Summarize logs\mem_watch_<日時>.csv
  ```
- 軽量化（2026-12-20、挙動は変えない）: 常駐系コマンドは BLAS 1 スレッド・DuckDB 4 スレッドで動きます（`cli.RESIDENT_ENV`）。シグナルワーカーの週次再ゲートと株シグナル、コレクターの日次 compaction は短命な子プロセス（`python -m botterter ...`、`src/botterter/child.py`）で動きます。FX の常駐タスクはコンソールなしの `botterterw.exe` から起動します（`pip install -e .` の後に `scripts\install_fx_tasks.ps1` を入れ直す）。
- 各常駐プロセスは自分のメモリ（今とプロセス開始以来のピーク）を状態ファイルに `mem` として書きます（`src/botterter/memstat.py`）: 収集 `data\_status.json`（`botterter status` に表示）、シグナルワーカー `state\signals\_worker.json`（ジョブごとの前後は `logs\signals.log` の `mem ...` 行）、FX エンジン `state\fx\engine_status.json` と `state\fx\lab\engine_status.json`（`botterter fx engine-status` に表示）。

## エッジ探索の仕組み（2026-12-07 追加）
エッジを「速く・多く・正直に」見つけるための3段階です。詳細は `wiki/methods/discovery.md`。
1. **探索（無料・何度でも）**: `hypotheses/<name>.py` に仮説（どのバーで売買するか）を書き、Binance の3年分の1分足（HLにもある95銘柄）で検証します。1年前までのデータだけを使い、約30秒で終わります。
2. **確認（1回きり）**: 探索で強かった1つの条件（保有時間と方向）だけを、誰も見ていない直近1年で検証します。過去の確認の回数に応じて合格ラインが上がる仕組み（オンラインFDR制御）で、「当たるまで試す」を防ぎます。
3. **HLでのフォワード検証**: 確認に合格した仮説と、スキャナーの方向付きシグナルは、HLのライブデータで自動的に成績が記録され、統計的に有意になったものだけが研究エージェントに届きます（`state/discovery/leads.md`）。

```powershell
.\.venv\Scripts\botterter.exe screen hypotheses\liq_overshoot.py   # 探索
.\.venv\Scripts\botterter.exe screen --status                       # 全仮説の状況と、次の確認に必要なe値
.\.venv\Scripts\botterter.exe funnel                                # 週ごとの探索ファネル（reports\funnel.md）
.\.venv\Scripts\botterter.exe bulk --status                         # Binance一括データの取得状況
```
Binance一括データの毎日の更新は、`powershell -ExecutionPolicy Bypass -File scripts\install_bulk_task.ps1` で登録します（毎日12:00）。
