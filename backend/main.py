# 1CRYPTEN_SPACE_V4.0 - V130 (CACHE BUSTER FOR DEPLOY - DB POOL FIX)
import sys
import codecs
if sys.platform == "win32":
    try:
        # V89.6: Force UTF-8 encoding for Windows console to prevent UnicodeEncodeError with emojis
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except AttributeError:
        # Fallback for older python versions if reconfigure is missing
        import io
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

import traceback
import os
import datetime
import asyncio
import logging
import time
logger = logging.getLogger("1CRYPTEN-MAIN")
from fastapi import FastAPI, Depends, HTTPException, Header, Request
from fastapi.responses import FileResponse, RedirectResponse, HTMLResponse, ORJSONResponse
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.gzip import GZipMiddleware
from pydantic import BaseModel

class ManualChatRequest(BaseModel):
    text: str

from contextlib import asynccontextmanager
from fastapi.staticfiles import StaticFiles
import uvicorn
import ssl
import urllib3
from services.kernel.dispatcher import kernel
from config import settings
from concurrent.futures import ThreadPoolExecutor
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

# V15.1 Fix: Custom Middleware to prevent index.html caching
class NoCacheMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        try:
            response = await call_next(request)
            path_lower = request.url.path.lower()
            # [V110.520] Anti-cache agressivo para arquivos estáticos HTML, rotas SPA e páginas principais
            if any(path in path_lower for path in ["/", "/index.html", "/observatory", "/cockpit"]) or not any(ext in path_lower for ext in [".js", ".css", ".png", ".jpg", ".svg", ".json", ".ico"]):
                response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0, proxy-revalidate, post-check=0, pre-check=0"
                response.headers["Pragma"] = "no-cache"
                response.headers["Expires"] = "Fri, 01 Jan 1990 00:00:00 GMT"
                response.headers["Surrogate-Control"] = "no-store"
            return response
        except Exception as e:
            logger.error(f"❌ ASGI Middleware Exception during {request.url.path}: {str(e)}")
            from fastapi.responses import JSONResponse
            return JSONResponse(
                status_code=500,
                content={"status": "error", "message": "Internal Server Shield: Route Failed", "path": request.url.path}
            )

executor = ThreadPoolExecutor(max_workers=32)
try:
    asyncio.get_event_loop().set_default_executor(executor)
except RuntimeError:
    pass

# V5.2.4.8 Cloud Run Startup Optimization - Infrastructure Protocol
# V90.3: PROTOCOLO COCKPIT - FIM DO CACHE
# V110.40.0: PROTOCOLO COMMAND CENTER PRO - ALMIRANTE ELITE
# V166: ALT PUMP IGNITION (TRÍPLICE CONFLUÊNCIA) + SCREENER 507 PARES OKX + 8 SLOTS DAY TRADE (1H)
# V167: SOVEREIGN UNIFIED ANTI-KNIFE SHIELD & OKX PEARSON PAIR FIX
# V168: OPENVIKING CONTEXT DATABASE & EPISODIC AUTONOMOUS MEMORY (viking://)
# V174: LIQUIDATION HEATMAP WHALE MAGNET & COINGLASS SERVICE
# V175: DIVERGENCE BREAKOUT SCALP & WS SYNC STOP GUARD
# V176: BILATERAL VOLUME SPIKE GUARD & 5-TIER PUMP ARRESTER
# V177: COMPOUND MILESTONE LADDER & SOVEREIGN FLEET PURGE (18 LEGACY AGENTS DECOMMISSIONED)
# V205: SOVEREIGN FLEET 300% ROI WINNING EDITION
# V210: SOVEREIGN 2H SWING PULLBACK EXPANSION & TACTICAL RADAR INTENTION
# V215: TITAN ENGINE & LAYA NEURAL 0.4.31 UNIFIED ARCHITECTURE & DUAL BREAKEVEN 35/60
# V216: SOVEREIGN TELEMETRY LIVE HEARTBEAT & SCALPING PURGE
# V217: DUAL-TIER TITAN ENGINE (GRAU 1 SMA8 SNIPER & GRAU 2 SMA21 SWEEP)
# V218: INSTITUTIONAL DUAL BREAKEVEN (45% / 60%), OPENVIKING CONTEXT ENGINE & MCP 2.X
# V219: TITAN LIQUIDITY SNATCH (SWEEP OF RETAIL STOPS) & BTC MACRO KEYZONES SUPPORT GUARD
# V220: TITAN CONSOLIDATION CEILING SNIPER & PRESERVED 2H STRUCTURAL SL BREATH
# V221: TITAN BTC FIRST NAVIO ALMIRANTE & SIMBIOSE DIRECIONAL 100% DA FROTA
# V226: 50X SNIPER RISK CAP & PURGA DO HIGH_2H_WINDOW
# V228: RESTAURAÇÃO SOBERANA DO BTC FIRST, VETO DE REPIQUE ATIVO DO BTC & VALIDAÇÃO ESTRUTURAL DA SMA 21 NO GRAU 2
# V229: MULTI-TIMEFRAME (1D + 4H + 2H) MACRO TREND LOCK & PERSISTÊNCIA MONOTÔNICA DO HIGH WATERMARK
# V230: UNSLOP MOBILE & DESIGN SYSTEM CANÔNICO (DESIGN.md, design_tokens.css, mobile_app.html 50X Cross)
# V235: MOTOR #2 RAYNER 4H SNOWBALL (ELITE 11, 10x->20x->50x, SLOTS RISCO ZERO) & GROK / xAI DESIGN SYSTEM
# V242: ELITE 20 + MOTOR CAMPEÃO A2 (TRAVA +2% LÍQ. + TRAILING 1% SEM TETO • 48M PF 1.98 • WR 76.4%)
VERSION = "V242-ELITE20-A2-ADAPTIVE-20K-COMPOUNDING"
DEPLOYMENT_ID = "V242_ELITE20_A2_LOCK2_TRAIL1"

# Global Directory Configurations - Hardened for Docker/Cloud Run
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# Standard: backend/main.py -> ../frontend (moved to root)
FRONTEND_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "frontend"))
if not os.path.exists(FRONTEND_DIR):
    # Fallback to old path for backwards compatibility or local tests
    FRONTEND_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "..", "frontend"))
    if not os.path.exists(FRONTEND_DIR):
        # Fallback to current dir if not found (mostly for cloud deployments)
        FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")
print(f"[DEBUG] FRONTEND_DIR: {FRONTEND_DIR}")

# Global references
sovereign_service = None
database_service = None # V110.175
websocket_service = None # V110.175
okx_rest_service = None
okx_ws_public_service = None
bankroll_manager = None
redis_service = None
globals()['sig_gen'] = None        # V12.2: Standardized global

import logging.handlers
# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.handlers.RotatingFileHandler(
            os.path.join(BASE_DIR, "backend_v110_173.log"),
            maxBytes=100 * 1024 * 1024,  # 100MB
            backupCount=5,
            encoding='utf-8'
        )
    ]
)
logger = logging.getLogger("1CRYPTEN-MAIN")
logger.info(f"BASE_DIR: {BASE_DIR}")
logger.info(f"FRONTEND_DIR: {FRONTEND_DIR}")

