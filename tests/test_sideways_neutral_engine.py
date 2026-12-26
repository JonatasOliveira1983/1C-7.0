# -*- coding: utf-8 -*-
"""
TDD Suite — SidewaysNeutralEngine (Motor Lateral / Market-Neutral Isolado)
==========================================================================
Valida:
1. Ponderação Inverse-Volatility (risco igual por perna, 100% dollar-neutral).
2. Ranking Cross-Sectional multi-horizonte (24h + 48h).
3. BTC Panic-Pause Gate (desliga durante movimentos violentos de tendência do BTC).
4. Freshness Guard (rejeita séries desalinhadas ou defasadas).
5. Simulador com fricção real OKX (TAKER vs MAKER, Hard SL, Hard TP, Time-Stop).
6. Runner isolado de Paper Trading (ciclo abrir -> mark-to-market -> fechar).
"""

import math
import pytest

from backend.services.sideways_neutral_engine import (
    DEFAULT_TIER12_UNIVERSE,
    SidewaysNeutralConfig,
    SidewaysNeutralEngine,
    SidewaysNeutralPaperRunner,
    compute_composite_xsec_scores,
    compute_rolling_volatility,
    compute_vol_parity_weights,
    evaluate_btc_sideways_gate,
    simulate_sideways_neutral_backtest,
)


def _gen_series(n: int, base: float, drift_per_bar: float = 0.0, amp: float = 0.005, start_ts: int = 1700000000000):
    bars = []
    px = base
    for i in range(n):
        wave = math.sin(i * 0.7) * amp
        nxt = px * (1.0 + drift_per_bar + wave * 0.1)
        h = max(px, nxt) * 1.002
        l = min(px, nxt) * 0.998
        bars.append({"ts": start_ts + i * 3_600_000, "open": px, "high": h, "low": l, "close": nxt, "volume": 1000.0})
        px = nxt
    return bars


def _build_8_coin_universe(n: int = 80, btc_crash: bool = False):
    """Cria universo sintético de 8 moedas onde 2 esticam muito pra cima e 2 caem muito."""
    ds = {}
    for sym in DEFAULT_TIER12_UNIVERSE:
        if sym == "BTC-USDT-SWAP":
            drift = -0.004 if btc_crash else 0.0001
            ds[sym] = _gen_series(n, 50000.0, drift_per_bar=drift, amp=0.004)
        elif sym in ("SOL-USDT-SWAP", "DOGE-USDT-SWAP"):
            # Esticadas para cima nas últimas 48h -> candidatas a SHORT
            bars = _gen_series(n - 48, 100.0, drift_per_bar=0.0, amp=0.005)
            last_ts = bars[-1]["ts"] + 3_600_000
            bars += _gen_series(48, bars[-1]["close"], drift_per_bar=0.0035, amp=0.005, start_ts=last_ts)
            ds[sym] = bars
        elif sym in ("AVAX-USDT-SWAP", "LINK-USDT-SWAP"):
            # Esticadas para baixo nas últimas 48h -> candidatas a LONG
            bars = _gen_series(n - 48, 50.0, drift_per_bar=0.0, amp=0.005)
            last_ts = bars[-1]["ts"] + 3_600_000
            bars += _gen_series(48, bars[-1]["close"], drift_per_bar=-0.0035, amp=0.005, start_ts=last_ts)
            ds[sym] = bars
        else:
            ds[sym] = _gen_series(n, 200.0, drift_per_bar=0.0, amp=0.005)
    return ds


