# -*- coding: utf-8 -*-
"""
SidewaysNeutralEngine — Motor Lateral & Market-Neutral Isolado (Cross-Sectional Vol-Parity)
===========================================================================================
Motor quantitativo 100% isolado do Titan Engine (2H/30M) e da interface.
Validado empiricamente via Walk-Forward 120 dias na OKX (70% IS / 30% OOS + 3-Fold Temporal)
em 8 pares institucionais Tier 1/2 (BTC, ETH, SOL, XRP, BNB, DOGE, AVAX, LINK):

  - 100% Market-Neutral (Dollar-Neutral & Volatility-Parity):
      Compra os 2 ativos mais descontados (LONG) e vende os 2 ativos mais esticados (SHORT)
      com pesos inversamente proporcionais à volatilidade de 48h (risco igual por perna).
  - Sinal Composto Multi-Horizonte (24h + 48h):
      Score_i = 0.5 * Z_24h(i) + 0.5 * Z_48h(i), eliminando ruído de janela única.
  - BTC Panic-Pause Gate:
      Pausa novas entradas quando |retorno 24h do BTC| > 5.5%, deixando dias de tendência
      violenta exclusivamente para o Titan Engine (complementaridade real).
  - Freshness Guard:
      Rejeita qualquer ciclo com timestamps desalinhados ou velas obsoletas.
  - Gestão de Risco de Cesta:
      Hard Stop-Loss (-3.0% do nocional), Hard Take-Profit (+4.5%), saída opcional por
      reversão de Z-spread e Time-Stop de 24h.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import math
import os
import statistics
from typing import Any, Dict, List, Optional, Tuple


DEFAULT_TIER12_UNIVERSE: Tuple[str, ...] = (
    "BTC-USDT-SWAP",
    "ETH-USDT-SWAP",
    "SOL-USDT-SWAP",
    "XRP-USDT-SWAP",
    "BNB-USDT-SWAP",
    "DOGE-USDT-SWAP",
    "AVAX-USDT-SWAP",
    "LINK-USDT-SWAP",
)

TIER1_SYMBOLS = {"BTC-USDT-SWAP", "ETH-USDT-SWAP", "SOL-USDT-SWAP", "XRP-USDT-SWAP"}


@dataclass
class SidewaysNeutralConfig:
    # Capital & Execução (sub-banca 100% isolada do Titan Engine)
    initial_balance: float = 10_000.0
    total_notional: float = 10_000.0   # $5k Long + $5k Short (alavancagem efetiva 1x; escalável)
    k_legs: int = 2                    # 2 Long + 2 Short
    execution_mode: str = "MAKER"      # "MAKER" (recomendado: Post-Only) ou "TAKER"

    # Sinal Composto Multi-Horizonte (1H candles)
    lb_short: int = 24                 # 24h
    lb_long: int = 48                  # 48h
    vol_window: int = 48               # 48h rolling realized volatility
    min_z_spread: float = 1.15         # centro estável do platô (1.10 .. 1.30)

    # Regime Gate & Freshness
    max_btc_24h_move: float = 0.055    # pausa se BTC variou > 5.5% em 24h
    max_ts_skew_ms: int = 3_600_000    # tolerância máxima de 1h entre timestamps das moedas

    # Gestão de Risco & Saídas
    max_hold_bars: int = 24            # 24h time-stop
    z_exit_reversion: Optional[float] = 0.15  # None para segurar até max_hold/SL/TP
    min_bars_for_reversion_exit: int = 4
    stop_loss_pct: float = 0.030       # -3.0% do nocional total
    take_profit_pct: float = 0.045     # +4.5% do nocional total

    # Fricção Real OKX
    taker_fee_rate: float = 0.0005     # 0.05% por ponta
    maker_fee_rate: float = 0.0002     # 0.02% por ponta
    tier1_slippage: float = 0.00025    # 0.025%
    tier2_slippage: float = 0.00050    # 0.050%
    net_funding_rate_8h: float = 0.00005  # resíduo líquido de funding em cesta neutra


# ---------------------------------------------------------------------------
# Funções Quantitativas Puras
# ---------------------------------------------------------------------------

def _get_slippage(symbol: str, cfg: SidewaysNeutralConfig) -> float:
    return cfg.tier1_slippage if symbol in TIER1_SYMBOLS else cfg.tier2_slippage


def compute_rolling_volatility(bars: List[Dict[str, float]], window: int = 48) -> float:
    """Volatilidade horária realizada (desvio-padrão dos retornos simples)."""
    if len(bars) < 6:
        return 0.01
    slice_bars = bars[-(window + 1):]
    rets: List[float] = []
    for k in range(1, len(slice_bars)):
        p0 = slice_bars[k - 1]["close"]
        p1 = slice_bars[k]["close"]
        if p0 > 0:
            rets.append((p1 - p0) / p0)
    if len(rets) < 5:
        return 0.01
    mu = sum(rets) / len(rets)
    var = sum((r - mu) ** 2 for r in rets) / len(rets)
    return max(math.sqrt(var), 0.002)


def compute_vol_parity_weights(
    symbols: List[str],
    vols: Dict[str, float],
    side_notional: float,
) -> Dict[str, float]:
    """Alocação inversamente proporcional à volatilidade somando exatamente `side_notional`."""
    inv = {s: 1.0 / max(vols.get(s, 0.01), 0.002) for s in symbols}
    total_inv = sum(inv.values())
    if total_inv <= 1e-12:
        eq = side_notional / max(len(symbols), 1)
        return {s: eq for s in symbols}
    return {s: side_notional * (inv[s] / total_inv) for s in symbols}


def compute_composite_xsec_scores(
    symbol_candles: Dict[str, List[Dict[str, float]]],
    lb_short: int = 24,
    lb_long: int = 48,
    vol_window: int = 48,
) -> Tuple[Dict[str, float], Dict[str, float]]:
    """Calcula score composto multi-horizonte normalizado pela volatilidade de cada moeda."""
    scores: Dict[str, float] = {}
    vols: Dict[str, float] = {}
    min_needed = max(lb_short, lb_long, vol_window) + 2

    for sym, bars in symbol_candles.items():
        if len(bars) < min_needed:
            continue
        vol = compute_rolling_volatility(bars, window=vol_window)
        vols[sym] = vol
        p_now = bars[-1]["close"]
        p_s = bars[-1 - lb_short]["close"]
        p_l = bars[-1 - lb_long]["close"]
        if p_s <= 0 or p_l <= 0:
            continue
        if lb_short == lb_long:
            scores[sym] = ((p_now - p_l) / p_l) / (vol * math.sqrt(lb_long))
        else:
            z_s = ((p_now - p_s) / p_s) / (vol * math.sqrt(lb_short))
            z_l = ((p_now - p_l) / p_l) / (vol * math.sqrt(lb_long))
            scores[sym] = 0.5 * z_s + 0.5 * z_l

    return scores, vols


def evaluate_btc_sideways_gate(
    btc_bars: List[Dict[str, float]],
    max_btc_24h_move: float = 0.055,
) -> Dict[str, Any]:
    """Pausa novas entradas laterais quando o BTC está em movimento direcional violento."""
    if len(btc_bars) < 25:
        return {"allowed": False, "reason": "INSUFFICIENT_BTC_BARS", "btc_24h_move_pct": 0.0}
    p_now = btc_bars[-1]["close"]
    p_24h = btc_bars[-25]["close"]
    if p_24h <= 0:
        return {"allowed": False, "reason": "INVALID_BTC_PRICE", "btc_24h_move_pct": 0.0}
    move = abs(p_now / p_24h - 1.0)
    if move > max_btc_24h_move:
        return {
            "allowed": False,
            "reason": f"BTC_TREND_PANIC_PAUSE ({move*100:.2f}% > {max_btc_24h_move*100:.1f}%)",
            "btc_24h_move_pct": round(move * 100.0, 3),
        }
    return {
        "allowed": True,
        "reason": "BTC_CALM_SIDEWAYS_OK",
        "btc_24h_move_pct": round(move * 100.0, 3),
    }


def _check_freshness(symbol_candles: Dict[str, List[Dict[str, float]]], max_ts_skew_ms: int) -> bool:
    """Garante que todas as moedas possuem último candle alinhado dentro da tolerância."""
    last_timestamps = [int(bars[-1]["ts"]) for bars in symbol_candles.values() if bars]
    if len(last_timestamps) < 4:
        return False
    return (max(last_timestamps) - min(last_timestamps)) <= max_ts_skew_ms


# ---------------------------------------------------------------------------
# Motor Detector de Sinais Market-Neutral
# ---------------------------------------------------------------------------

class SidewaysNeutralEngine:
    """Gerador determinístico de cestas Cross-Sectional Vol-Parity Market-Neutral."""

    def __init__(self, config: Optional[SidewaysNeutralConfig] = None):
        self.config = config or SidewaysNeutralConfig()

    def generate_basket_signal(
        self,
        symbol_candles: Dict[str, List[Dict[str, float]]],
    ) -> Optional[Dict[str, Any]]:
        cfg = self.config
        if "BTC-USDT-SWAP" not in symbol_candles:
            return None
        if not _check_freshness(symbol_candles, cfg.max_ts_skew_ms):
            return None

        gate = evaluate_btc_sideways_gate(symbol_candles["BTC-USDT-SWAP"], cfg.max_btc_24h_move)
        if not gate["allowed"]:
            return None

        scores, vols = compute_composite_xsec_scores(
            symbol_candles,
            lb_short=cfg.lb_short,
            lb_long=cfg.lb_long,
            vol_window=cfg.vol_window,
        )
        if len(scores) < cfg.k_legs * 2:
            return None

        ranked = sorted(scores.items(), key=lambda x: x[1])
        long_syms = [x[0] for x in ranked[:cfg.k_legs]]
        short_syms = [x[0] for x in ranked[-cfg.k_legs:]]

        avg_top = sum(x[1] for x in ranked[-cfg.k_legs:]) / cfg.k_legs
        avg_bot = sum(x[1] for x in ranked[:cfg.k_legs]) / cfg.k_legs
        z_spread = avg_top - avg_bot

        if z_spread < cfg.min_z_spread:
            return None

        half = cfg.total_notional / 2.0
        long_legs = compute_vol_parity_weights(long_syms, vols, side_notional=half)
        short_legs = compute_vol_parity_weights(short_syms, vols, side_notional=half)

        entry_prices = {s: symbol_candles[s][-1]["close"] for s in (long_syms + short_syms)}
        return {
            "strategy": "SIDEWAYS_XSEC_VOL_PARITY_V1",
            "ts": int(symbol_candles["BTC-USDT-SWAP"][-1]["ts"]),
            "z_spread": round(z_spread, 4),
            "btc_24h_move_pct": gate["btc_24h_move_pct"],
            "long_legs": long_legs,
            "short_legs": short_legs,
            "entry_prices": entry_prices,
            "scores": {s: round(scores[s], 4) for s in (long_syms + short_syms)},
            "vols": {s: round(vols[s], 5) for s in (long_syms + short_syms)},
            "stop_loss_usd": round(-cfg.stop_loss_pct * cfg.total_notional, 2),
            "take_profit_usd": round(cfg.take_profit_pct * cfg.total_notional, 2),
            "max_hold_bars": cfg.max_hold_bars,
        }


# ---------------------------------------------------------------------------
# Simulador Walk-Forward Event-Driven com Fricção Real OKX
# ---------------------------------------------------------------------------

def align_symbol_candles(
    symbol_candles: Dict[str, List[Dict[str, float]]]
) -> Tuple[List[int], Dict[str, List[Dict[str, float]]]]:
    common_ts = None
    by_sym_ts = {}
    for sym, bars in symbol_candles.items():
        m = {int(b["ts"]): b for b in bars}
        by_sym_ts[sym] = m
        s = set(m.keys())
        common_ts = s if common_ts is None else (common_ts & s)
    if not common_ts:
        return [], {}
    ts_list = sorted(common_ts)
    aligned = {sym: [by_sym_ts[sym][t] for t in ts_list] for sym in symbol_candles.keys()}
    return ts_list, aligned


def simulate_sideways_neutral_backtest(
    symbol_candles: Dict[str, List[Dict[str, float]]],
    cfg: Optional[SidewaysNeutralConfig] = None,
    start_idx: int = 0,
    end_idx: Optional[int] = None,
) -> Dict[str, Any]:
    cfg = cfg or SidewaysNeutralConfig()
    ts_list, aligned = align_symbol_candles(symbol_candles)
    n_total = len(ts_list)
    if n_total == 0 or "BTC-USDT-SWAP" not in aligned:
        return _empty_report(cfg)

    end_i = n_total if end_idx is None else min(end_idx, n_total)
    warmup = max(cfg.lb_long, cfg.vol_window, 24) + 2
    i = max(start_idx, warmup)

    engine = SidewaysNeutralEngine(cfg)
    is_maker = cfg.execution_mode.upper() == "MAKER"
    fee_rate = cfg.maker_fee_rate if is_maker else cfg.taker_fee_rate
    half = cfg.total_notional / 2.0

    balance = cfg.initial_balance
    peak_balance = balance
    max_dd_usd = 0.0
    max_dd_pct = 0.0
    total_fees_usd = 0.0
    total_funding_usd = 0.0
    closed_trades: List[Dict[str, Any]] = []

    while i + 2 < end_i:
        win_start = max(0, i - (warmup + 4))
        slice_ds = {sym: bars[win_start:i + 1] for sym, bars in aligned.items()}
        sig = engine.generate_basket_signal(slice_ds)
        if sig is None:
            i += 1
            continue

        long_legs = sig["long_legs"]
        short_legs = sig["short_legs"]
        e_l = {s: aligned[s][i]["close"] * (1.0 + (0.0 if is_maker else _get_slippage(s, cfg))) for s in long_legs}
        e_s = {s: aligned[s][i]["close"] * (1.0 - (0.0 if is_maker else _get_slippage(s, cfg))) for s in short_legs}
        entry_fees = cfg.total_notional * fee_rate
        total_fees_usd += entry_fees

        exit_i = min(i + cfg.max_hold_bars, end_i - 1)
        reason = "TIME_STOP"
        mae_usd = 0.0
        mfe_usd = 0.0
        net_pnl = 0.0
        exit_fees = 0.0
        exited_early = False

        for j in range(i + 1, exit_i + 1):
            mtm = 0.0
            for s, w in long_legs.items():
                mtm += w * ((aligned[s][j]["close"] - e_l[s]) / e_l[s])
            for s, w in short_legs.items():
                mtm += w * ((e_s[s] - aligned[s][j]["close"]) / e_s[s])

            if mtm < mae_usd:
                mae_usd = mtm
            if mtm > mfe_usd:
                mfe_usd = mtm

            # 1. Hard Stop Loss (sempre Taker)
            if mtm <= -cfg.stop_loss_pct * cfg.total_notional:
                slip_cost = (
                    sum(w * _get_slippage(s, cfg) for s, w in long_legs.items())
                    + sum(w * _get_slippage(s, cfg) for s, w in short_legs.items())
                )
                exit_fees = cfg.total_notional * cfg.taker_fee_rate
                net_pnl = mtm - slip_cost - entry_fees - exit_fees
                exit_i = j
                reason = "STOP_LOSS"
                exited_early = True
                break

            # 2. Hard Take Profit
            if mtm >= cfg.take_profit_pct * cfg.total_notional:
                slip_cost = 0.0 if is_maker else (
                    sum(w * _get_slippage(s, cfg) for s, w in long_legs.items())
                    + sum(w * _get_slippage(s, cfg) for s, w in short_legs.items())
                )
                exit_fees = cfg.total_notional * fee_rate
                net_pnl = mtm - slip_cost - entry_fees - exit_fees
                exit_i = j
                reason = "TAKE_PROFIT"
                exited_early = True
                break

            # 3. Dynamic Z-Reversion Exit
            if (
                cfg.z_exit_reversion is not None
                and (j - i) >= cfg.min_bars_for_reversion_exit
                and mtm > 0
            ):
                ws_j = max(0, j - (warmup + 4))
                sc_j, _ = compute_composite_xsec_scores(
                    {sym: bars[ws_j:j + 1] for sym, bars in aligned.items()},
                    lb_short=cfg.lb_short,
                    lb_long=cfg.lb_long,
                    vol_window=cfg.vol_window,
                )
                if all(s in sc_j for s in long_legs) and all(s in sc_j for s in short_legs):
                    cur_spread = (
                        sum(sc_j[s] for s in short_legs) / len(short_legs)
                        - sum(sc_j[s] for s in long_legs) / len(long_legs)
                    )
                    if cur_spread <= cfg.z_exit_reversion:
                        slip_cost = 0.0 if is_maker else (
                            sum(w * _get_slippage(s, cfg) for s, w in long_legs.items())
                            + sum(w * _get_slippage(s, cfg) for s, w in short_legs.items())
                        )
                        exit_fees = cfg.total_notional * fee_rate
                        net_pnl = mtm - slip_cost - entry_fees - exit_fees
                        exit_i = j
                        reason = "Z_REVERSION"
                        exited_early = True
                        break

        if not exited_early:
            mtm = 0.0
            for s, w in long_legs.items():
                sl = 0.0 if is_maker else _get_slippage(s, cfg)
                mtm += w * ((aligned[s][exit_i]["close"] * (1.0 - sl) - e_l[s]) / e_l[s])
            for s, w in short_legs.items():
                sl = 0.0 if is_maker else _get_slippage(s, cfg)
                mtm += w * ((e_s[s] - aligned[s][exit_i]["close"] * (1.0 + sl)) / e_s[s])
            exit_fees = cfg.total_notional * fee_rate
            net_pnl = mtm - entry_fees - exit_fees

        bars_held = exit_i - i
        funding = (bars_held // 8) * (half * cfg.net_funding_rate_8h)
        net_pnl -= funding
        total_fees_usd += exit_fees
        total_funding_usd += funding

        balance += net_pnl
        if balance > peak_balance:
            peak_balance = balance
        dd_usd = peak_balance - balance
        dd_pct = (dd_usd / peak_balance * 100.0) if peak_balance > 0 else 0.0
        if dd_usd > max_dd_usd:
            max_dd_usd = dd_usd
        if dd_pct > max_dd_pct:
            max_dd_pct = dd_pct

        closed_trades.append({
            "entry_ts": ts_list[i],
            "exit_ts": ts_list[exit_i],
            "long_syms": list(long_legs.keys()),
            "short_syms": list(short_legs.keys()),
            "z_spread_entry": sig["z_spread"],
            "bars_held": bars_held,
            "net_pnl": round(net_pnl, 2),
            "fees_usd": round(entry_fees + exit_fees, 2),
            "reason": reason,
            "mae_pct": round(abs(mae_usd) / cfg.total_notional * 100.0, 3),
            "mfe_pct": round(mfe_usd / cfg.total_notional * 100.0, 3),
        })

        i = exit_i + 1

    return _build_report(closed_trades, cfg, balance, max_dd_usd, max_dd_pct, total_fees_usd, total_funding_usd)


def _empty_report(cfg: SidewaysNeutralConfig) -> Dict[str, Any]:
    return _build_report([], cfg, cfg.initial_balance, 0.0, 0.0, 0.0, 0.0)


def _build_report(
    trades: List[Dict[str, Any]],
    cfg: SidewaysNeutralConfig,
    final_balance: float,
    max_dd_usd: float,
    max_dd_pct: float,
    total_fees_usd: float,
    total_funding_usd: float,
) -> Dict[str, Any]:
    n = len(trades)
    wins = [t for t in trades if t["net_pnl"] > 0]
    losses = [t for t in trades if t["net_pnl"] <= 0]
    gp = sum(t["net_pnl"] for t in wins)
    gl = abs(sum(t["net_pnl"] for t in losses))
    net_pnl = final_balance - cfg.initial_balance
    pf = (gp / gl) if gl > 1e-9 else (99.0 if gp > 0 else 0.0)
    wr = (len(wins) / n * 100.0) if n > 0 else 0.0
    avg_win = (gp / len(wins)) if wins else 0.0
    avg_loss = (gl / len(losses)) if losses else 0.0
    wl_ratio = (avg_win / avg_loss) if avg_loss > 1e-9 else 0.0

    by_reason: Dict[str, int] = {}
    for t in trades:
        by_reason[t["reason"]] = by_reason.get(t["reason"], 0) + 1

    return {
        "strategy": "SIDEWAYS_XSEC_VOL_PARITY_V1",
        "execution_mode": cfg.execution_mode,
        "initial_balance": cfg.initial_balance,
        "final_balance": round(final_balance, 2),
        "net_pnl": round(net_pnl, 2),
        "roi_pct": round(net_pnl / cfg.initial_balance * 100.0, 2),
        "total_trades": n,
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": round(wr, 2),
        "profit_factor": round(pf, 2),
        "expectancy_usd": round(net_pnl / n, 2) if n > 0 else 0.0,
        "avg_win_usd": round(avg_win, 2),
        "avg_loss_usd": round(avg_loss, 2),
        "win_loss_ratio": round(wl_ratio, 2),
        "max_drawdown_usd": round(max_dd_usd, 2),
        "max_drawdown_pct": round(max_dd_pct, 2),
        "total_fees_usd": round(total_fees_usd, 2),
        "total_funding_usd": round(total_funding_usd, 2),
        "median_mae_win_pct": round(statistics.median([t["mae_pct"] for t in wins]), 3) if wins else 0.0,
        "median_mfe_win_pct": round(statistics.median([t["mfe_pct"] for t in wins]), 3) if wins else 0.0,
        "by_reason": by_reason,
        "trades": trades,
    }


# ---------------------------------------------------------------------------
# Runner Isolado de Paper / Shadow Trading (Zero interferência com Titan Engine)
# ---------------------------------------------------------------------------

class SidewaysNeutralPaperRunner:
    """
    Executa ciclos isolados em modo Paper/Shadow com persistência em JSON local.
    Não compartilha banca, slots ou estado com `sandbox_service.py` nem `laya_router_service.py`.
    Suporta tanto `step()` (unitário/discreto) quanto `step_live()` (polling 60s com relógio 1H real).
    """

    def __init__(
        self,
        config: Optional[SidewaysNeutralConfig] = None,
        state_path: str = "scratch/sideways_neutral_paper_state.json",
    ):
        self.config = config or SidewaysNeutralConfig()
        self.engine = SidewaysNeutralEngine(self.config)
        self.state_path = state_path
        self.balance: float = self.config.initial_balance
        self.active_basket: Optional[Dict[str, Any]] = None
        self.closed_baskets: List[Dict[str, Any]] = []
        self.last_bar_ts: int = 0
        self.last_scan: Dict[str, Any] = {}
        self._load_state()

    def _load_state(self) -> None:
        if self.state_path and os.path.exists(self.state_path):
            try:
                with open(self.state_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self.balance = float(data.get("balance", self.config.initial_balance))
                self.active_basket = data.get("active_basket")
                self.closed_baskets = data.get("closed_baskets", [])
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
        leverage = round(self.config.total_notional / max(self.config.initial_balance, 1.0), 2)
        wins = sum(1 for t in self.closed_baskets if t.get("net_pnl", 0) > 0)
        total = len(self.closed_baskets)
        realized_pnl = round(self.balance - self.config.initial_balance, 2)
        with open(self.state_path, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "strategy": "SIDEWAYS_XSEC_VOL_PARITY_V1",
                    "execution_mode": self.config.execution_mode,
                    "initial_balance": self.config.initial_balance,
                    "balance": round(self.balance, 2),
                    "realized_pnl": realized_pnl,
                    "roi_pct": round((realized_pnl / max(self.config.initial_balance, 1.0)) * 100.0, 2),
                    "leverage": leverage,
                    "total_notional": self.config.total_notional,
                    "total_closed": total,
                    "wins": wins,
                    "win_rate": round((wins / total) * 100.0, 2) if total > 0 else 0.0,
                    "last_bar_ts": self.last_bar_ts,
                    "last_scan": self.last_scan,
                    "active_basket": self.active_basket,
                    "closed_baskets": self.closed_baskets,
                },
                f,
                indent=2,
            )

    def _compute_mtm(
        self,
        basket: Dict[str, Any],
        symbol_candles: Dict[str, List[Dict[str, float]]],
        live_prices: Optional[Dict[str, float]] = None,
    ) -> Tuple[float, Dict[str, float]]:
        mtm = 0.0
        leg_pnls: Dict[str, float] = {}
        for s, w in basket["long_legs"].items():
            px = live_prices[s] if (live_prices and s in live_prices) else symbol_candles[s][-1]["close"]
            lp = w * ((px - basket["entry_prices"][s]) / basket["entry_prices"][s])
            mtm += lp
            leg_pnls[f"LONG:{s}"] = round(lp, 2)
        for s, w in basket["short_legs"].items():
            px = live_prices[s] if (live_prices and s in live_prices) else symbol_candles[s][-1]["close"]
            lp = w * ((basket["entry_prices"][s] - px) / basket["entry_prices"][s])
            mtm += lp
            leg_pnls[f"SHORT:{s}"] = round(lp, 2)
        return mtm, leg_pnls

    def step_live(
        self,
        symbol_candles: Dict[str, List[Dict[str, float]]],
        live_prices: Optional[Dict[str, float]] = None,
        now_iso: str = "",
    ) -> Dict[str, Any]:
        """
        Ciclo ao vivo (seguro para polling a cada 60s):
          - Atualiza MTM e checa Hard SL / Hard TP em tempo real usando `live_prices`.
          - Incrementa `bars_held` e checa Z_REVERSION / TIME_STOP / novas entradas
            apenas quando um novo candle 1H aparece (ou se `last_bar_ts == 0`).
        """
        cfg = self.config
        if "BTC-USDT-SWAP" not in symbol_candles or not symbol_candles["BTC-USDT-SWAP"]:
            return {"action": "ERROR_NO_BTC_DATA"}

        cur_bar_ts = int(symbol_candles["BTC-USDT-SWAP"][-1]["ts"])
        is_new_hour = (self.last_bar_ts == 0) or (cur_bar_ts > self.last_bar_ts)

        gate = evaluate_btc_sideways_gate(symbol_candles["BTC-USDT-SWAP"], cfg.max_btc_24h_move)
        scores, _ = compute_composite_xsec_scores(symbol_candles, cfg.lb_short, cfg.lb_long, cfg.vol_window)
        ranked = sorted(scores.items(), key=lambda x: x[1]) if scores else []
        z_spread_now = 0.0
        if len(ranked) >= cfg.k_legs * 2:
            z_spread_now = (
                sum(x[1] for x in ranked[-cfg.k_legs:]) / cfg.k_legs
                - sum(x[1] for x in ranked[:cfg.k_legs]) / cfg.k_legs
            )

        self.last_scan = {
            "updated_at": now_iso,
            "bar_ts": cur_bar_ts,
            "btc_gate": gate,
            "z_spread": round(z_spread_now, 4),
            "min_z_spread": cfg.min_z_spread,
            "top_overbought": [[s, round(v, 3)] for s, v in reversed(ranked[-cfg.k_legs:])] if ranked else [],
            "top_oversold": [[s, round(v, 3)] for s, v in ranked[:cfg.k_legs]] if ranked else [],
        }

        is_maker = cfg.execution_mode.upper() == "MAKER"
        fee_rate = cfg.maker_fee_rate if is_maker else cfg.taker_fee_rate

        if self.active_basket is not None:
            b = self.active_basket
            if is_new_hour and cur_bar_ts > int(b.get("last_counted_ts", b["ts"])):
                b["bars_held"] = int(b.get("bars_held", 0)) + 1
                b["last_counted_ts"] = cur_bar_ts

            mtm, leg_pnls = self._compute_mtm(b, symbol_candles, live_prices)
            b["unrealized_pnl_usd"] = round(mtm, 2)
            b["leg_pnls"] = leg_pnls

            reason = None
            if mtm <= -cfg.stop_loss_pct * cfg.total_notional:
                reason = "STOP_LOSS"
            elif mtm >= cfg.take_profit_pct * cfg.total_notional:
                reason = "TAKE_PROFIT"
            elif b["bars_held"] >= cfg.max_hold_bars:
                reason = "TIME_STOP"
            elif (
                is_new_hour
                and cfg.z_exit_reversion is not None
                and b["bars_held"] >= cfg.min_bars_for_reversion_exit
                and mtm > 0
                and all(s in scores for s in b["long_legs"])
                and all(s in scores for s in b["short_legs"])
            ):
                cur_sp = (
                    sum(scores[s] for s in b["short_legs"]) / len(b["short_legs"])
                    - sum(scores[s] for s in b["long_legs"]) / len(b["long_legs"])
                )
                if cur_sp <= cfg.z_exit_reversion:
                    reason = "Z_REVERSION"

            self.last_bar_ts = cur_bar_ts

            if reason is not None:
                exit_fee = cfg.total_notional * (cfg.taker_fee_rate if reason == "STOP_LOSS" else fee_rate)
                funding = (b["bars_held"] // 8) * ((cfg.total_notional / 2.0) * cfg.net_funding_rate_8h)
                net = mtm - b["entry_fee"] - exit_fee - funding
                self.balance += net
                record = {
                    "opened_ts": b["ts"],
                    "closed_ts": cur_bar_ts,
                    "closed_at": now_iso,
                    "long_syms": list(b["long_legs"].keys()),
                    "short_syms": list(b["short_legs"].keys()),
                    "bars_held": b["bars_held"],
                    "reason": reason,
                    "gross_mtm": round(mtm, 2),
                    "fees_usd": round(b["entry_fee"] + exit_fee, 2),
                    "funding_usd": round(funding, 2),
                    "net_pnl": round(net, 2),
                    "balance_after": round(self.balance, 2),
                }
                self.closed_baskets.append(record)
                self.active_basket = None
                self._save_state()
                return {"action": "CLOSED_BASKET", "record": record}

            self._save_state()
            return {"action": "HOLDING", "bars_held": b["bars_held"], "mtm_usd": round(mtm, 2)}

        # Sem cesta ativa: avalia nova entrada
        self.last_bar_ts = cur_bar_ts
        sig = self.engine.generate_basket_signal(symbol_candles)
        if sig is None:
            self._save_state()
            return {"action": "WAIT", "z_spread": round(z_spread_now, 4), "btc_gate": gate["reason"]}

        # Usar preço live se disponível para entrada realista
        entry_px = dict(sig["entry_prices"])
        if live_prices:
            for s in entry_px:
                if s in live_prices and live_prices[s] > 0:
                    entry_px[s] = live_prices[s]

        self.active_basket = {
            "ts": cur_bar_ts,
            "opened_at": now_iso,
            "last_counted_ts": cur_bar_ts,
            "long_legs": sig["long_legs"],
            "short_legs": sig["short_legs"],
            "entry_prices": entry_px,
            "entry_fee": round(cfg.total_notional * fee_rate, 2),
            "bars_held": 0,
            "z_spread_entry": sig["z_spread"],
            "unrealized_pnl_usd": 0.0,
            "leg_pnls": {},
        }
        self._save_state()
        return {"action": "OPENED_BASKET", "basket": self.active_basket}

    def step(self, symbol_candles: Dict[str, List[Dict[str, float]]]) -> Dict[str, Any]:
        cfg = self.config
        is_maker = cfg.execution_mode.upper() == "MAKER"
        fee_rate = cfg.maker_fee_rate if is_maker else cfg.taker_fee_rate

        if self.active_basket is not None:
            b = self.active_basket
            b["bars_held"] += 1
            mtm = 0.0
            for s, w in b["long_legs"].items():
                px = symbol_candles[s][-1]["close"]
                mtm += w * ((px - b["entry_prices"][s]) / b["entry_prices"][s])
            for s, w in b["short_legs"].items():
                px = symbol_candles[s][-1]["close"]
                mtm += w * ((b["entry_prices"][s] - px) / b["entry_prices"][s])

            reason = None
            if mtm <= -cfg.stop_loss_pct * cfg.total_notional:
                reason = "STOP_LOSS"
            elif mtm >= cfg.take_profit_pct * cfg.total_notional:
                reason = "TAKE_PROFIT"
            elif b["bars_held"] >= cfg.max_hold_bars:
                reason = "TIME_STOP"
            elif (
                cfg.z_exit_reversion is not None
                and b["bars_held"] >= cfg.min_bars_for_reversion_exit
                and mtm > 0
            ):
                sc, _ = compute_composite_xsec_scores(symbol_candles, cfg.lb_short, cfg.lb_long, cfg.vol_window)
                if all(s in sc for s in b["long_legs"]) and all(s in sc for s in b["short_legs"]):
                    cur_sp = (
                        sum(sc[s] for s in b["short_legs"]) / len(b["short_legs"])
                        - sum(sc[s] for s in b["long_legs"]) / len(b["long_legs"])
                    )
                    if cur_sp <= cfg.z_exit_reversion:
                        reason = "Z_REVERSION"

            if reason is not None:
                exit_fee = cfg.total_notional * (cfg.taker_fee_rate if reason == "STOP_LOSS" else fee_rate)
                net = mtm - b["entry_fee"] - exit_fee
                self.balance += net
                record = {
                    "opened_ts": b["ts"],
                    "closed_ts": int(symbol_candles["BTC-USDT-SWAP"][-1]["ts"]),
                    "long_syms": list(b["long_legs"].keys()),
                    "short_syms": list(b["short_legs"].keys()),
                    "bars_held": b["bars_held"],
                    "reason": reason,
                    "net_pnl": round(net, 2),
                    "balance_after": round(self.balance, 2),
                }
                self.closed_baskets.append(record)
                self.active_basket = None
                self._save_state()
                return {"action": "CLOSED_BASKET", "record": record}

            self._save_state()
            return {"action": "HOLDING", "bars_held": b["bars_held"], "mtm_usd": round(mtm, 2)}

        sig = self.engine.generate_basket_signal(symbol_candles)
        if sig is None:
            return {"action": "WAIT", "balance": round(self.balance, 2)}

        self.active_basket = {
            "ts": sig["ts"],
            "long_legs": sig["long_legs"],
            "short_legs": sig["short_legs"],
            "entry_prices": sig["entry_prices"],
            "entry_fee": cfg.total_notional * fee_rate,
            "bars_held": 0,
            "z_spread": sig["z_spread"],
        }
        self._save_state()
        return {"action": "OPENED_BASKET", "basket": self.active_basket}
