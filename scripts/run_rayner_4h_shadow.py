# -*- coding: utf-8 -*-
"""
Daemon Shadow/Paper Ao Vivo — Motor #2: Rayner4HSnowballEngine (ELITE 11, 4H EMA200 + RSI10)
============================================================================================
Roda 100% isolado do Titan Engine e sem alterações na UI:
  - Banca Simulada: $100,000.00 Margem Cruzada (lote $10,000)
  - Escada Dinâmica Blindada (Perfil A+): 10x (<$95k) -> 20x ($95k..$115k) -> 50x (>=$115k)
  - Slots Ilimitados no Risco Zero (BE em 1.2 ATR -> trava +0.20%), máx. 1 ordem em risco vivo
  - Universo Curado ELITE 11: BTC, ETH, SOL, XRP, BNB, DOGE, AVAX, LINK, ARB, SUI, LTC
  - Coleta velas 4H reais (limit=240 p/ EMA200) + Mark Prices SWAP da OKX a cada 60 segundos
  - Estado persistido em `scratch/rayner_4h_snowball_state.json`
  - Log em `scratch/rayner_4h_shadow.log`
"""

import argparse
from datetime import datetime, timezone
import json
import os
import sys
import time
import urllib.request
from typing import Dict, List, Tuple

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from backend.services.rayner_4h_snowball_engine import (
    ELITE_20_UNIVERSE,
    Rayner4HPaperRunner,
    Rayner4HSnowballConfig,
)

STATE_PATH = os.path.join(ROOT, "scratch", "rayner_4h_snowball_state.json")
LOG_PATH = os.path.join(ROOT, "scratch", "rayner_4h_shadow.log")


def _log(msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def _http_get_json(url: str, timeout: int = 12) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "1Crypten-Rayner4H-Shadow/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_okx_4h_240_and_tickers(
    symbols: Tuple[str, ...] = ELITE_20_UNIVERSE,
) -> Tuple[Dict[str, List[Dict[str, float]]], Dict[str, float]]:
    """Coleta 240 velas 4H (3 páginas de 100) + Mark Prices ao vivo na OKX."""
    candles_map: Dict[str, List[Dict[str, float]]] = {}
    live_prices: Dict[str, float] = {}

    try:
        tick_resp = _http_get_json("https://www.okx.com/api/v5/market/tickers?instType=SWAP")
        sym_set = set(symbols)
        for row in tick_resp.get("data") or []:
            inst = row.get("instId")
            if inst in sym_set:
                live_prices[inst] = float(row["last"])
    except Exception as exc:
        _log(f"[WARN] Falha ao buscar tickers OKX: {exc}")

    for sym in symbols:
        rows_by_ts: Dict[int, Dict[str, float]] = {}
        after = ""
        for page in range(3):
            endpoint = (
                "https://www.okx.com/api/v5/market/candles"
                if page == 0
                else "https://www.okx.com/api/v5/market/history-candles"
            )
            url = f"{endpoint}?instId={sym}&bar=4H&limit=100"
            if after:
                url += f"&after={after}"
            try:
                payload = _http_get_json(url)
                data = payload.get("data") or []
                if not data:
                    break
                oldest = None
                for r in data:
                    ts = int(r[0])
                    rows_by_ts[ts] = {
                        "ts": ts,
                        "open": float(r[1]),
                        "high": float(r[2]),
                        "low": float(r[3]),
                        "close": float(r[4]),
                        "volume": float(r[5]),
                    }
                    if oldest is None or ts < oldest:
                        oldest = ts
                if oldest is None:
                    break
                after = str(oldest)
            except Exception as exc:
                _log(f"[WARN] Falha ao buscar 4H {sym} p.{page}: {exc}")
                break
            time.sleep(0.06)

        if len(rows_by_ts) >= 210:
            ordered = [rows_by_ts[k] for k in sorted(rows_by_ts.keys())]
            candles_map[sym] = ordered
            if sym not in live_prices:
                live_prices[sym] = ordered[-1]["close"]

    return candles_map, live_prices


