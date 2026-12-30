# -*- coding: utf-8 -*-
"""
TDD Suite — Sala de Sinais 1Crypten Space (66 Criptos >=50x + Sniper 15m + Auditoria SQLite)
"""
from pathlib import Path

from backend.services.signal_audit_db import SignalAuditDB
from backend.services.signal_room_service import (
    CRYPTO_50X_FALLBACK,
    NON_CRYPTO_EXCLUSIONS,
    RADAR_30_UNIVERSE,
    analyze_entry_15m,
    analyze_entry_15m_5m_2nd,
    analyze_mola_pos_pullback,
    compute_pivot_supertrend,
)


def _make_mola_pullback_long_candles(n: int = 80, strong_vol: bool = True):
    bars = []
    px = 1.0
    ts0 = 1700000000000
    for i in range(30):
        nxt = px * 0.995
        bars.append({"ts": ts0 + i * 3600000, "open": px, "high": px * 1.005, "low": nxt * 0.995, "close": nxt, "volume": 1000.0})
        px = nxt
    for i in range(30, 74):
        nxt = px * 1.006
        bars.append({"ts": ts0 + i * 3600000, "open": px, "high": nxt * 1.004, "low": px * 0.997, "close": nxt, "volume": 1100.0})
        px = nxt
    for i in range(74, 78):
        nxt = px * 0.996
        bars.append({"ts": ts0 + i * 3600000, "open": px, "high": px * 1.002, "low": nxt * 0.994, "close": nxt, "volume": 850.0})
        px = nxt
    vol_brk = 3200.0 if strong_vol else 900.0
    nxt = px * 1.015
    bars.append({"ts": ts0 + 78 * 3600000, "open": px, "high": nxt * 1.003, "low": px * 0.995, "close": nxt, "volume": vol_brk})
    return bars


def test_radar_universe_has_30_liquid_pairs_including_ena():
    assert len(RADAR_30_UNIVERSE) == 30
    assert "BTC-USDT-SWAP" in RADAR_30_UNIVERSE
    assert "ENA-USDT-SWAP" in RADAR_30_UNIVERSE


def test_crypto_50x_fallback_has_66_pure_cryptos():
    assert len(CRYPTO_50X_FALLBACK) == 66
    assert "OP-USDT-SWAP" in CRYPTO_50X_FALLBACK
    assert "BTC-USDT-SWAP" in CRYPTO_50X_FALLBACK
    for sym in CRYPTO_50X_FALLBACK:
        coin = sym.replace("-USDT-SWAP", "")
        assert coin not in NON_CRYPTO_EXCLUSIONS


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
    # Niveis exatos OKX 50x: stop 1% cravado e trava +2.25% (+2% liquido)
    assert abs((res["price"] - res["stop_1pct"]) / res["price"] - 0.01) < 1e-4
    assert abs((res["lock_2pct_net"] - res["price"]) / res["price"] - 0.0225) < 1e-4

    bars_weak = _make_mola_pullback_long_candles(strong_vol=False)
    res_weak = analyze_mola_pos_pullback("ENA-USDT-SWAP", bars_weak, btc_dir=1, timeframe="1H")
    assert res_weak is not None
    assert res_weak["vol_strong"] is False
    assert res_weak["status"] != "SINAL_ATIVO"


def test_analyze_entry_15m_confirms_pullback_with_dry_volume():
    bars = _make_mola_pullback_long_candles(strong_vol=True)
    info = analyze_entry_15m(bars, direction=1)
    assert info["entry_15m_ready"] is True
    assert info["entry_15m_status"] == "ENTRADA_15M_CONFIRMADA"
    assert info["entry_15m_vol_dry"] is True