# [V121] Hermes dashboard removido — código limpo

@asynccontextmanager
async def lifespan(app: FastAPI):
    # V5.2.0: Stability Staggering
    logger.info(f"Initializing 1CRYPTEN SPACE {VERSION}...")
    
    async def start_services():
        global sovereign_service, database_service, websocket_service, okx_rest_service, okx_ws_public_service, bankroll_manager, redis_service, sig_gen
        
        logger.info("Step 0: Loading services (slow-walk mode)...")
        try:
            import importlib
            # Load services with 1s delay each to keep event loop breathing
            logger.info("Step 0.1: Loading Database Service...")
            database_service = importlib.import_module("services.database_service").database_service
            await database_service.initialize()
            
            # [V110.208] AUTO-MIGRATION SHIELD: Ensures DB schema is always up to date
            try:
                from migrate_db import migrate
                await migrate()
                logger.info("✅ Database Schema check complete.")
            except Exception as migrate_err:
                logger.error(f"⚠️ Auto-migration failed, but continuing: {migrate_err}")

            # [V110.505] Initialize Local SQLite (Klines Cache)
            try:
                from services.backtest import data_extractor
                data_extractor.init_db()
                logger.info("✅ Local Klines DB initialized.")
            except Exception as e:
                logger.warning(f"⚠️ Failed to init Local DB: {e}")

            # [V110.701] Initialize Auth DB tables (users, user_okx_tokens, audit_logs, user_sessions)
            try:
                from database.database_service_secure import init_db as init_auth_db
                init_auth_db()
                logger.info("✅ Auth DB tables initialized.")
                
                # [V136-AUTH] Create admin user if not exists
                try:
                    from database.migrations.create_auth_tables import create_admin_user
                    create_admin_user()
                except Exception as admin_err:
                    logger.warning(f"⚠️ Admin user creation skipped: {admin_err}")
            except Exception as e:
                logger.error(f"⚠️ Failed to init Auth DB: {e}")

            # [V120.1] Load Phase Detector history from database
            try:
                from services.phase_detector import phase_detector
                asyncio.create_task(phase_detector.load_history_from_db())
                logger.info("✅ [PHASE-DETECTOR] History loaded from database.")
            except Exception as e:
                logger.warning(f"⚠️ [PHASE-DETECTOR] Failed to load history: {e}")

            # [V120.1] Fetch OKX historical data for Phase Detector (if DB is empty)
            try:
                from services.phase_detector import phase_detector
                if not phase_detector._oi_history:  # Se não há dados em memória, buscar da OKX
                    asyncio.create_task(phase_detector.fetch_okx_historical_data())
                    logger.info("📡 [PHASE-DETECTOR] Fetching OKX historical data in background...")
            except Exception as e:
                logger.warning(f"⚠️ [PHASE-DETECTOR] Failed to schedule OKX data fetch: {e}")

            logger.info("Step 0.2: Initializing WebSocket Service...")
            websocket_service = importlib.import_module("services.websocket_service").websocket_service
            
            logger.info("Step 0.3: Connecting Redis Service...")
            redis_service = importlib.import_module("services.redis_service").redis_service
            try:
                await asyncio.wait_for(redis_service.connect(), timeout=2.0)
            except Exception as e_red:
                logger.warning(f"⚠️ Redis offline no ambiente local, operando em modo fallback: {e_red}")
            await asyncio.sleep(0.5)

            logger.info("Step 1: Loading Sovereign Service...")
            try:
                sovereign_service = importlib.import_module("services.sovereign_service").sovereign_service
                logger.info("Step 1.1: Activating Sovereign Mode (Railway)...")
                await sovereign_service.initialize()
            except Exception as e_sov:
                logger.warning(f"Sovereign Service Init Error: {e_sov}")

            logger.info("Step 0.2: Loading OKX REST Service...")
            try:
                okx_rest_service = importlib.import_module("services.okx_rest").okx_rest_service
                await asyncio.wait_for(okx_rest_service.initialize(), timeout=10.0)
            except Exception as e:
                logger.error(f"OKX REST Init Error: {e}")

            logger.info("Step 0.3: Loading OKX WS Public Service...")
            try:
                okx_ws_public_service = importlib.import_module("services.okx_ws_public").okx_ws_public_service
            except Exception as e_ws_pub:
                logger.warning(f"OKX WS Public load warning: {e_ws_pub}")

            logger.info("Step 0.4: Loading Bankroll Manager...")
            try:
                mod = importlib.import_module("services.bankroll")
                bankroll_manager = mod.bankroll_manager
            except Exception as e_bm:
                logger.warning(f"Bankroll manager load warning: {e_bm}")
            logger.info("Step 0: Service modules loaded")
            
            # [V110.518] DB SANITATION REMOVED TO PRESERVE ACTIVE ORDERS ON DEPLOYS/RESTARTS
            logger.info("🛡️ [V110.519] Startup Order Persistence active. Skipping DB Sanitation.")

            
            logger.info("Step 2: Syncing OKX Instruments...")
            # [V110.400] ALIGNED BOOTSTRAP: Start with Elite 20 + Master Context
            symbols = [f"{s}.P" for s in (settings.ELITE_40_MATRIX + settings.MASTER_CONTEXT_ASSETS)]
            try:
                # Fetch symbols in background
                async def fetch_and_start_ws():
                    try:
                        # [V110.173] Usar get_elite_focus_pairs para concentrar nos Top 20 Elite
                        s = await asyncio.wait_for(
                            okx_rest_service.get_elite_focus_pairs(),
                            timeout=90
                        )
                        if s: await okx_ws_public_service.start(s)
                    except Exception as e: 
                        logger.error(f"Step 2: Symbol Scan or WS Start Error: {e}")
                        await okx_ws_public_service.start(symbols)
                asyncio.create_task(fetch_and_start_ws())
                # [V110.202] Force slot sync on startup - ensuring persistence during deploys
                logger.info("📡 [V110.202] Syncing slots from persistence layer...")
                try:
                    await asyncio.wait_for(bankroll_manager.update_banca_status(), timeout=5.0)
                except Exception as bm_err:
                    logger.warning(f'Bankroll sync skipped: {bm_err}')
            except Exception as e:
                logger.warning(f"Step 2: Symbol fetch scheduled (Background): {e}")

            logger.info("Step 3: Activating Sovereign Agents (Hermes & Telegram)...")
            try:
                from services.signal_generator import signal_generator as sig_gen_module
                globals()['sig_gen'] = sig_gen_module

                # [HERMES] Compliance & Telemetry Agent
                try:
                    from services.agents.hermes_agent import hermes_agent
                    await kernel.register_agent(hermes_agent)
                    await hermes_agent.start()
                    logger.info("[HERMES] Compliance & Telemetry Agent ONLINE - Monitorando docs vs codigo vs runtime.")
                except Exception as hermes_agent_err:
                    logger.warning(f"[HERMES] Agent aviso: {hermes_agent_err}")

                # [HERMES TELEGRAM] Integracao nativa de Telegram
                from services.telegram_service import telegram_service
                telegram_service.start_polling_task()

                logger.info("Step 3.0: Sovereign Agent Fleet Active")

                async def threshold_calibration_loop():
                    while True:
                        try:
                            await asyncio.sleep(3600)  # Checa a cada hora
                            if threshold_calibrator.should_calibrate():
                                logger.info("🔧 [V110.113] Running automatic threshold calibration...")
                                result = await threshold_calibrator.run_calibration()
                                if result.get("success"):
                                    logger.info(f"✅ [V110.113] Calibration complete: PF={result['profit_factor']:.2f}")
                                else:
                                    logger.warning(f"⚠️ [V110.113] Calibration skipped: {result.get('reason')}")
                        except Exception as e:
                            logger.error(f"❌ [THRESH-CAL] Error in calibration loop: {e}")
                
                asyncio.create_task(threshold_calibration_loop())

                # [V120.1] Phase Detector — periodic DB flush
                async def phase_detector_flush_loop():
                    while True:
                        try:
                            await asyncio.sleep(300)  # A cada 5 minutos
                            from services.phase_detector import phase_detector
                            await phase_detector.flush_db_buffer()
                        except Exception as e:
                            logger.debug(f"[PHASE-DETECTOR] Flush error: {e}")
                asyncio.create_task(phase_detector_flush_loop())

                # [V120.1] Phase Detector — periodic data collection (15 min)
                async def phase_detector_collect_loop():
                    while True:
                        try:
                            await asyncio.sleep(900)  # A cada 15 minutos
                            from services.phase_detector import phase_detector
                            await phase_detector.collect_periodic_data()
                        except Exception as e:
                            logger.debug(f"[PHASE-DETECTOR] Collect error: {e}")
                asyncio.create_task(phase_detector_collect_loop())
                
                # Trade Analyst decommissioned - performance tracked directly via DatabaseService
                
                # 3.1: V5.2.3: Initial Sync - Ensure Vault and Banca are aligned with history
                async def initial_sync():
                    try:
                        from services.vault_service import vault_service
                        logger.info("Step 3.1: Running initial Vault & Banca Synchronization...")
                        await vault_service.sync_vault_with_history()
                        await bankroll_manager.update_banca_status()
                        
                        # [V110.25.1] Legacy startup cleanup removed to preserve slot persistence.
                        # BankrollManager now handles safe ghost-busting with 10m grace period.
                        logger.info("Step 3.1: Initial Sync COMPLETE ✅")

                    except Exception as e:
                        logger.error(f"Step 3.1: Initial Sync ERROR: {e}")
                
                asyncio.create_task(initial_sync())
                
                # 4. [V4.0] DECENTRALIZED EXECUTION: Removed centralized loops.
                # Every SlotOperatorAgent handles its own execution and monitoring.
                logger.info(f"Step 4: [V4.0] Decentralized Execution Engine ACTIVE (Modo: {okx_rest_service.execution_mode})")

                # Sovereign Pulse Loop (WebSocket only)
                async def pulse_loop():
                    while True:
                        # [V110.175] Native Railway Heartbeat (Implemented in update_pulse_drag)
                        await asyncio.sleep(60)
                asyncio.create_task(pulse_loop())

                async def market_context_loop():
                    while True:
                        try:
                            if okx_ws_public_service:
                                # [V16.3.1] Read consolidated cached metrics from OKX WS Public to prevent duplicate REST calls.
                                pass
                                
                                pass

                                # Sync to RTDB for immediate UI update
                                if sig_gen:
                                    current_adx = getattr(okx_ws_public_service, 'btc_adx', 20.0)
                                    if not current_adx or current_adx < 0.1:
                                        current_adx = 20.0
                                    current_dominance = 58.0
                                    btc_var_15m = getattr(okx_ws_public_service, 'btc_variation_15m', 0.0)
                                    btc_var_1h = getattr(okx_ws_public_service, 'btc_variation_1h', 0.0)
                                    captain_direction = "LATERAL"
                                    oracle_ctx = {}

                                    # [V5.5.0] Calculate Global Heat Index (Average velocity of monitored symbols)
                                    try:
                                        velocities = list(okx_ws_public_service.velocity_cache.values())
                                        global_heat = sum(velocities) / len(velocities) if velocities else 0.0
                                    except:
                                        global_heat = 0.0

                                    await sovereign_service.update_pulse_drag(
                                        btc_drag_mode=getattr(sig_gen, 'btc_drag_mode', False),
                                        btc_cvd=okx_ws_public_service.get_cvd_score("BTCUSDT"),
                                        exhaustion=getattr(sig_gen, 'exhaustion_level', 0.0),
                                        btc_price=okx_ws_public_service.btc_price,
                                        btc_var_1h=btc_var_1h,
                                        btc_adx=current_adx,
                                        decorrelation_avg=getattr(okx_ws_public_service, 'decorrelation_avg', 0.0),
                                        btc_var_24h=okx_ws_public_service.btc_variation_24h,
                                        btc_dominance=current_dominance,
                                        btc_var_15m=btc_var_15m,
                                        btc_var_4h=getattr(okx_ws_public_service, 'btc_variation_4h', 0.0),
                                        btc_direction=None, # Centralized logic in SovereignService
                                        oracle_context={**oracle_ctx, "heat_index": global_heat}
                                    )

                                    # [V110.506] Harmonize Direction SSOT
                                    btc_direction_ssot = sovereign_service._pulse_cache.get("btc_direction", "LATERAL")
                                    
                                    payload = {
                                        "btc_price": okx_ws_public_service.btc_price,
                                        "btc_variation_1h": btc_var_1h,
                                        "btc_adx": current_adx,
                                        "btc_direction": btc_direction_ssot, # SSOT consistency
                                        "btc_dominance": current_dominance,
                                        "btc_var_15m": btc_var_15m,
                                        "timestamp": time.time()
                                    }
                                    # 🆕 [V110.181] BROADCAST SYSTEM STATE: Sincronização nativa WebSocket
                                    from services.websocket_service import websocket_service
                                    await websocket_service.emit_system_state(payload)

                        except Exception as e:
                            logger.error(f"Error in market_context_loop: {e}")
                        await asyncio.sleep(10) # 🆕 Optimized for V110.32.1 (from 300s)
                asyncio.create_task(market_context_loop())

                async def bankroll_loop():
                    while True:
                        try: await bankroll_manager.update_banca_status()
                        except: pass
                        await asyncio.sleep(60)
                asyncio.create_task(bankroll_loop())

                # [V238-PURE-M2] Motor #1 (Titan 2H) permanentemente desligado em favor do Motor #2 (Rayner 4H ELITE 11).
                logger.info("[V238-PURE-M2] Motor #1 (Titan 2H) DESATIVADO. Execucao 100% dedicada ao Motor #2 Rayner 4H (ELITE 11) + Laya News Sentinel.")

                # [TELEMETRY] Coletor Continuo de Alta Frequencia em Background (uPlot Ring Buffer)
                try:
                    from app.services.telemetry_service import telemetry_service
                    asyncio.create_task(telemetry_service.start_background_collector())
                    logger.info("[TELEMETRY] Coletor continuo de alta frequencia disparado.")
                except Exception as e_telem:
                    logger.warning(f"[TELEMETRY] Falha ao disparar coletor: {e_telem}")

                # [V110.999] LIVE SLOTS BROADCAST LOOP — Garante que Cockpit veja ordens do Postgres
                async def slots_broadcast_loop():
                    """Publica slots ativos via WS a cada 5s para garantir sincronismo do Cockpit."""
                    while True:
                        try:
                            from services.database_service import database_service as _ds
                            from services.websocket_service import websocket_service as _ws
                            
                            db_slots = await _ds.get_active_slots()
                            
                            # Convert SQLAlchemy Slot objects to dict lists for serialization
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
                                    "rescue_resolved": s.get("rescue_resolved")
                                })

                            # [V127] PAPER: espelha ordens do Sandbox (Scalping + Swing) no broadcast de slots
                            if settings.OKX_EXECUTION_MODE == "PAPER":
                                try:
                                    from routes.trading import _map_sandbox_trade_to_slot
                                    scalp = await _ds.get_sandbox_trades(active_only=True)
                                    swing = await _ds.get_swing_trades(active_only=True)
                                    for t in scalp:
                                        slots.append(_map_sandbox_trade_to_slot(t, "SCALPING"))
                                    for t in swing:
                                        slots.append(_map_sandbox_trade_to_slot(t, "SWING"))
                                    _ds._last_active_slots_cache = slots
                                except Exception as e:
                                    logger.warning(f"[SLOTS-MOONS-BROADCAST] Erro Sandbox PAPER: {e}")

                            # V110.999: Também recupera e publica as moonbags para a UI
                            db_moons = await _ds.get_moonbags()
                            moons = []
                            for m in db_moons:
                                if not isinstance(m, dict):
                                    m = {c.name: getattr(m, c.name) for c in m.__table__.columns}
                                moons.append({
                                    "uuid": m.get("uuid"),
                                    "symbol": m.get("symbol"),
                                    "side": m.get("side"),
                                    "qty": m.get("qty"),
                                    "entry_price": m.get("entry_price"),
                                    "current_stop": m.get("current_stop"),
                                    "pnl_percent": m.get("pnl_percent"),
                                    "promoted_at": m.get("promoted_at").isoformat() if m.get("promoted_at") and hasattr(m.get("promoted_at"), "isoformat") else (m.get("promoted_at") or 0),
                                    "updated_at": m.get("updated_at").isoformat() if m.get("updated_at") and hasattr(m.get("updated_at"), "isoformat") else (m.get("updated_at") or 0)
                                })
                            
                            db_banca = await _ds.get_banca_status()
                            if _ws.active_connections:
                                await _ws.emit_slots(slots)
                                await _ws.emit_moonbags(moons)
                                if db_banca:
                                    await _ws.emit_banca_status(db_banca)
                        except Exception as e:
                            logger.warning(f"[SLOTS-MOONS-BROADCAST] Erro: {e}")
                        await asyncio.sleep(5)
                asyncio.create_task(slots_broadcast_loop())
                logger.info("📡 [V110.999] Live Slots Broadcast Loop ATIVO.")

                # 5. [V110.510] MCP Bridge pre-initialization check
                try:
                    from services.mcp_bridge import get_asgi_app
                    _ = get_asgi_app()
                    logger.info("Step 5: MCP Bridge inicializado para Starlette mount ✅")
                except Exception as e:
                    logger.warning(f"Step 5: MCP Bridge Init Warning: {e}")

            except Exception as e:
                logger.error(f"Step 3: Agent sync error: {e}")
                
            # [V119] Isolação total do Hermes Broker para que não interfira no sistema principal
            try:
                logger.info("🛰️ [SaaS] Inicializando novos serviços OKX...")
                from services.portfolio_guardian import portfolio_guardian
                from services.okx_ws import okx_ws_service
                
                # 1. Ativa escuta do Portfolio Guardian
                portfolio_guardian.start()
                
                # 2. Conecta WebSocket privado da OKX Master
                await okx_ws_service.start()

                # 3. Inicializa o Sentinel Auditor (Caixa-Preta da 1CrypTen)
                from services.sentinel_auditor import sentinel_auditor
                await sentinel_auditor.start()
                logger.info("🛡️ [SaaS] Sentinel Auditor ONLINE e reconciliando!")
            except Exception as core_init_err:
                logger.error(f"❌ [SaaS] Falha ao iniciar serviços CORE (OKX WS / Guardian / Auditor): {core_init_err}", exc_info=True)

            # [HERMES] Broker DESABILITADO V120.4 — removido do sistema
            logger.info("⏭️ [SaaS-HERMES] Hermes Broker desabilitado (V120.4).")

            # 🧪 [V119] Sandbox Service isolado para resiliência de boot em caso de falha Protobuf/Hermes
            try:
                from services.sandbox_service import sandbox_service
                sandbox_service.start()
                logger.info("[SaaS] Sandbox Service (Scalping Lab) ONLINE!")
            except Exception as sandbox_err:
                logger.error(f"Falha ao iniciar Sandbox Service: {sandbox_err}")

            # [V238-PURE-M2] Sandbox Swing Service (M1 legado) desativado — operacao 100% M2 Rayner 4H ELITE 11.
            logger.info("[V238-PURE-M2] Sandbox Swing Service (M1) em standby permanente.")

            # [V236-LAYA-NEWS-SENTINEL] Loop leve do Escudo de Noticias Cripto & Macro (Laya System 1)
            async def _laya_news_sentinel_loop():
                await asyncio.sleep(6)
                from services.laya_news_sentinel import laya_news_sentinel
                while True:
                    try:
                        await laya_news_sentinel.scan_once(allow_neural=True)
                    except Exception as _ln_err:
                        logger.warning(f"[LAYA-NEWS] Falha no ciclo RSS/Laya: {_ln_err}")
                    await asyncio.sleep(300)

            asyncio.create_task(_laya_news_sentinel_loop())
            logger.info("[LAYA-NEWS] Escudo de Noticias System 1 (RSS + Laya Neural) agendado (ciclo 5min).")

            # [V241-SIGNALS-AUDIT] Loop isolado da Sala de Sinais (66 criptos >=50x + Simulador 15m SQLite)
            async def _signal_room_audit_loop():
                await asyncio.sleep(15)
                from services.signal_room_service import signal_room_service
                tick = 0
                while True:
                    try:
                        if tick % 3 == 0:
                            await signal_room_service.get_feed(timeframe="4H", force_refresh=True)
                        else:
                            await signal_room_service.update_simulations_live()
                    except Exception as _sr_err:
                        logger.debug(f"[SIGNALS-AUDIT] Falha no ciclo: {_sr_err}")
                    tick += 1
                    await asyncio.sleep(60)

            asyncio.create_task(_signal_room_audit_loop())
            logger.info("[SIGNALS-AUDIT] Monitor 66 Criptos >=50x + Simulador 15m agendado (preco 60s / scan 3min).")

            logger.info("✅ All background services started successfully!")
        except Exception as e:
            logger.error(f"FATAL Startup Error: {e}", exc_info=True)
            
    # Start worker
    asyncio.create_task(start_services())

    yield
    
    # 🛑 [V110.176] CLEAN SHUTDOWN PROTOCOL
    logger.info("🛑 [V110.176] 10D Sniper Intelligence Lab - SHUTTING DOWN...")
    try:
        if okx_ws_public_service:
            okx_ws_public_service.stop()
        if redis_service:
            # redis_service has an async client but connect() doesn't expose a clean close yet, 
            # let's try a best effort if it has aclose
            if hasattr(redis_service.client, "aclose"):
                await redis_service.client.aclose()
                
        # [SaaS V5.5.0] Desligamento seguro de novos serviços
        # [V119] Desligamento isolado para resiliência a falhas de importação do Hermes
        try:
            from services.okx_ws import okx_ws_service
            logger.info("🛑 [SaaS] Desligando OKX WebSocket privado...")
            await okx_ws_service.stop()
        except Exception as okx_stop_err:
            logger.debug(f"Erro ao parar OKX WS privado: {okx_stop_err}")

        # [HERMES] Broker e Dashboard DESABILITADOS V120.4
        logger.info("⏭️ [SaaS] Hermes Broker e Dashboard desabilitados.")

        try:
            from services.sandbox_service import sandbox_service
            logger.info("[SaaS] Desligando Sandbox Service...")
            sandbox_service.stop()
        except Exception as sb_stop_err:
            logger.debug(f"Erro ao parar Sandbox Service: {sb_stop_err}")

        try:
            from services.sandbox_swing_service import sandbox_swing_service
            logger.info("[SWING-LAB] Desligando SandboxSwingService...")
            await sandbox_swing_service.stop()
        except Exception as sw_stop_err:
            logger.debug(f"Erro ao parar SandboxSwingService: {sw_stop_err}")
    except Exception as shutdown_err:
        logger.error(f"Error during shutdown: {shutdown_err}")
    
    logger.info("🔚 End of Lifespan. Goodbye.")

