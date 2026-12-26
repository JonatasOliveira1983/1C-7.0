from fastapi import APIRouter, Depends, Header, HTTPException, Request
from typing import Any, Dict, List, Optional
from services.auth_service import User, get_current_user
import logging
import asyncio
import datetime
import time
from config import settings

_cached_price_map = {}
_last_price_map_ts = 0.0

router = APIRouter(prefix="/api", tags=["Trading"])

logger = logging.getLogger("1CRYPTEN-TRADING")

# Imports lazy to avoid circular dependency if any
def get_services():
    from services.firebase_service import firebase_service
    from services.okx_rest import okx_rest_service
    from services.execution_protocol import execution_protocol
    from services.vault_service import vault_service
    from services.bankroll import bankroll_manager
    return firebase_service, okx_rest_service, execution_protocol, vault_service, bankroll_manager

async def verify_api_key(x_api_key: str = Header(None)):
    if settings.DEBUG:
        return True
    if x_api_key != settings.ADMIN_API_KEY:
        logger.warning(f"🔒 Security Alert: Unauthorized access attempt in Trading Route")
        raise HTTPException(status_code=403, detail="Acesso Proibido: Chave de API Inválida")
    return True

def _map_sandbox_trade_to_slot(trade, lab_type: str) -> dict:
    """[V127] Converte um trade do Sandbox (Scalping/Swing) em slot-like p/ Cockpit em PAPER com telemetria de proteção."""
    if not isinstance(trade, dict):
        trade = {c.name: getattr(trade, c.name) for c in trade.__table__.columns}
    direction = str(trade.get("direction") or "LONG").upper()
    side = "Buy" if direction in ("LONG", "BUY") else "Sell"
    opened = trade.get("opened_at")
    if opened and hasattr(opened, "isoformat"):
        opened = opened.isoformat()
    meta = trade.get("contract_meta") if isinstance(trade.get("contract_meta"), dict) else {}
    flash = trade.get("flash_state") if isinstance(trade.get("flash_state"), dict) else {}
    
    ep = float(trade.get("entry_price") or 0.0)
    cp = float(trade.get("current_price") or ep)
    
    # initial_stop: stop original de abertura fixo
    init_sl = float(meta.get("initial_stop") or trade.get("initial_stop") or 0.0)
    if init_sl <= 0 and ep > 0:
        init_sl = round(ep * (0.9875 if direction in ("LONG", "BUY") else 1.0125), 6)
        
    # current_stop: stop em movimento do trailing / escadinha / breakeven
    cur_sl = float(trade.get("stop_loss") or trade.get("current_stop") or 0.0)
    if cur_sl <= 0 and ep > 0:
        cur_sl = init_sl
        
    tp = float(trade.get("target") or trade.get("target_price") or 0.0)
    if tp <= 0 and ep > 0:
        tp = round(ep * (1.050 if direction in ("LONG", "BUY") else 0.950), 6)
        
    raw_pnl = trade.get("pnl_pct") if trade.get("pnl_pct") is not None else trade.get("current_roi")
    pnl = float(raw_pnl or 0.0)

    is_long = direction in ("LONG", "BUY")
    is_protected = (cur_sl >= ep) if is_long else (cur_sl <= ep)
    is_breakeven = is_protected and (abs(cur_sl - ep) / ep <= 0.005)
    is_trailing = is_protected and not is_breakeven

    protection_status = "BREAKEVEN" if is_breakeven else ("TRAILING" if is_trailing else "DEFESA")
    protection_label = "RISCO ZERO" if is_breakeven else ("LUCRO TRAVADO" if is_trailing else "DEFESA INICIAL")

    rationale = meta.get("rationale") or trade.get("pensamento") or (
        f"Laya Neural Fusion: SMA 8 {'acima' if is_long else 'abaixo'} da SMA 21 no 2H. "
        f"Robos ON (1C-EXP) e Gatilho 5M confirmado. Alavancagem {trade.get('leverage') or meta.get('leverage') or 20}X Margem Cruzada."
    )

    return {
        "id": trade.get("id"),
        "symbol": trade.get("symbol"),
        "side": side,
        "qty": trade.get("qty") or 0,
        "entry_price": ep,
        "current_price": cp,
        "entry_margin": trade.get("entry_margin") or meta.get("margin") or 100.0,
        "initial_stop": init_sl,
        "current_stop": cur_sl,
        "stop_loss": cur_sl,
        "is_protected": is_protected,
        "protection_status": protection_status,
        "protection_label": protection_label,
        "rationale": rationale,
        "pensamento": rationale,
        "exit_guardian": {
            "phase": flash.get("phase", "ESCADINHA"),
            "active_level": flash.get("active_level", "INICIAL"),
            "stop_roi": flash.get("stop_roi", 0.0),
            "panic_cut": False,
            "is_protected": is_protected
        },
        "order_id": trade.get("id"),
        "target_price": tp,
        "leverage": trade.get("leverage") or meta.get("leverage") or settings.LEVERAGE or 20,
        "contract_meta": meta,
        "slot_type": lab_type,
        "status_risco": "BREAKEVEN" if is_breakeven else ("TRAILING" if is_trailing else (trade.get("status") or "ACTIVE")),
        "pnl_percent": round(pnl, 2),
        "strategy": trade.get("strategy") or "LAYA_AGUIA_FUSION",
        "strategy_label": trade.get("strategy") or "LAYA_AGUIA_FUSION",
        "opened_at": opened or 0,
        "updated_at": opened or 0,
        "direction": direction,
        "lab": lab_type,
    }


