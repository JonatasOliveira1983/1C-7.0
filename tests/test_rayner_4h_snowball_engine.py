# -*- coding: utf-8 -*-
"""
TDD Suite — V239 Motor B3 Turtle 40 (Explosão 4H • ELITE 11 • Risk-Based Sizing • Trailing 3.0 ATR)
====================================================================================================
Valida:
1. Lista curada ELITE 11 + Tetos de Liquidez Real OKX por Tier (T1 $3M / T2 $1.2M / T3 $500k).
2. Risk-Based Sizing (2.0%/trade no SL 2.5 ATR, cap 1.5x saldo e Tier Cap).
3. Sinais de Explosão 4H (Donchian 40 + EMA50/EMA200 + Filtro Anti-Esticado <= 3.0 ATR).
4. Bola de Neve Risco Zero (max_unprotected=2 trava 3a ordem; ao atingir BE 1.8 ATR, destrava + Trailing 3.0 ATR).
5. Pausa Laya News Sentinel + Anti-Hedge (`blocked_symbols`).
"""

import pytest

from backend.services.rayner_4h_snowball_engine import (
    ELITE_11_UNIVERSE,
    Rayner4HPaperRunner,
    Rayner4HSnowballConfig,
    Rayner4HSnowballEngine,
    compute_risk_sized_notional,
    get_tier_max_notional,
    resolve_dynamic_leverage,
)


def _make_bull_breakout_40(n: int = 250, start_ts: int = 1700000000000, overshot: bool = False):
    """Tendência de alta (EMA50 > EMA200) seguida de consolidação de 40 velas e rompimento limpo acima de HH40."""
    bars = []
    px = 100.0
    for i in range(n - 41):
        nxt = px * 1.0025
        bars.append({
            "ts": start_ts + i * 14_400_000,
            "open": px,
            "high": nxt * 1.003,
            "low": px * 0.997,
            "close": nxt,
            "volume": 1000.0,
        })
        px = nxt
    # Consolidação lateral de 40 velas logo abaixo do teto
    top = px * 1.005
    for j in range(40):
        idx = (n - 41) + j
        c = px * (1.001 if j % 2 == 0 else 0.999)
        bars.append({
            "ts": start_ts + idx * 14_400_000,
            "open": px,
            "high": top,
            "low": px * 0.995,
            "close": c,
            "volume": 900.0,
        })
    # Vela de rompimento (bar final)
    brk_close = top * (1.08 if overshot else 1.008)
    bars.append({
        "ts": start_ts + (n - 1) * 14_400_000,
        "open": px,
        "high": brk_close * (1.02 if overshot else 1.001),
        "low": px * 0.999,
        "close": brk_close,
        "volume": 2500.0,
    })
    return bars


def _make_bear_breakout_40(n: int = 250, start_ts: int = 1700000000000):
    """Tendência de baixa (EMA50 < EMA200) seguida de consolidação de 40 velas e rompimento abaixo de LL40."""
    bars = []
    px = 200.0
    for i in range(n - 41):
        nxt = px * 0.9975
        bars.append({
            "ts": start_ts + i * 14_400_000,
            "open": px,
            "high": px * 1.003,
            "low": nxt * 0.997,
            "close": nxt,
            "volume": 1000.0,
        })
        px = nxt
    floor = px * 0.995
    for j in range(40):
        idx = (n - 41) + j
        c = px * (0.999 if j % 2 == 0 else 1.001)
        bars.append({
            "ts": start_ts + idx * 14_400_000,
            "open": px,
            "high": px * 1.005,
            "low": floor,
            "close": c,
            "volume": 900.0,
        })
    brk_close = floor * 0.992
    bars.append({
        "ts": start_ts + (n - 1) * 14_400_000,
        "open": px,
        "high": px * 1.001,
        "low": brk_close * 0.999,
        "close": brk_close,
        "volume": 2500.0,
    })
    return bars


class TestV239ConfigAndRiskSizing:
    def test_elite_11_and_tier_caps(self):
        assert len(ELITE_11_UNIVERSE) == 11
        assert get_tier_max_notional("BTC-USDT-SWAP") == 3_000_000.0
        assert get_tier_max_notional("SOL-USDT-SWAP") == 1_200_000.0
        assert get_tier_max_notional("ARB-USDT-SWAP") == 500_000.0

    def test_risk_based_sizing_scales_by_atr_and_respects_tier_cap(self):
        cfg = Rayner4HSnowballConfig(initial_balance=20_000.0, risk_per_trade_pct=0.02)
        # BTC: entry $50,000, ATR $600 -> SL 2.5 ATR = $1,500 (3%) -> $400 / 0.03 = $13,333.33
        notional_btc, margin_btc, risk_btc = compute_risk_sized_notional(20_000.0, 50_000.0, 600.0, "BTC-USDT-SWAP", cfg)
        assert abs(notional_btc - 13_333.33) < 1.0
        assert abs(risk_btc - 400.0) < 1.0
        assert margin_btc == round(notional_btc / 10.0, 2)

        # Banca grande ($2M) em ARB (Tier 3 cap $500k) não pode exceder $500k nocional
        notional_arb, _, _ = compute_risk_sized_notional(2_000_000.0, 0.10, 0.002, "ARB-USDT-SWAP", cfg)
        assert notional_arb == 500_000.0

        # Defesa <90% da banca cai alavancagem para 5x
        assert resolve_dynamic_leverage(17_500.0, cfg) == 5.0
        assert resolve_dynamic_leverage(20_000.0, cfg) == 10.0


