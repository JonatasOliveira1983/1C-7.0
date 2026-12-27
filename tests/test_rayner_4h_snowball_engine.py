# -*- coding: utf-8 -*-
"""
TDD Suite — Rayner4HSnowballEngine (Motor #2 — ELITE 11, 4H EMA200 + RSI10, 10x->20x->50x)
==========================================================================================
Valida:
1. Lista curada ELITE 11 (8 Tier 1/2 + ARB, SUI, LTC).
2. Escada de Alavancagem Dinâmica (10x < $95k | 20x $95k..$115k | 50x >= $115k).
3. Sinais simétricos 4H (LONG: Close > EMA200 & RSI10 <= 30; SHORT: Close < EMA200 & RSI10 >= 70).
4. Regra Bola de Neve / Risco Zero (max_unprotected=1 trava 2a ordem; ao atingir BE 1.2 ATR, libera novos slots).
5. Anti-Hedge / Anti-Duplicidade (inclusive contra pares ocupados pelo Motor #1).
6. Runner Live (`step_live`): não duplica contagem de velas 4H em polling de 60s e dispara SL/BE intrabar.
"""

import pytest

from backend.services.rayner_4h_snowball_engine import (
    ELITE_11_UNIVERSE,
    Rayner4HPaperRunner,
    Rayner4HSnowballConfig,
    Rayner4HSnowballEngine,
    compute_ema_series,
    compute_rsi_series,
    resolve_dynamic_leverage,
)


def _make_uptrend_with_pullback(n: int = 230, start_ts: int = 1700000000000):
    """Tendência de alta sustentada acima da EMA200 seguida de recuo forte levando RSI(10) <= 30."""
    bars = []
    px = 100.0
    for i in range(n - 8):
        nxt = px * 1.003
        bars.append({
            "ts": start_ts + i * 14_400_000,
            "open": px,
            "high": nxt * 1.003,
            "low": px * 0.998,
            "close": nxt,
            "volume": 1000.0,
        })
        px = nxt
    # Pullback rápido mantendo close > EMA200 mas jogando RSI(10) <= 30
    for j in range(8):
        idx = (n - 8) + j
        nxt = px * 0.988
        bars.append({
            "ts": start_ts + idx * 14_400_000,
            "open": px,
            "high": px * 1.001,
            "low": nxt * 0.998,
            "close": nxt,
            "volume": 1500.0,
        })
        px = nxt
    return bars


def _make_downtrend_with_bounce(n: int = 230, start_ts: int = 1700000000000):
    """Tendência de baixa abaixo da EMA200 seguida de repique forte levando RSI(10) >= 70."""
    bars = []
    px = 200.0
    for i in range(n - 8):
        nxt = px * 0.997
        bars.append({
            "ts": start_ts + i * 14_400_000,
            "open": px,
            "high": px * 1.002,
            "low": nxt * 0.997,
            "close": nxt,
            "volume": 1000.0,
        })
        px = nxt
    for j in range(8):
        idx = (n - 8) + j
        nxt = px * 1.012
        bars.append({
            "ts": start_ts + idx * 14_400_000,
            "open": px,
            "high": nxt * 1.002,
            "low": px * 0.999,
            "close": nxt,
            "volume": 1500.0,
        })
        px = nxt
    return bars


