# -*- coding: utf-8 -*-
"""
SignalAuditDB — Banco de Dados & Simulador Paper da Sala de Sinais (100% Isolado da V241)
==========================================================================================
Registra automaticamente cada alerta confirmado no 15m (das 66 criptos >= 50x da OKX),
acompanha o preco ao vivo na OKX, aplica Stop cravado em 1.00% e Trava de Lucro em +2.00%
liquidos (+2.25% bruto compensando taxas/slippage OKX) deixando correr ate o alvo S/R 4H,
e consolida o Ranking de Rentabilidade por Moeda para decisao de entrada manual.
"""
from __future__ import annotations

import logging
import os
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger("1CRYPTEN-SIGNALS-DB")

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "signals_audit.db"

# Friccao realista OKX (0.10% taxa taker ida/volta + ~0.12% slippage medio = 0.22%)
OKX_FEE_SLIP_PCT = 0.22
STOP_LOSS_PCT = 1.00          # Fallback caso nao seja passado Stop Estrutural ATR
BE_TRIGGER_PCT = 1.00         # (Desativado no modo A2 para nao sufocar vencedores)
BE_LOCK_GROSS_PCT = 0.25
LOCK_NET_TARGET_PCT = 2.00    # Lucro liquido garantido ao travar (+20% ROI @ 10x)
LOCK_GROSS_TRIGGER_PCT = 2.25 # Preco bruto na OKX para garantir +2.00% liquidos apos taxas/slippage
TRAILING_GAP_PCT = 1.00       # Trailing sempre ativo 1.00% abaixo do pico apos travar +2.25%
A2_LEVERAGE_REF = 10.0        # Alavancagem segura para Stop Estrutural ATR (2.5-3.0 ATR)
MAX_HOLD_HOURS = 144.0        # Time-stop A2 (36 velas 4H = 6 dias)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_iso(ts_str: Optional[str]) -> Optional[datetime]:
    if not ts_str:
        return None
    try:
        dt = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


