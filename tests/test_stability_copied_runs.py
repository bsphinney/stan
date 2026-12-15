"""A finished .d that lands whole must still be searched.

The watcher's check loop is blocked while a search runs, so a .d copied in
during another run's search is first measured when it is already complete.
Until v1.2.25 such a run was never searched, because the tracker waited to see
it grow. Found 2026-12-15 by installing STAN from scratch on a Linux box and
copying in two QC runs.
"""

from __future__ import annotations

import os
import sqlite3
import struct
from pathlib import Path

import pytest

from stan.tdf import synthetic_tdf_write_uri
from stan.watcher import stability
from stan.watcher.stability import StabilityTracker

FRAME = 4096
LAST = 6 * 1024 * 1024


def _make_d(root: Path, last_frame_len: int = FRAME, bin_size: int = LAST + FRAME) -> Path:
    d = root / "HeLa_50ng_DIA.d"
    d.mkdir()
    with sqlite3.connect(synthetic_tdf_write_uri(d / "analysis.tdf"), uri=True) as con:
        con.execute("CREATE TABLE Frames (Id INTEGER, TimsId INTEGER)")
        con.executemany("INSERT INTO Frames VALUES (?, ?)", [(1, 0), (2, LAST)])
    con.close()
    with open(d / "analysis.tdf_bin", "wb") as f:
        f.truncate(bin_size)
        if bin_size >= LAST + 4:
            f.seek(LAST)
            f.write(struct.pack("<I", last_frame_len))
    return d


@pytest.fixture
def clock(monkeypatch):
    class Clock:
        now = 1000.0

        def time(self) -> float:
            return self.now
    c = Clock()
    monkeypatch.setattr(stability, "time", c)
    return c


def _fires(tracker: StabilityTracker, clock, checks: int = 12) -> bool:
    for _ in range(checks):
        clock.now += 11
        if tracker.check():
            return True
    return False


def test_complete_d_fires_without_seeing_growth(tmp_path, clock):
    t = StabilityTracker(path=_make_d(tmp_path), vendor="bruker", stable_secs=60)
    assert _fires(t, clock)


def test_truncated_binary_still_waits(tmp_path, clock):
    t = StabilityTracker(path=_make_d(tmp_path, bin_size=LAST), vendor="bruker", stable_secs=60)
    assert not _fires(t, clock)


def test_preallocated_binary_still_waits(tmp_path, clock):
    """robocopy sets the full size first; the last frame is zeros until copied."""
    t = StabilityTracker(path=_make_d(tmp_path, last_frame_len=0), vendor="bruker", stable_secs=60)
    assert not _fires(t, clock)


def test_missing_index_still_waits(tmp_path, clock):
    d = _make_d(tmp_path)
    (d / "analysis.tdf").unlink()
    assert not _fires(StabilityTracker(path=d, vendor="bruker", stable_secs=60), clock)


@pytest.mark.parametrize("vendor", ["bruker", "thermo"])
def test_same_size_but_still_being_written_waits(tmp_path, clock, vendor):
    """A preallocated copy keeps one size while its modification time moves."""
    if vendor == "bruker":
        path = _make_d(tmp_path)
        data = path / "analysis.tdf_bin"
    else:
        path = data = tmp_path / "HeLa_50ng.raw"
        path.write_bytes(b"x" * 1024)
    t = StabilityTracker(path=path, vendor=vendor, stable_secs=30)
    for i in range(12):
        clock.now += 11
        os.utime(data, (2000 + i, 2000 + i))
        assert not t.check()
    assert _fires(t, clock)