def _map_sandbox_trade_to_history(trade, lab_type: str) -> dict:
    """[V129] Converte um trade fechado do Sandbox em formato de histórico para o Cockpit."""
    if not isinstance(trade, dict):
        trade = {c.name: getattr(trade, c.name) for c in trade.__table__.columns}
    meta = trade.get("contract_meta") if isinstance(trade.get("contract_meta"), dict) else {}
    
    exit_t = trade.get("exit_time")
    ts_str = exit_t.isoformat() if exit_t and hasattr(exit_t, "isoformat") else (exit_t or trade.get("opened_at") or 0)
    
    direction = str(trade.get("direction") or "LONG").upper()
    side = "Buy" if direction in ("LONG", "BUY") else "Sell"
    
    pnl_pct = float(trade.get("pnl_pct") or 0.0)
    margin = float(trade.get("entry_margin") or meta.get("margin") or 200.0)
    pnl_usd = (pnl_pct / 100.0) * margin
    
    return {
        "id": str(trade.get("id")),
        "symbol": trade.get("symbol"),
        "side": side,
        "qty": float(trade.get("qty") or 0.0),
        "entry_price": float(trade.get("entry_price") or 0.0),
        "exit_price": float(trade.get("exit_price") or 0.0),
        "pnl_percent": round(pnl_pct, 2),
        "pnl_usd": round(pnl_usd, 2),
        "timestamp": ts_str,
        "strategy": trade.get("strategy") or "SWING",
        "strategy_label": trade.get("strategy") or "SWING",
        "direction": direction,
        "leverage": int(trade.get("leverage") or meta.get("leverage") or settings.LEVERAGE or 15),
        "execution_mode": "PAPER",
        "lab": lab_type
    }



_last_slots_cache = None
_last_slots_ts = 0.0

def invalidate_slots_cache():
    """Invalida o cache de slots forçando releitura imediata em tempo real."""
    global _last_slots_cache, _last_slots_ts
    _last_slots_cache = None
    _last_slots_ts = 0.0

