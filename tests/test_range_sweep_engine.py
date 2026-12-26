# -*- coding: utf-8 -*-
"""
TDD Suite — RangeSweepEngine (Motor Lateral Isolado — Opção A)
==============================================================
Valida:
1. Regime Switch (Hurst Exponent + ADX + Range Width) — liga no lateral, desliga em tendência.
2. Anchored Session VWAP e CVD (Order Flow Absorption / Divergence).
3. Gatilhos simétricos de Liquidity Sweep + Range Reclaim (LONG e SHORT).
4. Fee-Survival Gate (distância mínima até VWAP para pagar taxas/slippage).
5. Gestão de Risco Isolada (TP1 VWAP + Breakeven, TP2 Borda Oposta, Stop no pavio, Time-Stop).
6. Simulador Walk-Forward com fricção real OKX (Taker vs Maker).
"""

import math
import pytest

from backend.services.range_sweep_engine import (
    RangeSweepConfig,
    RangeSweepEngine,
    compute_adx,
    compute_atr,
    compute_hurst_exponent,
    compute_implied_cvd,
    compute_session_vwap,
    evaluate_sideways_regime,
    simulate_backtest,
)


def _make_candle(ts: int, o: float, h: float, l: float, c: float, v: float = 1000.0):
    return {
        "ts": ts,
        "open": o,
        "high": h,
        "low": l,
        "close": c,
        "volume": v,
    }


def _build_sideways_candles(n: int = 80, center: float = 100.0, amp: float = 1.2):
    """Gera série perfeitamente oscilante (anti-persistente / lateral)."""
    candles = []
    base_ts = 1700000000000
    for i in range(n):
        # Oscilação rápida em torno da média (mean-reverting)
        phase = math.sin(i * 1.45) * amp
        prev_phase = math.sin((i - 1) * 1.45) * amp if i > 0 else 0.0
        o = center + prev_phase
        c = center + phase
        h = max(o, c) + 0.15
        l = min(o, c) - 0.15
        candles.append(_make_candle(base_ts + i * 900_000, o, h, l, c, 1200.0))
    return candles


def _build_trending_candles(n: int = 80, start: float = 100.0, step: float = 0.6):
    """Gera série fortemente direcional (tendência persistente)."""
    candles = []
    base_ts = 1700000000000
    price = start
    for i in range(n):
        o = price
        c = price + step
        h = c + 0.10
        l = o - 0.05
        candles.append(_make_candle(base_ts + i * 900_000, o, h, l, c, 1500.0))
        price = c
    return candles


class TestRegimeDetection:
    def test_hurst_detects_mean_reverting_vs_trending(self):
        sideways = _build_sideways_candles(80)
        trending = _build_trending_candles(80)

        h_side = compute_hurst_exponent([c["close"] for c in sideways])
        h_trend = compute_hurst_exponent([c["close"] for c in trending])

        assert h_side < 0.45, f"Esperado Hurst < 0.45 em série lateral, veio {h_side}"
        assert h_trend > 0.55, f"Esperado Hurst > 0.55 em tendência, veio {h_trend}"

    def test_adx_low_in_sideways_and_high_in_trend(self):
        sideways = _build_sideways_candles(80)
        trending = _build_trending_candles(80)

        adx_side = compute_adx(sideways, period=14)
        adx_trend = compute_adx(trending, period=14)

        assert adx_side < 25.0, f"ADX lateral deveria ser baixo, veio {adx_side}"
        assert adx_trend > 35.0, f"ADX em tendência deveria ser alto, veio {adx_trend}"

    def test_evaluate_sideways_regime_gates_correctly(self):
        cfg = RangeSweepConfig()
        sideways = _build_sideways_candles(80, center=100.0, amp=1.2)
        trending = _build_trending_candles(80, start=100.0, step=0.6)

        res_side = evaluate_sideways_regime(sideways, cfg)
        res_trend = evaluate_sideways_regime(trending, cfg)

        assert res_side["is_sideways"] is True
        assert res_side["reason"] == "SIDEWAYS_CONFIRMED"
        assert res_trend["is_sideways"] is False
        assert res_trend["reason"] != "SIDEWAYS_CONFIRMED"


