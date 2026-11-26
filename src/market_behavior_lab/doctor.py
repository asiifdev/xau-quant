"""Environment diagnostics (`mbl doctor`)."""

from __future__ import annotations

import importlib.metadata
import os
import platform
import shutil
import sys
from pathlib import Path
from typing import Any

from market_behavior_lab.config import discover_mt5_common_dir, load_config

CORE_PACKAGES = [
    "numpy",
    "polars",
    "pyarrow",
    "duckdb",
    "pandas",
    "scipy",
    "statsmodels",
    "scikit-learn",
    "pydantic",
    "typer",
    "arch",
    "hmmlearn",
]


def _pkg_version(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def collect_diagnostics(config_path: Path | None = None) -> dict[str, Any]:
    """Gather system, disk, MT5 FILE_COMMON, and package diagnostics."""
    disk = shutil.disk_usage(Path.cwd())
    disk_used_pct = round((disk.used / disk.total) * 100.0, 2)
    disk_free_gb = round(disk.free / (1024**3), 2)

    cfg_status: dict[str, Any] = {"loaded": False, "path": str(config_path or "auto")}
    mt5_export_dir: Path | None = None
    try:
        cfg = load_config(config_path)
        cfg_status["loaded"] = True
        mt5_export_dir = cfg.paths.mt5_export_dir
    except Exception as exc:
        cfg_status["error"] = str(exc)

    discovered_common = discover_mt5_common_dir()
    packages = {pkg: _pkg_version(pkg) for pkg in CORE_PACKAGES}
    official_mt5_pkg = _pkg_version("MetaTrader5")

    return {
        "os": platform.system(),
        "os_release": platform.release(),
        "machine": platform.machine(),
        "python_version": sys.version.split()[0],
        "cwd": str(Path.cwd()),
        "disk_free_gb": disk_free_gb,
        "disk_used_percent": disk_used_pct,
        "config": cfg_status,
        "mt5_common_discovered": str(discovered_common) if discovered_common else None,
        "mt5_export_dir": {
            "path": str(mt5_export_dir) if mt5_export_dir else None,
            "exists": bool(mt5_export_dir and mt5_export_dir.exists()),
            "readable": bool(mt5_export_dir and os.access(mt5_export_dir, os.R_OK)),
        },
        "official_metatrader5_pypi_installed": official_mt5_pkg is not None,
        "packages": packages,
    }