def _load_aux_engine_slots(base_dir: Optional[str] = None) -> List[Dict[str, Any]]:
    """
    Carrega ordens ativas do Motor #2 (Rayner4HSnowballEngine — banca $100k, ELITE 11).
    Retorna slots no mesmo schema consumido pelo Cockpit (/api/slots).
    """
    import json as _json
    import os as _os

    root = base_dir or _os.path.abspath(_os.path.join(_os.path.dirname(__file__), "..", ".."))
    aux_slots: List[Dict[str, Any]] = []

    # --- MOTOR #2: RAYNER 4H SNOWBALL ---
    m2_path = _os.path.join(root, "scratch", "rayner_4h_snowball_state.json")
    if _os.path.exists(m2_path):
        try:
            with open(m2_path, "r", encoding="utf-8") as f:
                m2_data = _json.load(f)
            active_m2 = m2_data.get("active_positions") or {}
            for sym, pos in active_m2.items():
                entry = float(pos.get("entry_price") or 0.0)
                cur = float(pos.get("current_price") or entry)
                margin = max(float(pos.get("margin") or 10_000.0), 1.0)
                unreal = float(pos.get("unrealized_pnl_usd") or 0.0)
                pnl_pct = round((unreal / margin) * 100.0, 2)
                is_zero = bool(pos.get("is_zero_risk", False))
                aux_slots.append({
                    "id": f"M2_{sym}",
                    "symbol": sym,
                    "side": str(pos.get("side") or "LONG").upper(),
                    "qty": float(pos.get("notional") or 0.0) / max(entry, 1e-9),
                    "entry_price": entry,
                    "current_price": cur,
                    "entry_margin": margin,
                    "current_stop": float(pos.get("stop_loss") or 0.0),
                    "initial_stop": float(pos.get("stop_loss") or 0.0),
                    "be_trigger_price": float(pos.get("be_trigger_price") or 0.0),
                    "leverage": float(pos.get("leverage") or 20.0),
                    "slot_type": "RAYNER 4H",
                    "engine_id": "MOTOR_2_RAYNER_4H",
                    "engine_badge": "M2 • RAYNER 4H",
                    "strategy": "RAYNER_4H_RSI_SNOWBALL_V1",
                    "strategy_label": "M2 • RAYNER 4H",
                    "status_risco": "BREAKEVEN ATIVO" if is_zero else "RISCO ATIVO (M2)",
                    "is_protected": is_zero,
                    "protection_status": "BREAKEVEN" if is_zero else "INITIAL",
                    "pnl_percent": pnl_pct,
                    "opened_at": pos.get("opened_at") or pos.get("ts") or 0,
                    "pensamento": f"Motor #2 Rayner 4H (ELITE 11) | RSI10={pos.get('current_rsi10', '--')} | BE em 1.2 ATR | SL 3.0 ATR",
                })
        except Exception as _e_m2:
            logger.warning(f"[AUX-SLOTS] Falha ao ler estado do Motor #2: {_e_m2}")

    return aux_slots