app = FastAPI(
    title=f"1CRYPTEN SPACE {VERSION} API",
    version=VERSION,
    lifespan=lifespan
)

# Configure CORS - V15.1.5 Security Hardening
# In production, restrict this. For local dev/file open, * is risky but often used.
# Let's target the exact port 8085 as default.
ALLOWED_ORIGINS = [
    "http://localhost:8085",
    "http://127.0.0.1:8085",
    "http://localhost:5173",
    "https://1crypten.space",
    "https://www.1crypten.space",
]

# Process and append custom backend CORS origins
if settings.BACKEND_CORS_ORIGINS:
    try:
        custom_origins = [orig.strip() for orig in settings.BACKEND_CORS_ORIGINS.split(",") if orig.strip()]
        for origin in custom_origins:
            if origin not in ALLOWED_ORIGINS:
                ALLOWED_ORIGINS.append(origin)
        logger.info(f"📡 Dynamic CORS Origins loaded: {custom_origins}")
    except Exception as e:
        logger.error(f"❌ Error parsing BACKEND_CORS_ORIGINS: {e}")

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS if not settings.DEBUG else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(NoCacheMiddleware)

# [V1.0] Servir provas visuais do Agente Visão
ASSETS_DIR = os.path.join(BASE_DIR, "assets")
VISION_PROOFS_DIR = os.path.join(ASSETS_DIR, "vision_proofs")