class TestConfigAndDynamicLeverage:
    def test_elite_11_universe_contains_exact_curated_pairs(self):
        assert len(ELITE_11_UNIVERSE) == 11
        for sym in ("BTC-USDT-SWAP", "ETH-USDT-SWAP", "SOL-USDT-SWAP", "ARB-USDT-SWAP", "SUI-USDT-SWAP", "LTC-USDT-SWAP"):
            assert sym in ELITE_11_UNIVERSE

    def test_dynamic_leverage_steps_10x_20x_50x(self):
        cfg = Rayner4HSnowballConfig(initial_balance=100_000.0)
        assert resolve_dynamic_leverage(94_999.0, cfg) == 10.0
        assert resolve_dynamic_leverage(95_000.0, cfg) == 20.0
        assert resolve_dynamic_leverage(100_000.0, cfg) == 20.0
        assert resolve_dynamic_leverage(114_999.0, cfg) == 20.0
        assert resolve_dynamic_leverage(115_000.0, cfg) == 50.0
        assert resolve_dynamic_leverage(250_000.0, cfg) == 50.0

    def test_v238_default_20k_compounding_and_news_pause(self, tmp_path):
        cfg = Rayner4HSnowballConfig()
        assert cfg.initial_balance == 20_000.0
        assert cfg.margin_pct == 0.10
        assert cfg.max_unprotected == 1
        assert resolve_dynamic_leverage(18_999.0, cfg) == 10.0
        assert resolve_dynamic_leverage(20_000.0, cfg) == 20.0
        assert resolve_dynamic_leverage(23_000.0, cfg) == 50.0

        runner = Rayner4HPaperRunner(config=cfg, state_path=str(tmp_path / "r20k.json"))
        bars_sol = _make_uptrend_with_pullback()
        # Pausa Laya News deve bloquear abertura
        runner.step_live({"SOL-USDT-SWAP": bars_sol}, now_iso="2026-12-27T12:00:00Z", pause_new_entries=True)
        assert len(runner.active_positions) == 0

        # Sem pausa e com saldo de $25k, entrada composta de 10% = $2.500 em 50x
        runner.balance = 25_000.0
        runner.step_live({"SOL-USDT-SWAP": bars_sol}, now_iso="2026-12-27T12:01:00Z", pause_new_entries=False)
        assert len(runner.active_positions) == 1
        pos = runner.active_positions["SOL-USDT-SWAP"]
        assert pos["margin"] == 2_500.0
        assert pos["leverage"] == 50.0


class TestSignalDetection:
    def test_detects_long_signal_above_ema200_with_rsi_oversold(self):
        bars = _make_uptrend_with_pullback()
        engine = Rayner4HSnowballEngine(Rayner4HSnowballConfig())
        sig = engine.detect_signal("SOL-USDT-SWAP", bars)

        assert sig is not None
        assert sig["side"] == "LONG"
        assert sig["close"] > sig["ema200"]
        assert sig["rsi10"] <= 30.0
        assert sig["stop_loss"] < sig["close"]
        assert sig["be_trigger_price"] > sig["close"]

    def test_detects_short_signal_below_ema200_with_rsi_overbought(self):
        bars = _make_downtrend_with_bounce()
        engine = Rayner4HSnowballEngine(Rayner4HSnowballConfig())
        sig = engine.detect_signal("ARB-USDT-SWAP", bars)

        assert sig is not None
        assert sig["side"] == "SHORT"
        assert sig["close"] < sig["ema200"]
        assert sig["rsi10"] >= 70.0
        assert sig["stop_loss"] > sig["close"]
        assert sig["be_trigger_price"] < sig["close"]


