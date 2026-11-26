#!/usr/bin/env python3
"""Independent Research Reproducibility & Quantitative Audit script.

Reproduces key metrics directly from raw datasets and source modules without
reading pre-generated markdown reports:
  1. Dataset fingerprints (11 M1 CSVs, calendar.csv, tick parquet lake, Yahoo macro).
  2. v13 Tick Microstructure (1s autocorr, cost accounting, Tick-Burst IS/OOS).
  3. v14/v15 Cross-Sectional Deep Audit (D1/H4, benchmarks, 120-cell plateau, 1x-3x costs).
  4. v15 Multi-Strategy Portfolio (5 strategies, LogReg_L2 thr, News/Rollover gate,
     EqualWeight / InvVol_10VT / ERC_10VT, gross leverage, 1000-path Block Bootstrap).
"""

from __future__ import annotations

import datetime as dt
import glob
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
TOOLS_DIR = ROOT / "tools"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

import audit_cross_sectional_deep as acd  # noqa: E402
import audit_multi_strategy_portfolio as ams  # noqa: E402
import exp_cross_sectional as ecs  # noqa: E402
import tick_microstructure as tm  # noqa: E402

DATA_DIR = ROOT / "data"
SYMBOLS_11 = list(ecs.SYMBOLS)


def print_header(title: str) -> None:
    print(f"\n{'=' * 80}\n{title}\n{'=' * 80}")


def audit_dataset_fingerprints() -> None:
    print_header("1. DATASET FINGERPRINTS")

    # 1a. M1 CSVs + spec.csv
    print("\n--- 11-Asset M1 CSVs & Broker Specs ---")
    total_m1_rows = 0
    for sym in SYMBOLS_11:
        m1_path = DATA_DIR / f"{sym}_M1.csv"
        spec_path = DATA_DIR / f"{sym}_spec.csv"
        sp = pd.read_csv(spec_path).set_index("key")["value"]
        df = pd.read_csv(m1_path, usecols=["time", "spread"])
        n_rows = len(df)
        total_m1_rows += n_rows
        t_min = pd.to_datetime(int(df["time"].min()), unit="s")
        t_max = pd.to_datetime(int(df["time"].max()), unit="s")
        med_spr = float(df.loc[df["spread"] > 0, "spread"].median()) * float(sp["point"])
        print(
            f"{sym:8s} | broker={sp['server']} | tz_off={sp['gmt_offset_now_sec']}s "
            f"| rows={n_rows:9,d} | {t_min} .. {t_max} "
            f"| med_spr={med_spr:.5f} | sw_L={sp['swap_long']} sw_S={sp['swap_short']}"
        )
    print(f"Total M1 files: {len(SYMBOLS_11)}, Total M1 rows: {total_m1_rows:,d}")

    # 1b. Calendar CSV
    cal = pd.read_csv(DATA_DIR / "calendar.csv", usecols=["time", "currency", "importance"])
    usd3 = cal[(cal["currency"] == "USD") & (cal["importance"] == 3)]
    c_min = pd.to_datetime(int(cal["time"].min()), unit="s", utc=True)
    c_max = pd.to_datetime(int(cal["time"].max()), unit="s", utc=True)
    print(
        f"\ncalendar.csv: total_rows={len(cal):,d}, USD_imp3={len(usd3):,d}, "
        f"UTC range={c_min} .. {c_max}"
    )

    # 1c. Tick Parquet Lake
    tick_files = sorted(glob.glob(str(DATA_DIR / "lake/ticks/**/*.parquet"), recursive=True))
    print(f"\nTick Parquet files: {len(tick_files)}")
    con = duckdb.connect()
    for sym in tm.load_symbols(con):
        sdf = tm.load_symbol_ticks(con, sym)
        summ, _ = tm.compute_symbol_summary(sdf, sym)
        print(
            f"Tick {sym:7s} | rows={summ['total_ticks']:,d} | dates={summ['n_dates']} "
            f"({summ['min_date']}..{summ['max_date']}) | {summ['min_dt']}..{summ['max_dt']} "
            f"| spr min/med/p95/max={summ['min_spread']:.4f}/{summ['med_spread']:.4f}/"
            f"{summ['p95_spread']:.4f}/{summ['max_spread']:.4f} "
            f"| crossed={summ['crossed']} locked={summ['locked']} non_mono={summ['non_monotonic']}"
        )
    con.close()

    # 1d. Exogenous Yahoo Parquet
    exo_files = sorted((DATA_DIR / "exogenous").glob("yahoo_*.parquet"))
    print(f"\nExogenous Yahoo Parquet files: {len(exo_files)}")
    for p in exo_files:
        edf = pd.read_parquet(p, columns=["trade_date"])
        print(
            f"  {p.name:24s} | rows={len(edf):5,d} | "
            f"{edf['trade_date'].min()} .. {edf['trade_date'].max()}"
        )


