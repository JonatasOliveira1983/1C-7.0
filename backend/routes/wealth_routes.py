"""
Rotas FastAPI para a Home / Wealth Dashboard — Politica Equilibrada (Cartao OKX)
================================================================================
Calcula em tempo real o saldo disponivel para retirada mensal sem prejudicar o
crescimento composto da banca (V237):
  - Colchao 50x M2 : $11,500
  - Fase 1 ($20k+) : ate $1,000/mes (teto 30% do lucro do mes)
  - Fase 2 ($35k+) : ate $3,000/mes (teto 30% do lucro do mes)
  - Fase 3 ($65k+) : ate $5,000/mes (teto 30% do lucro do mes)
  - Alvo  ($100k+) : ate $10,000/mes (teto 30% do lucro do mes)
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/v1/wealth", tags=["Wealth & OKX Card Vault"])

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
WITHDRAWALS_PATH = os.path.join(ROOT_DIR, "app", "data", "wealth_withdrawals.json")


class WithdrawalRequest(BaseModel):
    amount_usd: float = Field(..., gt=0, description="Valor a registrar como transferencia para o Cartao OKX")
    note: str = Field(default="Transferencia Cartao OKX (Politica Equilibrada)", max_length=140)


def compute_balanced_policy(
    equity: float,
    base_balance: float,
    monthly_profit: float,
    already_withdrawn_month: float = 0.0,
) -> Dict[str, Any]:
    """Regra pura deterministica da Politica 2 (Equilibrada) sobre a banca."""
    eq = max(0.0, float(equity))
    base = max(1.0, float(base_balance))
    m_prof = float(monthly_profit)
    withdrawn_m = max(0.0, float(already_withdrawn_month))

    # Determina degrau alvo e proximo marco
    if eq >= 100_000.0:
        phase_idx = 4
        phase_label = "ALVO • $100K+"
        tier_cap = 10_000.0
        next_milestone = 200_000.0
        next_label = "$200.000 (ESCALA INSTITUCIONAL)"
    elif eq >= 65_000.0:
        phase_idx = 3
        phase_label = "FASE 2B • $65K+"
        tier_cap = 5_000.0
        next_milestone = 100_000.0
        next_label = "$100.000 (LIBERA $10.000/MÊS)"
    elif eq >= 35_000.0:
        phase_idx = 3
        phase_label = "FASE 2A • $35K+"
        tier_cap = 3_000.0
        next_milestone = 65_000.0
        next_label = "$65.000 (LIBERA $5.000/MÊS)"
    elif eq >= 20_000.0:
        phase_idx = 2
        phase_label = "FASE 1 • $20K+"
        tier_cap = 1_000.0
        next_milestone = 35_000.0
        next_label = "$35.000 (LIBERA $3.000/MÊS)"
    elif eq >= 11_500.0:
        phase_idx = 1
        phase_label = "COLCHÃO • $11.5K (50X)"
        tier_cap = 0.0
        next_milestone = 20_000.0
        next_label = "$20.000 (LIBERA $1.000/MÊS)"
    else:
        phase_idx = 0
        phase_label = "BASE • $10K (20X)"
        tier_cap = 0.0
        next_milestone = 20_000.0
        next_label = "$20.000 (LIBERA $1.000/MÊS)"

    if tier_cap <= 0.0 or m_prof <= 0.0:
        gross_allowed = 0.0
    else:
        # Teto 30% do lucro do mes e nunca reduz a banca abaixo de $15.000
        gross_allowed = min(tier_cap, m_prof * 0.30, max(0.0, eq - 15_000.0))

    available = round(max(0.0, gross_allowed - withdrawn_m), 2)
    progress_pct = round(min(100.0, max(0.0, (eq / next_milestone) * 100.0)), 1)

    return {
        "policy_name": "POLÍTICA EQUILIBRADA",
        "phase_index": phase_idx,
        "phase_label": phase_label,
        "tier_monthly_cap_usd": tier_cap,
        "available_withdrawal_usd": available,
        "already_withdrawn_month_usd": round(withdrawn_m, 2),
        "next_milestone_usd": next_milestone,
        "next_milestone_label": next_label,
        "progress_pct": progress_pct,
        "cushion_50x_unlocked": eq >= (base * 1.15),
    }


def _load_withdrawals(path: str = WITHDRAWALS_PATH) -> List[Dict[str, Any]]:
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_withdrawals(items: List[Dict[str, Any]], path: str = WITHDRAWALS_PATH) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(items, f, indent=2, ensure_ascii=False)


def _get_live_bankroll_snapshot() -> Dict[str, Any]:
    from config import settings
    from services.database_service import database_service

    base = float(getattr(settings, "OKX_SIMULATED_BALANCE", 10000.0))
    equity = float(getattr(database_service, "current_consolidated_balance", base) or base)
    peak = float(getattr(database_service, "equity_peak", max(base, equity)) or max(base, equity))
    floor = float(getattr(database_service, "equity_floor", round(base * 0.85, 2)) or round(base * 0.85, 2))
    realized = round(equity - base, 2)
    return {
        "base_balance": round(base, 2),
        "equity": round(equity, 2),
        "equity_peak": round(peak, 2),
        "equity_floor": round(floor, 2),
        "realized_pnl_usd": realized,
    }


@router.get("/summary")
async def get_wealth_summary():
    """Retorna o resumo executivo da banca, Cofre Cartao OKX e historico de retiradas."""
    snap = _get_live_bankroll_snapshot()
    items = _load_withdrawals()
    now_ym = datetime.now(timezone.utc).strftime("%Y-%m")
    withdrawn_month = sum(float(x.get("amount_usd", 0.0)) for x in items if x.get("ym") == now_ym)
    total_withdrawn = round(sum(float(x.get("amount_usd", 0.0)) for x in items), 2)

    policy = compute_balanced_policy(
        equity=snap["equity"],
        base_balance=snap["base_balance"],
        monthly_profit=max(0.0, snap["realized_pnl_usd"]),
        already_withdrawn_month=withdrawn_month,
    )

    return {
        **snap,
        "roi_pct": round((snap["realized_pnl_usd"] / max(snap["base_balance"], 1.0)) * 100.0, 2),
        "total_withdrawn_usd": total_withdrawn,
        "withdrawals_count": len(items),
        "withdrawals": items[-12:][::-1],
        **policy,
    }


@router.post("/withdraw")
async def register_okx_card_withdrawal(req: WithdrawalRequest):
    """Registra uma retirada disponivel para o Cartao OKX (respeitando o teto da Politica Equilibrada)."""
    snap = _get_live_bankroll_snapshot()
    items = _load_withdrawals()
    now_dt = datetime.now(timezone.utc)
    now_ym = now_dt.strftime("%Y-%m")
    withdrawn_month = sum(float(x.get("amount_usd", 0.0)) for x in items if x.get("ym") == now_ym)

    policy = compute_balanced_policy(
        equity=snap["equity"],
        base_balance=snap["base_balance"],
        monthly_profit=max(0.0, snap["realized_pnl_usd"]),
        already_withdrawn_month=withdrawn_month,
    )
    if req.amount_usd > policy["available_withdrawal_usd"]:
        raise HTTPException(
            status_code=400,
            detail=f"Valor excede o disponivel pela Politica Equilibrada (${policy['available_withdrawal_usd']:,.2f}).",
        )

    rec = {
        "id": f"W-{int(now_dt.timestamp())}",
        "ym": now_ym,
        "timestamp": now_dt.isoformat(),
        "amount_usd": round(req.amount_usd, 2),
        "note": req.note,
        "equity_at_withdrawal": snap["equity"],
    }
    items.append(rec)
    _save_withdrawals(items)
    return {"success": True, "withdrawal": rec, "remaining_available_usd": round(policy["available_withdrawal_usd"] - req.amount_usd, 2)}