class TestSnowballZeroRiskAndLiveRunner:
    def test_snowball_blocks_second_trade_until_first_reaches_zero_risk_then_unlocks(self, tmp_path):
        state_file = tmp_path / "rayner_state.json"
        cfg = Rayner4HSnowballConfig(initial_balance=100_000.0, margin_per_trade=10_000.0, max_unprotected=1)
        runner = Rayner4HPaperRunner(config=cfg, state_path=str(state_file))

        bars_sol = _make_uptrend_with_pullback()
        bars_arb = _make_downtrend_with_bounce()
        candles = {"SOL-USDT-SWAP": bars_sol, "ARB-USDT-SWAP": bars_arb}

        # 1. Ciclo 1: abre apenas 1 ordem em risco (SOL ou ARB) — respeita max_unprotected=1!
        r1 = runner.step_live(candles, now_iso="2026-12-26T12:00:00Z")
        assert len(runner.active_positions) == 1
        opened_sym = next(iter(runner.active_positions.keys()))
        pos = runner.active_positions[opened_sym]
        assert pos["leverage"] == 20.0
        assert pos["is_zero_risk"] is False

        # 2. Polling 60s depois no MESMO candle 4H -> bars_held continua 0 e 2a ordem continua bloqueada!
        r2 = runner.step_live(candles, now_iso="2026-12-26T12:01:00Z")
        assert len(runner.active_positions) == 1
        assert runner.active_positions[opened_sym]["bars_held"] == 0

        # 3. Preço live atinge gatilho de Risco Zero (1.2 ATR a favor) -> ativa BE e DESBLOQUEIA a 2a ordem!
        live_px = {s: candles[s][-1]["close"] for s in candles}
        if pos["side"] == "LONG":
            live_px[opened_sym] = pos["be_trigger_price"] * 1.005
        else:
            live_px[opened_sym] = pos["be_trigger_price"] * 0.995

        r3 = runner.step_live(candles, live_prices=live_px, now_iso="2026-12-26T12:02:00Z")
        assert runner.active_positions[opened_sym]["is_zero_risk"] is True
        assert len(runner.active_positions) == 2, "Ao entrar em Risco Zero, deve destravar o 2o slot!"
        assert state_file.exists()

    def test_respects_external_blocked_symbols_anti_hedge(self, tmp_path):
        state_file = tmp_path / "rayner_antihedge.json"
        runner = Rayner4HPaperRunner(config=Rayner4HSnowballConfig(), state_path=str(state_file))
        candles = {"SOL-USDT-SWAP": _make_uptrend_with_pullback()}

        # SOL já está ocupado pelo Motor #1 -> Motor #2 não pode abrir SOL!
        runner.step_live(candles, blocked_symbols={"SOL-USDT-SWAP"}, now_iso="2026-12-26T12:00:00Z")
        assert "SOL-USDT-SWAP" not in runner.active_positions


def test_trading_route_loads_aux_engine_slots_with_engine_badges(tmp_path):
    import json
    from backend.routes.trading import _load_aux_engine_slots

    scratch = tmp_path / "scratch"
    scratch.mkdir()

    # Simula estado do Motor #2 (Rayner 4H)
    (scratch / "rayner_4h_snowball_state.json").write_text(json.dumps({
        "active_positions": {
            "SOL-USDT-SWAP": {
                "side": "LONG",
                "entry_price": 60.0,
                "current_price": 62.0,
                "stop_loss": 60.12,
                "be_trigger_price": 61.5,
                "leverage": 20.0,
                "margin": 10000.0,
                "notional": 200000.0,
                "is_zero_risk": True,
                "unrealized_pnl_usd": 6666.67,
                "current_rsi10": 42.1,
            }
        }
    }), encoding="utf-8")

    # Simula estado do Motor #3 (Lateral 1H)
    (scratch / "sideways_neutral_paper_state.json").write_text(json.dumps({
        "leverage": 10.0,
        "active_basket": {
            "ts": 1798275600000,
            "bars_held": 4,
            "z_spread_entry": 1.15,
            "long_legs": {"AVAX-USDT-SWAP": 25000.0},
            "short_legs": {"BTC-USDT-SWAP": 25000.0},
            "entry_prices": {"AVAX-USDT-SWAP": 5.73, "BTC-USDT-SWAP": 49100.0},
            "leg_pnls": {"LONG:AVAX-USDT-SWAP": 120.0, "SHORT:BTC-USDT-SWAP": -50.0},
        }
    }), encoding="utf-8")

    slots = _load_aux_engine_slots(base_dir=str(tmp_path))
    by_sym = {s["symbol"]: s for s in slots}

    assert "SOL-USDT-SWAP" in by_sym
    assert by_sym["SOL-USDT-SWAP"]["engine_id"] == "MOTOR_2_RAYNER_4H"
    assert by_sym["SOL-USDT-SWAP"]["engine_badge"] == "M2 • RAYNER 4H"
    assert by_sym["SOL-USDT-SWAP"]["is_protected"] is True
    assert by_sym["SOL-USDT-SWAP"]["be_trigger_price"] == 61.5
    # Motor #3 (Sideways isolado) não deve poluir /api/slots da banca principal
    assert "AVAX-USDT-SWAP" not in by_sym
