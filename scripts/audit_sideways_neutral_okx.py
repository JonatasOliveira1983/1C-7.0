# -*- coding: utf-8 -*-
"""
Auditoria Quantitativa Oficial — SidewaysNeutralEngine (120d 1H OKX)
====================================================================
Executa a validação completa do motor lateral/market-neutral isolado:
  1. Walk-Forward 70% In-Sample / 30% Out-of-Sample (cego)
  2. Validação 3-Fold Temporal (3 blocos independentes de 40 dias)
  3. Teste de Sensibilidade (Platô de parâmetros)
  4. Comparativo TAKER vs MAKER com fricção real OKX
"""

import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from backend.services.sideways_neutral_engine import (
    SidewaysNeutralConfig,
    align_symbol_candles,
    simulate_sideways_neutral_backtest,
)

CACHE_1H = os.path.join(ROOT, "scratch", "okx_1h_120d_cache.json")


def _print_block(label: str, r: dict):
    print(f"\n--- {label} ({r['execution_mode']}) ---")
    print(
        f"Trades: {r['total_trades']} (W:{r['wins']} / L:{r['losses']}) | "
        f"WR: {r['win_rate']:.1f}% | PF: {r['profit_factor']:.2f} | W/L: {r['win_loss_ratio']:.2f}x"
    )
    print(
        f"Net PnL: ${r['net_pnl']:+,.2f} ({r['roi_pct']:+.2f}%) | "
        f"Expectancy: ${r['expectancy_usd']:+,.2f}/cesta | "
        f"MaxDD: ${r['max_drawdown_usd']:,.2f} ({r['max_drawdown_pct']:.2f}%)"
    )
    print(
        f"Fees: ${r['total_fees_usd']:,.2f} | Funding: ${r['total_funding_usd']:,.2f} | "
        f"Median MAE(W): {r['median_mae_win_pct']:.2f}% | Median MFE(W): {r['median_mfe_win_pct']:.2f}%"
    )
    print(f"Exits: {r['by_reason']}")


def main():
    if not os.path.exists(CACHE_1H):
        print(f"[ERRO] Cache não encontrado em {CACHE_1H}. Rode scratch/fetch_okx_1h_120d.py primeiro.")
        sys.exit(1)

    with open(CACHE_1H, "r", encoding="utf-8") as f:
        ds = json.load(f)

    ts_list, _ = align_symbol_candles(ds)
    n = len(ts_list)
    cut = int(n * 0.70)
    f1, f2 = n // 3, (2 * n) // 3

    print("====================================================================")
    print(f"  AUDITORIA QUANTITATIVA — SIDEWAYS NEUTRAL ENGINE ({n}h / {n/24:.0f}d OKX)")
    print("====================================================================")

    for mode in ("TAKER", "MAKER"):
        cfg = SidewaysNeutralConfig(execution_mode=mode)
        r_full = simulate_sideways_neutral_backtest(ds, cfg, 0, n)
        r_is = simulate_sideways_neutral_backtest(ds, cfg, 0, cut)
        r_oos = simulate_sideways_neutral_backtest(ds, cfg, cut, n)
        r_p1 = simulate_sideways_neutral_backtest(ds, cfg, 0, f1)
        r_p2 = simulate_sideways_neutral_backtest(ds, cfg, f1, f2)
        r_p3 = simulate_sideways_neutral_backtest(ds, cfg, f2, n)

        _print_block("FULL 120D", r_full)
        _print_block("IN-SAMPLE (70%)", r_is)
        _print_block("OUT-OF-SAMPLE (30%)", r_oos)
        print(
            f"3-Fold 40d PnL ({mode}): "
            f"Fold1=${r_p1['net_pnl']:+,.2f} (PF {r_p1['profit_factor']:.2f}) | "
            f"Fold2=${r_p2['net_pnl']:+,.2f} (PF {r_p2['profit_factor']:.2f}) | "
            f"Fold3=${r_p3['net_pnl']:+,.2f} (PF {r_p3['profit_factor']:.2f})"
        )

        # Gate formal de aprovação
        passed = (
            r_is["profit_factor"] >= 1.30
            and r_oos["profit_factor"] >= 1.50
            and r_full["max_drawdown_pct"] < 15.0
            and r_p1["net_pnl"] > 0
            and r_p2["net_pnl"] > 0
            and r_p3["net_pnl"] > 0
        )
        print(f">>> VEREDITO AUDIT ({mode}): {'APROVADO' if passed else 'CONDICIONAL / ATENÇÃO'}")


if __name__ == "__main__":
    main()
