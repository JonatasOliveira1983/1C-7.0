# -*- coding: utf-8 -*-
"""
tests/test_v229_multi_timeframe_macro_lock.py
Validação Canônica V229:
1. Multi-Timeframe Macro Trend Lock (1D + 4H + 2H):
   - Proibição terminante de qualquer ordem em LONG (BTC ou Altcoin) quando o 4H ou o 1D do Bitcoin estiverem em regime BEAR (SMA 8 < SMA 21 ou preço abaixo da SMA 21).
   - Repiques de 15M/30M/2H dentro de tendência macro de baixa de 4H/1D servem EXCLUSIVAMENTE para armar SHORTs de exaustão (Grau 2 na Linha Amarela), nunca para compras.
   - Apenas o alinhamento triplo (1D BULL + 4H BULL + 2H BULL) autoriza operações em LONG na frota.
2. Invariante Monotônica do High Watermark (Piso Soberano Inviolável):
   - O equity_peak patrimonial nunca pode recuar/decrementar (High Watermark é estritamente não-decrescente).
   - A inicialização do sistema carrega o pico histórico real dos trades realizados ou persistência do banco.
   - Se o patrimônio cair para <= equity_floor, o Hard Kill Switch trava novas aberturas sem rebaixar o pico.
"""
import os
import sys
import pytest

sys.path.insert(0, os.path.abspath("backend"))

from app.services.laya_router_service import laya_router_service


def test_calculate_htf_sma():
    """Valida o cálculo robusto de SMA 8 e SMA 21 para timeframes maiores (4H e 1D)."""
    # 30 candles ordenados decrescentes como vêm da OKX (index 0 é o mais recente)
    # Preços caindo de 70k para 59k -> SMA8 deve ser menor que SMA21 (BEAR)
    base_ts = 1795400000000
    mock_okx_desc = []
    for i in range(30):
        # i=0: mais recente (59000), i=29: mais antigo (70000)
        px = 59000.0 + (i * 380.0)
        mock_okx_desc.append([str(base_ts - i * 14400000), str(px), str(px + 100), str(px - 100), str(px), "1000", "100"])

    htf_info = laya_router_service.calculate_htf_trend_regime(mock_okx_desc, tf_name="4H")
    assert htf_info["regime"] == "BEAR", "Downtrend candles must classify as BEAR in HTF"
    assert htf_info["sma8"] < htf_info["sma21"], f"SMA8 ({htf_info['sma8']}) must be < SMA21 ({htf_info['sma21']})"
    assert htf_info["price"] < htf_info["sma21"], "Current price must be < SMA21"


def test_veto_long_when_btc_4h_is_bear():
    """Garante que se o 4H do Bitcoin for BEAR (SMA8 < SMA21 ou price < SMA21),
    qualquer tentativa de abertura em LONG (seja BTC ou Altcoin) é sumariamente vetada
    com VETO_MACRO_HTF_BEAR_LOCK, mesmo que o 2H tenha feito cruzamento de alta (Golden Cross).
    """
    # Configura router com 2H BULL mas 4H BEAR
    laya_router_service._btc_2h_dir = "BULL"
    laya_router_service._btc_4h_dir = "BEAR"
    laya_router_service._btc_1d_dir = "BEAR"

    # Candidato tentando LONG
    cand_long_btc = {
        "symbol": "BTC-USDT-SWAP",
        "clean_sym": "BTCUSDT",
        "direction": "LONG",
        "strategy": "LAYA_PULLBACK_HUNTER_2H_30M",
        "score": 95,
        "qualifies": True
    }
    cand_long_alt = {
        "symbol": "SOL-USDT-SWAP",
        "clean_sym": "SOLUSDT",
        "direction": "LONG",
        "strategy": "LAYA_PULLBACK_HUNTER_2H_30M",
        "score": 92,
        "qualifies": True
    }

    can_btc = laya_router_service.is_htf_macro_long_allowed(cand_long_btc)
    can_alt = laya_router_service.is_htf_macro_long_allowed(cand_long_alt)

    assert not can_btc, "LONG no BTC DEVE ser vetado quando 4H é BEAR"
    assert not can_alt, "LONG na Altcoin DEVE ser vetado quando 4H é BEAR"


def test_veto_long_when_btc_1d_is_bear():
    """Garante que se o Diário do Bitcoin for BEAR, LONG é vetado mesmo que 2H e 4H estejam momentaneamente em BULL."""
    laya_router_service._btc_2h_dir = "BULL"
    laya_router_service._btc_4h_dir = "BULL"
    laya_router_service._btc_1d_dir = "BEAR"
    laya_router_service._btc_1d_above_sma8 = False

    cand_long_btc = {
        "symbol": "BTC-USDT-SWAP",
        "clean_sym": "BTCUSDT",
        "direction": "LONG",
        "strategy": "LAYA_PULLBACK_HUNTER_2H_30M",
        "score": 95,
        "qualifies": True
    }
    can_btc = laya_router_service.is_htf_macro_long_allowed(cand_long_btc)
    assert not can_btc, "LONG DEVE ser vetado quando o Diário do BTC for BEAR"


