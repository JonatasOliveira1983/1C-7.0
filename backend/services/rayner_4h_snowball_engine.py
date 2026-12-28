# -*- coding: utf-8 -*-
"""
Rayner4HSnowballEngine (V239 — Motor B3 Turtle 40 • Explosão 4H • ELITE 11 • Risk-Based Sizing)
===============================================================================================
Auditado em 4 ANOS REAIS da OKX (2023 Lateral, 2024 Bull, 2025 Misto, 2026 Bear — 99.446 velas 4H,
699 trades reais, PF 1.45, +435% em $20k / +427% em $100k, Estresse 2x +243% com PF 1.31):

  - Universo Curado (ELITE 11):
      BTC, ETH, SOL, XRP, BNB, DOGE, AVAX, LINK, ARB, SUI, LTC
  - Sinal de Explosão / Tendência 4H (B3 Turtle 40):
      * Filtro Anti-Esticado: (High - Low) / ATR(14) <= 3.0
      * LONG : Close > Máxima(40 velas 4H) AND Close > EMA(50) AND EMA(50) > EMA(200)
      * SHORT: Close < Mínima(40 velas 4H) AND Close < EMA(50) AND EMA(50) < EMA(200)
  - Dimensionamento por Risco Fixo (Risk-Based Sizing):
      * Cada trade arrisca exatamente 2.0% da banca no Stop Loss (2.5 ATR).
      * Teto de Liquidez Real OKX por Tier:
          T1 (BTC, ETH): $3,000,000 | T2 (SOL, XRP, BNB, DOGE): $1,200,000 | T3 (demais): $500,000
      * Cap individual de nocional <= 1.5x o saldo atual; margem alocada em 10x mantendo >= 25% livre.
  - Gestão de Saídas & Bola de Neve (Risco Zero + Trailing sem Teto):
      * Stop Loss inicial: 2.5 * ATR(14)
      * Risco Zero (Breakeven): ativa em +1.8 * ATR(14) -> trava SL em +0.20% (mediana ~16h)
      * Trailing Stop: após Risco Zero, acompanha o extremo da posição com 3.0 * ATR(14) sem teto!
      * Expansão Bola de Neve: máx. 2 ordens em risco ativo (`max_unprotected = 2`, 4% risco total)
        + slots ILIMITADOS no Risco Zero (chegou a surfar até 10 moedas juntas em tendências fortes).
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

TIER1_SYMBOLS = {"BTC-USDT-SWAP", "ETH-USDT-SWAP"}
TIER2_SYMBOLS = {"SOL-USDT-SWAP", "XRP-USDT-SWAP", "BNB-USDT-SWAP", "DOGE-USDT-SWAP"}

TIER_MAX_NOTIONAL_USD: Dict[str, float] = {
    "BTC-USDT-SWAP": 3_000_000.0,
    "ETH-USDT-SWAP": 3_000_000.0,
    "SOL-USDT-SWAP": 1_200_000.0,
    "XRP-USDT-SWAP": 1_200_000.0,
    "BNB-USDT-SWAP": 1_200_000.0,
    "DOGE-USDT-SWAP": 1_200_000.0,
    "AVAX-USDT-SWAP": 500_000.0,
    "LINK-USDT-SWAP": 500_000.0,
    "ARB-USDT-SWAP": 500_000.0,
    "SUI-USDT-SWAP": 500_000.0,
    "LTC-USDT-SWAP": 500_000.0,
}


def get_tier_max_notional(symbol: str) -> float:
    return TIER_MAX_NOTIONAL_USD.get(symbol, 500_000.0)


@dataclass
class Rayner4HSnowballConfig:
    # Capital & Risk-Based Sizing (V239: Banca $20k, 2.0% risco/trade, 2 riscos + ZR ilimitado)
    initial_balance: float = 20_000.0
    risk_per_trade_pct: float = 0.02          # 2.0% da banca arriscado no Stop Loss (2.5 ATR)
    max_notional_equity_mult: float = 1.5     # nocional individual <= 1.5x saldo
    account_leverage: float = 10.0            # alavancagem de margem institucional (10x)
    max_margin_utilization_pct: float = 0.75  # mantém >= 25% colateral livre na OKX
    max_unprotected: int = 2                  # máx. 2 ordens em risco vivo (4% risco total)
    execution_mode: str = "TAKER"             # "TAKER" conservador (ou "MAKER")

    # Campos mantidos por compatibilidade com rotas/testes legados
    margin_per_trade: float = 2_000.0
    margin_pct: float = 0.10
    defensive_threshold_pct: float = 0.90
    cushion_threshold_pct: float = 1.15
    leverage_defensive: float = 5.0
    leverage_base: float = 10.0
    leverage_boost: float = 10.0

    # Parâmetros 4H Validados nos 4 Anos (2023-2026) — B3 Turtle 40
    donchian_len: int = 40                    # rompimento 40 velas 4H (6,7 dias)
    ema_fast_len: int = 50
    ema_len: int = 200
    rsi_len: int = 10
    atr_period: int = 14
    max_candle_atr_mult: float = 3.0          # filtro anti-esticado
    sl_atr_mult: float = 2.5                  # Stop Loss inicial estrutural
    be_trigger_atr: float = 1.8               # Risco Zero ativa em +1.8 ATR (~16h mediana)
    trailing_atr_mult: float = 3.0            # Trailing Stop sem teto após Risco Zero
    be_lock_pct: float = 0.0020               # +0.20% trava taxas + lucro mínimo

    # Fricção Real OKX
    taker_fee_rate: float = 0.0005
    maker_fee_rate: float = 0.0002
    funding_rate_8h: float = 0.00005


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
    """Na V239 o dimensionamento é por Risco Fixo (2%/trade) com alavancagem de conta 10x (5x em defesa <90%)."""
    if balance < cfg.initial_balance * cfg.defensive_threshold_pct:
        return cfg.leverage_defensive
    return cfg.account_leverage


def compute_risk_sized_notional(
    balance: float,
    entry_price: float,
    atr14: float,
    symbol: str,
    cfg: Rayner4HSnowballConfig,
) -> Tuple[float, float, float]:
    """Retorna (notional_usd, margin_usd, risk_usd) respeitando Risk-Based Sizing + Tier Cap OKX."""
    sl_dist_pct = (cfg.sl_atr_mult * atr14) / max(entry_price, 1e-9)
    if sl_dist_pct <= 0.002:
        return 0.0, 0.0, 0.0
    risk_usd = balance * cfg.risk_per_trade_pct
    raw_notional = risk_usd / sl_dist_pct
    tier_cap = get_tier_max_notional(symbol)
    notional = min(raw_notional, tier_cap, balance * cfg.max_notional_equity_mult)
    lev = resolve_dynamic_leverage(balance, cfg)
    margin = round(notional / max(lev, 1.0), 2)
    actual_risk = round(notional * sl_dist_pct, 2)
    return round(notional, 2), margin, actual_risk


def _get_slippage(symbol: str, notional: float) -> float:
    if symbol in TIER1_SYMBOLS:
        return 0.00025 if notional < 1_000_000 else 0.00045
    if symbol in TIER2_SYMBOLS:
        return 0.00050 if notional < 500_000 else 0.00080
    return 0.00075 if notional < 300_000 else 0.00110


# ---------------------------------------------------------------------------
# Motor Detector de Sinais 4H (B3 Turtle 40 — Explosão & Tendência)
# ---------------------------------------------------------------------------

class Rayner4HSnowballEngine:
    """Detector determinístico 4H Donchian(40) + EMA(50/200) + Anti-Esticado para ELITE 11."""

    def __init__(self, config: Optional[Rayner4HSnowballConfig] = None):
        self.config = config or Rayner4HSnowballConfig()

    def inspect_symbol(self, symbol: str, candles_4h: List[Dict[str, float]]) -> Optional[Dict[str, Any]]:
        cfg = self.config
        min_bars = max(cfg.ema_len, cfg.donchian_len) + 5
        if len(candles_4h) < min_bars:
            return None

        closes = [b["close"] for b in candles_4h]
        ema50 = compute_ema_series(closes, cfg.ema_fast_len)[-1]
        ema200 = compute_ema_series(closes, cfg.ema_len)[-1]
        rsi = compute_rsi_series(closes, cfg.rsi_len)[-1]
        atr = compute_atr(candles_4h[-(cfg.atr_period + 6):], cfg.atr_period)

        # Canal Donchian das 40 velas ANTERIORES (exclui a vela atual)
        prev_window = candles_4h[-(cfg.donchian_len + 1):-1]
        hh40 = max(b["high"] for b in prev_window)
        ll40 = min(b["low"] for b in prev_window)

        cur = candles_4h[-1]
        close = float(cur["close"])
        candle_range_atr = (float(cur["high"]) - float(cur["low"])) / atr if atr > 0 else 0.0
        ts = int(cur["ts"])

        if close > ema50 and ema50 > ema200:
            trend = "BULL"
            dist_breakout_pct = max(0.0, ((hh40 - close) / max(close, 1e-9)) * 100.0)
        elif close < ema50 and ema50 < ema200:
            trend = "BEAR"
            dist_breakout_pct = max(0.0, ((close - ll40) / max(close, 1e-9)) * 100.0)
        else:
            trend = "NEUTRAL"
            d_up = max(0.0, ((hh40 - close) / max(close, 1e-9)) * 100.0)
            d_dn = max(0.0, ((close - ll40) / max(close, 1e-9)) * 100.0)
            dist_breakout_pct = min(d_up, d_dn)

        return {
            "symbol": symbol,
            "ts": ts,
            "close": close,
            "high": float(cur["high"]),
            "low": float(cur["low"]),
            "ema50": ema50,
            "ema200": ema200,
            "hh40": hh40,
            "ll40": ll40,
            "dist_breakout_pct": round(dist_breakout_pct, 2),
            "candle_range_atr": round(candle_range_atr, 2),
            "rsi10": rsi,
            "atr14": atr,
            "trend": trend,
            "tier_cap_usd": get_tier_max_notional(symbol),
        }

    def detect_signal(self, symbol: str, candles_4h: List[Dict[str, float]]) -> Optional[Dict[str, Any]]:
        cfg = self.config
        info = self.inspect_symbol(symbol, candles_4h)
        if info is None or info["atr14"] <= 0:
            return None

        # Filtro Anti-Esticado: não entra se a vela de rompimento já for > 3.0 ATR
        if info["candle_range_atr"] > cfg.max_candle_atr_mult:
            return None

        c = info["close"]
        ema50 = info["ema50"]
        ema200 = info["ema200"]
        hh40 = info["hh40"]
        ll40 = info["ll40"]
        atr = info["atr14"]

        side = None
        if c > hh40 and c > ema50 and ema50 > ema200:
            side = "LONG"
        elif c < ll40 and c < ema50 and ema50 < ema200:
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
            "strategy": "TURTLE_40_4H_SNOWBALL_V239",
            "symbol": symbol,
            "side": side,
            "ts": info["ts"],
            "close": c,
            "ema50": round(ema50, 6),
            "ema200": round(ema200, 6),
            "hh40": round(hh40, 6),
            "ll40": round(ll40, 6),
            "rsi10": round(info["rsi10"], 2),
            "atr14": round(atr, 6),
            "stop_loss": sl_price,
            "be_trigger_price": be_trigger,
        }


# ---------------------------------------------------------------------------
# Runner Isolado de Paper / Shadow Mode Ao Vivo (Polling 60s + Relógio 4H)
# ---------------------------------------------------------------------------

class Rayner4HPaperRunner:
    """
    Executa o Motor V239 (B3 Turtle 40) em modo Paper/Shadow ao vivo contra velas 4H + Mark Prices OKX.
    - Risk-Based Sizing (2.0%/trade no SL 2.5 ATR) + Teto de Liquidez por Tier OKX.
    - Máx. 2 ordens em risco ativo (`max_unprotected = 2`) + slots ILIMITADOS no Risco Zero.
    - Risco Zero em 1.8 ATR (+0.20%) -> Trailing Stop 3.0 ATR sem teto.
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
                    "strategy": "TURTLE_40_4H_SNOWBALL_V239",
                    "execution_mode": self.config.execution_mode,
                    "universe": list(ELITE_11_UNIVERSE),
                    "initial_balance": self.config.initial_balance,
                    "balance": round(self.balance, 2),
                    "realized_pnl": realized,
                    "roi_pct": round(realized / max(self.config.initial_balance, 1.0) * 100.0, 2),
                    "current_dynamic_leverage": cur_lev,
                    "risk_per_trade_pct": self.config.risk_per_trade_pct,
                    "max_unprotected": self.config.max_unprotected,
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

        ref_bars = next(iter(symbol_candles_4h.values()))
        cur_bar_ts = int(ref_bars[-1]["ts"])
        is_new_4h_bar = (self.last_bar_ts == 0) or (cur_bar_ts > self.last_bar_ts)

        is_maker = cfg.execution_mode.upper() == "MAKER"
        fee_rate = cfg.maker_fee_rate if is_maker else cfg.taker_fee_rate
        events: List[Dict[str, Any]] = []

        # 1. Atualizar posições abertas (SL -> Risco Zero BE 1.8 ATR -> Trailing Stop 3.0 ATR sem teto)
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

            # Atualiza extremo atingido pela posição (para o Trailing Stop 3.0 ATR)
            best_px = float(pos.get("best_price", entry))
            if side == "LONG" and px > best_px:
                best_px = px
            elif side == "SHORT" and px < best_px:
                best_px = px
            pos["best_price"] = best_px

            # Checa Stop Loss / Trailing Stop intrabar
            sl_hit = (px <= pos["stop_loss"]) if side == "LONG" else (px >= pos["stop_loss"])
            if sl_hit:
                xpx = pos["stop_loss"] * (1.0 - slip) if side == "LONG" else pos["stop_loss"] * (1.0 + slip)
                gross = notional * ((xpx - entry) / entry if side == "LONG" else (entry - xpx) / entry)
                exit_fee = notional * cfg.taker_fee_rate
                funding = (pos["bars_held"] // 2) * (notional * cfg.funding_rate_8h)
                net = gross - pos["entry_fee"] - exit_fee - funding
                self.balance += net
                if pos["is_zero_risk"]:
                    reason = "TRAILING_PROFIT_3ATR" if net > 0 else "BREAKEVEN_ZERO_RISK"
                else:
                    reason = "STOP_LOSS_2_5ATR"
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

            # Checa ativação de Risco Zero (1.8 ATR a favor -> trava +0.20%)
            if not pos["is_zero_risk"]:
                be_hit = (px >= pos["be_trigger_price"]) if side == "LONG" else (px <= pos["be_trigger_price"])
                if be_hit:
                    pos["is_zero_risk"] = True
                    be_sl = entry * (1.0 + cfg.be_lock_pct) if side == "LONG" else entry * (1.0 - cfg.be_lock_pct)
                    pos["stop_loss"] = max(pos["stop_loss"], be_sl) if side == "LONG" else min(pos["stop_loss"], be_sl)
                    events.append({"event": "ZERO_RISK_LOCKED", "symbol": sym, "new_sl": round(pos["stop_loss"], 6)})

            # Trailing Stop de 3.0 ATR sem teto após ativar Risco Zero
            if pos["is_zero_risk"] and info["atr14"] > 0:
                tr_sl = (best_px - cfg.trailing_atr_mult * info["atr14"]) if side == "LONG" else (best_px + cfg.trailing_atr_mult * info["atr14"])
                if side == "LONG" and tr_sl > pos["stop_loss"]:
                    pos["stop_loss"] = tr_sl
                elif side == "SHORT" and tr_sl < pos["stop_loss"]:
                    pos["stop_loss"] = tr_sl

        # 2. Varrer ELITE 11 para novas explosões (Bola de Neve: max_unprotected=2, slots livres no Risco Zero!)
        radar_rows = []
        lev = resolve_dynamic_leverage(self.balance, cfg)

        for sym, bars in symbol_candles_4h.items():
            info = self.engine.inspect_symbol(sym, bars)
            if info:
                radar_rows.append({
                    "symbol": sym,
                    "trend": info["trend"],
                    "close": info["close"],
                    "ema50": round(info["ema50"], 4),
                    "ema200": round(info["ema200"], 4),
                    "hh40": round(info["hh40"], 4),
                    "ll40": round(info["ll40"], 4),
                    "dist_breakout_pct": info["dist_breakout_pct"],
                    "rsi10": round(info["rsi10"], 2),
                    "atr14": round(info["atr14"], 6),
                    "tier_cap_usd": info["tier_cap_usd"],
                })

            if sym in self.active_positions or sym in blocked or pause_new_entries:
                continue

            unprot = sum(1 for p in self.active_positions.values() if not p["is_zero_risk"])
            if unprot >= cfg.max_unprotected:
                continue

            sig = self.engine.detect_signal(sym, bars)
            if sig is None:
                continue

            raw_px = live_prices[sym] if (live_prices and sym in live_prices and live_prices[sym] > 0) else sig["close"]
            notional, trade_margin, actual_risk = compute_risk_sized_notional(
                self.balance, raw_px, sig["atr14"], sym, cfg
            )
            if trade_margin < 50.0 or notional <= 0:
                continue

            used_margin = sum(float(p.get("margin", 0.0)) for p in self.active_positions.values())
            if used_margin + trade_margin > self.balance * cfg.max_margin_utilization_pct:
                continue

            slip = 0.0 if is_maker else _get_slippage(sym, notional)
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
                "best_price": entry_px,
                "entry_atr": sig["atr14"],
                "stop_loss": sl_px,
                "be_trigger_price": be_px,
                "leverage": lev,
                "margin": trade_margin,
                "notional": notional,
                "risk_usd": actual_risk,
                "tier_cap_usd": get_tier_max_notional(sym),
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
            "radar": sorted(radar_rows, key=lambda x: x["dist_breakout_pct"]),
        }
        self._save_state()

        return {
            "action": "UPDATED",
            "open_slots": len(self.active_positions),
            "dynamic_leverage": lev,
            "balance": round(self.balance, 2),
            "events": events,
        }
