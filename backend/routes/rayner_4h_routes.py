# -*- coding: utf-8 -*-
"""
Rotas Read-Only do Motor #2 — Rayner4HSnowballEngine (ELITE 11, 4H EMA200 + RSI10)
==================================================================================
Expõe o estado ao vivo de `scratch/rayner_4h_snowball_state.json` sem interferir
no Motor #1 (Titan Engine) ou na UI atual.
"""

import json
import os
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/rayner-4h", tags=["Rayner 4H Snowball Engine"])

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
_STATE_PATH = os.path.join(_ROOT, "scratch", "rayner_4h_snowball_state.json")


@router.get("/status")
async def get_rayner_4h_status():
    if not os.path.exists(_STATE_PATH):
        return {
            "status": "not_started",
            "message": "Daemon shadow do Motor #2 ainda não gerou estado. Rode scripts/run_rayner_4h_shadow.py.",
        }
    try:
        with open(_STATE_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return {"status": "running", **data}
    except Exception as exc:
        return {"status": "error", "message": str(exc)}


@router.get("/elite11-intel")
async def get_elite11_intel(force: bool = False):
    """Raio-X institucional completo dos 11 pares (LSR, OI, Funding, Suporte/Resistencia 4H, Zonas de Liquidacao, EMA200, RSI10)."""
    from services.elite11_intel_service import elite11_intel_service
    return await elite11_intel_service.get_intel(force=force)
