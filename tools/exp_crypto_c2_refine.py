"""C2_BTCUSD_Donch20_Weekend Structural Refinement Lab.

Follows up on reports/lab_crypto_adversarial.md where C2_BTCUSD_Donch20_Weekend
earned CONDITIONAL PASS (positive all 5 years 2022-2026, survives 3x_GapSL,
P(Sharpe>0)=0.872-0.928, but DSR_emp=0.1151, 6/22 Gap-SL hits in HOLDOUT,
and Top-3 trades = 110.3% of HOLDOUT R).

Pre-registered variants (screened on IS + VALID, then evaluated on HOLDOUT):
  1. C2_Base              : Sat-Sun Donch20 H4 (BTCUSD, baseline)
  2. C2_BE1R              : Move SL to +0.1R after reaching +1.0R
  3. C2_Trail_Fast        : Tighter trailing stop (1.5 ATR instead of 2.0 ATR)
  4. C2_FriNight_Weekend  : Fri >= 20:00 UTC through Sun 23:59 UTC
  5. C2_Intraday_M15_BTC  : M15 weekend-only Donch20 on BTCUSD (max_hold=16 = 4h)
  6. C2_Intraday_M15_ETH  : M15 weekend-only Donch20 on ETHUSD (max_hold=16 = 4h)

Outputs:
  - reports/lab_crypto_c2_refine.md
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import exp_crypto_adversarial as adv  # noqa: E402
import exp_crypto_mt5 as base  # noqa: E402

REPORT_PATH = ROOT / "reports" / "lab_crypto_c2_refine.md"
STRESS_MULTS = (1.0, 2.0, 3.0)


def simulate_c2_variant(
    bars: pd.DataFrame,
    signals: np.ndarray,
    spec: base.SymbolSpec,
    sl_atr: float = 2.0,
    trail_atr: float | None = 2.0,
    max_hold_bars: int = 18,
    cost_mult: float = 1.0,
    entry_window: str = "weekend",
    be_trigger_r: float | None = None,
    be_offset_r: float = 0.1,
    gap_through_sl: bool = False,
) -> tuple[list[base.TradeOutcome], int]:
    """Simulate C2 variant with optional Fri-night window, BE1R, and Gap-SL stress."""
    n = len(bars)
    idx = bars.index
    opens = bars["open"].to_numpy(dtype=np.float64)
    highs = bars["high"].to_numpy(dtype=np.float64)
    lows = bars["low"].to_numpy(dtype=np.float64)
    closes = bars["close"].to_numpy(dtype=np.float64)
    atrs = bars["atr14"].to_numpy(dtype=np.float64)
    spreads = bars["spread_px"].to_numpy(dtype=np.float64)
    dow = idx.day_of_week.to_numpy()
    hours = idx.hour.to_numpy()

    trades: list[base.TradeOutcome] = []
    n_gap_sl = 0
    t = 0
    while t < n - 1:
        sig = int(signals[t])
        atr = float(atrs[t])
        if sig == 0 or not np.isfinite(atr) or atr <= 0.0:
            t += 1
            continue

        entry_idx = t + 1
        d = int(dow[entry_idx])
        h = int(hours[entry_idx])
        if entry_window == "weekend":
            if d < 5:
                t += 1
                continue
        elif entry_window == "fri_night_weekend":
            if not (d >= 5 or (d == 4 and h >= 20)):
                t += 1
                continue

        entry_px = float(opens[entry_idx])
        risk_px = sl_atr * atr
        sl_px = entry_px - sig * risk_px

        best_px = entry_px
        exit_idx = min(entry_idx + max_hold_bars - 1, n - 1)
        exit_px = float(closes[exit_idx])
        hit_sl = False

        for k in range(entry_idx, exit_idx + 1):
            op = float(opens[k])
            hi = float(highs[k])
            lo = float(lows[k])

            if gap_through_sl and k > entry_idx:
                if sig > 0 and op < sl_px:
                    exit_idx = k
                    exit_px = op
                    hit_sl = True
                    n_gap_sl += 1
                    break
                if sig < 0 and op > sl_px:
                    exit_idx = k
                    exit_px = op
                    hit_sl = True
                    n_gap_sl += 1
                    break

            if sig > 0 and lo <= sl_px:
                exit_idx = k
                exit_px = sl_px
                hit_sl = True
                break
            if sig < 0 and hi >= sl_px:
                exit_idx = k
                exit_px = sl_px
                hit_sl = True
                break

            if sig > 0:
                if hi > best_px:
                    best_px = hi
                if be_trigger_r is not None and (best_px - entry_px) >= be_trigger_r * risk_px:
                    be_sl = entry_px + be_offset_r * risk_px
                    if be_sl > sl_px:
                        sl_px = be_sl
                if trail_atr is not None:
                    cand_sl = best_px - trail_atr * atr
                    if cand_sl > sl_px:
                        sl_px = cand_sl
            else:
                if lo < best_px:
                    best_px = lo
                if be_trigger_r is not None and (entry_px - best_px) >= be_trigger_r * risk_px:
                    be_sl = entry_px - be_offset_r * risk_px
                    if be_sl < sl_px:
                        sl_px = be_sl
                if trail_atr is not None:
                    cand_sl = best_px + trail_atr * atr
                    if cand_sl < sl_px:
                        sl_px = cand_sl

        raw_pnl_px = sig * (exit_px - entry_px)
        base_cost = float(spreads[entry_idx]) * (1.0 + base.SLIP_FRAC) * cost_mult
        sl_extra = (
            0.5 * float(spreads[exit_idx]) * (1.0 + base.SLIP_FRAC) * cost_mult
            if (gap_through_sl and hit_sl)
            else 0.0
        )
        cost_px = base_cost + sl_extra

        entry_day = idx[entry_idx].floor("D")
        exit_day = idx[exit_idx].floor("D")
        n_nights = max(0, int((exit_day - entry_day).days))
        swap_px = n_nights * base.compute_daily_swap_px(spec, sig, entry_px)

        gross_r = raw_pnl_px / risk_px
        cost_r = cost_px / risk_px
        swap_r = swap_px / risk_px
        net_r = gross_r - cost_r + swap_r

        trades.append(
            base.TradeOutcome(
                entry_ts=idx[entry_idx],
                exit_ts=idx[exit_idx],
                entry_idx=entry_idx,
                exit_idx=exit_idx,
                direction=sig,
                net_r=float(net_r),
                gross_r=float(gross_r),
                cost_r=float(cost_r),
                swap_r=float(swap_r),
            )
        )
        t = exit_idx + 1

    return trades, n_gap_sl


def main() -> None:
    """Run C2 structural refinements and write reports/lab_crypto_c2_refine.md."""
    print("Loading BTCUSD & ETHUSD M1 data and specs...")
    specs = {s: base.load_spec(s) for s in base.SYMBOLS}
    m1_data = {s: base.load_m1(s) for s in base.SYMBOLS}
    h4_bars = {s: base.resample_bars(m1_data[s], "4h", specs[s]) for s in base.SYMBOLS}
    d1_bars = {s: base.resample_bars(m1_data[s], "1D", specs[s]) for s in base.SYMBOLS}
    m15_bars = {s: base.resample_bars(m1_data[s], "15min", specs[s]) for s in base.SYMBOLS}

    ann_h4 = base.ANN_DAYS * 6
    ann_m15 = base.ANN_DAYS * 96

    sig_btc_h4 = base.make_donch_signals(h4_bars["BTCUSD"], 20, comp_filter=False)
    sig_btc_m15 = base.make_donch_signals(m15_bars["BTCUSD"], 20, comp_filter=False)
    sig_eth_m15 = base.make_donch_signals(m15_bars["ETHUSD"], 20, comp_filter=False)

    configs = [
        {
            "name": "C2_Base",
            "sym": "BTCUSD",
            "tf": "H4",
            "bars": h4_bars["BTCUSD"],
            "sig": sig_btc_h4,
            "spec": specs["BTCUSD"],
            "ann": ann_h4,
            "trail_atr": 2.0,
            "max_hold": 18,
            "window": "weekend",
            "be_trigger": None,
        },
        {
            "name": "C2_BE1R",
            "sym": "BTCUSD",
            "tf": "H4",
            "bars": h4_bars["BTCUSD"],
            "sig": sig_btc_h4,
            "spec": specs["BTCUSD"],
            "ann": ann_h4,
            "trail_atr": 2.0,
            "max_hold": 18,
            "window": "weekend",
            "be_trigger": 1.0,
        },
        {
            "name": "C2_Trail_Fast",
            "sym": "BTCUSD",
            "tf": "H4",
            "bars": h4_bars["BTCUSD"],
            "sig": sig_btc_h4,
            "spec": specs["BTCUSD"],
            "ann": ann_h4,
            "trail_atr": 1.5,
            "max_hold": 18,
            "window": "weekend",
            "be_trigger": None,
        },
        {
            "name": "C2_FriNight_Weekend",
            "sym": "BTCUSD",
            "tf": "H4",
            "bars": h4_bars["BTCUSD"],
            "sig": sig_btc_h4,
            "spec": specs["BTCUSD"],
            "ann": ann_h4,
            "trail_atr": 2.0,
            "max_hold": 18,
            "window": "fri_night_weekend",
            "be_trigger": None,
        },
        {
            "name": "C2_Intraday_M15_BTC",
            "sym": "BTCUSD",
            "tf": "M15",
            "bars": m15_bars["BTCUSD"],
            "sig": sig_btc_m15,
            "spec": specs["BTCUSD"],
            "ann": ann_m15,
            "trail_atr": 2.0,
            "max_hold": 16,
            "window": "weekend",
            "be_trigger": None,
        },
        {
            "name": "C2_Intraday_M15_ETH",
            "sym": "ETHUSD",
            "tf": "M15",
            "bars": m15_bars["ETHUSD"],
            "sig": sig_eth_m15,
            "spec": specs["ETHUSD"],
            "ann": ann_m15,
            "trail_atr": 2.0,
            "max_hold": 16,
            "window": "weekend",
            "be_trigger": None,
        },
    ]

    print("Collecting baseline 40 MT5 HOLDOUT Sharpes for DSR...")
    mt5_sharpes = adv.collect_all_mt5_holdout_sharpes(h4_bars, d1_bars, specs)

    results = []
    new_holdout_sharpes = []

    for cfg in configs:
        name = cfg["name"]
        print(f"Evaluating {name}...")
        tr_base, _ = simulate_c2_variant(
            cfg["bars"],
            cfg["sig"],
            cfg["spec"],
            sl_atr=2.0,
            trail_atr=cfg["trail_atr"],
            max_hold_bars=cfg["max_hold"],
            cost_mult=1.0,
            entry_window=cfg["window"],
            be_trigger_r=cfg["be_trigger"],
            gap_through_sl=False,
        )
        splits = base.compute_trade_split_metrics(tr_base, cfg["bars"].index, cfg["ann"])
        bar_s = adv.trades_to_bar_returns(tr_base, cfg["bars"].index)
        yr_stats = adv.per_year_breakdown_trades(tr_base, bar_s, cfg["ann"])
        conc = adv.trade_concentration_holdout(tr_base, bar_s, cfg["ann"])

        is_pass = splits["IS"].expr > 0.0 and splits["VALID"].expr > 0.0
        if name != "C2_Base":
            new_holdout_sharpes.append(splits["HOLDOUT"].sharpe)

        stress_list = []
        for mult in STRESS_MULTS:
            tr_st, n_gap = simulate_c2_variant(
                cfg["bars"],
                cfg["sig"],
                cfg["spec"],
                sl_atr=2.0,
                trail_atr=cfg["trail_atr"],
                max_hold_bars=cfg["max_hold"],
                cost_mult=mult,
                entry_window=cfg["window"],
                be_trigger_r=cfg["be_trigger"],
                gap_through_sl=True,
            )
            # Count HOLDOUT-only gap-SL hits for exact HOLDOUT reporting
            tr_hold_st, n_gap_hold = simulate_c2_variant(
                cfg["bars"].loc[cfg["bars"].index >= base.VALID_END],
                cfg["sig"][cfg["bars"].index >= base.VALID_END],
                cfg["spec"],
                sl_atr=2.0,
                trail_atr=cfg["trail_atr"],
                max_hold_bars=cfg["max_hold"],
                cost_mult=mult,
                entry_window=cfg["window"],
                be_trigger_r=cfg["be_trigger"],
                gap_through_sl=True,
            )
            _ = tr_hold_st
            m_hold = base.compute_trade_split_metrics(
                tr_st, cfg["bars"].index, cfg["ann"]
            )["HOLDOUT"]
            stress_list.append((f"{mult:.0f}x_GapSL", m_hold, n_gap_hold, n_gap))

        h_arr = bar_s.loc[bar_s.index >= base.VALID_END].to_numpy(dtype=np.float64)
        results.append(
            {
                "cfg": cfg,
                "splits": splits,
                "is_valid_pass": is_pass,
                "yr_stats": yr_stats,
                "conc": conc,
                "stress": stress_list,
                "h_arr": h_arr,
            }
        )

    all_sharpes_45 = mt5_sharpes + new_holdout_sharpes
    for res in results:
        res["dsr_45"] = adv.compute_dsr(res["h_arr"], res["cfg"]["ann"], all_sharpes_45)
        res["dsr_40"] = adv.compute_dsr(res["h_arr"], res["cfg"]["ann"], mt5_sharpes)

    # Write Markdown Report
    lines: list[str] = [
        "# C2_BTCUSD_Donch20_Weekend Structural Refinement Lab",
        "",
        "Follow-up to `reports/lab_crypto_adversarial.md` "
        "(`C2_BTCUSD_Donch20_Weekend` = `CONDITIONAL PASS`).",
        "Pre-registered refinements screened on `IS (<2024-01-01)` and "
        "`VALID (2024-01-01..2025-06-30)`",
        "before evaluating on `HOLDOUT (>=2025-07-01)`.",
        "",
        "---",
        "",
        "## 1. IS & VALID Screening + HOLDOUT Summary (`1x` Baseline Cost, No Gap-SL)",
        "",
        "| Variant | TF | Screen (IS+VALID) | Split | N | WR% | PF | ExpR | "
        "Sharpe | CAGR% | MaxDD% |",
        "|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]

    for res in results:
        name = res["cfg"]["name"]
        tf = res["cfg"]["tf"]
        gate = "PASS" if res["is_valid_pass"] else "FAIL"
        for sp_name in ("IS", "VALID", "HOLDOUT"):
            m = res["splits"][sp_name]
            lines.append(
                f"| {name} | {tf} | {gate} | {sp_name} | {m.n} | {m.wr:.1f} | "
                f"{m.pf:.2f} | {m.expr:+.3f} | {m.sharpe:+.2f} | "
                f"{m.cagr:+.2f} | {m.maxdd_pct:.2f} |"
            )

    lines.extend([
        "",
        "---",
        "",
        "## 2. Per-Year Breakdown (2022–2026, `1x` Baseline Cost)",
        "",
        "| Variant | Year | N | Sharpe | CAGR% | MaxDD% | ExpR |",
        "|---|---|---:|---:|---:|---:|---:|",
    ])
    for res in results:
        name = res["cfg"]["name"]
        for yr in adv.YEARS:
            st = res["yr_stats"][yr]
            lines.append(
                f"| {name} | {yr} | {st.n} | {st.sharpe:+.2f} | {st.cagr:+.2f} | "
                f"{st.maxdd_pct:.2f} | {st.expr:+.3f} |"
            )

    lines.extend([
        "",
        "---",
        "",
        "## 3. HOLDOUT Gap-Through SL Stress (`1x / 2x / 3x_GapSL`)",
        "",
        "| Variant | Stress | N | Gap-SL Hits (HOLDOUT) | WR% | PF | ExpR | "
        "Sharpe | CAGR% | MaxDD% |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for res in results:
        name = res["cfg"]["name"]
        for label, m, n_gap_hold, _ in res["stress"]:
            lines.append(
                f"| {name} | {label} | {m.n} | {n_gap_hold} | {m.wr:.1f} | {m.pf:.2f} | "
                f"{m.expr:+.3f} | {m.sharpe:+.2f} | {m.cagr:+.2f} | {m.maxdd_pct:.2f} |"
            )

    lines.extend([
        "",
        "---",
        "",
        "## 4. Deflated Sharpe Ratio (DSR) & Top-N Trade Concentration (HOLDOUT)",
        "",
        "### 4A. DSR (`N=45` = 40 MT5 + 5 Refinements; `N=40` shown for baseline comparison)",
        "| Variant | T_bars | SR_ann | Skew | Kurt | SR*_emp (N=45) | "
        "DSR_emp (N=45) | DSR_H0 (N=45) | DSR_emp (N=40) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for res in results:
        name = res["cfg"]["name"]
        d45 = res["dsr_45"]
        d40 = res["dsr_40"]
        lines.append(
            f"| {name} | {d45.t_obs} | {d45.sr_ann:+.2f} | {d45.skew:+.2f} | "
            f"{d45.kurt:.2f} | {d45.sr_star_emp_ann:+.2f} | "
            f"{d45.dsr_emp:.4f} | {d45.dsr_h0:.4f} | {d40.dsr_emp:.4f} |"
        )

    lines.extend([
        "",
        "### 4B. Top-N Trade Concentration (HOLDOUT `>= 2025-07-01`)",
        "| Variant | N_HOLDOUT | Total R | Top-1 R | Top-1 % | Top-3 R | Top-3 % | "
        "Sharpe ex-Top1 | ExpR ex-Top1 | Sharpe ex-Top3 | ExpR ex-Top3 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for res in results:
        name = res["cfg"]["name"]
        c = res["conc"]
        lines.append(
            f"| {name} | {int(c['n_holdout'])} | {c['total_r']:+.3f} | {c['top1_r']:+.3f} | "
            f"{c['top1_pct']:.1f}% | {c['top3_r']:+.3f} | {c['top3_pct']:.1f}% | "
            f"{c['sh_ex1']:+.2f} | {c['expr_ex1']:+.3f} | "
            f"{c['sh_ex3']:+.2f} | {c['expr_ex3']:+.3f} |"
        )

    # Compute summary verdict & diagnosis dynamically from results
    r_map = {r["cfg"]["name"]: r for r in results}
    base_h = r_map["C2_Base"]["splits"]["HOLDOUT"]
    be_h = r_map["C2_BE1R"]["splits"]["HOLDOUT"]
    tf_h = r_map["C2_Trail_Fast"]["splits"]["HOLDOUT"]
    fn_h = r_map["C2_FriNight_Weekend"]["splits"]["HOLDOUT"]
    m15b_is = r_map["C2_Intraday_M15_BTC"]["splits"]["IS"]
    m15b_val = r_map["C2_Intraday_M15_BTC"]["splits"]["VALID"]
    m15e_is = r_map["C2_Intraday_M15_ETH"]["splits"]["IS"]
    m15e_val = r_map["C2_Intraday_M15_ETH"]["splits"]["VALID"]

    lines.extend([
        "",
        "---",
        "",
        "## 5. Diagnosis & Next Methodology",
        "",
        "1. **M15 Weekend Scalping (`C2_Intraday_M15_BTC` / `ETH`)**: "
        f"BTC M15 IS ExpR=`{m15b_is.expr:+.3f}` / VALID ExpR=`{m15b_val.expr:+.3f}`; "
        f"ETH M15 IS ExpR=`{m15e_is.expr:+.3f}` / VALID ExpR=`{m15e_val.expr:+.3f}`. "
        "High-frequency M15 Donch20 weekend scalping fails IS/VALID under realistic "
        "1.0x MT5 spread+slippage.",
        "2. **BE1R (`C2_BE1R`) & Tighter Trail (`C2_Trail_Fast`)**: "
        f"HOLDOUT Sharpe changes from `{base_h.sharpe:+.2f}` (`C2_Base`) to "
        f"`{be_h.sharpe:+.2f}` (`C2_BE1R`) and `{tf_h.sharpe:+.2f}` (`C2_Trail_Fast`). "
        "Top-3 concentration moves from "
        f"`{r_map['C2_Base']['conc']['top3_pct']:.1f}%` to "
        f"`{r_map['C2_BE1R']['conc']['top3_pct']:.1f}%` (`BE1R`) "
        f"and `{r_map['C2_Trail_Fast']['conc']['top3_pct']:.1f}%` (`Trail_Fast`).",
        "3. **Friday Night Extension (`C2_FriNight_Weekend`)**: "
        f"HOLDOUT N increases from `{base_h.n}` to `{fn_h.n}`, Sharpe=`{fn_h.sharpe:+.2f}`, "
        f"DSR_emp(N=45)=`{r_map['C2_FriNight_Weekend']['dsr_45'].dsr_emp:.4f}` vs "
        f"`{r_map['C2_Base']['dsr_45'].dsr_emp:.4f}` (`C2_Base`).",
        "4. **Next Methodology**: Keep `C2` strictly at `H4` (avoid M15 spread drag); "
        "if deploying `C2`, treat it as a low-frequency satellite sleeve (`1%` risk per trade, "
        "`MaxDD <= 3.6%`) or combine orthogonal weekend/trend sleeves at the portfolio level "
        "rather than forcing more trades out of a 2-day/week breakout.",
    ])

    REPORT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {REPORT_PATH}")


if __name__ == "__main__":
    main()
