"""The stan watch path for Thermo .raw, as a new lab runs it (Modes A and B).

UC Davis uses the Hive dispatcher, which calls the same functions with other
arguments, so these three defects went unseen until a from-scratch install was
tried on 2026-12-15.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import polars as pl
import pytest

from stan.metrics.extractor import extract_dia_metrics
from stan.watcher import detector
from stan.watcher.detector import AcquisitionMode, detect_thermo_mode


@pytest.mark.parametrize("as_type", [str, Path])
def test_thermo_dia_metrics_accept_str_and_path(tmp_path, as_type):
    """The watcher passes str; with_name() on it dropped every Thermo DIA run."""
    n = 40
    pl.DataFrame({
        "Run": ["HeLa"] * n,
        "Precursor.Id": [f"PEPTIDEK{i}2" for i in range(n)],
        "Stripped.Sequence": [f"PEPTIDEK{i}" for i in range(n)],
        "Protein.Group": [f"P{i}" for i in range(n)],
        "Q.Value": [0.001] * n,
        "Precursor.Charge": [2] * n,
        "RT": [10.0 + i for i in range(n)],
        "RT.Start": [9.9 + i for i in range(n)],
        "RT.Stop": [10.1 + i for i in range(n)],
    }).write_parquet(tmp_path / "report.parquet")
    (tmp_path / "report.stats.tsv").write_text("File.Name\tFWHM.Scans\nHeLa.raw\t4.0\n")
    raw = tmp_path / "HeLa.raw"
    raw.write_bytes(b"x")
    m = extract_dia_metrics(
        as_type(tmp_path / "report.parquet"), raw_path=as_type(raw), vendor="thermo")
    assert m["n_precursors"] == n
    assert m["median_points_across_peak"] == pytest.approx(8.0)


@pytest.fixture
def trfp(monkeypatch):
    """Stand in for ThermoRawFileParser; like the real one, needs its folder."""
    calls: list[list[str]] = []

    def run(cmd, **kw):
        calls.append(cmd)
        out = Path(next(a for a in cmd if a.startswith("-b="))[3:])
        if not out.parent.is_dir():
            raise subprocess.CalledProcessError(255, cmd)
        out.write_text(json.dumps({"SampleData": [
            {"name": "device acquisition method", "value": r"C:\methods\top20_DDA_30m.meth"}]}))
        return subprocess.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(detector.subprocess, "run", run)
    monkeypatch.setattr("stan.tools.trfp._find_dotnet", lambda: "/opt/dotnet/dotnet")
    return calls


def test_mode_detected_on_the_first_run(tmp_path, trfp):
    """The instrument's output folder does not exist before its first search."""
    mode = detect_thermo_mode(tmp_path / "a.raw", Path("/t/ThermoRawFileParser.dll"),
                              tmp_path / "qc_output" / "Exploris")
    assert mode is AcquisitionMode.DDA_ORBITRAP


@pytest.mark.parametrize("exe,first", [
    ("ThermoRawFileParser.dll", ["/opt/dotnet/dotnet", "ThermoRawFileParser.dll"]),
    ("ThermoRawFileParser.exe", ["ThermoRawFileParser.exe"]),   # .NET Framework: no dotnet
])
def test_only_the_dll_runs_under_dotnet(tmp_path, trfp, exe, first):
    detect_thermo_mode(tmp_path / "a.raw", Path(exe), tmp_path)
    assert trfp[0][:len(first) + 1] == [*first, f"-i={tmp_path / 'a.raw'}"]
