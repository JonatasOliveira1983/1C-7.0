# -*- coding: utf-8 -*-
"""
TDD Suite — Sala de Sinais 1Crypten Space (V241 + Radar Mola 30 Moedas)
"""
from backend.services.signal_room_service import (
    RADAR_30_UNIVERSE,
    analyze_mola_pos_pullback,
    compute_pivot_supertrend,
)


def _make_mola_pullback_long_candles(n: int = 80, strong_vol: bool = True):
    bars = []
    px = 1.0
    ts0 = 1700000000000
    # 1. Queda inicial para armar ST em -1
    for i in range(30):
        nxt = px * 0.995
        bars.append({"ts": ts0 + i * 3600000, "open": px, "high": px * 1.005, "low": nxt * 0.995, "close": nxt, "volume": 1000.0})
        px = nxt
    # 2. Virada forte de alta (vira Pivot SuperTrend para +1 e cruza SMA8 > SMA21)
    for i in range(30, 74):
        nxt = px * 1.006
        bars.append({"ts": ts0 + i * 3600000, "open": px, "high": nxt * 1.004, "low": px * 0.997, "close": nxt, "volume": 1100.0})
        px = nxt
    # 3. Pullback suave tocando a SMA8/SMA21 sem perder SuperTrend
    for i in range(74, 78):
        nxt = px * 0.996
        bars.append({"ts": ts0 + i * 3600000, "open": px, "high": px * 1.002, "low": nxt * 0.994, "close": nxt, "volume": 850.0})
        px = nxt
    # 4. Vela de retomada com ou sem explosao de volume
    vol_brk = 3200.0 if strong_vol else 900.0
    nxt = px * 1.015
    bars.append({"ts": ts0 + 78 * 3600000, "open": px, "high": nxt * 1.003, "low": px * 0.995, "close": nxt, "volume": vol_brk})
    return bars


def test_radar_universe_has_30_liquid_pairs_including_ena():
    assert len(RADAR_30_UNIVERSE) == 30
    assert "BTC-USDT-SWAP" in RADAR_30_UNIVERSE
    assert "ENA-USDT-SWAP" in RADAR_30_UNIVERSE


def test_pivot_supertrend_tracks_direction_changes():
    bars = _make_mola_pullback_long_candles(strong_vol=True)
    st_dir, st_sl = compute_pivot_supertrend(bars, prd=1, factor=2.0, atr_len=10)
    assert len(st_dir) == len(bars)
    assert st_dir[-1] == 1
    assert st_sl[-1] < bars[-1]["close"]


def test_mola_pos_pullback_detects_active_signal_with_volume_and_btc():
    bars = _make_mola_pullback_long_candles(strong_vol=True)
    res = analyze_mola_pos_pullback("ENA-USDT-SWAP", bars, btc_dir=1, timeframe="1H")
    assert res is not None
    assert res["coin"] == "ENA"
    assert res["side"] == "LONG"
    assert res["vol_strong"] is True
    assert res["btc_aligned"] is True
    assert res["status"] == "SINAL_ATIVO"
    assert res["stop_loss"] < res["price"]

    # Sem volume forte -> rebaixa para SINAL_MODERADO (nao SINAL_ATIVO)
    bars_weak = _make_mola_pullback_long_candles(strong_vol=False)
    res_weak = analyze_mola_pos_pullback("ENA-USDT-SWAP", bars_weak, btc_dir=1, timeframe="1H")
    assert res_weak is not None
    assert res_weak["vol_strong"] is False
    assert res_weak["status"] != "SINAL_ATIVO"