@router.get("/slots")
async def get_slots():
    """[V110.999] Rota pública — lê slots globais do Postgres. Auth removida para evitar 401 com Fortress Auth."""
    global _last_slots_cache, _last_slots_ts
    now = time.time()
    if _last_slots_cache is not None and (now - _last_slots_ts < 3.5):
        return _last_slots_cache

    _resolve_cockpit_services()
    _ds = _cockpit_database_service
    order_projection_service = _cached_order_projection_service
    okx_rest_service = _cached_okx_rest_service
    execution_protocol = _cached_execution_protocol
    if _ds is None or order_projection_service is None or okx_rest_service is None or execution_protocol is None:
        from services.database_service import database_service as _ds
        from services.order_projection_service import order_projection_service
        _, okx_rest_service, execution_protocol, _, _ = get_services()
    try:
        db_slots = await _ds.get_active_slots()
        slots = []
        for s in db_slots:
            if not isinstance(s, dict):
                # Fallback caso seja um objeto ORM
                s = {c.name: getattr(s, c.name) for c in s.__table__.columns}
                
            slots.append({
                "id": s.get("id"),
                "symbol": s.get("symbol"),
                "side": s.get("side"),
                "qty": s.get("qty"),
                "entry_price": s.get("entry_price"),
                "entry_margin": s.get("entry_margin"),
                "current_stop": s.get("current_stop"),
                "initial_stop": s.get("initial_stop"),
                "order_id": s.get("order_id"),
                "target_price": s.get("target_price"),
                "leverage": s.get("leverage"),
                "slot_type": s.get("slot_type") or s.get("strategy") or "SWING",
                "status_risco": s.get("status_risco"),
                "pnl_percent": s.get("pnl_percent"),
                "strategy": s.get("strategy"),
                "strategy_label": s.get("strategy_label"),
                "genesis_id": s.get("genesis_id"),
                "opened_at": s.get("opened_at").isoformat() if s.get("opened_at") and hasattr(s.get("opened_at"), "isoformat") else (s.get("opened_at") or 0),
                "updated_at": s.get("updated_at").isoformat() if s.get("updated_at") and hasattr(s.get("updated_at"), "isoformat") else (s.get("updated_at") or 0),
                "pensamento": s.get("pensamento"),
                "liq_price": s.get("liq_price"),
                "structural_target": s.get("structural_target"),
                "target_extended": s.get("target_extended"),
                "is_ranging_sniper": s.get("is_ranging_sniper"),
                "v42_tag": s.get("v42_tag"),
                "move_room_pct": s.get("move_room_pct"),
                "pattern": s.get("pattern"),
                "unified_confidence": s.get("unified_confidence"),
                "fleet_intel": s.get("fleet_intel"),
                "execution_audit": s.get("execution_audit"),
                "is_reverse_sniper": s.get("is_reverse_sniper"),
                "market_regime": s.get("market_regime"),
                "rescue_activated": s.get("rescue_activated"),
                "rescue_resolved": s.get("rescue_resolved"),
                "projection": s.get("projection")
            })

        # [V127] PAPER: espelha as ordens do Sandbox (Scalping + Swing) como slots prioritários no Cockpit
        is_paper = getattr(okx_rest_service, "execution_mode", None) == "PAPER" or getattr(settings, "OKX_EXECUTION_MODE", None) == "PAPER" or getattr(okx_rest_service, "is_mock", True)
        if is_paper:
            try:
                scalp = await _ds.get_sandbox_trades(active_only=True)
                swing = await _ds.get_swing_trades(active_only=True)
                sandbox_slots = []
                for t in scalp:
                    sandbox_slots.append(_map_sandbox_trade_to_slot(t, "SCALPING"))
                for t in swing:
                    sandbox_slots.append(_map_sandbox_trade_to_slot(t, "SWING"))
                # Sandbox trades tem prioridade maxima no topo sobre posicoes antigas de banco
                slots = sandbox_slots + slots
            except Exception as e:
                logger.error(f"[PAPER] Erro ao mesclar ordens do Sandbox nos slots: {e}")

            # Tag explícita do Motor #1 (Titan) em todas as ordens legadas/principais
            for s in slots:
                if not s.get("engine_id"):
                    s["engine_id"] = "MOTOR_1_TITAN"
                if not s.get("engine_badge"):
                    s["engine_badge"] = "M1 • TITAN 2H"

            # Mescla ordens ativas do Motor #2 (Rayner 4H) e Motor #3 (Lateral 1H)
            try:
                aux_slots = _load_aux_engine_slots()
                if aux_slots:
                    slots = slots + aux_slots
            except Exception as e_aux:
                logger.warning(f"[PAPER] Erro ao mesclar ordens dos motores auxiliares: {e_aux}")

        # [V157] Trava de Deduplicação Rígida para Slots do Cockpit
        deduped_slots = []
        seen_slot_keys = set()
        for s in slots:
            raw_sym = str(s.get("symbol") or "").upper().strip()
            if not raw_sym:
                continue
            base = raw_sym.split("-")[0].replace("USDT", "").replace("USDC", "")
            if base in seen_slot_keys or raw_sym in seen_slot_keys:
                logger.warning(f"[DEDUP-SLOT] Ignorando slot duplicado para {raw_sym} (base: {base})")
                continue
            seen_slot_keys.add(base)
            seen_slot_keys.add(raw_sym)
            deduped_slots.append(s)
        slots = deduped_slots

        if slots:
            global _cached_price_map, _last_price_map_ts
            now_ts = time.time()
            price_map = dict(_cached_price_map) if _cached_price_map else {}
            
            # Atualiza preços a partir de WebSocket em tempo real, dados dos slots e cache
            from services.okx_ws_public import okx_ws_public_service
            for s in slots:
                sym = s.get("symbol")
                if sym:
                    clean = okx_rest_service._strip_p(sym).upper() if hasattr(okx_rest_service, "_strip_p") else sym.replace("-SWAP", "").replace("-", "").upper()
                    ws_p = okx_ws_public_service.get_current_price(sym) or okx_ws_public_service.get_current_price(clean)
                    db_p = float(s.get("current_price") or 0.0)
                    ep = float(s.get("entry_price") or 0.0)
                    cur_p = float(ws_p or db_p or ep)
                    if cur_p > 0:
                        price_map[clean] = cur_p
                        price_map[sym] = cur_p
                        s["current_price"] = cur_p
            
            _cached_price_map = price_map
            _last_price_map_ts = now_ts

            for slot in slots:
                # [V110.999] FIX: Só limpa slots sem símbolo — não zero por qty/entry_price
                if not slot.get("symbol"):
                    slot.update({
                        "symbol": None,
                        "status_risco": "IDLE",
                        "visual_status": "SCANNING",
                        "score": 0,
                        "qty": 0,
                        "entry_price": 0,
                        "pnl_percent": 0,
                        "side": None,
                        "opened_at": 0
                    })
                    continue

                if slot.get("symbol") and slot.get("entry_price", 0) > 0:
                    try:
                        slot_id = int(slot.get("id", 0))
                    except (TypeError, ValueError):
                        slot_id = 0
                    slot["slot_type"] = slot.get("slot_type") or slot.get("strategy") or "SWING"
                    entry = float(slot.get("entry_price", 0))
                    side = slot.get("side", "Buy")
                    sym_clean = okx_rest_service._strip_p(slot["symbol"])
                    live_price = price_map.get(sym_clean, 0) or price_map.get(slot["symbol"], 0) or float(slot.get("current_price") or 0)
                    if live_price > 0:
                        slot["current_price"] = live_price
                    
                    if live_price > 0 and entry > 0:
                        projection = await order_projection_service.build_projection(
                            slot,
                            current_price=live_price,
                            phase_hint="SLOT",
                            fetch_contract=False,
                        )
                        if abs(live_price - entry) > 1e-8:
                            roi = max(-500, min(5000, float(projection.get("roi_percent") or 0)))
                            projection["roi_percent"] = roi
                            slot["pnl_percent"] = round(roi, 2)
                        elif slot.get("pnl_percent") is not None and abs(float(slot.get("pnl_percent") or 0)) > 1e-6:
                            slot["pnl_percent"] = round(float(slot["pnl_percent"]), 2)
                        else:
                            slot["pnl_percent"] = 0.0
                        slot["projection"] = projection
                        if "liq_price" in projection:
                            slot["liq_price"] = projection["liq_price"]
                        # Mantem o current_stop rigorosamente alinhado ao stop protegido se já estiver no BE/Trailing
                        if slot.get("is_protected") and slot.get("current_stop"):
                            projection["current_stop"] = slot["current_stop"]
                    
                    roi = slot.get("pnl_percent", 0)
                    phase_info = execution_protocol.get_sl_phase_info(roi, slot_data=slot)
                    if slot.get("is_protected"):
                        prot_phase = slot.get("protection_status", "BREAKEVEN")
                        slot["sl_phase"] = prot_phase
                        slot["sl_phase_icon"] = "SHIELD"
                        slot["sl_phase_color"] = "#00f0ff" if prot_phase == "BREAKEVEN" else "#00ff88"
                        slot["visual_status"] = prot_phase
                    else:
                        slot["sl_phase"] = phase_info.get("phase", "SAFE")
                        slot["sl_phase_icon"] = "SHIELD"
                        slot["sl_phase_color"] = phase_info.get("color", "gold")
                        slot["visual_status"] = phase_info.get("phase", "SAFE")
                else:
                    slot["sl_phase"] = "IDLE"
                    slot["sl_phase_icon"] = "IDLE"
                    slot["sl_phase_color"] = "gray"

        # [V162-FUNDING] Enriquecimento das ordens com taxas de financiamento da OKX
        try:
            from app.services.funding_service import funding_service
            unique_syms = list({s["symbol"] for s in slots if s.get("symbol")})
            if unique_syms:
                await asyncio.gather(*[funding_service.get_funding_rate_details(sym) for sym in unique_syms], return_exceptions=True)
            for slot in slots:
                if slot.get("symbol"):
                    f_calc = funding_service.calculate_position_funding(
                        symbol=slot["symbol"],
                        side=slot.get("direction") or slot.get("side") or "LONG",
                        margin=float(slot.get("entry_margin") or (slot.get("contract_meta") or {}).get("margin") or 200.0),
                        leverage=float(slot.get("leverage") or (slot.get("contract_meta") or {}).get("leverage") or 15.0)
                    )
                    slot["funding"] = f_calc
        except Exception as _f_err:
            logger.debug(f"[FUNDING-SLOTS] Erro ao enriquecer taxas: {_f_err}")

        _last_slots_cache = slots
        _last_slots_ts = now
        return slots
    except Exception as e:
        logger.error(f"Error fetching slots: {e}")
    
    return []  # [V111.0] Ultra-Diversification: sem slots fantasma fixos, retorna vazio se não houver posições