def test_analyze_entry_15m_5m_2nd_requires_second_breakout_candle():
    bars15 = _make_mola_pullback_long_candles(strong_vol=True)
    bars5_one = _make_mola_pullback_long_candles(strong_vol=True)
    # Com apenas 1 candle de retomada no 5m -> aguarda o 2o candle
    info1 = analyze_entry_15m_5m_2nd(bars15, bars5_one, direction=1)
    assert info1["entry_15m_ready"] is False
    assert info1["entry_15m_status"] == "AGUARDANDO_2_CANDLE_5M"

    # Adiciona 2o candle de 5m rompendo a maxima do 1o -> confirma entrada!
    last = bars5_one[-1]
    c2_close = last["high"] * 1.004
    bars5_two = bars5_one + [{
        "ts": last["ts"] + 300000,
        "open": last["close"],
        "high": c2_close * 1.001,
        "low": last["close"] * 0.999,
        "close": c2_close,
        "volume": 1500.0,
    }]
    info2 = analyze_entry_15m_5m_2nd(bars15, bars5_two, direction=1)
    assert info2["entry_15m_ready"] is True
    assert info2["entry_15m_status"] == "ENTRADA_5M_2C_CONFIRMADA"


def test_signal_audit_db_tracks_lock_2pct_and_stop_1pct_and_ranking(tmp_path: Path):
    db = SignalAuditDB(db_path=tmp_path / "test_signals_audit.db")

    # 1. OP SHORT: entra em 1.000, SL = 1.010, Lock +2% liq = 0.9775, Alvo S/R = 0.950
    s1 = db.open_simulation(
        signal_key="OP-USDT-SWAP_4H_1000",
        symbol="OP-USDT-SWAP",
        side="SHORT",
        entry_price=1.000,
        target_sr=0.950,
        entry_tf="15m",
    )
    assert s1 is not None
    assert abs(s1["stop_loss"] - 1.010) < 1e-6
    assert abs(s1["lock_2pct_price"] - 0.9775) < 1e-6

    # Preco cai para 0.975 -> trava +2% liquidos
    db.update_open_simulations({"OP-USDT-SWAP": 0.975})
    opens = db.get_open_simulations()
    assert len(opens) == 1
    assert opens[0]["locked_2pct"] == 1

    # Preco cai para 0.948 -> bate alvo S/R e fecha no lucro!
    db.update_open_simulations({"OP-USDT-SWAP": 0.948})
    assert len(db.get_open_simulations()) == 0

    # 2. SOL LONG: entra em 100.0, SL = 99.0 -> toma stop de 1%
    s2 = db.open_simulation(
        signal_key="SOL-USDT-SWAP_4H_2000",
        symbol="SOL-USDT-SWAP",
        side="LONG",
        entry_price=100.0,
        target_sr=106.0,
    )
    assert s2 is not None
    db.update_open_simulations({"SOL-USDT-SWAP": 98.9})

    ranking = db.get_coin_ranking()
    assert len(ranking) == 2
    assert ranking[0]["coin"] == "OP"
    assert ranking[0]["wins"] == 1
    assert ranking[0]["win_rate"] == 100.0
    assert ranking[0]["sum_net_pct"] > 4.5  # +5.00% bruto - 0.22% taxas = +4.78%
    assert ranking[1]["coin"] == "SOL"
    assert ranking[1]["losses"] == 1

    summary = db.get_summary_kpis()
    assert summary["total_signals"] == 2
    assert summary["wins"] == 1
    assert summary["losses"] == 1
    assert summary["best_coin"] == "OP"


