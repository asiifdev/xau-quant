#!/usr/bin/env python3
"""
EXP-005c: Deep Audit of BTCUSD(t-1) -> USA100 / USA500 (H1 & M5 Execution Realism)
Checks:
  1. Year-by-year consistency (2022..2026)
  2. Hour-of-day breakdown (server time)
  3. Signal magnitude dose-response (|BTC ret| threshold)
  4. M5 sub-bar execution timing: does drift happen in first 5m, 15m, or across 60m?
     (Tests entry at t+0m vs t+5m vs t+15m to rule out :00 timestamp/sync artifacts)
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
REPORT_PATH = ROOT / "reports" / "exp005c_leadlag_audit.md"
SLIP_FRAC = 0.15


def load_m1(sym: str) -> tuple[pd.DataFrame, float]:
    spec = pd.read_csv(DATA_DIR / f"{sym}_spec.csv").set_index("key")["value"]
    pt = float(spec["point"])
    df = pd.read_csv(
        DATA_DIR / f"{sym}_M1.csv",
        usecols=["time", "open", "high", "low", "close", "spread"],
    )
    df["time"] = pd.to_datetime(df["time"], unit="s")
    df = df.drop_duplicates("time").set_index("time").sort_index()
    recent = df[df.index >= df.index.max() - pd.Timedelta(days=730)]
    cost = float(recent.loc[recent["spread"] > 0, "spread"].median() * pt * (1.0 + SLIP_FRAC))
    return df, cost


def main() -> None:
    btc_m1, _ = load_m1("BTCUSD")
    btc_h1 = (
        btc_m1.resample("1h")
        .agg({"open": "first", "close": "last"})
        .dropna()
    )
    btc_h1["ret"] = np.log(btc_h1["close"] / btc_h1["close"].shift(1))

    lines = [
        "# EXP-005c: Deep Audit of BTCUSD(t-1) -> USA100 / USA500 (H1)",
        "",
        "Menguji stabilitas tahunan, jam sesi, *dose-response*, dan realisme eksekusi sub-bar M5 (`t+0m`, `t+5m`, `t+15m`).",
        "",
    ]

    for sym in ["USA100", "USA500"]:
        m1, cost = load_m1(sym)
        h1 = (
            m1.resample("1h")
            .agg({"open": "first", "high": "max", "low": "min", "close": "last"})
            .dropna()
        )
        pc = h1["close"].shift(1)
        tr = pd.concat(
            [h1["high"] - h1["low"], (h1["high"] - pc).abs(), (h1["low"] - pc).abs()],
            axis=1,
        ).max(axis=1)
        h1["atr14"] = tr.rolling(14).mean()
        h1["dt_hr"] = h1.index.to_series().diff().dt.total_seconds() / 3600.0
        h1["btc_lag1"] = btc_h1["ret"].reindex(h1.index - pd.Timedelta(hours=1)).to_numpy()

        # Sub-bar prices at +5m and +15m inside each H1 bar
        m5 = m1["open"].resample("5min").first()
        h1["open_p5m"] = m5.reindex(h1.index + pd.Timedelta(minutes=5)).to_numpy()
        h1["open_p15m"] = m5.reindex(h1.index + pd.Timedelta(minutes=15)).to_numpy()

        cont = h1[(h1["dt_hr"] == 1.0) & h1["btc_lag1"].notna() & (h1["atr14"] > 0)].copy()
        cont["year"] = cont.index.year
        cont["hour"] = cont.index.hour
        sig_df = cont[cont["btc_lag1"].abs() > 0.005].copy()
        sig_df["dir"] = np.sign(sig_df["btc_lag1"])
        sig_df["pnl_r_0m"] = (
            sig_df["dir"] * (sig_df["close"] - sig_df["open"]) / sig_df["atr14"]
            - cost / sig_df["atr14"]
        )

        lines.append(f"## {sym} (Continuous H1, |BTC_lag1| > 0.5%, Cost={cost:.2f})")
        lines.append("")
        lines.append("### 1. Stabilitas Tahunan (Entry t+0m, Exit t+60m)")
        lines.append("| Year | N | Net expR | t-stat | WR |")
        lines.append("|---|---:|---:|---:|---:|")
        for yr, grp in sig_df.groupby("year"):
            arr = grp["pnl_r_0m"].to_numpy()
            if len(arr) < 10:
                continue
            m = float(arr.mean())
            t = float(m / (arr.std(ddof=1) / np.sqrt(len(arr))))
            wr = float((arr > 0).mean() * 100.0)
            lines.append(f"| {yr} | {len(arr)} | {m:+.3f} | {t:+.2f} | {wr:.1f}% |")
        lines.append("")

        lines.append("### 2. Realisme Eksekusi Sub-Bar (OOS >= 2024-07-01)")
        oos = sig_df[sig_df.index >= "2024-07-01"]
        lines.append("| Entry Delay | N OOS | Net expR OOS | t-stat | WR |")
        lines.append("|---|---:|---:|---:|---:|")
        for label, col in [("t + 0m (H1 open)", "open"), ("t + 5m", "open_p5m"), ("t + 15m", "open_p15m")]:
            sub = oos[oos[col].notna()]
            pnl = (
                sub["dir"] * (sub["close"] - sub[col]) / sub["atr14"]
                - cost / sub["atr14"]
            ).to_numpy()
            m = float(pnl.mean())
            t = float(m / (pnl.std(ddof=1) / np.sqrt(len(pnl))))
            wr = float((pnl > 0).mean() * 100.0)
            lines.append(f"| {label} | {len(pnl)} | {m:+.3f} | {t:+.2f} | {wr:.1f}% |")
        lines.append("")

        lines.append("### 3. Dose-Response |BTC_lag1| (OOS >= 2024-07-01, Entry t+5m)")
        lines.append("| Threshold | N OOS | Net expR (t+5m) | t-stat |")
        lines.append("|---|---:|---:|---:|")
        cont_oos = cont[(cont.index >= "2024-07-01") & cont["open_p5m"].notna()]
        for thr in [0.0025, 0.005, 0.010, 0.015]:
            sub = cont_oos[cont_oos["btc_lag1"].abs() > thr]
            if len(sub) < 20:
                continue
            pnl = (
                np.sign(sub["btc_lag1"]) * (sub["close"] - sub["open_p5m"]) / sub["atr14"]
                - cost / sub["atr14"]
            ).to_numpy()
            m = float(pnl.mean())
            t = float(m / (pnl.std(ddof=1) / np.sqrt(len(pnl))))
            lines.append(f"| > {thr:.2%} | {len(pnl)} | {m:+.3f} | {t:+.2f} |")
        lines.append("")

        lines.append("### 4. Top 5 Jam Terbaik & Terburuk (OOS, Entry t+5m, |BTC| > 0.5%)")
        lines.append("| Server Hour | N OOS | Net expR (t+5m) | t-stat |")
        lines.append("|---|---:|---:|---:|")
        hr_rows = []
        for hr, grp in oos[oos["open_p5m"].notna()].groupby("hour"):
            if len(grp) < 30:
                continue
            pnl = (
                grp["dir"] * (grp["close"] - grp["open_p5m"]) / grp["atr14"]
                - cost / grp["atr14"]
            ).to_numpy()
            m = float(pnl.mean())
            t = float(m / (pnl.std(ddof=1) / np.sqrt(len(pnl))))
            hr_rows.append((hr, len(pnl), m, t))
        hr_rows.sort(key=lambda x: x[2], reverse=True)
        for hr, n_hr, m, t in hr_rows[:5] + hr_rows[-3:]:
            lines.append(f"| {hr:02d}:00 | {n_hr} | {m:+.3f} | {t:+.2f} |")
        lines.append("")

    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")
    print(f"Saved {REPORT_PATH}")


if __name__ == "__main__":
    main()
