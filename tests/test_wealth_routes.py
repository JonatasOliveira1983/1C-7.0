"""
Suite TDD para a Politica Equilibrada de Retirada Mensal (Cartao OKX — V237).
"""
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))

from routes.wealth_routes import compute_balanced_policy


def test_policy_below_20k_blocks_withdrawal_to_preserve_compounding():
    p = compute_balanced_policy(equity=10_000.0, base_balance=10_000.0, monthly_profit=0.0)
    assert p["available_withdrawal_usd"] == 0.0
    assert p["phase_index"] == 0
    assert p["progress_pct"] == 50.0
    assert p["cushion_50x_unlocked"] is False

    p_colchao = compute_balanced_policy(equity=15_000.0, base_balance=10_000.0, monthly_profit=5_000.0)
    assert p_colchao["available_withdrawal_usd"] == 0.0
    assert p_colchao["phase_index"] == 1
    assert p_colchao["cushion_50x_unlocked"] is True


def test_policy_phase1_20k_unlocks_1000_capped_at_30pct_profit():
    # Lucro de $8.000 -> 30% = $2.400 -> limitado ao degrau de $1.000
    p = compute_balanced_policy(equity=24_000.0, base_balance=10_000.0, monthly_profit=8_000.0)
    assert p["phase_index"] == 2
    assert p["available_withdrawal_usd"] == 1_000.0

    # Mes calmo com lucro de $2.000 -> 30% = $600 (nao sangra a banca!)
    p_calm = compute_balanced_policy(equity=24_000.0, base_balance=10_000.0, monthly_profit=2_000.0)
    assert p_calm["available_withdrawal_usd"] == 600.0


def test_policy_target_100k_unlocks_10000_monthly_and_deducts_already_withdrawn():
    p = compute_balanced_policy(equity=120_000.0, base_balance=10_000.0, monthly_profit=40_000.0, already_withdrawn_month=3_000.0)
    assert p["phase_index"] == 4
    assert p["tier_monthly_cap_usd"] == 10_000.0
    assert p["available_withdrawal_usd"] == 7_000.0
