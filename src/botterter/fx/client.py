"""HTTP client of an MT5 bridge (fx/bridge.py). Every process except the bridge uses this, never MetaTrader5.

Proxies are bypassed on purpose: the bridge is on 127.0.0.1 and a corporate proxy setting must not intercept it.
"""
from __future__ import annotations

import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import ProxyHandler, Request, build_opener

_OPENER = build_opener(ProxyHandler({}))
CHUNK = 250          # symbols per /quotes or /specs request


class FxBridgeError(RuntimeError):
    def __init__(self, msg: str, status: int | None = None):
        super().__init__(msg)
        self.status = status


class FxBridge:
    def __init__(self, name: str, port: int, host: str = "127.0.0.1", timeout: float = 120.0):
        self.name, self.port, self.host, self.timeout = name, int(port), host, timeout

    @classmethod
    def from_cfg(cls, cfg: dict, name: str) -> "FxBridge":
        if name not in cfg["bridges"]:
            raise FxBridgeError(f"unknown bridge {name!r}; config/fx.yaml has {sorted(cfg['bridges'])}")
        return cls(name, cfg["bridges"][name]["port"])

    def _req(self, method: str, path: str, params: dict | None = None, body=None):
        url = f"http://{self.host}:{self.port}{path}" + (f"?{urlencode(params)}" if params else "")
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if data is not None else {}
        try:
            with _OPENER.open(Request(url, data=data, method=method, headers=headers), timeout=self.timeout) as r:
                return json.loads(r.read())
        except HTTPError as e:
            try:
                msg = json.loads(e.read()).get("error")
            except Exception:  # noqa: BLE001
                msg = e.reason
            raise FxBridgeError(f"bridge {self.name} {path}: HTTP {e.code}: {msg}", e.code) from e
        except (URLError, OSError) as e:
            raise FxBridgeError(f"bridge {self.name} is not reachable on 127.0.0.1:{self.port} ({e}); is "
                                f"`botterter fx bridge {self.name}` running?") from e

    def _chunked(self, path: str, names: list[str]) -> list[dict]:
        out: list[dict] = []
        for i in range(0, len(names), CHUNK):
            out += self._req("POST", path, body={"symbols": names[i:i + CHUNK]})
        return out

    def health(self) -> dict:
        return self._req("GET", "/health")

    def account(self) -> dict:
        return self._req("GET", "/account")

    def symbols(self) -> list[dict]:
        return self._req("GET", "/symbols")

    def quotes(self, names: list[str]) -> list[dict]:
        return self._chunked("/quotes", names)

    def specs(self, names: list[str]) -> list[dict]:
        return self._chunked("/specs", names)

    def rates(self, symbol: str, tf: str, from_s: int, to_s: int) -> list[dict]:
        return self._req("GET", "/rates", {"symbol": symbol, "tf": tf, "from": int(from_s), "to": int(to_s)})

    def positions(self) -> list[dict]:
        return self._req("GET", "/positions")

    def deals(self, from_s: int, to_s: int, magic_min: int | None = None, magic_max: int | None = None) -> list[dict]:
        """The account's deals in [from, to] (server seconds), read only."""
        body = {"from": int(from_s), "to": int(to_s)}
        if magic_min is not None:
            body["magic_min"] = int(magic_min)
        if magic_max is not None:
            body["magic_max"] = int(magic_max)
        return self._req("POST", "/deals", body=body)

    def order(self, **body) -> dict:
        return self._req("POST", "/order", body=body)
