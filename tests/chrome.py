"""Headless Chrome (or Edge) for the tests of pages: driven over its DevTools protocol with aiohttp, so that no package
has to be added. The browser is started once for a file of tests; every Tab has a profile of its own, like an app that
was just installed, and reaches this PC only."""
from __future__ import annotations

import asyncio
import itertools
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import aiohttp

PLACES = (r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe")
# name: (width, height, a phone?, safe area above and below)
DEVICES = {"iphone": (393, 852, True, 59, 34), "small": (320, 568, True, 20, 0), "pc": (1440, 900, False, 0, 0)}
IPHONE = ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) "
          "Version/18.5 Mobile/15E148 Safari/604.1")
# Every clock of the page runs this much faster: 15 seconds between two refreshes are one and a half
FAST = 10
FASTER = """(() => {
  const now = Date.now.bind(Date), t0 = now(), mono = performance.now.bind(performance);
  Date.now = () => t0 + (now() - t0) * %d;
  performance.now = () => mono() * %d;
  for (const name of ["setTimeout", "setInterval"]) {
    const real = window[name].bind(window);
    window[name] = (f, ms, ...a) => real(f, ms / %d, ...a);
  }
  AbortSignal.timeout = (ms) => {
    const c = new AbortController();
    setTimeout(() => c.abort(), ms);
    return c.signal;
  };
})();""" % (FAST, FAST, FAST)


def find() -> str | None:
    roots = [os.environ.get(k) for k in ("ProgramFiles", "ProgramFiles(x86)", "LocalAppData")]
    at = (Path(r, p) for p in PLACES for r in roots if r)
    return next((str(p) for p in at if p.exists()), None) or shutil.which("google-chrome") or shutil.which("chromium")