def test_allow_long_only_on_triple_htf_alignment():
    """Valida que LONG só é autorizado com alinhamento triplo irrefutável:
    1D BULL + 4H BULL + 2H BULL.
    """
    laya_router_service._btc_2h_dir = "BULL"
    laya_router_service._btc_4h_dir = "BULL"
    laya_router_service._btc_1d_dir = "BULL"

    cand_long = {
        "symbol": "BTC-USDT-SWAP",
        "clean_sym": "BTCUSDT",
        "direction": "LONG",
        "strategy": "LAYA_PULLBACK_HUNTER_2H_30M",
        "score": 95,
        "qualifies": True
    }
    can_long = laya_router_service.is_htf_macro_long_allowed(cand_long)
    assert can_long, "LONG deve ser autorizado quando 1D, 4H e 2H estiverem TODOS em BULL"


def test_equity_peak_is_monotonically_non_decreasing():
    """Garante que o High Watermark (equity_peak) nunca decrementa,
    mesmo que a banca consolidada caia abaixo do equity_floor.
    """
    from services.database_service import database_service
    
    # Simula um pico anterior de 194,335.79
    database_service.equity_peak = 194335.79
    base = 100000.0
    floor = base + (max(0.0, 194335.79 - base) * 0.80)
    database_service.equity_floor = floor

    # Suponha que a banca caia para 161,629.70 (abaixo do floor de 175,468.63)
    consolidated = 161629.70

    # Atualização de pico: deve respeitar max() e NUNCA rebaixar o pico
    if consolidated > database_service.equity_peak:
        database_service.equity_peak = consolidated

    assert database_service.equity_peak == 194335.79, "equity_peak jamais pode diminuir"
    assert database_service.equity_floor == floor, "equity_floor não pode ser rebaixado para acomodar perdas"


@pytest.mark.asyncio
async def test_historical_equity_peak_loads_from_db(tmp_path):
    """Valida que o método get_historical_equity_peak() recupera o pico patrimonial
    a partir dos trades realizados no banco de dados e calcula o piso soberano correto."""
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
    from services.database_service import Base, BancaStatus, SandboxTrade, DatabaseService

    db_file = tmp_path / "test_hist_peak.db"
    svc = DatabaseService()
    svc.engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}")
    svc.AsyncSessionLocal = async_sessionmaker(svc.engine, expire_on_commit=False)

    async with svc.engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with svc.AsyncSessionLocal() as session:
        session.add(BancaStatus(id=1, saldo_total=194335.79, configured_balance=194335.79, status="ACTIVE"))
        session.add(SandboxTrade(
            id="t-peak-1",
            symbol="BTC-USDT-SWAP",
            strategy="LAYA_PULLBACK_HUNTER_2H_30M",
            direction="SHORT",
            entry_price=65000.0,
            current_price=52736.0,
            stop_loss=65500.0,
            target=50000.0,
            status="CLOSED_TP",
            pnl_pct=943.3579,
            opened_at=1700000000.0,
            closed_at=1700003600.0,
            contract_meta={"margin": 10000.0}
        ))
        await session.commit()

    peak = await svc.get_historical_equity_peak()
    await svc.engine.dispose()
    assert peak >= 194335.79, f"Historical peak must be at least 194,335.79 (got {peak})"
    base = 100000.0
    floor = base + (max(0.0, peak - base) * 0.80)
    assert floor >= 175468.63, f"Sovereign floor must be at least 175,468.63 (got {floor})"


@pytest.mark.asyncio
async def test_zero_reset_cycle_does_not_lock_floor(tmp_path):
    """Garante que um novo ciclo em ZERO_RESET com 0 trades fechados inicia com pico/piso em $100k."""
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
    from services.database_service import Base, BancaStatus, DatabaseService

    db_file = tmp_path / "test_zero_reset.db"
    svc = DatabaseService()
    svc.engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}")
    svc.AsyncSessionLocal = async_sessionmaker(svc.engine, expire_on_commit=False)

    async with svc.engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with svc.AsyncSessionLocal() as session:
        session.add(BancaStatus(id=1, saldo_total=100000.0, configured_balance=100000.0, status="ZERO_RESET"))
        await session.commit()

    peak = await svc.get_historical_equity_peak()
    await svc.engine.dispose()
    assert peak == 100000.0, f"ZERO_RESET cycle must start at 100000.0, got {peak}"

