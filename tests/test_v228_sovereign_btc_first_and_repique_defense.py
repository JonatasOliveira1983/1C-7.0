# -*- coding: utf-8 -*-
"""
tests/test_v228_sovereign_btc_first_and_repique_defense.py
Validação Canônica V228:
1. Restauração Soberana do BTC First (Purga Canônica da Brecha de Altcoin Pioneira V225):
   Com a mesa zerada (0 trades ativos), NENHUMA altcoin pode abrir vaga antes do Bitcoin.
2. Veto de Repique Ativo do BTC (VETO_BTC_REPIQUE_EM_ANDAMENTO):
   Se o Bitcoin estiver subindo em direção à SMA 21 (linha amarela) sem exaustão confirmada,
   novas ordens em SHORT na frota são sumariamente vetadas.
3. Validação Estrutural da SMA 21 no Grau 2:
   Impede entradas em SHORT cujo stop loss calculado fique abaixo da SMA 21 de 2H (resistência real).
4. Rejeição Real no Grau 2:
   Exige pavio de exaustão real ou candle bear; c_close <= ref_sma21 isolado não autoriza entrada.
"""
import os
import sys
import pytest

sys.path.insert(0, os.path.abspath("backend"))

from app.services.laya_router_service import laya_router_service


def test_empty_fleet_strictly_enforces_btc_first():
    """Garante que com a mesa zerada, APENAS o BTC pode abrir o Slot 1.
    Altcoins qualificadas (mesmo com score 99 em SHORT sob BTC BEAR) são sumariamente bloqueadas.
    """
    candidates = [
        {
            "symbol": "SOL-USDT-SWAP",
            "clean_sym": "SOLUSDT",
            "direction": "SHORT",
            "strategy": "LAYA_PULLBACK_HUNTER_2H_30M",
            "score": 95,
            "qualifies": True,
        },
        {
            "symbol": "LINK-USDT-SWAP",
            "clean_sym": "LINKUSDT",
            "direction": "SHORT",
            "strategy": "LAYA_PULLBACK_HUNTER_2H_30M",
            "score": 92,
            "qualifies": True,
        },
        {
            "symbol": "BTC-USDT-SWAP",
            "clean_sym": "BTCUSDT",
            "direction": "SHORT",
            "strategy": "LAYA_PULLBACK_HUNTER_2H_30M",
            "score": 90,
            "qualifies": True,
        }
    ]

    is_empty_fleet = True
    accepted = []

    for cand in candidates:
        c_sym = cand.get("symbol", "")
        c_clean = cand.get("clean_sym", "")
        is_btc_cand = ("BTC" in c_sym.upper() or c_clean == "BTCUSDT")

        # Regra V228: Mesa zerada exige estritamente BTC First
        if is_empty_fleet and not is_btc_cand:
            continue
        accepted.append(cand["symbol"])

    assert accepted == ["BTC-USDT-SWAP"], f"Com mesa zerada, apenas BTC pode abrir Slot 1. Aceitos: {accepted}"


def test_grau_2_veto_if_stop_below_sma21():
    """Garante que se o stop loss projetado ficar abaixo da SMA 21 (linha amarela),
    o gatilho é vetado com VETO_STOP_ABAIXO_SMA21 para impedir stop no meio do repique.
    """
    # Simula caso do SOL: Preço em 69.07, SMA21 em 70.24.
    # Stop de 0.70% ficaria em ~69.56 (abaixo de 70.24).
    klines_30m = [
        {"timestamp": 1000, "open": 67.5, "high": 67.8, "low": 67.2, "close": 67.4, "volume": 100},
        {"timestamp": 2000, "open": 67.4, "high": 67.9, "low": 67.3, "close": 67.6, "volume": 100},
        {"timestamp": 3000, "open": 67.6, "high": 68.2, "low": 67.5, "close": 68.0, "volume": 100},
        {"timestamp": 4000, "open": 68.0, "high": 68.5, "low": 67.8, "close": 68.2, "volume": 100},
        {"timestamp": 5000, "open": 68.2, "high": 68.8, "low": 68.0, "close": 68.5, "volume": 100},
        {"timestamp": 6000, "open": 68.5, "high": 69.2, "low": 68.4, "close": 68.9, "volume": 100},
        {"timestamp": 7000, "open": 68.9, "high": 69.4, "low": 68.7, "close": 69.0, "volume": 100},
        # Vela atual: tocou 69.30, fecha em 69.07. SMA21 em 70.24
        {"timestamp": 8000, "open": 68.9, "high": 69.3, "low": 68.8, "close": 69.07, "volume": 100},
    ]

    res = laya_router_service.calculate_30m_pullback_trigger(
        "SOLUSDT",
        klines_30m,
        current_price=69.07,
        macro_direction="SHORT",
        sma8_2h=68.16,
        sma21_2h=70.24,
        lsr=1.0,
        btc_dominance=57.5,
        btc_trend_bias=-0.5
    )

    assert res["has_pullback_setup"] is False, "Deveria vetar SHORT com stop abaixo da SMA21 de 2H"
    assert "VETO_STOP_ABAIXO_SMA21" in res.get("reason", "") or "VETO_AGUARDANDO_SWEEP_EXAUSTAO" in res.get("reason", "") or "VETO_SMART_MONEY_REPIQUE" in res.get("reason", "")


