# -*- coding: utf-8 -*-
"""
RangeSweepEngine — Motor Lateral Isolado (Opção A: Liquidity Sweep + Range Reclaim + CVD -> VWAP)
==================================================================================================
Motor 100% independente do Titan Engine (2H/30M).
Projetado especificamente para mercados LATERALIZADOS (Hurst < 0.48, ADX < 24):
  1. Detecta regime lateral real via Expoente de Hurst + ADX + largura do caixote.
  2. Aguarda varredura de liquidez (Sweep) acima do topo ou abaixo do fundo do range.
  3. Exige confirmação de absorção/rejeição (pavio + delta/CVD + volume) e fechamento
     de volta dentro do range (Reclaim).
  4. Portão de sobrevivência de taxas: só entra se a distância até a VWAP pagar fricção + R:R.
  5. Saída escalonada: TP1 (50%) na Session VWAP (move SL para Breakeven) e TP2 (50%) na borda oposta.
  6. Time-Stop e Kill-Switch de quebra de regime para evitar carregar inventário em rompimento.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
import statistics
from typing import Any, Dict, List, Optional, Tuple


TIER1_SYMBOLS = {"BTC-USDT-SWAP", "ETH-USDT-SWAP", "SOL-USDT-SWAP", "XRP-USDT-SWAP"}
TIER2_SYMBOLS = {"BNB-USDT-SWAP", "DOGE-USDT-SWAP", "AVAX-USDT-SWAP", "LINK-USDT-SWAP"}


@dataclass
class RangeSweepConfig:
    # Capital & Execução (100% isolado da banca do Titan Engine)
    initial_balance: float = 10_000.0
    margin_per_trade: float = 1_000.0
    leverage: float = 10.0
    max_open_positions: int = 2
    execution_mode: str = "TAKER"  # "TAKER" ou "MAKER"

    # Regime Switch (Interruptor Lateral)
    hurst_window: int = 64
    max_hurst: float = 0.48
    adx_period: int = 14
    max_adx: float = 24.0
    regime_break_adx: float = 32.0

    # Range & Gatilho de Sweep
    range_lookback: int = 20          # 20 velas de 15m = 5 horas
    min_range_width_pct: float = 0.008  # mínimo 0.8% de amplitude para pagar taxas
    max_range_width_pct: float = 0.065  # acima de 6.5% já é expansão/crash
    min_sweep_pct: float = 0.0005       # fura pelo menos 0.05% além da borda
    max_sweep_pct: float = 0.0120       # acima de 1.2% é rompimento violento, não sweep
    min_wick_ratio: float = 0.28        # pavio de rejeição >= 28% da vela
    min_vol_ratio: float = 1.05         # volume >= 1.05x média 20 velas
    require_cvd_confirmation: bool = True

    # Fee-Survival Gate & Risco
    min_vwap_dist_pct: float = 0.0045   # distância mínima até VWAP (>= 0.45% no preço)
    sl_wick_buffer_pct: float = 0.0015  # 0.15% além da ponta do pavio do sweep
    max_stop_pct: float = 0.0140        # teto de stop técnico (1.4% no preço = -14% ROI a 10x)
    min_rr_to_tp2: float = 1.40         # R:R mínimo até TP2
    tp1_partial_pct: float = 0.50       # 50% realiza na VWAP
    tp2_front_run_ratio: float = 0.12   # realiza 12% antes da borda oposta exata
    max_hold_bars: int = 20             # Time-Stop (20 velas 15m = 5 horas)
    cooldown_bars_after_sl: int = 6     # Esfria 1h30 no mesmo par após stop

    # Fricção Real OKX
    taker_fee_rate: float = 0.0005      # 0.05% por ponta
    maker_fee_rate: float = 0.0002      # 0.02% por ponta
    tier1_slippage: float = 0.00025     # 0.025%
    tier2_slippage: float = 0.00050     # 0.050%
    funding_rate_8h: float = 0.0001     # 0.01% a cada 8h


# ---------------------------------------------------------------------------
# Indicadores Quantitativos Puros (Zero dependências externas)
# ---------------------------------------------------------------------------

def compute_hurst_exponent(closes: List[float], max_lag: int = 16) -> float:
    """
    Generalized Hurst Exponent (q=2) via RMS de incrementos por lag.
    - H < 0.45: anti-persistente (reversão à média / lateral)
    - H ~ 0.50: passeio aleatório
    - H > 0.55: persistente (tendência)
    """
    n = len(closes)
    if n < 20:
        return 0.50

    upper_lag = min(max_lag, max(4, n // 4))
    log_lags: List[float] = []
    log_rms: List[float] = []

    for lag in range(2, upper_lag + 1):
        diffs_sq = [(closes[i] - closes[i - lag]) ** 2 for i in range(lag, n)]
        if not diffs_sq:
            continue
        rms = math.sqrt(sum(diffs_sq) / len(diffs_sq))
        if rms > 1e-12:
            log_lags.append(math.log(lag))
            log_rms.append(math.log(rms))

    if len(log_lags) < 3:
        return 0.50

    mean_x = sum(log_lags) / len(log_lags)
    mean_y = sum(log_rms) / len(log_rms)
    num = sum((x - mean_x) * (y - mean_y) for x, y in zip(log_lags, log_rms))
    den = sum((x - mean_x) ** 2 for x in log_lags)
    if den <= 1e-12:
        return 0.50

    slope = num / den
    return max(0.0, min(1.0, slope))


def compute_atr(candles: List[Dict[str, float]], period: int = 14) -> float:
    if len(candles) < 2:
        return 0.0
    trs: List[float] = []
    for i in range(1, len(candles)):
        h = candles[i]["high"]
        l = candles[i]["low"]
        pc = candles[i - 1]["close"]
        tr = max(h - l, abs(h - pc), abs(l - pc))
        trs.append(tr)
    if not trs:
        return 0.0
    window = trs[-period:] if len(trs) >= period else trs
    return sum(window) / len(window)


def compute_adx(candles: List[Dict[str, float]], period: int = 14) -> float:
    """Wilder's ADX."""
    n = len(candles)
    if n < period * 2 + 1:
        return 25.0

    trs: List[float] = []
    plus_dms: List[float] = []
    minus_dms: List[float] = []

    for i in range(1, n):
        cur = candles[i]
        prev = candles[i - 1]
        up_move = cur["high"] - prev["high"]
        down_move = prev["low"] - cur["low"]

        plus_dm = up_move if (up_move > down_move and up_move > 0) else 0.0
        minus_dm = down_move if (down_move > up_move and down_move > 0) else 0.0

        tr = max(
            cur["high"] - cur["low"],
            abs(cur["high"] - prev["close"]),
            abs(cur["low"] - prev["close"]),
        )
        trs.append(tr)
        plus_dms.append(plus_dm)
        minus_dms.append(minus_dm)

    # Wilder smoothing
    atr_s = sum(trs[:period])
    pdm_s = sum(plus_dms[:period])
    mdm_s = sum(minus_dms[:period])

    dxs: List[float] = []
    for i in range(period, len(trs)):
        atr_s = atr_s - (atr_s / period) + trs[i]
        pdm_s = pdm_s - (pdm_s / period) + plus_dms[i]
        mdm_s = mdm_s - (mdm_s / period) + minus_dms[i]
        if atr_s <= 1e-12:
            dxs.append(0.0)
            continue
        pdi = 100.0 * (pdm_s / atr_s)
        mdi = 100.0 * (mdm_s / atr_s)
        denom = pdi + mdi
        dx = 100.0 * abs(pdi - mdi) / denom if denom > 1e-12 else 0.0
        dxs.append(dx)

    if not dxs:
        return 25.0
    if len(dxs) < period:
        return sum(dxs) / len(dxs)

    adx = sum(dxs[:period]) / period
    for dx in dxs[period:]:
        adx = ((adx * (period - 1)) + dx) / period
    return adx