class SignalAuditDB:
    """Persistencia SQLite isolada e motor de simulacao ao vivo dos sinais confirmados."""

    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = Path(db_path) if db_path else DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS signal_simulations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    signal_key TEXT UNIQUE NOT NULL,
                    symbol TEXT NOT NULL,
                    coin TEXT NOT NULL,
                    side TEXT NOT NULL,
                    timeframe_macro TEXT NOT NULL DEFAULT '4H',
                    entry_tf TEXT NOT NULL DEFAULT '15m',
                    opened_at TEXT NOT NULL,
                    closed_at TEXT,
                    entry_price REAL NOT NULL,
                    current_price REAL NOT NULL,
                    stop_loss REAL NOT NULL,
                    lock_2pct_price REAL NOT NULL,
                    target_sr REAL NOT NULL,
                    trailing_stop REAL NOT NULL,
                    breakeven_1pct INTEGER NOT NULL DEFAULT 0,
                    locked_2pct INTEGER NOT NULL DEFAULT 0,
                    max_fav_pct REAL NOT NULL DEFAULT 0.0,
                    max_adv_pct REAL NOT NULL DEFAULT 0.0,
                    status TEXT NOT NULL DEFAULT 'OPEN',
                    close_price REAL,
                    gross_pct REAL NOT NULL DEFAULT 0.0,
                    fee_slip_pct REAL NOT NULL DEFAULT 0.22,
                    net_pct REAL NOT NULL DEFAULT 0.0,
                    net_roi_50x REAL NOT NULL DEFAULT 0.0,
                    vol_ratio_4h REAL NOT NULL DEFAULT 0.0,
                    notes TEXT DEFAULT ''
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_sig_sim_status ON signal_simulations(status)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_sig_sim_coin ON signal_simulations(coin)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_sig_sim_opened ON signal_simulations(opened_at DESC)")
            # Auto-migracao segura para bancos ja existentes sem a coluna breakeven_1pct
            cols = {row["name"] for row in conn.execute("PRAGMA table_info(signal_simulations)").fetchall()}
            if "breakeven_1pct" not in cols:
                conn.execute("ALTER TABLE signal_simulations ADD COLUMN breakeven_1pct INTEGER NOT NULL DEFAULT 0")
            conn.commit()

    def count_recent_opened(self, side: str, minutes: int = 15) -> int:
        """Conta quantas simulacoes na mesma direcao foram abertas nos ultimos N minutos (anti-manada)."""
        side_u = "LONG" if str(side).upper() == "LONG" else "SHORT"
        now_dt = datetime.now(timezone.utc)
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT opened_at FROM signal_simulations WHERE side = ? ORDER BY opened_at DESC LIMIT 20",
                (side_u,),
            ).fetchall()
        cnt = 0
        for r in rows:
            dt = _parse_iso(r["opened_at"])
            if dt and (now_dt - dt).total_seconds() <= minutes * 60.0:
                cnt += 1
        return cnt

    def open_simulation(
        self,
        *,
        signal_key: str,
        symbol: str,
        side: str,
        entry_price: float,
        target_sr: float,
        timeframe_macro: str = "4H",
        entry_tf: str = "A2-4H",
        vol_ratio_4h: float = 0.0,
        notes: str = "Motor A2 (V241 + Stop ATR + Trava +2% + Trail 1%)",
        stop_loss_override: Optional[float] = None,
    ) -> Optional[Dict[str, Any]]:
        """Abre uma simulacao se o signal_key ainda nao existir e o ativo nao tiver outra OPEN."""
        if entry_price <= 0:
            return None
        side_u = "LONG" if str(side).upper() == "LONG" else "SHORT"
        coin = symbol.replace("-USDT-SWAP", "")

        if side_u == "LONG":
            default_sl = round(entry_price * (1.0 - STOP_LOSS_PCT / 100.0), 8)
            stop_loss = round(stop_loss_override, 8) if (stop_loss_override and stop_loss_override < entry_price) else default_sl
            lock_2pct_price = round(entry_price * (1.0 + LOCK_GROSS_TRIGGER_PCT / 100.0), 8)
        else:
            default_sl = round(entry_price * (1.0 + STOP_LOSS_PCT / 100.0), 8)
            stop_loss = round(stop_loss_override, 8) if (stop_loss_override and stop_loss_override > entry_price) else default_sl
            lock_2pct_price = round(entry_price * (1.0 - LOCK_GROSS_TRIGGER_PCT / 100.0), 8)

        lev = A2_LEVERAGE_REF if str(entry_tf).startswith("A2") else 50.0
        now_iso = _utc_now_iso()
        with self._lock, self._connect() as conn:
            exists = conn.execute(
                "SELECT id FROM signal_simulations WHERE signal_key = ? OR (symbol = ? AND status = 'OPEN') LIMIT 1",
                (signal_key, symbol),
            ).fetchone()
            if exists:
                return None

            cur = conn.execute(
                """
                INSERT INTO signal_simulations (
                    signal_key, symbol, coin, side, timeframe_macro, entry_tf,
                    opened_at, entry_price, current_price, stop_loss, lock_2pct_price,
                    target_sr, trailing_stop, locked_2pct, max_fav_pct, max_adv_pct,
                    status, gross_pct, fee_slip_pct, net_pct, net_roi_50x, vol_ratio_4h, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0.0, 0.0, 'OPEN', 0.0, ?, ?, ?, ?, ?)
                """,
                (
                    signal_key, symbol, coin, side_u, timeframe_macro, entry_tf,
                    now_iso, entry_price, entry_price, stop_loss, lock_2pct_price,
                    target_sr, stop_loss, OKX_FEE_SLIP_PCT, -OKX_FEE_SLIP_PCT,
                    round(-OKX_FEE_SLIP_PCT * lev, 1), round(vol_ratio_4h, 2), notes,
                ),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM signal_simulations WHERE id = ?", (cur.lastrowid,)).fetchone()
            logger.info(
                f"[SIGNAL-AUDIT] Simulacao ABERTA ({entry_tf}): {coin} {side_u} @ {entry_price} | "
                f"SL={stop_loss} | Lock +2% liq={lock_2pct_price}"
            )
            return dict(row) if row else None

    def update_open_simulations(self, prices_by_symbol: Dict[str, float]) -> Dict[str, int]:
        """Atualiza todas as simulacoes OPEN com os precos atuais da OKX."""
        updated = 0
        closed = 0
        now_dt = datetime.now(timezone.utc)
        now_iso = now_dt.isoformat()

        with self._lock, self._connect() as conn:
            open_rows = conn.execute(
                "SELECT * FROM signal_simulations WHERE status = 'OPEN'"
            ).fetchall()

            for r in open_rows:
                sym = r["symbol"]
                px = float(prices_by_symbol.get(sym, 0.0) or 0.0)
                if px <= 0:
                    continue

                side = r["side"]
                entry = float(r["entry_price"])
                sl = float(r["stop_loss"])
                lock_px = float(r["lock_2pct_price"])
                target_sr = float(r["target_sr"])
                trailing = float(r["trailing_stop"])
                be_armed = int(r["breakeven_1pct"]) if "breakeven_1pct" in r.keys() else 0
                locked = int(r["locked_2pct"])
                max_fav = float(r["max_fav_pct"])
                max_adv = float(r["max_adv_pct"])
                fee_slip = float(r["fee_slip_pct"])

                if side == "LONG":
                    gross_pct = (px - entry) / entry * 100.0
                    be_trigger_px = entry * (1.0 + BE_TRIGGER_PCT / 100.0)
                    be_lock_px = entry * (1.0 + BE_LOCK_GROSS_PCT / 100.0)
                else:
                    gross_pct = (entry - px) / entry * 100.0
                    be_trigger_px = entry * (1.0 - BE_TRIGGER_PCT / 100.0)
                    be_lock_px = entry * (1.0 - BE_LOCK_GROSS_PCT / 100.0)

                if gross_pct > max_fav:
                    max_fav = gross_pct
                if gross_pct < 0 and abs(gross_pct) > max_adv:
                    max_adv = abs(gross_pct)

                new_status = "OPEN"
                close_px: Optional[float] = None
                closed_at: Optional[str] = None

                # 1. Degrau 1 (BE +1%): desativado no modo A2-4H (auditado 4 anos: sem BE +1%, WR sobe para 75-79%!)
                is_a2_mode = str(r["entry_tf"] or "").startswith("A2")
                if (not is_a2_mode) and (not be_armed) and (not locked):
                    hit_be = (side == "LONG" and px >= be_trigger_px) or (side == "SHORT" and px <= be_trigger_px)
                    if hit_be:
                        be_armed = 1
                        trailing = max(trailing, be_lock_px) if side == "LONG" else min(trailing, be_lock_px)

                # 2. Lock +2.00% liquido (+2.25% bruto)
                if not locked:
                    hit_lock = (side == "LONG" and px >= lock_px) or (side == "SHORT" and px <= lock_px)
                    if hit_lock:
                        be_armed = 1
                        locked = 1
                        trailing = max(trailing, lock_px) if side == "LONG" else min(trailing, lock_px)

                # 3. Apos travar +2% liquido: Trailing 1.00% abaixo do pico SEM TETO no modo A2 (deixa correr +4%, +5%, +10%+)
                if locked:
                    if side == "LONG":
                        cand = entry * (1.0 + (max_fav - TRAILING_GAP_PCT) / 100.0)
                        trailing = max(trailing, lock_px, cand)
                    else:
                        cand = entry * (1.0 - (max_fav - TRAILING_GAP_PCT) / 100.0)
                        trailing = min(trailing, lock_px, cand)

                    if not is_a2_mode:
                        has_far_sr = (
                            (side == "LONG" and target_sr > lock_px * 1.003)
                            or (side == "SHORT" and target_sr < lock_px * 0.997)
                        )
                        if has_far_sr:
                            hit_sr = (side == "LONG" and px >= target_sr) or (side == "SHORT" and px <= target_sr)
                            if hit_sr:
                                new_status = "WIN_SR"
                                close_px = target_sr
                                closed_at = now_iso

                # 4. Checa Stop Loss / Risco Zero / Trava + Trailing
                if new_status == "OPEN":
                    hit_stop = (side == "LONG" and px <= trailing) or (side == "SHORT" and px >= trailing)
                    if hit_stop:
                        if locked:
                            trail_above_lock = (
                                (side == "LONG" and trailing > lock_px * 1.003)
                                or (side == "SHORT" and trailing < lock_px * 0.997)
                            )
                            new_status = "WIN_TRAIL" if trail_above_lock else "WIN_LOCK_2"
                        elif be_armed:
                            new_status = "BREAKEVEN_0"
                        else:
                            new_status = "LOSS_SL_1"
                        close_px = trailing
                        closed_at = now_iso

                # 5. Checa expiracao (144h no A2 / 48h nos demais)
                if new_status == "OPEN":
                    opened_dt = _parse_iso(r["opened_at"])
                    hold_lim = MAX_HOLD_HOURS if is_a2_mode else 48.0
                    if opened_dt and (now_dt - opened_dt).total_seconds() >= hold_lim * 3600.0:
                        final_net = gross_pct - fee_slip
                        new_status = "EXPIRED_WIN" if final_net > 0 else "EXPIRED_LOSS"
                        close_px = px
                        closed_at = now_iso

                eval_px = close_px if close_px is not None else px
                eval_gross = ((eval_px - entry) / entry * 100.0) if side == "LONG" else ((entry - eval_px) / entry * 100.0)
                eval_net = eval_gross - fee_slip
                lev = A2_LEVERAGE_REF if is_a2_mode else 50.0
                eval_roi_50x = eval_net * lev

                conn.execute(
                    """
                    UPDATE signal_simulations
                    SET current_price = ?, trailing_stop = ?, breakeven_1pct = ?, locked_2pct = ?,
                        max_fav_pct = ?, max_adv_pct = ?, status = ?,
                        close_price = ?, closed_at = ?, gross_pct = ?,
                        net_pct = ?, net_roi_50x = ?
                    WHERE id = ?
                    """,
                    (
                        px, round(trailing, 8), be_armed, locked,
                        round(max_fav, 2), round(max_adv, 2), new_status,
                        close_px, closed_at, round(eval_gross, 2),
                        round(eval_net, 2), round(eval_roi_50x, 1), r["id"],
                    ),
                )
                updated += 1
                if new_status != "OPEN":
                    closed += 1
                    logger.info(
                        f"[SIGNAL-AUDIT] Simulacao ENCERRADA: {r['coin']} {side} -> {new_status} "
                        f"| Net: {eval_net:+.2f}% ({eval_roi_50x:+.1f}% ROI 50x)"
                    )

            conn.commit()
        return {"updated": updated, "closed": closed}

    def get_open_simulations(self) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM signal_simulations WHERE status = 'OPEN' ORDER BY opened_at DESC"
            ).fetchall()
            return [dict(r) for r in rows]

    def get_history(
        self,
        coin: Optional[str] = None,
        status: Optional[str] = None,
        limit: int = 250,
    ) -> List[Dict[str, Any]]:
        clauses: List[str] = []
        params: List[Any] = []
        if coin and coin.upper() != "ALL":
            clauses.append("coin = ?")
            params.append(coin.upper())
        if status and status.upper() != "ALL":
            st = status.upper()
            if st == "WIN":
                clauses.append("status IN ('WIN_SR', 'WIN_TRAIL', 'WIN_LOCK_2', 'BREAKEVEN_0', 'EXPIRED_WIN')")
            elif st == "LOSS":
                clauses.append("status IN ('LOSS_SL_1', 'EXPIRED_LOSS')")
            else:
                clauses.append("status = ?")
                params.append(st)

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM signal_simulations {where_sql} ORDER BY opened_at DESC LIMIT ?"
        params.append(int(limit))
        with self._lock, self._connect() as conn:
            rows = conn.execute(sql, tuple(params)).fetchall()
            return [dict(r) for r in rows]

    def get_coin_ranking(self) -> List[Dict[str, Any]]:
        """Agrupa resultados por moeda para mostrar quais pares dao mais lucro ao entrar manualmente."""
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM signal_simulations ORDER BY opened_at DESC").fetchall()

        by_coin: Dict[str, List[Dict[str, Any]]] = {}
        for r in rows:
            d = dict(r)
            by_coin.setdefault(d["coin"], []).append(d)

        ranking: List[Dict[str, Any]] = []
        for coin, items in by_coin.items():
            open_cnt = sum(1 for x in items if x["status"] == "OPEN")
            closed_items = [x for x in items if x["status"] != "OPEN"]
            wins = [x for x in closed_items if x["net_pct"] > 0]
            losses = [x for x in closed_items if x["net_pct"] <= 0]
            locked_cnt = sum(1 for x in items if int(x["locked_2pct"]) == 1)

            gross_win = sum(x["net_pct"] for x in wins)
            gross_loss = abs(sum(x["net_pct"] for x in losses))
            pf = round(gross_win / gross_loss, 2) if gross_loss > 1e-6 else (round(gross_win, 2) if gross_win > 0 else 0.0)
            wr = round(len(wins) / len(closed_items) * 100.0, 1) if closed_items else 0.0
            sum_net_pct = round(sum(x["net_pct"] for x in closed_items), 2)
            sum_roi_50x = round(sum(x["net_roi_50x"] for x in closed_items), 1)
            avg_net_pct = round(sum_net_pct / len(closed_items), 2) if closed_items else 0.0
            best_pct = round(max((x["net_pct"] for x in closed_items), default=0.0), 2)
            worst_pct = round(min((x["net_pct"] for x in closed_items), default=0.0), 2)

            ranking.append({
                "coin": coin,
                "symbol": f"{coin}-USDT-SWAP",
                "total": len(items),
                "open_count": open_cnt,
                "closed_count": len(closed_items),
                "wins": len(wins),
                "losses": len(losses),
                "win_rate": wr,
                "locked_2_count": locked_cnt,
                "profit_factor": pf,
                "sum_net_pct": sum_net_pct,
                "sum_roi_50x": sum_roi_50x,
                "avg_net_pct": avg_net_pct,
                "best_pct": best_pct,
                "worst_pct": worst_pct,
                "last_signal_at": items[0]["opened_at"] if items else None,
            })

        ranking.sort(key=lambda x: (-x["sum_roi_50x"], -x["win_rate"], -x["total"]))
        return ranking

    def get_summary_kpis(self) -> Dict[str, Any]:
        ranking = self.get_coin_ranking()
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM signal_simulations").fetchall()
        items = [dict(r) for r in rows]
        open_items = [x for x in items if x["status"] == "OPEN"]
        closed_items = [x for x in items if x["status"] != "OPEN"]
        wins = [x for x in closed_items if x["status"] in ("WIN_SR", "WIN_TRAIL", "WIN_LOCK_2", "EXPIRED_WIN")]
        be_items = [x for x in closed_items if x["status"] == "BREAKEVEN_0"]
        losses = [x for x in closed_items if x["status"] in ("LOSS_SL_1", "EXPIRED_LOSS")]
        sl_items = [x for x in closed_items if x["status"] == "LOSS_SL_1"]

        gross_win = sum(x["net_pct"] for x in closed_items if x["net_pct"] > 0)
        gross_loss = abs(sum(x["net_pct"] for x in closed_items if x["net_pct"] <= 0))
        pf = round(gross_win / gross_loss, 2) if gross_loss > 1e-6 else (round(gross_win, 2) if gross_win > 0 else 0.0)
        n_closed = len(closed_items)
        wr = round(len(wins) / n_closed * 100.0, 1) if n_closed else 0.0
        loss_rate = round(len(losses) / n_closed * 100.0, 1) if n_closed else 0.0
        be_rate = round(len(be_items) / n_closed * 100.0, 1) if n_closed else 0.0
        locked_cnt = sum(1 for x in items if int(x["locked_2pct"]) == 1)
        lock2_rate = round(sum(1 for x in closed_items if int(x["locked_2pct"]) == 1) / n_closed * 100.0, 1) if n_closed else 0.0
        total_roi_50x = round(sum(x["net_roi_50x"] for x in closed_items), 1)
        avg_open_roi_50x = round(sum(x["net_roi_50x"] for x in open_items) / len(open_items), 1) if open_items else 0.0

        best_coin = None
        for r in ranking:
            if r["closed_count"] > 0 and r["sum_roi_50x"] > 0:
                best_coin = r
                break

        return {
            "total_signals": len(items),
            "open_count": len(open_items),
            "closed_count": n_closed,
            "wins": len(wins),
            "be_count": len(be_items),
            "losses": len(losses),
            "sl_count": len(sl_items),
            "win_rate": wr,
            "loss_rate": loss_rate,
            "be_rate": be_rate,
            "lock2_rate": lock2_rate,
            "locked_2_count": locked_cnt,
            "profit_factor": pf,
            "total_roi_50x": total_roi_50x,
            "avg_open_roi_50x": avg_open_roi_50x,
            "best_coin": best_coin["coin"] if best_coin else None,
            "best_coin_roi_50x": best_coin["sum_roi_50x"] if best_coin else 0.0,
            "best_coin_wr": best_coin["win_rate"] if best_coin else 0.0,
            "tracked_coins_with_history": len(ranking),
        }


signal_audit_db = SignalAuditDB()