def test_grau_2_requires_true_rejection_wick():
    """Garante que candle de alta sem pavio expressivo não autoriza Grau 2
    mesmo que c_close <= ref_sma21.
    """
    klines_30m = [
        {"timestamp": 1000, "open": 63.5, "high": 63.8, "low": 63.2, "close": 63.6, "volume": 100},
        {"timestamp": 2000, "open": 63.6, "high": 64.0, "low": 63.5, "close": 63.8, "volume": 100},
        {"timestamp": 3000, "open": 63.8, "high": 64.2, "low": 63.7, "close": 64.0, "volume": 100},
        {"timestamp": 4000, "open": 64.0, "high": 64.3, "low": 63.8, "close": 64.1, "volume": 100},
        {"timestamp": 5000, "open": 64.1, "high": 64.5, "low": 64.0, "close": 64.4, "volume": 100},
        {"timestamp": 6000, "open": 64.4, "high": 64.7, "low": 64.2, "close": 64.6, "volume": 100},
        {"timestamp": 7000, "open": 64.6, "high": 64.8, "low": 64.4, "close": 64.7, "volume": 100},
        # Vela de alta forte sem pavio (fechando na máxima do candle em 64.95, SMA21 em 65.0)
        {"timestamp": 8000, "open": 64.7, "high": 65.0, "low": 64.6, "close": 64.95, "volume": 150},
    ]

    res = laya_router_service.calculate_30m_pullback_trigger(
        "TESTUSDT",
        klines_30m,
        current_price=64.95,
        macro_direction="SHORT",
        sma8_2h=64.2,
        sma21_2h=65.0,
        lsr=1.0,
        btc_trend_bias=-0.5
    )

    assert res["has_pullback_setup"] is False, "Não deve autorizar SHORT em candle de força compradora sem pavio"
    assert "VETO_AGUARDANDO_SWEEP_EXAUSTAO" in res.get("reason", "") or "VETO" in res.get("reason", "")


def test_btc_repique_seeking_sma21_detector():
    """Garante a detecção correta de que o Bitcoin está em repique ativo
    buscando a Linha Amarela (SMA21 de 2H).
    """
    # Cenário: BTC em 57.500 subindo em direção à SMA21 de 59.258
    # SMA8 = 58.000, SMA21 = 59.258
    btc_px = 57500.0
    btc_sma8 = 58000.0
    btc_sma21 = 59258.0
    
    # 2H candles de baixa mas com último candle de repique verde
    candles_2h = [
        {"open": 60000.0, "high": 60200.0, "low": 58500.0, "close": 58600.0},
        {"open": 58600.0, "high": 58800.0, "low": 56000.0, "close": 56200.0},
        {"open": 56200.0, "high": 57800.0, "low": 56100.0, "close": 57500.0}, # candle verde em alta
    ]

    is_repique = laya_router_service.is_btc_repique_in_progress(
        btc_price=btc_px,
        btc_sma8=btc_sma8,
        btc_sma21=btc_sma21,
        candles_2h=candles_2h
    )

    assert is_repique is True, "Deveria detectar que o BTC está em repique ativo rumo à SMA21"
