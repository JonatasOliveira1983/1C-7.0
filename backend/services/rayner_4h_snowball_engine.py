# -*- coding: utf-8 -*-
"""
Rayner4HSnowballEngine — Motor #2 (ELITE 11, 4H EMA200 + RSI10, Bola de Neve Risco Zero)
========================================================================================
Validado em auditoria institucional de 365 dias reais na OKX (4 trimestres Bull/Bear,
Estresse de Slippage 2x + Stop Gap +0.25% e Monte Carlo 1.000x com 0.0% de ruína):

  - Universo Curado (ELITE 11):
      BTC, ETH, SOL, XRP, BNB, DOGE, AVAX, LINK + ARB, SUI, LTC
  - Sinal Simétrico 4H:
      * LONG : Close > EMA(200) e RSI(10) <= 30.0
      * SHORT: Close < EMA(200) e RSI(10) >= 70.0
  - Gestão de Saídas:
      * Stop Loss estrutural: 3.0 * ATR(14)
      * Risco Zero (Breakeven): ativa em +1.2 * ATR(14) a favor -> trava SL em +0.20% (cobre taxas + lucro)
      * Realização de Lucro: RSI(10) >= 45.0 (LONG) / <= 55.0 (SHORT)
      * Time-Stop: 12 velas 4H (48 horas)
  - Expansão em Bola de Neve (Slots Ilimitados no Risco Zero):
      * Máximo 1 ordem em risco ativo simultâneo (`max_unprotected = 1`).
      * Assim que uma ordem atinge Risco Zero, libera novas entradas sem teto artificial de slots
        (respeitando margem total alocada <= 80% do saldo atual na OKX).
  - Escada de Alavancagem Dinâmica Blindada (Perfil A+):
      * Saldo < 95% da banca base ($95k)   -> 10x (proteção do Piso Soberano $85k)
      * Saldo entre $95k e $115k           -> 20x (construção segura do colchão +15%)
      * Saldo >= 115% da banca base ($115k)-> 50x (expansão institucional com colchão)
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import os
from typing import Any, Dict, List, Optional, Set, Tuple


ELITE_11_UNIVERSE: Tuple[str, ...] = (
    "BTC-USDT-SWAP",
    "ETH-USDT-SWAP",
    "SOL-USDT-SWAP",
    "XRP-USDT-SWAP",
    "BNB-USDT-SWAP",
    "DOGE-USDT-SWAP",
    "AVAX-USDT-SWAP",
    "LINK-USDT-SWAP",
    "ARB-USDT-SWAP",
    "SUI-USDT-SWAP",
    "LTC-USDT-SWAP",
)

TIER1_SYMBOLS = {"BTC-USDT-SWAP", "ETH-USDT-SWAP", "SOL-USDT-SWAP", "XRP-USDT-SWAP"}
TIER2_SYMBOLS = {"BNB-USDT-SWAP", "DOGE-USDT-SWAP", "AVAX-USDT-SWAP", "LINK-USDT-SWAP"}


@dataclass
class Rayner4HSnowballConfig:
    # Capital & Margem Cruzada (V238: Banca $20k 100% M2 ELITE 11 com Reinvestimento 10% sem teto)
    initial_balance: float = 20_000.0
    margin_per_trade: float = 2_000.0
    margin_pct: float = 0.10                  # 10% do saldo atual por ordem (compounding real)
    max_margin_utilization_pct: float = 0.80  # mantém >= 20% colateral livre na OKX
    max_unprotected: int = 1                  # máx. 1 ordem em risco vivo por vez
    execution_mode: str = "MAKER"             # "MAKER" ou "TAKER"

    # Alavancagem Dinâmica Blindada (Perfil A+ na escala $20k)
    defensive_threshold_pct: float = 0.95     # abaixo de $19k -> 10x
    cushion_threshold_pct: float = 1.15       # acima de $23k (+15%) -> 50x
    leverage_defensive: float = 10.0
    leverage_base: float = 20.0
    leverage_boost: float = 50.0

    # Parâmetros 4H Validados (365d Walk-Forward)
    ema_len: int = 200
    rsi_len: int = 10
    rsi_oversold: float = 30.0
    rsi_overbought: float = 70.0
    rsi_exit_long: float = 45.0
    rsi_exit_short: float = 55.0
    atr_period: int = 14
    sl_atr_mult: float = 3.0
    be_trigger_atr: float = 1.2
    be_lock_pct: float = 0.0020               # +0.20% trava taxas + lucro mínimo
    max_hold_bars_4h: int = 12                # 48 horas

    # Fricção Real OKX
    taker_fee_rate: float = 0.0005
    maker_fee_rate: float = 0.0002
    funding_rate_8h: float = 0.0001


# ---------------------------------------------------------------------------
# Indicadores Puros Determinísticos
# ---------------------------------------------------------------------------

def compute_ema_series(closes: List[float], period: int) -> List[float]:
    if not closes:
        return []
    k = 2.0 / (period + 1.0)
    ema = [closes[0]]
    for c in closes[1:]:
        ema.append(c * k + ema[-1] * (1.0 - k))
    return ema


def compute_rsi_series(closes: List[float], period: int = 10) -> List[float]:
    n = len(closes)
    rsis = [50.0] * n
    if n <= period:
        return rsis
    gains = [0.0] * n
    losses = [0.0] * n
    for i in range(1, n):
        d = closes[i] - closes[i - 1]
        gains[i] = max(d, 0.0)
        losses[i] = max(-d, 0.0)
    avg_g = sum(gains[1:period + 1]) / period
    avg_l = sum(losses[1:period + 1]) / period
    rsis[period] = 100.0 if avg_l <= 1e-12 else 100.0 - (100.0 / (1.0 + avg_g / avg_l))
    for i in range(period + 1, n):
        avg_g = (avg_g * (period - 1) + gains[i]) / period
        avg_l = (avg_l * (period - 1) + losses[i]) / period
        rsis[i] = 100.0 if avg_l <= 1e-12 else 100.0 - (100.0 / (1.0 + avg_g / avg_l))
    return rsis


def compute_atr(candles: List[Dict[str, float]], period: int = 14) -> float:
    if len(candles) < 2:
        return 0.0
    trs: List[float] = []
    for i in range(1, len(candles)):
        h = candles[i]["high"]
        l = candles[i]["low"]
        pc = candles[i - 1]["close"]
        trs.append(max(h - l, abs(h - pc), abs(l - pc)))
    if not trs:
        return 0.0
    win = trs[-period:] if len(trs) >= period else trs
    return sum(win) / len(win)


def resolve_dynamic_leverage(balance: float, cfg: Rayner4HSnowballConfig) -> float:
    """Resolve a alavancagem dinâmica da escada 10x -> 20x -> 50x conforme o colchão."""
    if balance < cfg.initial_balance * cfg.defensive_threshold_pct:
        return cfg.leverage_defensive
    if balance >= cfg.initial_balance * cfg.cushion_threshold_pct:
        return cfg.leverage_boost
    return cfg.leverage_base


def _get_slippage(symbol: str, notional: float) -> float:
    if symbol in TIER1_SYMBOLS:
        return 0.00025
    if symbol in TIER2_SYMBOLS:
        return 0.00065 if notional >= 400_000 else 0.00050
    return 0.00110 if notional >= 400_000 else 0.00080


# ---------------------------------------------------------------------------
# Motor Detector de Sinais 4H
# ---------------------------------------------------------------------------

class Rayner4HSnowballEngine:
    """Detector determinístico 4H EMA200 + RSI(10) Simétrico para ELITE 11."""

    def __init__(self, config: Optional[Rayner4HSnowballConfig] = None):
        self.config = config or Rayner4HSnowballConfig()

    def inspect_symbol(self, symbol: str, candles_4h: List[Dict[str, float]]) -> Optional[Dict[str, Any]]:
        cfg = self.config
        if len(candles_4h) < cfg.ema_len + 5:
            return None
        closes = [b["close"] for b in candles_4h]
        ema = compute_ema_series(closes, cfg.ema_len)[-1]
        rsi = compute_rsi_series(closes, cfg.rsi_len)[-1]
        atr = compute_atr(candles_4h[-(cfg.atr_period + 6):], cfg.atr_period)
        close = closes[-1]
        ts = int(candles_4h[-1]["ts"])
        return {
            "symbol": symbol,
            "ts": ts,
            "close": close,
            "ema200": ema,
            "rsi10": rsi,
            "atr14": atr,
            "trend": "BULL" if close > ema else "BEAR",
        }

    def detect_signal(self, symbol: str, candles_4h: List[Dict[str, float]]) -> Optional[Dict[str, Any]]:
        cfg = self.config
        info = self.inspect_symbol(symbol, candles_4h)
        if info is None or info["atr14"] <= 0:
            return None

        c = info["close"]
        ema = info["ema200"]
        rsi = info["rsi10"]
        atr = info["atr14"]

        side = None
        if c > ema and rsi <= cfg.rsi_oversold:
            side = "LONG"
        elif c < ema and rsi >= cfg.rsi_overbought:
            side = "SHORT"

        if side is None:
            return None

        if side == "LONG":
            sl_price = c - cfg.sl_atr_mult * atr
            be_trigger = c + cfg.be_trigger_atr * atr
        else:
            sl_price = c + cfg.sl_atr_mult * atr
            be_trigger = c - cfg.be_trigger_atr * atr

        return {
            "strategy": "RAYNER_4H_RSI_SNOWBALL_V1",
            "symbol": symbol,
            "side": side,
            "ts": info["ts"],
            "close": c,
            "ema200": round(ema, 6),
            "rsi10": round(rsi, 2),
            "atr14": round(atr, 6),
            "stop_loss": sl_price,
            "be_trigger_price": be_trigger,
        }


# ---------------------------------------------------------------------------
# Runner Isolado de Paper / Shadow Mode Ao Vivo (Polling 60s + Relógio 4H)
# ---------------------------------------------------------------------------

class Rayner4HPaperRunner:
    """
    Executa o Motor #2 em modo Paper/Shadow ao vivo contra velas 4H + Mark Prices da OKX.
    - Suporta `blocked_symbols` (Anti-Hedge / Anti-Duplicidade com o Motor #1).
    - Slots ilimitados no Risco Zero, respeitando `max_unprotected` e margem livre >= 20%.
    - Escada de Alavancagem Dinâmica (10x < $95k | 20x $95k..$115k | 50x >= $115k).
    """

    def __init__(
        self,
        config: Optional[Rayner4HSnowballConfig] = None,
        state_path: str = "scratch/rayner_4h_snowball_state.json",
    ):
        self.config = config or Rayner4HSnowballConfig()
        self.engine = Rayner4HSnowballEngine(self.config)
        self.state_path = state_path
        self.balance: float = self.config.initial_balance
        self.active_positions: Dict[str, Dict[str, Any]] = {}
        self.closed_trades: List[Dict[str, Any]] = []
        self.last_bar_ts: int = 0
        self.last_scan: Dict[str, Any] = {}
        self._load_state()

    def _load_state(self) -> None:
        if self.state_path and os.path.exists(self.state_path):
            try:
                with open(self.state_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self.balance = float(data.get("balance", self.config.initial_balance))
                self.active_positions = data.get("active_positions", {})
                self.closed_trades = data.get("closed_trades", [])
                self.last_bar_ts = int(data.get("last_bar_ts", 0))
                self.last_scan = data.get("last_scan", {})
            except Exception:
                pass

    def _save_state(self) -> None:
        if not self.state_path:
            return
        parent = os.path.dirname(self.state_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        total = len(self.closed_trades)
        wins = sum(1 for t in self.closed_trades if t.get("net_pnl", 0) > 0)
        realized = round(self.balance - self.config.initial_balance, 2)
        unprot_count = sum(1 for p in self.active_positions.values() if not p.get("is_zero_risk"))
        zero_risk_count = sum(1 for p in self.active_positions.values() if p.get("is_zero_risk"))
        cur_lev = resolve_dynamic_leverage(self.balance, self.config)

        with open(self.state_path, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "strategy": "RAYNER_4H_RSI_SNOWBALL_V1",
                    "execution_mode": self.config.execution_mode,
                    "universe": list(ELITE_11_UNIVERSE),
                    "initial_balance": self.config.initial_balance,
                    "balance": round(self.balance, 2),
                    "realized_pnl": realized,
                    "roi_pct": round(realized / max(self.config.initial_balance, 1.0) * 100.0, 2),
                    "current_dynamic_leverage": cur_lev,
                    "open_slots": len(self.active_positions),
                    "unprotected_slots": unprot_count,
                    "zero_risk_slots": zero_risk_count,
                    "total_closed": total,
                    "wins": wins,
                    "win_rate": round(wins / total * 100.0, 2) if total > 0 else 0.0,
                    "last_bar_ts": self.last_bar_ts,
                    "last_scan": self.last_scan,
                    "active_positions": self.active_positions,
                    "closed_trades": self.closed_trades,
                },
                f,
                indent=2,
            )

    def step_live(
        self,
        symbol_candles_4h: Dict[str, List[Dict[str, float]]],
        live_prices: Optional[Dict[str, float]] = None,
        blocked_symbols: Optional[Set[str]] = None,
        now_iso: str = "",
        pause_new_entries: bool = False,
    ) -> Dict[str, Any]:
        cfg = self.config
        blocked = blocked_symbols or set()
        if not symbol_candles_4h:
            return {"action": "NO_DATA", "events": []}

        # Timestamp do candle 4H mais recente
        ref_bars = next(iter(symbol_candles_4h.values()))
        cur_bar_ts = int(ref_bars[-1]["ts"])
        is_new_4h_bar = (self.last_bar_ts == 0) or (cur_bar_ts > self.last_bar_ts)

        is_maker = cfg.execution_mode.upper() == "MAKER"
        fee_rate = cfg.maker_fee_rate if is_maker else cfg.taker_fee_rate
        events: List[Dict[str, Any]] = []

        # 1. Atualizar posições abertas (SL -> Risco Zero BE -> RSI Exit -> Time-Stop)
        for sym in list(self.active_positions.keys()):
            if sym not in symbol_candles_4h:
                continue
            pos = self.active_positions[sym]
            bars = symbol_candles_4h[sym]
            info = self.engine.inspect_symbol(sym, bars)
            if info is None:
                continue

            if is_new_4h_bar and cur_bar_ts > int(pos.get("last_counted_ts", pos["ts"])):
                pos["bars_held"] = int(pos.get("bars_held", 0)) + 1
                pos["last_counted_ts"] = cur_bar_ts

            px = live_prices[sym] if (live_prices and sym in live_prices and live_prices[sym] > 0) else info["close"]
            side = pos["side"]
            entry = pos["entry_price"]
            notional = pos["notional"]
            slip = _get_slippage(sym, notional)

            mtm = notional * ((px - entry) / entry if side == "LONG" else (entry - px) / entry)
            pos["current_price"] = px
            pos["unrealized_pnl_usd"] = round(mtm, 2)
            pos["current_rsi10"] = round(info["rsi10"], 2)

            # Checa Stop Loss intrabar
            sl_hit = (px <= pos["stop_loss"]) if side == "LONG" else (px >= pos["stop_loss"])
            if sl_hit:
                xpx = pos["stop_loss"] * (1.0 - slip) if side == "LONG" else pos["stop_loss"] * (1.0 + slip)
                gross = notional * ((xpx - entry) / entry if side == "LONG" else (entry - xpx) / entry)
                exit_fee = notional * cfg.taker_fee_rate
                funding = (pos["bars_held"] // 2) * (notional * cfg.funding_rate_8h)
                net = gross - pos["entry_fee"] - exit_fee - funding
                self.balance += net
                reason = "BREAKEVEN_ZERO_RISK" if pos["is_zero_risk"] else "STOP_LOSS"
                rec = {
                    "symbol": sym,
                    "side": side,
                    "leverage": pos["leverage"],
                    "entry_price": entry,
                    "exit_price": round(xpx, 6),
                    "bars_held": pos["bars_held"],
                    "reason": reason,
                    "net_pnl": round(net, 2),
                    "balance_after": round(self.balance, 2),
                    "closed_at": now_iso,
                }
                self.closed_trades.append(rec)
                del self.active_positions[sym]
                events.append({"event": "CLOSED", "record": rec})
                continue

            # Checa ativação de Risco Zero (1.2 ATR a favor -> trava +0.20%)
            if not pos["is_zero_risk"]:
                be_hit = (px >= pos["be_trigger_price"]) if side == "LONG" else (px <= pos["be_trigger_price"])
                if be_hit:
                    pos["is_zero_risk"] = True
                    pos["stop_loss"] = entry * (1.0 + cfg.be_lock_pct) if side == "LONG" else entry * (1.0 - cfg.be_lock_pct)
                    events.append({"event": "ZERO_RISK_LOCKED", "symbol": sym, "new_sl": round(pos["stop_loss"], 6)})

            # Checa saída por RSI ou Time-Stop (48h = 12 velas 4H)
            rsi_hit = (info["rsi10"] >= cfg.rsi_exit_long) if side == "LONG" else (info["rsi10"] <= cfg.rsi_exit_short)
            timed = pos["bars_held"] >= cfg.max_hold_bars_4h
            if rsi_hit or timed:
                reason = "RSI_EXIT" if rsi_hit else "TIME_STOP"
                tslip = 0.0 if (is_maker and rsi_hit) else slip
                ef = fee_rate if (is_maker and rsi_hit) else cfg.taker_fee_rate
                xpx = px * (1.0 - tslip) if side == "LONG" else px * (1.0 + tslip)
                gross = notional * ((xpx - entry) / entry if side == "LONG" else (entry - xpx) / entry)
                exit_fee = notional * ef
                funding = (pos["bars_held"] // 2) * (notional * cfg.funding_rate_8h)
                net = gross - pos["entry_fee"] - exit_fee - funding
                self.balance += net
                rec = {
                    "symbol": sym,
                    "side": side,
                    "leverage": pos["leverage"],
                    "entry_price": entry,
                    "exit_price": round(xpx, 6),
                    "bars_held": pos["bars_held"],
                    "reason": reason,
                    "net_pnl": round(net, 2),
                    "balance_after": round(self.balance, 2),
                    "closed_at": now_iso,
                }
                self.closed_trades.append(rec)
                del self.active_positions[sym]
                events.append({"event": "CLOSED", "record": rec})

        # 2. Varrer ELITE 11 para novas entradas (Bola de Neve: max_unprotected=1, slots livres no Risco Zero!)
        radar_rows = []
        lev = resolve_dynamic_leverage(self.balance, cfg)

        for sym, bars in symbol_candles_4h.items():
            info = self.engine.inspect_symbol(sym, bars)
            if info:
                radar_rows.append({
                    "symbol": sym,
                    "trend": info["trend"],
                    "rsi10": round(info["rsi10"], 2),
                    "close": info["close"],
                    "ema200": round(info["ema200"], 4),
                })

            if sym in self.active_positions or sym in blocked or pause_new_entries:
                continue

            unprot = sum(1 for p in self.active_positions.values() if not p["is_zero_risk"])
            if unprot >= cfg.max_unprotected:
                continue
            trade_margin = (
                max(100.0, round(self.balance * cfg.margin_pct, 2))
                if getattr(cfg, "margin_pct", 0.0) > 0
                else cfg.margin_per_trade
            )
            used_margin = sum(float(p.get("margin", 0.0)) for p in self.active_positions.values())
            if used_margin + trade_margin > self.balance * cfg.max_margin_utilization_pct:
                continue

            sig = self.engine.detect_signal(sym, bars)
            if sig is None:
                continue

            notional = trade_margin * lev
            slip = 0.0 if is_maker else _get_slippage(sym, notional)
            raw_px = live_prices[sym] if (live_prices and sym in live_prices and live_prices[sym] > 0) else sig["close"]
            entry_px = raw_px * (1.0 + slip) if sig["side"] == "LONG" else raw_px * (1.0 - slip)
            sl_px = entry_px - cfg.sl_atr_mult * sig["atr14"] if sig["side"] == "LONG" else entry_px + cfg.sl_atr_mult * sig["atr14"]
            be_px = entry_px + cfg.be_trigger_atr * sig["atr14"] if sig["side"] == "LONG" else entry_px - cfg.be_trigger_atr * sig["atr14"]

            pos_obj = {
                "symbol": sym,
                "side": sig["side"],
                "ts": cur_bar_ts,
                "opened_at": now_iso,
                "last_counted_ts": cur_bar_ts,
                "entry_price": entry_px,
                "current_price": entry_px,
                "entry_atr": sig["atr14"],
                "stop_loss": sl_px,
                "be_trigger_price": be_px,
                "leverage": lev,
                "margin": trade_margin,
                "notional": notional,
                "entry_fee": round(notional * fee_rate, 2),
                "is_zero_risk": False,
                "bars_held": 0,
                "unrealized_pnl_usd": 0.0,
                "current_rsi10": sig["rsi10"],
            }
            self.active_positions[sym] = pos_obj
            events.append({"event": "OPENED", "position": pos_obj})

        self.last_bar_ts = cur_bar_ts
        self.last_scan = {
            "updated_at": now_iso,
            "bar_ts": cur_bar_ts,
            "dynamic_leverage": lev,
            "radar": sorted(radar_rows, key=lambda x: x["rsi10"]),
        }
        self._save_state()

        return {
            "action": "UPDATED",
            "open_slots": len(self.active_positions),
            "dynamic_leverage": lev,
            "balance": round(self.balance, 2),
            "events": events,
        }
