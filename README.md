# botterter

市場のエッジを発見してbot化し、劣化したら退役させて次を探す、というループを自動化するシステムです。
全体設計と決定ログはプランファイルにあります（D1〜D10）。エージェント向けのルールは [CLAUDE.md](CLAUDE.md) にまとめています。

## 現在の状態：Phase 0（データ基盤）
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
