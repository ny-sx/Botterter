# Creates secrets\botterter.env (if missing) and locks it down so that ONLY SYSTEM and elevated
# Administrators can read it. The research agent runs as your normal (non-elevated) user and cannot read it;
# services (LocalSystem) can.
# Run from an *elevated* PowerShell:  powershell -ExecutionPolicy Bypass -File scripts\setup_secrets.ps1
# Edit afterwards from an elevated editor, e.g.:  notepad C:\claude\botterter\secrets\botterter.env  (as admin)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$dir = Join-Path $root "secrets"
$file = Join-Path $dir "botterter.env"
New-Item -ItemType Directory -Force $dir | Out-Null
if (-not (Test-Path $file)) {
@'
# botterter secrets — readable only by SYSTEM / elevated Administrators. Never commit, never paste in chat.
DISCORD_BOT_TOKEN=
DISCORD_GUILD_ID=
DISCORD_CHANNEL_ALERTS=
DISCORD_CHANNEL_APPROVALS=
DISCORD_CHANNEL_DAILY=
# trade results (paper / live / event-bot fills); empty = post them to the daily channel
DISCORD_CHANNEL_TRADE=
# moomoo / US equities: every equity message goes here and nowhere else (empty = equity messages are dropped)
DISCORD_CHANNEL_EQUITY=
# strategy status after each research run (HL: empty = daily channel; equity: empty = equity channel)
DISCORD_CHANNEL_STRATEGY=
DISCORD_CHANNEL_EQ_STRATEGY=
# MT5 / XM (FX): every FX message goes here and nowhere else (empty = dropped)
DISCORD_CHANNEL_FX=
DISCORD_CHANNEL_FX_STRATEGY=
# GOLD EA lane: reports, gate results, manual test requests, live-candidate buttons, and the human's comments (the bot
# reads admins' messages in DISCORD_CHANNEL_GOLD: switch on Message Content Intent in the Developer Portal)
DISCORD_CHANNEL_GOLD=
DISCORD_CHANNEL_GOLD_STRATEGY=
# every GOLD research tester run (`fx gold test`): empty = not posted
DISCORD_CHANNEL_GOLD_BACKTEST=
# the GOLD forward demo: each strategy's trades and P&L after every GOLD 日報 (empty = not posted)
DISCORD_CHANNEL_GOLD_FORWARD=
# GOLD gate results and manual gate jobs (empty = they go to DISCORD_CHANNEL_GOLD)
DISCORD_CHANNEL_GOLD_GATE=
# GOLD real account (2026-12-22): 本番に昇格 / 見送り (empty = DISCORD_CHANNEL_GOLD)
DISCORD_CHANNEL_GOLD_APPROVALS=
# GOLD real account (2026-12-24): the operations panel (pinned: the bot needs View, Send, Attach Files and Pin Messages
# there) with the live alerts, and the daily / weekly / monthly results (empty = both go to DISCORD_CHANNEL_GOLD)
DISCORD_CHANNEL_GOLD_OPS=
DISCORD_CHANNEL_GOLD_RESULTS=
# the manual of the GOLD channels, posted and kept up to date by the bot (View, Send, Read Message History; empty = none)
DISCORD_CHANNEL_GOLD_MANUAL=
# a ping URL of healthchecks.io: ops calls it every 2 minutes while the real account's EA answers; when the calls stop
# (the PC, the network, ops or MT5 is down) that service tells you (empty = off). Nothing but the call is sent
HEALTHCHECK_URL_GOLD=
# Discord user IDs allowed to press approve / kill buttons (comma-separated)
DISCORD_ADMIN_USER_IDS=
# Phase 4b (live). LIVE_ENABLED=1 turns order placement on. HL_NETWORK = testnet | mainnet
LIVE_ENABLED=0
HL_NETWORK=testnet
# testnet API wallet (required when HL_NETWORK=testnet; there is no fallback to the HL_* keys below)
HL_TESTNET_ACCOUNT_ADDRESS=
HL_TESTNET_API_WALLET_PRIVATE_KEY=
# mainnet: main wallet ADDRESS (not its key!) + API wallet private key (agent wallet, NO withdraw rights)
HL_ACCOUNT_ADDRESS=
HL_API_WALLET_PRIVATE_KEY=
'@ | Out-File -FilePath $file -Encoding utf8
}
# grant only SYSTEM (S-1-5-18) and Administrators (S-1-5-32-544), then drop inherited ACEs (grant first,
# so the current elevated session never loses access mid-way)
icacls $dir /grant:r "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F" | Out-Null
icacls $dir /inheritance:r | Out-Null
icacls $file /grant:r "*S-1-5-18:F" "*S-1-5-32-544:F" | Out-Null
icacls $file /inheritance:r | Out-Null
# the owner may always rewrite the ACL, so hand ownership to Administrators too
icacls $dir /setowner "*S-1-5-32-544" | Out-Null
icacls $file /setowner "*S-1-5-32-544" | Out-Null
icacls $file
Write-Host "`nDone. Fill in $file from an elevated editor (notepad run as administrator)."