if not os.path.exists(VISION_PROOFS_DIR):
    os.makedirs(VISION_PROOFS_DIR, exist_ok=True)
    logger.info(f"📁 Created vision_proofs directory: {VISION_PROOFS_DIR}")
else:
    logger.info(f"✅ vision_proofs directory exists: {VISION_PROOFS_DIR}")

# [V110.506] Robust Static Mounting
app.mount("/assets", StaticFiles(directory=ASSETS_DIR, html=False), name="assets")

# [V136] Lamborghini Design System Static Mounting
APP_STATIC_DIR = os.path.join(BASE_DIR, "app", "static")
if os.path.exists(APP_STATIC_DIR):
    app.mount("/static", StaticFiles(directory=APP_STATIC_DIR, html=False), name="static")

# [V144] Model Context Protocol (MCP 2.x) Native Starlette Mount
try:
    from services.mcp_bridge import get_asgi_app
    mcp_app = get_asgi_app()
    if mcp_app is not None:
        app.mount("/mcp", mcp_app)
        logger.info("🔌 [MCP] Bridge montado nativamente em /mcp")
except Exception as mcp_err:
    logger.warning(f"⚠️ [MCP] Erro ao montar MCP Bridge: {mcp_err}")

@app.get("/api/v1/mcp/tools", tags=["MCP Tools"])
async def list_mcp_tools():
    """Catálogo oficial de ferramentas do 1Crypten expostas no protocolo MCP 2.x."""
    return {
        "status": "online",
        "protocol": "MCP 2.x (Model Context Protocol)",
        "mount_point": "/mcp",
        "total_tools": 11,
        "tools": [
            {"name": "get_balance", "type": "READ", "description": "Saldo unificado Sandbox / OKX Real."},
            {"name": "get_positions", "type": "READ", "description": "Posições ativas com SL, TP e PnL."},
            {"name": "get_radar_signals", "type": "READ", "description": "Sinais de fluxo institucional OKX Rubik."},
            {"name": "evaluate_asset", "type": "READ", "description": "Avaliação dual-engine Laya + Kronos."},
            {"name": "get_system_snapshot", "type": "READ", "description": "Telemetria soberana, ADX e regime."},
            {"name": "quarantine_symbol", "type": "WRITE_RISK", "description": "Quarentena forçada anti-reincidência (2h)."},
            {"name": "get_quarantines", "type": "READ", "description": "Lista de ativos em quarentena ativa."},
            {"name": "query_rag_intelligence", "type": "READ", "description": "Busca semântica no RAG unificado."},
            {"name": "get_motor2_rayner4h_status", "type": "READ", "description": "Estado ao vivo do Motor #2 (Rayner 4H ELITE 11)."},
            {"name": "get_laya_news_sentinel", "type": "READ", "description": "Escudo de Notícias Cripto/Macro (Laya System 1)."},
            {"name": "get_signals_room_audit", "type": "READ", "description": "Auditoria da Sala de Sinais (66 criptos >=50x, 4H->15m->5m 2ºC, Ranking SQLite isolado da V241)."}
        ]
    }

