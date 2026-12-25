"""The GOLD EA app (human decision 2026-12-25): what the GOLD channels on Discord show, as an app of the human's own on
the iPhone's Home Screen and in the PC's browser.

It runs inside the ops service (`GoldApp.run`, server.py) and listens on 127.0.0.1 only; `tailscale serve` on this PC
gives it an https address that only the human's own devices reach. It is never published on the internet.

- fan.py     every event of ops goes to Discord first, then the GOLD ones to the app: a fault in here cannot hold an
             alert back
- store.py   secrets/runtime/gold_app.sqlite: devices, notification addresses, the inbox
- notify.py  an event becomes an inbox entry and a notification on the devices
- push.py    Web Push to the devices (end-to-end encrypted, RFC 8291)
- views.py   one JSON document per screen, read from the lane's own records
- server.py  the HTTP side: a device is let in only after it was registered with a code from Discord's /gold_app
- web/       the pages (no build step, nothing loaded from elsewhere)

Everything on the screens is meant for the human alone: gate results with their holdout, the forward demo's P&L. The
research agent runs on this PC and can reach the port, so without a registered device nothing but the empty pages is
served. Texts written by agents (日報, reviews) are only ever shown as text.

To look at the screens without anything real: tests/gold_app_sample.py.
"""
from __future__ import annotations

from .server import GoldApp

__all__ = ["GoldApp"]
