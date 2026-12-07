"""Hyperliquid's public S3 archives (requester pays: our AWS account pays the transfer).

Credentials live ONLY in secrets/aws.env (AWS_ACCESS_KEY_ID=..., AWS_SECRET_ACCESS_KEY=...), readable by
SYSTEM/Administrators, never by the research agent. This module is therefore run from an elevated shell or a SYSTEM
scheduled task; it never prints or logs the keys.

Step 1 (now): `botterter hl-archive --probe` lists the buckets' layout and downloads ONE day of asset contexts,
writing a plain-text summary (data only) to state/hl_archive_probe.md so the format can be checked before any
ingestion is written. Downloaded files are untrusted data: stored as-is under data/hl_archive/raw/, parsed only
as CSV text, never executed.
"""
from __future__ import annotations

import io
import time
from pathlib import Path

from ..config import PROJECT_ROOT

BUCKETS = ("hyperliquid-archive", "hl-mainnet-node-data")
CRED_FILE = PROJECT_ROOT / "secrets" / "aws.env"
PROBE_OUT = PROJECT_ROOT / "state" / "hl_archive_probe.md"


class CredentialsUnavailable(RuntimeError):
    pass


def load_credentials(path: Path = CRED_FILE) -> dict[str, str]:
    try:
        text = path.read_text(encoding="utf-8-sig")
    except PermissionError as e:
        raise CredentialsUnavailable("secrets/aws.env is not readable: run from an elevated shell or as SYSTEM") from e
    except FileNotFoundError as e:
        raise CredentialsUnavailable("secrets/aws.env not found") from e
    vals = {}
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            vals[k.strip()] = v.strip().strip('"').strip("'")
    missing = [k for k in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY") if not vals.get(k)]
    if missing:
        raise CredentialsUnavailable(f"secrets/aws.env lacks {', '.join(missing)}")
    problems = format_problems(vals["AWS_ACCESS_KEY_ID"], vals["AWS_SECRET_ACCESS_KEY"])
    if problems:
        raise CredentialsUnavailable("secrets/aws.env: " + "; ".join(problems))
    return vals


def format_problems(key_id: str, secret: str) -> list[str]:
    """Shape checks that never reveal the values (lengths are public: 20 and 40 characters)."""
    out = []
    if not key_id.isascii() or not secret.isascii():
        out.append("contains non-ASCII characters (full-width letters or spaces from an IME?)")
    if not (len(key_id) == 20 and key_id.isalnum() and key_id.isupper() and key_id.startswith("AKIA")):
        out.append(f"AWS_ACCESS_KEY_ID should be 20 characters starting with AKIA (found {len(key_id)} characters)")
    if len(secret) != 40 or any(not (c.isalnum() or c in "/+") for c in secret):
        out.append(f"AWS_SECRET_ACCESS_KEY should be 40 characters of A-Z a-z 0-9 / + (found {len(secret)} "
                   "characters" + (", with other symbols or spaces" if any(not (c.isalnum() or c in "/+")
                                                                          for c in secret) else "") + ")")
    return out


def client(creds: dict[str, str] | None = None):
    import boto3
    from botocore.config import Config

    c = creds or load_credentials()
    return boto3.client("s3", aws_access_key_id=c["AWS_ACCESS_KEY_ID"],
                        aws_secret_access_key=c["AWS_SECRET_ACCESS_KEY"],
                        region_name=c.get("AWS_DEFAULT_REGION") or "ap-northeast-1",
                        config=Config(retries={"max_attempts": 5, "mode": "standard"}))


def list_prefixes(s3, bucket: str, prefix: str = "") -> list[str]:
    r = s3.list_objects_v2(Bucket=bucket, Prefix=prefix, Delimiter="/", RequestPayer="requester", MaxKeys=1000)
    return [p["Prefix"] for p in r.get("CommonPrefixes", [])]


def list_keys(s3, bucket: str, prefix: str, limit: int = 5000) -> list[dict]:
    out, token = [], None
    while len(out) < limit:
        kw = dict(Bucket=bucket, Prefix=prefix, RequestPayer="requester", MaxKeys=1000)
        if token:
            kw["ContinuationToken"] = token
        r = s3.list_objects_v2(**kw)
        out += [{"key": o["Key"], "size": o["Size"]} for o in r.get("Contents", [])]
        if not r.get("IsTruncated"):
            break
        token = r["NextContinuationToken"]
    return out


def fetch(s3, bucket: str, key: str) -> bytes:
    return s3.get_object(Bucket=bucket, Key=key, RequestPayer="requester")["Body"].read()


def decompress(blob: bytes, key: str) -> bytes:
    if key.endswith(".lz4"):
        import lz4.frame

        return lz4.frame.decompress(blob)
    return blob


def _err(e: Exception) -> str:
    code = getattr(e, "response", {}).get("Error", {}).get("Code") if hasattr(e, "response") else None
    return f"{type(e).__name__}{f' ({code})' if code else ''}: {str(e)[:200]}"


def _recent_days(n: int) -> list[str]:
    now = time.time()
    return [time.strftime("%Y%m%d", time.gmtime(now - d * 86400)) for d in range(1, n + 1)]


def probe(out: Path = PROBE_OUT, raw_dir: Path | None = None) -> Path:
    """Every step is recorded (errors included), so one run tells what works: identity, listing, direct gets."""
    import pandas as pd

    raw_dir = raw_dir or PROJECT_ROOT / "data" / "hl_archive" / "raw"
    creds = load_credentials()
    lines = [f"# HL archive probe ({time.strftime('%Y-%m-%d %H:%M')})", ""]
    try:
        import boto3

        ident = boto3.client("sts", aws_access_key_id=creds["AWS_ACCESS_KEY_ID"],
                             aws_secret_access_key=creds["AWS_SECRET_ACCESS_KEY"],
                             region_name="us-east-1").get_caller_identity()
        lines.append(f"- identity: OK, user `{ident['Arn'].rsplit('/', 1)[-1]}`")
    except Exception as e:  # noqa: BLE001
        lines.append(f"- identity: {_err(e)}")
    s3 = client(creds)
    for b in BUCKETS:
        try:
            top = list_prefixes(s3, b)
            lines.append(f"- list `{b}`: OK, top-level {top[:20]}")
            for pfx in top[:12]:
                try:
                    keys = list_keys(s3, b, pfx, limit=1000)
                    sizes = sorted(k["size"] for k in keys)
                    lines.append(f"  - `{pfx}`: {len(keys)}{'+' if len(keys) >= 1000 else ''} keys, median "
                                 f"{sizes[len(sizes) // 2] if sizes else 0:,} B, e.g. "
                                 f"{[k['key'] for k in keys[:2]] + [k['key'] for k in keys[-1:]]}")
                except Exception as e:  # noqa: BLE001
                    lines.append(f"  - `{pfx}`: {_err(e)}")
        except Exception as e:  # noqa: BLE001
            lines.append(f"- list `{b}`: {_err(e)}")

    # direct gets by documented key patterns (no listing needed); the archive is updated about monthly
    got = None
    tried = []
    for day in _recent_days(75):
        key = f"asset_ctxs/{day}.csv.lz4"
        try:
            blob = fetch(s3, "hyperliquid-archive", key)
            got = (key, blob)
            break
        except Exception as e:  # noqa: BLE001
            code = _err(e)
            tried.append(code.split(":")[0])
            if "AccessDenied" in code and len(tried) >= 3 and all("AccessDenied" in t for t in tried):
                lines.append(f"- get `{key}` (and 2 earlier days): {code}")
                break
    # S3 answers AccessDenied (not NoSuchKey) for a missing key when listing is not allowed, so also try keys
    # that must exist: the example from Hyperliquid's docs and old dates
    for key in ("market_data/20230916/9/l2Book/SOL.lz4", "asset_ctxs/20240101.csv.lz4",
                "asset_ctxs/20250101.csv.lz4"):
        try:
            blob = fetch(s3, "hyperliquid-archive", key)
            lines.append(f"- get `{key}`: OK ({len(blob):,} B)")
            if got is None and key.startswith("asset_ctxs/"):
                got = (key, blob)
        except Exception as e:  # noqa: BLE001
            lines.append(f"- get `{key}`: {_err(e)}")
    if got is None and tried and "AccessDenied" not in tried[-1]:
        lines.append(f"- get asset_ctxs for the last 75 days: none found (last error {tried[-1]})")
    if got:
        key, blob = got
        data = decompress(blob, key)
        raw_dir.mkdir(parents=True, exist_ok=True)
        (raw_dir / Path(key).name.replace(".lz4", "")).write_bytes(data)
        df = pd.read_csv(io.BytesIO(data), dtype=str, nrows=200_000)
        lines += ["", f"## asset_ctxs sample `{key}`",
                  f"{len(blob) / 1e6:.2f} MB compressed, {len(data) / 1e6:.1f} MB raw, {len(df)} rows read",
                  f"columns: {list(df.columns)}", "", "```", df.head(5).to_csv(index=False), "```"]
        for c in df.columns[:3]:
            lines.append(f"- `{c}`: {df[c].nunique()} distinct, e.g. {df[c].iloc[:3].tolist()}")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out