def audit_v13_tick_microstructure() -> None:
    print_header("2. v13 TICK MICROSTRUCTURE REPRODUCTION")
    con = duckdb.connect()
    for sym in tm.load_symbols(con):
        sdf = tm.load_symbol_ticks(con, sym)
        summ, valid = tm.compute_symbol_summary(sdf, sym)
        hourly = tm.compute_hourly_microstructure(valid)
        grid = tm.compute_grid_autocorr(valid, summ["med_spread"])
        prec = tm.compute_precursors_is_oos(valid)

        print(f"\n--- {sym} ---")
        g1 = next(r for r in grid if r["dt_sec"] == 1)
        print(
            f"1s Autocorr: N_pairs={g1['n_pairs']:,d}, rho1_ret={g1['rho1_ret']:.5f}, "
            f"t={g1['t_ret']:.2f}, p={g1['p_ret']:.2e}, Rule={g1['rule']}, "
            f"N_trades={g1['n_trades']:,d}, GrossExp={g1['gross_exp']:.5f}, "
            f"MedSpr={g1['med_spread']:.4f}, NetExp={g1['net_exp']:.5f}"
        )
        print(
            f"Precursors Split: IS={prec['n_hours_is']}h ({prec['n_bars_is']:,d} 1m bars), "
            f"OOS={prec['n_hours_oos']}h ({prec['n_bars_oos']:,d} 1m bars), "
            f"ticks_p90={prec['ticks_p90']:.1f}, spread_p90={prec['spread_p90']:.4f}"
        )
        for t in prec["tests"]:
            print(
                f"  {t['feature']} [{t['horizon']}]: N_high={t['n_high']}, N_norm={t['n_norm']}, "
                f"mean_high={t['mean_high']:.4f}, mean_norm={t['mean_norm']:.4f}, "
                f"ratio={t['ratio']:.2f}x, Welch_p={t['t_pval']:.2e}, MW_p={t['mw_pval']:.2e}"
            )
        if sym == "GER40":
            h_ill = hourly.filter(hourly["hour"].is_in([3, 4, 5, 6, 7, 8]))
            h_liq = hourly.filter(hourly["hour"].is_in(list(range(10, 23))))
            print(
                f"  GER40 MedSpread hours 03..08: "
                f"{h_ill['med_spread'].min():.2f}..{h_ill['med_spread'].max():.2f} | "
                f"hours 10..22: {h_liq['med_spread'].min():.2f}..{h_liq['med_spread'].max():.2f}"
            )
    con.close()


