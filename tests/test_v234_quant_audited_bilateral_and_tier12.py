# -*- coding: utf-8 -*-
"""
tests/test_v234_quant_audited_bilateral_and_tier12.py
Validação TDD V234 — Configuração Aprovada no Backtest Quantitativo 45d OKX (PF 2.30 / OOS PF 1.53):
1. Trava Macro Bilateral Estrita:
   - LONG exige 1D BULL + 4H BULL + 2H BULL (restaura V229 canônica, sem atalho de repique 1D).
   - SHORT exige 4H BEAR + 2H BEAR (proibido vender contra puxada de alta 2H/4H do Bitcoin).
2. Trava Real de Caixa 2H (Pos 2H):
   - SHORT bloqueia entradas abaixo de 55.0% da caixa de 24h (fim das vendas de fundo em 28%-35%).
   - LONG bloqueia entradas acima de 45.0% da caixa de 24h (fim das compras de topo em 74%-79%).
3. Frota Soberana de Liquidez Institucional $500k (Tier 1 & Tier 2):
   - Autoriza BTC, ETH, SOL, XRP, BNB, AVAX, LINK, DOGE.
   - Bloqueia altcoins Tier 3 ilíquidas (CRV, FIL, HBAR, SEI) que pagam $1,500+ de slippage em 50X.
4. Expansão 2+2+2+2 Realmente Autofinanciada (Degrau 2 >= +30% ROI travado):
   - Trade com stop raso (+8% ou +18% ROI) ainda conta como slot ocupado para fins de não destravar Slot 3 prematuramente;
     apenas trades com stop_roi >= 30.0% (Degrau 2, >= +$2,000 líquidos garantidos) liberam novos slots de expansão.
"""
import os
import sys
import pytest

sys.path.insert(0, os.path.abspath("backend"))

from app.services.laya_router_service import laya_router_service


def test_strict_bilateral_macro_lock_long_and_short():
    """LONG exige 1D+4H+2H BULL estrito; SHORT exige 4H+2H BEAR estrito."""
    # Caso 1: 4H+2H BULL mas 1D BEAR (mesmo com preço >= SMA8 no 1D) -> LONG DEVE SER VETADO!
    laya_router_service._btc_2h_dir = "BULL"
    laya_router_service._btc_4h_dir = "BULL"
    laya_router_service._btc_1d_dir = "BEAR"
    laya_router_service._btc_1d_above_sma8 = True
    assert laya_router_service.is_htf_macro_long_allowed({"direction": "LONG"}) is False

    # Caso 2: 1D+4H+2H todos BULL -> LONG AUTORIZADO, e SHORT VETADO!
    laya_router_service._btc_1d_dir = "BULL"
    assert laya_router_service.is_htf_macro_long_allowed({"direction": "LONG"}) is True
    assert laya_router_service.is_htf_macro_short_allowed({"direction": "SHORT"}) is False

    # Caso 3: 2H BEAR mas 4H ainda BULL -> SHORT VETADO (não vende contra 4H de alta)!
    laya_router_service._btc_2h_dir = "BEAR"
    laya_router_service._btc_4h_dir = "BULL"
    assert laya_router_service.is_htf_macro_short_allowed({"direction": "SHORT"}) is False

    # Caso 4: 4H BEAR + 2H BEAR -> SHORT AUTORIZADO!
    laya_router_service._btc_4h_dir = "BEAR"
    assert laya_router_service.is_htf_macro_short_allowed({"direction": "SHORT"}) is True


def test_tier1_tier2_institutional_500k_liquidity_filter():
    """Apenas Tier 1 e Tier 2 (BTC, ETH, SOL, XRP, BNB, AVAX, LINK, DOGE) podem abrir lote $500k 50X."""
    for good in ("BTC-USDT-SWAP", "ETHUSDT", "SOL-USDT-SWAP", "XRPUSDT", "LINK-USDT-SWAP", "AVAXUSDT", "DOGE-USDT-SWAP"):
        assert laya_router_service.is_institutional_500k_liquid(good) is True, f"{good} deveria ser aprovado"

    for illiquid_t3 in ("CRV-USDT-SWAP", "FIL-USDT-SWAP", "HBAR-USDT-SWAP", "SEIUSDT", "OP-USDT-SWAP"):
        assert laya_router_service.is_institutional_500k_liquid(illiquid_t3) is False, f"{illiquid_t3} (Tier 3) deve ser bloqueado"


def test_2h_box_edge_guard_blocks_selling_bottom_and_buying_top():
    """Proíbe vender abaixo de 55% da caixa de 2H (como FIL 28% e BTC 35%) e comprar acima de 45% (como BTC 79%)."""
    assert laya_router_service.is_2h_box_position_valid("SHORT", 28.0) is False
    assert laya_router_service.is_2h_box_position_valid("SHORT", 35.0) is False
    assert laya_router_service.is_2h_box_position_valid("SHORT", 50.0) is False
    assert laya_router_service.is_2h_box_position_valid("SHORT", 56.0) is True
    assert laya_router_service.is_2h_box_position_valid("SHORT", 82.0) is True

    assert laya_router_service.is_2h_box_position_valid("LONG", 79.0) is False
    assert laya_router_service.is_2h_box_position_valid("LONG", 74.0) is False
    assert laya_router_service.is_2h_box_position_valid("LONG", 42.0) is True


def test_snowball_expansion_requires_degrau2_real_profit_lock():
    """Slot 3+ só destrava quando trade anterior já travou >= +30% ROI (Degrau 2), nunca com +8% ou +18% raso."""
    shallow_be_trade = {
        "symbol": "BTC-USDT-SWAP",
        "direction": "SHORT",
        "entry_price": 46569.5,
        "stop_loss": 46494.9,  # +8% ROI apenas
        "flash_state": {"stop_roi": 8.0, "active_level": "BREAKEVEN_PROTETIVO_TAXAS"},
    }
    degrau1_trade = {
        "symbol": "BTC-USDT-SWAP",
        "direction": "SHORT",
        "entry_price": 46569.5,
        "stop_loss": 46400.0,  # +18% ROI
        "flash_state": {"stop_roi": 18.0, "active_level": "BREAKEVEN_PROTETIVO_TAXAS"},
    }
    degrau2_trade = {
        "symbol": "BTC-USDT-SWAP",
        "direction": "SHORT",
        "entry_price": 46569.5,
        "stop_loss": 46240.0,  # +35% ROI travado (Degrau 2)
        "flash_state": {"stop_roi": 35.0, "active_level": "BREAKEVEN_LUCRO_75"},
    }

    assert laya_router_service.count_unprotected_risk_trades([shallow_be_trade]) == 1
    assert laya_router_service.count_unprotected_risk_trades([degrau1_trade]) == 1
    assert laya_router_service.count_unprotected_risk_trades([degrau2_trade]) == 0
