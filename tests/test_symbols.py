from botterter.adapters.symbols import candidate_bases, resolve_reference_symbols


def test_candidate_bases_k_prefix():
    assert candidate_bases("kPEPE") == ["1000PEPE", "PEPE", "kPEPE"]
    assert candidate_bases("BTC") == ["BTC"]
    assert candidate_bases("k") == ["k"]


def test_resolve_accepts_matching_price_and_rejects_scale_mismatch():
    hl = {"BTC": 100_000.0, "kPEPE": 0.012, "FOO": 1.0}
    markets = {
        "BTC/USDT:USDT": {"active": True},
        "1000PEPE/USDT:USDT": {"active": True},
        "FOO/USDT:USDT": {"active": True},
    }
    marks = {"BTC/USDT:USDT": 100_050.0, "1000PEPE/USDT:USDT": 0.01201, "FOO/USDT:USDT": 2.0}
    out = resolve_reference_symbols(hl, markets, marks, 0.05)
    assert out == {"BTC": "BTC/USDT:USDT", "kPEPE": "1000PEPE/USDT:USDT"}  # FOO: different asset


def test_resolve_skips_inactive():
    out = resolve_reference_symbols({"BTC": 1.0}, {"BTC/USDT:USDT": {"active": False}}, {"BTC/USDT:USDT": 1.0}, 0.05)
    assert out == {}
