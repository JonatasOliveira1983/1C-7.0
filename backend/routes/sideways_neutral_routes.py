# -*- coding: utf-8 -*-
"""
Rotas Read-Only do Motor Lateral Isolado (SidewaysNeutralEngine — Shadow/Paper)
===============================================================================
Expõe o estado ao vivo de `scratch/sideways_neutral_paper_state.json` sem
interferir em nada do Titan Engine ou da interface atual.
"""

import json
import os
from fastapi import APIRouter

router = APIRouter(prefix="/api/v1/sideways-neutral", tags=["Sideways Neutral Engine"])

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
_STATE_PATH = os.path.join(_ROOT, "scratch", "sideways_neutral_paper_state.json")


@router.get("/status")
async def get_sideways_neutral_status():
    if not os.path.exists(_STATE_PATH):
        return {
            "status": "not_started",
            "message": "Daemon shadow ainda não gerou estado. Rode scripts/run_sideways_neutral_shadow.py.",
        }
    try:
        with open(_STATE_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        return {"status": "running", **data}
    except Exception as exc:
        return {"status": "error", "message": str(exc)}
