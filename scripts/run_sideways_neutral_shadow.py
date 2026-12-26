# -*- coding: utf-8 -*-
"""
Daemon Shadow/Paper Ao Vivo — SidewaysNeutralEngine (10x Market-Neutral na OKX)
===============================================================================
Roda 100% isolado do Titan Engine (2H/30M) e sem alterações na UI:
  - Sub-banca isolada: $10,000.00
  - Alavancagem: 10x ($100,000.00 nocional = $50k Long + $50k Short, Vol-Parity)
  - Universo: 8 pares Tier 1/2 da OKX (BTC, ETH, SOL, XRP, BNB, DOGE, AVAX, LINK)
  - Coleta velas reais 1H + Mark Price ao vivo da OKX a cada 60 segundos
  - Persiste estado completo em `scratch/sideways_neutral_paper_state.json`
  - Grava log legível em `scratch/sideways_neutral_shadow.log`

Uso:
  python -u scripts/run_sideways_neutral_shadow.py          # roda continuamente (daemon)
  python -u scripts/run_sideways_neutral_shadow.py --once   # executa 1 ciclo ao vivo e sai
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

from backend.services.sideways_neutral_engine import (
    DEFAULT_TIER12_UNIVERSE,
    SidewaysNeutralConfig,
    SidewaysNeutralPaperRunner,
)

STATE_PATH = os.path.join(ROOT, "scratch", "sideways_neutral_paper_state.json")
LOG_PATH = os.path.join(ROOT, "scratch", "sideways_neutral_shadow.log")


def _log(msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    line = f"[{ts}] {msg}"
    print(line, flush=True)
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def _http_get_json(url: str, timeout: int = 12) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "1Crypten-Sideways-Shadow/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_live_okx_1h_and_tickers(
    symbols: Tuple[str, ...] = DEFAULT_TIER12_UNIVERSE,
    limit: int = 80,
) -> Tuple[Dict[str, List[Dict[str, float]]], Dict[str, float]]:
    """Busca velas 1H reais e últimos preços SWAP ao vivo da API pública da OKX."""
    candles_map: Dict[str, List[Dict[str, float]]] = {}
    live_prices: Dict[str, float] = {}

    # 1. Tickers ao vivo em 1 única chamada batch
    try:
        tick_resp = _http_get_json("https://www.okx.com/api/v5/market/tickers?instType=SWAP")
        sym_set = set(symbols)
        for row in tick_resp.get("data") or []:
            inst = row.get("instId")
            if inst in sym_set:
                live_prices[inst] = float(row["last"])
    except Exception as exc:
        _log(f"[WARN] Falha ao buscar tickers batch OKX: {exc}")

    # 2. Velas 1H de cada um dos 8 pares Tier 1/2
    for sym in symbols:
        url = f"https://www.okx.com/api/v5/market/candles?instId={sym}&bar=1H&limit={limit}"
        try:
            payload = _http_get_json(url)
            rows = payload.get("data") or []
            parsed = [
                {
                    "ts": int(r[0]),
                    "open": float(r[1]),
                    "high": float(r[2]),
                    "low": float(r[3]),
                    "close": float(r[4]),
                    "volume": float(r[5]),
                }
                for r in rows
            ]
            parsed.sort(key=lambda x: x["ts"])
            if parsed:
                candles_map[sym] = parsed
                if sym not in live_prices:
                    live_prices[sym] = parsed[-1]["close"]
        except Exception as exc:
            _log(f"[WARN] Falha ao buscar velas 1H de {sym}: {exc}")
        time.sleep(0.08)

    return candles_map, live_prices


def main() -> None:
    parser = argparse.ArgumentParser(description="SidewaysNeutralEngine Live OKX Shadow Daemon")
    parser.add_argument("--once", action="store_true", help="Executa apenas 1 ciclo ao vivo e encerra")
    parser.add_argument("--leverage", type=float, default=10.0, help="Alavancagem isolada (default: 10.0x)")
    parser.add_argument("--balance", type=float, default=10000.0, help="Sub-banca isolada USD (default: 10000)")
    parser.add_argument("--interval", type=int, default=60, help="Intervalo de polling em segundos (default: 60)")
    args = parser.parse_args()

    cfg = SidewaysNeutralConfig(
        initial_balance=args.balance,
        total_notional=args.balance * args.leverage,
        execution_mode="MAKER",
        min_z_spread=1.15,
        max_btc_24h_move=0.055,
        max_hold_bars=24,
        z_exit_reversion=0.15,
        stop_loss_pct=0.030,
        take_profit_pct=0.045,
    )
    runner = SidewaysNeutralPaperRunner(config=cfg, state_path=STATE_PATH)

    _log(
        f"INICIADO SidewaysNeutralShadow | Sub-Banca=${cfg.initial_balance:,.2f} | "
        f"Alavancagem={args.leverage:.1f}x | Nocional=${cfg.total_notional:,.0f} | "
        f"Modo={cfg.execution_mode} | SaldoAtual=${runner.balance:,.2f} | "
        f"CestaAtiva={'SIM' if runner.active_basket else 'NAO'}"
    )

    while True:
        try:
            now_iso = datetime.now(timezone.utc).isoformat()
            candles_map, live_prices = fetch_live_okx_1h_and_tickers()
            if len(candles_map) < len(DEFAULT_TIER12_UNIVERSE):
                _log(f"[WARN] Apenas {len(candles_map)}/{len(DEFAULT_TIER12_UNIVERSE)} pares coletados. Aguardando próximo ciclo.")
            else:
                res = runner.step_live(candles_map, live_prices=live_prices, now_iso=now_iso)
                act = res.get("action")
                if act == "OPENED_BASKET":
                    b = res["basket"]
                    _log(
                        f"[OPENED_BASKET] Z={b['z_spread_entry']:.3f} | "
                        f"LONG={list(b['long_legs'].keys())} | SHORT={list(b['short_legs'].keys())} | "
                        f"Nocional=${cfg.total_notional:,.0f}"
                    )
                elif act == "CLOSED_BASKET":
                    rec = res["record"]
                    _log(
                        f"[CLOSED_BASKET] ({rec['reason']}) | Net=${rec['net_pnl']:+,.2f} | "
                        f"Held={rec['bars_held']}h | NovoSaldo=${rec['balance_after']:,.2f}"
                    )
                elif act == "HOLDING":
                    _log(
                        f"[HOLDING] Held={res['bars_held']}h/{cfg.max_hold_bars}h | "
                        f"MTM=${res['mtm_usd']:+,.2f} | Saldo=${runner.balance:,.2f}"
                    )
                else:
                    _log(
                        f"[WAIT] Z={res.get('z_spread', 0):.3f} (min {cfg.min_z_spread}) | "
                        f"BTCGate={res.get('btc_gate')} | Saldo=${runner.balance:,.2f}"
                    )
        except Exception as exc:
            _log(f"[ERROR] Exceção no ciclo shadow: {exc}")

        if args.once:
            break
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