class TestSweepSignalGeneration:
    def test_short_liquidity_sweep_reclaim_with_cvd_absorption(self):
        cfg = RangeSweepConfig(
            range_lookback=20,
            min_sweep_pct=0.0005,
            min_wick_ratio=0.30,
            min_vwap_dist_pct=0.005,
            max_adx=28.0,
            max_hurst=0.50,
        )
        candles = _build_sideways_candles(65, center=100.0, amp=1.2)
        recent_high = max(c["high"] for c in candles[-cfg.range_lookback:])

        # Vela de Sweep acima do topo + Reclaim fechando dentro do range + pavio superior longo + volume alto
        sweep_ts = candles[-1]["ts"] + 900_000
        sweep_candle = _make_candle(
            ts=sweep_ts,
            o=recent_high - 0.15,
            h=recent_high + 0.45,  # Varreu stops acima do topo
            l=recent_high - 0.35,
            c=recent_high - 0.25,  # Fechou de volta dentro do range (reclaim + delta negativo)
            v=2600.0,              # Pico de volume (absorção)
        )
        candles.append(sweep_candle)

        engine = RangeSweepEngine(cfg)
        signal = engine.detect_signal("BTC-USDT-SWAP", candles)

        assert signal is not None, "Deveria gerar sinal SHORT em sweep de topo com reclaim e absorção"
        assert signal["side"] == "SHORT"
        assert signal["entry_price"] == pytest.approx(sweep_candle["close"])
        assert signal["stop_loss"] > sweep_candle["high"]
        assert signal["tp1_vwap"] < signal["entry_price"]
        assert signal["tp2_opposite"] < signal["tp1_vwap"]

    def test_long_liquidity_sweep_reclaim_with_cvd_absorption(self):
        cfg = RangeSweepConfig(
            range_lookback=20,
            min_sweep_pct=0.0005,
            min_wick_ratio=0.30,
            min_vwap_dist_pct=0.005,
            max_adx=28.0,
            max_hurst=0.50,
        )
        candles = _build_sideways_candles(65, center=100.0, amp=1.2)
        recent_low = min(c["low"] for c in candles[-cfg.range_lookback:])

        sweep_ts = candles[-1]["ts"] + 900_000
        sweep_candle = _make_candle(
            ts=sweep_ts,
            o=recent_low + 0.15,
            h=recent_low + 0.35,
            l=recent_low - 0.45,   # Varreu stops abaixo do fundo
            c=recent_low + 0.25,   # Fechou de volta dentro do range (reclaim + delta positivo)
            v=2600.0,
        )
        candles.append(sweep_candle)

        engine = RangeSweepEngine(cfg)
        signal = engine.detect_signal("ETH-USDT-SWAP", candles)

        assert signal is not None, "Deveria gerar sinal LONG em sweep de fundo com reclaim e absorção"
        assert signal["side"] == "LONG"
        assert signal["stop_loss"] < sweep_candle["low"]
        assert signal["tp1_vwap"] > signal["entry_price"]
        assert signal["tp2_opposite"] > signal["tp1_vwap"]

    def test_veto_when_market_is_trending(self):
        cfg = RangeSweepConfig()
        candles = _build_trending_candles(70, start=100.0, step=0.6)
        recent_high = max(c["high"] for c in candles[-cfg.range_lookback:])
        candles.append(
            _make_candle(
                ts=candles[-1]["ts"] + 900_000,
                o=recent_high - 0.10,
                h=recent_high + 0.50,
                l=recent_high - 0.30,
                c=recent_high - 0.20,
                v=3000.0,
            )
        )
        engine = RangeSweepEngine(cfg)
        signal = engine.detect_signal("BTC-USDT-SWAP", candles)
        assert signal is None, "Nunca deve disparar sinal lateral em mercado em tendência"

    def test_veto_when_too_close_to_vwap(self):
        cfg = RangeSweepConfig(min_vwap_dist_pct=0.05)  # exige 5% até VWAP (impossível nesse range de ~2.4%)
        candles = _build_sideways_candles(65, center=100.0, amp=1.2)
        recent_high = max(c["high"] for c in candles[-cfg.range_lookback:])
        candles.append(
            _make_candle(
                ts=candles[-1]["ts"] + 900_000,
                o=recent_high - 0.15,
                h=recent_high + 0.45,
                l=recent_high - 0.35,
                c=recent_high - 0.25,
                v=2600.0,
            )
        )
        engine = RangeSweepEngine(cfg)
        signal = engine.detect_signal("BTC-USDT-SWAP", candles)
        assert signal is None, "Deve vetar se a distância até a VWAP não paga fricção + R:R"


