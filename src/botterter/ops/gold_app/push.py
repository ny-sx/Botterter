"""Notifications to the human's devices by Web Push: RFC 8030 (sending), 8291 (the encryption) and 8292 (VAPID, the
sender's key). The message goes PC -> push service of the browser's maker -> device; the service cannot read it.

The payload is Declarative Web Push (Safari 18.4 on): iOS shows it even when the app's service worker does not run, and
the service worker shows the same JSON elsewhere. `cryptography` does the arithmetic, no push library is used."""
from __future__ import annotations

import base64
import json
import os
import re
import ssl
import struct
import time
from functools import cache
from urllib.parse import urlsplit

import certifi
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

# the only addresses a message is sent to: the push services of Safari, Chrome, Edge and Firefox
SERVICES = re.compile(r"(?:[\w-]+\.)*push\.apple\.com|fcm\.googleapis\.com|(?:[\w-]+\.)+notify\.windows\.com|"
                      r"(?:[\w-]+\.)*push\.services\.mozilla\.com")
CONTACT = "mailto:webpush@example.com"      # RFC 8292 wants one; nothing about the human or this project goes out
JWT_S = 12 * 3600                           # Apple: at most a day ahead, and not a new one for every message
RECORD = 4096                               # Apple takes 4 KB
MAX_BODY = 600                              # characters; a notification shows about four lines
GONE = (404, 410)                           # the subscription is over


def b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def unb64u(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _point(key: ec.EllipticCurvePublicKey) -> bytes:
    return key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def _hkdf(salt: bytes, ikm: bytes, info: bytes, n: int) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=n, salt=salt, info=info).derive(ikm)


def valid_subscription(sub: object) -> dict | None:
    """The three values a browser's PushSubscription must have, or None."""
    try:
        endpoint, keys = str(sub["endpoint"]), sub["keys"]
        u = urlsplit(endpoint)
        if u.scheme != "https" or u.port not in (None, 443) or not SERVICES.fullmatch(u.hostname or ""):
            return None
        if len(unb64u(keys["p256dh"])) != 65 or len(unb64u(keys["auth"])) != 16:
            return None
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), unb64u(keys["p256dh"]))
        return {"endpoint": endpoint, "keys": {"p256dh": keys["p256dh"], "auth": keys["auth"]}}
    except (TypeError, KeyError, ValueError):
        return None


def encrypt(message: bytes, p256dh: str, auth: str, *, salt: bytes | None = None,
            key: ec.EllipticCurvePrivateKey | None = None) -> bytes:
    """RFC 8291: one aes128gcm record for the device's key. salt and key are fresh for every message (given: a test)."""
    salt, key = salt or os.urandom(16), key or ec.generate_private_key(ec.SECP256R1())
    theirs, ours = unb64u(p256dh), _point(key.public_key())
    shared = key.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), theirs))
    ikm = _hkdf(unb64u(auth), shared, b"WebPush: info\x00" + theirs + ours, 32)
    cek = _hkdf(salt, ikm, b"Content-Encoding: aes128gcm\x00", 16)
    nonce = _hkdf(salt, ikm, b"Content-Encoding: nonce\x00", 12)
    return (salt + struct.pack(">IB", RECORD, len(ours)) + ours
            + AESGCM(cek).encrypt(nonce, message + b"\x02", None))


class Vapid:
    """The sender's key pair. The browser ties a subscription to it, so it is made once and kept in the app's store."""

    def __init__(self, pem: str | None = None):
        self.key = serialization.load_pem_private_key(pem.encode(), None) if pem else \
            ec.generate_private_key(ec.SECP256R1())
        self.public = b64u(_point(self.key.public_key()))
        self._tokens: dict[str, tuple[float, str]] = {}

    def pem(self) -> str:
        return self.key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                      serialization.NoEncryption()).decode()

    def authorization(self, endpoint: str, now_s: float | None = None) -> str:
        now = time.time() if now_s is None else now_s
        u = urlsplit(endpoint)
        aud = f"{u.scheme}://{u.netloc}"
        exp, token = self._tokens.get(aud, (0.0, ""))
        if exp - now < JWT_S / 2:
            exp = now + JWT_S
            head, claims = ({"typ": "JWT", "alg": "ES256"}, {"aud": aud, "exp": int(exp), "sub": CONTACT})
            signed = ".".join(b64u(json.dumps(x, separators=(",", ":")).encode()) for x in (head, claims))
            r, s = decode_dss_signature(self.key.sign(signed.encode(), ec.ECDSA(hashes.SHA256())))
            token = f"{signed}.{b64u(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))}"
            self._tokens[aud] = exp, token
        return f"vapid t={token}, k={self.public}"


def plain(text: str) -> str:
    """A post's text without its Markdown, for a notification."""
    text = re.sub(r"^\s*(?:-#|#{1,6}|>)\s*", "", text, flags=re.M)
    text = re.sub(r"```\w*\n?|\*\*|`", "", text)
    return re.sub(r"\n{2,}", "\n", re.sub(r"[ \t　]+", " ", text)).strip()


def payload(title: str, text: str, url: str, badge: int) -> bytes:
    body = plain(text)
    note = {"title": title, "lang": "ja", "dir": "ltr", "navigate": url, "silent": False, "app_badge": str(badge),
            "body": body if len(body) <= MAX_BODY else body[:MAX_BODY - 1] + "…"}
    return json.dumps({"web_push": 8030, "notification": note}, ensure_ascii=False).encode()


@cache
def trusted() -> ssl.SSLContext:
    """The root certificates of Windows and those of certifi. Windows fetches a root only when a program of its own
    kind needs it, and Python does not make it: Apple's (COMODO ECC) was missing, no message left the PC (2026-12-25)."""
    ctx = ssl.create_default_context()
    ctx.load_verify_locations(certifi.where())
    return ctx


async def send(session, sub: dict, message: bytes, vapid: Vapid, urgent: bool, ttl_s: int = 86400,
               timeout_s: float = 15) -> tuple[int, str]:
    """One message to one device: the push service's status and, for a refusal, its words."""
    import aiohttp

    async with session.post(sub["endpoint"], data=encrypt(message, sub["keys"]["p256dh"], sub["keys"]["auth"]),
                            headers={"TTL": str(ttl_s), "Urgency": "high" if urgent else "normal",
                                     "Content-Encoding": "aes128gcm", "Content-Type": "application/octet-stream",
                                     "Authorization": vapid.authorization(sub["endpoint"])},
                            timeout=aiohttp.ClientTimeout(total=timeout_s), allow_redirects=False,
                            ssl=trusted()) as r:
        return r.status, "" if r.status < 300 else (await r.text())[:200]