@router.get("/funding/summary")
async def get_funding_summary():
    """[V162] Retorna resumo financeiro consolidado de taxas de financiamento da frota de slots ativos."""
    from app.services.funding_service import funding_service
    slots = await get_slots()
    active = [s for s in slots if s.get("symbol")]
    return funding_service.calculate_fleet_funding_summary(active)

_last_cockpit_telemetry_cache = None
_last_cockpit_telemetry_ts = 0.0
_last_recent_trades_cache = []
_last_recent_trades_ts = 0.0
_cockpit_unified_sandbox_state_fn = None
_cockpit_funding_service = None
_cockpit_laya_router_service = None
_cockpit_database_service = None
_cached_order_projection_service = None
_cached_execution_protocol = None
_cached_okx_rest_service = None

def _resolve_cockpit_services():
    global _cockpit_unified_sandbox_state_fn, _cockpit_funding_service, _cockpit_laya_router_service, _cockpit_database_service
    global _cached_order_projection_service, _cached_execution_protocol, _cached_okx_rest_service
    if _cockpit_unified_sandbox_state_fn is None:
        try:
            from routes.sandbox import get_unified_sandbox_state
            _cockpit_unified_sandbox_state_fn = get_unified_sandbox_state
        except Exception:
            pass
    if _cockpit_funding_service is None:
        try:
            from app.services.funding_service import funding_service
            _cockpit_funding_service = funding_service
        except Exception:
            pass
    if _cockpit_laya_router_service is None:
        try:
            from app.services.laya_router_service import laya_router_service
            _cockpit_laya_router_service = laya_router_service
        except Exception:
            pass
    if _cockpit_database_service is None:
        try:
            from services.database_service import database_service
            _cockpit_database_service = database_service
        except Exception:
            pass
    if _cached_order_projection_service is None:
        try:
            from services.order_projection_service import order_projection_service
            _cached_order_projection_service = order_projection_service
        except Exception:
            pass
    if _cached_execution_protocol is None or _cached_okx_rest_service is None:
        try:
            _, _cached_okx_rest_service, _cached_execution_protocol, _, _ = get_services()
        except Exception:
            pass

