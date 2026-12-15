"""File stability detection for Bruker .d directories and Thermo .raw files."""

from __future__ import annotations

import logging
import sqlite3
import struct
import time
from dataclasses import dataclass, field
from pathlib import Path

from stan.tdf import connect_tdf

logger = logging.getLogger(__name__)


# Bruker .d in "just-created, method-files-only" state is typically
# under 1 MB. Any real acquisition produces tens of MB to GB via
# analysis.tdf_bin. Use 5 MB as the threshold below which we refuse
# to declare stability, so we don't trigger the monitor/search pipeline
# during the first 60 s when only method files have been written.
_BRUKER_MIN_STABLE_SIZE = 5 * 1024 * 1024


def bruker_data_complete(d_path: Path) -> bool:
    """Return True if a .d holds all the spectra its own frame index lists.

    ``Frames.TimsId`` is a frame's byte offset in ``analysis.tdf_bin``, and
    each frame there starts with its length as a little-endian uint32. If the
    last indexed frame fits inside the file and its length is not zero (a
    preallocated copy is zeros until the bytes arrive), the binary is all there.

    Args:
        d_path: The Bruker ``.d`` directory.

    Returns:
        True only when completeness was proved; False on any doubt or error.
    """
    tdf_bin = d_path / "analysis.tdf_bin"
    con = None
    try:
        con = connect_tdf(d_path / "analysis.tdf")
        row = con.execute("SELECT MAX(TimsId) FROM Frames").fetchone()
        if not row or row[0] is None:
            return False
        offset = int(row[0])
        with open(tdf_bin, "rb") as fh:
            fh.seek(offset)
            head = fh.read(4)
        if len(head) < 4:
            return False
        (length,) = struct.unpack("<I", head)
        return length > 0 and offset + length <= tdf_bin.stat().st_size
    except (OSError, sqlite3.Error, ValueError):
        logger.debug("completeness check failed for %s", d_path, exc_info=True)
        return False
    finally:
        if con is not None:
            con.close()


@dataclass
class StabilityTracker:
    """Track whether a raw data file/directory has finished writing.

    Bruker .d: directory whose total size is checked every 10s.
    Thermo .raw: single binary file whose size is checked every 10s.
    Stable when size is unchanged for ``stable_secs`` consecutive seconds.

    For Bruker specifically, we also require evidence that actual
    acquisition data was written — a .d that only contains method
    files (~100-500 KB) looks "stable" during its first minute but
    hasn't started recording yet. v0.2.100 adds a min-size threshold
    + "must have seen growth" guard to prevent the pipeline firing
    on empty .d directories.

    v0.2.159: ``assume_complete`` bypasses the "must have seen growth"
    guard. Set this when creating a tracker for a file whose
    acquisition is already known to be complete (startup catch-up,
    manual baseline, etc.). Without it those trackers would never
    stabilize because there's no growth to observe — Brett's
    2026-04-22 timsTOF caught 434 catchup trackers this way and
    none ever dispatched to DIA-NN.

    v1.2.25: a .d that never grew while watched is accepted if
    ``bruker_data_complete`` proves it whole. The caller's check loop is
    blocked while a search runs, so a .d copied in meanwhile is already
    complete when first measured; it used to wait forever. The data file's
    modification time must also hold still, because a preallocated copy has
    its final size long before its final bytes.
    """

    path: Path
    vendor: str  # "bruker" | "thermo"
    stable_secs: int = 60
    assume_complete: bool = False
    _size_history: list[tuple[float, int]] = field(default_factory=list)
    _last_check: float = 0.0
    _last_mtime: int | None = None
    last_size: int | None = None
    _saw_growth: bool = False
    _initial_size: int | None = None

    def __post_init__(self) -> None:
        # For known-complete acquisitions we pre-seed _saw_growth so
        # the Bruker "didn't observe growth" check doesn't block.
        if self.assume_complete:
            self._saw_growth = True

    def check(self) -> bool:
        """Return True if file/directory is stable (acquisition complete)."""
        now = time.time()
        if now - self._last_check < 10:
            return False
        self._last_check = now

        if self.vendor == "bruker":
            # .d is a directory — sum size of all files inside
            try:
                size = sum(
                    f.stat().st_size for f in self.path.rglob("*") if f.is_file()
                )
            except OSError:
                return False
        else:
            # Thermo .raw is a single file
            try:
                size = self.path.stat().st_size
            except OSError:
                return False

        # A moving modification time means bytes are still arriving, even at a
        # constant size: start the stable period again.
        data_file = self.path / "analysis.tdf_bin" if self.vendor == "bruker" else self.path
        try:
            mtime = data_file.stat().st_mtime_ns
        except OSError:
            mtime = None
        if self._last_mtime is not None and mtime != self._last_mtime:
            self._size_history.clear()
        self._last_mtime = mtime

        # Track the smallest-seen size as "initial", and flag as soon as
        # we observe growth past it — this distinguishes a real
        # acquisition from a just-created .d that hasn't started yet.
        if self._initial_size is None:
            self._initial_size = size
        elif size > self._initial_size:
            self._saw_growth = True

        self.last_size = size
        self._size_history.append((now, size))

        # Prune entries older than stable_secs
        cutoff = now - self.stable_secs
        self._size_history = [(t, s) for t, s in self._size_history if t >= cutoff]

        min_checks = self.stable_secs // 10
        if len(self._size_history) < min_checks:
            return False

        sizes = [s for _, s in self._size_history]
        size_stable = (len(set(sizes)) == 1 and sizes[0] > 0)
        if not size_stable:
            return False

        # Vendor-specific sanity checks to avoid firing on a .d that's
        # never actually received acquisition data.
        if self.vendor == "bruker":
            if sizes[0] < _BRUKER_MIN_STABLE_SIZE:
                return False
            # Belt-and-braces: require analysis.tdf_bin to exist and
            # have size (real data present), in case MIN_STABLE_SIZE
            # is exceeded by something unexpected.
            tdf_bin = self.path / "analysis.tdf_bin"
            if not tdf_bin.exists() or tdf_bin.stat().st_size == 0:
                return False
            # If we never saw the size grow past its initial value, the .d
            # was already there when first measured: either a finished copy,
            # or one that has stalled. Only its own index can tell.
            if not self._saw_growth and not bruker_data_complete(self.path):
                return False

        return True
