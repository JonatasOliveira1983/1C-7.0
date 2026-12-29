# -*- coding: utf-8 -*-
"""
Rotas FastAPI da Sala de Sinais — 1Crypten Space (V241)
  - GET /api/v1/signals/feed?tf=4H|1H&refresh=false
"""
from __future__ import annotations

from fastapi import APIRouter, Query
try:
    from backend.services.signal_room_service import signal_room_service
except ImportError:
    from services.signal_room_service import signal_room_service

router = APIRouter(prefix="/api/v1/signals", tags=["Sala de Sinais"])


@router.get("/feed")
async def get_signals_feed(
    tf: str = Query(default="4H", description="Timeframe do Radar Mola: 4H ou 1H"),
    refresh: bool = Query(default=False, description="Forcar nova varredura na OKX"),
):
    return await signal_room_service.get_feed(timeframe=tf, force_refresh=refresh)
