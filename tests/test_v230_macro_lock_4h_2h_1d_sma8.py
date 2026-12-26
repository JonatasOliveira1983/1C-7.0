# -*- coding: utf-8 -*-
"""
tests/test_v230_macro_lock_4h_2h_1d_sma8.py
Atualizado na V234 (após auditoria quantitativa Walk-Forward 45d OKX):
- Restaura o Alinhamento Triplo Estrito V229 (1D BULL + 4H BULL + 2H BULL) para LONG.
- Mantém o cálculo de above_sma8 em calculate_htf_trend_regime para telemetria, mas veta compras com 1D em BEAR.
"""
import os
import sys

sys.path.insert(0, os.path.abspath("backend"))

from app.services.laya_router_service import laya_router_service


def test_1d_above_sma8_flag_in_htf_regime():
    base_ts = 1795400000000
    closes_asc = [70000 - i * 400 for i in range(22)] + [61500, 62800, 64200]
    mock_okx_desc = []
    for idx, px in enumerate(reversed(closes_asc)):
        mock_okx_desc.append([str(base_ts - idx * 86400000), str(px), str(px + 200), str(px - 200), str(px), "1000", "100"])

    htf_1d = laya_router_service.calculate_htf_trend_regime(mock_okx_desc, tf_name="1D")
    assert htf_1d["above_sma8"] is True


def test_veto_long_when_1d_bear_even_if_above_sma8():
    """V229/V234: Com 1D em BEAR, LONG continua terminantemente vetado para impedir compra de topo de repique."""
    laya_router_service._btc_2h_dir = "BULL"
    laya_router_service._btc_4h_dir = "BULL"
    laya_router_service._btc_1d_dir = "BEAR"
    laya_router_service._btc_1d_above_sma8 = True

    cand_long = {"symbol": "BTC-USDT-SWAP", "clean_sym": "BTCUSDT", "direction": "LONG"}
    assert laya_router_service.is_htf_macro_long_allowed(cand_long) is False


def test_allow_long_when_1d_4h_2h_all_bull():
    laya_router_service._btc_2h_dir = "BULL"
    laya_router_service._btc_4h_dir = "BULL"
    laya_router_service._btc_1d_dir = "BULL"
    cand_long = {"symbol": "BTC-USDT-SWAP", "clean_sym": "BTCUSDT", "direction": "LONG"}
    assert laya_router_service.is_htf_macro_long_allowed(cand_long) is True