class TestV239SignalDetection:
    def test_detects_bull_donchian40_breakout(self):
        bars = _make_bull_breakout_40()
        engine = Rayner4HSnowballEngine(Rayner4HSnowballConfig())
        sig = engine.detect_signal("BTC-USDT-SWAP", bars)
        assert sig is not None
        assert sig["strategy"] == "TURTLE_40_4H_SNOWBALL_V239"
        assert sig["side"] == "LONG"
        assert sig["close"] > sig["hh40"]
        assert sig["ema50"] > sig["ema200"]
        assert sig["stop_loss"] < sig["close"]
        assert sig["be_trigger_price"] > sig["close"]

    def test_blocks_overextended_candle_above_3_atr(self):
        bars = _make_bull_breakout_40(overshot=True)
        engine = Rayner4HSnowballEngine(Rayner4HSnowballConfig())
        assert engine.detect_signal("BTC-USDT-SWAP", bars) is None

    def test_detects_bear_donchian40_breakout(self):
        bars = _make_bear_breakout_40()
        engine = Rayner4HSnowballEngine(Rayner4HSnowballConfig())
        sig = engine.detect_signal("ARB-USDT-SWAP", bars)
        assert sig is not None
        assert sig["side"] == "SHORT"
        assert sig["close"] < sig["ll40"]
        assert sig["ema50"] < sig["ema200"]
        assert sig["stop_loss"] > sig["close"]
        assert sig["be_trigger_price"] < sig["close"]


class TestV239SnowballTrailingAndNewsPause:
    def test_snowball_max_2_unprotected_unlocks_3rd_after_zero_risk_and_trails_3atr(self, tmp_path):
        cfg = Rayner4HSnowballConfig(initial_balance=20_000.0, max_unprotected=2)
        runner = Rayner4HPaperRunner(config=cfg, state_path=str(tmp_path / "v239.json"))

        candles = {
            "BTC-USDT-SWAP": _make_bull_breakout_40(),
            "ETH-USDT-SWAP": _make_bull_breakout_40(),
            "ARB-USDT-SWAP": _make_bear_breakout_40(),
        }

        # Pausa Laya News bloqueia aberturas
        runner.step_live(candles, now_iso="2026-12-27T12:00:00Z", pause_new_entries=True)
        assert len(runner.active_positions) == 0

        # Abre no máximo 2 ordens em risco ativo (BTC e ETH); ARB aguarda
        runner.step_live(candles, now_iso="2026-12-27T12:01:00Z", pause_new_entries=False)
        assert len(runner.active_positions) == 2
        assert "ARB-USDT-SWAP" not in runner.active_positions

        # BTC atinge gatilho de Risco Zero (1.8 ATR) -> trava BE e libera o 3o slot (ARB)!
        btc_pos = runner.active_positions["BTC-USDT-SWAP"]
        live_px = {s: candles[s][-1]["close"] for s in candles}
        live_px["BTC-USDT-SWAP"] = btc_pos["be_trigger_price"] * 1.02

        runner.step_live(candles, live_prices=live_px, now_iso="2026-12-27T12:02:00Z")
        assert runner.active_positions["BTC-USDT-SWAP"]["is_zero_risk"] is True
        assert len(runner.active_positions) == 3
        assert "ARB-USDT-SWAP" in runner.active_positions

        # BTC dispara +10% -> Trailing Stop de 3.0 ATR sobe acima do Breakeven!
        old_sl = runner.active_positions["BTC-USDT-SWAP"]["stop_loss"]
        live_px["BTC-USDT-SWAP"] = btc_pos["entry_price"] * 1.10
        runner.step_live(candles, live_prices=live_px, now_iso="2026-12-27T12:03:00Z")
        assert runner.active_positions["BTC-USDT-SWAP"]["stop_loss"] > old_sl

    def test_respects_external_blocked_symbols(self, tmp_path):
        runner = Rayner4HPaperRunner(config=Rayner4HSnowballConfig(), state_path=str(tmp_path / "blk.json"))
        candles = {"BTC-USDT-SWAP": _make_bull_breakout_40()}
        runner.step_live(candles, blocked_symbols={"BTC-USDT-SWAP"}, now_iso="2026-12-27T12:00:00Z")
        assert "BTC-USDT-SWAP" not in runner.active_positions