class TestVolParityAndRanking:
    def test_vol_parity_allocates_less_to_volatile_coin_and_sums_exact_notional(self):
        vols = {"BTC-USDT-SWAP": 0.01, "DOGE-USDT-SWAP": 0.03}
        weights = compute_vol_parity_weights(["BTC-USDT-SWAP", "DOGE-USDT-SWAP"], vols, side_notional=5000.0)

        assert sum(weights.values()) == pytest.approx(5000.0, rel=1e-6)
        assert weights["BTC-USDT-SWAP"] == pytest.approx(3750.0, rel=1e-6)
        assert weights["DOGE-USDT-SWAP"] == pytest.approx(1250.0, rel=1e-6)

    def test_composite_scores_identify_overextended_and_oversold_legs(self):
        ds = _build_8_coin_universe(n=80, btc_crash=False)
        scores, vols = compute_composite_xsec_scores(ds, lb_short=24, lb_long=48)

        ranked = sorted(scores.items(), key=lambda x: x[1])
        bottom_2 = {ranked[0][0], ranked[1][0]}
        top_2 = {ranked[-1][0], ranked[-2][0]}

        assert bottom_2 == {"AVAX-USDT-SWAP", "LINK-USDT-SWAP"}
        assert top_2 == {"SOL-USDT-SWAP", "DOGE-USDT-SWAP"}
        assert all(v > 0 for v in vols.values())


class TestRegimeGateAndSignal:
    def test_btc_panic_gate_blocks_during_violent_btc_move(self):
        ds_calm = _build_8_coin_universe(n=80, btc_crash=False)
        ds_crash = _build_8_coin_universe(n=80, btc_crash=True)

        gate_calm = evaluate_btc_sideways_gate(ds_calm["BTC-USDT-SWAP"], max_btc_24h_move=0.055)
        gate_crash = evaluate_btc_sideways_gate(ds_crash["BTC-USDT-SWAP"], max_btc_24h_move=0.055)

        assert gate_calm["allowed"] is True
        assert gate_crash["allowed"] is False

    def test_generate_basket_signal_returns_dollar_neutral_basket(self):
        ds = _build_8_coin_universe(n=80, btc_crash=False)
        engine = SidewaysNeutralEngine(SidewaysNeutralConfig(total_notional=10_000.0, k_legs=2, min_z_spread=1.0))
        sig = engine.generate_basket_signal(ds)

        assert sig is not None
        assert set(sig["long_legs"].keys()) == {"AVAX-USDT-SWAP", "LINK-USDT-SWAP"}
        assert set(sig["short_legs"].keys()) == {"SOL-USDT-SWAP", "DOGE-USDT-SWAP"}
        assert sum(sig["long_legs"].values()) == pytest.approx(5000.0, rel=1e-5)
        assert sum(sig["short_legs"].values()) == pytest.approx(5000.0, rel=1e-5)

    def test_generate_basket_signal_vetoes_when_btc_in_panic(self):
        ds = _build_8_coin_universe(n=80, btc_crash=True)
        engine = SidewaysNeutralEngine(SidewaysNeutralConfig(max_btc_24h_move=0.055))
        assert engine.generate_basket_signal(ds) is None

    def test_freshness_guard_rejects_misaligned_timestamps(self):
        ds = _build_8_coin_universe(n=80, btc_crash=False)
        # Corrompe timestamp do último candle de uma moeda (3 horas atrasado)
        ds["ETH-USDT-SWAP"][-1]["ts"] -= 3 * 3_600_000
        engine = SidewaysNeutralEngine(SidewaysNeutralConfig())
        assert engine.generate_basket_signal(ds) is None


