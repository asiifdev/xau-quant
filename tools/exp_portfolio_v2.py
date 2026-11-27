#!/usr/bin/env python3
"""Lab G: Clean Upgraded Portfolio Combinations (v2).

Follows up on Lab F (reports/lab_portfolio_crypto_intraday.md) and Lab E
(reports/lab_scalp_be_limit_combo.md) by dropping USA100_M5_ECN_Comm (which
failed HOLDOUT) and evaluating replacing fixed-exit GER40_H1_Std with
BE_Trail Limit_Pullback GER40_H1_Limit.

Sleeves (0.5% risk/trade per sleeve, 7-day calendar 2021-11-26 .. 2026-11-26):
  1. Crypto_Weekend   : BTCUSD H4 C2_FriNight_Weekend (Fri>=20..Sun 23:59 UTC, 1x Gap-SL)
  2. GER40_M5_Std     : GER40 M5 NY_Overlap (14..18) BE_Trail Impulse_2ATR_Follow (1.15x)
  3. GER40_H1_Std     : GER40 H1 Full_Liquid (09..21) Donch20+Pullback1 (1.15x + swap)
  4. GER40_H1_Limit   : GER40 H1 Full_Liquid (09..21) BE_Trail Donch20_Pullback1
                        (Limit_Pullback 0.20 * spread_px + swap, from Lab E)
  5. GER40_M5_ECN_Comm: GER40 M5 London_Open (09..13) BE_Trail Trend24_Pullback
                        (0.35 * spread_px + 0.15 * IS_med_spread_px)

Portfolios (IS < 2024-01-01, VALID 2024-01-01..2025-06-30, HOLDOUT >= 2025-07-01):
  - Port_Std_Only  : 1 + 2 + 3 (baseline)
  - Port_Std_v2    : 1 + 2 + 4
  - Port_ECN_Clean : 1 + 3 + 5
  - Port_ECN_v2    : 1 + 4 + 5

Outputs:
  - reports/lab_portfolio_v2.md
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import exp_portfolio_crypto_intraday as lab_f  # noqa: E402
import exp_scalp_be_limit_combo as lab_e  # noqa: E402
import exp_scalp_session_be as lab_c  # noqa: E402

REPORT_PATH = ROOT / "reports" / "lab_portfolio_v2.md"

START_DATE = lab_f.START_DATE
END_DATE = lab_f.END_DATE
IS_END_TS = lab_f.IS_END_TS
VALID_END_TS = lab_f.VALID_END_TS
RISK_05 = lab_f.RISK_05
RISK_10 = lab_f.RISK_10
STRESS_MULTS = lab_f.STRESS_MULTS


def _compute_swap_px_from_arrays(
    fill_idx: int,
    exit_idx: int,
    direction: int,
    day_num: np.ndarray,
    dow: np.ndarray,
    swap_long: float,
    swap_short: float,
    point: float,
) -> float:
    """Compute overnight swap in price units (triple Wednesday swap)."""
    n_days = int(day_num[exit_idx]) - int(day_num[fill_idx])
    if n_days <= 0:
        return 0.0
    swap_pts = swap_long if direction > 0 else swap_short
    if swap_pts == 0.0:
        return 0.0
    dow_in = int(dow[fill_idx])
    nights = 0
    for off in range(n_days):
        cur_dow = (dow_in + off) % 7
        nights += 3 if cur_dow == 2 else 1
    return nights * swap_pts * point


def build_ger40_h1_limit_trades() -> tuple[list[lab_f.TradeRecord], dict[str, float]]:
    """Sleeve 4: GER40 H1 Full_Liquid (09..21) BE_Trail Donch20_Pullback1 (Limit_Pullback)."""
    sp = pd.read_csv(lab_e.DATA_DIR / "GER40_spec.csv").set_index("key")["value"]
    swap_long = float(sp["swap_long"])
    swap_short = float(sp["swap_short"])

    tfs = lab_e.load_symbol_tfs("GER40")
    d = tfs["H1"]
    sigs = lab_e.generate_signals(d)
    sig_indices, sig_dirs = sigs["Donch20_Pullback1"]

    n = len(d.close)
    o = d.open
    h = d.high
    lo = d.low
    ts = d.ts_sec
    spr_px = d.spread_px
    atr_arr = d.atr14
    dt_pd = pd.to_datetime(d.dt)
    day_num = (dt_pd.floor("D") - pd.Timestamp("1970-01-01")).days.to_numpy(dtype=np.int64)
    dow = dt_pd.dayofweek.to_numpy(dtype=np.int32)
    session_ok = (d.hour >= 9) & (d.hour < 21)
    spr_ok = d.spread_ok
    bar_sec = d.bar_sec
    hold_bars = d.max_hold

    trades: list[lab_f.TradeRecord] = []
    n_elig_by_split = {"IS": 0, "VALID": 0, "HOLDOUT": 0}

    free_bar = 0
    for k in range(len(sig_indices)):
        t = int(sig_indices[k])
        if t < free_bar:
            continue
        p_idx = t + 1
        if p_idx + lab_e.LIMIT_VALID_BARS + hold_bars >= n:
            continue
        if ts[p_idx] - ts[t] != bar_sec:
            continue
        if not (session_ok[p_idx] and spr_ok[p_idx]):
            continue
        atr_val = atr_arr[t]
        if not (np.isfinite(atr_val) and atr_val > 0.0):
            continue

        p_ts = pd.Timestamp(d.dt[p_idx])
        if START_DATE <= p_ts <= END_DATE:
            if p_ts < IS_END_TS:
                n_elig_by_split["IS"] += 1
            elif p_ts < VALID_END_TS:
                n_elig_by_split["VALID"] += 1
            else:
                n_elig_by_split["HOLDOUT"] += 1

        direction = int(sig_dirs[k])
        limit_px = o[p_idx] - direction * (lab_e.LIMIT_PULLBACK_ATR * atr_val)

        filled = False
        fill_idx = -1
        entry_px = 0.0
        gapped_in = False

        for m in range(p_idx, p_idx + lab_e.LIMIT_VALID_BARS):
            if m > p_idx:
                if ts[m] - ts[m - 1] != bar_sec:
                    break
                if not (session_ok[m] and spr_ok[m]):
                    break
            if direction > 0:
                if o[m] <= limit_px:
                    filled = True
                    fill_idx = m
                    entry_px = o[m]
                    gapped_in = True
                    break
                if lo[m] <= limit_px:
                    filled = True
                    fill_idx = m
                    entry_px = limit_px
                    gapped_in = False
                    break
            else:
                if o[m] >= limit_px:
                    filled = True
                    fill_idx = m
                    entry_px = o[m]
                    gapped_in = True
                    break
                if h[m] >= limit_px:
                    filled = True
                    fill_idx = m
                    entry_px = limit_px
                    gapped_in = False
                    break

        if not filled:
            free_bar = p_idx + lab_e.LIMIT_VALID_BARS
            continue

        gpnl, exit_idx = lab_e._run_be_trail_loop(
            d, fill_idx, entry_px, direction, atr_val, check_tp_on_fill=gapped_in
        )
        sl_dist = lab_e.SL_MULT * atr_val
        cost_px = lab_e.LIMIT_COST_MULT * spr_px[fill_idx]
        sw_px = _compute_swap_px_from_arrays(
            fill_idx, exit_idx, direction, day_num, dow, swap_long, swap_short, d.point
        )
        exit_day = pd.Timestamp(d.dt[exit_idx]).floor("D")

        trades.append(
            lab_f.TradeRecord(
                exit_day=exit_day,
                gross_r=float(gpnl / sl_dist),
                cost_r=float(cost_px / sl_dist),
                swap_r=float(sw_px / sl_dist),
            )
        )
        free_bar = exit_idx + 1

    cnt = lab_f.count_trades_by_split(trades)
    fill_rates = {
        sp_k: (cnt[sp_k] / n_elig_by_split[sp_k] * 100.0)
        if n_elig_by_split[sp_k] > 0
        else float("nan")
        for sp_k in ("IS", "VALID", "HOLDOUT")
    }
    return trades, fill_rates


def main() -> None:
    print("Building daily calendar index...")
    daily_idx = pd.date_range(START_DATE, END_DATE, freq="D")

    print("1/5 Building Crypto_Weekend (BTCUSD H4 C2_FriNight_Weekend)...")
    tr_crypto = lab_f.build_crypto_weekend_trades()

    print("2/5 Loading GER40 M5 data for Lab C sleeves...")
    ger_m5 = lab_c.load_m5_symbol("GER40")
    ger_sig = lab_c.generate_signals(ger_m5)
    ger_is_med = lab_f._compute_is_med_spread_px(ger_m5)

    # Sleeve 2: GER40_M5_Std (NY_Overlap 14..18, BE_Trail, Impulse_2ATR_Follow, 1.15x)
    idx_g_imp, dir_g_imp = ger_sig["Impulse_2ATR_Follow"]
    edt_s2, gpnl_s2, sl_s2, spr_s2 = lab_f._simulate_m5_with_exit_day(
        idx_g_imp, dir_g_imp, ger_m5, 14, 18, "BE_Trail"
    )
    tr_ger_m5_std = lab_f._m5_arrays_to_trades(edt_s2, gpnl_s2, sl_s2, spr_s2, 1.15 * spr_s2)

    # Sleeve 5: GER40_M5_ECN_Comm (London_Open 09..13, BE_Trail, Trend24_Pullback)
    idx_g_pb, dir_g_pb = ger_sig["Trend24_Pullback"]
    edt_s5, gpnl_s5, sl_s5, spr_s5 = lab_f._simulate_m5_with_exit_day(
        idx_g_pb, dir_g_pb, ger_m5, 9, 13, "BE_Trail"
    )
    tr_ger_m5_ecn_comm = lab_f._m5_arrays_to_trades(
        edt_s5, gpnl_s5, sl_s5, spr_s5, 0.35 * spr_s5 + 0.15 * ger_is_med
    )

    print("3/5 Building GER40_H1_Std (Full_Liquid 09..21 Donch20+Pullback1)...")
    tr_ger_h1_std = lab_f.build_ger40_h1_std_trades()

    print("4/5 Building GER40_H1_Limit (Full_Liquid 09..21 BE_Trail Donch20_Pullback1 Limit)...")
    tr_ger_h1_limit, h1_limit_fill = build_ger40_h1_limit_trades()

    sleeve_trades: dict[str, list[lab_f.TradeRecord]] = {
        "Crypto_Weekend": tr_crypto,
        "GER40_M5_Std": tr_ger_m5_std,
        "GER40_H1_Std": tr_ger_h1_std,
        "GER40_H1_Limit": tr_ger_h1_limit,
        "GER40_M5_ECN_Comm": tr_ger_m5_ecn_comm,
    }

    print("5/5 Computing daily returns, portfolios, stress & bootstrap...")
    daily_05: dict[str, pd.Series] = {}
    daily_10: dict[str, pd.Series] = {}
    for name, trs in sleeve_trades.items():
        daily_05[name] = lab_f.trades_to_daily_returns(trs, daily_idx, RISK_05, 1.0)
        daily_10[name] = lab_f.trades_to_daily_returns(trs, daily_idx, RISK_10, 1.0)

    port_defs: dict[str, list[str]] = {
        "Port_Std_Only": ["Crypto_Weekend", "GER40_M5_Std", "GER40_H1_Std"],
        "Port_Std_v2": ["Crypto_Weekend", "GER40_M5_Std", "GER40_H1_Limit"],
        "Port_ECN_Clean": ["Crypto_Weekend", "GER40_H1_Std", "GER40_M5_ECN_Comm"],
        "Port_ECN_v2": ["Crypto_Weekend", "GER40_H1_Limit", "GER40_M5_ECN_Comm"],
    }

    port_05: dict[str, pd.Series] = {}
    port_10: dict[str, pd.Series] = {}
    for pname, members in port_defs.items():
        port_05[pname] = sum(daily_05[m] for m in members)
        port_10[pname] = sum(daily_10[m] for m in members)

    sleeve_order = list(sleeve_trades.keys())
    df_corr_full = pd.DataFrame({k: daily_05[k] for k in sleeve_order})
    corr_full = df_corr_full.corr()
    corr_ho = df_corr_full[df_corr_full.index >= VALID_END_TS].corr()

    ho_idx = daily_idx[daily_idx >= VALID_END_TS]
    stress_sleeves: dict[str, dict[float, dict[str, float]]] = {}
    for name, trs in sleeve_trades.items():
        stress_sleeves[name] = {}
        for mult in STRESS_MULTS:
            s_ho = lab_f.trades_to_daily_returns(trs, ho_idx, RISK_05, mult)
            stress_sleeves[name][mult] = lab_f.compute_series_metrics(s_ho)

    stress_ports: dict[str, dict[float, dict[str, float]]] = {}
    for pname, members in port_defs.items():
        stress_ports[pname] = {}
        for mult in STRESS_MULTS:
            s_ho = sum(
                lab_f.trades_to_daily_returns(sleeve_trades[m], ho_idx, RISK_05, mult)
                for m in members
            )
            stress_ports[pname][mult] = lab_f.compute_series_metrics(s_ho)

    boot_sleeves = {
        name: lab_f.stationary_bootstrap(
            daily_05[name][daily_05[name].index >= VALID_END_TS].to_numpy()
        )
        for name in sleeve_trades
    }
    boot_ports = {
        pname: lab_f.stationary_bootstrap(
            port_05[pname][port_05[pname].index >= VALID_END_TS].to_numpy()
        )
        for pname in port_defs
    }

    # -----------------------------------------------------------------------
    # Build Markdown Report
    # -----------------------------------------------------------------------
    lines: list[str] = []
    lines.append("# Lab G: Clean Upgraded Portfolio Combinations (`v2`)")
    lines.append("")
    lines.append(
        f"- **Sample Window**: `{START_DATE.date()}` .. `{END_DATE.date()}` "
        f"(`{len(daily_idx)}` calendar days, `ANN_DAYS = 365.0`)"
    )
    lines.append(
        "- **Chronological Splits**: `IS (< 2024-01-01)` | `VALID (2024-01-01 .. 2025-06-30)` | "
        "`HOLDOUT (>= 2025-07-01)`"
    )
    lines.append(
        f"- **GER40 M5 IS Median Spread (09..21)**: `{ger_is_med:.4f}` px "
        f"(`0.15x = {0.15 * ger_is_med:.4f}` px)"
    )
    lines.append(
        f"- **`GER40_H1_Limit` Fill Rate (IS / VALID / HOLDOUT)**: "
        f"`{h1_limit_fill['IS']:.1f}%` / `{h1_limit_fill['VALID']:.1f}%` / "
        f"`{h1_limit_fill['HOLDOUT']:.1f}%`"
    )
    lines.append(
        "- **Upgrades vs Lab F**: Dropped `USA100_M5_ECN_Comm` (failed HOLDOUT) and added "
        "`GER40_H1_Limit` (`BE_Trail` + `Limit_Pullback` `0.20 * spread_px + swap` from Lab E)."
    )
    lines.append("")

    # Section 1: Individual Sleeve Performance (0.5% and 1.0%)
    lines.append("## 1. Individual Sleeve Performance (`0.5%` Risk / Trade)")
    lines.append("")
    lines.append(
        "| Sleeve | N (IS/VAL/HO) | IS Sharpe / CAGR / DD / Calmar / WinM% | "
        "VALID Sharpe / CAGR / DD / Calmar / WinM% | HOLDOUT Sharpe / CAGR / DD / Calmar / WinM% |"
    )
    lines.append("|---|---:|---|---|---|")

    def _fmt_full(m: dict[str, float]) -> str:
        return (
            f"{lab_f.fmt_num(m['sharpe'])} / {lab_f.fmt_pct(m['cagr'])} / "
            f"{lab_f.fmt_pct(m['maxdd'])} / {lab_f.fmt_calmar(m['calmar'])} / {m['win_m']:.1f}%"
        )

    def _fmt_10(m: dict[str, float]) -> str:
        return (
            f"{lab_f.fmt_num(m['sharpe'])} / {lab_f.fmt_pct(m['cagr'])} / "
            f"{lab_f.fmt_pct(m['maxdd'])} / {lab_f.fmt_calmar(m['calmar'])} / {m['win_m']:.1f}%"
        )

    for name in sleeve_order:
        cnt = lab_f.count_trades_by_split(sleeve_trades[name])
        sp = lab_f.split_series(daily_05[name])
        m_is = lab_f.compute_series_metrics(sp["IS"])
        m_va = lab_f.compute_series_metrics(sp["VALID"])
        m_ho = lab_f.compute_series_metrics(sp["HOLDOUT"])
        lines.append(
            f"| `{name}` | {cnt['IS']}/{cnt['VALID']}/{cnt['HOLDOUT']} | "
            f"{_fmt_full(m_is)} | {_fmt_full(m_va)} | {_fmt_full(m_ho)} |"
        )
    lines.append("")

    lines.append("### 1b. Individual Sleeve Performance (`1.0%` Risk / Trade)")
    lines.append("")
    lines.append(
        "| Sleeve | IS Sharpe / CAGR / DD / Calmar / WinM% | "
        "VALID Sharpe / CAGR / DD / Calmar / WinM% | "
        "HOLDOUT Sharpe / CAGR / DD / Calmar / WinM% |"
    )
    lines.append("|---|---|---|---|")
    for name in sleeve_order:
        sp = lab_f.split_series(daily_10[name])
        m_is = lab_f.compute_series_metrics(sp["IS"])
        m_va = lab_f.compute_series_metrics(sp["VALID"])
        m_ho = lab_f.compute_series_metrics(sp["HOLDOUT"])
        lines.append(
            f"| `{name}` | {_fmt_10(m_is)} | {_fmt_10(m_va)} | {_fmt_10(m_ho)} |"
        )
    lines.append("")

    # Section 2: Pairwise Daily Return Correlation Matrix
    lines.append("## 2. Pairwise Daily Return Correlation Matrix")
    lines.append("")
    short_names = {
        "Crypto_Weekend": "Crypto_Wknd",
        "GER40_M5_Std": "GER40_M5_Std",
        "GER40_H1_Std": "GER40_H1_Std",
        "GER40_H1_Limit": "GER40_H1_Lim",
        "GER40_M5_ECN_Comm": "GER40_M5_ECN",
    }
    hdr = "| Sleeve | " + " | ".join(short_names[c] for c in sleeve_order) + " |"
    sep = "|---|" + "|".join("---:" for _ in sleeve_order) + "|"

    lines.append("### Full Sample (`2021-11 .. 2026-11`)")
    lines.append("")
    lines.append(hdr)
    lines.append(sep)
    for r_k in sleeve_order:
        vals = " | ".join(f"{corr_full.loc[r_k, c_k]:+.4f}" for c_k in sleeve_order)
        lines.append(f"| `{short_names[r_k]}` | {vals} |")
    lines.append("")

    lines.append("### HOLDOUT (`>= 2025-07-01`)")
    lines.append("")
    lines.append(hdr)
    lines.append(sep)
    for r_k in sleeve_order:
        vals = " | ".join(f"{corr_ho.loc[r_k, c_k]:+.4f}" for c_k in sleeve_order)
        lines.append(f"| `{short_names[r_k]}` | {vals} |")
    lines.append("")

    # Section 3: Portfolio Combinations (0.5% and 1.0%)
    lines.append("## 3. Portfolio Combinations (Equal-Risk `0.5%`/Trade per Sleeve)")
    lines.append("")
    lines.append(
        "| Portfolio | IS Sharpe / CAGR / DD / Calmar / WinM% | "
        "VALID Sharpe / CAGR / DD / Calmar / WinM% | "
        "HOLDOUT Sharpe / CAGR / DD / Calmar / WinM% |"
    )
    lines.append("|---|---|---|---|")
    for pname in port_defs:
        sp = lab_f.split_series(port_05[pname])
        m_is = lab_f.compute_series_metrics(sp["IS"])
        m_va = lab_f.compute_series_metrics(sp["VALID"])
        m_ho = lab_f.compute_series_metrics(sp["HOLDOUT"])
        lines.append(f"| `{pname}` | {_fmt_full(m_is)} | {_fmt_full(m_va)} | {_fmt_full(m_ho)} |")
    lines.append("")

    lines.append("### 3b. Portfolio Combinations at `1.0%` Risk/Trade per Sleeve")
    lines.append("")
    lines.append(
        "| Portfolio | IS Sharpe / CAGR / DD / Calmar / WinM% | "
        "VALID Sharpe / CAGR / DD / Calmar / WinM% | "
        "HOLDOUT Sharpe / CAGR / DD / Calmar / WinM% |"
    )
    lines.append("|---|---|---|---|")
    for pname in port_defs:
        sp = lab_f.split_series(port_10[pname])
        m_is = lab_f.compute_series_metrics(sp["IS"])
        m_va = lab_f.compute_series_metrics(sp["VALID"])
        m_ho = lab_f.compute_series_metrics(sp["HOLDOUT"])
        lines.append(f"| `{pname}` | {_fmt_10(m_is)} | {_fmt_10(m_va)} | {_fmt_10(m_ho)} |")
    lines.append("")

    # Section 4: Per-Year Breakdown (2022-2026) at 0.5% risk
    lines.append("## 4. Per-Year Breakdown (`2022–2026`, `0.5%` Risk/Trade)")
    lines.append("")
    years = [2022, 2023, 2024, 2025, 2026]
    lines.append("| Series | " + " | ".join(f"{y} (Sh / Ret% / DD%)" for y in years) + " |")
    lines.append("|---|" + "|".join("---" for _ in years) + "|")
    all_series_05 = {**daily_05, **port_05}
    for name, s in all_series_05.items():
        cells = []
        for y in years:
            sub = s[s.index.year == y]
            m = lab_f.compute_series_metrics(sub)
            cells.append(
                f"{lab_f.fmt_num(m['sharpe'])} / {lab_f.fmt_pct(m['tot_ret'])} / "
                f"{lab_f.fmt_pct(m['maxdd'])}"
            )
        lines.append(f"| `{name}` | " + " | ".join(cells) + " |")
    lines.append("")

    # Section 5: HOLDOUT 1x/2x/3x Cost Stress & Stationary Bootstrap
    lines.append(
        "## 5. HOLDOUT Cost & Gap-SL Stress (`1x / 2x / 3x`) & "
        "Stationary Bootstrap (`B=1000, L=20d`)"
    )
    lines.append("")
    lines.append(
        "| Series | 1x Sh / CAGR / DD | 2x Sh / CAGR / DD | 3x Sh / CAGR / DD | "
        "P(Sh>0) | Sh p05 / p50 / p95 | MaxDD p95 |"
    )
    lines.append("|---|---|---|---|---:|---|---:|")
    for name in sleeve_order + list(port_defs.keys()):
        st = stress_sleeves[name] if name in stress_sleeves else stress_ports[name]
        bt = boot_sleeves[name] if name in boot_sleeves else boot_ports[name]

        def _fmt_s(m: dict[str, float]) -> str:
            return (
                f"{lab_f.fmt_num(m['sharpe'])} / {lab_f.fmt_pct(m['cagr'])} / "
                f"{lab_f.fmt_pct(m['maxdd'])}"
            )

        lines.append(
            f"| `{name}` | {_fmt_s(st[1.0])} | {_fmt_s(st[2.0])} | {_fmt_s(st[3.0])} | "
            f"{bt['p_sharpe_gt0']:.3f} | "
            f"{bt['sharpe_p05']:+.2f} / {bt['sharpe_p50']:+.2f} / {bt['sharpe_p95']:+.2f} | "
            f"{bt['maxdd_p95']:+.2f}% |"
        )
    lines.append("")

    # Section 6: Diagnosis & Next Methodology
    lines.append("## 6. Diagnosis & Next Methodology")
    lines.append("")
    ho_m = {
        pname: lab_f.compute_series_metrics(lab_f.split_series(port_05[pname])["HOLDOUT"])
        for pname in port_defs
    }
    h1_std_ho = lab_f.compute_series_metrics(
        lab_f.split_series(daily_05["GER40_H1_Std"])["HOLDOUT"]
    )
    h1_lim_ho = lab_f.compute_series_metrics(
        lab_f.split_series(daily_05["GER40_H1_Limit"])["HOLDOUT"]
    )
    lines.append(
        f"- **Replacing `GER40_H1_Std` with `GER40_H1_Limit` (`BE_Trail` + `Limit_Pullback`)**: "
        f"On HOLDOUT (`0.5%` risk), `GER40_H1_Limit` achieved Sharpe `{h1_lim_ho['sharpe']:+.2f}` "
        f"(CAGR `{h1_lim_ho['cagr']:+.2f}%`, MaxDD `{h1_lim_ho['maxdd']:+.2f}%`) vs "
        f"`GER40_H1_Std` Sharpe `{h1_std_ho['sharpe']:+.2f}` (CAGR `{h1_std_ho['cagr']:+.2f}%`, "
        f"MaxDD `{h1_std_ho['maxdd']:+.2f}%`)."
    )
    lines.append(
        f"- **Standard Account Upgrade (`Port_Std_Only` vs `Port_Std_v2`)**: "
        f"HOLDOUT Sharpe moved from `{ho_m['Port_Std_Only']['sharpe']:+.2f}` "
        f"(CAGR `{ho_m['Port_Std_Only']['cagr']:+.2f}%`, "
        f"MaxDD `{ho_m['Port_Std_Only']['maxdd']:+.2f}%`, "
        f"Boot `P(Sh>0)={boot_ports['Port_Std_Only']['p_sharpe_gt0']:.3f}`) to "
        f"`{ho_m['Port_Std_v2']['sharpe']:+.2f}` "
        f"(CAGR `{ho_m['Port_Std_v2']['cagr']:+.2f}%`, "
        f"MaxDD `{ho_m['Port_Std_v2']['maxdd']:+.2f}%`, "
        f"Boot `P(Sh>0)={boot_ports['Port_Std_v2']['p_sharpe_gt0']:.3f}`)."
    )
    lines.append(
        f"- **ECN Clean Upgrade (`Port_ECN_Clean` vs `Port_ECN_v2`)**: "
        f"Dropping `USA100_M5_ECN_Comm` left `Port_ECN_Clean` at HOLDOUT Sharpe "
        f"`{ho_m['Port_ECN_Clean']['sharpe']:+.2f}` "
        f"(CAGR `{ho_m['Port_ECN_Clean']['cagr']:+.2f}%`, "
        f"MaxDD `{ho_m['Port_ECN_Clean']['maxdd']:+.2f}%`, "
        f"Boot `P(Sh>0)={boot_ports['Port_ECN_Clean']['p_sharpe_gt0']:.3f}`), and upgrading to "
        f"`Port_ECN_v2` yielded HOLDOUT Sharpe `{ho_m['Port_ECN_v2']['sharpe']:+.2f}` "
        f"(CAGR `{ho_m['Port_ECN_v2']['cagr']:+.2f}%`, "
        f"MaxDD `{ho_m['Port_ECN_v2']['maxdd']:+.2f}%`, "
        f"Boot `P(Sh>0)={boot_ports['Port_ECN_v2']['p_sharpe_gt0']:.3f}`)."
    )
    lines.append(
        "- **Cost Stress Resilience**: Compare `1x -> 3x` HOLDOUT Sharpe across all four "
        "portfolios in Section 5; `Limit_Pullback` (`0.20x` spread) reduces sensitivity to "
        "spread widening relative to market-entry sleeves (`1.15x`), though passive limit fills "
        "require live broker fill-rate and adverse-selection validation."
    )
    lines.append(
        "- **Next Methodology**: (1) Test inverse-volatility / risk-parity sleeve weighting so "
        "higher-frequency M5 sleeves and lower-frequency H1/H4 sleeves contribute balanced daily "
        "variance; (2) run shadow/demo MT5 execution for `GER40_H1_Limit` to verify real-world "
        "limit fill rates (`~60-70%` expected) and realized slippage vs the `0.20x` assumption; "
        "(3) evaluate adding a 4th uncorrelated asset/session sleeve (e.g., Asia/London FX or "
        "Gold/Commodities) only if it passes strict `VALID` BH-FDR and `HOLDOUT` positive Sharpe."
    )
    lines.append("")

    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {REPORT_PATH}")

    for pname in port_defs:
        sp = lab_f.split_series(port_05[pname])
        m_is = lab_f.compute_series_metrics(sp["IS"])
        m_va = lab_f.compute_series_metrics(sp["VALID"])
        m_ho = lab_f.compute_series_metrics(sp["HOLDOUT"])
        bt = boot_ports[pname]
        print(
            f"{pname:16s} | IS Sh={m_is['sharpe']:+.2f} | VAL Sh={m_va['sharpe']:+.2f} | "
            f"HO Sh={m_ho['sharpe']:+.2f} CAGR={m_ho['cagr']:+.2f}% DD={m_ho['maxdd']:+.2f}% "
            f"Calmar={m_ho['calmar']:.2f} WinM={m_ho['win_m']:.1f}% | "
            f"Boot P(Sh>0)={bt['p_sharpe_gt0']:.3f} p50={bt['sharpe_p50']:+.2f} "
            f"DDp95={bt['maxdd_p95']:+.2f}%"
        )


if __name__ == "__main__":
    main()
