"""Orbitrap runs stored with the wrong mode or gradient (found 2026-12-15)."""

from pathlib import Path

import pytest

from stan.metrics.scoring import gradient_min_for_spd, gradient_min_to_spd
from stan.watcher import detector
from stan.watcher.detector import AcquisitionMode, _parse_thermo_scan_filters, detect_mode


@pytest.mark.parametrize("minutes", [30, 36, 60, 61, 90, 96, 120])
def test_orbitrap_gradient_survives_the_spd_round_trip(minutes):
    assert gradient_min_for_spd(gradient_min_to_spd(minutes)) == pytest.approx(minutes, rel=0.07)


@pytest.mark.parametrize("spd,minutes", [(200, 6), (100, 11), (60, 21), (40, 30), (30, 44), (15, 88)])
def test_named_methods_keep_their_gradient(spd, minutes):
    assert gradient_min_for_spd(spd) == minutes


@pytest.mark.parametrize("spd", [None, 0, -1])
def test_no_spd_gives_no_gradient(spd):
    assert gradient_min_for_spd(spd) is None


@pytest.mark.parametrize("name,mode", [
    ("Ex09022026_HeL50_DDA.raw", AcquisitionMode.DDA_ORBITRAP),
    ("Ex040825_HeL50Dda_120m-loMed.raw", AcquisitionMode.DDA_ORBITRAP),
    ("Ex_HeL50_DIA_30m.raw", AcquisitionMode.DIA_ORBITRAP),
    ("Ex_HeL50_30m.raw", AcquisitionMode.UNKNOWN),
    ("Ex_dda-vs-dia.raw", AcquisitionMode.UNKNOWN),
    ("media_HeL50.raw", AcquisitionMode.UNKNOWN),
])
def test_file_name_decides_when_metadata_cannot(name, mode, monkeypatch, tmp_path):
    monkeypatch.setattr(detector, "detect_thermo_mode", lambda *a: AcquisitionMode.UNKNOWN)
    assert detect_mode(Path(name), "thermo", trfp_path="x.dll", output_dir=tmp_path) == mode


def test_file_name_beats_scan_ratio_but_not_method_name():
    raw = Path("Ex_HeL50_DDA.raw")
    ratio = [{"name": "Number of MS1 spectra", "value": "100"},
             {"name": "Number of MS2 spectra", "value": "3000"}]
    assert _parse_thermo_scan_filters({"MsData": ratio}, raw) == AcquisitionMode.DDA_ORBITRAP
    method = [{"name": "instrument method", "value": "HeLa_DIA_30m.meth"}]
    assert _parse_thermo_scan_filters({"SampleData": method}, raw) == AcquisitionMode.DIA_ORBITRAP


def test_hive_jobs_do_not_pin_a_dotnet_version():
    """The cluster drops old versions, and a failed load is silent."""
    source = Path(detector.__file__).parents[1] / "community/scripts/dispatch_hive.py"
    loads = [ln for ln in source.read_text().splitlines() if ln.startswith("module load dotnet")]
    assert len(loads) == 2
    assert not any("dotnet-core-sdk/" in ln for ln in loads)


def test_a_40_min_orbitrap_run_is_not_stored_as_evoseps_44(monkeypatch, tmp_path):
    from stan.pipeline.hive_process import _gradient_for_spd
    from stan.tools import trfp

    monkeypatch.setattr(trfp, "extract_metadata", lambda p: {"gradient_length_min": 40})
    raw = tmp_path / "Ex_HeL50_40m.raw"
    assert _gradient_for_spd(30, None, raw) == 40
    assert _gradient_for_spd(30, 35, raw) == 35          # the config still wins
    assert _gradient_for_spd(30, None, tmp_path / "x.d") == 44

    def broken(p):
        raise RuntimeError("no dotnet")

    monkeypatch.setattr(trfp, "extract_metadata", broken)
    assert _gradient_for_spd(30, None, raw) == 44