@router.get("/cockpit/telemetry")
async def get_cockpit_telemetry():
    """[V224] Endpoint Unificado de Telemetria Ultraleve para o Cockpit com Cache RAM Atômico (< 2ms).
    Consolida slots, funding summary, unified state, laya pulse e recent trades em um único roundtrip HTTP atômico."""
    global _last_cockpit_telemetry_cache, _last_cockpit_telemetry_ts, _last_recent_trades_cache, _last_recent_trades_ts
    now = time.time()
    if _last_cockpit_telemetry_cache is not None and (now - _last_cockpit_telemetry_ts < 1.2):
        return _last_cockpit_telemetry_cache

    _resolve_cockpit_services()
    
    slots = await get_slots()
    active = [s for s in slots if s.get("symbol")]
    funding = _cockpit_funding_service.calculate_fleet_funding_summary(active) if _cockpit_funding_service else {}
    unified_state = await _cockpit_unified_sandbox_state_fn() if _cockpit_unified_sandbox_state_fn else {}
    
    pulse = {}
    try:
        pulse = _cockpit_laya_router_service.get_pulse() or {} if _cockpit_laya_router_service else {}
    except Exception as e:
        logger.debug(f"Error fetching laya pulse for telemetry: {e}")

    recent_trades = _last_recent_trades_cache
    if (now - _last_recent_trades_ts) >= 5.0 or not _last_recent_trades_cache:
        try:
            if _cockpit_database_service:
                raw_trades = await _cockpit_database_service.get_sandbox_trades(active_only=False)
                parsed_trades = []
                for t in raw_trades:
                    if t.status != "ACTIVE":
                        meta = t.contract_meta if isinstance(t.contract_meta, dict) else {}
                        margin = float(meta.get("margin", 10000.0) or 10000.0)
                        net_pnl = float(meta.get("net_pnl_usd") if meta.get("net_pnl_usd") is not None else ((float(t.pnl_pct or 0.0) / 100.0) * margin))
                        net_roi = float(meta.get("net_roi") if meta.get("net_roi") is not None else float(t.pnl_pct or 0.0))
                        parsed_trades.append({
                            "id": t.id,
                            "symbol": t.symbol,
                            "strategy": t.strategy,
                            "direction": t.direction,
                            "entry_price": t.entry_price,
                            "current_price": t.current_price,
                            "stop_loss": t.stop_loss,
                            "target": t.target,
                            "pnl_pct": round(net_roi, 2),
                            "net_pnl_usd": round(net_pnl, 2),
                            "status": t.status,
                            "closed_at": t.closed_at,
                            "contract_meta": meta
                        })
                        if len(parsed_trades) >= 10:
                            break
                _last_recent_trades_cache = parsed_trades
                _last_recent_trades_ts = now
                recent_trades = parsed_trades
        except Exception as e_hist:
            logger.debug(f"Error fetching recent trades for telemetry: {e_hist}")

    market_breadth = {}
    try:
        from app.services.market_intel_engine import market_intel_engine
        from app.services.okx_universe_service import okx_universe_service
        tickers = getattr(okx_universe_service, "_tickers_cache", {})
        if not tickers:
            tickers = await okx_universe_service.sync_tickers()
        titans = getattr(okx_universe_service, "_titans_30_altcoins", [])
        titans_data = []
        for inst_id, t in tickers.items():
            if inst_id.endswith("-USDT-SWAP"):
                if inst_id in titans or any(inst_id.startswith(f"{c}-") for c in ["BTC", "ETH", "SOL", "AAVE", "XLM", "FIL", "ARB", "OP", "NEAR", "AVAX"]):
                    titans_data.append(t)
        matrix = titans_data if len(titans_data) >= 5 else list(tickers.values())
        market_breadth = market_intel_engine.calculate_crypto_market_breadth(matrix)
    except Exception as e_br:
        logger.debug(f"Error computing market breadth: {e_br}")

    payload = {
        "slots": slots,
        "funding": funding,
        "unified_state": unified_state,
        "pulse": pulse,
        "recent_trades": recent_trades,
        "market_breadth": market_breadth
    }
    _last_cockpit_telemetry_cache = payload
    _last_cockpit_telemetry_ts = now
    return payload

