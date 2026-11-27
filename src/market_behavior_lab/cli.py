"""Typer CLI for market-behavior-lab (`mbl`)."""

from __future__ import annotations

import json
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from market_behavior_lab.adaptive_signals import (
    AdaptiveHybridConfig,
    AdaptiveHybridSignalEngine,
)
from market_behavior_lab.config import load_config
from market_behavior_lab.demo_executor import (
    DemoExecConfig,
    emit_mt5_targets_file,
    emit_port_std_targets_file,
    run_demo_rebalance,
)
from market_behavior_lab.doctor import collect_diagnostics
from market_behavior_lab.ingestion import ingest_all_batches
from market_behavior_lab.mt5_bridge import sync_m1_csvs
from market_behavior_lab.paper_monitor import build_monitoring_report
from market_behavior_lab.port_std_signals import PortStdConfig, generate_port_std_signals
from market_behavior_lab.signals import UNIVERSE_11, SignalEngineConfig, generate_paper_signals

app = typer.Typer(help="market-behavior-lab CLI: MT5 tick ingestion & behavioral research.")
console = Console()


def _get_symbol_aliases() -> dict[str, str] | None:
    """Return configured MT5 MCP symbol aliases, or None if no config file is present."""
    try:
        return load_config().mt5_mcp.symbol_aliases
    except FileNotFoundError:
        return None


@app.command()
def doctor(
    config: Path | None = typer.Option(None, "--config", "-c", help="Path to YAML config."),
    as_json: bool = typer.Option(False, "--json", help="Output diagnostics as JSON."),
) -> None:
    """Inspect local environment, MT5 FILE_COMMON path, disk space, and packages."""
    diag = collect_diagnostics(config)
    if as_json:
        typer.echo(json.dumps(diag, indent=2))
        return

    table = Table(title="market-behavior-lab doctor")
    table.add_column("Check", style="cyan")
    table.add_column("Value", style="white")
    table.add_row("OS / Arch", f"{diag['os']} ({diag['machine']})")
    table.add_row("Python", diag["python_version"])
    table.add_row("Disk Free", f"{diag['disk_free_gb']} GB ({diag['disk_used_percent']}% used)")
    table.add_row("Config Loaded", str(diag["config"]["loaded"]))
    table.add_row("MT5 FILE_COMMON (discovered)", str(diag["mt5_common_discovered"]))
    table.add_row(
        "MT5 Export Dir",
        f"{diag['mt5_export_dir']['path']} (exists={diag['mt5_export_dir']['exists']})",
    )
    table.add_row(
        "Windows MetaTrader5 PyPI",
        "ABSENT (expected on macOS ARM64)"
        if not diag["official_metatrader5_pypi_installed"]
        else "INSTALLED (unexpected)",
    )
    console.print(table)


@app.command()
def ingest(
    config: Path | None = typer.Option(None, "--config", "-c", help="Path to YAML config."),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Validate batches without writing Parquet."
    ),
) -> None:
    """Discover, validate, archive, and ingest completed MT5 tick batches to Parquet."""
    cfg = load_config(config)
    summary = ingest_all_batches(cfg, dry_run=dry_run)
    console.print_json(data=summary)


