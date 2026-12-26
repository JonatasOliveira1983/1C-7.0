# 1CRYPTEN_SPACE_V4.0 - V110.175 Database Service (Railway/Postgres)
import os
import logging
import asyncio
import time
import json
from datetime import datetime
from typing import List, Optional, Dict, Any
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy import Column, Integer, String, Float, DateTime, JSON, Boolean, desc, select, update, delete, text

logger = logging.getLogger("DatabaseService")

Base = declarative_base()

class BancaStatus(Base):
    __tablename__ = "banca_status"
    id = Column(Integer, primary_key=True)
    saldo_total = Column(Float, default=0.0)
    saldo_real_okx = Column(Float, default=0.0)  # [V111.3] Saldo real da OKX em REAL mode
    risco_real_percent = Column(Float, default=0.0)
    slots_disponiveis = Column(Integer, default=4)
    configured_balance = Column(Float, default=100.0)
    status = Column(String, default="IDLE")
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class Slot(Base):
    __tablename__ = "slots"
    id = Column(Integer, primary_key=True) # 1, 2, 3, 4
    symbol = Column(String, nullable=True)
    side = Column(String, nullable=True)
    qty = Column(Float, default=0.0)
    entry_price = Column(Float, default=0.0)
    entry_margin = Column(Float, default=0.0)
    current_stop = Column(Float, default=0.0)
    initial_stop = Column(Float, default=0.0)
    order_id = Column(String, nullable=True)
    target_price = Column(Float, default=0.0)
    leverage = Column(Float, default=50.0)
    slot_type = Column(String, nullable=True)
    status_risco = Column(String, default="LIVRE")
    pnl_percent = Column(Float, default=0.0)
    strategy = Column(String, nullable=True)
    strategy_label = Column(String, nullable=True)
    genesis_id = Column(String, nullable=True)
    opened_at = Column(Float, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Metadados adicionais de auditoria, concorrência e UI
    pensamento = Column(String, nullable=True)
    liq_price = Column(Float, default=0.0)
    structural_target = Column(Float, default=0.0)
    target_extended = Column(Integer, default=0)
    is_ranging_sniper = Column(Boolean, default=False)
    v42_tag = Column(String, default="STANDARD")
    move_room_pct = Column(Float, default=0.0)
    pattern = Column(String, nullable=True)
    unified_confidence = Column(Float, default=50.0)
    fleet_intel = Column(JSON, nullable=True)
    execution_audit = Column(JSON, nullable=True)
    is_reverse_sniper = Column(Boolean, default=False)
    market_regime = Column(String, nullable=True)
    rescue_activated = Column(Boolean, default=False)
    rescue_resolved = Column(Boolean, default=False)
    is_shadow_strike = Column(Boolean, default=False)
    score = Column(Float, default=0.0)
    vision_url = Column(String, nullable=True)
    sentinel_first_hit_at = Column(Float, default=0.0)

class TradeHistory(Base):
    __tablename__ = "trade_history"
    id = Column(Integer, primary_key=True)
    order_id = Column(String, index=True)
    genesis_id = Column(String, index=True)
    symbol = Column(String)
    side = Column(String)
    pnl = Column(Float)
    pnl_percent = Column(Float)
    entry_price = Column(Float)
    exit_price = Column(Float)
    strategy = Column(String)
    close_reason = Column(String)
    timestamp = Column(DateTime, default=datetime.utcnow)
    data = Column(JSON) # Metadados completos (Librarian, Oracle, etc)
    vision_url = Column(String, nullable=True)

class Moonbag(Base):
    __tablename__ = "moonbags"
    uuid = Column(String, primary_key=True)
    symbol = Column(String)
    side = Column(String)
    qty = Column(Float)
    entry_price = Column(Float)
    entry_margin = Column(Float, default=0.0)
    current_stop = Column(Float)
    initial_stop = Column(Float, default=0.0)
    target_price = Column(Float, default=0.0)
    leverage = Column(Float, default=50.0)
    order_id = Column(String, nullable=True)
    genesis_id = Column(String, nullable=True)
    slot_type = Column(String, nullable=True)
    strategy = Column(String, nullable=True)
    strategy_label = Column(String, nullable=True)
    opened_at = Column(Float, nullable=True)
    contract_meta = Column(JSON, nullable=True)
    flash_last_action = Column(String, nullable=True)
    flash_last_stop_roi = Column(Float, nullable=True)
    pnl_percent = Column(Float)
    sentinel_first_hit_at = Column(Float, default=0.0)
    promoted_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class SandboxTrade(Base):
    __tablename__ = "sandbox_trades"
    id = Column(String, primary_key=True)
    symbol = Column(String, nullable=False)
    strategy = Column(String, nullable=True)
    direction = Column(String, nullable=False)
    entry_price = Column(Float, nullable=False)
    current_price = Column(Float, nullable=False)
    stop_loss = Column(Float, nullable=True)
    target = Column(Float, nullable=True)
    max_roi = Column(Float, default=0.0)
    current_roi = Column(Float, default=0.0)
    pnl_pct = Column(Float, default=0.0)
    status = Column(String, default="ACTIVE")
    opened_at = Column(Float, nullable=False)
    closed_at = Column(Float, nullable=True)
    flash_state = Column(JSON, nullable=True)
    contract_meta = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    # [V121] Phase Detector — Explosion Score + sinais que motivaram a entrada
    explosion_score = Column(Float, default=0.0)
    explosion_signals = Column(JSON, nullable=True)

class SandboxSwingTrade(Base):
    """
    [Swing Lab V2.0] Motor primário de detecção e tracking de trades Swing.

    V2.0: O SandboxSwingService é o motor primário — detecta setups M30 de forma autônoma
    e abre posições VIRTUAIS. Quando SWING_MIRROR_MODE=ON, espelha na conta real OKX.

    Separado do SandboxTrade (Scalping Lab) para refinamento independente das inteligências.
    Cross-Block: o mesmo ativo não pode estar ativo nesta tabela E em sandbox_trades.

    Estratégias suportadas:
      - ALPHA SHIELD (DVAP, MOLA, FAS, LRT)
      - VELOCITY FLOW (TREND, ABCD, 1-2-3)
      - DECOR SHADOW (DECOR, DECOR_HUNTER)
    """
    __tablename__ = "sandbox_swing_trades"
    id              = Column(String, primary_key=True)         # Ex: "swing_BTCUSDT_1720000000"
    symbol          = Column(String, nullable=False)
    strategy        = Column(String, nullable=True, default=None)  # ALPHA SHIELD | VELOCITY FLOW | DECOR SHADOW
    direction       = Column(String, nullable=False)           # "LONG" | "SHORT"
    entry_price     = Column(Float, nullable=False)
    current_price   = Column(Float, nullable=False)
    stop_loss       = Column(Float, nullable=True)
    target          = Column(Float, nullable=True)
    max_roi         = Column(Float, default=0.0)
    current_roi     = Column(Float, default=0.0)
    pnl_pct         = Column(Float, default=0.0)
    status          = Column(String, default="ACTIVE")         # ACTIVE | CLOSED_SL | CLOSED_TRAILING | EMANCIPATED
    opened_at       = Column(Float, nullable=False)
    closed_at       = Column(Float, nullable=True)
    flash_state     = Column(JSON, nullable=True)              # {phase, active_level, stop_roi, history}
    contract_meta   = Column(JSON, nullable=True)
    created_at      = Column(DateTime, default=datetime.utcnow)
    # Campos de análise técnica
    blitz_score     = Column(Float, default=0.0)               # Score do sinal (0-100)
    fib_zone        = Column(String, nullable=True)            # Ex: "0.618-0.786" (Fibonacci Golden Zone)
    sma_cross       = Column(String, nullable=True)            # "UP" | "DOWN" | "NONE"
    cvd_value       = Column(Float, default=0.0)               # Cumulative Volume Delta
    volume_ratio    = Column(Float, default=0.0)               # Volume relativo (1.5 = 1.5x média)
    pa_pattern      = Column(String, nullable=True)            # Ex: "Wick Reclaim Bullish M30"
    reasons         = Column(JSON, nullable=True)              # Lista de strings do raciocínio
    blitz_unit      = Column(Integer, default=0)               # 0=inicial, 1=+100% ROI, 2=+200%, 3=+300%
    # [V125] Campos do Motor Primário
    mirror_order_id = Column(String, nullable=True)            # ID da ordem real se SWING_MIRROR_MODE=ON
    swing_tf        = Column(String, nullable=True, default="M30")  # Timeframe do setup detectado
    explosion_score = Column(Float, default=0.0)
    explosion_signals = Column(JSON, nullable=True)
    # [V127] Stop inicial configurável
    stop_method     = Column(String, nullable=True)            # "CONFIG" | "LEGADO"
    stop_roi_target = Column(Float, nullable=True)             # ROI-alvo do stop inicial (%)


class RadarPulse(Base):
    __tablename__ = "radar_pulse"
    id = Column(Integer, primary_key=True)
    data = Column(JSON)

class VaultCycle(Base):
    __tablename__ = "vault_cycles"
    id = Column(Integer, primary_key=True)
    data = Column(JSON)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

class PhaseDetectorHistory(Base):
    """
    [V120] Histórico do Phase Detector para persistência entre reinicializações.
    Armazena snapshots de OI, CVD, BB Width, Volume e Range por símbolo.
    """
    __tablename__ = "phase_detector_history"
    id = Column(Integer, primary_key=True)
    symbol = Column(String, nullable=False, index=True)
    data_type = Column(String, nullable=False, index=True)  # OI, CVD, BB_WIDTH, VOLUME, RANGE
    value = Column(JSON, nullable=False)  # Dado serializado (dict ou float)
    timestamp = Column(Float, nullable=False, index=True)  # Unix timestamp


# [V126] Hermes Chat — Persistência de sessões e mensagens
class ChatSession(Base):
    __tablename__ = "chat_sessions"
    id = Column(String, primary_key=True)  # UUID
    title = Column(String, default="Nova conversa")
    user_id = Column(String, default="jonatas")
    model = Column(String, default="deepseek-chat")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    message_count = Column(Integer, default=0)

class ChatMessage(Base):
    __tablename__ = "chat_messages"
    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String, index=True, nullable=False)
    role = Column(String, nullable=False)  # "user" | "assistant" | "system"
    content = Column(String, nullable=False)
    context = Column(JSON, nullable=True)  # dimensões, compliance, etc
    created_at = Column(DateTime, default=datetime.utcnow)