if settings.SERVE_STATIC_FRONTEND:
    # [V5.0] Intel Map (Graphify)
    GRAPHIFY_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "..", "graphify-out"))
    OBSIDIAN_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "..", ".obsidian_intel"))

    if os.path.exists(GRAPHIFY_DIR):
        app.mount("/intel/map", StaticFiles(directory=GRAPHIFY_DIR, html=True), name="intel_map")

    if os.path.exists(OBSIDIAN_DIR):
        app.mount("/intel/wiki_raw", StaticFiles(directory=OBSIDIAN_DIR), name="wiki_raw")

    @app.get("/intel/wiki")
    async def intelligence_wiki():
        return FileResponse(os.path.join(FRONTEND_DIR, "intel_wiki.html"))

    @app.get("/intel/neural")
    async def intelligence_neural():
        """Serves the True Force-Directed Neural Map."""
        return FileResponse(os.path.join(FRONTEND_DIR, "neural_graph.html"))

    @app.get("/intel/map/graph.json")
    async def serve_graph_json():
        """Serves the knowledge graph JSON representing the system architecture."""
        graph_path = os.path.join(GRAPHIFY_DIR, "graph.json")
        if os.path.exists(graph_path):
            return FileResponse(graph_path, media_type="application/json")
        # Fallback: return empty graph
        from fastapi.responses import JSONResponse
        return JSONResponse({"nodes": [], "links": []})

    @app.get("/neural-chat")
    async def neural_chat():
        """Serves the Neural Chat Fusion — 60% Neural Graph + 40% Chat Hermes."""
        return FileResponse(os.path.join(FRONTEND_DIR, "neural-chat.html"))

    @app.get("/user")
    async def serve_user_dashboard():
        """Serves the premium UBI dashboard for retail subscribers."""
        return FileResponse(os.path.join(FRONTEND_DIR, "user.html"))