@app.command()
def signal(
    strategy: str = typer.Option(
        "d1_top2",
        "--strategy",
        "-s",
        help="Signal strategy: 'adaptive_hybrid_v2', 'd1_top2', 'port_std_only', or 'port_std_v2'.",
    ),
    data_dir: Path = typer.Option(
        Path("data"), "--data-dir", help="Directory containing *_M1.csv and *_spec.csv."
    ),
    calendar: Path | None = typer.Option(
        None, "--calendar", help="Path to calendar.csv (defaults to <data-dir>/calendar.csv)."
    ),
    output: Path = typer.Option(
        Path("data/paper_ledger.jsonl"),
        "--output",
        "-o",
        help="JSONL paper-ledger output path.",
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Compute signal without writing to paper_ledger.jsonl."
    ),
    as_json: bool = typer.Option(False, "--json", help="Output signal summary as JSON."),
    max_fx_weight: float | None = typer.Option(
        None, "--max-fx-weight", help="Optional gross weight cap for FX symbols (d1_top2 only)."
    ),
    max_spread_mult: float = typer.Option(
        1.2, "--max-spread-mult", help="SpreadGate multiplier vs rolling median spread."
    ),
    news_window_minutes: int = typer.Option(
        15, "--news-window-minutes", help="NewsBlackoutGate +/- window in minutes."
    ),
    max_bar_age_hours: float = typer.Option(
        72.0, "--max-bar-age-hours", help="Max bar age in hours before stale-data rejection."
    ),
    max_symbol_weight: float = typer.Option(
        0.60, "--max-symbol-weight", help="Cross-sleeve single-symbol weight cap (adaptive_hybrid)."
    ),
    disable_h1_s3: bool = typer.Option(
        False, "--disable-h1-s3", help="Disable H1 S3_Donch48_USA100_H1 sleeve (adaptive_hybrid)."
    ),
    sync_mt5: bool = typer.Option(
        False, "--sync-mt5", help="Sync latest M1 bars from live MT5 MCP before generating signals."
    ),
) -> None:
    """Run causal paper signal & risk engine (never submits live orders)."""
    if sync_mt5:
        sync_m1_csvs(data_dir=data_dir, symbol_aliases=_get_symbol_aliases())
    strategy_norm = strategy.strip().lower()
    if strategy_norm in {"adaptive_hybrid_v2", "adaptive_hybrid"}:
        if strategy_norm == "adaptive_hybrid" and not as_json:
            console.print(
                "[yellow]Note: 'adaptive_hybrid' is an alias for 'adaptive_hybrid_v2'.[/yellow]"
            )
        ah_cfg = AdaptiveHybridConfig(
            max_symbol_weight=max_symbol_weight,
            enable_h1_s3=not disable_h1_s3,
            max_spread_mult=max_spread_mult,
            news_window_minutes=news_window_minutes,
            max_bar_age_hours=max_bar_age_hours,
        )
        record = AdaptiveHybridSignalEngine(ah_cfg).generate(
            data_dir=data_dir,
            calendar_path=calendar,
            ledger_path=output,
            write_ledger=not dry_run,
        )
    elif strategy_norm == "d1_top2":
        cfg = SignalEngineConfig(
            max_fx_weight=max_fx_weight,
            max_spread_mult=max_spread_mult,
            news_window_minutes=news_window_minutes,
        )
        record = generate_paper_signals(
            data_dir=data_dir,
            calendar_path=calendar,
            config=cfg,
            ledger_path=output,
            write_ledger=not dry_run,
        )
    elif strategy_norm in {"port_std_only", "port_std", "port_std_v2"}:
        ps_strategy = "port_std_v2" if strategy_norm == "port_std_v2" else "port_std_only"
        record = generate_port_std_signals(
            data_dir=data_dir,
            cfg=PortStdConfig(),
            ledger_path=output,
            write_ledger=not dry_run,
            strategy=ps_strategy,
        )
        if as_json:
            typer.echo(json.dumps(record, indent=2))
            return
        ps_table = Table(title=f"mbl signal — {record['strategy']} (Paper Only)")
        ps_table.add_column("Sleeve", style="cyan")
        ps_table.add_column("Symbol")
        ps_table.add_column("TF")
        ps_table.add_column("Entry")
        ps_table.add_column("Dir", justify="right")
        ps_table.add_column("Active")
        ps_table.add_column("Reason")
        for slv in record["sleeves"]:
            ps_table.add_row(
                str(slv["sleeve"]),
                str(slv["symbol"]),
                str(slv["tf"]),
                str(slv.get("entry_type", "MARKET")),
                f"{int(slv['direction']):+d}",
                str(slv["active"]),
                str(slv["reason"]),
            )
        console.print(ps_table)
        return
    else:
        raise typer.BadParameter(
            f"Unknown strategy '{strategy}'. "
            "Expected 'adaptive_hybrid_v2', 'd1_top2', 'port_std_only', or 'port_std_v2'."
        )

    if as_json:
        typer.echo(json.dumps(record, indent=2))
        return

    meta_table = Table(title=f"mbl signal — {record['strategy']} (Paper Only)")
    meta_table.add_column("Field", style="cyan")
    meta_table.add_column("Value", style="white")
    meta_table.add_row("Strategy", str(record["strategy"]))
    if "git_sha" in record:
        meta_table.add_row("Git SHA", str(record["git_sha"]))
    if "git_dirty" in record:
        meta_table.add_row("Git Dirty", str(record["git_dirty"]))
    meta_table.add_row("Execution Mode", f"{record['execution_mode']} (live=False)")
    meta_table.add_row("Bar Date", str(record["bar_date"]))
    meta_table.add_row("As Of (Athens)", str(record["as_of_athens"]))
    meta_table.add_row("As Of (UTC)", str(record["as_of_utc"]))
    meta_table.add_row("Gross Leverage", f"{record['gross_leverage']:.4f}")
    if "intended_sleeve_weights" in record:
        int_str = ", ".join(f"{k}={v:.4f}" for k, v in record["intended_sleeve_weights"].items())
        meta_table.add_row("Intended Sleeves", int_str)
    elif "sleeve_weights" in record:
        sw_str = ", ".join(f"{k}={v:.4f}" for k, v in record["sleeve_weights"].items())
        meta_table.add_row("Sleeve Weights", sw_str)
    if "actual_deployed_sleeve_exposure" in record:
        dep_str = ", ".join(
            f"{k}={v:.4f}" for k, v in record["actual_deployed_sleeve_exposure"].items()
        )
        meta_table.add_row("Deployed Sleeves", dep_str)
    if "idle_capital" in record:
        meta_table.add_row("Idle Capital", f"{record['idle_capital']:.4f}")
    meta_table.add_row("News Blocked", str(record["news_blocked"]))
    meta_table.add_row(
        "Spread Blocked",
        ", ".join(record["spread_blocked_symbols"]) or "None",
    )
    if "stale_symbols" in record:
        meta_table.add_row("Stale Symbols", ", ".join(record["stale_symbols"]) or "None")
    if "rejected_signals" in record:
        meta_table.add_row("Rejected Signals", str(len(record["rejected_signals"])))
    meta_table.add_row(
        "Selected Symbols",
        ", ".join(record["selected_symbols"]) or "FLAT",
    )
    meta_table.add_row(
        "Paper Ledger",
        f"DRY-RUN (not written: {output})" if dry_run else f"Appended to {output}",
    )
    console.print(meta_table)

    weights_map = record.get("target_weights") or record["weights"]
    w_table = Table(title="Target Weights & Diagnostics")
    w_table.add_column("Symbol", style="cyan")
    w_table.add_column("Weight", justify="right")
    w_table.add_column("Score", justify="right")
    w_table.add_column("Mom20d", justify="right")
    w_table.add_column("AnnVol", justify="right")
    w_table.add_column("Spread", justify="right")
    w_table.add_column("MedSpread", justify="right")
    for sym in record["universe"]:
        w = weights_map[sym]
        sc = record["scores"].get(sym)
        mm = record["momentum_20d"].get(sym)
        vl = record["annualized_vols"].get(sym)
        sp = record["current_spreads"].get(sym)
        ms = record["rolling_median_spreads"].get(sym)
        w_table.add_row(
            sym,
            f"{w:.4f}",
            f"{sc:.4f}" if sc is not None else "n/a",
            f"{mm:.4f}" if mm is not None else "n/a",
            f"{vl:.4f}" if vl is not None else "n/a",
            f"{sp:.5f}" if sp is not None else "n/a",
            f"{ms:.5f}" if ms is not None else "n/a",
        )
    console.print(w_table)


