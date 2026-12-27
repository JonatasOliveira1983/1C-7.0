"""
TDD Suite — Elite11IntelService (V238: LSR, OI, Funding, S/R 4H & Zonas de Liquidacao)
"""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from services.elite11_intel_service import (
    ELITE_11_LIST,
    classify_lsr_crowd,
    compute_sr_and_liquidations,
)


def test_elite11_universe_has_11_exact_pairs():
    assert len(ELITE_11_LIST) == 11
    assert "BTC-USDT-SWAP" in ELITE_11_LIST
    assert "LTC-USDT-SWAP" in ELITE_11_LIST


def test_compute_sr_and_liquidations_bounds_and_magnet():
    res = compute_sr_and_liquidations(
        price=50_000.0,
        highs=[51_200.0, 52_500.0, 50_800.0],
        lows=[48_500.0, 47_800.0, 49_100.0],
        atr14=600.0,
    )
    assert res["support_4h"] == 47_800.0
    assert res["resistance_4h"] == 52_500.0
    assert res["dist_support_pct"] > 0
    assert res["dist_resistance_pct"] > 0
    assert res["liq_short_zone"] > 50_000.0
    assert res["liq_long_zone"] < 50_000.0
    assert res["liq_magnet"] in ("SHORT_SQUEEZE_ACIMA", "LONG_LIQ_ABAIXO", "EQUILIBRADO")


def test_classify_lsr_crowd():
    assert classify_lsr_crowd(1.65) == "VAREJO_SUPER_LONG"
    assert classify_lsr_crowd(1.30) == "LONG_DOMINANTE"
    assert classify_lsr_crowd(1.05) == "EQUILIBRADO"
    assert classify_lsr_crowd(0.85) == "SHORT_DOMINANTE"
    assert classify_lsr_crowd(0.65) == "VAREJO_SUPER_SHORT"