# =================================================================
# ROUTES & MODULARIZATION (V110.25.0)
# =================================================================
from routes import trading, system, dashboard, market, aios, chat, vault, backtest_routes, auth, sentinel, tokens, sandbox, admin
from routes.memory_routes import router as memory_router

# Include Modulated Routers
app.include_router(auth.router, prefix="/api/auth")
app.include_router(admin.router)
app.include_router(trading.router)
app.include_router(system.router)
app.include_router(dashboard.router)
app.include_router(market.router)
app.include_router(aios.router)
app.include_router(chat.router)
app.include_router(vault.router)
app.include_router(backtest_routes.router)
app.include_router(sentinel.router)
app.include_router(tokens.router)  # [V2.0] OKX Credentials per User
app.include_router(sandbox.router)
app.include_router(memory_router)

# [V136] Base Tecnológica Modular API Router
try:
    from app.api.v1.router import api_router
    app.include_router(api_router, prefix="/api/v1")
except Exception as _e_api:
    logger.error(f"Erro ao registrar api_router da Base Tecnológica: {_e_api}")

# [V144] RAG Routes
try:
    from routes.rag_routes import router as rag_router
    app.include_router(rag_router)
    logger.info("🧠 [RAG] Rotas /api/v1/hermes/rag registradas com sucesso.")
except Exception as _e_rag:
    pass

# [V151] Plutus Routes (Viver de Renda / Método ARCA)
try:
    from routes.plutus_routes import router as plutus_router
    app.include_router(plutus_router)
    logger.info("🏛️ [PLUTUS] Rotas /api/v1/plutus registradas com sucesso.")
except Exception as _e_plutus:
    logger.error(f"Erro ao registrar rotas do Plutus: {_e_plutus}")

# [SIDEWAYS-NEUTRAL] Rotas Read-Only do Motor Lateral Isolado (Shadow/Paper)
try:
    from routes.sideways_neutral_routes import router as sideways_neutral_router
    app.include_router(sideways_neutral_router)
    logger.info("[SIDEWAYS-NEUTRAL] Rota /api/v1/sideways-neutral/status registrada com sucesso.")
except Exception as _e_sn:
    logger.error(f"Erro ao registrar rotas do SidewaysNeutralEngine: {_e_sn}")

# [RAYNER-4H] Rotas Read-Only do Motor #2 (ELITE 11, 4H EMA200 + RSI10, Bola de Neve)
try:
    from routes.rayner_4h_routes import router as rayner_4h_router
    app.include_router(rayner_4h_router)
    logger.info("[RAYNER-4H] Rota /api/v1/rayner-4h/status registrada com sucesso.")
except Exception as _e_r4h:
    logger.error(f"Erro ao registrar rotas do Rayner4HSnowballEngine: {_e_r4h}")

# [V236-LAYA-NEWS] Rotas do Escudo de Noticias Cripto & Macro (Laya System 1)
try:
    from routes.laya_news_routes import router as laya_news_router
    app.include_router(laya_news_router)
    logger.info("[LAYA-NEWS] Rotas /api/v1/laya/news-sentinel registradas com sucesso.")
except Exception as _e_lnr:
    logger.error(f"Erro ao registrar rotas do LayaNewsSentinel: {_e_lnr}")

# [V237-WEALTH] Rotas da Home / Cofre Cartao OKX (Politica Equilibrada)
try:
    from routes.wealth_routes import router as wealth_router
    app.include_router(wealth_router)
    logger.info("[WEALTH] Rotas /api/v1/wealth/summary e /withdraw registradas com sucesso.")
except Exception as _e_wr:
    logger.error(f"Erro ao registrar rotas Wealth: {_e_wr}")

# [V241-SIGNALS] Sala de Sinais (V241 ELITE 11 + Radar Mola 30 Moedas 4H/1H)
try:
    from routes.signals_routes import router as signals_router
    app.include_router(signals_router)
    logger.info("[SIGNALS] Rota /api/v1/signals/feed registrada com sucesso.")
except Exception as _e_sr:
    logger.error(f"Erro ao registrar rotas Sala de Sinais: {_e_sr}")


# [V148-V172] High-Performance Universal Candles Proxy (Persistent Pool + Binance Fallback)
_candles_cache = {}
_candles_inflight = {}
_candles_http_client = None

def _get_candles_client():
    global _candles_http_client
    import httpx
    if _candles_http_client is None or _candles_http_client.is_closed:
        _candles_http_client = httpx.AsyncClient(
            timeout=3.5,
            limits=httpx.Limits(max_keepalive_connections=50, max_connections=100),
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
                "Accept": "application/json"
            }
        )
    return _candles_http_client