@app.command()
def monitor(
    ledger: Path = typer.Option(
        Path("data/paper_ledger.jsonl"),
        "--ledger",
        "-l",
        help="Path to JSONL paper ledger.",
    ),
    data_dir: Path = typer.Option(
        Path("data"), "--data-dir", help="Directory containing *_M1.csv and *_spec.csv."
    ),
    strategy: str | None = typer.Option(
        None,
        "--strategy",
        "-s",
        help="Optional strategy filter (e.g. adaptive_hybrid_v2).",
    ),
    max_bar_age_hours: float = typer.Option(
        72.0, "--max-bar-age-hours", help="Max bar age in hours before stale flag."
    ),
    slippage_spread_frac: float = typer.Option(
        0.15,
        "--slippage-spread-frac",
        help="Simulated slippage as fraction of spread (default 0.15).",
    ),
    slippage_bps: float | None = typer.Option(
        None, "--slippage-bps", help="Optional fixed slippage override in basis points."
    ),
    as_json: bool = typer.Option(False, "--json", help="Output monitoring report as JSON."),
    sync_mt5: bool = typer.Option(
        False, "--sync-mt5", help="Sync latest M1 bars from live MT5 MCP before monitoring."
    ),
) -> None:
    """Track 3 forward paper validation & monitoring report from JSONL ledger + quotes."""
    if sync_mt5:
        sync_m1_csvs(data_dir=data_dir, symbol_aliases=_get_symbol_aliases())
    report = build_monitoring_report(
        ledger_path=ledger,
        data_dir=data_dir,
        strategy=strategy,
        max_bar_age_hours=max_bar_age_hours,
        slippage_spread_frac=slippage_spread_frac,
        slippage_bps=slippage_bps,
    )
    if as_json:
        typer.echo(json.dumps(report, indent=2))
        return

    pnl = report["pnl_and_risk"]
    dq = report["rejections_and_data_quality"]
    evo = report["expected_vs_observed"]

    summary = Table(title="mbl monitor — Track 3 Paper Validation")
    summary.add_column("Metric", style="cyan")
    summary.add_column("Value", style="white")
    summary.add_row("Strategy", str(report["strategy"]))
    summary.add_row("Records", str(report["n_records"]))
    summary.add_row("Latest Bar Date", str(report["latest_bar_date"]))
    summary.add_row("Latest Market Date", str(report["latest_market_date"]))
    summary.add_row("Schema Consistent (Exp vs Obs)", str(evo["schema_consistent"]))
    summary.add_row("Cumulative PnL", f"{pnl['cumulative_pnl']:.4%}")
    summary.add_row("Latest Daily PnL", f"{pnl['latest_daily_pnl']:.4%}")
    summary.add_row(
        "Current / Max Drawdown", f"{pnl['current_drawdown']:.4%} / {pnl['max_drawdown']:.4%}"
    )
    summary.add_row(
        "Gross / Net Exposure", f"{pnl['gross_exposure']:.4f} / {pnl['net_exposure']:.4f}"
    )
    summary.add_row("Rejected Signals", str(dq["total_rejected_signals"]))
    summary.add_row(
        "Stale / Missing Count", f"{dq['stale_data_count']} / {dq['missing_data_count']}"
    )
    console.print(summary)

    sleeves = report["sleeve_attribution"]["sleeves"]
    if sleeves:
        sl_table = Table(title="Sleeve Attribution")
        sl_table.add_column("Sleeve", style="cyan")
        sl_table.add_column("Intended Weight", justify="right")
        sl_table.add_column("Deployed Exposure", justify="right")
        sl_table.add_column("Attributed PnL", justify="right")
        for sl_name, vals in sleeves.items():
            sl_table.add_row(
                sl_name,
                f"{vals['latest_weight']:.4f}",
                f"{vals.get('latest_deployed_exposure', vals['latest_weight']):.4f}",
                f"{vals['attributed_pnl']:.4%}",
            )
        console.print(sl_table)

    breakdown = dq.get("rejected_breakdown") or {}
    if dq["total_rejected_signals"] > 0 and breakdown:
        rb_table = Table(title="Rejected Signals Breakdown")
        rb_table.add_column("Dimension", style="cyan")
        rb_table.add_column("Counts", style="white")
        for dim in ("by_reason", "by_symbol", "by_sleeve", "by_date"):
            counts = breakdown.get(dim) or {}
            rb_table.add_row(
                dim,
                ", ".join(f"{k}={v}" for k, v in counts.items()) or "None",
            )
        console.print(rb_table)

    exec_rows = report["execution_summary"]
    if exec_rows:
        ex_table = Table(title="Simulated Execution Summary")
        ex_table.add_column("Symbol", style="cyan")
        ex_table.add_column("Target Weight", justify="right")
        ex_table.add_column("Target Price", justify="right")
        ex_table.add_column("Sim Exec Price", justify="right")
        ex_table.add_column("Spread", justify="right")
        ex_table.add_column("Slippage Est", justify="right")
        for row in exec_rows:
            ex_table.add_row(
                row["symbol"],
                f"{row['target_weight']:.4f}",
                f"{row['target_price']:.5f}" if row["target_price"] is not None else "n/a",
                f"{row['simulated_exec_price']:.5f}"
                if row["simulated_exec_price"] is not None
                else "n/a",
                f"{row['spread']:.5f}" if row["spread"] is not None else "n/a",
                f"{row['slippage_est']:.5f}",
            )
        console.print(ex_table)


