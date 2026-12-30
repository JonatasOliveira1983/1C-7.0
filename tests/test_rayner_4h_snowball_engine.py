# -*- coding: utf-8 -*-
"""
TDD Suite — V240 Cérebro Adaptativo Autônomo (Auto-Regime + Auto-Profile)
=========================================================================
Valida:
1. Oráculo de Regime Macro (BTC > EMA200 -> BULL_TURTLE40 | BTC < EMA200 -> BEAR_RAYNER4H | ATR% < 1.05% -> LOW_VOL_DEFENSE).
2. Governador Automático de Perfil (AUTO_DEFESA | AUTO_MODERADO | AUTO_TURBO por colchão e drawdown).
3. Sinais do Motor A (B3 Turtle 40) e Motor B (Rayner 4H Snowball) + Filtro Anti-Esticado.
4. Runner Live V240 alternando automaticamente entre B3 e Rayner 4H conforme o regime do BTC.
"""

import pytest

from backend.services.rayner_4h_snowball_engine import (
    ELITE_11_UNIVERSE,
    ELITE_20_UNIVERSE,
    Rayner4HPaperRunner,
    Rayner4HSnowballConfig,
    Rayner4HSnowballEngine,
    compute_risk_sized_notional,
    get_tier_max_notional,
    resolve_auto_profile,
    resolve_macro_regime,
)


def _make_bull_breakout_40(
    n: int = 250,
    start_ts: int = 1700000000000,
    overshot: bool = False,
    breakout_volume: float = 2500.0,
):
    bars = []
    px = 100.0
    for i in range(n - 41):
        nxt = px * 1.003
        bars.append({
            "ts": start_ts + i * 14_400_000,
            "open": px,
            "high": nxt * 1.012,
            "low": px * 0.992,
            "close": nxt,
            "volume": 1000.0,
        })
        px = nxt
    top = px * 1.005
    for j in range(40):
        idx = (n - 41) + j
        c = px * (1.001 if j % 2 == 0 else 0.999)
        bars.append({
            "ts": start_ts + idx * 14_400_000,
            "open": px,
            "high": top,
            "low": px * 0.985,
            "close": c,
            "volume": 900.0,
        })
    brk_close = top * (1.12 if overshot else 1.008)
    bars.append({
        "ts": start_ts + (n - 1) * 14_400_000,
        "open": px,
        "high": brk_close * (1.03 if overshot else 1.002),
        "low": px * 0.998,
        "close": brk_close,
        "volume": breakout_volume,
    })
    return bars


def _make_bear_rayner_bounce(n: int = 250, start_ts: int = 1700000000000):
    bars = []
    px = 200.0
    for i in range(n - 8):
        nxt = px * 0.997
        bars.append({
            "ts": start_ts + i * 14_400_000,
            "open": px,
            "high": px * 1.012,
            "low": nxt * 0.990,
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
            "high": nxt * 1.010,
            "low": px * 0.995,
            "close": nxt,
            "volume": 1500.0,
        })
        px = nxt
    return bars


class TestV240AutoRegimeAndAutoProfile:
    def test_auto_profile_switches_defesa_moderado_turbo(self):
        cfg = Rayner4HSnowballConfig(initial_balance=20_000.0)
        # Abaixo de 98% da base -> AUTO_DEFESA
        p_def = resolve_auto_profile(19_400.0, 20_000.0, False, cfg)
        assert p_def["profile"] == "AUTO_DEFESA"
        assert p_def["b3_risk_pct"] == 0.020
        assert p_def["b3_leverage"] == 10.0

        # Na base ($20k) -> AUTO_MODERADO
        p_mod = resolve_auto_profile(20_000.0, 20_000.0, False, cfg)
        assert p_mod["profile"] == "AUTO_MODERADO"
        assert p_mod["b3_risk_pct"] == 0.035
        assert p_mod["b3_leverage"] == 20.0

        # Com colchão >= +15% ($24k) e perto do pico -> AUTO_TURBO (House Money 50x)
        p_trb = resolve_auto_profile(24_000.0, 24_500.0, False, cfg)
        assert p_trb["profile"] == "AUTO_TURBO"
        assert p_trb["b3_risk_pct"] == 0.050
        assert p_trb["rayner_leverage"] == 50.0

        # Se sofrer DD >= 18% do pico (mesmo acima da base) -> volta para AUTO_DEFESA!
        p_dd = resolve_auto_profile(24_000.0, 30_000.0, False, cfg)
        assert p_dd["profile"] == "AUTO_DEFESA"

        # Volatilidade baixa -> AUTO_DEFESA mesmo com colchão!
        p_lv = resolve_auto_profile(25_000.0, 25_000.0, True, cfg)
        assert p_lv["profile"] == "AUTO_DEFESA"

    def test_macro_regime_selects_b3_in_bull_and_rayner_in_bear(self):
        cfg = Rayner4HSnowballConfig()
        bull_btc = _make_bull_breakout_40()
        r_bull = resolve_macro_regime(bull_btc, cfg)
        assert r_bull["active_engine"] == "B3_TURTLE40"
        assert r_bull["is_bull_macro"] is True

        bear_btc = _make_bear_rayner_bounce()
        r_bear = resolve_macro_regime(bear_btc, cfg)
        assert r_bear["active_engine"] == "RAYNER_4H"
        assert r_bear["is_bull_macro"] is False


