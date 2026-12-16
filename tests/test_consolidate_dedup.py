"""Consolidation must count each run once.

`fingerprint` is the relay's identity for an acquisition, and the relay
already refuses a duplicate at submit time. Consolidation did not honour
it, so a run that reached the dataset more than once — a `--force`
repopulate, a retry storm — was counted once per copy when cohort
percentiles were computed. On 2026-08-26 that was 1,024 of 4,095
published rows, with 749 runs duplicated up to 6x.
"""

from __future__ import annotations

import polars as pl

from stan.community.scripts.consolidate import _dedupe_by_acquisition, _dedupe_by_fingerprint


def _row(fp, submitted_at, n_precursors):
    return {"fingerprint": fp, "submitted_at": submitted_at,
            "n_precursors": n_precursors, "run_name": f"{fp}.d"}


def test_collapses_repeat_submissions():
    df = pl.DataFrame([
        _row("aaa", "2026-05-29T17:02:21Z", 40000),
        _row("aaa", "2026-05-29T17:02:22Z", 40000),
        _row("aaa", "2026-05-29T17:03:13Z", 40000),
        _row("bbb", "2026-05-29T17:02:30Z", 51000),
    ])
    out = _dedupe_by_fingerprint(df)
    assert out.height == 2
    assert sorted(out["fingerprint"].to_list()) == ["aaa", "bbb"]


def test_keeps_the_newest_copy():
    """A re-search resubmitted later must win over the stale result."""
    df = pl.DataFrame([
        _row("aaa", "2026-05-01T00:00:00Z", 30000),
        _row("aaa", "2026-08-01T00:00:00Z", 44000),
        _row("aaa", "2026-06-01T00:00:00Z", 31000),
    ])
    out = _dedupe_by_fingerprint(df)
    assert out.height == 1
    assert out["n_precursors"].to_list() == [44000]


def test_null_fingerprints_are_not_collapsed_together():
    """A null is not evidence two rows are the same run."""
    df = pl.DataFrame([
        _row(None, "2026-05-01T00:00:00Z", 30000),
        _row(None, "2026-05-02T00:00:00Z", 31000),
        _row("aaa", "2026-05-03T00:00:00Z", 32000),
        _row("aaa", "2026-05-04T00:00:00Z", 33000),
    ])
    out = _dedupe_by_fingerprint(df)
    assert out.height == 3, "both null rows survive; only the aaa pair collapses"
    assert out["fingerprint"].null_count() == 2


def test_no_fingerprint_column_is_a_passthrough():
    df = pl.DataFrame({"run_name": ["a.d", "b.d"], "n_precursors": [1, 2]})
    assert _dedupe_by_fingerprint(df).height == 2


def test_already_unique_input_is_unchanged():
    df = pl.DataFrame([
        _row("aaa", "2026-05-01T00:00:00Z", 30000),
        _row("bbb", "2026-05-02T00:00:00Z", 31000),
    ])
    assert _dedupe_by_fingerprint(df).height == 2


def _acq(name, start="2025-12-10T04:11:09+00:00", at="2026-05-01T00:00:00Z", n=15085,
         mode="dia", model="Orbitrap Exploris 480", **kw):
    return {"run_name": name, "run_date": start, "submitted_at": at, "n_precursors": n,
            "n_peptides": n - 100, "n_proteins": 3000, "n_psms": 0,
            "acquisition_mode": mode, "instrument_model": model, **kw}


def test_renamed_copy_of_one_acquisition_counts_once():
    df = pl.DataFrame([
        _acq("Ex101225_60m_1.raw"),
        _acq("Ex101225_60m_1Lo.raw", at="2026-05-02T00:00:00Z"),
        # The same start time, stored with fractions of a second.
        _acq("Ex101225_60m_1b.raw", start="2025-12-10T04:11:09.183543+00:00",
             at="2026-04-01T00:00:00Z"),
        _acq("next.raw", start="2025-12-10T05:20:00+00:00"),
    ])
    out = _dedupe_by_acquisition(df)
    assert out["run_name"].to_list() == ["Ex101225_60m_1Lo.raw", "next.raw"]
    assert out.columns == df.columns


def test_dia_and_diapasef_labels_are_one_run():
    df = pl.DataFrame([_acq("a.d", mode="dia", model="timsTOF HT"),
                       _acq("b.d", mode="diapasef", model="timsTOF HT")])
    assert _dedupe_by_acquisition(df).height == 1


def test_different_runs_are_never_merged():
    df = pl.DataFrame([
        _acq("a.raw"),
        _acq("b.raw", n=15086),                          # other counts
        _acq("c.raw", mode="dda"),                       # other mode
        _acq("d.raw", model="Orbitrap Fusion Lumos"),    # other instrument
        _acq("e.raw", start=None), _acq("f.raw", start=None),              # no start
        _acq("g.raw", start="2025-12-10"), _acq("h.raw", start="2025-12-10"),  # date only
    ])
    assert _dedupe_by_acquisition(df).height == df.height