@app.command()
def sync(
    symbols: str = typer.Option(
        ",".join(UNIVERSE_11),
        "--symbols",
        help="Comma-separated symbols to sync from live MT5 MCP.",
    ),
    data_dir: Path = typer.Option(
        Path("data"), "--data-dir", help="Directory containing *_M1.csv."
    ),
    lookback_days: int = typer.Option(
        3, "--lookback-days", help="Fallback lookback days if CSV does not exist yet."
    ),
    as_json: bool = typer.Option(False, "--json", help="Output sync summary as JSON."),
) -> None:
    """Sync latest M1 bars directly from live MT5 HTTP MCP into data/*_M1.csv."""
    sym_list = [s.strip() for s in symbols.split(",") if s.strip()]
    summary = sync_m1_csvs(
        symbols=sym_list,
        data_dir=data_dir,
        lookback_days=lookback_days,
        symbol_aliases=_get_symbol_aliases(),
    )
    if as_json:
        typer.echo(json.dumps(summary, indent=2))
        return

    table = Table(title=f"mbl sync — MT5 Live Bridge (Server: {summary['server_time']})")
    table.add_column("Symbol", style="cyan")
    table.add_column("OK")
    table.add_column("Added Rows", justify="right")
    table.add_column("Last Time (Server)")
    for sym, info in summary["symbols"].items():
        status = "YES" if info["ok"] else f"ERR: {info.get('error', '')}"
        table.add_row(
            sym,
            status,
            str(info["added_rows"]),
            str(info.get("last_time", "-")),
        )
    console.print(table)