def test_signal_audit_db_breakeven_1pct_and_always_active_trailing(tmp_path: Path):
    db = SignalAuditDB(db_path=tmp_path / "test_be_trail.db")

    # 1. Degrau 1 (Risco Zero em +1.0% -> trava +0.25%): FIL sobe +1.2% e devolve tudo -> sai no BREAKEVEN_0 (nao toma stop -1%)
    db.open_simulation(
        signal_key="FIL-USDT-SWAP_4H_1",
        symbol="FIL-USDT-SWAP",
        side="LONG",
        entry_price=1.000,
        target_sr=1.080,
        entry_tf="15m",
    )
    db.update_open_simulations({"FIL-USDT-SWAP": 1.012})  # arma BE em 1.0025
    opens = db.get_open_simulations()
    assert opens[0]["breakeven_1pct"] == 1
    db.update_open_simulations({"FIL-USDT-SWAP": 1.001})  # volta abaixo do BE -> fecha BREAKEVEN_0
    hist_fil = db.get_history(coin="FIL")
    assert hist_fil[0]["status"] == "BREAKEVEN_0"
    assert hist_fil[0]["net_pct"] >= 0.0

    # 2. Trailing sempre ativo apos +2.25% mesmo com target_sr longe (+10%): OP sobe +5.7% e recua 1.1% -> fecha WIN_TRAIL ~+4.48% liq!
    db.open_simulation(
        signal_key="OP-USDT-SWAP_4H_2",
        symbol="OP-USDT-SWAP",
        side="LONG",
        entry_price=1.000,
        target_sr=1.100,
        entry_tf="15m",
    )
    db.update_open_simulations({"OP-USDT-SWAP": 1.057})  # trava +2.25% e sobe trailing para 1.047
    db.update_open_simulations({"OP-USDT-SWAP": 1.045})  # bate trailing em 1.047
    hist_op = db.get_history(coin="OP")
    assert hist_op[0]["status"] == "WIN_TRAIL"
    assert hist_op[0]["net_pct"] > 4.2  # +4.70% bruto - 0.22% taxas = +4.48% liq (+224% ROI 50x!)

    # 3. Contador anti-manada (2 LONGs abertos nos ultimos 15 min)
    assert db.count_recent_opened("LONG", minutes=15) == 2

    # 4. KPIs explicitos (win_rate, loss_rate, be_rate, lock2_rate)
    kpis = db.get_summary_kpis()
    assert kpis["be_count"] == 1
    assert kpis["be_rate"] == 50.0
    assert kpis["win_rate"] == 50.0
    assert kpis["loss_rate"] == 0.0


def test_strict_btc_neutral_blocks_long_and_2h_sma_cross_gate():
    bars = _make_mola_pullback_long_candles(strong_vol=True)
    # Com btc_dir == 0 (NEUTRO), btc_aligned DEVE ser False (nao libera LONG em mercado indeciso)
    res_neutro = analyze_mola_pos_pullback("OP-USDT-SWAP", bars, btc_dir=0, timeframe="4H")
    assert res_neutro is not None
    assert res_neutro["btc_aligned"] is False

    # No 2H em queda (SMA8 < SMA21), bloqueia entrada LONG mesmo com 15m/5m positivos
    bars2h_bear = []
    px = 2.0
    for i in range(30):
        nxt = px * 0.992
        bars2h_bear.append({"ts": 1700000000000 + i * 7200000, "open": px, "high": px * 1.002, "low": nxt * 0.998, "close": nxt, "volume": 1000.0})
        px = nxt
    info_blocked = analyze_entry_15m_5m_2nd(bars, bars, direction=1, candles_2h=bars2h_bear)
    assert info_blocked["entry_15m_ready"] is False
    assert info_blocked["entry_15m_status"] == "AGUARDANDO_CRUZAMENTO_2H"


def test_a2_mode_uses_structural_atr_stop_skips_early_be_and_trails_uncapped(tmp_path: Path):
    db = SignalAuditDB(db_path=tmp_path / "test_a2.db")
    s = db.open_simulation(
        signal_key="A2_OP_4H_1",
        symbol="OP-USDT-SWAP",
        side="LONG",
        entry_price=1.000,
        target_sr=1.040,
        entry_tf="A2-4H",
        stop_loss_override=0.940,  # 6% structural ATR stop
    )
    assert s is not None
    assert abs(s["stop_loss"] - 0.940) < 1e-6

    # Sobe +1.2% e recua para +0.1% -> no modo A2 NAO arma BE +1% precoce (permanece OPEN!)
    db.update_open_simulations({"OP-USDT-SWAP": 1.012})
    db.update_open_simulations({"OP-USDT-SWAP": 1.001})
    assert len(db.get_open_simulations()) == 1

    # Dispara +6.0% (passa do S/R 1.040 sem teto!) e recua 1.1% -> sai no WIN_TRAIL ~+4.78% liq (+47.8% ROI @ 10x)
    db.update_open_simulations({"OP-USDT-SWAP": 1.060})
    db.update_open_simulations({"OP-USDT-SWAP": 1.048})
    hist = db.get_history(coin="OP")
    assert hist[0]["status"] == "WIN_TRAIL"
    assert hist[0]["net_pct"] > 4.5
    assert hist[0]["net_roi_50x"] > 45.0  # 10x ROI



