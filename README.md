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