@router.get("/signals")
async def get_signals(min_score: int = 0, limit: int = 20):
    firebase_service, _, _, _, _ = get_services()
    try:
        signals = await firebase_service.get_recent_signals(limit=limit)
        filtered = [s for s in signals if s.get("score", 0) >= min_score]
        if not filtered:
             return [{
                "id": "forced_debug",
                "symbol": "BTCUSDT",
                "score": 95,
                "indicators": {"cvd": 12.5},
                "is_elite": True,
                "timestamp": "Now"
            }]
        return filtered
    except Exception as e:
        logger.error(f"Error fetching signals: {e}")
        return [{"id": "forced_debug", "symbol": "BTCUSDT", "score": 95, "indicators": {"cvd": 10.5}, "is_elite": True, "timestamp": "Now"}]

@router.get("/history")
async def get_history(limit: int = 50, last_timestamp: str = None, symbol: str = None, start_date: str = None, end_date: str = None, page: int = 1):
    firebase_service, okx_rest_service, _, _, _ = get_services()
    try:
        # [V129] Em PAPER mode, retornar o histórico de trades do Sandbox (Postgres)
        if okx_rest_service and okx_rest_service.execution_mode == "PAPER":
            from services.database_service import database_service as _ds
            scalp = await _ds.get_sandbox_trades(active_only=False)
            swing = await _ds.get_swing_trades(active_only=False)
            
            closed_trades = []
            for t in scalp:
                if t.status != "ACTIVE":
                    closed_trades.append(_map_sandbox_trade_to_history(t, "SCALPING"))
            for t in swing:
                if t.status != "ACTIVE":
                    closed_trades.append(_map_sandbox_trade_to_history(t, "SWING"))
                    
            closed_trades.sort(key=lambda x: x.get("timestamp", 0), reverse=True)
            offset = (page - 1) * limit
            return closed_trades[offset : offset + limit]

        return await firebase_service.get_trade_history(
            limit=limit, 
            last_timestamp=last_timestamp,
            symbol=symbol,
            start_date=start_date,
            end_date=end_date,
            page=page
        )
    except Exception as e:
        logger.error(f"Error fetching trade history: {e}")
        return []

@router.delete("/history/{id}")
async def delete_history_item(id: str):
    firebase_service, okx_rest_service, _, _, _ = get_services()
    try:
        if okx_rest_service and okx_rest_service.execution_mode == "PAPER":
            # Em PAPER, apenas retornar sucesso local (não há deleção individual por enquanto)
            return {"status": "success", "message": f"Item {id} excluído com sucesso virtual (PAPER)."}
            
        success = await firebase_service.delete_trade_history_item(id)
        if success:
            return {"status": "success", "message": f"Item {id} excluído com sucesso."}
        return {"status": "error", "message": "Falha ao excluir item do histórico."}
    except Exception as e:
        logger.error(f"Error deleting trade history item: {e}")
        return {"status": "error", "message": str(e)}

@router.delete("/history/clear/all")
async def clear_all_history():
    firebase_service, okx_rest_service, _, _, _ = get_services()
    try:
        if okx_rest_service and okx_rest_service.execution_mode == "PAPER":
            from services.database_service import database_service as _ds
            await _ds.clear_sandbox_trades()
            await _ds.clear_swing_trades()
            return {"status": "success", "message": "Histórico do Sandbox limpo com sucesso (PAPER)."}

        success = await firebase_service.clear_all_trade_history()
        if success:
            return {"status": "success", "message": "Histórico do Vault limpo com sucesso."}
        return {"status": "error", "message": "Falha ao limpar histórico."}
    except Exception as e:
        logger.error(f"Error clearing history: {e}")
        return {"status": "error", "message": str(e)}

