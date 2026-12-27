"""
Suite TDD para a Politica Equilibrada de Retirada Mensal V238 (Banca $20k -> Alvo $10k/mes).
"""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from routes.wealth_routes import compute_balanced_policy


def test_policy_below_23k_cushion_blocks_withdrawal():
    p = compute_balanced_policy(equity=20_000.0, base_balance=20_000.0, monthly_profit=0.0)
    assert p["available_withdrawal_usd"] == 0.0
    assert p["phase_index"] == 0
    assert p["cushion_50x_unlocked"] is False
    assert p["next_milestone_usd"] == 23_000.0


def test_policy_above_23k_unlocks_2000_capped_at_30pct_profit_and_preserves_cushion():
    p = compute_balanced_policy(equity=26_000.0, base_balance=20_000.0, monthly_profit=6_000.0)
    assert p["phase_index"] == 1
    assert p["cushion_50x_unlocked"] is True
    # 30% de $6k = $1.800 (menor que degrau $2k e preserva >= $23k)
    assert p["available_withdrawal_usd"] == 1_800.0

    p2 = compute_balanced_policy(equity=31_000.0, base_balance=20_000.0, monthly_profit=10_000.0)
    assert p2["phase_index"] == 2
    assert p2["available_withdrawal_usd"] == 2_000.0


def test_policy_target_75k_unlocks_10000_monthly_and_deducts_already_withdrawn():
    p = compute_balanced_policy(equity=95_000.0, base_balance=20_000.0, monthly_profit=40_000.0, already_withdrawn_month=3_000.0)
    assert p["phase_index"] == 4
    assert p["tier_monthly_cap_usd"] == 10_000.0
    assert p["available_withdrawal_usd"] == 7_000.0
