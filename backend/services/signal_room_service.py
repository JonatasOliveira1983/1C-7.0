# -*- coding: utf-8 -*-
"""
SignalRoomService (V241+ — Sala de Sinais 1Crypten Space • 66 Criptos >= 50x + Sniper 15m)
===========================================================================================
Servico 100% isolado (ZERO interferencia na banca oficial V241 congelada).
Fornece:
  1. Radar Mola / Pos-Pullback nas 66 Criptomoedas >= 50x da OKX (4H e 1H) com:
     - Filtro Anti-Esticado 4H (evita entrada em candle climax)
     - Confirmacao de Timing no 15m (SuperTrend 15m + Pullback SMA 8/21 + Vol Secando + Retomada)
     - Precos reais OKX 50x: Stop cravado 1.00% e Trava +2.00% liquidos (+2.25% bruto pos-taxas)
  2. Simulacao automatica (Paper Audit SQLite) de cada entrada confirmada no 15m,
     atualizada ao vivo com precos da OKX + Ranking de Lucratividade por Moeda.
  3. Sinais Oficiais V241 (ELITE 11 • 4H).
"""
from __future__ import annotations

import asyncio
import concurrent.futures
from datetime import datetime, timezone
import json
import logging
import time
import urllib.request
from typing import Any, Dict, List, Optional, Set, Tuple

try:
    from backend.services.rayner_4h_snowball_engine import (
        ELITE_11_UNIVERSE,
        ELITE_20_UNIVERSE,
        Rayner4HSnowballConfig,
        Rayner4HSnowballEngine,
        compute_atr,
        compute_ema_series,
        resolve_macro_regime,
    )
    from backend.services.signal_audit_db import (
        LOCK_GROSS_TRIGGER_PCT,
        OKX_FEE_SLIP_PCT,
        STOP_LOSS_PCT,
        signal_audit_db,
    )
except ImportError:
    from services.rayner_4h_snowball_engine import (
        ELITE_11_UNIVERSE,
        ELITE_20_UNIVERSE,
        Rayner4HSnowballConfig,
        Rayner4HSnowballEngine,
        compute_atr,
        compute_ema_series,
        resolve_macro_regime,
    )
    from services.signal_audit_db import (
        LOCK_GROSS_TRIGGER_PCT,
        OKX_FEE_SLIP_PCT,
        STOP_LOSS_PCT,
        signal_audit_db,
    )

logger = logging.getLogger("1CRYPTEN-SIGNALS")

# Mantido para compatibilidade com testes e referencias anteriores
RADAR_30_UNIVERSE: Tuple[str, ...] = (
    "BTC-USDT-SWAP", "ETH-USDT-SWAP", "SOL-USDT-SWAP", "XRP-USDT-SWAP", "BNB-USDT-SWAP",
    "DOGE-USDT-SWAP", "AVAX-USDT-SWAP", "LINK-USDT-SWAP", "ARB-USDT-SWAP", "SUI-USDT-SWAP",
    "LTC-USDT-SWAP", "ENA-USDT-SWAP", "ADA-USDT-SWAP", "DOT-USDT-SWAP", "NEAR-USDT-SWAP",
    "APT-USDT-SWAP", "OP-USDT-SWAP", "UNI-USDT-SWAP", "AAVE-USDT-SWAP", "INJ-USDT-SWAP",
    "FIL-USDT-SWAP", "ATOM-USDT-SWAP", "TIA-USDT-SWAP", "SEI-USDT-SWAP", "WIF-USDT-SWAP",
    "PEPE-USDT-SWAP", "TON-USDT-SWAP", "TRX-USDT-SWAP", "BCH-USDT-SWAP", "ETC-USDT-SWAP",
)

# Ativos TradFi / Commodities / Stablecoins na OKX que NAO devem entrar no radar cripto
NON_CRYPTO_EXCLUSIONS: Set[str] = {
    "USDC", "USDT", "DAI", "FDUSD", "PYUSD", "TUSD", "USDE",
    "XAU", "XAG", "XPT", "XPD", "CL", "BZ", "NG",
    "NVDA", "TSLA", "GOOGL", "GOOG", "AAPL", "MSFT", "AMZN", "META",
    "MSTR", "COIN", "HOOD", "QQQ", "SPY", "SOXL", "MU", "MRVL", "AMD",
    "INTC", "SNDK", "SKHYNIX", "SKHY", "CRCL", "DRAM", "EWY",
    "ANTHROPIC", "OPENAI", "SPCX", "SPACEX",
}

