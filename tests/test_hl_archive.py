"""HL archive credentials: read from a file, never echoed in errors."""
import pytest

from botterter.data.hl_archive import CredentialsUnavailable, load_credentials


def test_credentials_parse_bom_and_quotes(tmp_path):
    p = tmp_path / "aws.env"
    p.write_bytes('﻿AWS_ACCESS_KEY_ID="AKIAABCDEFGHIJKLMNOP"\n# c\nAWS_SECRET_ACCESS_KEY=a1/+a1/+a1/+a1/+a1/+a1/+a1/+a1/+a1/+a1/+\n'.encode("utf-8"))
    assert load_credentials(p) == {"AWS_ACCESS_KEY_ID": "AKIAABCDEFGHIJKLMNOP", "AWS_SECRET_ACCESS_KEY": "a1/+" * 10}


def test_missing_secret_is_reported_without_values(tmp_path):
    p = tmp_path / "aws.env"
    p.write_text("AWS_ACCESS_KEY_ID=AKIAEXAMPLE\n", encoding="utf-8")
    with pytest.raises(CredentialsUnavailable) as e:
        load_credentials(p)
    assert "AKIAEXAMPLE" not in str(e.value) and "AWS_SECRET_ACCESS_KEY" in str(e.value)
    with pytest.raises(CredentialsUnavailable):
        load_credentials(tmp_path / "nope.env")


def test_shape_problems_do_not_reveal_values(tmp_path):
    p = tmp_path / "aws.env"
    p.write_text("AWS_ACCESS_KEY_ID=AKIAABCDEFGHIJKLMNOP\nAWS_SECRET_ACCESS_KEY=abcＡdef\n", encoding="utf-8")
    with pytest.raises(CredentialsUnavailable) as e:
        load_credentials(p)
    msg = str(e.value)
    assert "non-ASCII" in msg and "found 7 characters" in msg and "abc" not in msg
