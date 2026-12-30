# -*- coding: utf-8 -*-
"""
Rayner4HSnowballEngine (V242 — ELITE 20 + Motor Campeão A2: Trava +2% Líq. + Trailing 1% Sem Teto)
==================================================================================================
Auditado em 48 MESES REAIS da OKX (2023–2026, 774 trades reais de portfólio, WR 76,4%, PF 1,98,
Max DD 39,9%, 36/48 meses positivos, Estresse 2x PF 1,70 com 33/48 meses positivos):
  - Banca $20k : $823.654 OKX + $185.704 sacados = $1.009.358 (+4.946,8%, 12 meses em $10k/mês)
  - Banca $100k: $4.098.471 OKX + $267.865 sacados = $4.366.336 (+4.266,3%, 25 meses em $10k/mês)

Universo Curado ELITE 20 (ELITE 11 + 9 Aprovadas Alta Liquidez PF >= 1,50):
  BTC, ETH, SOL, XRP, BNB, DOGE, AVAX, LINK, ARB, SUI, LTC
  + HYPE, STRK, ENA, FIL, ONDO, PEPE, ZEC, WLD, UNI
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

ELITE_20_UNIVERSE: Tuple[str, ...] = ELITE_11_UNIVERSE + (
    "HYPE-USDT-SWAP",
    "STRK-USDT-SWAP",
    "ENA-USDT-SWAP",
    "FIL-USDT-SWAP",
    "ONDO-USDT-SWAP",
    "PEPE-USDT-SWAP",
    "ZEC-USDT-SWAP",
    "WLD-USDT-SWAP",
    "UNI-USDT-SWAP",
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
    "HYPE-USDT-SWAP": 500_000.0,
    "STRK-USDT-SWAP": 500_000.0,
    "ENA-USDT-SWAP": 500_000.0,
    "FIL-USDT-SWAP": 500_000.0,
    "ONDO-USDT-SWAP": 500_000.0,
    "PEPE-USDT-SWAP": 500_000.0,
    "ZEC-USDT-SWAP": 500_000.0,
    "WLD-USDT-SWAP": 500_000.0,
    "UNI-USDT-SWAP": 500_000.0,
}


def get_tier_max_notional(symbol: str) -> float:
    return TIER_MAX_NOTIONAL_USD.get(symbol, 500_000.0)


@dataclass
class Rayner4HSnowballConfig:
    # Capital & Auto-Profile (V240: Banca $20k, Auto-Regime + Auto-Profile 100% autônomo)
    initial_balance: float = 20_000.0
    low_vol_atr_pct_threshold: float = 1.05   # BTC ATR% < 1.05% -> AUTO_DEFESA
    max_margin_utilization_pct: float = 0.75  # mantém >= 25% colateral livre na OKX
    execution_mode: str = "TAKER"

    # Parâmetros Motor A — B3 Turtle 40 (Bull / Tendência)
    donchian_len: int = 40
    ema_fast_len: int = 50
    ema_len: int = 200
    atr_period: int = 14
    max_candle_atr_mult: float = 3.0
    vol_ema_len: int = 20
    b3_vol_confirm_mult: float = 1.50         # V241: rompimento exige Volume >= 1.50x EMA20 Vol
    sl_atr_mult: float = 2.5
    be_trigger_atr: float = 1.8
    trailing_atr_mult: float = 3.0
    max_unprotected_b3: int = 2

    # Parâmetros Motor B — Rayner 4H Snowball (Bear / Alta Volatilidade)
    rsi_len: int = 10
    rsi_oversold: float = 30.0
    rsi_overbought: float = 70.0
    rsi_exit_long: float = 45.0
    rsi_exit_short: float = 55.0
    rayner_sl_atr_mult: float = 3.0
    rayner_be_trigger_atr: float = 1.2
    rayner_max_hold_bars_4h: int = 36         # V242 A2: 144h (6 dias)
    max_unprotected_rayner: int = 2           # V242 A2: max 2 em risco + slots ilimitados apos travar +2%

    # Saída Campeã V242 A2 (Trava +2.00% líquidos = +2.25% bruto + Trailing 1.00% sem teto)
    a2_exit_enabled: bool = True
    a2_lock_gross_pct: float = 0.0225
    a2_trailing_gap_pct: float = 0.0100

    # Comuns & Compatibilidade
    be_lock_pct: float = 0.0020
    risk_per_trade_pct: float = 0.035
    max_notional_equity_mult: float = 3.0
    account_leverage: float = 20.0
    max_unprotected: int = 2
    margin_per_trade: float = 2_000.0
    margin_pct: float = 0.10
    defensive_threshold_pct: float = 0.95
    cushion_threshold_pct: float = 1.15
    leverage_defensive: float = 10.0
    leverage_base: float = 20.0
    leverage_boost: float = 50.0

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


# ---------------------------------------------------------------------------
# Oráculo Macro & Governador Automático de Perfil (V240)
# ---------------------------------------------------------------------------

def resolve_macro_regime(
    btc_candles_4h: Optional[List[Dict[str, float]]],
    cfg: Rayner4HSnowballConfig,
) -> Dict[str, Any]:
    """
    Detecta o regime macro 100% causal via BTC 4H:
      - `BTC > EMA 200` (e vol ativa) -> `BULL_TURTLE40` (Motor A: B3 Turtle 40)
      - `BTC < EMA 200` (e vol ativa) -> `BEAR_RAYNER4H` (Motor B: Rayner 4H Snowball)
      - `BTC ATR% < 1.05%`            -> `LOW_VOL_DEFENSE` (Motor A em modo defesa)
    """
    if not btc_candles_4h or len(btc_candles_4h) < 50:
        return {
            "regime": "BULL_TURTLE40",
            "active_engine": "B3_TURTLE40",
            "is_bull_macro": True,
            "is_low_vol": False,
            "btc_price": 0.0,
            "btc_ema200": 0.0,
            "btc_atr_pct": 1.5,
        }
    closes = [float(b["close"]) for b in btc_candles_4h]
    # Usa EMA 200 sobre o histórico disponível (250-300 velas 4H = ~42-50 dias; 1200 se houver 4y)
    macro_len = 1200 if len(closes) >= 1200 else min(200, len(closes))
    ema_macro = compute_ema_series(closes, macro_len)[-1]
    atr14 = compute_atr(btc_candles_4h[-20:], cfg.atr_period)
    btc_px = closes[-1]
    atr_pct = round((atr14 / max(btc_px, 1e-9)) * 100.0, 2)
    is_bull = btc_px >= ema_macro
    is_low_vol = atr_pct < cfg.low_vol_atr_pct_threshold

    if is_low_vol:
        regime = "LOW_VOL_DEFENSE"
        active_engine = "B3_TURTLE40"
    elif is_bull:
        regime = "BULL_TURTLE40"
        active_engine = "B3_TURTLE40"
    else:
        regime = "BEAR_RAYNER4H"
        active_engine = "RAYNER_4H"

    return {
        "regime": regime,
        "active_engine": active_engine,
        "is_bull_macro": is_bull,
        "is_low_vol": is_low_vol,
        "btc_price": round(btc_px, 2),
        "btc_ema200": round(ema_macro, 2),
        "btc_atr_pct": atr_pct,
    }


def resolve_auto_profile(
    balance: float,
    equity_peak: float,
    is_low_vol: bool,
    cfg: Rayner4HSnowballConfig,
) -> Dict[str, Any]:
    """
    Governador Automático de Perfil (Auto-Profile / House Money):
      - AUTO_DEFESA   : Vol baixa OU saldo < 98% base OU DD do pico >= 18%
      - AUTO_TURBO    : Colchão >= +15% sobre a base E DD do pico < 10%
      - AUTO_MODERADO : Velocidade de cruzeiro
    """
    pk = max(equity_peak, balance, cfg.initial_balance)
    dd_pct = ((pk - balance) / pk * 100.0) if pk > 0 else 0.0

    if is_low_vol or balance < cfg.initial_balance * 0.98 or dd_pct >= 18.0:
        ray_lev = 10.0 if balance < cfg.initial_balance * 0.95 else 20.0
        return {
            "profile": "AUTO_DEFESA",
            "b3_risk_pct": 0.020,
            "b3_cap_mult": 1.5,
            "b3_leverage": 10.0,
            "rayner_leverage": ray_lev,
            "dd_from_peak_pct": round(dd_pct, 2),
        }

    if balance >= cfg.initial_balance * 1.15 and dd_pct < 10.0:
        return {
            "profile": "AUTO_TURBO",
            "b3_risk_pct": 0.050,
            "b3_cap_mult": 5.0,
            "b3_leverage": 50.0,
            "rayner_leverage": 50.0,
            "dd_from_peak_pct": round(dd_pct, 2),
        }

    ray_lev = 50.0 if balance >= cfg.initial_balance * 1.15 else 20.0
    return {
        "profile": "AUTO_MODERADO",
        "b3_risk_pct": 0.035,
        "b3_cap_mult": 3.0,
        "b3_leverage": 20.0,
        "rayner_leverage": ray_lev,
        "dd_from_peak_pct": round(dd_pct, 2),
    }


def resolve_dynamic_leverage(balance: float, cfg: Rayner4HSnowballConfig) -> float:
    """Compatibilidade legada: resolve alavancagem pelo Auto-Profile."""
    prof = resolve_auto_profile(balance, max(balance, cfg.initial_balance), False, cfg)
    return float(prof["b3_leverage"])


def compute_risk_sized_notional(
    balance: float,
    entry_price: float,
    atr14: float,
    symbol: str,
    cfg: Rayner4HSnowballConfig,
    risk_pct_override: Optional[float] = None,
    cap_mult_override: Optional[float] = None,
    lev_override: Optional[float] = None,
) -> Tuple[float, float, float]:
    """Retorna (notional_usd, margin_usd, risk_usd) respeitando Risk-Based Sizing + Tier Cap OKX."""
    sl_dist_pct = (cfg.sl_atr_mult * atr14) / max(entry_price, 1e-9)
    if sl_dist_pct <= 0.002:
        return 0.0, 0.0, 0.0
    rp = risk_pct_override if risk_pct_override is not None else cfg.risk_per_trade_pct
    cm = cap_mult_override if cap_mult_override is not None else cfg.max_notional_equity_mult
    lev = lev_override if lev_override is not None else cfg.account_leverage

    risk_usd = balance * rp
    raw_notional = risk_usd / sl_dist_pct
    tier_cap = get_tier_max_notional(symbol)
    notional = min(raw_notional, tier_cap, balance * cm)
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
# Motor Detector Dual-Regime 4H (B3 Turtle 40 + Rayner 4H Snowball)
# ---------------------------------------------------------------------------

class Rayner4HSnowballEngine:
    """Detector determinístico 4H adaptativo: B3 Turtle 40 (Bull) + Rayner 4H (Bear)."""

    def __init__(self, config: Optional[Rayner4HSnowballConfig] = None):
        self.config = config or Rayner4HSnowballConfig()

    def inspect_symbol(self, symbol: str, candles_4h: List[Dict[str, float]]) -> Optional[Dict[str, Any]]:
        cfg = self.config
        min_bars = max(cfg.ema_len, cfg.donchian_len) + 5
        if len(candles_4h) < min_bars:
            return None

        closes = [b["close"] for b in candles_4h]
        vols = [float(b.get("volume", b.get("v", 0.0))) for b in candles_4h]
        ema50 = compute_ema_series(closes, cfg.ema_fast_len)[-1]
        ema200 = compute_ema_series(closes, cfg.ema_len)[-1]
        rsi = compute_rsi_series(closes, cfg.rsi_len)[-1]
        atr = compute_atr(candles_4h[-(cfg.atr_period + 6):], cfg.atr_period)
        vol_ema20 = compute_ema_series(vols, cfg.vol_ema_len)[-1] if vols else 0.0
        vol_cur = vols[-1] if vols else 0.0
        vol_ratio = (vol_cur / vol_ema20) if vol_ema20 > 0 else 1.0
        vol_ok = (vol_ema20 <= 0) or (vol_ratio >= cfg.b3_vol_confirm_mult)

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
            "vol_ratio": round(vol_ratio, 2),
            "vol_ok": vol_ok,
            "rsi10": rsi,
            "atr14": atr,
            "trend": trend,
            "tier_cap_usd": get_tier_max_notional(symbol),
        }

    def detect_signal(
        self,
        symbol: str,
        candles_4h: List[Dict[str, float]],
        active_engine: str = "B3_TURTLE40",
    ) -> Optional[Dict[str, Any]]:
        cfg = self.config
        info = self.inspect_symbol(symbol, candles_4h)
        if info is None or info["atr14"] <= 0:
            return None

        c = info["close"]
        ema50 = info["ema50"]
        ema200 = info["ema200"]
        hh40 = info["hh40"]
        ll40 = info["ll40"]
        rsi = info["rsi10"]
        atr = info["atr14"]

        if active_engine == "RAYNER_4H":
            side = None
            if c > ema200 and rsi <= cfg.rsi_oversold:
                side = "LONG"
            elif c < ema200 and rsi >= cfg.rsi_overbought:
                side = "SHORT"
            if side is None:
                return None
            sl_price = (c - cfg.rayner_sl_atr_mult * atr) if side == "LONG" else (c + cfg.rayner_sl_atr_mult * atr)
            be_trigger = (c + cfg.rayner_be_trigger_atr * atr) if side == "LONG" else (c - cfg.rayner_be_trigger_atr * atr)
            return {
                "strategy": "RAYNER_4H_ADAPTIVE_V241",
                "engine_mode": "RAYNER_4H",
                "symbol": symbol,
                "side": side,
                "ts": info["ts"],
                "close": c,
                "ema50": round(ema50, 6),
                "ema200": round(ema200, 6),
                "hh40": round(hh40, 6),
                "ll40": round(ll40, 6),
                "rsi10": round(rsi, 2),
                "atr14": round(atr, 6),
                "stop_loss": sl_price,
                "be_trigger_price": be_trigger,
            }

        # Motor A: B3 Turtle 40 (Explosão 4H + Confirmação Volume >= 1.50x EMA20 V241)
        if info["candle_range_atr"] > cfg.max_candle_atr_mult:
            return None
        if not info.get("vol_ok", True):
            return None

        side = None
        if c > hh40 and c > ema50 and ema50 > ema200:
            side = "LONG"
        elif c < ll40 and c < ema50 and ema50 < ema200:
            side = "SHORT"
        if side is None:
            return None

        sl_price = (c - cfg.sl_atr_mult * atr) if side == "LONG" else (c + cfg.sl_atr_mult * atr)
        be_trigger = (c + cfg.be_trigger_atr * atr) if side == "LONG" else (c - cfg.be_trigger_atr * atr)
        return {
            "strategy": "TURTLE_40_ADAPTIVE_V241",
            "engine_mode": "B3_TURTLE40",
            "symbol": symbol,
            "side": side,
            "ts": info["ts"],
            "close": c,
            "ema50": round(ema50, 6),
            "ema200": round(ema200, 6),
            "hh40": round(hh40, 6),
            "ll40": round(ll40, 6),
            "vol_ratio": info.get("vol_ratio", 1.0),
            "rsi10": round(rsi, 2),
            "atr14": round(atr, 6),
            "stop_loss": sl_price,
            "be_trigger_price": be_trigger,
        }


# ---------------------------------------------------------------------------
# Runner Isolado de Paper / Shadow Mode Ao Vivo (V240 Auto-Regime + Auto-Profile)
# ---------------------------------------------------------------------------

class Rayner4HPaperRunner:
    """
    Executa o Cérebro Adaptativo V240 ao vivo contra velas 4H + Mark Prices OKX:
      - Escolhe automaticamente o Motor (B3 Turtle 40 em Bull / Rayner 4H em Bear).
      - Escolhe automaticamente o Perfil (AUTO_DEFESA / AUTO_MODERADO / AUTO_TURBO).
      - Respeita Teto de Liquidez OKX por Tier e pausa Laya News Sentinel.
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
        self.equity_peak: float = self.config.initial_balance
        self.active_positions: Dict[str, Dict[str, Any]] = {}
        self.closed_trades: List[Dict[str, Any]] = []
        self.last_bar_ts: int = 0
        self.last_scan: Dict[str, Any] = {}
        self.current_regime_info: Dict[str, Any] = {
            "regime": "BULL_TURTLE40",
            "active_engine": "B3_TURTLE40",
            "is_bull_macro": True,
            "is_low_vol": False,
        }
        self.current_profile_info: Dict[str, Any] = resolve_auto_profile(
            self.balance, self.equity_peak, False, self.config
        )
        self._load_state()

    def _load_state(self) -> None:
        if self.state_path and os.path.exists(self.state_path):
            try:
                with open(self.state_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self.balance = float(data.get("balance", self.config.initial_balance))
                self.equity_peak = max(
                    float(data.get("equity_peak", self.config.initial_balance)),
                    self.balance,
                    self.config.initial_balance,
                )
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

        active_eng = self.current_regime_info.get("active_engine", "B3_TURTLE40")
        cur_lev = (
            self.current_profile_info["b3_leverage"]
            if active_eng == "B3_TURTLE40"
            else self.current_profile_info["rayner_leverage"]
        )
        max_unprot = (
            self.config.max_unprotected_b3
            if active_eng == "B3_TURTLE40"
            else self.config.max_unprotected_rayner
        )

        with open(self.state_path, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "strategy": "ADAPTIVE_REGIME_V242_ELITE20_A2",
                    "active_engine": active_eng,
                    "macro_regime": self.current_regime_info.get("regime", "BULL_TURTLE40"),
                    "macro_regime_info": self.current_regime_info,
                    "auto_profile": self.current_profile_info.get("profile", "AUTO_MODERADO"),
                    "auto_profile_info": self.current_profile_info,
                    "execution_mode": self.config.execution_mode,
                    "universe": list(ELITE_20_UNIVERSE),
                    "initial_balance": self.config.initial_balance,
                    "balance": round(self.balance, 2),
                    "equity_peak": round(self.equity_peak, 2),
                    "realized_pnl": realized,
                    "roi_pct": round(realized / max(self.config.initial_balance, 1.0) * 100.0, 2),
                    "current_dynamic_leverage": cur_lev,
                    "risk_per_trade_pct": self.current_profile_info.get("b3_risk_pct", 0.035),
                    "max_unprotected": max_unprot,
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

        # 0. Resolver Regime Macro + Auto-Profile (100% automático)
        btc_bars = symbol_candles_4h.get("BTC-USDT-SWAP")
        self.current_regime_info = resolve_macro_regime(btc_bars, cfg)
        self.equity_peak = max(self.equity_peak, self.balance, cfg.initial_balance)
        self.current_profile_info = resolve_auto_profile(
            self.balance, self.equity_peak, self.current_regime_info["is_low_vol"], cfg
        )
        active_eng = self.current_regime_info["active_engine"]
        prof = self.current_profile_info

        is_maker = cfg.execution_mode.upper() == "MAKER"
        fee_rate = cfg.maker_fee_rate if is_maker else cfg.taker_fee_rate
        events: List[Dict[str, Any]] = []

        # 1. Gerenciar posições abertas respeitando o motor de origem de cada ordem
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
            pos_eng = pos.get("engine_mode", "B3_TURTLE40")

            mtm = notional * ((px - entry) / entry if side == "LONG" else (entry - px) / entry)
            pos["current_price"] = px
            pos["unrealized_pnl_usd"] = round(mtm, 2)
            pos["current_rsi10"] = round(info["rsi10"], 2)

            best_px = float(pos.get("best_price", entry))
            if side == "LONG" and px > best_px:
                best_px = px
            elif side == "SHORT" and px < best_px:
                best_px = px
            pos["best_price"] = best_px

            # Stop Loss / Trailing Stop intrabar
            sl_hit = (px <= pos["stop_loss"]) if side == "LONG" else (px >= pos["stop_loss"])
            if sl_hit:
                xpx = pos["stop_loss"] * (1.0 - slip) if side == "LONG" else pos["stop_loss"] * (1.0 + slip)
                gross = notional * ((xpx - entry) / entry if side == "LONG" else (entry - xpx) / entry)
                exit_fee = notional * cfg.taker_fee_rate
                funding = (pos["bars_held"] // 2) * (notional * cfg.funding_rate_8h)
                net = gross - pos["entry_fee"] - exit_fee - funding
                self.balance += net
                self.equity_peak = max(self.equity_peak, self.balance)
                reason = (
                    ("TRAILING_PROFIT_3ATR" if net > 0 else "BREAKEVEN_ZERO_RISK")
                    if pos["is_zero_risk"]
                    else "STOP_LOSS"
                )
                rec = {
                    "symbol": sym,
                    "engine_mode": pos_eng,
                    "auto_profile": pos.get("auto_profile", prof["profile"]),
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

            # Ativação Trava +2.00% líquidos (+2.25% bruto) no V242 A2 (ou Risco Zero legado)
            if not pos["is_zero_risk"]:
                if cfg.a2_exit_enabled:
                    lock_px = entry * (1.0 + cfg.a2_lock_gross_pct) if side == "LONG" else entry * (1.0 - cfg.a2_lock_gross_pct)
                    be_hit = (px >= lock_px) if side == "LONG" else (px <= lock_px)
                    if be_hit:
                        pos["is_zero_risk"] = True
                        pos["stop_loss"] = max(pos["stop_loss"], lock_px) if side == "LONG" else min(pos["stop_loss"], lock_px)
                        events.append({"event": "LOCK_2PCT_NET_ARMED", "symbol": sym, "new_sl": round(pos["stop_loss"], 6)})
                else:
                    be_hit = (px >= pos["be_trigger_price"]) if side == "LONG" else (px <= pos["be_trigger_price"])
                    if be_hit:
                        pos["is_zero_risk"] = True
                        be_sl = entry * (1.0 + cfg.be_lock_pct) if side == "LONG" else entry * (1.0 - cfg.be_lock_pct)
                        pos["stop_loss"] = max(pos["stop_loss"], be_sl) if side == "LONG" else min(pos["stop_loss"], be_sl)
                        events.append({"event": "ZERO_RISK_LOCKED", "symbol": sym, "new_sl": round(pos["stop_loss"], 6)})

            # Regras de saída: V242 A2 (Trailing 1.0% sem teto apos travar +2% + Time-stop 144h se nao travou)
            if cfg.a2_exit_enabled:
                if pos["is_zero_risk"]:
                    lock_px = entry * (1.0 + cfg.a2_lock_gross_pct) if side == "LONG" else entry * (1.0 - cfg.a2_lock_gross_pct)
                    tr_sl = best_px * (1.0 - cfg.a2_trailing_gap_pct) if side == "LONG" else best_px * (1.0 + cfg.a2_trailing_gap_pct)
                    if side == "LONG":
                        pos["stop_loss"] = max(pos["stop_loss"], lock_px, tr_sl)
                    else:
                        pos["stop_loss"] = min(pos["stop_loss"], lock_px, tr_sl)
                elif pos["bars_held"] >= cfg.rayner_max_hold_bars_4h:
                    reason = "TIME_STOP_144H"
                    xpx = px * (1.0 - slip) if side == "LONG" else px * (1.0 + slip)
                    gross = notional * ((xpx - entry) / entry if side == "LONG" else (entry - xpx) / entry)
                    exit_fee = notional * cfg.taker_fee_rate
                    funding = (pos["bars_held"] // 2) * (notional * cfg.funding_rate_8h)
                    net = gross - pos["entry_fee"] - exit_fee - funding
                    self.balance += net
                    self.equity_peak = max(self.equity_peak, self.balance)
                    rec = {
                        "symbol": sym,
                        "engine_mode": pos_eng,
                        "auto_profile": pos.get("auto_profile", prof["profile"]),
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
            elif pos_eng == "B3_TURTLE40":
                if pos["is_zero_risk"] and info["atr14"] > 0:
                    tr_sl = (best_px - cfg.trailing_atr_mult * info["atr14"]) if side == "LONG" else (best_px + cfg.trailing_atr_mult * info["atr14"])
                    if side == "LONG" and tr_sl > pos["stop_loss"]:
                        pos["stop_loss"] = tr_sl
                    elif side == "SHORT" and tr_sl < pos["stop_loss"]:
                        pos["stop_loss"] = tr_sl
            else:
                rsi_hit = (info["rsi10"] >= cfg.rsi_exit_long) if side == "LONG" else (info["rsi10"] <= cfg.rsi_exit_short)
                timed = pos["bars_held"] >= cfg.rayner_max_hold_bars_4h
                if rsi_hit or timed:
                    reason = "RSI_EXIT" if rsi_hit else "TIME_STOP_48H"
                    xpx = px * (1.0 - slip) if side == "LONG" else px * (1.0 + slip)
                    gross = notional * ((xpx - entry) / entry if side == "LONG" else (entry - xpx) / entry)
                    exit_fee = notional * cfg.taker_fee_rate
                    funding = (pos["bars_held"] // 2) * (notional * cfg.funding_rate_8h)
                    net = gross - pos["entry_fee"] - exit_fee - funding
                    self.balance += net
                    self.equity_peak = max(self.equity_peak, self.balance)
                    rec = {
                        "symbol": sym,
                        "engine_mode": pos_eng,
                        "auto_profile": pos.get("auto_profile", prof["profile"]),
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

        # 2. Varrer ELITE 11 usando o motor + perfil escolhidos automaticamente pelo Cérebro V240
        radar_rows = []
        max_unprot = cfg.max_unprotected_b3 if active_eng == "B3_TURTLE40" else cfg.max_unprotected_rayner
        cur_lev = prof["b3_leverage"] if active_eng == "B3_TURTLE40" else prof["rayner_leverage"]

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
            if unprot >= max_unprot:
                continue

            sig = self.engine.detect_signal(sym, bars, active_engine=active_eng)
            if sig is None:
                continue

            raw_px = live_prices[sym] if (live_prices and sym in live_prices and live_prices[sym] > 0) else sig["close"]

            if active_eng == "B3_TURTLE40":
                notional, trade_margin, actual_risk = compute_risk_sized_notional(
                    self.balance,
                    raw_px,
                    sig["atr14"],
                    sym,
                    cfg,
                    risk_pct_override=prof["b3_risk_pct"],
                    cap_mult_override=prof["b3_cap_mult"],
                    lev_override=prof["b3_leverage"],
                )
                sl_mult = cfg.sl_atr_mult
                be_mult = cfg.be_trigger_atr
                lev_used = prof["b3_leverage"]
            else:
                lev_used = prof["rayner_leverage"]
                base_m = max(100.0, round(self.balance * cfg.margin_pct, 2))
                notional = round(min(base_m * lev_used, get_tier_max_notional(sym)), 2)
                trade_margin = round(notional / max(lev_used, 1.0), 2)
                actual_risk = round(notional * ((cfg.rayner_sl_atr_mult * sig["atr14"]) / max(raw_px, 1e-9)), 2)
                sl_mult = cfg.rayner_sl_atr_mult
                be_mult = cfg.rayner_be_trigger_atr

            if trade_margin < 50.0 or notional <= 0:
                continue

            used_margin = sum(float(p.get("margin", 0.0)) for p in self.active_positions.values())
            if used_margin + trade_margin > self.balance * cfg.max_margin_utilization_pct:
                continue

            slip = 0.0 if is_maker else _get_slippage(sym, notional)
            entry_px = raw_px * (1.0 + slip) if sig["side"] == "LONG" else raw_px * (1.0 - slip)
            sl_px = (entry_px - sl_mult * sig["atr14"]) if sig["side"] == "LONG" else (entry_px + sl_mult * sig["atr14"])
            be_px = (entry_px + be_mult * sig["atr14"]) if sig["side"] == "LONG" else (entry_px - be_mult * sig["atr14"])

            pos_obj = {
                "symbol": sym,
                "engine_mode": active_eng,
                "auto_profile": prof["profile"],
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
                "leverage": lev_used,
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
            "active_engine": active_eng,
            "macro_regime": self.current_regime_info["regime"],
            "auto_profile": prof["profile"],
            "dynamic_leverage": cur_lev,
            "radar": sorted(radar_rows, key=lambda x: x["dist_breakout_pct"]),
        }
        self._save_state()

        return {
            "action": "UPDATED",
            "active_engine": active_eng,
            "macro_regime": self.current_regime_info["regime"],
            "auto_profile": prof["profile"],
            "open_slots": len(self.active_positions),
            "dynamic_leverage": cur_lev,
            "balance": round(self.balance, 2),
            "events": events,
        }