def _check_laya_news_pause() -> Tuple[bool, str]:
    """Consulta o Laya News Sentinel local para pausar novas entradas durante Cisne Negro."""
    try:
        data = _http_get_json("http://localhost:8085/api/v1/laya/news-sentinel", timeout=3)
        if data.get("should_pause_new_entries"):
            return True, str(data.get("pause_reason") or "BLACK_SWAN_PAUSE")
    except Exception:
        pass
    return False, ""


def main() -> None:
    parser = argparse.ArgumentParser(description="Motor #2 Rayner4HSnowball Live OKX Shadow Daemon")
    parser.add_argument("--once", action="store_true", help="Executa 1 ciclo ao vivo e encerra")
    parser.add_argument("--interval", type=int, default=60, help="Intervalo de polling em segundos (default: 60)")
    args = parser.parse_args()

    cfg = Rayner4HSnowballConfig()
    runner = Rayner4HPaperRunner(config=cfg, state_path=STATE_PATH)

    _log(
        f"INICIADO Rayner4HSnowballShadow | Universo=ELITE_11 | BancaBase=${cfg.initial_balance:,.2f} | "
        f"SaldoAtual=${runner.balance:,.2f} | Escada=10x/20x/50x | Modo={cfg.execution_mode} | "
        f"SlotsAbertos={len(runner.active_positions)}"
    )

    while True:
        try:
            now_iso = datetime.now(timezone.utc).isoformat()
            candles_map, live_prices = fetch_okx_4h_240_and_tickers()
            if len(candles_map) < 8:
                _log(f"[WARN] Apenas {len(candles_map)}/11 pares 4H coletados. Aguardando próximo ciclo.")
            else:
                news_paused, news_reason = _check_laya_news_pause()
                if news_paused:
                    _log(f"[LAYA-NEWS-GUARD] Pausa anti-cisne negro ativa: {news_reason}")
                res = runner.step_live(
                    candles_map,
                    live_prices=live_prices,
                    now_iso=now_iso,
                    pause_new_entries=news_paused,
                )
                for ev in res.get("events", []):
                    et = ev.get("event")
                    if et == "OPENED":
                        p = ev["position"]
                        _log(
                            f"[OPENED] {p['symbol']} {p['side']} | Lev={p['leverage']:.0f}x (${p['notional']:,.0f}) | "
                            f"Entry={p['entry_price']:.4f} | SL={p['stop_loss']:.4f} | BE_Trig={p['be_trigger_price']:.4f}"
                        )
                    elif et == "ZERO_RISK_LOCKED":
                        _log(f"[ZERO_RISK] {ev['symbol']} atingiu 1.2 ATR -> SL travado em {ev['new_sl']:.4f} (Novo slot liberado)")
                    elif et == "CLOSED":
                        rec = ev["record"]
                        _log(
                            f"[CLOSED] {rec['symbol']} {rec['side']} ({rec['reason']}) | "
                            f"Net=${rec['net_pnl']:+,.2f} | Held={rec['bars_held']*4}h | Saldo=${rec['balance_after']:,.2f}"
                        )

                if not res.get("events"):
                    radar = runner.last_scan.get("radar", [])
                    low_r = radar[0] if radar else {}
                    high_r = radar[-1] if radar else {}
                    _log(
                        f"[SCAN] Slots={res['open_slots']} | Lev={res['dynamic_leverage']:.0f}x | "
                        f"Saldo=${res['balance']:,.2f} | MinRSI={low_r.get('symbol','')}({low_r.get('rsi10','')}) | "
                        f"MaxRSI={high_r.get('symbol','')}({high_r.get('rsi10','')})"
                    )
        except Exception as exc:
            _log(f"[ERROR] Exceção no ciclo Motor #2: {exc}")

        if args.once:
            break
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