class TestBacktestSimulatorAndFriction:
    def test_partial_tp1_moves_stop_to_breakeven_and_applies_fees(self):
        cfg = RangeSweepConfig(
            initial_balance=10_000.0,
            margin_per_trade=1_000.0,
            leverage=10.0,
            range_lookback=20,
            min_sweep_pct=0.0005,
            min_wick_ratio=0.30,
            min_vwap_dist_pct=0.005,
            max_adx=28.0,
            max_hurst=0.50,
            execution_mode="TAKER",
        )
        candles = _build_sideways_candles(65, center=100.0, amp=1.2)
        recent_high = max(c["high"] for c in candles[-cfg.range_lookback:])
        t0 = candles[-1]["ts"] + 900_000

        # 1. Vela de sweep SHORT
        candles.append(_make_candle(t0, recent_high - 0.15, recent_high + 0.45, recent_high - 0.35, recent_high - 0.25, 2600.0))
        # 2. Vela cai e bate VWAP (~100.0) -> aciona TP1 (50%) e puxa SL para breakeven
        candles.append(_make_candle(t0 + 900_000, recent_high - 0.25, recent_high - 0.20, 99.7, 100.0, 1500.0))
        # 3. Vela cai até borda oposta (~98.8) -> aciona TP2 (50% restante)
        candles.append(_make_candle(t0 + 1_800_000, 100.0, 100.1, 98.4, 98.6, 1500.0))

        report = simulate_backtest({"BTC-USDT-SWAP": candles}, cfg)
        assert report["total_trades"] >= 1
        assert report["net_pnl"] > 0.0
        assert report["total_fees_usd"] > 0.0
        assert report["win_rate"] > 0.0

    def test_maker_mode_has_lower_friction_than_taker(self):
        candles = _build_sideways_candles(65, center=100.0, amp=1.2)
        recent_high = max(c["high"] for c in candles[-20:])
        t0 = candles[-1]["ts"] + 900_000
        candles.append(_make_candle(t0, recent_high - 0.15, recent_high + 0.45, recent_high - 0.35, recent_high - 0.25, 2600.0))
        candles.append(_make_candle(t0 + 900_000, recent_high - 0.25, recent_high - 0.10, 99.7, 100.0, 1500.0))
        candles.append(_make_candle(t0 + 1_800_000, 100.0, 100.1, 98.4, 98.6, 1500.0))

        cfg_taker = RangeSweepConfig(
            range_lookback=20, min_sweep_pct=0.0005, min_wick_ratio=0.30,
            min_vwap_dist_pct=0.005, max_adx=28.0, max_hurst=0.50, execution_mode="TAKER"
        )
        cfg_maker = RangeSweepConfig(
            range_lookback=20, min_sweep_pct=0.0005, min_wick_ratio=0.30,
            min_vwap_dist_pct=0.005, max_adx=28.0, max_hurst=0.50, execution_mode="MAKER"
        )

        rep_taker = simulate_backtest({"BTC-USDT-SWAP": candles}, cfg_taker)
        rep_maker = simulate_backtest({"BTC-USDT-SWAP": candles}, cfg_maker)

        assert rep_taker["total_trades"] >= 1
        assert rep_maker["total_trades"] >= 1
        assert rep_maker["total_fees_usd"] < rep_taker["total_fees_usd"]
        assert rep_maker["net_pnl"] > rep_taker["net_pnl"]