@app.get("/api/candles")
async def get_candles_proxy(symbol: str = "BTCUSDT", bar: str = "1m", limit: int = 250):
    cache_key = f"{symbol}_{bar}_{limit}"
    now = time.time()
    ttl = 3.0 if bar in ("1m", "1", "5m", "5") else 15.0
    if cache_key in _candles_cache:
        cached_time, cached_data = _candles_cache[cache_key]
        if now - cached_time < ttl:
            return cached_data

    # Deduplica chamadas simultâneas para o mesmo par/timeframe
    if cache_key in _candles_inflight:
        try:
            return await _candles_inflight[cache_key]
        except Exception:
            pass

    clean = symbol.replace("-SWAP", "").replace("-", "").replace(".P", "").upper()
    inst_id = f"{clean.replace('USDT', '')}-USDT-SWAP"
    
    okx_bar = "4H" if bar in ("4H", "240", "4h") else ("2H" if bar in ("2H", "120", "2h") else ("1H" if bar in ("1H", "60", "1h") else ("30m" if bar in ("30m", "30", "30M") else ("15m" if bar in ("15m", "15") else ("5m" if bar in ("5m", "5") else "1m")))))
    bin_bar = "4h" if bar in ("4H", "240", "4h") else ("2h" if bar in ("2H", "120", "2h") else ("1h" if bar in ("1H", "60", "1h") else ("30m" if bar in ("30m", "30", "30M") else ("15m" if bar in ("15m", "15") else ("5m" if bar in ("5m", "5") else "1m")))))

    client = _get_candles_client()

    async def _fetch_okx():
        url = f"https://www.okx.com/api/v5/market/candles?instId={inst_id}&bar={okx_bar}&limit={limit}"
        r = await client.get(url, timeout=3.5)
        if r.status_code == 200:
            d = r.json()
            if d.get("code") == "0" and d.get("data") and len(d["data"]) > 0:
                return d
        raise ValueError("OKX empty")

    async def _fetch_binance():
        url = f"https://fapi.binance.com/fapi/v1/klines?symbol={clean}&interval={bin_bar}&limit={limit}"
        r = await client.get(url, timeout=3.5)
        if r.status_code == 200:
            b_data = r.json()
            if isinstance(b_data, list) and len(b_data) > 0:
                mapped = [[str(k[0]), str(k[1]), str(k[2]), str(k[3]), str(k[4]), str(k[5] if len(k) > 5 else "0")] for k in reversed(b_data)]
                return {"code": "0", "data": mapped}
        raise ValueError("Binance empty")

    async def _race():
        tasks = [asyncio.create_task(_fetch_okx()), asyncio.create_task(_fetch_binance())]
        done, pending = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for t in done:
            try:
                res = t.result()
                for p in pending:
                    p.cancel()
                _candles_cache[cache_key] = (time.time(), res)
                return res
            except Exception:
                pass
        for t in pending:
            try:
                res = await t
                _candles_cache[cache_key] = (time.time(), res)
                return res
            except Exception:
                pass
        if cache_key in _candles_cache:
            return _candles_cache[cache_key][1]
        return {"code": "1", "data": []}

    inflight_task = asyncio.create_task(_race())
    _candles_inflight[cache_key] = inflight_task
    try:
        return await inflight_task
    finally:
        if _candles_inflight.get(cache_key) is inflight_task:
            _candles_inflight.pop(cache_key, None)

# =================================================================
# WEBSOCKET ENDPOINT (V110.175)
# =================================================================
from services.websocket_service import websocket_service
from fastapi import WebSocket, WebSocketDisconnect

@app.websocket("/ws/cockpit")
async def cockpit_websocket_endpoint(websocket: WebSocket):
    await websocket_service.connect(websocket)
    try:
        while True:
            # Mantém a conexão viva e aguarda mensagens
            data = await websocket.receive_text()
            
            # Se receber um ping do front, respondemos pong
            if data == "ping":
                await websocket.send_text("pong")
                continue
                
            # Processar mensagem estruturada se for JSON
            try:
                import json
                import time
                message_data = json.loads(data)
                message_type = message_data.get("type")
                message_content = message_data.get("message", "")
                
                if message_type == "chat":
                    try:
                        from services.agents.hermes_agent import hermes_agent
                        result = await hermes_agent.handle_chat_query(message_content)
                        reply = result.get("response", "🌐 Sinal neural instável... Tente novamente, Almirante.")
                    except Exception as e:
                        logger.error(f"Erro no hermes_agent do backend WebSocket: {e}")
                        try:
                            from services.agents.ai_service import ai_service
                            from routes.chat import HERMES_FALLBACK_PROMPT
                            reply = await ai_service.generate_content(
                                prompt=message_content,
                                system_instruction=HERMES_FALLBACK_PROMPT
                            )
                            reply = reply or "🌐 Sinal neural instável."
                        except Exception as e2:
                            logger.error(f"Erro no fallback do AIService no backend WebSocket: {e2}")
                            reply = "🪶 Hermes: Erro de sinal neural interno."
                    
                    response = {
                        "type": "hermes_response",
                        "message": reply,
                        "timestamp": time.time()
                    }
                    await websocket.send_text(json.dumps(response))
            except json.JSONDecodeError:
                pass
            except Exception as e:
                logger.error(f"Erro ao processar mensagem do WebSocket: {e}")
                
    except WebSocketDisconnect:
        websocket_service.disconnect(websocket)
    except Exception as e:
        logger.error(f"WebSocket Error: {e}")
        websocket_service.disconnect(websocket)

# [TELEMETRY] Endpoints de Alta Frequencia para o Observatorio uPlot com Cache RAM Atomico (< 2ms)
_telemetry_stats_cache = None
_telemetry_stats_cache_ts = 0.0
_telemetry_timeseries_cache = None
_telemetry_timeseries_cache_ts = 0.0
_telemetry_service_cached = None

def _get_telemetry_service():
    global _telemetry_service_cached
    if _telemetry_service_cached is None:
        try:
            from app.services.telemetry_service import telemetry_service
            _telemetry_service_cached = telemetry_service
        except Exception:
            pass
    return _telemetry_service_cached

@app.get("/api/telemetry/stats")
async def get_telemetry_stats():
    global _telemetry_stats_cache, _telemetry_stats_cache_ts
    now = time.time()
    if _telemetry_stats_cache is not None and (now - _telemetry_stats_cache_ts < 0.8):
        return _telemetry_stats_cache
    ts = _get_telemetry_service()
    if ts:
        _telemetry_stats_cache = ts.get_summary()
        _telemetry_stats_cache_ts = now
        return _telemetry_stats_cache
    return {}

@app.get("/api/telemetry/timeseries")
async def get_telemetry_timeseries(limit: int = 1800):
    global _telemetry_timeseries_cache, _telemetry_timeseries_cache_ts
    now = time.time()
    if _telemetry_timeseries_cache is not None and (now - _telemetry_timeseries_cache_ts < 5.0):
        return _telemetry_timeseries_cache
    ts = _get_telemetry_service()
    if ts:
        _telemetry_timeseries_cache = ts.get_timeseries_data(limit=limit)
        _telemetry_timeseries_cache_ts = now
        return _telemetry_timeseries_cache
    return {}

