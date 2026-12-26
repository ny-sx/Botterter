# GOLD app, batch 2: the start in a cloud session (Linux, root)

Part of the hand-over [../handoff_gold_app.md](../handoff_gold_app.md), for the app project only.

**Nobody has run this suite on Linux yet.** So far it ran on the PC only (Windows 11, Python 3.13.9). What stands here comes from
reading the code; "guess" marks what nobody could check. Correct this page on the branch where it turns out wrong.

## 1. Packages

```bash
set -eu
command -v uv || python3 -m pip install --break-system-packages uv
uv venv --python 3.13 .venv                          # pyproject asks for 3.12 or newer; the PC has 3.13
uv pip install --python .venv/bin/python -e ".[dev,ml,archive]" tzdata \
  pandas==3.1.2 numpy==2.5.5 pyarrow==26.0.1 duckdb==2.0.1 aiohttp==3.14.5 matplotlib==3.11.2 \
  pytest==9.2.0 pytest-asyncio==1.5.0                # the PC's versions; if one is refused, drop that pin
fc-list :lang=ja | grep -q . || (apt-get update && apt-get install -y --no-install-recommends fonts-noto-cjk)
.venv/bin/python -c "import lightgbm" || apt-get install -y libgomp1
```

- Leave out the extras `mt5` (Windows only) and `moomoo` (no test imports it). Nothing new goes into `pyproject.toml`.
- Without a Japanese font the pages show boxes and pictures are useless.
- The clone has empty `secrets/` and `data/`, and of `state/` only two record files: the suite needs none of it.

## 2. The browser of the page tests

`tests/chrome.py` looks for `google-chrome`, then `chromium`, in `PATH`. A cloud machine may have one already
(`command -v google-chrome chromium; echo "$CHROME_PATH"`); if not, Google's .deb or `playwright install --with-deps --no-shell
chromium` brings one.

As root Chrome ends at once without `--no-sandbox`, and `start()` does not pass it: every page test then ends with
`the browser did not start`. Make this the first commit of the branch (it changes nothing on Windows, where `os.geteuid` does
not exist):

```python
    # As root (a cloud machine) Chrome starts only without its sandbox; /dev/shm is small there
    root = ["--no-sandbox", "--disable-dev-shm-usage"] if getattr(os, "geteuid", lambda: 1)() == 0 else []
```

and `*root,` among the arguments of `Popen`. To see why a start fails: `google-chrome --headless=new --no-sandbox --dump-dom about:blank`.

## 3. The base line, before any change

```bash
export TZ=Asia/Tokyo PYTHONPATH="$PWD/src" PYTHONDONTWRITEBYTECODE=1
.venv/bin/python -c "import sys; sys.path.insert(0, 'tests'); import chrome; print(chrome.find())"     # a path, not None
.venv/bin/python -m pytest -q -rs -p no:cacheprovider tests/test_fx_gold_app_pages.py                  # 61 passed, 0 skipped
mkdir -p tmp
for i in 0 1 2; do
  ls tests/test_*.py | awk -v i=$i 'NR%3==i' | xargs .venv/bin/python -m pytest -q -rs -p no:cacheprovider > tmp/test$i.log 2>&1 &
done; wait; tail -n 12 tmp/test?.log
```

- On the PC: 1,693 passed. Expected here: the same number of tests, 6 of them skipped (2 in `test_secret_access.py`, 3 in
  `test_memory_light.py`, 1 in `test_fsutil.py`: Windows only). **More skipped = something is missing**; "61 skipped" = no browser.
- Keep the list of what fails on the unchanged `main`: that is the container's, not yours. Do not change limits in tests for the
  container's fonts or speed.
- A page test that fails beside the full suite: run that one alone before looking for a bug (many wait fixed times, `fast=True` runs
  the page's clocks ten times faster). The `LiveEa` tests (`test_fx_gold_panel.py`) fail rarely under load on the PC too.
- If the tests that make git repositories fail on signing: `GIT_CONFIG_GLOBAL=/dev/null` for the test run only.
- While working run the files of what you change; before each report the page file and all `tests/test_fx_gold_*.py`,
  `test_autofix.py`, `test_post_merge.py`, `test_ops.py`; the full suite before the last report. The run that counts for the merge is
  the one on the PC.

## 4. Looking at the pages

`PYTHONPATH=src .venv/bin/python tests/gold_app_sample.py 8799 now` serves the app with made-up data on `http://localhost:8799`; a
device registers with the code `1234 5678` and sets its own PIN. Without `now` its days end on 2026-12-16. Restart it after a change
(the pages are read once at the start). Never the port 8788: that is the real app's.

Pictures: `Tab` in `tests/chrome.py` with the devices `iphone`, `small`, `pc`; register it as the fixture `site` in
`tests/test_fx_gold_app_pages.py` does (a device in the store, its token as the cookie), `Emulation.setEmulatedMedia` for the dark
look, `Page.captureScreenshot` for the picture. For "before" use a second worktree of `main`.

## 5. Not the same on Linux

- Fonts: Latin letters and figures differ from Windows and the iPhone. A page that fits here can still be tight there.
- Charts of `gold_report.py` look for Windows' fonts only and show boxes for Japanese: tests pass, pictures need a link from
  `$WINDIR/Fonts/meiryo.ttc` to a Noto font.
- `os.replace` works while a reader has the file open: a test about a file in use must fake the error.
- A test that calls `terminal_pids`, `nonportable_pids`, `restart_terminal` or another PowerShell question without a fake passes on
  one system and fails on the other: always fake them.
- Some files have CRLF ends (`strategies/gold/gold_session_orb.mqh`, a few tests and wiki pages): an editor that converts them makes
  a diff of the whole file. The files of this task are LF.
- Do not call `backup_state()` or `approve()` by hand: they write to paths of the PC.