class TestV240DualEngineSignalsAndRunner:
    def test_runner_activates_b3_in_bull_and_rayner_in_bear_automatically(self, tmp_path):
        cfg = Rayner4HSnowballConfig(initial_balance=20_000.0)
        # 1. Cenário BULL -> Runner ativa B3_TURTLE40 com AUTO_MODERADO
        r_bull = Rayner4HPaperRunner(config=cfg, state_path=str(tmp_path / "bull.json"))
        candles_bull = {
            "BTC-USDT-SWAP": _make_bull_breakout_40(),
            "ETH-USDT-SWAP": _make_bull_breakout_40(),
        }
        res_bull = r_bull.step_live(candles_bull, now_iso="2026-12-27T12:00:00Z")
        assert res_bull["active_engine"] == "B3_TURTLE40"
        assert res_bull["auto_profile"] == "AUTO_MODERADO"
        assert len(r_bull.active_positions) == 2

        # 2. Cenário BEAR -> Runner alterna automaticamente para RAYNER_4H (V242 A2: máx. 2 riscos)
        r_bear = Rayner4HPaperRunner(config=cfg, state_path=str(tmp_path / "bear.json"))
        candles_bear = {
            "BTC-USDT-SWAP": _make_bear_rayner_bounce(),
            "ARB-USDT-SWAP": _make_bear_rayner_bounce(),
        }
        res_bear = r_bear.step_live(candles_bear, now_iso="2026-12-27T12:00:00Z")
        assert res_bear["active_engine"] == "RAYNER_4H"
        assert len(r_bear.active_positions) == 2
        opened = next(iter(r_bear.active_positions.values()))
        assert opened["engine_mode"] == "RAYNER_4H"
        assert opened["side"] == "SHORT"

    def test_v242_elite20_universe_and_a2_lock2_trailing_exit(self, tmp_path):
        assert len(ELITE_20_UNIVERSE) == 20
        assert "HYPE-USDT-SWAP" in ELITE_20_UNIVERSE
        assert "UNI-USDT-SWAP" in ELITE_20_UNIVERSE
        assert "ADA-USDT-SWAP" not in ELITE_20_UNIVERSE
        assert "TAO-USDT-SWAP" not in ELITE_20_UNIVERSE

        cfg = Rayner4HSnowballConfig(initial_balance=20_000.0)
        runner = Rayner4HPaperRunner(config=cfg, state_path=str(tmp_path / "v242.json"))
        candles = {"BTC-USDT-SWAP": _make_bull_breakout_40()}
        runner.step_live(candles, now_iso="2026-12-30T12:00:00Z")
        assert "BTC-USDT-SWAP" in runner.active_positions
        entry = runner.active_positions["BTC-USDT-SWAP"]["entry_price"]

        # Preco sobe +5.0% -> arma Lock +2.25% e puxa trailing 1.0% abaixo do topo (+4.0%)
        runner.step_live(candles, live_prices={"BTC-USDT-SWAP": entry * 1.050}, now_iso="2026-12-30T16:00:00Z")
        pos = runner.active_positions["BTC-USDT-SWAP"]
        assert pos["is_zero_risk"] is True
        assert pos["stop_loss"] > entry * 1.035

    def test_tier_caps_and_news_pause(self, tmp_path):
        cfg = Rayner4HSnowballConfig(initial_balance=20_000.0)
        assert len(ELITE_11_UNIVERSE) == 11
        assert get_tier_max_notional("BTC-USDT-SWAP") == 3_000_000.0
        assert get_tier_max_notional("ARB-USDT-SWAP") == 500_000.0
        notional_arb, _, _ = compute_risk_sized_notional(2_000_000.0, 0.10, 0.002, "ARB-USDT-SWAP", cfg)
        assert notional_arb == 500_000.0

        runner = Rayner4HPaperRunner(config=cfg, state_path=str(tmp_path / "pause.json"))
        runner.step_live({"BTC-USDT-SWAP": _make_bull_breakout_40()}, now_iso="2026-12-27T12:00:00Z", pause_new_entries=True)
        assert len(runner.active_positions) == 0

    def test_v241_b3_volume_confirmation_filter(self):
        cfg = Rayner4HSnowballConfig()
        eng = Rayner4HSnowballEngine(cfg)

        # Rompimento com volume fraco (1.0x EMA20 < 1.50x) -> REJEITADO na V241
        weak_vol_bars = _make_bull_breakout_40(breakout_volume=950.0)
        info_weak = eng.inspect_symbol("BTC-USDT-SWAP", weak_vol_bars)
        assert info_weak is not None
        assert info_weak["vol_ok"] is False
        assert eng.detect_signal("BTC-USDT-SWAP", weak_vol_bars, active_engine="B3_TURTLE40") is None

        # Rompimento com volume forte (>= 1.50x EMA20) -> APROVADO na V241
        strong_vol_bars = _make_bull_breakout_40(breakout_volume=2500.0)
        info_strong = eng.inspect_symbol("BTC-USDT-SWAP", strong_vol_bars)
        assert info_strong is not None
        assert info_strong["vol_ok"] is True
        sig = eng.detect_signal("BTC-USDT-SWAP", strong_vol_bars, active_engine="B3_TURTLE40")
        assert sig is not None
        assert sig["strategy"] == "TURTLE_40_ADAPTIVE_V241"
        assert sig["vol_ratio"] >= 1.50
