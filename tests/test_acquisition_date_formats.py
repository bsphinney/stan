"""Vendor timestamps must parse on Python 3.10 too, or the real date is lost."""

from __future__ import annotations

import json

import pytest

from stan.watcher.acquisition_date import _thermo_acquisition_date


@pytest.mark.parametrize("raw,stored", [
    ("2026-09-02T05:00:00.1234567-07:00", "2026-09-02T05:00:00-07:00"),  # .NET "o"
    ("2026-09-02T05:00:00.1234567", "2026-09-02T05:00:00"),
    ("2026-09-02T05:00:00Z", "2026-09-02T05:00:00+00:00"),
    ("2026-09-02T05:00:00.862-07:00", "2026-09-02T05:00:00-07:00"),
    ("2026-09-02 05:00:00", "2026-09-02T05:00:00"),
])
def test_thermo_sidecar_dates(tmp_path, raw, stored):
    raw_file = tmp_path / "HeLa.raw"
    raw_file.with_suffix(".json").write_text(json.dumps({"CreationDate": raw}))
    assert _thermo_acquisition_date(raw_file) == stored
