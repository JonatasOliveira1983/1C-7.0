# -*- coding: utf-8 -*-
"""
tests/test_v232_symmetric_long_pullback_and_farol.py
Valida o rótulo dinâmico do Farol BTC em get_pulse() sob alinhamento triplo V229/V234.
"""
import os
import sys

sys.path.insert(0, os.path.abspath("backend"))

from app.services.laya_router_service import laya_router_service


def test_dynamic_farol_btc_label_in_pulse():
    """get_pulse() exibe FAROL BTC LONG quando 1D+4H+2H são BULL e FAROL BTC SHORT quando 2H é BEAR."""
    laya_router_service._btc_2h_dir = "BULL"
    laya_router_service._btc_4h_dir = "BULL"
    laya_router_service._btc_1d_dir = "BULL"
    laya_router_service.candidate_setups = {
        "BTCUSDT": {"symbol": "BTC-USDT-SWAP", "clean_sym": "BTCUSDT", "score": 92}
    }
    pulse = laya_router_service.get_pulse()
    assert "FAROL BTC LONG" in pulse["laya_intention"]

    laya_router_service._btc_2h_dir = "BEAR"
    laya_router_service._btc_4h_dir = "BEAR"
    laya_router_service._btc_1d_dir = "BEAR"
    pulse_bear = laya_router_service.get_pulse()
    assert "FAROL BTC SHORT" in pulse_bear["laya_intention"]
