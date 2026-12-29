# -*- coding: utf-8 -*-
"""
SignalRoomService (V241 — Sala de Sinais 1Crypten Space)
=========================================================
Servico 100% isolado (somente leitura/alertas — ZERO interferencia na V241 congelada).
Fornece duas frentes de sinais em tempo real diretamente dos dados da OKX:
  1. Sinais Oficiais V241 (ELITE 11 • 4H): gatilhos e proximidade do Cerebro Adaptativo V241.
  2. Radar Mola / Pos-Pullback (30 Moedas OKX • 4H e 1H):
     Maquina de Estados de 3 passos (Pivot Point SuperTrend 1,2,10 -> Cruzamento SMA 8/21 ->
     Pos-Pullback na media) + Volume (x EMA20) + Caixote (ATR) + Farol BTC + S/R + Stop ST.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import json
import logging
import time
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

try:
    from backend.services.rayner_4h_snowball_engine import (
        ELITE_11_UNIVERSE,
        Rayner4HSnowballConfig,
        Rayner4HSnowballEngine,
        compute_atr,
        compute_ema_series,
        resolve_macro_regime,
    )
except ImportError:
    from services.rayner_4h_snowball_engine import (
        ELITE_11_UNIVERSE,
        Rayner4HSnowballConfig,
        Rayner4HSnowballEngine,
        compute_atr,
        compute_ema_series,
        resolve_macro_regime,
    )

logger = logging.getLogger("1CRYPTEN-SIGNALS")

RADAR_30_UNIVERSE: Tuple[str, ...] = (
    "BTC-USDT-SWAP", "ETH-USDT-SWAP", "SOL-USDT-SWAP", "XRP-USDT-SWAP", "BNB-USDT-SWAP",
    "DOGE-USDT-SWAP", "AVAX-USDT-SWAP", "LINK-USDT-SWAP", "ARB-USDT-SWAP", "SUI-USDT-SWAP",
    "LTC-USDT-SWAP", "ENA-USDT-SWAP", "ADA-USDT-SWAP", "DOT-USDT-SWAP", "NEAR-USDT-SWAP",
    "APT-USDT-SWAP", "OP-USDT-SWAP", "UNI-USDT-SWAP", "AAVE-USDT-SWAP", "INJ-USDT-SWAP",
    "FIL-USDT-SWAP", "ATOM-USDT-SWAP", "TIA-USDT-SWAP", "SEI-USDT-SWAP", "WIF-USDT-SWAP",
    "PEPE-USDT-SWAP", "TON-USDT-SWAP", "TRX-USDT-SWAP", "BCH-USDT-SWAP", "ETC-USDT-SWAP",
)


def compute_sma_series(vals: List[float], period: int) -> List[float]:
    n = len(vals)
    out = [0.0] * n
    s = 0.0
    for i in range(n):
        s += vals[i]
        if i >= period:
            s -= vals[i - period]
            out[i] = s / period
        else:
            out[i] = s / (i + 1)
    return out


def compute_atr_series(candles: List[Dict[str, float]], period: int = 14) -> List[float]:
    n = len(candles)
    atr = [0.0] * n
    if n < 2:
        return atr
    trs = [0.0] * n
    for i in range(1, n):
        h = float(candles[i]["high"])
        l = float(candles[i]["low"])
        pc = float(candles[i - 1]["close"])
        trs[i] = max(h - l, abs(h - pc), abs(l - pc))
    if n <= period:
        avg = sum(trs[1:]) / max(1, n - 1)
        return [avg] * n
    cur = sum(trs[1: period + 1]) / period
    atr[period] = cur
    for i in range(period + 1, n):
        cur = (cur * (period - 1) + trs[i]) / period
        atr[i] = cur
    for i in range(period):
        atr[i] = atr[period]
    return atr


def compute_pivot_supertrend(
    candles: List[Dict[str, float]],
    prd: int = 1,
    factor: float = 2.0,
    atr_len: int = 10,
) -> Tuple[List[int], List[float]]:
    """Implementacao causal do Pivot Point SuperTrend (1, 2, 10)."""
    n = len(candles)
    if n == 0:
        return [], []
    atr = compute_atr_series(candles, atr_len)
    trend = [1] * n
    t_sl = [0.0] * n
    t_up = [0.0] * n
    t_dn = [0.0] * n
    center = float(candles[0]["close"])

    for i in range(n):
        if i >= 2 * prd:
            idx = i - prd
            h_idx = float(candles[idx]["high"])
            l_idx = float(candles[idx]["low"])
            is_ph = all(h_idx >= float(candles[k]["high"]) for k in range(idx - prd, idx + prd + 1) if k != idx)
            is_pl = all(l_idx <= float(candles[k]["low"]) for k in range(idx - prd, idx + prd + 1) if k != idx)
            lastpp = h_idx if is_ph else (l_idx if is_pl else None)
            if lastpp is not None:
                center = (center * 2.0 + lastpp) / 3.0 if center > 0 else lastpp

        up = center - factor * atr[i]
        dn = center + factor * atr[i]
        if i == 0:
            t_up[i], t_dn[i] = up, dn
            trend[i] = 1
            t_sl[i] = up
            continue

        prev_c = float(candles[i - 1]["close"])
        t_up[i] = max(up, t_up[i - 1]) if prev_c > t_up[i - 1] else up
        t_dn[i] = min(dn, t_dn[i - 1]) if prev_c < t_dn[i - 1] else dn

        c = float(candles[i]["close"])
        if c > t_dn[i - 1]:
            trend[i] = 1
        elif c < t_up[i - 1]:
            trend[i] = -1
        else:
            trend[i] = trend[i - 1]
        t_sl[i] = t_up[i] if trend[i] == 1 else t_dn[i]

    return trend, t_sl


def analyze_mola_pos_pullback(
    symbol: str,
    candles: List[Dict[str, float]],
    btc_dir: int = 0,
    timeframe: str = "4H",
) -> Optional[Dict[str, Any]]:
    """
    Analisa um ativo com a Maquina de Estados de 3 passos (SuperTrend -> Cruzamento SMA 8/21 -> Pos-Pullback)
    + Explosao de Volume (>= 1.8x EMA20) + Caixote (ATR) + Farol BTC + S/R 48 velas.
    """
    n = len(candles)
    if n < 55:
        return None

    closes = [float(b["close"]) for b in candles]
    vols = [float(b.get("volume", b.get("v", 0.0))) for b in candles]
    s8 = compute_sma_series(closes, 8)
    s21 = compute_sma_series(closes, 21)
    ve20 = compute_ema_series(vols, 20)
    atr14 = compute_atr(candles[-20:], 14)
    st_dir, st_sl = compute_pivot_supertrend(candles, prd=1, factor=2.0, atr_len=10)

    # Caixote 24 velas e S/R 48 velas (anteriores a barra atual)
    h24 = max(float(b["high"]) for b in candles[-25:-1])
    l24 = min(float(b["low"]) for b in candles[-25:-1])
    res48 = max(float(b["high"]) for b in candles[-49:-1])
    sup48 = min(float(b["low"]) for b in candles[-49:-1])
    box_atr = round((h24 - l24) / atr14, 2) if atr14 > 0 else 0.0

    # Maquina de estados causal nas ultimas velas
    armed_dir = 0
    cross_ok = False
    pb_seen = False
    fired_idx = -1
    fired_side: Optional[str] = None
    recent_alerts: List[Dict[str, Any]] = []

    for i in range(25, n):
        b = candles[i]
        if st_dir[i] != st_dir[i - 1]:
            armed_dir = st_dir[i]
            cross_ok = False
            pb_seen = False
            fired_idx = -1
            fired_side = None

        if armed_dir == 0:
            continue
        if (armed_dir == 1 and s8[i] > s21[i]) or (armed_dir == -1 and s8[i] < s21[i]):
            cross_ok = True
        if not cross_ok or fired_idx >= 0:
            continue

        c_o = float(b["open"])
        c_h = float(b["high"])
        c_l = float(b["low"])
        c_c = float(b["close"])

        if armed_dir == 1:
            if c_l <= max(s8[i], s21[i]) * 1.004 and c_c > st_sl[i]:
                pb_seen = True
            if pb_seen and c_c > c_o and c_c > s8[i] and c_c > s21[i]:
                fired_idx = i
                fired_side = "LONG"
                vr_i = (vols[i] / ve20[i]) if ve20[i] > 0 else 1.0
                recent_alerts.append({
                    "symbol": symbol,
                    "coin": symbol.replace("-USDT-SWAP", ""),
                    "side": "LONG",
                    "timeframe": timeframe,
                    "ts": int(b["ts"]),
                    "price": c_c,
                    "vol_ratio": round(vr_i, 2),
                    "stop_loss": round(st_sl[i] * 0.997, 6),
                })
        else:
            if c_h >= min(s8[i], s21[i]) * 0.996 and c_c < st_sl[i]:
                pb_seen = True
            if pb_seen and c_c < c_o and c_c < s8[i] and c_c < s21[i]:
                fired_idx = i
                fired_side = "SHORT"
                vr_i = (vols[i] / ve20[i]) if ve20[i] > 0 else 1.0
                recent_alerts.append({
                    "symbol": symbol,
                    "coin": symbol.replace("-USDT-SWAP", ""),
                    "side": "SHORT",
                    "timeframe": timeframe,
                    "ts": int(b["ts"]),
                    "price": c_c,
                    "vol_ratio": round(vr_i, 2),
                    "stop_loss": round(st_sl[i] * 1.003, 6),
                })

    cur = candles[-1]
    price = float(cur["close"])
    vr_3 = 0.0
    for k in range(max(0, n - 3), n):
        if ve20[k] > 0:
            vr_3 = max(vr_3, vols[k] / ve20[k])
    vr_cur = (vols[-1] / ve20[-1]) if ve20[-1] > 0 else 1.0

    cur_dir = "LONG" if st_dir[-1] == 1 else "SHORT"
    btc_aligned = (btc_dir == 0) or (cur_dir == "LONG" and btc_dir == 1) or (cur_dir == "SHORT" and btc_dir == -1)
    vol_strong = vr_3 >= 1.80
    box_tight = box_atr <= 12.0

    # Sinal fresco se disparou nas ultimas 2 velas
    is_fresh_signal = (fired_idx >= n - 2) and (fired_side is not None)
    if is_fresh_signal and vol_strong and btc_aligned:
        status = "SINAL_ATIVO"
        score = 95
    elif is_fresh_signal:
        status = "SINAL_MODERADO"
        score = 80
    elif cross_ok and pb_seen and btc_aligned:
        status = "ARMADO_PULLBACK"
        score = 70
    elif cross_ok:
        status = "CRUZADO"
        score = 50
    else:
        status = "OBSERVACAO"
        score = 25

    stop_px = round(st_sl[-1] * (0.997 if cur_dir == "LONG" else 1.003), 6)
    stop_dist_pct = round(abs(price - stop_px) / max(price, 1e-9) * 100.0, 2)
    target_px = res48 if cur_dir == "LONG" else sup48
    spread_pct = round(abs(target_px - price) / max(price, 1e-9) * 100.0, 2)

    return {
        "symbol": symbol,
        "coin": symbol.replace("-USDT-SWAP", ""),
        "timeframe": timeframe,
        "side": cur_dir,
        "status": status,
        "score": score,
        "price": price,
        "sma8": round(s8[-1], 6),
        "sma21": round(s21[-1], 6),
        "supertrend_line": round(st_sl[-1], 6),
        "stop_loss": stop_px,
        "stop_dist_pct": stop_dist_pct,
        "target_sr": round(target_px, 6),
        "spread_pct": spread_pct,
        "vol_ratio": round(vr_cur, 2),
        "vol_ratio_3b": round(vr_3, 2),
        "vol_strong": vol_strong,
        "box_atr": box_atr,
        "box_tight": box_tight,
        "btc_aligned": btc_aligned,
        "ts": int(cur["ts"]),
        "recent_alerts": recent_alerts[-3:],
    }


def _fetch_okx_candles_sync(inst_id: str, bar: str = "4H", limit: int = 240) -> List[Dict[str, float]]:
    """Coleta velas da OKX via REST publico com timeout curto."""
    url = f"https://www.okx.com/api/v5/market/candles?instId={inst_id}&bar={bar}&limit={limit}"
    req = urllib.request.Request(url, headers={"User-Agent": "1CryptenSignals/1.0"})
    with urllib.request.urlopen(req, timeout=8) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    rows = payload.get("data", [])
    bars: List[Dict[str, float]] = []
    for r in reversed(rows):
        bars.append({
            "ts": int(r[0]),
            "open": float(r[1]),
            "high": float(r[2]),
            "low": float(r[3]),
            "close": float(r[4]),
            "volume": float(r[5]),
        })
    return bars


class SignalRoomService:
    """Orquestra a Sala de Sinais (Aba V241 + Aba Radar Mola 30 moedas 4H/1H) com cache 60s."""

    def __init__(self) -> None:
        self._cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}
        self._ttl_sec: float = 60.0
        self._v241_cfg = Rayner4HSnowballConfig()
        self._v241_eng = Rayner4HSnowballEngine(self._v241_cfg)

    async def get_feed(self, timeframe: str = "4H", force_refresh: bool = False) -> Dict[str, Any]:
        tf = "1H" if str(timeframe).upper() == "1H" else "4H"
        now = time.time()
        cached = self._cache.get(tf)
        if not force_refresh and cached and (now - cached[0]) < self._ttl_sec:
            return cached[1]

        payload = await asyncio.to_thread(self._scan_sync, tf)
        self._cache[tf] = (time.time(), payload)
        return payload

    def _scan_sync(self, tf: str) -> Dict[str, Any]:
        # 1. Baixa BTC primeiro (define Farol BTC e Regime Macro V241)
        candles_by_sym: Dict[str, List[Dict[str, float]]] = {}
        candles_4h_v241: Dict[str, List[Dict[str, float]]] = {}

        limit_tf = 120 if tf == "1H" else 220
        for sym in RADAR_30_UNIVERSE:
            try:
                bars = _fetch_okx_candles_sync(sym, bar=tf, limit=limit_tf)
                if bars:
                    candles_by_sym[sym] = bars
                    if tf == "4H" and sym in ELITE_11_UNIVERSE:
                        candles_4h_v241[sym] = bars
            except Exception as exc:
                logger.debug(f"[SIGNALS] skip {sym} ({tf}): {exc}")

        # Se a aba pedida for 1H, ainda puxa 4H da ELITE 11 para os Sinais Oficiais V241
        if tf != "4H":
            for sym in ELITE_11_UNIVERSE:
                try:
                    bars4 = _fetch_okx_candles_sync(sym, bar="4H", limit=220)
                    if bars4:
                        candles_4h_v241[sym] = bars4
                except Exception:
                    pass

        # 2. Farol BTC no timeframe selecionado
        btc_dir = 0
        btc_bars_tf = candles_by_sym.get("BTC-USDT-SWAP", [])
        if len(btc_bars_tf) >= 25:
            b_cl = [b["close"] for b in btc_bars_tf]
            b_s21 = compute_sma_series(b_cl, 21)[-1]
            b_st, _ = compute_pivot_supertrend(btc_bars_tf, prd=1, factor=2.0, atr_len=10)
            if b_cl[-1] > b_s21 and b_st[-1] == 1:
                btc_dir = 1
            elif b_cl[-1] < b_s21 and b_st[-1] == -1:
                btc_dir = -1

        # 3. Aba 1: Sinais Oficiais V241 (ELITE 11 • 4H)
        regime_info = resolve_macro_regime(candles_4h_v241.get("BTC-USDT-SWAP"), self._v241_cfg)
        active_engine = regime_info["active_engine"]
        v241_items: List[Dict[str, Any]] = []
        for sym in ELITE_11_UNIVERSE:
            bars4 = candles_4h_v241.get(sym)
            if not bars4:
                continue
            info = self._v241_eng.inspect_symbol(sym, bars4)
            if not info:
                continue
            sig = self._v241_eng.detect_signal(sym, bars4, active_engine=active_engine)
            v241_items.append({
                "symbol": sym,
                "coin": sym.replace("-USDT-SWAP", ""),
                "signal_active": sig is not None,
                "side": sig["side"] if sig else info["trend"],
                "engine": active_engine,
                "price": info["close"],
                "rsi10": round(info["rsi10"], 1),
                "dist_breakout_pct": info["dist_breakout_pct"],
                "vol_ratio": info.get("vol_ratio", 1.0),
                "vol_ok": info.get("vol_ok", False),
                "stop_loss": round(sig["stop_loss"], 6) if sig else None,
                "be_trigger": round(sig["be_trigger_price"], 6) if sig else None,
                "trend": info["trend"],
            })
        v241_items.sort(key=lambda x: (not x["signal_active"], x["dist_breakout_pct"]))

        # 4. Aba 2: Radar Mola / Pos-Pullback (30 Moedas OKX)
        mola_items: List[Dict[str, Any]] = []
        recent_history: List[Dict[str, Any]] = []
        for sym in RADAR_30_UNIVERSE:
            bars = candles_by_sym.get(sym)
            if not bars:
                continue
            res = analyze_mola_pos_pullback(sym, bars, btc_dir=btc_dir, timeframe=tf)
            if res:
                recent_history.extend(res.pop("recent_alerts", []))
                mola_items.append(res)

        mola_items.sort(key=lambda x: (-x["score"], -x["vol_ratio_3b"]))
        recent_history.sort(key=lambda x: -x["ts"])

        return {
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "timeframe": tf,
            "btc_beacon": "BULL" if btc_dir == 1 else ("BEAR" if btc_dir == -1 else "NEUTRO"),
            "v241_regime": regime_info,
            "v241_active_count": sum(1 for x in v241_items if x["signal_active"]),
            "mola_active_count": sum(1 for x in mola_items if x["status"] == "SINAL_ATIVO"),
            "mola_armed_count": sum(1 for x in mola_items if x["status"] in ("SINAL_MODERADO", "ARMADO_PULLBACK")),
            "v241_signals": v241_items,
            "mola_radar": mola_items,
            "recent_alerts": recent_history[:25],
        }


signal_room_service = SignalRoomService()