def start(profile: Path) -> tuple[subprocess.Popen, str]:
    """(the browser, the address of its DevTools)."""
    proc = subprocess.Popen([
        find(), "--headless=new", "--remote-debugging-port=0", f"--user-data-dir={profile}", "--no-first-run",
        "--no-default-browser-check", "--disable-gpu", "--hide-scrollbars", "--mute-audio", "--lang=ja",
        "--disable-background-networking", "--disable-component-update", "--disable-sync", "--disable-extensions",
        "--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE localhost", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    port, until = profile / "DevToolsActivePort", time.monotonic() + 30
    while time.monotonic() < until and proc.poll() is None:
        lines = port.read_text(encoding="utf-8").split() if port.exists() else []
        if len(lines) == 2:
            return proc, f"ws://127.0.0.1:{lines[0]}{lines[1]}"
        time.sleep(0.05)
    proc.kill()
    raise RuntimeError("the browser did not start")


class Tab:
    """async with Tab(address, "iphone") as t: await t.open(url)"""

    def __init__(self, address: str, device: str = "iphone", fast: bool = False):
        self.address, self.fast = address, fast
        self.width, self.height, self.phone, self.above, self.below = DEVICES[device]
        self.errors: list[str] = []                         # what the page's code complained about
        self._ids, self._answers = itertools.count(1), {}
        self._session: str | None = None

    async def __aenter__(self) -> Tab:
        self._http = aiohttp.ClientSession()
        self._ws = await self._http.ws_connect(self.address, max_msg_size=0)
        self._reader = asyncio.create_task(self._read())
        self._context = (await self.call("Target.createBrowserContext"))["browserContextId"]
        target = (await self.call("Target.createTarget", url="about:blank", browserContextId=self._context))["targetId"]
        self._session = (await self.call("Target.attachToTarget", targetId=target, flatten=True))["sessionId"]
        for x in ("Page", "Runtime", "Log", "Network"):
            await self.call(f"{x}.enable")
        await self.call("Emulation.setDeviceMetricsOverride", width=self.width, height=self.height,
                        deviceScaleFactor=1, mobile=self.phone)
        if self.phone:
            await self.call("Emulation.setTouchEmulationEnabled", enabled=True, maxTouchPoints=5)
            await self.call("Emulation.setUserAgentOverride", userAgent=IPHONE, platform="iPhone")
            await self.call("Emulation.setSafeAreaInsetsOverride", insets={"top": self.above, "bottom": self.below})
        if self.fast:
            await self.call("Page.addScriptToEvaluateOnNewDocument", source=FASTER)
        return self

    async def __aexit__(self, *exc: object) -> None:
        session, self._session = self._session, None
        if session:
            await self.call("Target.disposeBrowserContext", browserContextId=self._context)
        self._reader.cancel()
        await self._http.close()

    async def _read(self) -> None:
        async for m in self._ws:
            d = json.loads(m.data)
            if d.get("id") in self._answers:
                self._answers.pop(d["id"]).set_result(d)
            elif d.get("sessionId") == self._session:
                p, method = d.get("params", {}), d.get("method")
                if method == "Runtime.exceptionThrown":
                    x = p["exceptionDetails"]
                    self.errors.append(str(x.get("exception", {}).get("description", x))[:400])
                elif method == "Runtime.consoleAPICalled" and p["type"] == "error":
                    self.errors.append(" ".join(str(a.get("value", a.get("description"))) for a in p["args"])[:400])
                elif method == "Log.entryAdded" and p["entry"]["level"] == "error":
                    self.errors.append(f"{p['entry']['text']} {p['entry'].get('url', '')}"[:400])

    async def call(self, method: str, **params: object) -> dict:
        i = next(self._ids)
        answer = self._answers[i] = asyncio.get_running_loop().create_future()
        await self._ws.send_json({"id": i, "method": method, "params": params,
                                  **({"sessionId": self._session} if self._session else {})})
        d = await asyncio.wait_for(answer, 30)
        if "error" in d:
            raise RuntimeError(f"{method}: {d['error']}")
        return d["result"]

    # ---- what a test does with it
    async def js(self, code: str) -> object:
        r = await self.call("Runtime.evaluate", expression=code, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r:
            raise RuntimeError(str(r["exceptionDetails"].get("exception", {}).get("description", r))[:600])
        return r["result"].get("value")

    async def until(self, code: str, seconds: float = 10.0) -> object:
        """Wait until code gives something true; what the page says is in the message when it never does."""
        end, last = time.monotonic() + seconds, None
        while time.monotonic() < end:
            try:
                if last := await self.js(code):
                    return last
            except RuntimeError as e:                       # between two pages
                last = e
            await asyncio.sleep(0.03)
        raise AssertionError(f"never: {code}\nlast: {last}\nthe page: {await self.js('document.body.innerText')}")

    async def open(self, url: str) -> None:
        await self.call("Page.navigate", url=url)

    async def cookie(self, url: str, name: str, value: str) -> None:
        await self.call("Network.setCookie", url=url, name=name, value=value, path="/", secure=True, httpOnly=True,
                        sameSite="Strict")

    async def place(self, code: str) -> tuple[float, float]:
        """The middle of an element, given as JavaScript."""
        x, y = await self.js(f"(() => {{ const r = ({code}).getBoundingClientRect(); "
                             "return [r.x + r.width / 2, r.y + r.height / 2]; })()")
        return x, y

    async def tap(self, x: float, y: float) -> None:
        """A finger, or the mouse on the PC: what lies there gets it, not what the test has in mind."""
        await self.press(x, y, True)
        await self.press(x, y, False)

    async def over(self, x: float, y: float) -> None:
        """The mouse goes there and stays."""
        await self.call("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y)

    async def press(self, x: float, y: float, down: bool) -> None:
        if self.phone:
            await self.call("Input.dispatchTouchEvent", type="touchStart" if down else "touchEnd",
                            touchPoints=[{"x": x, "y": y}] if down else [])
        else:
            await self.call("Input.dispatchMouseEvent", type="mousePressed" if down else "mouseReleased", x=x, y=y,
                            button="left", clickCount=1)

    async def type(self, text: str) -> None:
        await self.call("Input.insertText", text=text)

    async def enter(self) -> None:
        for kind in ("keyDown", "keyUp"):
            await self.call("Input.dispatchKeyEvent", type=kind, key="Enter", code="Enter", windowsVirtualKeyCode=13,
                            **({"text": "\r"} if kind == "keyDown" else {}))
