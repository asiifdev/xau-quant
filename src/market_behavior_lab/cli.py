"""Typer CLI for market-behavior-lab (`mbl`)."""

from __future__ import annotations

import json
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from market_behavior_lab.config import load_config
from market_behavior_lab.doctor import collect_diagnostics
from market_behavior_lab.ingestion import ingest_all_batches
from market_behavior_lab.signals import SignalEngineConfig, generate_paper_signals

app = typer.Typer(help="market-behavior-lab CLI: MT5 tick ingestion & behavioral research.")
console = Console()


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
        None, "--max-fx-weight", help="Optional gross weight cap for FX symbols."
    ),
    max_spread_mult: float = typer.Option(
        1.2, "--max-spread-mult", help="SpreadGate multiplier vs rolling median spread."
    ),
    news_window_minutes: int = typer.Option(
        15, "--news-window-minutes", help="NewsBlackoutGate +/- window in minutes."
    ),
) -> None:
    """Run causal D1 LO_Top2_VolTgt10 paper signal & risk engine (no live orders)."""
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
    if as_json:
        typer.echo(json.dumps(record, indent=2))
        return

    meta_table = Table(title="mbl signal — D1 LO_Top2_VolTgt10 (Paper Only)")
    meta_table.add_column("Field", style="cyan")
    meta_table.add_column("Value", style="white")
    meta_table.add_row("Execution Mode", f"{record['execution_mode']} (live=False)")
    meta_table.add_row("Bar Date", str(record["bar_date"]))
    meta_table.add_row("As Of (Athens)", str(record["as_of_athens"]))
    meta_table.add_row("As Of (UTC)", str(record["as_of_utc"]))
    meta_table.add_row("Gross Leverage", f"{record['gross_leverage']:.4f}")
    meta_table.add_row("News Blocked", str(record["news_blocked"]))
    meta_table.add_row(
        "Spread Blocked",
        ", ".join(record["spread_blocked_symbols"]) or "None",
    )
    meta_table.add_row(
        "Selected Symbols",
        ", ".join(record["selected_symbols"]) or "FLAT",
    )
    meta_table.add_row(
        "Paper Ledger",
        f"DRY-RUN (not written: {output})" if dry_run else f"Appended to {output}",
    )
    console.print(meta_table)

    w_table = Table(title="Target Weights & Diagnostics")
    w_table.add_column("Symbol", style="cyan")
    w_table.add_column("Weight", justify="right")
    w_table.add_column("Score", justify="right")
    w_table.add_column("Mom20d", justify="right")
    w_table.add_column("AnnVol", justify="right")
    w_table.add_column("Spread", justify="right")
    w_table.add_column("MedSpread", justify="right")
    for sym in record["universe"]:
        w = record["weights"][sym]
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
