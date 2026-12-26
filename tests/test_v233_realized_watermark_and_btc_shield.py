# -*- coding: utf-8 -*-
"""
tests/test_v233_realized_watermark_and_btc_shield.py
Validação TDD:
1. High Watermark (equity_peak) & Piso Soberano (equity_floor) atualizados ESTRITAMENTE pelo saldo REALIZADO.
2. Breakeven V231/V234 preservado em +45% -> +18% e +75% -> +35% (sem degrau raso de +30% -> +8%).
"""
import os
import sys

sys.path.insert(0, os.path.abspath("backend"))

from services.sandbox_service import sandbox_service


def test_floating_pnl_never_creates_phantom_sovereign_floor():
    base = 100000.0
    peak, floor = sandbox_service.compute_sovereign_watermark(
        realized_balance=109345.99,
        previous_peak=109345.99,
        base_balance=base,
        lock_ratio=0.80,
    )
    assert peak == 109345.99
    assert floor == 85000.0


def test_realized_profit_above_10pct_locks_80pct_monotonically():
    base = 100000.0
    peak1, floor1 = sandbox_service.compute_sovereign_watermark(115000.0, 100000.0, base, 0.80)
    assert peak1 == 115000.0
    assert floor1 == 112000.0

    peak2, floor2 = sandbox_service.compute_sovereign_watermark(111500.0, peak1, base, 0.80)
    assert peak2 == 115000.0
    assert floor2 == 112000.0


def test_breakeven_steps_do_not_choke_at_30_pct_roi():
    """Garante que nem BTC nem Altcoins são sufocados em +30% ROI (só armam a partir de +45% -> +18% e +75% -> +35%)."""
    for sym in ("BTC-USDT-SWAP", "LINK-USDT-SWAP"):
        stop_33, lvl_33 = sandbox_service.evaluate_breakeven_step(sym, max_roi=33.12, current_stop_roi=-35.0)
        assert stop_33 == -35.0
        assert lvl_33 is None

        stop_46, lvl_46 = sandbox_service.evaluate_breakeven_step(sym, max_roi=46.0, current_stop_roi=-35.0)
        assert stop_46 == 18.0
        assert lvl_46 == "BREAKEVEN_PROTETIVO_TAXAS"

        stop_76, lvl_76 = sandbox_service.evaluate_breakeven_step(sym, max_roi=76.0, current_stop_roi=18.0)
        assert stop_76 == 35.0
        assert lvl_76 == "BREAKEVEN_LUCRO_75"