def audit_v14_v15_cross_sectional() -> None:
    print_header("3. v14/v15 CROSS-SECTIONAL DEEP AUDIT")
    uni_d1 = ecs.load_universe("D1")
    uni_h4 = ecs.load_universe("H4")
    fac_d1 = ecs.compute_factors(uni_d1)
    fac_h4 = ecs.compute_factors(uni_h4)

    vol_d1 = uni_d1.ret.rolling(20 * uni_d1.bars_per_day).std(ddof=1) * np.sqrt(
        uni_d1.ann_factor
    )
    vol_h4 = uni_h4.ret.rolling(20 * uni_h4.bars_per_day).std(ddof=1) * np.sqrt(
        uni_h4.ann_factor
    )

    w_d1_lo = ecs.build_long_only_vol_target_weights(
        fac_d1["CS_Mom_20d"],
        uni_d1.ret,
        vol_d1,
        top_k=2,
        target_vol=0.10,
        require_pos_mom=False,
        vol_win=20 * uni_d1.bars_per_day,
        ann_factor=uni_d1.ann_factor,
    )
    w_h4_pm = ecs.build_long_only_vol_target_weights(
        fac_h4["CS_Mom_20d"],
        uni_h4.ret,
        vol_h4,
        top_k=2,
        target_vol=0.10,
        require_pos_mom=True,
        vol_win=20 * uni_h4.bars_per_day,
        ann_factor=uni_h4.ann_factor,
    )

    def eval_splits(uni: ecs.UniverseData, w: pd.DataFrame, cost_mult: float) -> dict:
        _, net_r, to = acd.simulate_portfolio_ext(uni, w, cost_mult=cost_mult)
        warm = 65 * uni.bars_per_day
        net_w = net_r.iloc[warm:]
        to_w = to.iloc[warm:]
        idx = net_w.index
        masks = {
            "IS": idx < ecs.IS_END,
            "VALID": (idx >= ecs.IS_END) & (idx < ecs.VALID_END),
            "HOLDOUT": idx >= ecs.VALID_END,
        }
        return {
            sp: acd.calc_metrics_ext(net_w[m], to_w[m], uni.ann_factor, uni.bars_per_day)
            for sp, m in masks.items()
        }

    print("\n--- Cost Stress Test (1x / 2x / 3x) ---")
    for name, uni, w in [
        ("D1 LO_Top2_VolTgt10", uni_d1, w_d1_lo),
        ("H4 LO_Top2_VolTgt10_PosMom", uni_h4, w_h4_pm),
    ]:
        for cm in (1.0, 2.0, 3.0):
            res = eval_splits(uni, w, cm)
            print(
                f"{name:28s} | {cm:.0f}x | "
                f"IS Sh={res['IS']['sharpe']:+.2f} | "
                f"VALID Sh={res['VALID']['sharpe']:+.2f} | "
                f"HOLDOUT Sh={res['HOLDOUT']['sharpe']:+.2f} "
                f"CAGR={res['HOLDOUT']['cagr']*100:+.2f}% "
                f"MaxDD={res['HOLDOUT']['maxdd']*100:.2f}% "
                f"Calmar={res['HOLDOUT']['calmar']:+.2f} "
                f"Turn/d={res['HOLDOUT']['turnover_day']*100:.1f}%"
            )

    print("\n--- Benchmarks (1x Cost, HOLDOUT) ---")
    bms = [
        ("D1 EW_11Asset_BH_Daily", acd.build_equal_weight_weights(uni_d1, None), 1),
        (
            "D1 RiskParity_11Asset_VolTgt10",
            acd.build_risk_parity_weights(uni_d1, vol_d1, 0.10, 20 * uni_d1.bars_per_day),
            1,
        ),
        (
            "D1 XAUUSD_BH_VolTgt10",
            acd.build_single_asset_vol_target_weights(
                uni_d1, "XAUUSD", vol_d1, 0.10, 20 * uni_d1.bars_per_day
            ),
            1,
        ),
        (
            "D1 USA100_BH_VolTgt10",
            acd.build_single_asset_vol_target_weights(
                uni_d1, "USA100", vol_d1, 0.10, 20 * uni_d1.bars_per_day
            ),
            1,
        ),
        (
            "D1 BTCUSD_BH_VolTgt10",
            acd.build_single_asset_vol_target_weights(
                uni_d1, "BTCUSD", vol_d1, 0.10, 20 * uni_d1.bars_per_day
            ),
            1,
        ),
    ]
    for bname, bw, reb in bms:
        _, net_r, to = acd.simulate_portfolio_ext(uni_d1, bw, cost_mult=1.0, rebal_every_n_bars=reb)
        warm = 65 * uni_d1.bars_per_day
        net_w = net_r.iloc[warm:]
        to_w = to.iloc[warm:]
        ho = net_w.index >= ecs.VALID_END
        m_ho = acd.calc_metrics_ext(net_w[ho], to_w[ho], uni_d1.ann_factor, uni_d1.bars_per_day)
        print(
            f"{bname:30s} | HO Sh={m_ho['sharpe']:+.2f} "
            f"CAGR={m_ho['cagr']*100:+.2f}% MaxDD={m_ho['maxdd']*100:.2f}%"
        )

    # JPY concentration check on D1 LO_Top2_VolTgt10
    warm_d1 = 65 * uni_d1.bars_per_day
    w_exec = w_d1_lo.shift(1).iloc[warm_d1:]
    for sp, m in [
        ("IS", w_exec.index < ecs.IS_END),
        ("VALID", (w_exec.index >= ecs.IS_END) & (w_exec.index < ecs.VALID_END)),
        ("HOLDOUT", w_exec.index >= ecs.VALID_END),
    ]:
        jpy_wt = float((w_exec.loc[m, "USDJPY"] + w_exec.loc[m, "GBPJPY"]).mean()) * 100.0
        print(f"D1 LO_Top2 USDJPY+GBPJPY avg weight [{sp}]: {jpy_wt:.1f}%")

    # 120-cell H4 parameter plateau (Unconstrained LO_VolTgt10, vol-adj log-ret mom)
    print("\n--- 120-Cell H4 Parameter Plateau (Unconstrained LO_VolTgt10) ---")
    ho_sharpes = []
    bpd_h4 = uni_h4.bars_per_day
    warm_h4 = 65 * bpd_h4
    log_ret_h4 = np.log1p(uni_h4.ret)
    vol_20d_h4 = log_ret_h4.rolling(20 * bpd_h4).std(ddof=1).clip(lower=1e-8)
    for lb_d in [10, 15, 20, 30, 45, 60]:
        n_lb = lb_d * bpd_h4
        mom_f = log_ret_h4.rolling(n_lb).sum() / (vol_20d_h4 * np.sqrt(n_lb))
        for k_top in [1, 2, 3, 4]:
            w_cell = ecs.build_long_only_vol_target_weights(
                mom_f,
                uni_h4.ret,
                vol_h4,
                top_k=k_top,
                target_vol=0.10,
                require_pos_mom=False,
                vol_win=20 * bpd_h4,
                ann_factor=uni_h4.ann_factor,
            )
            for reb_h in [4, 12, 24, 48, 72]:
                reb_bars = max(1, reb_h // 4)
                _, net_r, to = acd.simulate_portfolio_ext(
                    uni_h4, w_cell, cost_mult=1.0, rebal_every_n_bars=reb_bars
                )
                net_w = net_r.iloc[warm_h4:]
                to_w = to.iloc[warm_h4:]
                ho_m = net_w.index >= ecs.VALID_END
                m_ho = acd.calc_metrics_ext(
                    net_w[ho_m], to_w[ho_m], uni_h4.ann_factor, uni_h4.bars_per_day
                )
                ho_sharpes.append(m_ho["sharpe"])
    arr = np.asarray(ho_sharpes, dtype=float)
    print(
        f"Cells={len(arr)}, HO Sh>0: {np.mean(arr > 0)*100:.1f}%, "
        f"Beat RP(+0.40): {np.mean(arr > 0.40)*100:.1f}%, "
        f"Median={np.median(arr):+.2f}, IQR=[{np.percentile(arr, 25):+.2f}, "
        f"{np.percentile(arr, 75):+.2f}]"
    )


def audit_v15_multi_strategy() -> None:
    print_header("4. v15 MULTI-STRATEGY PORTFOLIO & BOOTSTRAP REPRODUCTION")
    news_ns = ams.load_usd_high_impact_news_athens()
    daily_df, trades_map = ams.build_all_strategies(
        news_ns, apply_news_filter=False, apply_session_gate=False, cost_mult=1.0
    )

    idx = daily_df.index
    is_m = idx < ams.IS_END
    va_m = (idx >= ams.IS_END) & (idx < ams.VALID_END)
    ho_m = idx >= ams.VALID_END
    print(
        f"Unified D1 Calendar: total={len(idx)}, IS={int(is_m.sum())}, "
        f"VALID={int(va_m.sum())}, HOLDOUT={int(ho_m.sum())}"
    )

    # Check LogReg_L2 threshold
    _, _, thr = ams.run_usa100_h4_logreg(news_ns, apply_news_filter=False, cost_mult=1.0)
    print(f"USA100_H4_LogReg_L2 tuned threshold on VALID: thr={thr:.2f}")

    print("\n--- Individual Strategies (Baseline 1x) ---")
    for sname in daily_df.columns:
        trs = trades_map.get(sname)
        for sp, m in [("IS", is_m), ("VALID", va_m), ("HOLDOUT", ho_m)]:
            dm = ams.calc_daily_metrics(daily_df.loc[m, sname])
            if trs is not None:
                tm_res = ams.calc_trade_metrics(trs, sp)
                print(
                    f"{sname:22s} | {sp:7s} | N={tm_res['n']:3d} PF={tm_res['pf']:.2f} "
                    f"ExpR={tm_res['expr']:+.3f} | DailySh={dm['sharpe']:+.2f} "
                    f"MaxDD={dm['maxdd']*100:.2f}%"
                )
            else:
                print(
                    f"{sname:22s} | {sp:7s} | DailySh={dm['sharpe']:+.2f} "
                    f"CAGR={dm['cagr']*100:+.2f}% MaxDD={dm['maxdd']*100:.2f}%"
                )

    # News + Rollover gate check
    _, trades_gated = ams.build_all_strategies(
        news_ns, apply_news_filter=True, apply_session_gate=True, cost_mult=1.0
    )
    print("\n--- News-Blackout + Rollover Gate (HOLDOUT) ---")
    for sname in ["S3_Donch48_USA100_H1", "S2_Trail2_XAUUSD_H4"]:
        tm_ho = ams.calc_trade_metrics(trades_gated[sname], "HOLDOUT")
        print(
            f"{sname:22s} | HOLDOUT | N={tm_ho['n']:3d} PF={tm_ho['pf']:.2f} "
            f"ExpR={tm_ho['expr']:+.3f}"
        )

    # Correlation Matrix VALID+HOLDOUT
    vh_m = idx >= ams.IS_END
    corr_vh = daily_df.loc[vh_m].corr()
    off_diag = corr_vh.to_numpy()[np.triu_indices(len(corr_vh), k=1)]
    print(
        f"\nVALID+HOLDOUT Off-Diagonal Correlations: "
        f"min={off_diag.min():+.3f}, max={off_diag.max():+.3f}"
    )

    # Combined Portfolios (1x & 3x)
    ports_1x, weights_1x = ams.build_combined_portfolios(daily_df)
    daily_3x, _ = ams.build_all_strategies(
        news_ns, apply_news_filter=False, apply_session_gate=False, cost_mult=3.0
    )
    ports_3x, _ = ams.build_combined_portfolios(daily_3x)

    print("\n--- Combined Portfolios ---")
    for pname in ["EqualWeight", "InvVol_10VT", "ERC_10VT"]:
        for sp, m in [("IS", is_m), ("VALID", va_m), ("HOLDOUT", ho_m)]:
            dm = ams.calc_daily_metrics(ports_1x[pname][m])
            dm3 = ams.calc_daily_metrics(ports_3x[pname][m])
            print(
                f"{pname:12s} | {sp:7s} | 1x Sh={dm['sharpe']:+.2f} "
                f"CAGR={dm['cagr']*100:+.2f}% MaxDD={dm['maxdd']*100:.2f}% "
                f"Calmar={dm['calmar']:+.2f} | 3x Sh={dm3['sharpe']:+.2f}"
            )

    print("\n--- HOLDOUT Causal Weights & Gross Leverage ---")
    for pname in ["InvVol_10VT", "ERC_10VT"]:
        w_ho = weights_1x[pname].loc[ho_m].mean()
        g_lev = float(w_ho.sum())
        w_str = ", ".join(f"{k}={v:.3f}" for k, v in w_ho.items())
        print(f"{pname:12s} | {w_str} | GrossLev={g_lev:.2f}x")

    # 1000-path Stationary Block Bootstrap (L=10d, seed=42) on HOLDOUT
    print("\n--- 1,000-Path Stationary Block Bootstrap (L=10d, seed=42, HOLDOUT) ---")
    for name, ser in [
        ("D1_LO_Top2_VT10", daily_df["D1_LO_Top2_VT10"]),
        ("EqualWeight", ports_1x["EqualWeight"]),
        ("InvVol_10VT", ports_1x["InvVol_10VT"]),
        ("ERC_10VT", ports_1x["ERC_10VT"]),
    ]:
        boot = ams.stationary_block_bootstrap(
            ser[ho_m].to_numpy(dtype=float), n_paths=1000, mean_block_len=10.0, seed=42
        )
        sh_q = np.percentile(boot["sharpe"], [5, 50, 95])
        dd_q = np.percentile(boot["maxdd"], [5, 50]) * 100.0
        print(
            f"{name:16s} | Sh P05/P50/P95={sh_q[0]:+.2f}/{sh_q[1]:+.2f}/{sh_q[2]:+.2f} "
            f"| MaxDD P05/P50={dd_q[0]:.2f}%/{dd_q[1]:.2f}%"
        )


def main() -> None:
    print(f"Reproducibility Audit Run: {dt.datetime.now(dt.UTC).strftime('%Y-%m-%d %H:%M:%S UTC')}")
    audit_dataset_fingerprints()
    audit_v13_tick_microstructure()
    audit_v14_v15_cross_sectional()
    audit_v15_multi_strategy()


if __name__ == "__main__":
    main()