LEGACY_VAULT_CYCLE_FIELDS = (
    "sniper_wins",
    "cycle_number",
    "cycle_profit",
    "cycle_losses",
    "started_at",
    "in_admiral_rest",
    "rest_until",
    "vault_total",
    "cautious_mode",
    "min_score_threshold",
    "total_trades_cycle",
    "cycle_gains_count",
    "cycle_losses_count",
    "accumulated_vault",
    "sniper_mode_active",
    "used_symbols_in_cycle",
    "cycle_start_bankroll",
    "next_entry_value",
    "mega_cycle_wins",
    "mega_cycle_total",
    "mega_cycle_number",
    "mega_cycle_profit",
    "order_ids_processed",
)

LEGACY_VAULT_JSON_FIELDS = {"used_symbols_in_cycle", "order_ids_processed"}

class DatabaseService:
    def __init__(self):
        # Em Railway, DATABASE_URL é provido automaticamente (postgres://...)
        # Precisamos converter para postgresql+asyncpg://...
        db_url = os.getenv("DATABASE_URL")
        # V110.176: Ignorar placeholders inválidos do Windows que quebram o SQLAlchemy
        if db_url and ("<sua_url_do_postgres>" in db_url or ("postgres://" not in db_url and "postgresql://" not in db_url)):
            logger.warning(f"DATABASE_URL contains invalid placeholder or scheme '{db_url}'. Ignoring to force local fallback.")
            db_url = None

        if db_url:
            if db_url.startswith("postgres://"):
                db_url = db_url.replace("postgres://", "postgresql+asyncpg://", 1)
            elif db_url.startswith("postgresql://"):
                db_url = db_url.replace("postgresql://", "postgresql+asyncpg://", 1)
        
        # Fallback local para desenvolvimento
        if not db_url:
            backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            sqlite_path = os.path.join(backend_dir, "local_sniper.db").replace("\\", "/")
            db_url = f"sqlite+aiosqlite:///{sqlite_path}"
            logger.warning(f"DATABASE_URL not found or invalid. Using absolute local SQLite: {db_url}")

        # Pool para PostgreSQL com pre-ping + recycle para evitar dead connections
        # Railway Postgres Hobby permite ~15 conexões simultâneas.
        # pool_size=5 + max_overflow=3 = max 8 conexões, bem abaixo do limite.
        # pool_timeout=10 para falhar rápido se o pool estiver cheio.
        pool_kwargs = {}
        if "postgresql" in db_url:
            pool_kwargs = {
                "pool_size": 5,
                "max_overflow": 3,
                "pool_pre_ping": True,
                "pool_recycle": 60,
                "pool_timeout": 10,
            }
        elif "sqlite" in db_url:
            pool_kwargs = {
                "connect_args": {"timeout": 30.0}
            }
        self.engine = create_async_engine(db_url, echo=False, **pool_kwargs)
        if "sqlite" in db_url:
            from sqlalchemy import event
            @event.listens_for(self.engine.sync_engine, "connect")
            def set_sqlite_pragma(dbapi_connection, connection_record):
                try:
                    cursor = dbapi_connection.cursor()
                    cursor.execute("PRAGMA journal_mode=WAL")
                    cursor.execute("PRAGMA synchronous=NORMAL")
                    cursor.execute("PRAGMA busy_timeout=30000")
                    cursor.close()
                except Exception:
                    pass
        self.AsyncSessionLocal = sessionmaker(
            self.engine, class_=AsyncSession, expire_on_commit=False
        )
        self.is_active = False
        self._active_trades_cache = None
        self._active_trades_ts = 0.0
        
        # [V126-LOCK-IN] Controle em memória para o Protocolo de Defesa de Lucros
        self.lock_in_active = False
        from config import settings
        _base_init = float(getattr(settings, 'OKX_SIMULATED_BALANCE', 100000.0))
        self.lock_in_floor_balance = _base_init
        self.lock_in_trigger_balance = _base_init * 1.10
        self.current_consolidated_balance = _base_init

        # [V128-EQUITY-DEFENSE] Defesa progressiva de patrimônio
        self.equity_peak = _base_init
        self.equity_defense_level = 0  # 0=OFF, 1=LEVE, 2=MODERADO, 3=FORTE, 4=CRITICO
        self.equity_floor = round(_base_init * 0.85, 2)
        self.equity_defense_stop_pct = 5.0

    async def initialize(self):
        """Inicializa as tabelas no banco de dados."""
        try:
            async with self.engine.begin() as conn:
                if "sqlite" in self.engine.url.drivername:
                    await conn.execute(text("PRAGMA journal_mode=WAL;"))
                    await conn.execute(text("PRAGMA busy_timeout=30000;"))
                await conn.run_sync(Base.metadata.create_all)
                
                # Executar migrações auto-healing
                if "postgresql" in self.engine.url.drivername or "sqlite" in self.engine.url.drivername:
                    logger.info("🔧 Rodando migrações auto-healing...")
                    # Definir colunas necessárias com tipos Postgres correspondentes
                    migrations = [
                        ("slots", "entry_margin", "DOUBLE PRECISION"),
                        ("slots", "initial_stop", "DOUBLE PRECISION"),
                        ("slots", "order_id", "TEXT"),
                        ("slots", "target_price", "DOUBLE PRECISION"),
                        ("slots", "leverage", "DOUBLE PRECISION"),
                        ("slots", "slot_type", "TEXT"),
                        ("slots", "strategy", "TEXT"),
                        ("slots", "strategy_label", "TEXT"),
                        ("slots", "genesis_id", "TEXT"),
                        ("slots", "pensamento", "TEXT"),
                        ("slots", "liq_price", "DOUBLE PRECISION"),
                        ("slots", "structural_target", "DOUBLE PRECISION"),
                        ("slots", "target_extended", "INTEGER"),
                        ("slots", "is_ranging_sniper", "BOOLEAN"),
                        ("slots", "v42_tag", "TEXT"),
                        ("slots", "move_room_pct", "DOUBLE PRECISION"),
                        ("slots", "pattern", "TEXT"),
                        ("slots", "unified_confidence", "DOUBLE PRECISION"),
                        ("slots", "fleet_intel", "JSONB"),
                        ("slots", "execution_audit", "JSONB"),
                        ("slots", "is_reverse_sniper", "BOOLEAN"),
                        ("slots", "market_regime", "TEXT"),
                        ("slots", "rescue_activated", "BOOLEAN"),
                        ("slots", "rescue_resolved", "BOOLEAN"),
                        ("slots", "is_shadow_strike", "BOOLEAN"),
                        ("slots", "score", "DOUBLE PRECISION"),
                        ("slots", "t1", "DOUBLE PRECISION"),
                        ("slots", "t2", "DOUBLE PRECISION"),
                        ("slots", "t3", "DOUBLE PRECISION"),
                        ("slots", "t4", "DOUBLE PRECISION"),
                        ("slots", "t5", "DOUBLE PRECISION"),
                        ("slots", "vision_url", "TEXT"),
                        ("trade_history", "vision_url", "TEXT"),
                        ("moonbags", "leverage", "DOUBLE PRECISION"),
                        ("moonbags", "order_id", "TEXT"),
                        ("moonbags", "genesis_id", "TEXT"),
                        ("moonbags", "entry_margin", "DOUBLE PRECISION"),
                        ("moonbags", "initial_stop", "DOUBLE PRECISION"),
                        ("moonbags", "target_price", "DOUBLE PRECISION"),
                        ("moonbags", "slot_type", "TEXT"),
                        ("moonbags", "strategy", "TEXT"),
                        ("moonbags", "strategy_label", "TEXT"),
                        ("moonbags", "opened_at", "DOUBLE PRECISION"),
                        ("moonbags", "contract_meta", "JSONB"),
                        ("moonbags", "flash_last_action", "TEXT"),
                        ("moonbags", "flash_last_stop_roi", "DOUBLE PRECISION"),
                        ("banca_status", "configured_balance", "DOUBLE PRECISION"),
                        ("banca_status", "saldo_real_okx", "DOUBLE PRECISION"),
                        ("slots", "sentinel_first_hit_at", "DOUBLE PRECISION"),
                        ("moonbags", "sentinel_first_hit_at", "DOUBLE PRECISION"),
                        ("vault_cycles", "data", "JSONB"),
                        ("vault_cycles", "updated_at", "TIMESTAMP"),
                        # [V121] Phase Detector — explosion score + signals no sandbox
                        ("sandbox_trades", "explosion_score", "DOUBLE PRECISION"),
                        ("sandbox_trades", "explosion_signals", "JSONB"),
                        # [Swing Lab] Colunas extras do BlitzSniperAgent
                        ("sandbox_swing_trades", "blitz_score", "DOUBLE PRECISION"),
                        ("sandbox_swing_trades", "fib_zone", "TEXT"),
                        ("sandbox_swing_trades", "sma_cross", "TEXT"),
                        ("sandbox_swing_trades", "cvd_value", "DOUBLE PRECISION"),
                        ("sandbox_swing_trades", "volume_ratio", "DOUBLE PRECISION"),
                        ("sandbox_swing_trades", "pa_pattern", "TEXT"),
                        ("sandbox_swing_trades", "reasons", "JSONB"),
                        ("sandbox_swing_trades", "blitz_unit", "INTEGER"),
                        ("sandbox_swing_trades", "mirror_order_id", "TEXT"),
                        ("sandbox_swing_trades", "swing_tf", "TEXT"),
                        ("sandbox_swing_trades", "explosion_score", "DOUBLE PRECISION"),
                        ("sandbox_swing_trades", "explosion_signals", "JSONB"),
                        ("sandbox_swing_trades", "stop_method", "TEXT"),
                        ("sandbox_swing_trades", "stop_roi_target", "DOUBLE PRECISION")
                    ]


                    for table, col, col_type in migrations:
                        try:
                            # SQLite doesn't support 'IF NOT EXISTS' in ALTER TABLE ADD COLUMN
                            if "sqlite" in self.engine.url.drivername:
                                # SQLite alternative: try to add directly, catch exception if it already exists
                                try:
                                    # Translate JSONB to TEXT for SQLite
                                    sqlite_type = "TEXT" if col_type == "JSONB" else col_type
                                    await conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} {sqlite_type};"))
                                    logger.info(f"✅ Coluna '{col}' adicionada na tabela '{table}' (SQLite).")
                                except Exception as sqlite_err:
                                    if "duplicate column name" in str(sqlite_err).lower() or "already exists" in str(sqlite_err).lower():
                                        pass
                                    else:
                                        raise sqlite_err
                            else:
                                await conn.execute(text(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {col} {col_type};"))
                                logger.info(f"✅ Coluna '{col}' verificada/adicionada na tabela '{table}'.")
                        except Exception as migration_error:
                            logger.warning(f"Erro ao adicionar coluna {col} na tabela {table}: {migration_error}")

                    try:
                        await self._heal_vault_cycle_storage(conn)
                    except Exception as vault_heal_err:
                        logger.warning(f"Erro ao reconciliar vault_cycles: {vault_heal_err}")
            
            self.is_active = True
            logger.info("✅ Database Service initialized successfully (Postgres/Railway).")

            # [V231-HIGH-WATERMARK-CUSHION] Carrega pico histórico real e arma Piso Soberano de lucro apenas após +10% de colchão ($110k)
            try:
                from config import settings
                _base = float(getattr(settings, 'OKX_SIMULATED_BALANCE', 100000.0))
                hist_peak = await self.get_historical_equity_peak()
                self.equity_peak = max(self.equity_peak, hist_peak)
                peak_profit = max(0.0, self.equity_peak - _base)
                min_cushion = _base * 0.10
                if peak_profit >= min_cushion:
                    self.equity_floor = _base + (peak_profit * 0.80)
                else:
                    self.equity_floor = _base * 0.85
                logger.info(f"🛡️ [V231-HIGH-WATERMARK] Pico Histórico recuperado: ${self.equity_peak:,.2f} | Piso Soberano: ${self.equity_floor:,.2f}")
            except Exception as _e_peak:
                logger.warning(f"Erro ao recuperar pico histórico em initialize(): {_e_peak}")
        except Exception as e:
            logger.error(f"❌ Failed to initialize Database: {e}")

    async def get_session(self):
        return self.AsyncSessionLocal()

    async def _list_table_columns(self, executor, table_name: str) -> set[str]:
        try:
            if "sqlite" in self.engine.url.drivername:
                result = await executor.execute(text(f"PRAGMA table_info({table_name})"))
                return {row[1] for row in result.fetchall()}

            result = await executor.execute(text("""
                SELECT column_name
                FROM information_schema.columns
                WHERE table_schema = current_schema()
                  AND table_name = :table_name
            """), {"table_name": table_name})
            return {row[0] for row in result.fetchall()}
        except Exception as e:
            logger.warning(f"Failed to inspect columns for {table_name}: {e}")
            return set()

    def _normalize_legacy_vault_value(self, field: str, value: Any) -> Any:
        if value is None:
            return None
        if field in LEGACY_VAULT_JSON_FIELDS and isinstance(value, str):
            try:
                return json.loads(value)
            except Exception:
                return []
        if isinstance(value, datetime):
            return value.isoformat()
        return value

    def _vault_cycle_payload_to_json(self, data: Dict[str, Any]) -> str:
        return json.dumps(data, ensure_ascii=False, default=lambda obj: obj.isoformat() if hasattr(obj, "isoformat") else str(obj))

    async def _upsert_vault_cycle_json(self, executor, data: Dict[str, Any]):
        payload = self._vault_cycle_payload_to_json(data)
        if "sqlite" in self.engine.url.drivername:
            stmt = text("""
                INSERT INTO vault_cycles (id, data, updated_at)
                VALUES (1, :payload, CURRENT_TIMESTAMP)
                ON CONFLICT(id) DO UPDATE
                SET data = excluded.data,
                    updated_at = CURRENT_TIMESTAMP
            """)
        else:
            stmt = text("""
                INSERT INTO vault_cycles (id, data, updated_at)
                VALUES (1, CAST(:payload AS JSONB), CURRENT_TIMESTAMP)
                ON CONFLICT (id) DO UPDATE
                SET data = EXCLUDED.data,
                    updated_at = CURRENT_TIMESTAMP
            """)
        await executor.execute(stmt, {"payload": payload})

    async def _load_legacy_vault_cycle(self, executor) -> Optional[Dict[str, Any]]:
        columns = await self._list_table_columns(executor, "vault_cycles")
        legacy_fields = [field for field in LEGACY_VAULT_CYCLE_FIELDS if field in columns]
        if not legacy_fields:
            return None

        query = text(f"SELECT {', '.join(['id'] + legacy_fields)} FROM vault_cycles WHERE id = 1")
        result = await executor.execute(query)
        row = result.mappings().first()
        if not row:
            return None

        payload = {}
        for field in legacy_fields:
            value = self._normalize_legacy_vault_value(field, row.get(field))
            if value is not None:
                payload[field] = value

        return payload or None

    async def _heal_vault_cycle_storage(self, executor):
        columns = await self._list_table_columns(executor, "vault_cycles")
        if "data" not in columns:
            return

        try:
            result = await executor.execute(text("SELECT data FROM vault_cycles WHERE id = 1"))
            row = result.mappings().first()
            if row and row.get("data"):
                return
        except Exception:
            pass

        legacy_payload = await self._load_legacy_vault_cycle(executor)
        if legacy_payload:
            await self._upsert_vault_cycle_json(executor, legacy_payload)
            logger.info("✅ vault_cycles legado reconciliado para o campo JSON data.")

    # --- BANCA STATUS ---
    async def update_banca_status(self, data: dict):
        async with self.AsyncSessionLocal() as session:
            try:
                data.pop("id", None)  # Remove id do dict para evitar conflito
                # Sempre ID 1 para banca única
                obj = await session.get(BancaStatus, 1)
                if not obj:
                    obj = BancaStatus(id=1, **data)
                    session.add(obj)
                else:
                    for key, value in data.items():
                        setattr(obj, key, value)
                await session.commit()
            except Exception as e:
                logger.error(f"Error updating banca status: {e}")

    async def get_banca_status(self):
        async with self.AsyncSessionLocal() as session:
            obj = await session.get(BancaStatus, 1)
            if obj:
                res = {c.name: getattr(obj, c.name) for c in obj.__table__.columns}
                # [V127] Em PAPER o saldo_total/configured_balance é definido pelo bankroll/update_banca_status
                # (espelho da Banca do Sandbox). Não forçar valores fixos aqui.
                return res
            return {"saldo_total": 0, "risco_real_percent": 0, "slots_disponiveis": 4, "status": "UNKNOWN"}

    # --- SLOTS ---
    async def update_slot(self, slot_id: int, data: dict):
        async with self.AsyncSessionLocal() as session:
            try:
                # V110.176: Clean and convert date fields passed as floats/ints to datetime objects
                clean_data = data.copy()
                for key in ["updated_at"]:
                    if key in clean_data:
                        val = clean_data[key]
                        if isinstance(val, (int, float)):
                            if val > 0:
                                clean_data[key] = datetime.utcfromtimestamp(val)
                            else:
                                clean_data[key] = None

                obj = await session.get(Slot, slot_id)
                if not obj:
                    valid_keys = {c.name for c in Slot.__table__.columns}
                    filtered_data = {k: v for k, v in clean_data.items() if k in valid_keys}
                    obj = Slot(id=slot_id, **filtered_data)
                    session.add(obj)
                else:
                    for key, value in clean_data.items():
                        if hasattr(obj, key):
                            setattr(obj, key, value)
                await session.commit()
                
                # V110.175: Emitir update via WebSocket/Redis se disponível
                from .redis_service import redis_service
                await redis_service.publish_update("live_slots", {"slot_id": slot_id, "data": data})
                
            except Exception as e:
                logger.error(f"Error updating slot {slot_id}: {e}")

    async def get_active_slots(self):
        async with self.AsyncSessionLocal() as session:
            result = await session.execute(select(Slot).order_by(Slot.id))
            slots = result.scalars().all()
            rows = [{c.name: getattr(s, c.name) for c in s.__table__.columns} for s in slots]
            return await self._attach_order_projections(rows, phase_hint="SLOT")

    async def clear_all_slots(self):
        """Limpa todos os slots da frota ativa."""
        async with self.AsyncSessionLocal() as session:
            try:
                await session.execute(delete(Slot))
                await session.commit()
                return True
            except Exception as e:
                logger.error(f"Error clearing slots: {e}")
                return False

    async def get_slot(self, slot_id: int):
        async with self.AsyncSessionLocal() as session:
            obj = await session.get(Slot, slot_id)
            if obj:
                return {c.name: getattr(obj, c.name) for c in obj.__table__.columns}
            return None

    async def promote_to_moonbag(self, slot_id: int, emancipation_stop: float = None):
        """[V110.175] EMANCIPAÇÃO: Move slot ativo para tabela Moonbag."""
        slot = await self.get_slot(slot_id)
        if not slot or not slot.get("symbol"):
            return False
            
        # V110.704: UUID determinístico baseado no símbolo e timestamp de abertura para evitar duplicidades
        open_ts = int(slot.get("opened_at") or time.time())
        moon_uuid = f"{slot['symbol'].replace('.P','')}_{open_ts}"
        
        async with self.AsyncSessionLocal() as session:
            try:
                # [V110.704] Impedir duplicação atômica no Postgres
                existing = await session.get(Moonbag, moon_uuid)
                if existing:
                    logger.warning(f"🛡️ [V110.704] Moonbag {slot['symbol']} com UUID {moon_uuid} já existe no Postgres. Pulando inserção.")
                else:
                    current_stop = float(slot.get("current_stop", 0))
                    if emancipation_stop and float(emancipation_stop) > 0:
                        current_stop = float(emancipation_stop)
                    fleet_intel = slot.get("fleet_intel") or {}
                    contract_meta = (
                        fleet_intel.get("contract_info")
                        or fleet_intel.get("contract")
                        or None
                    )

                    moon = Moonbag(
                        uuid=moon_uuid,
                        symbol=slot["symbol"],
                        side=slot.get("side", "BUY"),
                        qty=float(slot.get("qty", 0)),
                        entry_price=float(slot.get("entry_price", 0)),
                        entry_margin=float(slot.get("entry_margin", 0)),
                        current_stop=current_stop,
                        initial_stop=float(slot.get("initial_stop", 0)),
                        target_price=float(slot.get("target_price", 0)),
                        leverage=float(slot.get("leverage") or 50.0),
                        order_id=slot.get("order_id"),
                        genesis_id=slot.get("genesis_id"),
                        slot_type=slot.get("slot_type"),
                        strategy=slot.get("strategy"),
                        strategy_label=slot.get("strategy_label"),
                        opened_at=slot.get("opened_at"),
                        contract_meta=contract_meta,
                        pnl_percent=float(slot.get("pnl_percent", 0)),
                        flash_last_action="EMANCIPACAO",
                        flash_last_stop_roi=110.0,
                    )
                    session.add(moon)
                    await session.commit()
                    logger.info(f"🚀 Moonbag criada para {slot['symbol']} no Postgres (UUID: {moon_uuid})")
                
                # [V110.183] Libera o slot no Postgres após emancipação
                reset_data = {
                    "symbol": None,
                    "side": None,
                    "qty": 0,
                    "entry_margin": 0,
                    "opened_at": None,
                    "order_id": None,
                    "genesis_id": None,
                    "fleet_intel": {},
                    "execution_audit": None,
                    "entry_price": 0,
                    "initial_stop": 0,
                    "current_stop": 0,
                    "target_price": 0,
                    "structural_target": 0,
                    "target_extended": 0,
                    "status_risco": "LIVRE",
                    "pnl_percent": 0,
                    "slot_type": None,
                    "strategy": None,
                    "strategy_label": None,
                    "pattern": None,
                    "unified_confidence": 50,
                    "is_reverse_sniper": False,
                    "market_regime": None,
                    "is_shadow_strike": False,
                    "move_room_pct": 0,
                    "score": 0,
                    "vision_url": None,
                    "pensamento": f"🔄 Emancipado: {slot['symbol']}",
                    "rescue_activated": False,
                    "rescue_resolved": False,
                }
                await self.update_slot(slot_id, reset_data)
                return True
            except Exception as e:
                logger.error(f"Erro ao promover {slot.get('symbol')} para moonbag: {e}")
                return False

    async def get_moonbags(self):
        async with self.AsyncSessionLocal() as session:
            result = await session.execute(select(Moonbag).order_by(desc(Moonbag.promoted_at)))
            moons = result.scalars().all()
            rows = [{c.name: getattr(m, c.name) for c in m.__table__.columns} for m in moons]
            return await self._attach_order_projections(rows, phase_hint="MOONBAG")

    async def get_moonbag(self, moon_uuid: str):
        async with self.AsyncSessionLocal() as session:
            moon = await session.get(Moonbag, moon_uuid)
            if not moon:
                return None
            row = {c.name: getattr(moon, c.name) for c in moon.__table__.columns}
            enriched = await self._attach_order_projections([row], phase_hint="MOONBAG")
            return enriched[0] if enriched else row

    async def _attach_order_projections(self, orders: List[Dict[str, Any]], phase_hint: str):
        """Attach backend-official ROI/stop projection for UI rendering."""
        try:
            from services.okx_ws_public import okx_ws_public_service
            from services.order_projection_service import order_projection_service
        except Exception:
            return orders

        enriched = []
        for order in orders:
            symbol = order.get("symbol")
            entry_price = float(order.get("entry_price") or 0)
            if not symbol or entry_price <= 0:
                enriched.append(order)
                continue

            current_price = 0.0
            try:
                current_price = float(okx_ws_public_service.get_current_price(symbol) or 0)
            except Exception:
                current_price = 0.0

            order["projection"] = await order_projection_service.build_projection(
                order,
                current_price=current_price,
                phase_hint=phase_hint,
                fetch_contract=False,
            )
            enriched.append(order)
        return enriched

    async def update_moonbag(self, moon_uuid: str, data: dict):
        """[V110.999] Atualiza os dados de uma Moonbag no Postgres."""
        async with self.AsyncSessionLocal() as session:
            try:
                moon = await session.get(Moonbag, moon_uuid)
                if moon:
                    valid_keys = {c.name for c in Moonbag.__table__.columns}
                    for key, value in data.items():
                        if key not in valid_keys:
                            continue
                        if key in {
                            "qty", "entry_price", "entry_margin", "current_stop",
                            "initial_stop", "target_price", "leverage",
                            "pnl_percent", "opened_at", "sentinel_first_hit_at",
                            "flash_last_stop_roi",
                        } and value is not None:
                            value = float(value)
                        setattr(moon, key, value)
                    moon.updated_at = datetime.utcnow()
                    await session.commit()
                    logger.info(f"🌔 Moonbag {moon_uuid} atualizada no Postgres.")
                    return True
                else:
                    logger.warning(f"⚠️ Moonbag {moon_uuid} não encontrada para atualização no Postgres.")
                    return False
            except Exception as e:
                logger.error(f"Erro ao atualizar Moonbag no Postgres: {e}")
                return False

    async def remove_moonbag(self, moon_uuid: str):
        """[V110.999] Remove uma Moonbag do Postgres."""
        async with self.AsyncSessionLocal() as session:
            try:
                moon = await session.get(Moonbag, moon_uuid)
                if moon:
                    await session.delete(moon)
                    await session.commit()
                    logger.info(f"🌔 Moonbag {moon_uuid} deletada do Postgres.")
                    return True
                return False
            except Exception as e:
                logger.error(f"Erro ao deletar Moonbag do Postgres: {e}")
                return False

    async def save_vault_cycle(self, data: dict):
        """[V111.3] Salva o estado do ciclo do vault no Postgres."""
        try:
            async with self.AsyncSessionLocal() as session:
                await self._upsert_vault_cycle_json(session, data)
                await session.commit()
                logger.info("✅ Vault cycle saved in Postgres.")
                return True
        except Exception as e:
            logger.error(f"Error saving vault cycle: {e}")
            return False

    async def get_vault_cycle(self):
        """[V111.3] Recupera o estado do ciclo do vault do Postgres."""
        try:
            async with self.AsyncSessionLocal() as session:
                columns = await self._list_table_columns(session, "vault_cycles")
                if "data" in columns:
                    try:
                        result = await session.execute(text("SELECT data FROM vault_cycles WHERE id = 1"))
                        row = result.mappings().first()
                        if row and row.get("data"):
                            return row["data"]
                    except Exception as json_err:
                        logger.warning(f"Vault cycle JSON read failed, trying legacy fallback: {json_err}")

                legacy_payload = await self._load_legacy_vault_cycle(session)
                if legacy_payload:
                    if "data" in columns:
                        await self._upsert_vault_cycle_json(session, legacy_payload)
                        await session.commit()
                    return legacy_payload
        except Exception as e:
            logger.error(f"Error getting vault cycle: {e}")
        return None

    async def reset_system_data(self):
        """Purga total: limpa slots, moonbags, trade_history, sandbox_trades, sandbox_swing_trades, banca=$10000."""
        try:
            from config import settings
            target_balance = float(getattr(settings, "OKX_SIMULATED_BALANCE", 10000.0))

            async with self.AsyncSessionLocal() as session:
                # 1. Limpar trade_history e moonbags legados
                await session.execute(delete(TradeHistory))
                await session.execute(delete(Moonbag))

                # 2. Limpar trades simulados do Sandbox (Scalping Lab e Swing Lab)
                try:
                    await session.execute(delete(SandboxTrade))
                except Exception as e_st:
                    logger.warning(f"Aviso ao deletar SandboxTrade: {e_st}")

                try:
                    await session.execute(delete(SandboxSwingTrade))
                except Exception as e_sst:
                    logger.warning(f"Aviso ao deletar SandboxSwingTrade: {e_sst}")

                # 3. Limpar order_genesis (se existir)
                try:
                    await session.execute(text("DELETE FROM order_genesis"))
                except:
                    pass
                
                # 4. Resetar slots para LIVRE
                now = datetime.utcnow()
                await session.execute(
                    update(Slot).values(
                        symbol=None,
                        side=None,
                        qty=0.0,
                        entry_price=0.0,
                        entry_margin=0.0,
                        current_stop=0.0,
                        initial_stop=0.0,
                        target_price=0.0,
                        liq_price=0.0,
                        structural_target=0.0,
                        target_extended=0,
                        pnl_percent=0.0,
                        status_risco='LIVRE',
                        order_id=None,
                        genesis_id=None,
                        slot_type=None,
                        strategy=None,
                        strategy_label=None,
                        pattern=None,
                        unified_confidence=50.0,
                        fleet_intel={},
                        execution_audit=None,
                        is_reverse_sniper=False,
                        market_regime=None,
                        rescue_activated=False,
                        rescue_resolved=False,
                        is_shadow_strike=False,
                        move_room_pct=0.0,
                        v42_tag='STANDARD',
                        vision_url=None,
                        pensamento='ZERO RESET',
                        score=0,
                        opened_at=None,
                        sentinel_first_hit_at=0.0,
                        updated_at=now
                    )
                )
                
                # 5. Resetar banca para a banca simulada configurada (default $10,000.00)
                banca = await session.get(BancaStatus, 1)
                if banca:
                    banca.saldo_total = target_balance
                    banca.configured_balance = target_balance
                    banca.status = 'ZERO_RESET'
                    banca.risco_real_percent = 0.0
                    banca.updated_at = now
                else:
                    session.add(BancaStatus(
                        id=1,
                        saldo_total=target_balance,
                        configured_balance=target_balance,
                        status='ZERO_RESET',
                        risco_real_percent=0.0,
                        slots_disponiveis=4
                    ))
                
                # 6. Resetar vault_cycles (se existir)
                try:
                    await session.execute(text("""
                        UPDATE vault_cycles 
                        SET sniper_wins = 0, cycle_profit = 0.0, cycle_losses = 0,
                            total_trades_cycle = 0, accumulated_vault = 0.0
                        WHERE id = 1
                    """))
                except:
                    pass
                
                await session.commit()

            # 7. Resetar métricas in-memory de Equity Defense e consolidado
            self.equity_peak = target_balance
            self.equity_floor = round(target_balance * 0.85, 2)
            self.equity_defense_level = 0
            self.equity_defense_stop_pct = 0.0
            self.current_consolidated_balance = target_balance
            self.lock_in_active = False

            # 8. Resetar caches em memória dos serviços Sandbox
            try:
                from services.sandbox_service import sandbox_service
                sandbox_service.base_balance_cache = target_balance
                sandbox_service.active_trades.clear()
                if hasattr(sandbox_service, "_peak_roi_cache"):
                    sandbox_service._peak_roi_cache.clear()
                if hasattr(sandbox_service, "_auto_blocklist"):
                    sandbox_service._auto_blocklist.clear()
                if hasattr(sandbox_service, "_consecutive_stops"):
                    sandbox_service._consecutive_stops.clear()
                if hasattr(sandbox_service, "_stop_cooldown"):
                    sandbox_service._stop_cooldown.clear()
            except Exception as e_sb:
                logger.warning(f"Aviso ao resetar cache sandbox_service: {e_sb}")

            try:
                from services.sandbox_swing_service import sandbox_swing_service
                sandbox_swing_service.active_trades.clear()
                sandbox_swing_service.closed_trades.clear()
            except Exception as e_ssw:
                logger.warning(f"Aviso ao resetar cache sandbox_swing_service: {e_ssw}")

            # 9. Resetar memória de inteligência e cooldowns da Laya Soberana
            try:
                from app.services.laya_router_service import laya_router_service
                laya_router_service._symbol_cooldowns.clear()
                if hasattr(laya_router_service, "_last_traded_pair_ts"):
                    laya_router_service._last_traded_pair_ts.clear()
                if hasattr(laya_router_service, "_symbol_last_profit"):
                    laya_router_service._symbol_last_profit.clear()
                if hasattr(laya_router_service, "_directional_penalties"):
                    laya_router_service._directional_penalties.clear()
                laya_router_service._last_global_trade_open_ts = 0.0
                laya_router_service._global_circuit_breaker_until = 0.0
                laya_router_service.candidate_setups.clear()
                laya_router_service._last_traded_pair = None
                laya_router_service.thought_stream.clear()
                laya_router_service._seed_initial_thoughts()
                logger.info("🧠 [LAYA] Memória de cooldowns e setups reiniciada com sucesso.")
            except Exception as e_laya:
                logger.warning(f"Aviso ao resetar Laya: {e_laya}")

            logger.info(f"System data reset complete - all slots LIVRE, bank ${target_balance:.2f}, sandbox history cleared.")
            return True
        except Exception as e:
            logger.error(f"Error resetting system data: {e}")
            return False

    # --- TRADE HISTORY ---
    async def log_trade(self, trade_data: dict):
        async with self.AsyncSessionLocal() as session:
            try:
                # [V110.184] Converte qualquer datetime para string ISO no campo JSONB de metadados
                clean_data = {}
                for k, v in trade_data.items():
                    if hasattr(v, "isoformat"):
                        clean_data[k] = v.isoformat()
                    else:
                        clean_data[k] = v
                
                # Trata e converte o timestamp tipado para DateTime do SQLAlchemy
                ts_val = trade_data.get("timestamp")
                if isinstance(ts_val, str):
                    try:
                        from datetime import datetime as dt
                        ts_val = dt.fromisoformat(ts_val.replace("Z", "+00:00"))
                    except:
                        ts_val = None
                
                if isinstance(ts_val, datetime):
                    if ts_val.tzinfo is not None:
                        ts_val = ts_val.replace(tzinfo=None)
                else:
                    ts_val = datetime.utcnow()
                
                order_id = str(trade_data.get("order_id")) if trade_data.get("order_id") else None
                existing = None
                if order_id:
                    result = await session.execute(
                        select(TradeHistory).where(TradeHistory.order_id == order_id).limit(1)
                    )
                    existing = result.scalar_one_or_none()

                new_trade = existing or TradeHistory(
                    order_id=order_id,
                    genesis_id=trade_data.get("genesis_id"),
                    symbol=trade_data.get("symbol"),
                    side=trade_data.get("side"),
                    pnl=float(trade_data.get("pnl", 0)),
                    pnl_percent=float(trade_data.get("pnl_percent", 0)),
                    entry_price=float(trade_data.get("entry_price", 0)),
                    exit_price=float(trade_data.get("exit_price", 0)),
                    strategy=trade_data.get("strategy"),
                    close_reason=trade_data.get("close_reason"),
                    timestamp=ts_val,
                    data=clean_data,
                    vision_url=trade_data.get("vision_url")
                )
                if existing:
                    new_trade.genesis_id = trade_data.get("genesis_id")
                    new_trade.symbol = trade_data.get("symbol")
                    new_trade.side = trade_data.get("side")
                    new_trade.pnl = float(trade_data.get("pnl", 0))
                    new_trade.pnl_percent = float(trade_data.get("pnl_percent", 0))
                    new_trade.entry_price = float(trade_data.get("entry_price", 0))
                    new_trade.exit_price = float(trade_data.get("exit_price", 0))
                    new_trade.strategy = trade_data.get("strategy")
                    new_trade.close_reason = trade_data.get("close_reason")
                    new_trade.timestamp = ts_val
                    new_trade.data = clean_data
                    new_trade.vision_url = trade_data.get("vision_url")
                else:
                    session.add(new_trade)
                await session.commit()
                logger.info(f"✅ Trade logged in Postgres: {trade_data.get('symbol')}")

                try:
                    from services.galaxy_memory_service import galaxy_memory_service
                    galaxy_payload = {
                        "id": new_trade.id or order_id,
                        "order_id": order_id,
                        "genesis_id": new_trade.genesis_id,
                        "symbol": new_trade.symbol,
                        "side": new_trade.side,
                        "pnl": new_trade.pnl,
                        "pnl_percent": new_trade.pnl_percent,
                        "entry_price": new_trade.entry_price,
                        "exit_price": new_trade.exit_price,
                        "strategy": new_trade.strategy,
                        "close_reason": new_trade.close_reason,
                        "timestamp": new_trade.timestamp,
                        "vision_url": new_trade.vision_url
                    }
                    asyncio.create_task(galaxy_memory_service.save_trade_memory(galaxy_payload))
                except Exception as g_err:
                    logger.error(f"Error logging to Memory Galaxy: {g_err}")

            except Exception as e:
                logger.error(f"Error logging trade: {e}")

    async def get_trade_history(self, limit: int = 50, page: int = 1, symbol: str = None, start_date: str = None, end_date: str = None):
        async with self.AsyncSessionLocal() as session:
            try:
                stmt = select(TradeHistory)
                if symbol:
                    stmt = stmt.where(TradeHistory.symbol == symbol.upper())
                if start_date:
                    try:
                        from datetime import datetime as dt
                        sd = dt.fromisoformat(start_date.replace("Z", "+00:00")).replace(tzinfo=None)
                        stmt = stmt.where(TradeHistory.timestamp >= sd)
                    except:
                        pass
                if end_date:
                    try:
                        from datetime import datetime as dt
                        ed = dt.fromisoformat(end_date.replace("Z", "+00:00")).replace(tzinfo=None)
                        stmt = stmt.where(TradeHistory.timestamp <= ed)
                    except:
                        pass
                
                offset = (page - 1) * limit
                stmt = stmt.order_by(desc(TradeHistory.timestamp)).offset(offset).limit(limit)
                result = await session.execute(stmt)
                trades = result.scalars().all()
                return [{c.name: getattr(t, c.name) for c in t.__table__.columns} for t in trades]
            except Exception as e:
                logger.error(f"Error fetching trade history from database: {e}")
                return []

    async def delete_trade_history_item(self, id_or_order_id: str):
        """Exclui um item específico do histórico de trades no banco Postgres."""
        async with self.AsyncSessionLocal() as session:
            try:
                from sqlalchemy import delete
                # Verifica se id_or_order_id é conversível para inteiro para evitar erro de tipo no Postgres
                is_int = False
                try:
                    int_id = int(id_or_order_id)
                    is_int = True
                except (ValueError, TypeError):
                    pass

                if is_int:
                    stmt = delete(TradeHistory).where(TradeHistory.id == int_id)
                else:
                    stmt = delete(TradeHistory).where(
                        (TradeHistory.order_id == id_or_order_id) | (TradeHistory.genesis_id == id_or_order_id)
                    )
                
                await session.execute(stmt)
                await session.commit()
                logger.info(f"Item do histórico {id_or_order_id} excluído com sucesso do Postgres.")
                return True
            except Exception as e:
                logger.error(f"Error deleting trade history item {id_or_order_id}: {e}")
                return False

    # --- RADAR PULSE PERSISTENCE ---
    async def update_radar_pulse(self, data: dict):
        async with self.AsyncSessionLocal() as session:
            try:
                obj = await session.get(RadarPulse, 1)
                if not obj:
                    obj = RadarPulse(id=1, data=data)
                    session.add(obj)
                else:
                    obj.data = data
                await session.commit()
                logger.info("📡 Radar pulse persisted in Postgres successfully.")
            except Exception as e:
                logger.error(f"Error updating radar pulse in database: {e}")

    async def get_radar_pulse(self):
        async with self.AsyncSessionLocal() as session:
            try:
                obj = await session.get(RadarPulse, 1)
                if obj:
                    return obj.data
            except Exception as e:
                logger.error(f"Error getting radar pulse from database: {e}")
            return None

    async def save_sandbox_trade(self, trade_data: dict):
        async with self.AsyncSessionLocal() as session:
            try:
                obj = await session.get(SandboxTrade, trade_data.get("id"))
                valid_cols = {c.name for c in SandboxTrade.__table__.columns}
                filtered_data = {k: v for k, v in trade_data.items() if k in valid_cols}
                if "contract_meta" in valid_cols and "laya_decision" in trade_data:
                    meta = filtered_data.get("contract_meta") or {}
                    if isinstance(meta, dict):
                        meta["laya_decision"] = trade_data["laya_decision"]
                        filtered_data["contract_meta"] = meta
                if not obj:
                    # Trava Anti-Duplicidade Rígida: Nunca permitir duas ordens ATIVAS simultâneas no mesmo símbolo/moeda
                    if filtered_data.get("status") == "ACTIVE":
                        sym_raw = str(filtered_data.get("symbol", "")).upper()
                        base_coin = sym_raw.replace("-USDT-SWAP", "").replace("-", "").replace("USDT", "")
                        existing_active = await session.execute(
                            select(SandboxTrade).where(SandboxTrade.status == "ACTIVE")
                        )
                        for existing_t in existing_active.scalars().all():
                            e_base = str(existing_t.symbol or "").upper().replace("-USDT-SWAP", "").replace("-", "").replace("USDT", "")
                            if e_base == base_coin:
                                logger.warning(f"⚠️ [ANTI-DUPLICIDADE] Ordem ativa para {sym_raw} (ou ativo {existing_t.symbol}) já existe no banco. Inserção bloqueada.")
                                return False

                    obj = SandboxTrade(**filtered_data)
                    session.add(obj)
                    await session.commit()
                    self._active_trades_cache = None
                    self._trigger_telemetry_invalidation()
                    logger.info(f"🧪 Sandbox trade {trade_data.get('id')} saved in Postgres.")
                    return True
                else:
                    for k, v in filtered_data.items():
                        setattr(obj, k, v)
                    await session.commit()
                    self._active_trades_cache = None
                    self._trigger_telemetry_invalidation()
                    return True
            except Exception as e:
                logger.error(f"Error saving sandbox trade in database: {e}")
            return False

    async def get_sandbox_trades(self, active_only: bool = False):
        now = time.time()
        if active_only and self._active_trades_cache is not None and (now - self._active_trades_ts < 1.0):
            return self._active_trades_cache

        async with self.AsyncSessionLocal() as session:
            try:
                if active_only:
                    q = select(SandboxTrade).where(SandboxTrade.status == "ACTIVE").order_by(desc(SandboxTrade.opened_at))
                else:
                    q = select(SandboxTrade).order_by(desc(SandboxTrade.opened_at))
                res = await session.execute(q)
                trades = res.scalars().all()
                if active_only:
                    self._active_trades_cache = trades
                    self._active_trades_ts = now
                return trades
            except Exception as e:
                logger.error(f"Error getting sandbox trades: {e}")
            return []

    async def get_sandbox_trade(self, trade_id: str):
        async with self.AsyncSessionLocal() as session:
            try:
                return await session.get(SandboxTrade, trade_id)
            except Exception as e:
                logger.error(f"Error getting sandbox trade {trade_id}: {e}")
            return None

    def _trigger_telemetry_invalidation(self):
        """[V223] Purgar caches de telemetria em tempo real para sincronização atômica instantânea."""
        try:
            from routes.sandbox import invalidate_unified_state_cache
            invalidate_unified_state_cache()
        except Exception:
            pass
        try:
            from routes.trading import invalidate_slots_cache
            invalidate_slots_cache()
        except Exception:
            pass

    async def update_sandbox_trade(self, trade_id: str, data: dict):
        async with self.AsyncSessionLocal() as session:
            try:
                obj = await session.get(SandboxTrade, trade_id)
                if obj:
                    # Invariante: uma trade fechada nunca pode ser reaberta por tick atrasado
                    if obj.status != "ACTIVE" and data.get("status") == "ACTIVE":
                        return False
                    for k, v in data.items():
                        if hasattr(obj, k):
                            setattr(obj, k, v)
                    await session.commit()
                    self._active_trades_cache = None
                    self._trigger_telemetry_invalidation()
                    return True
            except Exception as e:
                logger.error(f"Error updating sandbox trade {trade_id}: {e}")
            return False

    async def clear_sandbox_trades(self):
        async with self.AsyncSessionLocal() as session:
            try:
                from config import settings
                _b_clr = float(getattr(settings, 'OKX_SIMULATED_BALANCE', 100000.0))
                q = delete(SandboxTrade)
                await session.execute(q)
                b_obj = await session.get(BancaStatus, 1)
                if b_obj:
                    b_obj.configured_balance = _b_clr
                    b_obj.saldo_total = _b_clr
                await session.commit()
                self._active_trades_cache = None
                self._trigger_telemetry_invalidation()
                logger.info("🧪 Sandbox trades database table cleared.")
                # [V233] Reset in-memory equity defense metrics cleanly to emergency floor (85%)
                self.equity_peak = _b_clr
                self.equity_floor = round(_b_clr * 0.85, 2)
                self.current_consolidated_balance = _b_clr
                self.lock_in_active = False
                self.equity_defense_level = 0
                return True
            except Exception as e:
                logger.error(f"Error clearing sandbox trades: {e}")
            return False

    # =========================================================================
    # ████  SANDBOX SWING TRADES (Swing Lab — BlitzSniperAgent)  ████
    # =========================================================================

    async def save_swing_trade(self, trade_data: dict):
        async with self.AsyncSessionLocal() as session:
            try:
                obj = await session.get(SandboxSwingTrade, trade_data.get("id"))
                valid_cols = {c.name for c in SandboxSwingTrade.__table__.columns}
                filtered_data = {k: v for k, v in trade_data.items() if k in valid_cols}
                if "target" not in filtered_data and "take_profit" in trade_data:
                    filtered_data["target"] = trade_data["take_profit"]
                if not obj:
                    obj = SandboxSwingTrade(**filtered_data)
                    session.add(obj)
                    await session.commit()
                    logger.info(f"[SWING-LAB] Trade {trade_data.get('id')} salvo no Postgres.")
                    return True
                else:
                    for k, v in filtered_data.items():
                        setattr(obj, k, v)
                    await session.commit()
                    return True
            except Exception as e:
                logger.error(f"Error saving swing trade: {e}")
            return False

    async def get_swing_trades(self, active_only: bool = False):
        async with self.AsyncSessionLocal() as session:
            try:
                if active_only:
                    q = select(SandboxSwingTrade).where(SandboxSwingTrade.status == "ACTIVE").order_by(desc(SandboxSwingTrade.opened_at))
                else:
                    q = select(SandboxSwingTrade).order_by(desc(SandboxSwingTrade.opened_at))
                res = await session.execute(q)
                return res.scalars().all()
            except Exception as e:
                logger.error(f"Error getting swing trades: {e}")
            return []

    async def get_swing_trade(self, trade_id: str):
        async with self.AsyncSessionLocal() as session:
            try:
                return await session.get(SandboxSwingTrade, trade_id)
            except Exception as e:
                logger.error(f"Error getting swing trade {trade_id}: {e}")
            return None

    async def update_swing_trade(self, trade_id: str, data: dict):
        async with self.AsyncSessionLocal() as session:
            try:
                obj = await session.get(SandboxSwingTrade, trade_id)
                if obj:
                    for k, v in data.items():
                        if hasattr(obj, k):
                            setattr(obj, k, v)
                    await session.commit()
                    logger.info(f"⚡ [DEBUG] update_swing_trade({trade_id}) data={data}")
                    return True
            except Exception as e:
                logger.error(f"Error updating swing trade {trade_id}: {e}")
            return False

    async def clear_swing_trades(self):
        async with self.AsyncSessionLocal() as session:
            try:
                q = delete(SandboxSwingTrade)
                await session.execute(q)
                await session.commit()
                logger.info("[SWING-LAB] Swing trades cleared.")
                # [V129] Reset in-memory equity defense metrics to avoid false CRITICAL alert
                from config import settings
                _b_clr = float(getattr(settings, 'OKX_SIMULATED_BALANCE', 100000.0))
                self.equity_peak = _b_clr
                self.equity_floor = round(_b_clr * 0.85, 2)
                self.equity_defense_level = 0
                return True
            except Exception as e:
                logger.error(f"Error clearing swing trades: {e}")
            return False

    async def get_sandbox_unified_balance(self) -> float:
        """
        [V127.1] Retorna a Banca Simulada Consolidada do Sandbox (Scalping Lab + Swing Lab).
        Calcula APENAS o PnL REALIZADO (trades fechados) para evitar dupla contagem
        com o PnL não realizado que é calculado separadamente pelo bankroll_guardian.
        
        Em PAPER mode esta deve ser a 'Banca' exibida no Cockpit.
        """
        from config import settings
        from sqlalchemy import select, func
        try:
            async with self.AsyncSessionLocal() as session:
                # [V127.1] Filtrar APENAS trades FECHADOS (realizados)
                # Status fechados: Qualquer status diferente de ACTIVE (evita ignorar CLOSED_EQUITY_DEFENSE)
                scalp_res = await session.execute(
                    select(SandboxTrade.pnl_pct, SandboxTrade.contract_meta).where(
                        SandboxTrade.status != "ACTIVE"
                    )
                )
                swing_res = await session.execute(
                    select(SandboxSwingTrade.pnl_pct, SandboxSwingTrade.contract_meta).where(
                        SandboxSwingTrade.status != "ACTIVE"
                    )
                )
                
                total_pnl_usd = 0.0
                import json
                for row in scalp_res.all():
                    pnl_pct = float(row[0] or 0.0)
                    meta = row[1] or {}
                    if isinstance(meta, str):
                        try:
                            meta = json.loads(meta)
                        except Exception:
                            meta = {}
                    margin = float(meta.get("margin", 200.0) if isinstance(meta, dict) else 200.0)
                    total_pnl_usd += (pnl_pct / 100.0) * margin
                    
                for row in swing_res.all():
                    pnl_pct = float(row[0] or 0.0)
                    meta = row[1] or {}
                    if isinstance(meta, str):
                        try:
                            meta = json.loads(meta)
                        except Exception:
                            meta = {}
                    margin = float(meta.get("margin", 200.0) if isinstance(meta, dict) else 200.0)
                    total_pnl_usd += (pnl_pct / 100.0) * margin

                from config import settings
                _base_unif = float(getattr(settings, 'OKX_SIMULATED_BALANCE', 100000.0))
                current_balance = _base_unif + total_pnl_usd
                logger.info(f"[V127.1] Sandbox realized balance = {current_balance:.2f} (total_pnl_usd={total_pnl_usd:.2f})")
                return round(current_balance, 2)
        except Exception as e:
            logger.exception(f"[V127.1] Erro ao calcular saldo realizado do Sandbox: {e}")
            from config import settings
            return float(getattr(settings, 'OKX_SIMULATED_BALANCE', 100000.0))

    async def get_historical_equity_peak(self) -> float:
        """
        [V229-HIGH-WATERMARK-PERSISTENCE]
        Recupera o pico patrimonial máximo histórico atingido pela banca (High Watermark).
        Calcula a curva cumulativa de todos os trades realizados no Sandbox.
        Garante que equity_peak seja estritamente monotônico e não-decrescente.
        """
        from config import settings
        from sqlalchemy import select
        import json

        base = float(getattr(settings, "OKX_SIMULATED_BALANCE", 100000.0))
        peak = base

        try:
            if self.AsyncSessionLocal is None:
                return round(peak, 2)
            async with self.AsyncSessionLocal() as session:
                banca = await session.get(BancaStatus, 1)
                if banca:
                    if banca.configured_balance:
                        peak = max(peak, float(banca.configured_balance))
                    if banca.saldo_total:
                        peak = max(peak, float(banca.saldo_total))

                res = await session.execute(
                    select(SandboxTrade.pnl_pct, SandboxTrade.contract_meta)
                    .where(SandboxTrade.status != "ACTIVE")
                    .order_by(SandboxTrade.opened_at.asc())
                )
                closed_rows = res.all()

                running_bal = base
                for row in closed_rows:
                    pnl_pct = float(row[0] or 0.0)
                    meta = row[1] or {}
                    if isinstance(meta, str):
                        try:
                            meta = json.loads(meta)
                        except Exception:
                            meta = {}
                    margin = float(meta.get("margin", 10000.0) if isinstance(meta, dict) else 10000.0)
                    pnl_usd = (pnl_pct / 100.0) * margin
                    running_bal += pnl_usd
                    if running_bal > peak:
                        peak = running_bal
        except Exception as e:
            logger.warning(f"[EQUITY-PEAK] Erro ao recuperar pico histórico: {e}")

        return round(peak, 2)

    # ==================== PHASE DETECTOR HISTORY (V120) ====================

    async def save_phase_detector_snapshot(self, symbol: str, data_type: str, value: Any, timestamp: float):
        """
        Salva um snapshot de dados do Phase Detector.
        data_type: OI, CVD, BB_WIDTH, VOLUME, RANGE
        """
        async with self.AsyncSessionLocal() as session:
            try:
                obj = PhaseDetectorHistory(
                    symbol=symbol,
                    data_type=data_type,
                    value=value,
                    timestamp=timestamp
                )
                session.add(obj)
                await session.commit()
            except Exception as e:
                logger.error(f"Error saving phase detector snapshot: {e}")

    async def save_phase_detector_batch(self, snapshots: List[Dict[str, Any]]):
        """
        Salva múltiplos snapshots em batch (mais eficiente).
        snapshots: [{"symbol": str, "data_type": str, "value": Any, "timestamp": float}, ...]
        """
        if not snapshots:
            return
        async with self.AsyncSessionLocal() as session:
            try:
                objects = [
                    PhaseDetectorHistory(
                        symbol=s["symbol"],
                        data_type=s["data_type"],
                        value=s["value"],
                        timestamp=s["timestamp"]
                    )
                    for s in snapshots
                ]
                session.add_all(objects)
                await session.commit()
                logger.debug(f"💾 [PHASE-DETECTOR] {len(objects)} snapshots salvos no banco.")
            except Exception as e:
                logger.error(f"Error saving phase detector batch: {e}")

    async def load_phase_detector_history(
        self, 
        symbol: str, 
        data_type: str, 
        lookback_hours: float = 12.0
    ) -> List[Dict[str, Any]]:
        """
        Carrega histórico do Phase Detector para um símbolo e tipo de dado.
        Retorna lista de {"value": Any, "timestamp": float} ordenada por timestamp.
        """
        async with self.AsyncSessionLocal() as session:
            try:
                cutoff = time.time() - (lookback_hours * 3600)
                q = (
                    select(PhaseDetectorHistory)
                    .where(PhaseDetectorHistory.symbol == symbol)
                    .where(PhaseDetectorHistory.data_type == data_type)
                    .where(PhaseDetectorHistory.timestamp >= cutoff)
                    .order_by(PhaseDetectorHistory.timestamp)
                )
                result = await session.execute(q)
                rows = result.scalars().all()
                return [{"value": r.value, "timestamp": r.timestamp} for r in rows]
            except Exception as e:
                logger.error(f"Error loading phase detector history: {e}")
                return []

    async def cleanup_old_phase_detector_data(self, max_age_hours: float = 24.0):
        """
        Remove dados antigos do Phase Detector (mais de 24h por padrão).
        Manter apenas 24h de histórico para não crescer infinitamente.
        """
        async with self.AsyncSessionLocal() as session:
            try:
                cutoff = time.time() - (max_age_hours * 3600)
                q = delete(PhaseDetectorHistory).where(PhaseDetectorHistory.timestamp < cutoff)
                result = await session.execute(q)
                await session.commit()
                deleted = result.rowcount
                if deleted > 0:
                    logger.info(f"🧹 [PHASE-DETECTOR] {deleted} snapshots antigos removidos (> {max_age_hours}h)")
            except Exception as e:
                logger.error(f"Error cleaning phase detector history: {e}")

    # ═══════════════════════════════════════════════════════════════
    # [V126] HERMES CHAT — CRUD de Sessões
    # ═══════════════════════════════════════════════════════════════

    async def create_chat_session(self, session_id: str, title: str = "Nova conversa", model: str = "deepseek-chat", user_id: str = "jonatas") -> dict:
        async with self.AsyncSessionLocal() as session:
            try:
                s = ChatSession(id=session_id, title=title, model=model, user_id=user_id)
                session.add(s)
                await session.commit()
                return {"id": s.id, "title": s.title, "model": s.model, "created_at": str(s.created_at), "message_count": 0}
            except Exception as e:
                logger.error(f"Error creating chat session: {e}")
                return None

    async def get_chat_sessions(self, user_id: str = "jonatas", limit: int = 50) -> list:
        async with self.AsyncSessionLocal() as session:
            try:
                q = (
                    select(ChatSession)
                    .where(ChatSession.user_id == user_id)
                    .order_by(desc(ChatSession.updated_at))
                    .limit(limit)
                )
                result = await session.execute(q)
                rows = result.scalars().all()
                return [
                    {
                        "id": r.id,
                        "title": r.title,
                        "model": r.model,
                        "created_at": str(r.created_at),
                        "updated_at": str(r.updated_at),
                        "message_count": r.message_count,
                    }
                    for r in rows
                ]
            except Exception as e:
                logger.error(f"Error listing chat sessions: {e}")
                return []

    async def get_chat_messages(self, session_id: str) -> list:
        async with self.AsyncSessionLocal() as session:
            try:
                q = (
                    select(ChatMessage)
                    .where(ChatMessage.session_id == session_id)
                    .order_by(ChatMessage.created_at)
                )
                result = await session.execute(q)
                rows = result.scalars().all()
                return [
                    {
                        "id": r.id,
                        "role": r.role,
                        "content": r.content,
                        "context": r.context,
                        "created_at": str(r.created_at),
                    }
                    for r in rows
                ]
            except Exception as e:
                logger.error(f"Error loading chat messages: {e}")
                return []

    async def save_chat_message(self, session_id: str, role: str, content: str, context: dict = None) -> bool:
        async with self.AsyncSessionLocal() as session:
            try:
                msg = ChatMessage(session_id=session_id, role=role, content=content, context=context)
                session.add(msg)
                # Update session message count and timestamp
                await session.execute(
                    update(ChatSession)
                    .where(ChatSession.id == session_id)
                    .values(
                        message_count=ChatSession.message_count + 1,
                        updated_at=datetime.utcnow,
                    )
                )
                await session.commit()
                return True
            except Exception as e:
                logger.error(f"Error saving chat message: {e}")
                return False

    async def delete_chat_session(self, session_id: str) -> bool:
        async with self.AsyncSessionLocal() as session:
            try:
                # Delete messages first
                await session.execute(delete(ChatMessage).where(ChatMessage.session_id == session_id))
                # Delete session
                await session.execute(delete(ChatSession).where(ChatSession.id == session_id))
                await session.commit()
                return True
            except Exception as e:
                logger.error(f"Error deleting chat session: {e}")
                return False

    async def rename_chat_session(self, session_id: str, title: str) -> bool:
        async with self.AsyncSessionLocal() as session:
            try:
                await session.execute(
                    update(ChatSession)
                    .where(ChatSession.id == session_id)
                    .values(title=title)
                )
                await session.commit()
                return True
            except Exception as e:
                logger.error(f"Error renaming chat session: {e}")
                return False


database_service = DatabaseService()
