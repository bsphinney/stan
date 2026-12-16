"""Thermo mode comes from the scans, not from what the file is called."""

import json
import subprocess
from pathlib import Path

import pytest

from stan.watcher import detector
from stan.watcher.detector import AcquisitionMode, detect_thermo_mode

# Real filters, read from UC Davis runs on 2026-12-15.
DDA_480 = "FTMS + c NSI d Full ms2 408.7072@hcd31.00 [85.5803-855.8026]"
DDA_LUMOS_IT = "ITMS + c NSI r d Full ms2 688.7247@cid31.00 [185.0000-1388.0000]"
DIA_480 = "FTMS + p NSI Full ms2 984.0000@hcd30.00 [250.0000-2050.8201]"


def _fake_trfp(monkeypatch, filters, calls=None, total=(1000, 20000)):
    def run(cmd, **kw):
        out = Path(next(a for a in cmd if a.startswith("-b="))[3:])
        if "query" in cmd:
            if calls is not None:
                calls.append(cmd)
            if filters is None:
                raise subprocess.CalledProcessError(1, cmd)
            out.write_text(json.dumps(
                [{"attributes": [{"name": "filter string", "value": f}]} for f in filters]))
        else:
            out.write_text(json.dumps({"MsData": [
                {"name": "Number of MS1 spectra", "value": str(total[0])},
                {"name": "Number of MS2 spectra", "value": str(total[1])}]}))
        return subprocess.CompletedProcess(cmd, 0, "", "")
    monkeypatch.setattr(detector.subprocess, "run", run)


@pytest.mark.parametrize(("name", "filt", "want"), [
    ("Ex251126_HeL50-2Step_60m-1.raw", DDA_480, AcquisitionMode.DDA_ORBITRAP),
    ("FL070126_HeL50_60m_1.raw", DDA_LUMOS_IT, AcquisitionMode.DDA_ORBITRAP),
    ("Ex251126_HeL50_30m_2.raw", DIA_480, AcquisitionMode.DIA_ORBITRAP),
    # Two real runs are named dda and are DIA.
    ("Ex290125_HeL50-dda_60m.raw", DIA_480, AcquisitionMode.DIA_ORBITRAP),
])
def test_scans_decide(monkeypatch, tmp_path, name, filt, want):
    calls = []
    _fake_trfp(monkeypatch, ["FTMS + p NSI Full ms [350.0000-1650.0000]"] + [filt] * 30, calls)
    got = detect_thermo_mode(tmp_path / name, Path("/t/ThermoRawFileParser.exe"), tmp_path)
    assert got == want
    assert "-n=10500-10540" in calls[0]


def test_unreadable_scans_fall_back_to_the_name(monkeypatch, tmp_path):
    _fake_trfp(monkeypatch, None, total=(1000, 12000))
    got = detect_thermo_mode(
        tmp_path / "HeL50_DDA.raw", Path("/t/ThermoRawFileParser.exe"), tmp_path)
    assert got == AcquisitionMode.DDA_ORBITRAP


def test_short_run_stays_inside_the_file(monkeypatch, tmp_path):
    calls = []
    _fake_trfp(monkeypatch, [DIA_480], calls, total=(5, 25))
    detect_thermo_mode(tmp_path / "x.raw", Path("/t/ThermoRawFileParser.exe"), tmp_path)
    assert "-n=15-30" in calls[0]
