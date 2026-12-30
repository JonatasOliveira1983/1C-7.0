# -*- coding: utf-8 -*-
"""
Elite11IntelService (V238) — Raio-X Institucional Profundo dos 11 Pares (OKX)
=============================================================================
Coleta em paralelo com cache de 30s todos os dados institucionais da OKX para
os 11 pares da ELITE 11 (zero risco de rate-limit 429):
  - Indicadores 4H M2 (close, EMA200, RSI10, ATR14, Stop 3 ATR, BE 1.2 ATR)
  - Long/Short Account Ratio (OKX Rubik 5m/1H) + classificacao de crowd
  - Open Interest em USD (OKX public/open-interest)
  - Funding Rate atual (8h em %) + proximo settlement (OKX public/funding-rate)
  - Suporte & Resistencia estruturais de 4H (janela 84 velas = 14 dias)
  - Zonas de Liquidacao (Ima de Short Squeeze acima & Pool de Long Liquidation abaixo)
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from typing import Any, Dict, List, Optional

import httpx

logger = logging.getLogger("1CRYPTEN-ELITE11-INTEL")

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
_STATE_PATH = os.path.join(_ROOT, "scratch", "rayner_4h_snowball_state.json")

ELITE_11_LIST = [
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
    "HYPE-USDT-SWAP",
    "STRK-USDT-SWAP",
    "ENA-USDT-SWAP",
    "FIL-USDT-SWAP",
    "ONDO-USDT-SWAP",
    "PEPE-USDT-SWAP",
    "ZEC-USDT-SWAP",
    "WLD-USDT-SWAP",
    "UNI-USDT-SWAP",
]


def compute_sr_and_liquidations(
    price: float,
    highs: List[float],
    lows: List[float],
    atr14: float = 0.0,
) -> Dict[str, Any]:
    """Calcula Suporte/Resistencia estruturais (4H 14d) e Zonas de Liquidacao (25x/50x)."""
    px = float(price or 0.0)
    if px <= 0:
        return {
            "support_4h": 0.0,
            "resistance_4h": 0.0,
            "dist_support_pct": 0.0,
            "dist_resistance_pct": 0.0,
            "liq_short_zone": 0.0,
            "liq_long_zone": 0.0,
            "liq_magnet": "NEUTRO",
        }

    # Suporte e Resistencia estruturais (14 dias de 4H = 84 velas)
    recent_h = [float(x) for x in highs if float(x) > 0]
    recent_l = [float(x) for x in lows if float(x) > 0]
    res_4h = max(recent_h) if recent_h else px * 1.035
    sup_4h = min(recent_l) if recent_l else px * 0.965

    # Garante que S1 < px < R1 mesmo em rompimento extremo
    if res_4h <= px * 1.001:
        res_4h = px * (1.0 + max(0.02, (atr14 * 2.0 / px) if atr14 > 0 else 0.025))
    if sup_4h >= px * 0.999:
        sup_4h = px * (1.0 - max(0.02, (atr14 * 2.0 / px) if atr14 > 0 else 0.025))

    # Zonas de Liquidacao (clusters de alavancados 25x-50x = ~2.2% a 4.0% alem do preco / pivos)
    atr_step = (atr14 * 2.2) if atr14 > 0 else (px * 0.025)
    liq_short = min(res_4h * 1.004, px + max(px * 0.022, atr_step))
    liq_long = max(sup_4h * 0.996, px - max(px * 0.022, atr_step))

    dist_sup = round(((px - sup_4h) / px) * 100.0, 2)
    dist_res = round(((res_4h - px) / px) * 100.0, 2)
    dist_liq_up = ((liq_short - px) / px) * 100.0
    dist_liq_dn = ((px - liq_long) / px) * 100.0

    if dist_liq_up < dist_liq_dn * 0.85:
        magnet = "SHORT_SQUEEZE_ACIMA"
    elif dist_liq_dn < dist_liq_up * 0.85:
        magnet = "LONG_LIQ_ABAIXO"
    else:
        magnet = "EQUILIBRADO"

    return {
        "support_4h": round(sup_4h, 6),
        "resistance_4h": round(res_4h, 6),
        "dist_support_pct": dist_sup,
        "dist_resistance_pct": dist_res,
        "liq_short_zone": round(liq_short, 6),
        "liq_long_zone": round(liq_long, 6),
        "liq_magnet": magnet,
    }


def classify_lsr_crowd(lsr: float) -> str:
    if lsr >= 1.50:
        return "VAREJO_SUPER_LONG"
    if lsr >= 1.20:
        return "LONG_DOMINANTE"
    if lsr <= 0.75:
        return "VAREJO_SUPER_SHORT"
    if lsr <= 0.92:
        return "SHORT_DOMINANTE"
    return "EQUILIBRADO"


class Elite11IntelService:
    CACHE_TTL_SEC: float = 30.0

    def __init__(self) -> None:
        self._cache: Optional[Dict[str, Any]] = None
        self._cache_ts: float = 0.0
        self._lock = asyncio.Lock()

    def _load_m2_radar_map(self) -> Dict[str, Dict[str, Any]]:
        if not os.path.exists(_STATE_PATH):
            return {}
        try:
            with open(_STATE_PATH, "r", encoding="utf-8") as f:
                st = json.load(f)
            radar = (st.get("last_scan") or {}).get("radar") or []
            return {str(r.get("symbol")): r for r in radar if r.get("symbol")}
        except Exception:
            return {}

    async def _fetch_coin_okx_intel(
        self,
        client: httpx.AsyncClient,
        inst_id: str,
        m2_row: Dict[str, Any],
    ) -> Dict[str, Any]:
        ccy = inst_id.replace("-USDT-SWAP", "")
        price = float(m2_row.get("close") or 0.0)
        ema200 = float(m2_row.get("ema200") or 0.0)
        rsi10 = float(m2_row.get("rsi10") or 50.0)
        atr14 = float(m2_row.get("atr14") or 0.0)
        trend = str(m2_row.get("trend") or ("BULL" if (price > ema200 > 0) else "BEAR")).upper()

        lsr = 1.0
        oi_usd = 0.0
        funding_pct = 0.0
        next_funding_ts = 0
        highs: List[float] = []
        lows: List[float] = []

        async def _get(url: str) -> Dict[str, Any]:
            try:
                r = await client.get(url)
                if r.status_code == 200:
                    return r.json()
            except Exception:
                pass
            return {}

        lsr_res, oi_res, fund_res, kline_res = await asyncio.gather(
            _get(f"https://www.okx.com/api/v5/rubik/stat/contracts/long-short-account-ratio?ccy={ccy}&period=1H"),
            _get(f"https://www.okx.com/api/v5/public/open-interest?instType=SWAP&instId={inst_id}"),
            _get(f"https://www.okx.com/api/v5/public/funding-rate?instId={inst_id}"),
            _get(f"https://www.okx.com/api/v5/market/candles?instId={inst_id}&bar=4H&limit=84"),
        )

        # LSR
        lsr_data = lsr_res.get("data") or []
        if lsr_data and len(lsr_data[0]) >= 2:
            try:
                lsr = float(lsr_data[0][1])
            except Exception:
                pass

        # Funding
        f_data = fund_res.get("data") or []
        if f_data:
            try:
                funding_pct = round(float(f_data[0].get("fundingRate", 0.0)) * 100.0, 4)
                next_funding_ts = int(f_data[0].get("nextFundingTime") or 0)
            except Exception:
                pass

        # Candles 4H (14d) para S/R e fallback de preco/ATR
        k_data = kline_res.get("data") or []
        if k_data:
            for row in k_data:
                try:
                    highs.append(float(row[2]))
                    lows.append(float(row[3]))
                except Exception:
                    pass
            if price <= 0:
                try:
                    price = float(k_data[0][4])
                except Exception:
                    pass
            if atr14 <= 0 and len(k_data) >= 15:
                trs = []
                for idx in range(14):
                    h = float(k_data[idx][2])
                    l = float(k_data[idx][3])
                    pc = float(k_data[idx + 1][4])
                    trs.append(max(h - l, abs(h - pc), abs(l - pc)))
                atr14 = sum(trs) / len(trs)

        # Open Interest em USD
        oi_data = oi_res.get("data") or []
        if oi_data:
            try:
                oi_ccy = float(oi_data[0].get("oiCcy") or 0.0)
                oi_usd = round(oi_ccy * price, 2) if price > 0 else 0.0
            except Exception:
                pass

        sr_liq = compute_sr_and_liquidations(price=price, highs=highs, lows=lows, atr14=atr14)
        ema50 = float(m2_row.get("ema50") or 0.0)
        hh40 = float(m2_row.get("hh40") or (max(highs[1:41]) if len(highs) >= 41 else 0.0))
        ll40 = float(m2_row.get("ll40") or (min(lows[1:41]) if len(lows) >= 41 else 0.0))
        dist_ema_pct = round(((price - ema200) / ema200) * 100.0, 2) if ema200 > 0 else 0.0
        atr_pct = round((atr14 / price) * 100.0, 2) if (price > 0 and atr14 > 0) else 0.0

        is_bull = trend == "BULL"
        dist_trigger = round(max(0.0, rsi10 - 30.0) if is_bull else max(0.0, 70.0 - rsi10), 2)
        if is_bull and hh40 > 0:
            dist_brk = round(max(0.0, ((hh40 - price) / max(price, 1e-9)) * 100.0), 2)
            brk_side = "LONG > HH40"
        elif trend == "BEAR" and ll40 > 0:
            dist_brk = round(max(0.0, ((price - ll40) / max(price, 1e-9)) * 100.0), 2)
            brk_side = "SHORT < LL40"
        else:
            d_up = ((hh40 - price) / max(price, 1e-9) * 100.0) if hh40 > 0 else 99.0
            d_dn = ((price - ll40) / max(price, 1e-9) * 100.0) if ll40 > 0 else 99.0
            dist_brk = round(max(0.0, min(d_up, d_dn)), 2)
            brk_side = "AGUARDANDO EMA50/200"

        sl_preview = round(price - 2.5 * atr14, 6) if is_bull else round(price + 2.5 * atr14, 6)
        be_preview = round(price + 1.8 * atr14, 6) if is_bull else round(price - 1.8 * atr14, 6)
        tier_cap = float(m2_row.get("tier_cap_usd") or (3_000_000.0 if ccy in ("BTC", "ETH") else (1_200_000.0 if ccy in ("SOL", "XRP", "BNB", "DOGE") else 500_000.0)))

        return {
            "symbol": inst_id,
            "coin": ccy,
            "price": round(price, 6),
            "trend": trend,
            "ema50": round(ema50, 6),
            "ema200": round(ema200, 6),
            "hh40": round(hh40, 6),
            "ll40": round(ll40, 6),
            "dist_breakout_pct": dist_brk,
            "breakout_side": brk_side,
            "tier_cap_usd": tier_cap,
            "dist_ema200_pct": dist_ema_pct,
            "rsi10": round(rsi10, 2),
            "trigger_side": brk_side,
            "dist_trigger_pts": dist_trigger,
            "atr14": round(atr14, 6),
            "atr_pct": atr_pct,
            "sl_preview_2_5atr": sl_preview,
            "be_preview_1_8atr": be_preview,
            "sl_preview_3atr": sl_preview,
            "be_preview_1_2atr": be_preview,
            "lsr": round(lsr, 2),
            "lsr_regime": classify_lsr_crowd(lsr),
            "oi_usd": oi_usd,
            "funding_rate_8h_pct": funding_pct,
            "next_funding_ts": next_funding_ts,
            **sr_liq,
        }

    async def get_intel(self, force: bool = False) -> Dict[str, Any]:
        now = time.time()
        if not force and self._cache is not None and (now - self._cache_ts) < self.CACHE_TTL_SEC:
            return self._cache

        async with self._lock:
            now = time.time()
            if not force and self._cache is not None and (now - self._cache_ts) < self.CACHE_TTL_SEC:
                return self._cache

            m2_map = self._load_m2_radar_map()
            headers = {"User-Agent": "1Crypten-Elite11-Intel/2.38"}
            async with httpx.AsyncClient(timeout=8.0, headers=headers) as client:
                tasks = [
                    self._fetch_coin_okx_intel(client, sym, m2_map.get(sym, {}))
                    for sym in ELITE_11_LIST
                ]
                results = await asyncio.gather(*tasks, return_exceptions=True)

            pairs: List[Dict[str, Any]] = [r for r in results if isinstance(r, dict)]
            pairs.sort(key=lambda x: x.get("dist_trigger_pts", 99.0))

            payload = {
                "universe": "ELITE_11",
                "count": len(pairs),
                "updated_at_ts": round(time.time(), 2),
                "pairs": pairs,
                "by_coin": {p["coin"]: p for p in pairs},
            }
            self._cache = payload
            self._cache_ts = time.time()
            return payload


elite11_intel_service = Elite11IntelService()
