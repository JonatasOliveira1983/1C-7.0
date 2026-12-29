# -*- coding: utf-8 -*-
"""
Rotas FastAPI da Sala de Sinais — 1Crypten Space (66 Criptos >=50x + Sniper 15m + Auditoria SQLite)
  - GET /api/v1/signals/feed?tf=4H|1H&refresh=false
  - GET /api/v1/signals/audit?coin=ALL&status=ALL&refresh_prices=true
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


@router.get("/audit")
async def get_signals_audit(
    coin: str = Query(default="ALL", description="Filtrar historico por moeda (ex: OP, BTC, ALL)"),
    status: str = Query(default="ALL", description="Filtrar por status: ALL, OPEN, WIN, LOSS"),
    refresh_prices: bool = Query(default=True, description="Atualizar precos das simulacoes abertas na OKX"),
):
    return await signal_room_service.get_audit_view(coin=coin, status=status, refresh_prices=refresh_prices)
