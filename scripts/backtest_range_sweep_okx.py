# -*- coding: utf-8 -*-
"""
Backtest Walk-Forward & Auditoria Quantitativa — RangeSweepEngine (Opção A)
==========================================================================
Coleta velas reais de 15m da OKX (Tier 1 & Tier 2 — 30 dias ~ 2880 velas/par),
aplica fricção real institucional (TAKER vs MAKER + Slippage + Funding 8h),
divide em Walk-Forward 70% In-Sample / 30% Out-of-Sample e executa
teste de sensibilidade de parâmetros (platôs vs picos).
"""

import json
import os
import sys
import time
import urllib.request
from typing import Dict, List

# Garantir raiz do projeto no sys.path
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from backend.services.range_sweep_engine import RangeSweepConfig, simulate_backtest


SYMBOLS = [
    "BTC-USDT-SWAP",
    "ETH-USDT-SWAP",
    "SOL-USDT-SWAP",
    "XRP-USDT-SWAP",
    "BNB-USDT-SWAP",
    "DOGE-USDT-SWAP",
    "AVAX-USDT-SWAP",
    "LINK-USDT-SWAP",
]

CACHE_PATH = os.path.join(ROOT, "scratch", "okx_15m_range_sweep_cache.json")


def fetch_okx_15m_candles(inst_id: str, target_bars: int = 2880) -> List[Dict[str, float]]:
    """Coleta até `target_bars` velas de 15m (~30 dias) via API pública da OKX."""
    all_rows: Dict[int, Dict[str, float]] = {}
    after = ""
    base_url = "https://www.okx.com/api/v5/market/history-candles"

    # Primeiro pega os mais recentes via /candles, depois pagina via /history-candles
    for page in range(35):
        if len(all_rows) >= target_bars:
            break
        endpoint = "https://www.okx.com/api/v5/market/candles" if page == 0 else base_url
        url = f"{endpoint}?instId={inst_id}&bar=15m&limit=100"
        if after:
            url += f"&after={after}"

        req = urllib.request.Request(url, headers={"User-Agent": "1Crypten-Quant-Auditor/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            print(f"[WARN] Falha ao buscar {inst_id} p.{page}: {exc}")
            time.sleep(0.6)
            continue

        data = payload.get("data") or []
        if not data:
            break

        oldest_ts = None
        for row in data:
            ts = int(row[0])
            all_rows[ts] = {
                "ts": ts,
                "open": float(row[1]),
                "high": float(row[2]),
                "low": float(row[3]),
                "close": float(row[4]),
                "volume": float(row[5]),
            }
            if oldest_ts is None or ts < oldest_ts:
                oldest_ts = ts

        if oldest_ts is None:
            break
        after = str(oldest_ts)
        time.sleep(0.12)

    ordered = [all_rows[k] for k in sorted(all_rows.keys())]
    return ordered[-target_bars:]


def load_or_fetch_data(target_bars: int = 2880, force_refresh: bool = False) -> Dict[str, List[Dict[str, float]]]:
    os.makedirs(os.path.dirname(CACHE_PATH), exist_ok=True)
    if (not force_refresh) and os.path.exists(CACHE_PATH):
        with open(CACHE_PATH, "r", encoding="utf-8") as f:
            cached = json.load(f)
        if len(cached) == len(SYMBOLS) and all(len(v) >= 1000 for v in cached.values()):
            print(f"[CACHE] Carregados {len(cached)} pares de {CACHE_PATH}")
            return cached

    dataset: Dict[str, List[Dict[str, float]]] = {}
    for sym in SYMBOLS:
        print(f"[OKX] Baixando {target_bars} velas 15m de {sym}...")
        bars = fetch_okx_15m_candles(sym, target_bars=target_bars)
        print(f"      -> {len(bars)} velas obtidas.")
        if bars:
            dataset[sym] = bars

    with open(CACHE_PATH, "w", encoding="utf-8") as f:
        json.dump(dataset, f)
    return dataset


def split_walk_forward(dataset: Dict[str, List[Dict[str, float]]], train_ratio: float = 0.70):
    in_sample = {}
    out_sample = {}
    for sym, bars in dataset.items():
        cut = int(len(bars) * train_ratio)
        in_sample[sym] = bars[:cut]
        # Inclui 80 barras de warmup no OOS para indicadores não começarem vazios
        out_sample[sym] = bars[max(0, cut - 80):]
    return in_sample, out_sample


def print_summary(label: str, rep: dict):
    print(f"\n--- {label} ({rep['execution_mode']}) ---")
    print(
        f"Trades: {rep['total_trades']} (W:{rep['wins']} / L:{rep['losses']}) | "
        f"WinRate: {rep['win_rate']:.1f}% | PF: {rep['profit_factor']:.2f} | "
        f"W/L: {rep['win_loss_ratio']:.2f}x"
    )
    print(
        f"Net PnL: ${rep['net_pnl']:+,.2f} ({rep['roi_pct']:+.2f}%) | "
        f"Expectancy: ${rep['expectancy_usd']:+,.2f}/trade | "
        f"MaxDD: ${rep['max_drawdown_usd']:,.2f} ({rep['max_drawdown_pct']:.2f}%)"
    )
    print(
        f"Fees: ${rep['total_fees_usd']:,.2f} | Funding: ${rep['total_funding_usd']:,.2f} | "
        f"Median MAE(W): {rep['median_mae_win_pct']:.2f}% | Median MFE(W): {rep['median_mfe_win_pct']:.2f}%"
    )
    print(f"Exits: {rep['by_reason']}")


def main():
    dataset = load_or_fetch_data(target_bars=2880)
    in_sample, out_sample = split_walk_forward(dataset, train_ratio=0.70)

    print("\n============================================================")
    print("  1. BASELINE 30 DIAS OKX — TAKER vs MAKER")
    print("============================================================")
    for mode in ("TAKER", "MAKER"):
        cfg = RangeSweepConfig(execution_mode=mode)
        rep_full = simulate_backtest(dataset, cfg)
        rep_is = simulate_backtest(in_sample, cfg)
        rep_oos = simulate_backtest(out_sample, cfg)
        print_summary(f"FULL 30D", rep_full)
        print_summary(f"IN-SAMPLE (70%)", rep_is)
        print_summary(f"OUT-OF-SAMPLE (30%)", rep_oos)

    print("\n============================================================")
    print("  2. TESTE DE SENSIBILIDADE (PLATÔS) — MAKER vs TAKER")
    print("============================================================")
    grid = [
        ("Conservative (H<=0.45, ADX<=22, Wick>=0.32)", dict(max_hurst=0.45, max_adx=22.0, min_wick_ratio=0.32, min_vwap_dist_pct=0.0050)),
        ("Default      (H<=0.48, ADX<=24, Wick>=0.28)", dict(max_hurst=0.48, max_adx=24.0, min_wick_ratio=0.28, min_vwap_dist_pct=0.0045)),
        ("Relaxed      (H<=0.52, ADX<=26, Wick>=0.22)", dict(max_hurst=0.52, max_adx=26.0, min_wick_ratio=0.22, min_vwap_dist_pct=0.0040)),
        ("Tighter VWAP (H<=0.48, ADX<=24, VWAP>=0.60%)", dict(max_hurst=0.48, max_adx=24.0, min_wick_ratio=0.28, min_vwap_dist_pct=0.0060)),
        ("Wider Range  (Lookback=28 / 7h, H<=0.50)", dict(range_lookback=28, max_hurst=0.50, max_adx=25.0, min_wick_ratio=0.25, min_vwap_dist_pct=0.0050)),
    ]

    for mode in ("TAKER", "MAKER"):
        print(f"\n[SENSITIVITY GRID — {mode}]")
        for name, overrides in grid:
            cfg = RangeSweepConfig(execution_mode=mode, **overrides)
            r_is = simulate_backtest(in_sample, cfg)
            r_oos = simulate_backtest(out_sample, cfg)
            print(
                f"  {name:45s} | "
                f"IS: {r_is['total_trades']:3d}t PF={r_is['profit_factor']:4.2f} PnL=${r_is['net_pnl']:+8.2f} | "
                f"OOS: {r_oos['total_trades']:3d}t PF={r_oos['profit_factor']:4.2f} PnL=${r_oos['net_pnl']:+8.2f}"
            )


if __name__ == "__main__":
    main()