# Fallback verificado ao vivo na OKX: 66 Criptomoedas >= 50x
CRYPTO_50X_FALLBACK: Tuple[str, ...] = (
    "BTC-USDT-SWAP", "ETH-USDT-SWAP", "ZEC-USDT-SWAP", "SOL-USDT-SWAP", "HYPE-USDT-SWAP",
    "STRK-USDT-SWAP", "DOGE-USDT-SWAP", "XRP-USDT-SWAP", "PUMP-USDT-SWAP", "NEAR-USDT-SWAP",
    "PEPE-USDT-SWAP", "WLD-USDT-SWAP", "UNI-USDT-SWAP", "TRUMP-USDT-SWAP", "FIL-USDT-SWAP",
    "LIT-USDT-SWAP", "ENA-USDT-SWAP", "SUI-USDT-SWAP", "ADA-USDT-SWAP", "AAVE-USDT-SWAP",
    "LINK-USDT-SWAP", "BNB-USDT-SWAP", "LTC-USDT-SWAP", "PENGU-USDT-SWAP", "BCH-USDT-SWAP",
    "ONDO-USDT-SWAP", "ARB-USDT-SWAP", "TAO-USDT-SWAP", "ALGO-USDT-SWAP", "MMT-USDT-SWAP",
    "AVAX-USDT-SWAP", "DOT-USDT-SWAP", "OP-USDT-SWAP", "XPL-USDT-SWAP", "XLM-USDT-SWAP",
    "TRX-USDT-SWAP", "INJ-USDT-SWAP", "SHIB-USDT-SWAP", "JTO-USDT-SWAP", "ICP-USDT-SWAP",
    "PENDLE-USDT-SWAP", "DASH-USDT-SWAP", "CRV-USDT-SWAP", "GRAM-USDT-SWAP", "WIF-USDT-SWAP",
    "APT-USDT-SWAP", "TIA-USDT-SWAP", "HBAR-USDT-SWAP", "MON-USDT-SWAP", "ETC-USDT-SWAP",
    "ZAMA-USDT-SWAP", "ATOM-USDT-SWAP", "LDO-USDT-SWAP", "GALA-USDT-SWAP", "ASTER-USDT-SWAP",
    "POL-USDT-SWAP", "SAND-USDT-SWAP", "JUP-USDT-SWAP", "VIRTUAL-USDT-SWAP", "SEI-USDT-SWAP",
    "KAITO-USDT-SWAP", "CHZ-USDT-SWAP", "ZEN-USDT-SWAP", "QUANT-USDT-SWAP", "TRB-USDT-SWAP",
    "ENSO-USDT-SWAP",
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


def analyze_entry_15m(
    candles_15m: List[Dict[str, float]],
    direction: int,  # 1 = LONG, -1 = SHORT
) -> Dict[str, Any]:
    """
    Avalia o melhor momento de entrada no grafico de 15 minutos:
      1. Pivot Point SuperTrend (1,2,10) 15m alinhado com a direcao do 4H
      2. Pullback encostando nas medias SMA 8 / SMA 21 sem romper o SuperTrend 15m
      3. Volume secando no pullback (contra-tendencia <= 1.05x EMA20 ou decrescente)
      4. Vela de retomada fechando a favor abaixo/acima das medias SMA 8 e SMA 21
    """
    n = len(candles_15m)
    if n < 30 or direction not in (1, -1):
        return {
            "entry_15m_status": "SEM_DADOS_15M",
            "entry_15m_ready": False,
            "entry_15m_vol_dry": False,
            "entry_15m_price": None,
            "entry_15m_ts": None,
        }

    closes = [float(b["close"]) for b in candles_15m]
    vols = [float(b.get("volume", b.get("v", 0.0))) for b in candles_15m]
    s8 = compute_sma_series(closes, 8)
    s21 = compute_sma_series(closes, 21)
    ve20 = compute_ema_series(vols, 20)
    st_dir, st_sl = compute_pivot_supertrend(candles_15m, prd=1, factor=2.0, atr_len=10)

    # Verifica nas ultimas 8 velas de 15m (2 horas recentes)
    if st_dir[-1] != direction:
        return {
            "entry_15m_status": "DIVERGENTE_15M",
            "entry_15m_ready": False,
            "entry_15m_vol_dry": False,
            "entry_15m_price": closes[-1],
            "entry_15m_ts": int(candles_15m[-1]["ts"]),
        }

    pb_seen = False
    vol_dry = False
    confirmed_idx = -1

    start_i = max(22, n - 10)
    for i in range(start_i, n):
        if st_dir[i] != direction:
            pb_seen = False
            vol_dry = False
            confirmed_idx = -1
            continue
        b = candles_15m[i]
        o, h, l, c, v = float(b["open"]), float(b["high"]), float(b["low"]), float(b["close"]), vols[i]
        if direction == 1:
            touched = (l <= max(s8[i], s21[i]) * 1.002) and (c > st_sl[i])
            contra = c <= o
            resumed = (c > o) and (c > s8[i]) and (c > s21[i])
        else:
            touched = (h >= min(s8[i], s21[i]) * 0.998) and (c < st_sl[i])
            contra = c >= o
            resumed = (c < o) and (c < s8[i]) and (c < s21[i])

        if touched:
            pb_seen = True
            if (ve20[i] > 0 and v <= ve20[i] * 1.05) or (i >= 1 and v < vols[i - 1]):
                vol_dry = True
        if pb_seen and contra and ((ve20[i] > 0 and v <= ve20[i] * 1.05) or (i >= 1 and v < vols[i - 1])):
            vol_dry = True
        if pb_seen and vol_dry and resumed:
            confirmed_idx = i

    # Confirmacao fresca se aconteceu na ultima ou penultima vela de 15m
    if confirmed_idx >= n - 2:
        return {
            "entry_15m_status": "ENTRADA_15M_CONFIRMADA",
            "entry_15m_ready": True,
            "entry_15m_vol_dry": True,
            "entry_15m_price": float(candles_15m[confirmed_idx]["close"]),
            "entry_15m_ts": int(candles_15m[confirmed_idx]["ts"]),
        }
    if pb_seen:
        return {
            "entry_15m_status": "AGUARDANDO_RETOMADA_15M",
            "entry_15m_ready": False,
            "entry_15m_vol_dry": vol_dry,
            "entry_15m_price": closes[-1],
            "entry_15m_ts": int(candles_15m[-1]["ts"]),
        }
    return {
        "entry_15m_status": "AGUARDANDO_PULLBACK_15M",
        "entry_15m_ready": False,
        "entry_15m_vol_dry": False,
        "entry_15m_price": closes[-1],
        "entry_15m_ts": int(candles_15m[-1]["ts"]),
    }


def analyze_entry_15m_5m_2nd(
    candles_15m: List[Dict[str, float]],
    candles_5m: List[Dict[str, float]],
    direction: int,  # 1 = LONG, -1 = SHORT
    candles_2h: Optional[List[Dict[str, float]]] = None,
) -> Dict[str, Any]:
    """
    Gatilho Quadrupla Confluencia (4H + BTC Estrito -> 2H SMA 8/21 -> 15m SMA 8/21 + ST -> 5m ST + Pullback + 2o Candle + Volume):
      1. 2H (quando fornecido): SMA 8 cruzada a favor da SMA 21 (LONG: SMA8 > SMA21; SHORT: SMA8 < SMA21).
      2. 15m: Pivot Point SuperTrend (1,2,10) E SMA 8/21 alinhados com a direcao.
      3. 5m: SuperTrend (1,2,10) + SMA 8/21 alinhados + Pullback nas SMAs 8/21 + Volume secando no pullback.
      4. 5m: 2 candles consecutivos fechando na direcao do alvo, com o 2o rompendo a maxima (LONG) ou
             minima (SHORT) do 1o candle E volume entrando a favor maior que o volume do pullback.
    """
    if len(candles_15m) < 25 or len(candles_5m) < 35 or direction not in (1, -1):
        return {
            "entry_15m_status": "SEM_DADOS_5M",
            "entry_15m_ready": False,
            "entry_15m_vol_dry": False,
            "sma_2h_aligned": False,
            "entry_15m_price": None,
            "entry_15m_ts": None,
        }

    # 1. Filtro de Cruzamento SMA 8 / SMA 21 no 2H
    sma_2h_aligned = True
    if candles_2h is not None and len(candles_2h) >= 22:
        c2h = [float(b["close"]) for b in candles_2h]
        s8_2h = compute_sma_series(c2h, 8)[-1]
        s21_2h = compute_sma_series(c2h, 21)[-1]
        sma_2h_aligned = (s8_2h > s21_2h) if direction == 1 else (s8_2h < s21_2h)
        if not sma_2h_aligned:
            return {
                "entry_15m_status": "AGUARDANDO_CRUZAMENTO_2H",
                "entry_15m_ready": False,
                "entry_15m_vol_dry": False,
                "sma_2h_aligned": False,
                "entry_15m_price": float(candles_5m[-1]["close"]),
                "entry_15m_ts": int(candles_5m[-1]["ts"]),
            }

    # 2. Filtro 15m: SuperTrend 15m + SMA 8/21 alinhadas
    c15 = [float(b["close"]) for b in candles_15m]
    s8_15 = compute_sma_series(c15, 8)[-1]
    s21_15 = compute_sma_series(c15, 21)[-1]
    st15, _ = compute_pivot_supertrend(candles_15m, prd=1, factor=2.0, atr_len=10)
    sma15_ok = (s8_15 > s21_15) if direction == 1 else (s8_15 < s21_15)
    if st15[-1] != direction or not sma15_ok:
        return {
            "entry_15m_status": "DIVERGENTE_15M",
            "entry_15m_ready": False,
            "entry_15m_vol_dry": False,
            "sma_2h_aligned": sma_2h_aligned,
            "entry_15m_price": float(candles_5m[-1]["close"]),
            "entry_15m_ts": int(candles_5m[-1]["ts"]),
        }

    # 3. Sniper 5m: SuperTrend 5m + SMA 8/21 + Pullback + Volume Secando + 2o Candle com Volume Entrando
    n = len(candles_5m)
    closes = [float(b["close"]) for b in candles_5m]
    vols = [float(b.get("volume", b.get("v", 0.0))) for b in candles_5m]
    s8 = compute_sma_series(closes, 8)
    s21 = compute_sma_series(closes, 21)
    ve20 = compute_ema_series(vols, 20)
    st5, sl5 = compute_pivot_supertrend(candles_5m, prd=1, factor=2.0, atr_len=10)

    if st5[-1] != direction:
        return {
            "entry_15m_status": "AGUARDANDO_PULLBACK_5M",
            "entry_15m_ready": False,
            "entry_15m_vol_dry": False,
            "sma_2h_aligned": sma_2h_aligned,
            "entry_15m_price": closes[-1],
            "entry_15m_ts": int(candles_5m[-1]["ts"]),
        }

    pb_seen = False
    vol_dry = False
    pb_vol_ref = 0.0
    first_ok_idx = -1
    confirmed_idx = -1

    start_i = max(22, n - 18)  # ultimos 90 minutos no 5m
    for i in range(start_i, n):
        if st5[i] != direction:
            pb_seen = False
            vol_dry = False
            pb_vol_ref = 0.0
            first_ok_idx = -1
            confirmed_idx = -1
            continue
        b = candles_5m[i]
        o, h, l, c, v = float(b["open"]), float(b["high"]), float(b["low"]), float(b["close"]), vols[i]
        sma5_ok = (s8[i] > s21[i]) if direction == 1 else (s8[i] < s21[i])
        if direction == 1:
            touched = (l <= max(s8[i], s21[i]) * 1.0015) and (c > sl5[i])
            contra = c <= o
            in_dir = sma5_ok and (c > o) and (c > s8[i]) and (c > s21[i])
        else:
            touched = (h >= min(s8[i], s21[i]) * 0.9985) and (c < sl5[i])
            contra = c >= o
            in_dir = sma5_ok and (c < o) and (c < s8[i]) and (c < s21[i])

        if touched:
            pb_seen = True
            pb_vol_ref = v if pb_vol_ref <= 0 else min(pb_vol_ref, v)
            if (ve20[i] > 0 and v <= ve20[i] * 1.05) or (i >= 1 and v < vols[i - 1]):
                vol_dry = True
        if pb_seen and contra:
            pb_vol_ref = v if pb_vol_ref <= 0 else min(pb_vol_ref, v)
            if (ve20[i] > 0 and v <= ve20[i] * 1.05) or (i >= 1 and v < vols[i - 1]):
                vol_dry = True

        if pb_seen and vol_dry:
            if in_dir:
                if first_ok_idx == -1:
                    first_ok_idx = i
                elif first_ok_idx == i - 1:
                    b1 = candles_5m[first_ok_idx]
                    broke = (c > float(b1["high"])) if direction == 1 else (c < float(b1["low"]))
                    # Volume entrando na direcao da ordem nos candles de retomada (> volume do pullback)
                    vol_resuming = max(vols[first_ok_idx], v) >= pb_vol_ref * 1.10
                    if broke and vol_resuming:
                        confirmed_idx = i
                    else:
                        first_ok_idx = i
                else:
                    first_ok_idx = i
            else:
                first_ok_idx = -1

    # Confirmacao fresca nas ultimas 2 velas de 5m (10 min)
    if confirmed_idx >= n - 2:
        return {
            "entry_15m_status": "ENTRADA_5M_2C_CONFIRMADA",
            "entry_15m_ready": True,
            "entry_15m_vol_dry": True,
            "sma_2h_aligned": sma_2h_aligned,
            "entry_15m_price": float(candles_5m[confirmed_idx]["close"]),
            "entry_15m_ts": int(candles_5m[confirmed_idx]["ts"]),
        }
    if first_ok_idx >= n - 2:
        return {
            "entry_15m_status": "AGUARDANDO_2_CANDLE_5M",
            "entry_15m_ready": False,
            "entry_15m_vol_dry": vol_dry,
            "sma_2h_aligned": sma_2h_aligned,
            "entry_15m_price": closes[-1],
            "entry_15m_ts": int(candles_5m[-1]["ts"]),
        }
    if pb_seen:
        return {
            "entry_15m_status": "NO_PULLBACK_5M",
            "entry_15m_ready": False,
            "entry_15m_vol_dry": vol_dry,
            "sma_2h_aligned": sma_2h_aligned,
            "entry_15m_price": closes[-1],
            "entry_15m_ts": int(candles_5m[-1]["ts"]),
        }
    return {
        "entry_15m_status": "AGUARDANDO_PULLBACK_5M",
        "entry_15m_ready": False,
        "entry_15m_vol_dry": False,
        "sma_2h_aligned": sma_2h_aligned,
        "entry_15m_price": closes[-1],
        "entry_15m_ts": int(candles_5m[-1]["ts"]),
    }


def analyze_mola_pos_pullback(
    symbol: str,
    candles: List[Dict[str, float]],
    btc_dir: int = 0,
    timeframe: str = "4H",
    max_lever: int = 50,
    vol_usdt_24h: float = 0.0,
) -> Optional[Dict[str, Any]]:
    """
    Analisa um ativo com a Maquina de Estados de 3 passos (SuperTrend -> Cruzamento SMA 8/21 -> Pos-Pullback)
    + Explosao de Volume (>= 1.8x EMA20) + Anti-Esticado + Caixote (ATR) + Farol BTC + S/R 48 velas
    + Niveis exatos para 50x (Stop cravado 1.00% e Trava +2.00% liquidos = +2.25% bruto).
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

    # Caixote 24 velas e S/R 48 velas
    h24 = max(float(b["high"]) for b in candles[-25:-1])
    l24 = min(float(b["low"]) for b in candles[-25:-1])
    res48 = max(float(b["high"]) for b in candles[-49:-1])
    sup48 = min(float(b["low"]) for b in candles[-49:-1])
    box_atr = round((h24 - l24) / atr14, 2) if atr14 > 0 else 0.0

    # Filtro Anti-Esticado na ultima vela (candle climax > 3.0 ATR)
    cur = candles[-1]
    cur_range = float(cur["high"]) - float(cur["low"])
    stretched = (atr14 > 0) and ((cur_range / atr14) > 3.0)

    armed_dir = 0
    cross_ok = False
    pb_seen = False
    fired_idx = -1
    fired_side: Optional[str] = None
    fired_ts: int = 0
    recent_alerts: List[Dict[str, Any]] = []

    for i in range(25, n):
        b = candles[i]
        if st_dir[i] != st_dir[i - 1]:
            armed_dir = st_dir[i]
            cross_ok = False
            pb_seen = False
            fired_idx = -1
            fired_side = None
            fired_ts = 0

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
                fired_ts = int(b["ts"])
                vr_i = (vols[i] / ve20[i]) if ve20[i] > 0 else 1.0
                recent_alerts.append({
                    "symbol": symbol,
                    "coin": symbol.replace("-USDT-SWAP", ""),
                    "side": "LONG",
                    "timeframe": timeframe,
                    "ts": fired_ts,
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
                fired_ts = int(b["ts"])
                vr_i = (vols[i] / ve20[i]) if ve20[i] > 0 else 1.0
                recent_alerts.append({
                    "symbol": symbol,
                    "coin": symbol.replace("-USDT-SWAP", ""),
                    "side": "SHORT",
                    "timeframe": timeframe,
                    "ts": fired_ts,
                    "price": c_c,
                    "vol_ratio": round(vr_i, 2),
                    "stop_loss": round(st_sl[i] * 1.003, 6),
                })

    price = float(cur["close"])
    vr_3 = 0.0
    for k in range(max(0, n - 3), n):
        if ve20[k] > 0:
            vr_3 = max(vr_3, vols[k] / ve20[k])
    vr_cur = (vols[-1] / ve20[-1]) if ve20[-1] > 0 else 1.0

    cur_dir = "LONG" if st_dir[-1] == 1 else "SHORT"
    # Farol BTC Estrito: NEUTRO (0) NAO libera mais entradas contra a mare macro!
    btc_aligned = (cur_dir == "LONG" and btc_dir == 1) or (cur_dir == "SHORT" and btc_dir == -1)
    vol_strong = vr_3 >= 1.80
    box_tight = box_atr <= 12.0

    is_fresh_signal = (fired_idx >= n - 2) and (fired_side is not None)
    if is_fresh_signal and vol_strong and btc_aligned and not stretched:
        status = "SINAL_ATIVO"
        score = 95
    elif is_fresh_signal and not stretched:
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

    # Niveis exatos OKX 50x (Stop cravado 1.00% + Trava +2.00% liquidos = +2.25% bruto pos-taxas)
    if cur_dir == "LONG":
        stop_1pct = round(price * (1.0 - STOP_LOSS_PCT / 100.0), 6)
        lock_2pct_net = round(price * (1.0 + LOCK_GROSS_TRIGGER_PCT / 100.0), 6)
    else:
        stop_1pct = round(price * (1.0 + STOP_LOSS_PCT / 100.0), 6)
        lock_2pct_net = round(price * (1.0 - LOCK_GROSS_TRIGGER_PCT / 100.0), 6)

    return {
        "symbol": symbol,
        "coin": symbol.replace("-USDT-SWAP", ""),
        "is_elite11": symbol in ELITE_11_UNIVERSE,
        "max_lever": max_lever,
        "vol_usdt_24h": round(vol_usdt_24h, 0),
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
        "stop_1pct": stop_1pct,
        "lock_2pct_net": lock_2pct_net,
        "fee_slip_pct": OKX_FEE_SLIP_PCT,
        "target_sr": round(target_px, 6),
        "spread_pct": spread_pct,
        "vol_ratio": round(vr_cur, 2),
        "vol_ratio_3b": round(vr_3, 2),
        "vol_strong": vol_strong,
        "stretched": stretched,
        "box_atr": box_atr,
        "box_tight": box_tight,
        "btc_aligned": btc_aligned,
        "entry_15m_status": "AGUARDANDO_4H",
        "entry_15m_ready": False,
        "entry_15m_vol_dry": False,
        "fired_ts": fired_ts or int(cur["ts"]),
        "ts": int(cur["ts"]),
        "recent_alerts": recent_alerts[-3:],
    }


def _http_get_json(url: str, timeout: float = 10.0) -> Dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": "1CryptenSignals/2.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _fetch_okx_candles_sync(inst_id: str, bar: str = "4H", limit: int = 120) -> List[Dict[str, float]]:
    """Coleta velas da OKX via REST publico com retry curto para evitar 429."""
    url = f"https://www.okx.com/api/v5/market/candles?instId={inst_id}&bar={bar}&limit={limit}"
    payload: Dict[str, Any] = {}
    for attempt in range(3):
        try:
            payload = _http_get_json(url, timeout=8.0)
            if payload.get("code") == "0":
                break
        except Exception:
            if attempt == 2:
                raise
        time.sleep(0.25 * (attempt + 1))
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


def _aggregate_5m_to_15m(bars_5m: List[Dict[str, float]]) -> List[Dict[str, float]]:
    """Agrega velas de 5m em 15m localmente (1 unica chamada OKX por ativo, zero 429)."""
    step = 15 * 60 * 1000
    buckets: Dict[int, List[Dict[str, float]]] = {}
    for b in bars_5m:
        bts = (int(b["ts"]) // step) * step
        buckets.setdefault(bts, []).append(b)
    out: List[Dict[str, float]] = []
    for bts in sorted(buckets.keys()):
        grp = buckets[bts]
        if not grp:
            continue
        out.append({
            "ts": bts,
            "open": grp[0]["open"],
            "high": max(x["high"] for x in grp),
            "low": min(x["low"] for x in grp),
            "close": grp[-1]["close"],
            "volume": sum(x["volume"] for x in grp),
        })
    return out


def _fetch_okx_tickers_sync() -> Dict[str, Dict[str, float]]:
    """Coleta todos os tickers SWAP da OKX em 1 unica requisicao."""
    payload = _http_get_json("https://www.okx.com/api/v5/market/tickers?instType=SWAP", timeout=10.0)
    out: Dict[str, Dict[str, float]] = {}
    for t in payload.get("data", []):
        iid = t.get("instId", "")
        if not iid.endswith("-USDT-SWAP"):
            continue
        last = float(t.get("last", 0) or 0)
        vol_ccy = float(t.get("volCcy24h", 0) or 0)
        out[iid] = {"last": last, "vol_usdt_24h": vol_ccy * last}
    return out


def _fetch_okx_50x_crypto_universe_sync() -> List[Dict[str, Any]]:
    """Descobre ao vivo todas as criptomoedas USDT-SWAP da OKX com alavancagem >= 50x."""
    try:
        insts = _http_get_json("https://www.okx.com/api/v5/public/instruments?instType=SWAP", timeout=12.0).get("data", [])
        tickers = _fetch_okx_tickers_sync()
        items: List[Dict[str, Any]] = []
        for x in insts:
            if x.get("settleCcy") != "USDT" or x.get("state") != "live":
                continue
            iid = x.get("instId", "")
            coin = iid.replace("-USDT-SWAP", "")
            if coin in NON_CRYPTO_EXCLUSIONS:
                continue
            lev = int(float(x.get("lever", 0) or 0))
            if lev < 50:
                continue
            tk = tickers.get(iid, {})
            items.append({
                "symbol": iid,
                "coin": coin,
                "max_lever": lev,
                "vol_usdt_24h": tk.get("vol_usdt_24h", 0.0),
                "last": tk.get("last", 0.0),
            })
        if items:
            items.sort(key=lambda r: -r["vol_usdt_24h"])
            return items
    except Exception as exc:
        logger.warning(f"[SIGNALS] Fallback universo 66 criptos >=50x: {exc}")

    return [
        {"symbol": s, "coin": s.replace("-USDT-SWAP", ""), "max_lever": 50, "vol_usdt_24h": 0.0, "last": 0.0}
        for s in CRYPTO_50X_FALLBACK
    ]


class SignalRoomService:
    """Orquestra a Sala de Sinais (66 Criptos >=50x + Sniper 15m + Simulador SQLite + V241)."""

    def __init__(self) -> None:
        self._cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}
        self._ttl_sec: float = 90.0
        self._universe_cache: Tuple[float, List[Dict[str, Any]]] = (0.0, [])
        self._universe_ttl_sec: float = 6 * 3600.0
        self._v241_cfg = Rayner4HSnowballConfig()
        self._v241_eng = Rayner4HSnowballEngine(self._v241_cfg)

    def _get_universe_sync(self) -> List[Dict[str, Any]]:
        now = time.time()
        if self._universe_cache[1] and (now - self._universe_cache[0]) < self._universe_ttl_sec:
            return self._universe_cache[1]
        uni = _fetch_okx_50x_crypto_universe_sync()
        self._universe_cache = (now, uni)
        return uni

    async def update_simulations_live(self) -> Dict[str, Any]:
        """Atualiza precos das simulacoes OPEN em 1 chamada leve a OKX."""
        return await asyncio.to_thread(self._update_simulations_live_sync)

    def _update_simulations_live_sync(self) -> Dict[str, Any]:
        try:
            tickers = _fetch_okx_tickers_sync()
            prices = {sym: info["last"] for sym, info in tickers.items() if info.get("last", 0) > 0}
            return signal_audit_db.update_open_simulations(prices)
        except Exception as exc:
            logger.debug(f"[SIGNALS-LIVE] Erro ao atualizar tickers: {exc}")
            return {"updated": 0, "closed": 0}

    async def get_audit_view(self, coin: str = "ALL", status: str = "ALL", refresh_prices: bool = True) -> Dict[str, Any]:
        if refresh_prices:
            await self.update_simulations_live()
        return {
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "summary": signal_audit_db.get_summary_kpis(),
            "open_simulations": signal_audit_db.get_open_simulations(),
            "coin_ranking": signal_audit_db.get_coin_ranking(),
            "history": signal_audit_db.get_history(coin=coin, status=status, limit=300),
        }

    async def get_feed(self, timeframe: str = "4H", force_refresh: bool = False) -> Dict[str, Any]:
        tf = "1H" if str(timeframe).upper() == "1H" else "4H"
        now = time.time()
        cached = self._cache.get(tf)
        if not force_refresh and cached and (now - cached[0]) < self._ttl_sec:
            # Mesmo usando cache do radar 4H, atualiza os precos das simulacoes abertas
            await self.update_simulations_live()
            payload = dict(cached[1])
            payload["audit_summary"] = signal_audit_db.get_summary_kpis()
            payload["open_simulations"] = signal_audit_db.get_open_simulations()
            payload["coin_ranking"] = signal_audit_db.get_coin_ranking()
            payload["audit_history"] = signal_audit_db.get_history(limit=250)
            return payload

        payload = await asyncio.to_thread(self._scan_sync, tf)
        self._cache[tf] = (time.time(), payload)
        return payload

    def _scan_sync(self, tf: str) -> Dict[str, Any]:
        universe = self._get_universe_sync()
        meta_by_sym = {u["symbol"]: u for u in universe}
        symbols = [u["symbol"] for u in universe]

        # Garante ELITE 20 sempre presente
        for s in ELITE_20_UNIVERSE:
            if s not in meta_by_sym:
                symbols.append(s)
                meta_by_sym[s] = {"symbol": s, "coin": s.replace("-USDT-SWAP", ""), "max_lever": 50, "vol_usdt_24h": 0.0}

        candles_by_sym: Dict[str, List[Dict[str, float]]] = {}
        candles_4h_v241: Dict[str, List[Dict[str, float]]] = {}
        # A2 precisa de 220 velas 4H para EMA 200 + Donchian 40 + RSI 10 + ATR 14
        limit_tf = 100 if tf == "1H" else 220

        def _fetch_one(sym: str) -> Tuple[str, List[Dict[str, float]]]:
            try:
                return sym, _fetch_okx_candles_sync(sym, bar=tf, limit=limit_tf)
            except Exception as exc:
                logger.debug(f"[SIGNALS] skip {sym} ({tf}): {exc}")
                return sym, []

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
            for sym, bars in ex.map(_fetch_one, symbols):
                if bars:
                    candles_by_sym[sym] = bars
                    if tf == "4H" and sym in ELITE_20_UNIVERSE:
                        candles_4h_v241[sym] = bars

        # Se aba for 1H, puxa 4H da ELITE 20 para os Sinais Oficiais V242
        if tf != "4H":
            def _fetch_4h(sym: str) -> Tuple[str, List[Dict[str, float]]]:
                try:
                    return sym, _fetch_okx_candles_sync(sym, bar="4H", limit=220)
                except Exception:
                    return sym, []
            with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
                for sym, bars4 in ex.map(_fetch_4h, ELITE_20_UNIVERSE):
                    if bars4:
                        candles_4h_v241[sym] = bars4

        # 2. Farol BTC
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

        # 3. Aba V242 Oficial (ELITE 20 • 4H)
        regime_info = resolve_macro_regime(candles_4h_v241.get("BTC-USDT-SWAP"), self._v241_cfg)
        active_engine = regime_info["active_engine"]
        v241_items: List[Dict[str, Any]] = []
        for sym in ELITE_20_UNIVERSE:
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

        # 4. Motor Campeao A2 (V241 Expandido nas 66 Criptos >= 50x: B3 Turtle 40 no Bull + Rayner 4H no Bear
        #    com Stop Estrutural ATR + Trava +2.00% liquidos (+2.25% bruto) + Trailing 1.0% sem teto)
        mola_items: List[Dict[str, Any]] = []
        recent_history: List[Dict[str, Any]] = []
        a2_ready_to_open: List[Dict[str, Any]] = []

        for sym in symbols:
            bars = candles_by_sym.get(sym)
            if not bars or len(bars) < 60:
                continue
            meta = meta_by_sym.get(sym, {})
            info = self._v241_eng.inspect_symbol(sym, bars)
            if not info:
                continue
            sig_a2 = self._v241_eng.detect_signal(sym, bars, active_engine=active_engine)

            price = float(info["close"])
            atr14 = compute_atr(bars[-20:], 14)
            atr_pct = round((atr14 / price) * 100.0, 2) if price > 0 else 0.0
            res48 = max(float(b["high"]) for b in bars[-49:-1])
            sup48 = min(float(b["low"]) for b in bars[-49:-1])
            side_a2 = sig_a2["side"] if sig_a2 else (info["trend"] if info["trend"] in ("LONG", "SHORT") else ("LONG" if btc_dir >= 0 else "SHORT"))

            sl_mult = 2.5 if active_engine == "B3_TURTLE_40" else 3.0
            if sig_a2 and sig_a2.get("stop_loss"):
                stop_atr = round(float(sig_a2["stop_loss"]), 6)
            else:
                stop_atr = round((price - sl_mult * atr14) if side_a2 == "LONG" else (price + sl_mult * atr14), 6)
            stop_dist_pct = round(abs(price - stop_atr) / max(price, 1e-9) * 100.0, 2)

            if side_a2 == "LONG":
                lock_2pct_net = round(price * (1.0 + LOCK_GROSS_TRIGGER_PCT / 100.0), 6)
                target_px = res48
            else:
                lock_2pct_net = round(price * (1.0 - LOCK_GROSS_TRIGGER_PCT / 100.0), 6)
                target_px = sup48
            spread_pct = round(abs(target_px - price) / max(price, 1e-9) * 100.0, 2)

            rsi10 = round(float(info.get("rsi10", 50.0)), 1)
            dist_brk = round(float(info.get("dist_breakout_pct", 99.0)), 2)
            vol_ratio = round(float(info.get("vol_ratio", 1.0)), 2)
            vol_ok = bool(info.get("vol_ok", False))

            # Classificacao A2 de proximidade
            if sig_a2 is not None:
                status_a2 = "SINAL_A2_ATIVO"
                stage_lbl = f"GATILHO {active_engine}"
                score_a2 = 98
            elif (
                (active_engine == "RAYNER_4H" and ((side_a2 == "LONG" and rsi10 <= 36.0) or (side_a2 == "SHORT" and rsi10 >= 64.0)))
                or (active_engine == "B3_TURTLE_40" and dist_brk <= 2.5)
            ):
                status_a2 = "PROXIMO_GATILHO"
                stage_lbl = f"RSI {rsi10} (PERTO)" if active_engine == "RAYNER_4H" else f"A {dist_brk}% DO ROMP."
                score_a2 = 75
            else:
                status_a2 = "MONITORANDO"
                stage_lbl = f"RSI {rsi10}" if active_engine == "RAYNER_4H" else f"DIST {dist_brk}%"
                score_a2 = 30

            item_a2 = {
                "symbol": sym,
                "coin": sym.replace("-USDT-SWAP", ""),
                "is_elite11": sym in ELITE_20_UNIVERSE,
                "max_lever": int(meta.get("max_lever", 50)),
                "vol_usdt_24h": round(float(meta.get("vol_usdt_24h", 0.0)), 0),
                "timeframe": tf,
                "engine": active_engine,
                "side": side_a2,
                "status": status_a2,
                "score": score_a2,
                "price": price,
                "atr_pct": atr_pct,
                "rsi10": rsi10,
                "dist_breakout_pct": dist_brk,
                "stop_loss": stop_atr,
                "stop_1pct": stop_atr,  # compatibilidade de campo (Stop Estrutural ATR)
                "stop_dist_pct": stop_dist_pct,
                "lock_2pct_net": lock_2pct_net,
                "fee_slip_pct": OKX_FEE_SLIP_PCT,
                "target_sr": round(target_px, 6),
                "spread_pct": spread_pct,
                "vol_ratio": vol_ratio,
                "vol_ratio_3b": vol_ratio,
                "vol_strong": vol_ok,
                "btc_aligned": True if active_engine != "DEFESA_BAIXA_VOL" else False,
                "entry_15m_status": stage_lbl,
                "entry_15m_ready": sig_a2 is not None,
                "tactical_stage": "MONITORANDO_4H",
                "tactical_ready_5m": False,
                "sma_2h_aligned": False,
                "fired_ts": int(bars[-1]["ts"]),
                "ts": int(bars[-1]["ts"]),
            }
            mola_items.append(item_a2)
            if sig_a2 is not None and active_engine != "DEFESA_BAIXA_VOL":
                a2_ready_to_open.append(item_a2)

        # 4.5. Semaforo Tatico Vinculado aos Alertas (2H SMA 8/21 -> Pullback -> 5m 2o Candle)
        # Rodado nos sinais A2 ativos, proximos do gatilho e top 12 mais liquidas (max 20 chamadas leves)
        tactical_targets = [x for x in mola_items if x["status"] in ("SINAL_A2_ATIVO", "PROXIMO_GATILHO")]
        if len(tactical_targets) < 16:
            extras = sorted(
                [x for x in mola_items if x not in tactical_targets],
                key=lambda x: -x.get("vol_usdt_24h", 0.0),
            )[: (16 - len(tactical_targets))]
            tactical_targets.extend(extras)
        tactical_targets = tactical_targets[:20]

        def _eval_tactical(item: Dict[str, Any]) -> Tuple[Dict[str, Any], Dict[str, Any]]:
            try:
                bars2h = _fetch_okx_candles_sync(item["symbol"], bar="2H", limit=30)
                bars5 = _fetch_okx_candles_sync(item["symbol"], bar="5m", limit=100)
                bars15 = _aggregate_5m_to_15m(bars5)
                direction = 1 if item["side"] == "LONG" else -1
                return item, analyze_entry_15m_5m_2nd(bars15, bars5, direction, candles_2h=bars2h)
            except Exception:
                return item, {"entry_15m_status": "SEM_DADOS_5M", "entry_15m_ready": False, "sma_2h_aligned": False}

        if tactical_targets:
            with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
                for item, tinfo in ex.map(_eval_tactical, tactical_targets):
                    item["tactical_stage"] = tinfo.get("entry_15m_status", "MONITORANDO_4H")
                    item["tactical_ready_5m"] = bool(tinfo.get("entry_15m_ready", False))
                    item["sma_2h_aligned"] = bool(tinfo.get("sma_2h_aligned", False))

        # Abre simulacoes automaticas A2 (max 3 por direcao em 15 min, priorizando maior liquidez 24h)
        a2_ready_to_open.sort(key=lambda x: (-x.get("vol_usdt_24h", 0.0)))
        for item in a2_ready_to_open:
            if signal_audit_db.count_recent_opened(item["side"], minutes=15) >= 3:
                continue
            sig_key = f"A2_{item['symbol']}_{tf}_{item['fired_ts']}"
            signal_audit_db.open_simulation(
                signal_key=sig_key,
                symbol=item["symbol"],
                side=item["side"],
                entry_price=item["price"],
                target_sr=item["target_sr"],
                timeframe_macro=tf,
                entry_tf="A2-4H",
                vol_ratio_4h=item["vol_ratio"],
                notes=f"A2 {item['engine']} ({tf}) | Stop ATR ({item['stop_dist_pct']}%) | Lock +2% + Trail 1%",
                stop_loss_override=item["stop_loss"],
            )

        # 5. Atualiza todas as simulacoes OPEN com os precos mais recentes da OKX
        live_prices = {sym: float(bars[-1]["close"]) for sym, bars in candles_by_sym.items() if bars}
        signal_audit_db.update_open_simulations(live_prices)

        # Ordena: Sinal A2 Ativo primeiro -> Proximo do Gatilho -> Liquidez 24h
        mola_items.sort(key=lambda x: (not x["entry_15m_ready"], -x["score"], -x["vol_usdt_24h"]))

        return {
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "timeframe": tf,
            "universe_count": len(mola_items),
            "btc_beacon": "BULL" if btc_dir == 1 else ("BEAR" if btc_dir == -1 else "NEUTRO"),
            "v241_regime": regime_info,
            "v241_active_count": sum(1 for x in v241_items if x["signal_active"]),
            "mola_active_count": sum(1 for x in mola_items if x["status"] == "SINAL_A2_ATIVO"),
            "mola_armed_count": sum(1 for x in mola_items if x["status"] == "PROXIMO_GATILHO"),
            "entry_15m_ready_count": sum(1 for x in mola_items if x["entry_15m_ready"]),
            "v241_signals": v241_items,
            "mola_radar": mola_items,
            "recent_alerts": recent_history[:30],
            "audit_summary": signal_audit_db.get_summary_kpis(),
            "open_simulations": signal_audit_db.get_open_simulations(),
            "coin_ranking": signal_audit_db.get_coin_ranking(),
            "audit_history": signal_audit_db.get_history(limit=250),
        }


signal_room_service = SignalRoomService()