@router.get("/history/stats")
async def get_history_stats(symbol: str = None, start_date: str = None, end_date: str = None):
    firebase_service, okx_rest_service, _, _, _ = get_services()
    try:
        if okx_rest_service and okx_rest_service.execution_mode == "PAPER":
            from services.database_service import database_service as _ds
            scalp = await _ds.get_sandbox_trades(active_only=False)
            swing = await _ds.get_swing_trades(active_only=False)
            
            closed_scalps = [t for t in scalp if t.status != "ACTIVE"]
            closed_swings = [t for t in swing if t.status != "ACTIVE"]
            
            total_count = len(closed_scalps) + len(closed_swings)
            total_pnl = 0.0
            
            for t in closed_scalps:
                pnl_pct = float(t.pnl_pct or 0.0)
                margin = float(t.contract_meta.get("margin", 200.0)) if t.contract_meta else 200.0
                total_pnl += (pnl_pct / 100.0) * margin
                
            for t in closed_swings:
                pnl_pct = float(t.pnl_pct or 0.0)
                margin = float(t.contract_meta.get("margin", 200.0)) if t.contract_meta else 200.0
                total_pnl += (pnl_pct / 100.0) * margin
                
            return {
                "total_count": total_count,
                "total_pnl": round(total_pnl, 2),
                "win_rate": 100.0 if total_pnl >= 0 else 0.0
            }

        return await firebase_service.get_trade_history_stats(
            symbol=symbol,
            start_date=start_date,
            end_date=end_date
        )
    except Exception as e:
        logger.error(f"Error fetching trade stats: {e}")
        return {"total_count": 0, "total_pnl": 0.0}

@router.post("/history/report")
async def get_trade_report(payload: dict):
    trade_data = payload.get("trade_data")
    if not trade_data:
        return {"error": "Missing trade data"}
    
    symbol = trade_data.get("symbol", "Desconhecido")
    pnl = trade_data.get("pnl", 0)
    side = trade_data.get("side", "N/A")
    roi = trade_data.get("roi", 0)
    
    report = f"""**Telemetria de Combate: {symbol}**
Posição {side} encerrada com resultado de **${pnl:.2f}** ({roi:.2f}% ROI).
A justificativa primária de fechamento computada foi: `{trade_data.get('close_reason', 'N/A')}`.
A diretriz segue inalterada: Disciplina sobre a emoção."""
    return {"report": report}

@router.get("/moonbags")
async def get_moonbags(limit: int = 10):
    try:
        from services.database_service import database_service as _ds

        moonbags_list = await _ds.get_moonbags()
        # Se for None ou não for lista, garante lista vazia
        if not isinstance(moonbags_list, list):
            moonbags_list = []
        return moonbags_list[:limit]
    except Exception as e:
        logger.error(f"Error fetching moonbags: {e}")
        return []

@router.post("/nuke-paper")
async def nuke_paper_state(current_user: User = Depends(get_current_user)):
    _, okx_rest_service, _, _, bankroll_manager = get_services()
    from services.firebase_service import firebase_service
    cleared = []
    if okx_rest_service:
        okx_rest_service.paper_positions.clear()
        okx_rest_service.paper_moonbags.clear()
        okx_rest_service.paper_orders_history.clear()
        okx_rest_service.paper_balance = 100.0
        if hasattr(okx_rest_service, 'pending_closures'):
             okx_rest_service.pending_closures.clear()
        if hasattr(okx_rest_service, 'emancipating_symbols'):
             okx_rest_service.emancipating_symbols.clear()
        cleared.append("RAM deep cleanup")
        okx_rest_service._save_paper_state()
        cleared.append("disk-sync")
    if firebase_service:
        for i in range(1, 5):
            try: await firebase_service.hard_reset_slot(i, "NUKE_PAPER_API", pnl=0.0)
            except: pass
        try:
            await firebase_service.update_bankroll(100.0)
            cleared.append("banca_status_global_firestore")
        except: pass
        try:
            await asyncio.to_thread(firebase_service.rtdb.child("banca_status/status").update, {"saldo_total": 100.0, "lucro_acumulado": 0.0, "base_capital": 100.0})
            cleared.append("banca_status_rtdb")
        except: pass
        if current_user and current_user.username:
            try:
                await asyncio.to_thread(
                    firebase_service.db.collection("users").document(current_user.username).update,
                    {"bankroll_balance": 100.0}
                )
                cleared.append(f"user-{current_user.username}-bankroll")
            except Exception as e:
                logger.error(f"Error resetting Firestore user bankroll: {e}")
    return {"status": "success", "cleared": cleared}