class TestBacktestAndPaperRunner:
    def test_backtest_maker_beats_taker_friction(self):
        ds = _build_8_coin_universe(n=120, btc_crash=False)
        # Reversão nas últimas 24h
        for sym in ("SOL-USDT-SWAP", "DOGE-USDT-SWAP"):
            last_ts = ds[sym][-1]["ts"] + 3_600_000
            ds[sym] += _gen_series(24, ds[sym][-1]["close"], drift_per_bar=-0.0025, amp=0.004, start_ts=last_ts)
        for sym in ("AVAX-USDT-SWAP", "LINK-USDT-SWAP"):
            last_ts = ds[sym][-1]["ts"] + 3_600_000
            ds[sym] += _gen_series(24, ds[sym][-1]["close"], drift_per_bar=0.0025, amp=0.004, start_ts=last_ts)
        for sym in DEFAULT_TIER12_UNIVERSE:
            if len(ds[sym]) == 120:
                last_ts = ds[sym][-1]["ts"] + 3_600_000
                ds[sym] += _gen_series(24, ds[sym][-1]["close"], drift_per_bar=0.0, amp=0.004, start_ts=last_ts)

        r_taker = simulate_sideways_neutral_backtest(ds, SidewaysNeutralConfig(execution_mode="TAKER", min_z_spread=1.0))
        r_maker = simulate_sideways_neutral_backtest(ds, SidewaysNeutralConfig(execution_mode="MAKER", min_z_spread=1.0))

        assert r_taker["total_trades"] >= 1
        assert r_maker["total_trades"] >= 1
        assert r_maker["total_fees_usd"] < r_taker["total_fees_usd"]
        assert r_maker["net_pnl"] > r_taker["net_pnl"]

    def test_isolated_paper_runner_full_lifecycle(self, tmp_path):
        state_file = tmp_path / "sideways_paper.json"
        runner = SidewaysNeutralPaperRunner(
            config=SidewaysNeutralConfig(min_z_spread=1.0, max_hold_bars=2),
            state_path=str(state_file),
        )
        ds = _build_8_coin_universe(n=80, btc_crash=False)

        # Ciclo 1: abre cesta market-neutral
        res1 = runner.step(ds)
        assert res1["action"] == "OPENED_BASKET"
        assert runner.active_basket is not None

        # Ciclo 2: mantém aberta (bars_held=1)
        res2 = runner.step(ds)
        assert res2["action"] == "HOLDING"

        # Ciclo 3: atinge max_hold_bars=2 -> fecha cesta e registra histórico
        res3 = runner.step(ds)
        assert res3["action"] == "CLOSED_BASKET"
        assert runner.active_basket is None
        assert len(runner.closed_baskets) == 1
        assert state_file.exists()


    def test_step_live_does_not_double_count_bars_within_same_hour_and_respects_10x_sl(self, tmp_path):
        state_file = tmp_path / "sideways_live.json"
        cfg = SidewaysNeutralConfig(
            initial_balance=10_000.0,
            total_notional=100_000.0,  # 10x leverage
            min_z_spread=1.0,
            max_hold_bars=24,
            stop_loss_pct=0.03,
        )
        runner = SidewaysNeutralPaperRunner(config=cfg, state_path=str(state_file))
        ds = _build_8_coin_universe(n=80, btc_crash=False)

        # 1. Abre cesta em 10x ($50k Long + $50k Short)
        r1 = runner.step_live(ds, now_iso="2026-12-26T02:00:00Z")
        assert r1["action"] == "OPENED_BASKET"
        assert sum(runner.active_basket["long_legs"].values()) == pytest.approx(50_000.0, rel=1e-5)

        # 2. Polling 60s depois NO MESMO candle 1H -> bars_held continua 0!
        r2 = runner.step_live(ds, now_iso="2026-12-26T02:01:00Z")
        assert r2["action"] == "HOLDING"
        assert runner.active_basket["bars_held"] == 0

        # 3. Preço live despenca contra as pernas LONG -> dispara Hard SL intrabar imediatamente!
        bad_prices = {s: ds[s][-1]["close"] for s in ds}
        for s in runner.active_basket["long_legs"]:
            bad_prices[s] *= 0.90  # -10% nas pernas long => -$5.000 (< -$3.000 SL)
        r3 = runner.step_live(ds, live_prices=bad_prices, now_iso="2026-12-26T02:02:00Z")
        assert r3["action"] == "CLOSED_BASKET"
        assert r3["record"]["reason"] == "STOP_LOSS"
        assert runner.active_basket is None