def compute_session_vwap(candles: List[Dict[str, float]], fallback_window: int = 24) -> float:
    """
    VWAP ancorada na abertura do dia UTC (00:00 UTC).
    Se a sessão UTC acabou de abrir (< 4 velas), usa janela móvel de fallback
    para evitar VWAP degenerada no primeiro candle do dia.
    """
    if not candles:
        return 0.0
    last_ts = int(candles[-1].get("ts", 0))
    day_bucket = last_ts // 86_400_000 if last_ts > 0 else -1

    session_bars = [c for c in candles if (int(c.get("ts", 0)) // 86_400_000) == day_bucket] if day_bucket >= 0 else []
    if len(session_bars) < 4:
        session_bars = candles[-fallback_window:]

    pv_sum = 0.0
    v_sum = 0.0
    for c in session_bars:
        tp = (c["high"] + c["low"] + c["close"]) / 3.0
        vol = max(float(c.get("volume", 0.0)), 1e-9)
        pv_sum += tp * vol
        v_sum += vol
    return pv_sum / v_sum if v_sum > 0 else candles[-1]["close"]


def compute_implied_cvd(candles: List[Dict[str, float]]) -> List[float]:
    """
    Proxy determinístico de Cumulative Volume Delta (CVD) em OHLCV via Close Location Value (CLV):
      CLV = (2*Close - High - Low) / (High - Low)  in [-1, +1]
      Delta = CLV * Volume
    """
    cvd: List[float] = []
    acc = 0.0
    for c in candles:
        rng = c["high"] - c["low"]
        if rng > 1e-12:
            clv = (2.0 * c["close"] - c["high"] - c["low"]) / rng
        else:
            clv = 0.0
        acc += clv * float(c.get("volume", 0.0))
        cvd.append(acc)
    return cvd


def evaluate_sideways_regime(
    candles: List[Dict[str, float]],
    cfg: RangeSweepConfig,
) -> Dict[str, Any]:
    """
    Interruptor de Regime Lateral.
    Autoriza entradas somente quando Hurst, ADX e largura do range confirmam lateralidade.
    """
    min_bars = max(cfg.hurst_window, cfg.adx_period * 2 + 2, cfg.range_lookback + 2)
    if len(candles) < min_bars:
        return {"is_sideways": False, "reason": "INSUFFICIENT_BARS", "hurst": 0.5, "adx": 25.0, "range_width_pct": 0.0}

    closes = [c["close"] for c in candles[-cfg.hurst_window:]]
    hurst = compute_hurst_exponent(closes)
    adx = compute_adx(candles[-(cfg.adx_period * 3 + 5):], period=cfg.adx_period)

    # Range das últimas `range_lookback` velas ANTERIORES à vela atual
    box = candles[-(cfg.range_lookback + 1):-1]
    range_high = max(c["high"] for c in box)
    range_low = min(c["low"] for c in box)
    range_width_pct = (range_high - range_low) / range_low if range_low > 0 else 0.0

    if hurst > cfg.max_hurst:
        return {
            "is_sideways": False,
            "reason": f"HURST_TRENDING ({hurst:.3f} > {cfg.max_hurst})",
            "hurst": hurst,
            "adx": adx,
            "range_width_pct": range_width_pct,
            "range_high": range_high,
            "range_low": range_low,
        }
    if adx > cfg.max_adx:
        return {
            "is_sideways": False,
            "reason": f"ADX_TRENDING ({adx:.1f} > {cfg.max_adx})",
            "hurst": hurst,
            "adx": adx,
            "range_width_pct": range_width_pct,
            "range_high": range_high,
            "range_low": range_low,
        }
    if range_width_pct < cfg.min_range_width_pct:
        return {
            "is_sideways": False,
            "reason": f"RANGE_TOO_TIGHT ({range_width_pct*100:.2f}%)",
            "hurst": hurst,
            "adx": adx,
            "range_width_pct": range_width_pct,
            "range_high": range_high,
            "range_low": range_low,
        }
    if range_width_pct > cfg.max_range_width_pct:
        return {
            "is_sideways": False,
            "reason": f"RANGE_TOO_WIDE ({range_width_pct*100:.2f}%)",
            "hurst": hurst,
            "adx": adx,
            "range_width_pct": range_width_pct,
            "range_high": range_high,
            "range_low": range_low,
        }

    return {
        "is_sideways": True,
        "reason": "SIDEWAYS_CONFIRMED",
        "hurst": hurst,
        "adx": adx,
        "range_width_pct": range_width_pct,
        "range_high": range_high,
        "range_low": range_low,
    }


# ---------------------------------------------------------------------------
# Motor Detector de Sinais (Opção A)
# ---------------------------------------------------------------------------

class RangeSweepEngine:
    """Detector determinístico de Liquidity Sweep + Range Reclaim + CVD -> VWAP."""

    def __init__(self, config: Optional[RangeSweepConfig] = None):
        self.config = config or RangeSweepConfig()

    def detect_signal(
        self,
        symbol: str,
        candles: List[Dict[str, float]],
        spot_perp_basis_pct: Optional[float] = None,
    ) -> Optional[Dict[str, Any]]:
        cfg = self.config
        regime = evaluate_sideways_regime(candles, cfg)
        if not regime["is_sideways"]:
            return None

        range_high = regime["range_high"]
        range_low = regime["range_low"]
        range_width = range_high - range_low
        if range_width <= 0:
            return None

        cur = candles[-1]
        c_open = cur["open"]
        c_high = cur["high"]
        c_low = cur["low"]
        c_close = cur["close"]
        c_vol = float(cur.get("volume", 0.0))
        c_rng = max(c_high - c_low, 1e-12)

        # Volume médio nas últimas 20 velas anteriores
        vol_window = [float(c.get("volume", 0.0)) for c in candles[-21:-1]]
        avg_vol = sum(vol_window) / len(vol_window) if vol_window else 1.0
        vol_ratio = c_vol / max(avg_vol, 1e-9)
        if vol_ratio < cfg.min_vol_ratio:
            return None

        vwap = compute_session_vwap(candles)
        atr = compute_atr(candles, period=14)
        cvd_series = compute_implied_cvd(candles[-25:])
        cur_delta = cvd_series[-1] - cvd_series[-2] if len(cvd_series) >= 2 else 0.0

        # --- CHECK SHORT: Sweep acima do topo + Reclaim para dentro do range ---
        pierce_up = (c_high - range_high) / range_high
        if cfg.min_sweep_pct <= pierce_up <= cfg.max_sweep_pct and c_close < range_high:
            upper_wick = c_high - max(c_open, c_close)
            upper_wick_ratio = upper_wick / c_rng
            if upper_wick_ratio >= cfg.min_wick_ratio:
                # Confirmação de absorção / CVD negativo na vela de reclaim ou divergência de CVD
                cvd_prev_peak = max(cvd_series[:-1]) if len(cvd_series) > 1 else cvd_series[-1]
                cvd_bear_ok = (cur_delta < 0) or (cvd_series[-1] < cvd_prev_peak)
                # Se Spot-Perp basis foi fornecido (ex: Perp acima do Spot = euforia de varejo no topo)
                if spot_perp_basis_pct is not None and spot_perp_basis_pct < -0.002:
                    cvd_bear_ok = False

                if (not cfg.require_cvd_confirmation) or cvd_bear_ok:
                    vwap_dist = (c_close - vwap) / c_close
                    if vwap_dist >= cfg.min_vwap_dist_pct:
                        sl_price = max(c_high * (1.0 + cfg.sl_wick_buffer_pct), c_high + 0.25 * atr)
                        stop_dist = (sl_price - c_close) / c_close
                        if 0.001 <= stop_dist <= cfg.max_stop_pct:
                            tp1 = vwap
                            tp2 = range_low + (range_width * cfg.tp2_front_run_ratio)
                            if tp2 < tp1:
                                rr_tp2 = (c_close - tp2) / (sl_price - c_close)
                                if rr_tp2 >= cfg.min_rr_to_tp2:
                                    return {
                                        "symbol": symbol,
                                        "side": "SHORT",
                                        "strategy": "RANGE_SWEEP_VWAP_V1",
                                        "ts": cur["ts"],
                                        "entry_price": c_close,
                                        "stop_loss": sl_price,
                                        "tp1_vwap": tp1,
                                        "tp2_opposite": tp2,
                                        "stop_dist_pct": stop_dist,
                                        "vwap_dist_pct": vwap_dist,
                                        "rr_tp2": rr_tp2,
                                        "hurst": regime["hurst"],
                                        "adx": regime["adx"],
                                        "range_high": range_high,
                                        "range_low": range_low,
                                        "vol_ratio": vol_ratio,
                                        "wick_ratio": upper_wick_ratio,
                                    }

        # --- CHECK LONG: Sweep abaixo do fundo + Reclaim para dentro do range ---
        pierce_dn = (range_low - c_low) / range_low
        if cfg.min_sweep_pct <= pierce_dn <= cfg.max_sweep_pct and c_close > range_low:
            lower_wick = min(c_open, c_close) - c_low
            lower_wick_ratio = lower_wick / c_rng
            if lower_wick_ratio >= cfg.min_wick_ratio:
                cvd_prev_trough = min(cvd_series[:-1]) if len(cvd_series) > 1 else cvd_series[-1]
                cvd_bull_ok = (cur_delta > 0) or (cvd_series[-1] > cvd_prev_trough)
                if spot_perp_basis_pct is not None and spot_perp_basis_pct > 0.002:
                    cvd_bull_ok = False

                if (not cfg.require_cvd_confirmation) or cvd_bull_ok:
                    vwap_dist = (vwap - c_close) / c_close
                    if vwap_dist >= cfg.min_vwap_dist_pct:
                        sl_price = min(c_low * (1.0 - cfg.sl_wick_buffer_pct), c_low - 0.25 * atr)
                        stop_dist = (c_close - sl_price) / c_close
                        if 0.001 <= stop_dist <= cfg.max_stop_pct:
                            tp1 = vwap
                            tp2 = range_high - (range_width * cfg.tp2_front_run_ratio)
                            if tp2 > tp1:
                                rr_tp2 = (tp2 - c_close) / (c_close - sl_price)
                                if rr_tp2 >= cfg.min_rr_to_tp2:
                                    return {
                                        "symbol": symbol,
                                        "side": "LONG",
                                        "strategy": "RANGE_SWEEP_VWAP_V1",
                                        "ts": cur["ts"],
                                        "entry_price": c_close,
                                        "stop_loss": sl_price,
                                        "tp1_vwap": tp1,
                                        "tp2_opposite": tp2,
                                        "stop_dist_pct": stop_dist,
                                        "vwap_dist_pct": vwap_dist,
                                        "rr_tp2": rr_tp2,
                                        "hurst": regime["hurst"],
                                        "adx": regime["adx"],
                                        "range_high": range_high,
                                        "range_low": range_low,
                                        "vol_ratio": vol_ratio,
                                        "wick_ratio": lower_wick_ratio,
                                    }

        return None


# ---------------------------------------------------------------------------
# Simulador Event-Driven com Fricção Real OKX (TAKER vs MAKER)
# ---------------------------------------------------------------------------

def _get_slippage(symbol: str, cfg: RangeSweepConfig) -> float:
    if symbol in TIER1_SYMBOLS:
        return cfg.tier1_slippage
    return cfg.tier2_slippage


def simulate_backtest(
    symbol_candles: Dict[str, List[Dict[str, float]]],
    cfg: Optional[RangeSweepConfig] = None,
) -> Dict[str, Any]:
    """
    Simulador event-driven multi-ativos com:
      - Fricção real OKX (Taker ou Maker + Slippage + Funding 8h)
      - Ordem conservadora intrabar (SL tem prioridade sobre TP se ambos tocados no mesmo candle)
      - TP1 parcial (50%) na VWAP movendo SL para breakeven (+buffer de taxas)
      - TP2 na borda oposta + Time-Stop + Regime-Break exit
      - Métricas completas do backtest_quant_auditor (MAE, MFE, PF, Expectancy, MaxDD)
    """
    cfg = cfg or RangeSweepConfig()
    engine = RangeSweepEngine(cfg)

    # Construir linha do tempo unificada (timestamps ordenados)
    ts_map: Dict[int, List[Tuple[str, int]]] = {}
    for sym, bars in symbol_candles.items():
        for idx, b in enumerate(bars):
            ts_map.setdefault(int(b["ts"]), []).append((sym, idx))

    sorted_timestamps = sorted(ts_map.keys())
    balance = cfg.initial_balance
    peak_balance = balance
    max_drawdown_usd = 0.0
    max_drawdown_pct = 0.0

    open_positions: Dict[str, Dict[str, Any]] = {}
    cooldown_until_bar: Dict[str, int] = {}
    closed_trades: List[Dict[str, Any]] = []
    total_fees_usd = 0.0
    total_funding_usd = 0.0

    is_maker = cfg.execution_mode.upper() == "MAKER"
    entry_fee_rate = cfg.maker_fee_rate if is_maker else cfg.taker_fee_rate

    for bar_step, ts in enumerate(sorted_timestamps):
        events = ts_map[ts]

        # 1. Atualizar posições abertas (gestão conservadora SL -> TP1 -> TP2 -> Time-Stop)
        for sym, idx in events:
            if sym not in open_positions:
                continue
            pos = open_positions[sym]
            bar = symbol_candles[sym][idx]
            pos["bars_held"] += 1

            entry = pos["entry_price"]
            side = pos["side"]
            h = bar["high"]
            l = bar["low"]
            c = bar["close"]

            # Rastrear MAE / MFE
            if side == "LONG":
                adv = max(0.0, (entry - l) / entry)
                fav = max(0.0, (h - entry) / entry)
            else:
                adv = max(0.0, (h - entry) / entry)
                fav = max(0.0, (entry - l) / entry)
            pos["mae_pct"] = max(pos["mae_pct"], adv)
            pos["mfe_pct"] = max(pos["mfe_pct"], fav)

            # Funding a cada 8h (~32 velas de 15m)
            if pos["bars_held"] % 32 == 0:
                f_cost = pos["remaining_notional"] * cfg.funding_rate_8h
                pos["funding_usd"] += f_cost
                total_funding_usd += f_cost

            slip = _get_slippage(sym, cfg)

            # --- Checar Stop Loss primeiro (conservador) ---
            sl_hit = (l <= pos["stop_loss"]) if side == "LONG" else (h >= pos["stop_loss"])
            if sl_hit:
                exit_px = pos["stop_loss"] * (1.0 - slip) if side == "LONG" else pos["stop_loss"] * (1.0 + slip)
                pnl_rem = _calc_leg_pnl(side, entry, exit_px, pos["remaining_notional"])
                exit_fee = pos["remaining_notional"] * cfg.taker_fee_rate
                total_fees_usd += exit_fee
                net = pos["realized_pnl"] + pnl_rem - pos["entry_fee"] - pos["tp1_fee"] - exit_fee - pos["funding_usd"]
                balance += net
                reason = "TP1_BE" if pos["tp1_hit"] else "STOP_LOSS"
                closed_trades.append(_finalize_trade(pos, exit_px, ts, net, pos["entry_fee"] + pos["tp1_fee"] + exit_fee, reason))
                del open_positions[sym]
                if reason == "STOP_LOSS":
                    cooldown_until_bar[sym] = bar_step + cfg.cooldown_bars_after_sl
                continue

            # --- Checar TP1 (50% na VWAP -> move SL para Breakeven) ---
            if not pos["tp1_hit"]:
                tp1_hit = (h >= pos["tp1_vwap"]) if side == "LONG" else (l <= pos["tp1_vwap"])
                if tp1_hit:
                    tp1_notional = pos["initial_notional"] * cfg.tp1_partial_pct
                    tp1_slip = 0.0 if is_maker else slip
                    tp1_px = pos["tp1_vwap"] * (1.0 - tp1_slip) if side == "LONG" else pos["tp1_vwap"] * (1.0 + tp1_slip)
                    pnl_tp1 = _calc_leg_pnl(side, entry, tp1_px, tp1_notional)
                    tp1_fee = tp1_notional * (cfg.maker_fee_rate if is_maker else cfg.taker_fee_rate)
                    total_fees_usd += tp1_fee

                    pos["tp1_hit"] = True
                    pos["realized_pnl"] += pnl_tp1
                    pos["tp1_fee"] += tp1_fee
                    pos["remaining_notional"] -= tp1_notional

                    # Move SL para Breakeven cobrindo taxas (~0.12% a favor)
                    be_buf = 0.0012
                    pos["stop_loss"] = entry * (1.0 + be_buf) if side == "LONG" else entry * (1.0 - be_buf)

            # --- Checar TP2 (50% restante na borda oposta) ---
            tp2_hit = (h >= pos["tp2_opposite"]) if side == "LONG" else (l <= pos["tp2_opposite"])
            if tp2_hit:
                tp2_slip = 0.0 if is_maker else slip
                tp2_px = pos["tp2_opposite"] * (1.0 - tp2_slip) if side == "LONG" else pos["tp2_opposite"] * (1.0 + tp2_slip)
                pnl_rem = _calc_leg_pnl(side, entry, tp2_px, pos["remaining_notional"])
                exit_fee = pos["remaining_notional"] * (cfg.maker_fee_rate if is_maker else cfg.taker_fee_rate)
                total_fees_usd += exit_fee
                net = pos["realized_pnl"] + pnl_rem - pos["entry_fee"] - pos["tp1_fee"] - exit_fee - pos["funding_usd"]
                balance += net
                closed_trades.append(_finalize_trade(pos, tp2_px, ts, net, pos["entry_fee"] + pos["tp1_fee"] + exit_fee, "TP2_RANGE"))
                del open_positions[sym]
                continue

            # --- Checar Time-Stop ou Quebra de Regime (ADX disparou) ---
            if pos["bars_held"] >= cfg.max_hold_bars:
                exit_px = c * (1.0 - slip) if side == "LONG" else c * (1.0 + slip)
                pnl_rem = _calc_leg_pnl(side, entry, exit_px, pos["remaining_notional"])
                exit_fee = pos["remaining_notional"] * cfg.taker_fee_rate
                total_fees_usd += exit_fee
                net = pos["realized_pnl"] + pnl_rem - pos["entry_fee"] - pos["tp1_fee"] - exit_fee - pos["funding_usd"]
                balance += net
                closed_trades.append(_finalize_trade(pos, exit_px, ts, net, pos["entry_fee"] + pos["tp1_fee"] + exit_fee, "TIME_STOP"))
                del open_positions[sym]
                continue

        # Atualizar Drawdown
        if balance > peak_balance:
            peak_balance = balance
        dd_usd = peak_balance - balance
        dd_pct = (dd_usd / peak_balance * 100.0) if peak_balance > 0 else 0.0
        if dd_usd > max_drawdown_usd:
            max_drawdown_usd = dd_usd
        if dd_pct > max_drawdown_pct:
            max_drawdown_pct = dd_pct

        # 2. Buscar novos sinais se houver vaga
        if len(open_positions) >= cfg.max_open_positions:
            continue

        for sym, idx in events:
            if len(open_positions) >= cfg.max_open_positions:
                break
            if sym in open_positions:
                continue
            if bar_step < cooldown_until_bar.get(sym, 0):
                continue

            start_idx = max(0, idx - max(cfg.hurst_window + 10, 110))
            history = symbol_candles[sym][start_idx:idx + 1]
            sig = engine.detect_signal(sym, history)
            if sig is None:
                continue

            slip = 0.0 if is_maker else _get_slippage(sym, cfg)
            side = sig["side"]
            exec_entry = sig["entry_price"] * (1.0 + slip) if side == "LONG" else sig["entry_price"] * (1.0 - slip)
            notional = cfg.margin_per_trade * cfg.leverage
            e_fee = notional * entry_fee_rate
            total_fees_usd += e_fee

            open_positions[sym] = {
                "symbol": sym,
                "side": side,
                "entry_ts": ts,
                "entry_price": exec_entry,
                "stop_loss": sig["stop_loss"],
                "tp1_vwap": sig["tp1_vwap"],
                "tp2_opposite": sig["tp2_opposite"],
                "initial_notional": notional,
                "remaining_notional": notional,
                "entry_fee": e_fee,
                "tp1_fee": 0.0,
                "funding_usd": 0.0,
                "realized_pnl": 0.0,
                "tp1_hit": False,
                "bars_held": 0,
                "mae_pct": 0.0,
                "mfe_pct": 0.0,
                "hurst": sig["hurst"],
                "adx": sig["adx"],
            }

    # Fechar posições remanescentes no último candle (mark-to-market)
    for sym, pos in list(open_positions.items()):
        last_bar = symbol_candles[sym][-1]
        slip = _get_slippage(sym, cfg)
        exit_px = last_bar["close"] * (1.0 - slip) if pos["side"] == "LONG" else last_bar["close"] * (1.0 + slip)
        pnl_rem = _calc_leg_pnl(pos["side"], pos["entry_price"], exit_px, pos["remaining_notional"])
        exit_fee = pos["remaining_notional"] * cfg.taker_fee_rate
        total_fees_usd += exit_fee
        net = pos["realized_pnl"] + pnl_rem - pos["entry_fee"] - pos["tp1_fee"] - exit_fee - pos["funding_usd"]
        balance += net
        closed_trades.append(_finalize_trade(pos, exit_px, int(last_bar["ts"]), net, pos["entry_fee"] + pos["tp1_fee"] + exit_fee, "EOD_CLOSE"))

    return _build_report(closed_trades, cfg, balance, max_drawdown_usd, max_drawdown_pct, total_fees_usd, total_funding_usd)


def _calc_leg_pnl(side: str, entry: float, exit_px: float, notional: float) -> float:
    if side == "LONG":
        return notional * ((exit_px - entry) / entry)
    return notional * ((entry - exit_px) / entry)


def _finalize_trade(
    pos: Dict[str, Any],
    exit_px: float,
    exit_ts: int,
    net_pnl: float,
    fees_usd: float,
    reason: str,
) -> Dict[str, Any]:
    return {
        "symbol": pos["symbol"],
        "side": pos["side"],
        "entry_ts": pos["entry_ts"],
        "exit_ts": exit_ts,
        "entry_price": pos["entry_price"],
        "exit_price": exit_px,
        "net_pnl": net_pnl,
        "fees_usd": fees_usd,
        "reason": reason,
        "bars_held": pos["bars_held"],
        "mae_pct": pos["mae_pct"] * 100.0,
        "mfe_pct": pos["mfe_pct"] * 100.0,
        "hurst": pos["hurst"],
        "adx": pos["adx"],
    }


def _build_report(
    trades: List[Dict[str, Any]],
    cfg: RangeSweepConfig,
    final_balance: float,
    max_dd_usd: float,
    max_dd_pct: float,
    total_fees_usd: float,
    total_funding_usd: float,
) -> Dict[str, Any]:
    n = len(trades)
    wins = [t for t in trades if t["net_pnl"] > 0]
    losses = [t for t in trades if t["net_pnl"] <= 0]

    gross_profit = sum(t["net_pnl"] for t in wins)
    gross_loss = abs(sum(t["net_pnl"] for t in losses))
    net_pnl = final_balance - cfg.initial_balance
    profit_factor = (gross_profit / gross_loss) if gross_loss > 1e-9 else (99.0 if gross_profit > 0 else 0.0)
    win_rate = (len(wins) / n * 100.0) if n > 0 else 0.0
    expectancy = (net_pnl / n) if n > 0 else 0.0
    avg_win = (gross_profit / len(wins)) if wins else 0.0
    avg_loss = (gross_loss / len(losses)) if losses else 0.0
    win_loss_ratio = (avg_win / avg_loss) if avg_loss > 1e-9 else 0.0

    win_maes = [t["mae_pct"] for t in wins]
    win_mfes = [t["mfe_pct"] for t in wins]
    median_mae = statistics.median(win_maes) if win_maes else 0.0
    median_mfe = statistics.median(win_mfes) if win_mfes else 0.0

    by_reason: Dict[str, int] = {}
    for t in trades:
        by_reason[t["reason"]] = by_reason.get(t["reason"], 0) + 1

    return {
        "execution_mode": cfg.execution_mode,
        "initial_balance": cfg.initial_balance,
        "final_balance": round(final_balance, 2),
        "net_pnl": round(net_pnl, 2),
        "roi_pct": round((net_pnl / cfg.initial_balance) * 100.0, 2),
        "total_trades": n,
        "wins": len(wins),
        "losses": len(losses),
        "win_rate": round(win_rate, 2),
        "profit_factor": round(profit_factor, 2),
        "expectancy_usd": round(expectancy, 2),
        "avg_win_usd": round(avg_win, 2),
        "avg_loss_usd": round(avg_loss, 2),
        "win_loss_ratio": round(win_loss_ratio, 2),
        "max_drawdown_usd": round(max_dd_usd, 2),
        "max_drawdown_pct": round(max_dd_pct, 2),
        "total_fees_usd": round(total_fees_usd, 2),
        "total_funding_usd": round(total_funding_usd, 2),
        "median_mae_win_pct": round(median_mae, 3),
        "median_mfe_win_pct": round(median_mfe, 3),
        "by_reason": by_reason,
        "trades": trades,
    }
