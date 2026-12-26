import os
import sys

sys.path.insert(0, os.path.abspath("backend"))

from app.services.laya_router_service import LayaRouterService
from services.database_service import database_service
from config import settings


def test_v231_sovereign_cushion_threshold():
    base = 100000.0
    # Abaixo de +10% ($110k), o piso fica no emergencial ($85k)
    peak_low = 104466.08
    peak_profit_low = max(0.0, peak_low - base)
    floor_low = base + (peak_profit_low * 0.80) if peak_profit_low >= base * 0.10 else base * 0.85
    assert floor_low == 85000.0

    # Acima de +10% ($112k), trava 80% do lucro acima da base
    peak_high = 112000.0
    peak_profit_high = max(0.0, peak_high - base)
    floor_high = base + (peak_profit_high * 0.80) if peak_profit_high >= base * 0.10 else base * 0.85
    assert floor_high == 109600.0


def test_v231_cockpit_intention_shows_hard_lock():
    router = LayaRouterService()
    orig_floor = getattr(database_service, "equity_floor", 85000.0)
    orig_bal = getattr(database_service, "current_consolidated_balance", 100000.0)
    try:
        base = float(getattr(settings, "OKX_SIMULATED_BALANCE", 100000.0))
        database_service.equity_floor = base + 3572.86
        database_service.current_consolidated_balance = base - 1572.98
        pulse = router.get_pulse()
        assert "TRAVADO: PISO SOBERANO" in pulse["laya_intention"]
        assert "HARD LOCK PISO SOBERANO" in pulse["fleet_status"]
    finally:
        database_service.equity_floor = orig_floor
        database_service.current_consolidated_balance = orig_bal