@app.command(name="demo-exec")
def demo_exec(
    data_dir: Path = typer.Option(
        Path("data"), "--data-dir", help="Directory containing *_M1.csv and *_spec.csv."
    ),
    calendar: Path | None = typer.Option(
        None, "--calendar", help="Path to calendar.csv."
    ),
    ledger: Path = typer.Option(
        Path("data/demo_exec_ledger.jsonl"),
        "--ledger",
        help="JSONL demo execution ledger output path.",
    ),
    capital_usd: float = typer.Option(
        10_000.0, "--capital-usd", help="Notional USD capital basis for lot sizing."
    ),
    execute: bool = typer.Option(
        False, "--execute", help="Actually submit orders to MT5 DEMO account (default: dry-run)."
    ),
    sync_mt5: bool = typer.Option(
        False, "--sync-mt5", help="Sync latest M1 bars from live MT5 MCP first."
    ),
    emit_mt5_file: bool = typer.Option(
        False,
        "--emit-mt5-file",
        help="Write target lots CSV to FILE_COMMON/market_behavior_lab/.",
    ),
    strategy: str = typer.Option(
        "adaptive_hybrid_v2",
        "--strategy",
        "-s",
        help=(
            "Strategy for --emit-mt5-file: "
            "'adaptive_hybrid_v2', 'port_std_only', or 'port_std_v2'."
        ),
    ),
    as_json: bool = typer.Option(False, "--json", help="Output execution summary as JSON."),
) -> None:
    """DEMO-ONLY rebalance executor for adaptive_hybrid_v2 (aborts on non-demo accounts)."""
    aliases = _get_symbol_aliases()
    if sync_mt5:
        sync_m1_csvs(data_dir=data_dir, symbol_aliases=aliases)
    if emit_mt5_file:
        strat_norm = strategy.strip().lower()
        if strat_norm in {"port_std_only", "port_std", "port_std_v2"}:
            ps_strategy = "port_std_v2" if strat_norm == "port_std_v2" else "port_std_only"
            emitted = emit_port_std_targets_file(
                data_dir=data_dir,
                exec_cfg=DemoExecConfig(capital_usd=capital_usd),
                symbol_aliases=aliases,
                strategy=ps_strategy,
            )
        else:
            emitted = emit_mt5_targets_file(
                data_dir=data_dir,
                calendar_path=calendar,
                exec_cfg=DemoExecConfig(capital_usd=capital_usd),
                symbol_aliases=aliases,
            )
        if as_json:
            typer.echo(json.dumps(emitted, indent=2))
            return
        console.print(
            f"[green]Emitted MT5 EA targets[/green] -> {emitted['targets_path']} "
            f"(active={len(emitted['active_targets'])})"
        )
        return
    res = run_demo_rebalance(
        data_dir=data_dir,
        calendar_path=calendar,
        ledger_path=ledger,
        exec_cfg=DemoExecConfig(capital_usd=capital_usd),
        execute=execute,
        symbol_aliases=aliases,
    )
    if as_json:
        typer.echo(json.dumps(res, indent=2))
        return

    table = Table(
        title=f"mbl demo-exec — {res['strategy']} ({'LIVE DEMO' if execute else 'DRY-RUN'})"
    )
    table.add_column("Field", style="cyan")
    table.add_column("Value", style="white")
    table.add_row(
        "Account", f"{res['account_login']} @ {res['account_server']} ({res['account_type']})"
    )
    table.add_row("Bar Date", str(res["bar_date"]))
    table.add_row(
        "Gross Leverage / Idle", f"{res['gross_leverage']:.4f} / {res['idle_capital']:.4f}"
    )
    table.add_row("Ignored Other-EA Pos", str(res["ignored_non_mbl_positions"]))
    table.add_row("Planned/Exec Actions", str(len(res["actions"])))
    console.print(table)

    if res["actions"]:
        act_t = Table(title="Demo Rebalance Actions")
        act_t.add_column("Symbol", style="cyan")
        act_t.add_column("Action")
        act_t.add_column("Target Wt", justify="right")
        act_t.add_column("Cur Lots", justify="right")
        act_t.add_column("Target Lots", justify="right")
        act_t.add_column("Delta", justify="right")
        act_t.add_column("Executed")
        for a in res["actions"]:
            act_t.add_row(
                str(a.get("symbol", "-")),
                str(a.get("action", "-")),
                f"{a.get('target_weight', 0.0):.4f}",
                f"{a.get('current_lots', 0.0):.2f}",
                f"{a.get('target_lots', 0.0):.2f}",
                f"{a.get('delta_lots', 0.0):+.2f}",
                str(a.get("executed", False)),
            )
        console.print(act_t)