# Special Root Routes (Must stay in main for precedence or special handling)
if settings.SERVE_STATIC_FRONTEND:
    # ── Sala de Sinais (/signals) ──
    @app.get("/signals", response_class=HTMLResponse)
    @app.get("/signals.html", response_class=HTMLResponse)
    async def signals_page():
        path = os.path.join(FRONTEND_DIR, "signals.html")
        if not os.path.exists(path):
            path = os.path.join(APP_STATIC_DIR, "signals.html")
        with open(path, "r", encoding="utf-8") as f:
            from fastapi.responses import HTMLResponse
            return HTMLResponse(
                content=f.read(),
                headers={"Cache-Control": "no-cache, no-store, must-revalidate", "Pragma": "no-cache"},
            )

    # ── Telemetria Operacional Canônica (/telemetry) ──
    @app.get("/telemetry", response_class=HTMLResponse)
    @app.get("/telemetry.html", response_class=HTMLResponse)
    @app.get("/telemetry/{symbol}", response_class=HTMLResponse)
    async def telemetry_page(symbol: str = "AVAXUSDT"):
        path = os.path.join(FRONTEND_DIR, "telemetry.html")
        if not os.path.exists(path):
            path = os.path.join(APP_STATIC_DIR, "telemetry.html")
        if not os.path.exists(path):
            path = os.path.join(FRONTEND_DIR, "observatory.html")
        
        with open(path, "r", encoding="utf-8") as f:
            html_content = f.read()
            from fastapi.responses import HTMLResponse
            return HTMLResponse(
                content=html_content,
                headers={
                    "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0, proxy-revalidate",
                    "ETag": f"1c-tel-{time.time()}"
                }
            )

    @app.get("/observatory")
    @app.get("/observatory.html")
    @app.get("/observatory/{symbol}")
    async def redirect_observatory_to_telemetry(symbol: str = None):
        target = f"/telemetry/{symbol}" if symbol else "/telemetry"
        return RedirectResponse(url=target, status_code=301)

    @app.get("/kanban")
    async def serve_kanban_page():
        return RedirectResponse(url="/cockpit")

    @app.get("/hermes")
    @app.get("/hermes/")
    async def serve_hermes_chat():
        path = os.path.join(APP_STATIC_DIR, "hermes.html")
        if not os.path.exists(path):
            path = os.path.join(FRONTEND_DIR, "hermes-chat.html")
        with open(path, "r", encoding="utf-8") as f:
            html_content = f.read()
            return HTMLResponse(
                content=html_content,
                headers={
                    "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0, proxy-revalidate",
                    "ETag": f"1c-hermes-{time.time()}"
                }
            )

    @app.get("/login")
    async def serve_login_page():
        path = os.path.join(FRONTEND_DIR, "login.html")
        with open(path, "r", encoding="utf-8") as f:
            html_content = f.read()
            return HTMLResponse(
                content=html_content,
                headers={
                    "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0, proxy-revalidate",
                    "ETag": f"1c-login-{time.time()}"
                }
            )

    @app.get("/mobile")
    @app.get("/mobile.html")
    async def serve_mobile_page():
        path = os.path.join(APP_STATIC_DIR, "mobile_app.html")
        if not os.path.exists(path):
            path = os.path.join(FRONTEND_DIR, "mobile_app.html")
        with open(path, "r", encoding="utf-8") as f:
            html_content = f.read()
            return HTMLResponse(
                content=html_content,
                headers={
                    "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0, proxy-revalidate",
                    "ETag": f"1c-mobile-{time.time()}"
                }
            )

    @app.get("/laya")
    @app.get("/laya.html")
    async def redirect_laya_to_telemetry():
        return RedirectResponse(url="/telemetry", status_code=301)

    @app.get("/")
    @app.get("/home")
    @app.get("/home.html")
    async def serve_home_page():
        path = os.path.join(FRONTEND_DIR, "home.html")
        if not os.path.exists(path):
            path = os.path.join(APP_STATIC_DIR, "home.html")
        with open(path, "r", encoding="utf-8") as f:
            html_content = f.read()
            return HTMLResponse(
                content=html_content,
                headers={
                    "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0, proxy-revalidate",
                    "ETag": f"1c-home-{time.time()}"
                }
            )

    @app.get("/cockpit")
    @app.get("/cockpit.html")
    async def serve_cockpit_page():
        path = os.path.join(FRONTEND_DIR, "cockpit.html")
        if not os.path.exists(path):
            path = os.path.join(APP_STATIC_DIR, "cockpit.html")
        with open(path, "r", encoding="utf-8") as f:
            html_content = f.read()
            return HTMLResponse(
                content=html_content,
                headers={
                    "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0, proxy-revalidate",
                    "ETag": f"1c-cockpit-{time.time()}"
                }
            )

    @app.get("/cockpit-v2")
    @app.get("/cockpit-v2.html")
    async def redirect_cockpit_v2():
        return RedirectResponse(url="/cockpit", status_code=301)

    @app.get("/plutus")
    @app.get("/plutus.html")
    async def serve_plutus_page():
        path = os.path.join(APP_STATIC_DIR, "plutus.html")
        if not os.path.exists(path):
            path = os.path.join(FRONTEND_DIR, "plutus.html")
        with open(path, "r", encoding="utf-8") as f:
            html_content = f.read()
            return HTMLResponse(
                content=html_content,
                headers={
                    "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0, proxy-revalidate",
                    "ETag": f"1c-plutus-{time.time()}"
                }
            )

    @app.get("/sandbox")
    @app.get("/sandbox.html")
    async def serve_sandbox_page():
        return RedirectResponse(url="/cockpit")

    @app.get("/mercado")
    @app.get("/mercado.html")
    @app.get("/radar")
    async def serve_market_page():
        return RedirectResponse(url="/cockpit")

    @app.get("/memory")
    @app.get("/memory.html")
    async def serve_memory_page():
        path = os.path.join(FRONTEND_DIR, "memory_galaxy.html")
        with open(path, "r", encoding="utf-8") as f:
            html_content = f.read()
            return HTMLResponse(
                content=html_content,
                headers={
                    "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0, proxy-revalidate",
                    "ETag": f"1c-memory-{time.time()}"
                }
            )

    @app.get("/observatory.html")
    async def serve_observatory_legacy():
        """[V5.0] Sala de Observação Visual — 40 Elite Pairs"""
        path = os.path.join(FRONTEND_DIR, "observatory.html")
        with open(path, "r", encoding="utf-8") as f:
            html_content = f.read()
            return HTMLResponse(
                content=html_content,
                headers={
                    "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0, proxy-revalidate",
                    "ETag": f"1c-obs-leg-{time.time()}"
                }
            )

    @app.get("/{full_path:path}")
    async def catch_all(full_path: str, request: Request):
        # Remove query params/hash if they exist in full_path or resolve via request.url.path
        # When request has query parameters, Uvicorn might pass full_path as the path without parameters,
        # but just in case, let's clean full_path or use request.url.path
        clean_path = request.url.path.lstrip("/")
        
        # Search for physical file first (crucial for manifest.json, sw.js, etc.)
        file_path = os.path.join(FRONTEND_DIR, clean_path)
        if os.path.isfile(file_path):
            return FileResponse(file_path)
            
        # Fallback using original full_path just in case
        file_path_alt = os.path.join(FRONTEND_DIR, full_path)
        if os.path.isfile(file_path_alt):
            return FileResponse(file_path_alt)
            
        # SECURITY: Never catch-all API routes that DON'T correspond to files
        if clean_path.startswith("api/") or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        
        # SPA Fallback
        return FileResponse(os.path.join(FRONTEND_DIR, "cockpit.html"))
else:
    @app.get("/")
    async def serve_headless_root():
        return {
            "status": "online",
            "mode": "headless",
            "version": VERSION,
            "deployment_id": DEPLOYMENT_ID,
            "message": "1Crypten Space V4.0 (10D Sniper Factory) API is running in Headless Mode."
        }

    @app.get("/{full_path:path}")
    async def catch_all(full_path: str):
        # SECURITY: Never catch-all API routes that DON'T correspond to files
        raise HTTPException(status_code=404, detail="Not found (API Headless Mode)")

if __name__ == "__main__":
    target_port = settings.PORT
    target_host = settings.HOST
    logger.info(f"Server starting on http://{target_host}:{target_port}")
    uvicorn.run(app, host=target_host, port=target_port, reload=False)

logger.info("🔚 End of main.py file reached")

