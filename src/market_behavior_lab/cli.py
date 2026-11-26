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
