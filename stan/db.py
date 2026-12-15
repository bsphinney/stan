"""SQLite database for longitudinal QC run storage."""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import uuid
from functools import lru_cache
from datetime import datetime, timezone
from pathlib import Path

from stan.config import get_user_config_dir

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# SQLite connection hardening
#
# The global stan.db lives on Quobyte, and a Hive backlog drain runs ~100
# SLURM jobs concurrently that all write it (monitor/sample_health rows; QC
# runs go to PG instead). Python's default 5 s timeout with no busy_timeout
# made those collide, and a network filesystem surfaces the collision as
# SQLITE_IOERR ("disk I/O error") rather than a clean SQLITE_BUSY -- which no
# amount of waiting inside SQLite will retry on its own. A 2026-08-26 drain
# lost ~37 monitor jobs this way in 11 minutes.
#
# So: wait a long time for locks, and retry the whole transaction on the
# transient error classes a shared network FS produces.
# ---------------------------------------------------------------------------
SQLITE_TIMEOUT_S = 120.0
_SQLITE_MAX_ATTEMPTS = 5
_SQLITE_BASE_DELAY_S = 1.5
_TRANSIENT_SQLITE_MARKERS = (
    "disk i/o error",
    "database is locked",
    "database table is locked",
    "unable to open database",
    "attempt to write a readonly database",
)


def connect(db_path: Path | str, *, timeout: float = SQLITE_TIMEOUT_S):
    """Open stan.db with a lock timeout suited to shared network storage."""
    con = sqlite3.connect(str(db_path), timeout=timeout)
    try:
        con.execute(f"PRAGMA busy_timeout = {int(timeout * 1000)}")
    except sqlite3.Error:  # pragma: no cover - very old SQLite
        pass
    return con


def _is_transient_sqlite_error(exc: Exception) -> bool:
    """True when a SQLite failure is contention, not corruption."""
    msg = str(exc).lower()
    return any(m in msg for m in _TRANSIENT_SQLITE_MARKERS)


def with_sqlite_retry(fn):
    """Retry a whole SQLite write on transient network-FS contention.

    Retries the *function*, not just the connect: SQLITE_IOERR can surface
    mid-transaction, and the ``with sqlite3.connect(...)`` blocks here are
    single-statement upserts that are safe to replay.
    """
    import functools
    import random
    import time

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        last: Exception | None = None
        for attempt in range(1, _SQLITE_MAX_ATTEMPTS + 1):
            try:
                return fn(*args, **kwargs)
            except sqlite3.OperationalError as e:
                last = e
                if not _is_transient_sqlite_error(e):
                    raise
                if attempt == _SQLITE_MAX_ATTEMPTS:
                    break
                delay = _SQLITE_BASE_DELAY_S * (2 ** (attempt - 1))
                delay *= 0.5 + random.random()  # noqa: S311 - jitter, not crypto
                delay = min(delay, 30.0)
                logger.warning(
                    "%s: transient SQLite error (%s) — retry %d/%d in %.1fs",
                    fn.__name__, str(e).strip()[:80], attempt,
                    _SQLITE_MAX_ATTEMPTS, delay,
                )
                time.sleep(delay)
        assert last is not None
        raise last

    return wrapper


_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id          TEXT PRIMARY KEY,
    instrument  TEXT NOT NULL,
    run_name    TEXT NOT NULL,
    run_date    TEXT NOT NULL,
    raw_path    TEXT,
    mode        TEXT,

    -- DIA metrics
    n_precursors     INTEGER,
    n_peptides       INTEGER,
    n_proteins       INTEGER,
    median_cv_precursor REAL,
    median_fragments_per_precursor REAL,
    pct_fragments_quantified REAL,

    -- DDA metrics
    n_psms           INTEGER,
    n_peptides_dda   INTEGER,
    median_hyperscore REAL,
    ms2_scan_rate    REAL,
    median_delta_mass_ppm REAL,

    -- Shared
    missed_cleavage_rate REAL,
    pct_charge_1    REAL,
    pct_charge_2    REAL,
    pct_charge_3    REAL,

    -- Chromatography / peak shape
    median_peak_width_sec REAL,
    median_points_across_peak REAL,
    ips_score        INTEGER,
    tic_auc          REAL,
    peak_rt_min      REAL,
    irt_max_deviation_min REAL,
    ms2_fill_time_median_ms REAL,

    -- Gate result
    gate_result      TEXT,
    failed_gates     TEXT,
    diagnosis        TEXT,

    -- Run metadata
    amount_ng        REAL DEFAULT 50.0,
    spd              INTEGER,
    gradient_length_min INTEGER,
    column_vendor    TEXT,
    column_model     TEXT,

    -- Community
    submitted_to_benchmark INTEGER DEFAULT 0,
    submission_id    TEXT,

    -- Search-engine provenance (recorded at search time, not at submit time).
    -- Required so submit.py can honestly report the version that produced
    -- the metrics instead of sniffing the currently-installed binary.
    diann_version    TEXT,
    search_engine    TEXT,  -- "diann" | "sage"

    -- Soft-delete flag: rows where the operator has hidden a run
    -- from the QC history (wrong sample, contaminated injection,
    -- test file, etc.). Filtered out of /api/runs by default so
    -- the UI shows a clean history, but the row stays in the DB
    -- so submit-all / backfill jobs can still reason about it.
    hidden           INTEGER DEFAULT 0,
    hidden_reason    TEXT,
    hidden_at        TEXT,

    -- PEG contamination detection (added v0.2.139). Populated by
    -- stan backfill-peg (and later by the real-time pipeline).
    -- peg_class ∈ {clean, trace, moderate, heavy}; thresholds in
    -- stan.metrics.peg.classify_peg_score. peg_score is 0..100.
    peg_score              REAL,
    peg_n_ions_detected    INTEGER,
    peg_intensity_pct      REAL,
    peg_class              TEXT,

    -- DIA window drift detection (added v0.2.143). Populated by
    -- stan backfill-window-drift. Bruker-only; Thermo gets NULL.
    -- drift_class ∈ {ok, warn, drifted, unknown}.
    drift_coverage         REAL,   -- 0..1, fraction of ion intensity inside any window
    drift_median_im        REAL,   -- median per-window mode drift in 1/K0
    drift_p90_abs_im       REAL,   -- 90th percentile |drift| across windows
    drift_class            TEXT,

    -- Community cohort attributes (v1.2.16, spec §A.5 B4 + decision 12).
    -- lc_model: canonical LC name read from the raw file ("Vanquish Neo",
    --   "UltiMate 3000", "Evosep One", ...); NULL when not recognised.
    -- lc_flow: nano | capillary | micro, from instruments.yml lc_flow.
    -- amount_source: declared | parsed | assumed (stan.community.amount).
    -- faims: 1 / 0 / NULL (unknown). INTEGER, not BOOLEAN, to match PG;
    --   always compare `faims = 1`.
    lc_model               TEXT,
    lc_flow                TEXT,
    amount_source          TEXT,
    faims                  INTEGER
);

CREATE INDEX IF NOT EXISTS idx_runs_instrument ON runs(instrument);
CREATE INDEX IF NOT EXISTS idx_runs_date ON runs(run_date);

CREATE TABLE IF NOT EXISTS maintenance_events (
    id          TEXT PRIMARY KEY,
    instrument  TEXT NOT NULL,
    event_type  TEXT NOT NULL,   -- column_change, column_clog, capillary_change, source_clean, calibration, pm, lc_service, other
    event_date  TEXT NOT NULL,
    notes       TEXT DEFAULT '',
    operator    TEXT DEFAULT '',
    -- For column tracking: what was installed
    column_vendor TEXT,
    column_model  TEXT,
    column_serial TEXT,
    -- The first run acquired on the new column. Ground truth for anchoring a
    -- column change in the Evosep pressure log: inferring the install date
    -- from the pressure series alone gave three different answers for the
    -- same swap (2026-08-19, 2026-09-01, truth 2026-07-31) depending on the
    -- window extracted. A run the operator names cannot drift.
    first_run     TEXT,
    -- Size/spec of the consumable this event concerns, e.g. "20um" for a
    -- CaptiveSpray emitter's bore. Deliberately generic: emitters, capillaries
    -- and columns all have a bore that drives backpressure, and a separate
    -- column per part type would multiply for no gain.
    part_spec     TEXT
);

CREATE INDEX IF NOT EXISTS idx_events_instrument ON maintenance_events(instrument);
CREATE INDEX IF NOT EXISTS idx_events_date ON maintenance_events(event_date);

CREATE TABLE IF NOT EXISTS tic_traces (
    run_id      TEXT PRIMARY KEY REFERENCES runs(id),
    rt_min      TEXT NOT NULL,   -- JSON array of floats
    intensity   TEXT NOT NULL,   -- JSON array of floats
    n_frames    INTEGER,
    UNIQUE(run_id)
);

-- Sibling of tic_traces for non-QC files. The QC search-and-store
-- pipeline writes to runs+tic_traces; the rawmeat monitor pipeline
-- writes to sample_health+health_tic_traces. Same JSON-array shape so
-- the dashboard can render both with the same component. Kept as a
-- separate table because sample_health.id and runs.id share no
-- namespace and a single PK can't FK to both.
CREATE TABLE IF NOT EXISTS health_tic_traces (
    health_id   TEXT PRIMARY KEY REFERENCES sample_health(id),
    rt_min      TEXT NOT NULL,
    intensity   TEXT NOT NULL,
    n_frames    INTEGER,
    UNIQUE(health_id)
);

CREATE TABLE IF NOT EXISTS sample_health (
    id                      TEXT PRIMARY KEY,
    instrument              TEXT NOT NULL,
    run_name                TEXT NOT NULL,
    run_date                TEXT NOT NULL,   -- ISO 8601 from analysis.tdf
    raw_path                TEXT,
    verdict                 TEXT NOT NULL,   -- pass | warn | fail
    reasons                 TEXT,            -- JSON array of human-readable reasons

    -- rawmeat summary — kept flat for simple charting
    n_ms1_frames            INTEGER,
    n_ms2_frames            INTEGER,
    rt_duration_min         REAL,
    ms1_max_intensity       REAL,
    ms1_total_tic           REAL,
    dynamic_range_log10     REAL,
    dropout_rate_per_100_ms1 REAL,
    pressure_mean_mbar      REAL,
    pressure_range_mbar     REAL,
    median_ms1_acc_ms       REAL,

    -- PEG contamination + DIA window drift for sample (non-QC) runs
    -- (added v0.2.143). Same semantics as the runs table columns so
    -- dashboard code can treat sample_health rows interchangeably.
    peg_score               REAL,
    peg_class               TEXT,
    peg_n_ions_detected     INTEGER,
    peg_intensity_pct       REAL,
    drift_coverage          REAL,
    drift_median_im         REAL,
    drift_p90_abs_im        REAL,
    drift_class             TEXT,

    -- Samples per day (v1.0.85). Resolved per-file at ingest from the
    -- raw file's own metadata, exactly like runs.spd -- never from the
    -- instruments.yml cohort default, which stamps every acquisition
    -- with one value and bucket-mixes cohorts the moment an operator
    -- switches gradient mid-day. NULL means "could not resolve", which
    -- the dashboard shows as "SPD unknown" rather than guessing.
    spd                     INTEGER
);

CREATE INDEX IF NOT EXISTS idx_health_instrument ON sample_health(instrument);
CREATE INDEX IF NOT EXISTS idx_health_date       ON sample_health(run_date);
CREATE INDEX IF NOT EXISTS idx_health_verdict    ON sample_health(verdict);

CREATE TABLE IF NOT EXISTS scan_cache (
    raw_path    TEXT PRIMARY KEY,
    mtime       REAL NOT NULL,     -- seconds since epoch
    size        INTEGER NOT NULL,  -- bytes (for .d dirs: total tree size)
    metadata    TEXT NOT NULL,     -- JSON blob of _extract_file_metadata output
    cached_at   TEXT NOT NULL      -- ISO 8601
);

-- cIRT anchor observed retention times, one row per (run, anchor peptide).
-- Populated from report.parquet by stan/metrics/cirt.py:extract_anchor_rts.
-- The reference_rt_min is the panel's reference, duplicated here so the
-- dashboard can compute deviation without joining against the (in-code)
-- panel constants.
CREATE TABLE IF NOT EXISTS irt_anchor_rts (
    run_id              TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    peptide             TEXT NOT NULL,
    observed_rt_min     REAL NOT NULL,
    reference_rt_min    REAL,
    PRIMARY KEY (run_id, peptide)
);

CREATE INDEX IF NOT EXISTS idx_irt_anchor_peptide ON irt_anchor_rts(peptide);

-- PEG ion hit breakdown (v0.2.147) — one row per detected PEG ion for
-- each run. Enables the dashboard's PEG lollipop chart by exposing
-- *which* m/z values fired and at what intensity, not just the summary
-- score. The `source` column is "runs" or "sample_health" — same
-- split-namespace pattern as tic_traces / health_tic_traces, but
-- folded into one table because breakdown rows are small and the
-- chart queries both sources with the same code path.
CREATE TABLE IF NOT EXISTS peg_ion_hits (
    run_id              TEXT NOT NULL,
    source              TEXT NOT NULL,          -- 'runs' | 'sample_health'
    mz                  REAL NOT NULL,          -- observed m/z (best match)
    observed_intensity  REAL NOT NULL,
    adduct              TEXT NOT NULL,          -- '+H' | '+Na' | '+NH4' | '+K'
    repeat_n            INTEGER NOT NULL,       -- PEG degree of polymerization
    charge              INTEGER NOT NULL DEFAULT 1,
    ppm_error           REAL,
    PRIMARY KEY (run_id, source, repeat_n, adduct, charge)
);

CREATE INDEX IF NOT EXISTS idx_peg_hits_run ON peg_ion_hits(run_id, source);

-- DIA window drift breakdown (v0.2.147) — one row per (sub-)window
-- for runs that went through detect_window_drift. Enables the
-- dashboard's drift scatter by exposing per-window expected vs
-- observed 1/K0, the quantity that visualizes "which windows
-- actually drifted" instead of just the global summary.
CREATE TABLE IF NOT EXISTS drift_window_centroids (
    run_id              TEXT NOT NULL,
    source              TEXT NOT NULL,          -- 'runs' | 'sample_health'
    window_idx          INTEGER NOT NULL,
    mz_low              REAL NOT NULL,
    mz_high             REAL NOT NULL,
    im_low              REAL NOT NULL,
    im_high             REAL NOT NULL,
    im_center           REAL NOT NULL,
    im_mode             REAL NOT NULL,
    drift_im            REAL NOT NULL,
    coverage            REAL NOT NULL,
    -- v0.2.182: True iff this window was evaluated for drift (center in
    -- peptide zone + sufficient signal). Sentinel rows for the tails
    -- (low/high m/z, high 1/K0) are stored for Bruker-DA-style viz
    -- parity but excluded from classification aggregation.
    in_peptide_zone     INTEGER DEFAULT 1,
    PRIMARY KEY (run_id, source, window_idx)
);

CREATE INDEX IF NOT EXISTS idx_drift_centroids_run ON drift_window_centroids(run_id, source);

-- DIA window drift "ion cloud" storage (v0.2.173). Downsampled MS1
-- peak cloud (mz, 1/K0, log-intensity) so the dashboard can render
-- the Bruker DataAnalysis-style cloud + overlaid-windows view.
-- Caller downsamples to ~5000 points per run to bound payload size
-- (~100 KB JSON). Same split-source pattern as peg_ion_hits.
CREATE TABLE IF NOT EXISTS drift_peak_clouds (
    run_id              TEXT NOT NULL,
    source              TEXT NOT NULL,          -- 'runs' | 'sample_health'
    mz                  TEXT NOT NULL,          -- JSON array of floats
    im                  TEXT NOT NULL,          -- JSON array of floats (1/K0)
    log_intensity       TEXT NOT NULL,          -- JSON array of floats
    n_points            INTEGER NOT NULL,
    PRIMARY KEY (run_id, source)
);

CREATE INDEX IF NOT EXISTS idx_drift_cloud_run ON drift_peak_clouds(run_id, source);

-- v1.0.16: charge-labeled 4DFF ion cloud. `drift_peak_clouds` above
-- holds raw MS1 peaks from detect_window_drift; this holds deconvolved
-- features from the 4DFF `.features` sidecar, which carry an exact
-- charge state per point. Separate table, not extra columns, because
-- the two have different writers and sharing (run_id, source) would
-- mean whichever backfill ran last clobbered the other.
--
-- Populated by `stan backfill-feature-cloud` on the host that can see
-- the raw data (Hive), then synced down to every dashboard via PG.
-- Without this the Plotly ion-cloud view only ever worked on a machine
-- with the .d mounted locally -- i.e. never, for the fleet.
CREATE TABLE IF NOT EXISTS feature_clouds (
    run_id              TEXT NOT NULL,
    source              TEXT NOT NULL,          -- 'runs' | 'sample_health'
    mz                  TEXT NOT NULL,          -- JSON array of floats
    mobility            TEXT NOT NULL,          -- JSON array of floats (1/K0)
    rt                  TEXT NOT NULL,          -- JSON array of floats (sec)
    charge              TEXT NOT NULL,          -- JSON array of ints
    intensity           TEXT NOT NULL,          -- JSON array of floats
    n_points            INTEGER NOT NULL,       -- points stored (downsampled)
    n_total             INTEGER NOT NULL,       -- features in the sidecar
    features_path       TEXT,                   -- provenance, for debugging
    created_at          TEXT,
    PRIMARY KEY (run_id, source)
);

CREATE INDEX IF NOT EXISTS idx_feature_clouds_run ON feature_clouds(run_id, source);

-- v0.2.312: dispatch_attempts records every search-dispatch outcome
-- so silent failures are observable and re-tryable. Pre-fix, when
-- dispatch_search returned None (DIA-NN crashed silently with no row
-- written to runs), the file was invisible to STAN's bookkeeping.
-- The catch-up scan only re-tries files that aren't yet in
-- runs/sample_health, and is bounded by startup_catchup_days, so a
-- tried-and-failed file aged out of the retry window forever. The
-- Lumos lost ~3 weeks of ingests this way (TRFP corruption →
-- mode-detect crash → no row written → no retry).
--
-- Schema is keyed on raw_path so re-attempts on the same file UPDATE
-- the row rather than appending. status='ok' / 'failed' / 'skipped'.
-- A future `stan retry-failed` CLI walks this table to re-dispatch.
CREATE TABLE IF NOT EXISTS dispatch_attempts (
    raw_path        TEXT PRIMARY KEY,
    attempted_at    TEXT NOT NULL,         -- ISO 8601
    status          TEXT NOT NULL,         -- 'ok' | 'failed' | 'skipped'
    error           TEXT,                  -- error message on failure
    error_type      TEXT,                  -- exception class name on failure
    attempt_count   INTEGER NOT NULL DEFAULT 1,
    last_run_id     TEXT                   -- runs.id when status='ok'
);

CREATE INDEX IF NOT EXISTS idx_dispatch_attempts_status
    ON dispatch_attempts(status, attempted_at);

-- Uploads table (added v0.2.319). Tracks instrument-PC → Hive Quobyte
-- transfers in the new "hive" processing mode. Watcher's dispatch path
-- branches on instruments.yml.processing_mode: "local" runs the
-- existing search/extract pipeline locally; "hive" copies the stable
-- raw to Y:/proteomics-grp/STAN/incoming/<instrument>/ via SMB and
-- stops. Status state machine:
--   pending  — rename-from-.partial step still in flight
--   done     — file is at dest_path with final name
--   failed   — copy or rename failed; error explains why
-- attempt_count bumps on each retry. Resume-on-restart: watcher walks
-- pending+failed rows on startup and re-attempts.
CREATE TABLE IF NOT EXISTS uploads (
    raw_path        TEXT PRIMARY KEY,        -- source path on instrument PC
    dest_path       TEXT,                    -- final dest on Quobyte mount
    size_bytes      INTEGER,                 -- raw size at last attempt
    status          TEXT NOT NULL,           -- 'pending' | 'done' | 'failed'
    started_at      TEXT NOT NULL,           -- ISO 8601 of first attempt
    completed_at    TEXT,                    -- ISO 8601 when status='done'
    error           TEXT,                    -- last error message
    attempt_count   INTEGER NOT NULL DEFAULT 1,
    -- Submission tracking (added v0.2.319). Per-instrument
    -- self-submission: after the upload renames into the final name,
    -- the watcher SSHes to Hive and submits a SLURM job for it. The
    -- job id lands here so resume-on-restart can retry rows whose
    -- status='done' but slurm_job_id IS NULL (uploaded but never
    -- submitted because watcher crashed / SSH failed).
    slurm_job_id    TEXT,
    submitted_at    TEXT
);

CREATE INDEX IF NOT EXISTS idx_uploads_status
    ON uploads(status, started_at);

-- Arcade high scores (v1.0.22). Mirror of the central PG table in
-- migrations/2026-08-26_arcade_scores.sql, so a lab with no PG Farm
-- account still gets a working (local-only) leaderboard instead of a
-- game that can't record anything.
--
-- player_name / affiliation are OPTIONAL free text typed by whoever
-- just played, so they are UNTRUSTED and world-readable once PG is in
-- play. They are length-capped on write (see insert_arcade_score) and
-- must be HTML-escaped at every render site — public/arcade.html has
-- the escapeHtml() helper and the incident history behind it.
-- submitted_by_host is provenance for moderation; never displayed.
CREATE TABLE IF NOT EXISTS arcade_scores (
    id                TEXT PRIMARY KEY,   -- uuid hex, generated client-side
    game              TEXT NOT NULL,      -- 'mass_match' | 'core_defense' | ...
    score             INTEGER NOT NULL,
    level             INTEGER,
    won               INTEGER,            -- 0/1; PG stores a real BOOLEAN
    player_name       TEXT,               -- optional, free text, UNTRUSTED
    affiliation       TEXT,               -- optional, free text, UNTRUSTED
    submitted_by_host TEXT,               -- provenance; not displayed
    created_at        TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_arcade_game_score
    ON arcade_scores(game, score DESC);
CREATE INDEX IF NOT EXISTS idx_arcade_created
    ON arcade_scores(created_at DESC);
"""


def get_db_path() -> Path:
    """Return the path to the STAN SQLite database.

    Honors the STAN_DB_PATH environment variable so hive-mode
    instrument PCs can point the dashboard / CLI at the global
    Hive stan.db on Y:\\STAN\\stan.db (Windows) or
    /quobyte/proteomics-grp/STAN/stan.db (Linux) instead of the
    local per-host DB.
    """
    override = os.environ.get("STAN_DB_PATH")
    if override:
        return Path(override)
    return get_user_config_dir() / "stan.db"


def init_db(db_path: Path | None = None) -> None:
    """Initialize the database schema and apply any pending migrations."""
    if db_path is None:
        db_path = get_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)

    with connect(db_path) as con:
        con.executescript(_SCHEMA)
        _migrate(con)
    logger.info("Database initialized: %s", db_path)


def _migrate(con: sqlite3.Connection) -> None:
    """Apply schema migrations for columns added after initial release."""
    existing = {row[1] for row in con.execute("PRAGMA table_info(runs)").fetchall()}

    migrations: list[tuple[str, str]] = [
        ("amount_ng", "ALTER TABLE runs ADD COLUMN amount_ng REAL DEFAULT 50.0"),
        ("spd", "ALTER TABLE runs ADD COLUMN spd INTEGER"),
        ("gradient_length_min", "ALTER TABLE runs ADD COLUMN gradient_length_min INTEGER"),
        ("column_vendor", "ALTER TABLE runs ADD COLUMN column_vendor TEXT"),
        ("column_model", "ALTER TABLE runs ADD COLUMN column_model TEXT"),
        ("median_peak_width_sec", "ALTER TABLE runs ADD COLUMN median_peak_width_sec REAL"),
        ("median_points_across_peak", "ALTER TABLE runs ADD COLUMN median_points_across_peak REAL"),
        ("ips_score", "ALTER TABLE runs ADD COLUMN ips_score INTEGER"),
        # From report.stats.tsv (added 2026-04-10)
        ("ms1_signal", "ALTER TABLE runs ADD COLUMN ms1_signal REAL"),
        ("ms2_signal", "ALTER TABLE runs ADD COLUMN ms2_signal REAL"),
        ("fwhm_rt_min", "ALTER TABLE runs ADD COLUMN fwhm_rt_min REAL"),
        ("fwhm_scans", "ALTER TABLE runs ADD COLUMN fwhm_scans REAL"),
        ("median_mass_acc_ms1_ppm", "ALTER TABLE runs ADD COLUMN median_mass_acc_ms1_ppm REAL"),
        ("median_mass_acc_ms2_ppm", "ALTER TABLE runs ADD COLUMN median_mass_acc_ms2_ppm REAL"),
        ("peak_capacity", "ALTER TABLE runs ADD COLUMN peak_capacity REAL"),
        ("dynamic_range_log10", "ALTER TABLE runs ADD COLUMN dynamic_range_log10 REAL"),
        # LC system identification — 'evosep' | 'custom' | '' (added 2026-04-10)
        ("lc_system", "ALTER TABLE runs ADD COLUMN lc_system TEXT DEFAULT ''"),
        # Search-engine provenance (added 2026-04-17, v0.2.114)
        ("diann_version", "ALTER TABLE runs ADD COLUMN diann_version TEXT"),
        ("search_engine", "ALTER TABLE runs ADD COLUMN search_engine TEXT"),
        # Soft-delete support (added 2026-04-20, v0.2.124)
        ("hidden", "ALTER TABLE runs ADD COLUMN hidden INTEGER DEFAULT 0"),
        ("hidden_reason", "ALTER TABLE runs ADD COLUMN hidden_reason TEXT"),
        ("hidden_at", "ALTER TABLE runs ADD COLUMN hidden_at TEXT"),
        # PEG contamination detection (added 2026-04-21, v0.2.139)
        ("peg_score", "ALTER TABLE runs ADD COLUMN peg_score REAL"),
        ("peg_n_ions_detected", "ALTER TABLE runs ADD COLUMN peg_n_ions_detected INTEGER"),
        ("peg_intensity_pct", "ALTER TABLE runs ADD COLUMN peg_intensity_pct REAL"),
        ("peg_class", "ALTER TABLE runs ADD COLUMN peg_class TEXT"),
        # DIA window drift detection (added 2026-04-21, v0.2.143)
        ("drift_coverage", "ALTER TABLE runs ADD COLUMN drift_coverage REAL"),
        ("drift_median_im", "ALTER TABLE runs ADD COLUMN drift_median_im REAL"),
        ("drift_p90_abs_im", "ALTER TABLE runs ADD COLUMN drift_p90_abs_im REAL"),
        ("drift_class", "ALTER TABLE runs ADD COLUMN drift_class TEXT"),
        # Stan version that produced the metrics on this row (added
        # v0.2.219). Updated on every insert + backfill-metrics + test
        # --extract write so we can identify rows that need re-extraction
        # ahead of the v1.0 community wipe-and-repopulate.
        ("stan_version", "ALTER TABLE runs ADD COLUMN stan_version TEXT"),
        # MS2 mass analyzer for Thermo runs — "OT" (orbitrap),
        # "IT" (ion trap, Tribrid Lumos/Eclipse/Ascend), or "" /
        # "tof" / "unknown". Populated at ingest by
        # stan.tools.trfp.detect_ms2_analyzer. Added pre-1.0 so the
        # OT-OT vs OT-IT cohort split lands in every submission going
        # forward — no retroactive backfill needed when the leaderboard
        # split ships.
        ("ms2_analyzer", "ALTER TABLE runs ADD COLUMN ms2_analyzer TEXT"),
        # Community cohort attributes (v1.2.16, P3a): stamped at ingest,
        # sent with every submission. Older rows stay NULL ("not
        # recorded"); nothing is backfilled here. faims is 1/0/NULL.
        ("lc_model", "ALTER TABLE runs ADD COLUMN lc_model TEXT"),
        ("lc_flow", "ALTER TABLE runs ADD COLUMN lc_flow TEXT"),
        ("amount_source", "ALTER TABLE runs ADD COLUMN amount_source TEXT"),
        ("faims", "ALTER TABLE runs ADD COLUMN faims INTEGER"),
    ]

    # sample_health migrations — independent from runs so new columns
    # added over time for non-QC monitor files pick up cleanly on old DBs.
    sh_existing: set[str] = set()
    try:
        sh_existing = {row[1] for row in con.execute("PRAGMA table_info(sample_health)").fetchall()}
    except sqlite3.OperationalError:
        pass
    sh_migrations: list[tuple[str, str]] = [
        # PEG + drift on sample_health (added v0.2.143) — same semantics
        # as the runs columns so dashboard code reuses rendering.
        ("peg_score", "ALTER TABLE sample_health ADD COLUMN peg_score REAL"),
        ("peg_class", "ALTER TABLE sample_health ADD COLUMN peg_class TEXT"),
        ("peg_n_ions_detected", "ALTER TABLE sample_health ADD COLUMN peg_n_ions_detected INTEGER"),
        ("peg_intensity_pct", "ALTER TABLE sample_health ADD COLUMN peg_intensity_pct REAL"),
        ("drift_coverage", "ALTER TABLE sample_health ADD COLUMN drift_coverage REAL"),
        ("drift_median_im", "ALTER TABLE sample_health ADD COLUMN drift_median_im REAL"),
        ("drift_p90_abs_im", "ALTER TABLE sample_health ADD COLUMN drift_p90_abs_im REAL"),
        ("drift_class", "ALTER TABLE sample_health ADD COLUMN drift_class TEXT"),
        # spd (v1.0.85) — the TIC overlay's SPD filter compares against
        # this. Until it existed the column was stubbed NULL in the API,
        # so selecting any gradient dropped every Sample and Blank trace
        # and the panel read "Sample (0)" on a day with 185 of them.
        ("spd", "ALTER TABLE sample_health ADD COLUMN spd INTEGER"),
    ]
    for col, ddl in sh_migrations:
        if sh_existing and col not in sh_existing:
            try:
                con.execute(ddl)
                logger.info("Migration: added column '%s' to sample_health table", col)
            except sqlite3.OperationalError as e:
                logger.debug("sample_health migration %s failed: %s", col, e)

    # uploads — slurm_job_id + submitted_at added v0.2.319 for the
    # per-instrument self-submission model (each watcher SSHes to Hive
    # after upload to submit its own SLURM job, instead of a separate
    # cron-driven dispatcher). Existing pre-v0.2.319 DBs need these
    # added; fresh DBs get them via _SCHEMA.
    up_existing: set[str] = set()
    try:
        up_existing = {row[1] for row in con.execute("PRAGMA table_info(uploads)").fetchall()}
    except sqlite3.OperationalError:
        pass
    up_migrations: list[tuple[str, str]] = [
        ("slurm_job_id", "ALTER TABLE uploads ADD COLUMN slurm_job_id TEXT"),
        ("submitted_at", "ALTER TABLE uploads ADD COLUMN submitted_at TEXT"),
    ]
    for col, ddl in up_migrations:
        if up_existing and col not in up_existing:
            try:
                con.execute(ddl)
                logger.info("Migration: added column '%s' to uploads table", col)
            except sqlite3.OperationalError as e:
                logger.debug("uploads migration %s failed: %s", col, e)

    for col, ddl in migrations:
        if col not in existing:
            con.execute(ddl)
            logger.info("Migration: added column '%s' to runs table", col)

    # tic_traces / health_tic_traces — bp_intensity (BPC) added v0.2.300.
    # Bruker Frames table already has MaxIntensity per frame so this is
    # free at extraction time. Stored as a parallel JSON array next to
    # the existing intensity (TIC) column.
    for tic_table in ("tic_traces", "health_tic_traces"):
        try:
            tic_cols = {row[1] for row in con.execute(
                f"PRAGMA table_info({tic_table})"
            ).fetchall()}
        except sqlite3.OperationalError:
            continue
        if tic_cols and "bp_intensity" not in tic_cols:
            try:
                con.execute(
                    f"ALTER TABLE {tic_table} ADD COLUMN bp_intensity TEXT"
                )
                logger.info("Migration: added column 'bp_intensity' to %s", tic_table)
            except sqlite3.OperationalError as e:
                logger.debug("%s.bp_intensity migration failed: %s", tic_table, e)

    # v0.2.208: dedup + unique index on (instrument, run_name, raw_path).
    # Historical inserts used plain INSERT INTO runs with a fresh UUID
    # per call, so any caller that re-ingested the same file (watcher
    # restart, backfill walks) produced duplicate dashboard rows. Clean
    # up existing dupes once, then enforce uniqueness going forward.
    # Both dup rows usually carry identical child data because every
    # backfill ran twice — drop the loser + loser's children.
    idx_exists = con.execute(
        "SELECT name FROM sqlite_master WHERE type='index' "
        "AND name='idx_runs_unique'"
    ).fetchone()
    if not idx_exists:
        dup_groups = con.execute(
            "SELECT instrument, run_name, raw_path FROM runs "
            "GROUP BY instrument, run_name, raw_path "
            "HAVING COUNT(*) > 1"
        ).fetchall()
        for inst, rn, rp in dup_groups:
            ids = [r[0] for r in con.execute(
                "SELECT id FROM runs WHERE instrument=? AND run_name=? "
                "AND raw_path IS ? ORDER BY id", (inst, rn, rp),
            ).fetchall()]
            winner, losers = ids[0], ids[1:]
            placeholders = ",".join("?" * len(losers))
            for child in (
                "tic_traces", "drift_window_centroids", "peg_ion_hits",
                "irt_anchor_rts", "drift_peak_clouds", "feature_clouds",
            ):
                try:
                    con.execute(
                        f"DELETE FROM {child} WHERE run_id IN ({placeholders})",
                        losers,
                    )
                except sqlite3.OperationalError:
                    pass  # table not yet created in a fresh DB
            con.execute(
                f"DELETE FROM runs WHERE id IN ({placeholders})", losers,
            )
            logger.info(
                "Deduped %d copies of %s (kept %s)",
                len(losers), rn, winner[:8],
            )
        con.execute(
            "CREATE UNIQUE INDEX idx_runs_unique "
            "ON runs(instrument, run_name, raw_path)"
        )
        logger.info("Migration: unique index idx_runs_unique created")

    # v0.2.311: stamp PRAGMA user_version so future migrations can be
    # conditional on DB version, and so a binary that wakes up against
    # a too-new DB can refuse to start instead of silently mis-reading
    # newer columns. Today's migrations are all idempotent ALTER TABLE
    # ADD COLUMN — order doesn't matter — but the moment anyone adds
    # a derived-data backfill migration, the order assumption breaks
    # silently. user_version closes that door before it opens.
    #
    # Versioning scheme:
    #   1 = v1.0 baseline (everything in this file as of v0.2.311).
    # Bump SCHEMA_VERSION + add a migration block guarded by user_version
    # whenever a future change needs ordering or backfill. Don't bump for
    # pure ALTER ADD COLUMN — those stay idempotent and the migration list
    # above handles them.
    try:
        current = con.execute("PRAGMA user_version").fetchone()[0]
        if current < SCHEMA_VERSION:
            con.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            if current == 0:
                logger.info(
                    "Migration: stamped DB at user_version=%d (was unstamped)",
                    SCHEMA_VERSION,
                )
            else:
                logger.info(
                    "Migration: bumped user_version %d -> %d",
                    current, SCHEMA_VERSION,
                )
        elif current > SCHEMA_VERSION:
            # Don't refuse to run yet — would risk breaking the upgrade
            # flow if anyone has dirty state. v1.1 / v2.0 can flip this
            # to a hard error after the install base normalises.
            logger.warning(
                "DB user_version=%d is newer than this binary expects (%d). "
                "Future-version columns may be ignored. Upgrade STAN.",
                current, SCHEMA_VERSION,
            )
    except sqlite3.OperationalError as _e:
        logger.debug("user_version stamp failed: %s", _e)


# Bump when migrations require ordering or derived-data backfill.
# Pure ALTER TABLE ADD COLUMN does NOT need a bump.
SCHEMA_VERSION = 1


def record_dispatch_attempt(
    raw_path: str,
    status: str,
    error: str | None = None,
    error_type: str | None = None,
    last_run_id: str | None = None,
    db_path: Path | None = None,
) -> None:
    """Record a search-dispatch outcome for observability + retry.

    Idempotent on ``raw_path`` — re-attempts UPDATE the existing row
    and bump ``attempt_count`` rather than appending. ``status`` is
    one of:
      - 'ok'      — search produced a result_path and _store_run wrote a row
      - 'failed'  — dispatch_search raised, returned None, or _store_run errored
      - 'skipped' — file was deliberately skipped (mode UNKNOWN pre-v0.2.301,
                    excluded by exclude_pattern, etc.)

    Best-effort: a write failure logs at DEBUG and returns. Never raises
    so a malfunctioning attempt-recording doesn't take down the watcher's
    main loop. Added v0.2.312 per the v1.0 audit's C2 finding.
    """
    # PG Farm is canonical when configured. This table used to be the one
    # exception -- it stayed on the Quobyte SQLite file, where the dispatcher
    # UPSERTs ~60 rows every 5 minutes alongside concurrent SLURM writers, and
    # that is exactly where the recurring index corruption kept landing (twice
    # on 2026-09-01 alone, the first taking down 7,357 jobs). Routed to PG in
    # v1.0.54. Still best-effort: attempt-recording must never break the caller.
    from stan.db_pg import use_pg
    if use_pg():
        try:
            from stan.db_pg import host_origin_from_instrument, record_dispatch_attempt_pg
            try:
                origin = host_origin_from_instrument(None)
            except Exception:  # noqa: BLE001 - origin is a label, not load-bearing
                origin = None
            record_dispatch_attempt_pg(
                raw_path, status, error, error_type, last_run_id, origin)
            return
        except Exception as _e:  # noqa: BLE001 - fall through to SQLite
            logger.debug("dispatch_attempts PG write failed, using SQLite: %s", _e)

    if db_path is None:
        db_path = get_db_path()
    now = datetime.now(timezone.utc).isoformat()
    try:
        with connect(db_path) as con:
            # ON CONFLICT bumps attempt_count and replaces the outcome.
            # Past failures stay countable via attempt_count.
            con.execute(
                "INSERT INTO dispatch_attempts "
                "(raw_path, attempted_at, status, error, error_type, "
                " attempt_count, last_run_id) "
                "VALUES (?, ?, ?, ?, ?, 1, ?) "
                "ON CONFLICT(raw_path) DO UPDATE SET "
                "  attempted_at  = excluded.attempted_at, "
                "  status        = excluded.status, "
                "  error         = excluded.error, "
                "  error_type    = excluded.error_type, "
                "  attempt_count = dispatch_attempts.attempt_count + 1, "
                "  last_run_id   = COALESCE(excluded.last_run_id, "
                "                           dispatch_attempts.last_run_id)",
                (raw_path, now, status, error, error_type, last_run_id),
            )
    except sqlite3.OperationalError as _e:
        # Pre-v0.2.312 schema without dispatch_attempts table — caller
        # ran on a DB that hasn't been re-init'd yet. Migration will
        # run on next watcher start.
        logger.debug("dispatch_attempts write skipped (schema missing): %s", _e)
    except Exception as _e:
        logger.debug("dispatch_attempts write failed: %s", _e)


@with_sqlite_retry
def insert_run(
    instrument: str,
    run_name: str,
    raw_path: str,
    mode: str,
    metrics: dict,
    gate_result: str = "",
    failed_gates: list[str] | None = None,
    diagnosis: str = "",
    amount_ng: float = 50.0,
    spd: int | None = None,
    gradient_length_min: int | None = None,
    db_path: Path | None = None,
    run_date: str | None = None,
) -> str:
    """Insert a QC run record into the database.

    Args:
        instrument: Instrument name.
        run_name: Run/file name.
        raw_path: Path to raw data file.
        mode: "DIA" or "DDA".
        metrics: Dict of all computed metrics.
        gate_result: "pass", "warn", or "fail".
        failed_gates: List of failed metric names.
        diagnosis: Plain-English diagnosis string.
        amount_ng: HeLa injection amount in nanograms (default 50).
        spd: Samples per day (primary throughput measure).
        gradient_length_min: LC gradient length in minutes (fallback).
        db_path: Optional override for database path.
        run_date: ISO-format acquisition date (from raw file metadata or mtime).
            Falls back to current UTC time if not provided. Historical
            baseline runs must pass this to preserve real acquisition dates.

    Returns:
        The generated run ID (UUID).
    """
    # Route writes to PG when STAN_DB_BACKEND=pg is set. Covers every
    # caller — process_raw, step_extract, watcher, baseline, etc. —
    # without each one needing its own branch. Falls back to SQLite
    # silently when the env var is unset (instrument-PC default).
    from stan.db_pg import use_pg, insert_run_pg, host_origin_from_instrument
    if use_pg():
        return insert_run_pg(
            instrument=instrument, run_name=run_name, raw_path=raw_path,
            mode=mode, metrics=metrics,
            host_origin=host_origin_from_instrument(instrument),
            gate_result=gate_result, failed_gates=failed_gates,
            diagnosis=diagnosis, amount_ng=amount_ng, spd=spd,
            gradient_length_min=gradient_length_min, run_date=run_date,
        )

    if db_path is None:
        db_path = get_db_path()

    row = _build_runs_row(
        instrument=instrument, run_name=run_name, raw_path=raw_path,
        mode=mode, metrics=metrics, gate_result=gate_result,
        failed_gates=failed_gates, diagnosis=diagnosis,
        amount_ng=amount_ng, spd=spd,
        gradient_length_min=gradient_length_min, run_date=run_date,
    )
    return _insert_runs_row_sqlite(row, db_path, instrument, run_name, raw_path)


def _build_runs_row(
    *,
    instrument: str,
    run_name: str,
    raw_path: str,
    mode: str,
    metrics: dict,
    gate_result: str = "",
    failed_gates: list[str] | None = None,
    diagnosis: str = "",
    amount_ng: float = 50.0,
    spd: int | None = None,
    gradient_length_min: int | None = None,
    run_date: str | None = None,
) -> dict:
    """Build the `runs` row dict used by both the SQLite and PG writers.

    Splitting this out of ``insert_run`` lets the PG-direct path
    (``stan.db_pg.insert_run_pg``) reuse the exact same column mapping
    without keeping two copies in sync.
    """
    run_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()

    try:
        from stan import __version__ as _stan_version
    except Exception:
        _stan_version = "unknown"

    return {
        "id": run_id,
        "instrument": instrument,
        "run_name": run_name,
        "run_date": run_date or now,
        "raw_path": raw_path,
        "mode": mode,
        "stan_version": _stan_version,
        # DIA
        "n_precursors": metrics.get("n_precursors"),
        "n_peptides": metrics.get("n_peptides"),
        "n_proteins": metrics.get("n_proteins"),
        "median_cv_precursor": metrics.get("median_cv_precursor"),
        "median_fragments_per_precursor": metrics.get("median_fragments_per_precursor"),
        "pct_fragments_quantified": metrics.get("pct_fragments_quantified"),
        # DDA
        "n_psms": metrics.get("n_psms"),
        "n_peptides_dda": metrics.get("n_peptides_dda"),
        "median_hyperscore": metrics.get("median_hyperscore"),
        "ms2_scan_rate": metrics.get("ms2_scan_rate"),
        "median_delta_mass_ppm": metrics.get("median_delta_mass_ppm"),
        # Shared
        "missed_cleavage_rate": metrics.get("missed_cleavage_rate"),
        "pct_charge_1": metrics.get("pct_charge_1"),
        "pct_charge_2": metrics.get("pct_charge_2"),
        "pct_charge_3": metrics.get("pct_charge_3"),
        # Chromatography
        "ips_score": metrics.get("ips_score"),
        "tic_auc": metrics.get("tic_auc"),
        "peak_rt_min": metrics.get("peak_rt_min"),
        "irt_max_deviation_min": metrics.get("irt_max_deviation_min"),
        "ms2_fill_time_median_ms": metrics.get("ms2_fill_time_median_ms"),
        # From report.stats.tsv
        "ms1_signal": metrics.get("ms1_signal"),
        "ms2_signal": metrics.get("ms2_signal"),
        "fwhm_rt_min": metrics.get("fwhm_rt_min"),
        "fwhm_scans": metrics.get("fwhm_scans"),
        "median_mass_acc_ms1_ppm": metrics.get("median_mass_acc_ms1_ppm"),
        "median_mass_acc_ms2_ppm": metrics.get("median_mass_acc_ms2_ppm"),
        "peak_capacity": metrics.get("peak_capacity"),
        "dynamic_range_log10": metrics.get("dynamic_range_log10"),
        # Peak-width + points-across-peak (Matthews & Hayes 1976). Required
        # for the relay's v1.0 community submission gate. Previously
        # missing from the row dict — extractor populated the metrics
        # dict but _build_runs_row didn't propagate, so every PG insert
        # silently dropped them and the v1-complete count stayed at 0.
        "median_peak_width_sec": metrics.get("median_peak_width_sec"),
        "median_points_across_peak": metrics.get("median_points_across_peak"),
        # LC system (from detect_lc_system on the raw file)
        "lc_system": metrics.get("lc_system") or "",
        # Column metadata (from instruments.yml — set by stan setup
        # or `stan set-column`). v0.2.223: previously the schema had
        # the columns but insert_run never wrote them — every QC row
        # came in with NULL column metadata.
        "column_vendor": metrics.get("column_vendor"),
        "column_model": metrics.get("column_model"),
        # Search-engine provenance — recorded at search time.
        # The metrics dict should include these from the search-engine
        # wrapper (diann.py / sage.py). submit.py reads them later
        # instead of sniffing the currently-installed binary.
        "diann_version": metrics.get("diann_version"),
        "search_engine": metrics.get("search_engine"),
        # v0.2.294: MS2 analyzer for OT-OT vs OT-IT cohort split.
        # Daemon stamps via stan.tools.trfp.detect_ms2_analyzer at
        # ingest. Empty string when detection failed or non-Thermo/
        # Bruker.
        "ms2_analyzer": metrics.get("ms2_analyzer") or "",
        # v1.2.16 community cohort attributes. NULL means "not recorded"
        # (and, on a PG re-ingest, COALESCE keeps what is already there).
        # The PG writer drops any of these the live table does not have
        # yet, so this ships ahead of migrations/2026-10-05_runs_lc_faims.sql.
        "lc_model": metrics.get("lc_model") or None,
        "lc_flow": _lc_flow_or_none(metrics.get("lc_flow")),
        "amount_source": _amount_source_or_none(metrics.get("amount_source")),
        "faims": _faims_int(metrics.get("faims")),
        # Run metadata
        "amount_ng": amount_ng,
        "spd": spd,
        "gradient_length_min": gradient_length_min,
        # Gating
        "gate_result": gate_result,
        "failed_gates": json.dumps(failed_gates or []),
        "diagnosis": diagnosis,
        # PEG / drift columns. Populated when step_extract reads the
        # pegdrift JSON sidecars (PG mode) or when _apply_pegdrift_jsons
        # has run (SQLite mode). NULL when the artifact doesn't exist.
        "peg_score": metrics.get("peg_score"),
        "peg_n_ions_detected": metrics.get("peg_n_ions_detected"),
        "peg_intensity_pct": metrics.get("peg_intensity_pct"),
        "peg_class": metrics.get("peg_class"),
        "drift_coverage": metrics.get("drift_coverage"),
        "drift_median_im": metrics.get("drift_median_im"),
        "drift_p90_abs_im": metrics.get("drift_p90_abs_im"),
        "drift_class": metrics.get("drift_class"),
        # TIC trace bins (JSONB on PG, TEXT on SQLite child table). The
        # PG-direct path stores them inline on the runs row so the
        # community submission has the v1.0-required arrays without a
        # second query.
        "tic_rt_bins": metrics.get("tic_rt_bins"),
        "tic_intensity": metrics.get("tic_intensity"),
        # Community library saturation. Submit-time computes this from
        # n_precursors + instrument_family, but persisting the value
        # makes the dashboard's saturation panel render without a
        # second query. DDA leaves it NULL (no library searched).
        "library_coverage_pct": metrics.get("library_coverage_pct"),
    }


def _lc_flow_or_none(value: object) -> str | None:
    """``nano`` | ``capillary`` | ``micro``, or None when not set/unknown."""
    from stan.metrics.scoring import normalize_lc_flow

    return normalize_lc_flow(value) or None


def _amount_source_or_none(value: object) -> str | None:
    from stan.community.amount import AMOUNT_SOURCES

    return value if isinstance(value, str) and value in AMOUNT_SOURCES else None


def _faims_int(value: object) -> int | None:
    """FAIMS as stored: 1, 0 or None. Never a boolean (PG column is INTEGER)."""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)) and value in (0, 1):
        return int(value)
    if isinstance(value, str) and value.strip().lower() in ("1", "true", "yes"):
        return 1
    if isinstance(value, str) and value.strip().lower() in ("0", "false", "no"):
        return 0
    return None


def _insert_runs_row_sqlite(
    row: dict, db_path: Path,
    instrument: str, run_name: str, raw_path: str,
) -> str:
    """Write a pre-built `runs` row to SQLite. Returns the row id.

    v0.2.208: idx_runs_unique enforces (instrument, run_name, raw_path)
    uniqueness. On conflict, return the existing id instead of silently
    inserting a dup (pre-v0.2.208 behavior — every restart of the
    watcher or backfill walk created a new row).
    """
    # Filter out keys the local SQLite schema doesn't know about.
    # _build_runs_row emits some fields (tic_rt_bins, tic_intensity,
    # library_coverage_pct) that only live on the central PG runs
    # table — including them in the SQLite INSERT would raise
    # "table runs has no column named ...". The PG writer (insert_run_pg)
    # accepts the full dict because it built the schema to match.
    run_id = row["id"]
    with connect(db_path) as con:
        sqlite_cols = {r[1] for r in con.execute("PRAGMA table_info(runs)")}
        sub = {k: v for k, v in row.items() if k in sqlite_cols}
        cols = ", ".join(sub.keys())
        placeholders = ", ".join(f":{k}" for k in sub.keys())
        try:
            con.execute(
                f"INSERT INTO runs ({cols}) VALUES ({placeholders})", sub,
            )
        except sqlite3.IntegrityError:
            existing = con.execute(
                "SELECT id FROM runs WHERE instrument=? AND run_name=? "
                "AND raw_path IS ?", (instrument, run_name, raw_path),
            ).fetchone()
            if existing:
                logger.info(
                    "Skipped dup insert for %s (existing id %s)",
                    run_name, existing[0][:8],
                )
                return existing[0]
            raise

    logger.info("Inserted run %s: %s (%s)", run_id[:8], run_name, row.get("gate_result"))
    return run_id


def insert_irt_anchor_rts(
    run_id: str,
    observed: dict[str, float],
    panel: list[tuple[str, float]],
    db_path: Path | None = None,
) -> int:
    """Persist a run's cIRT anchor observed RTs.

    Replaces any existing rows for the run_id (INSERT OR REPLACE on
    the composite PK). Peptides that weren't detected at FDR are
    simply omitted — the caller should pass only detected anchors.

    Args:
        run_id: The run UUID from the `runs` table.
        observed: {peptide -> observed_rt_min} from
            `cirt.extract_anchor_rts()`.
        panel: The cIRT panel used for this run, as
            [(peptide, reference_rt), ...]. Reference RTs are stored
            alongside observed so the dashboard can compute deltas
            without re-loading the in-code panel.
        db_path: Optional override.

    Returns:
        Number of anchor rows written.
    """
    if not observed:
        return 0
    if db_path is None:
        db_path = get_db_path()
    ref_map = {seq: ref for seq, ref in panel}
    rows = [
        (run_id, seq, float(rt), ref_map.get(seq))
        for seq, rt in observed.items()
    ]
    # PG mode: the parent run lives centrally, so the anchors must too or
    # the Trends cIRT panel has nothing to draw. Row assembly above is
    # shared, so both backends store identical rows.
    from stan.db_pg import insert_irt_anchor_rts_pg, use_pg
    if use_pg():
        return insert_irt_anchor_rts_pg(run_id, rows)
    with connect(db_path) as con:
        con.executemany(
            "INSERT OR REPLACE INTO irt_anchor_rts "
            "(run_id, peptide, observed_rt_min, reference_rt_min) "
            "VALUES (?, ?, ?, ?)",
            rows,
        )
    return len(rows)


def get_cirt_history(
    instrument: str,
    limit: int = 500,
    db_path: Path | None = None,
) -> list[dict]:
    """Anchor RT observations for one instrument, joined to their runs.

    Backs ``/api/cirt/{instrument}``. One row per (run, anchor peptide),
    oldest-first so the dashboard can chart straight through. ``limit``
    caps *anchor rows*, not runs -- callers over-fetch because each run
    contributes up to a full panel (10) of them.

    The cap is applied newest-first inside a subquery and only then
    re-sorted ascending. Capping an ascending scan directly would throw
    away the most recent runs the moment an instrument's history exceeds
    the limit, which is exactly the end of the series this chart exists
    to show.

    Returns [] rather than raising when the table hasn't been created
    yet (user never ran ``stan backfill-cirt``, or the PG side hasn't
    been migrated).
    """
    from stan.db_pg import get_cirt_history_pg, use_pg
    if use_pg():
        return get_cirt_history_pg(instrument, limit)

    if db_path is None:
        db_path = get_db_path()
    if not db_path.exists():
        return []
    try:
        with connect(db_path) as con:
            con.row_factory = sqlite3.Row
            return [
                dict(r) for r in con.execute(
                    "SELECT * FROM ("
                    "  SELECT r.id AS run_id, r.run_name, r.run_date, r.spd, "
                    "         a.peptide, a.observed_rt_min, a.reference_rt_min "
                    "  FROM runs r JOIN irt_anchor_rts a ON a.run_id = r.id "
                    "  WHERE r.instrument = ? "
                    "  ORDER BY r.run_date DESC LIMIT ?"
                    ") ORDER BY run_date ASC",
                    (instrument, limit),
                ).fetchall()
            ]
    except sqlite3.OperationalError as e:
        logger.warning("get_cirt_history: %s", e)
        return []


@with_sqlite_retry
def _resolve_sample_spd(raw_path, run_name: str) -> int | None:
    """Resolve a sample acquisition's SPD from the file, then the name.

    Deliberately shorter than ``InstrumentWatcher._resolve_spd``: it
    stops before that chain's instruments.yml cohort default. The
    default is a blanket that stamps every acquisition with one value,
    which is tolerable for a QC injection (always the same method) and
    actively wrong for sample runs, where a core facility switches
    gradients between users through the day. A NULL here renders as
    "SPD unknown"; a wrong value silently mixes two cohorts.

    Never raises — sample health is a monitoring side-channel and must
    not be able to fail an ingest.
    """
    try:
        from stan.metrics.scoring import (
            spd_from_filename, validate_spd_from_metadata,
        )
        spd = validate_spd_from_metadata(raw_path)
        if spd:
            return int(spd)
        return spd_from_filename(run_name)
    except Exception:  # noqa: BLE001
        logger.debug("SPD resolution failed for %s", raw_path, exc_info=True)
        return None


def insert_sample_health(
    instrument: str,
    run_name: str,
    run_date: str,
    raw_path: str,
    verdict: str,
    reasons: list[str],
    rawmeat_summary: dict,
    db_path: Path | None = None,
    spd: int | None = None,
) -> str:
    """Store a Sample Health Monitor result.

    Sample-health rows are completely separate from the QC `runs` table —
    different primary metric, different threshold logic, different
    users. Keeping them in `sample_health` avoids polluting cohort
    percentiles with non-QC injections.

    Args:
        spd: Samples per day. Left None, it is resolved from
            ``raw_path`` here rather than at the call sites, so the
            watcher and the Hive pipeline can never drift apart on how
            a sample's gradient gets decided.

    Returns the generated row id.
    """
    import uuid
    if db_path is None:
        db_path = get_db_path()
    row_id = uuid.uuid4().hex[:12]
    s = rawmeat_summary or {}
    if spd is None:
        spd = _resolve_sample_spd(raw_path, run_name)

    # Flatten once, so both backends store identical data and the
    # rawmeat-summary key mapping lives in exactly one place.
    row = {
        "id": row_id, "instrument": instrument, "run_name": run_name,
        "run_date": run_date, "raw_path": raw_path, "verdict": verdict,
        "reasons": json.dumps(reasons or []),
        "n_ms1_frames": s.get("n_ms1_frames"),
        "n_ms2_frames": s.get("n_ms2_frames"),
        "rt_duration_min": s.get("rt_duration_min"),
        "ms1_max_intensity": s.get("ms1_max_intensity"),
        "ms1_total_tic": s.get("ms1_total_tic"),
        "dynamic_range_log10": s.get("dynamic_range_log10"),
        "dropout_rate_per_100_ms1": s.get("dropout_rate_per_100_ms1"),
        "pressure_mean_mbar": s.get("pressure_mean_mbar"),
        "pressure_range_mbar": s.get("pressure_range_mbar"),
        "median_ms1_acc_ms": s.get("median_ms1_acc_ms"),
        "spd": spd,
    }

    # PG mode: the monitor pipeline was the last concurrent SQLite writer on
    # Quobyte, which corrupted the shared stan.db three times. Route to PG
    # when central; SQLite stays the path for single-lab installs.
    from stan.db_pg import insert_sample_health_pg, use_pg
    if use_pg():
        from stan.db_pg import host_origin_from_instrument
        row["host_origin"] = host_origin_from_instrument(instrument)
        return insert_sample_health_pg(row)

    with connect(db_path) as con:
        con.execute(
            "INSERT OR REPLACE INTO sample_health "
            "(id, instrument, run_name, run_date, raw_path, verdict, reasons, "
            " n_ms1_frames, n_ms2_frames, rt_duration_min, ms1_max_intensity, "
            " ms1_total_tic, dynamic_range_log10, dropout_rate_per_100_ms1, "
            " pressure_mean_mbar, pressure_range_mbar, median_ms1_acc_ms, spd) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                row_id, instrument, run_name, run_date, raw_path, verdict,
                json.dumps(reasons or []),
                s.get("n_ms1_frames"), s.get("n_ms2_frames"),
                s.get("rt_duration_min"), s.get("ms1_max_intensity"),
                s.get("ms1_total_tic"), s.get("dynamic_range_log10"),
                s.get("dropout_rate_per_100_ms1"),
                s.get("pressure_mean_mbar"), s.get("pressure_range_mbar"),
                s.get("median_ms1_acc_ms"), spd,
            ),
        )
    return row_id


def _decode_reasons(d: dict) -> dict:
    """JSON-decode a sample_health row's ``reasons`` column in place."""
    try:
        d["reasons"] = json.loads(d.get("reasons") or "[]")
    except Exception:  # noqa: BLE001 - legacy rows held a bare string
        d["reasons"] = []
    return d


def get_sample_health(
    instrument: str | None = None,
    verdict: str | None = None,
    limit: int = 200,
    db_path: Path | None = None,
) -> list[dict]:
    """Fetch recent Sample Health rows, newest first."""
    if db_path is None:
        db_path = get_db_path()
    from stan.db_pg import get_sample_health_pg, use_pg
    if use_pg():
        # `reasons` is a JSON string column in both backends; the SQLite
        # path below decodes it, so the PG path has to as well or the
        # dashboard renders a raw '["low signal"]' string.
        return [
            _decode_reasons(r) for r in get_sample_health_pg(
                instrument=instrument, verdict=verdict, limit=limit)
        ]
    if not db_path.exists():
        return []
    clauses = []
    args: list = []
    if instrument:
        clauses.append("instrument = ?")
        args.append(instrument)
    if verdict:
        clauses.append("verdict = ?")
        args.append(verdict)
    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    args.append(limit)
    with connect(db_path) as con:
        con.row_factory = sqlite3.Row
        rows = con.execute(
            f"SELECT * FROM sample_health {where} "
            f"ORDER BY run_date DESC LIMIT ?", args,
        ).fetchall()
    return [_decode_reasons(dict(r)) for r in rows]


def rolling_median_ms1_max_intensity(
    instrument: str, days: int = 30, db_path: Path | None = None,
) -> float | None:
    """Median of `ms1_max_intensity` across this instrument's last N
    days of sample_health rows. Used as the baseline for the
    evaluate_sample_health ratio check."""
    if db_path is None:
        db_path = get_db_path()
    from stan.db_pg import rolling_median_ms1_max_intensity_pg, use_pg
    if use_pg():
        try:
            return rolling_median_ms1_max_intensity_pg(instrument, days=days)
        except Exception:
            logger.debug("PG rolling median failed", exc_info=True)
            return None
    if not db_path.exists():
        return None
    try:
        with connect(db_path) as con:
            rows = con.execute(
                "SELECT ms1_max_intensity FROM sample_health "
                "WHERE instrument = ? "
                "  AND ms1_max_intensity IS NOT NULL "
                "  AND run_date >= datetime('now', ?)",
                (instrument, f'-{days} days'),
            ).fetchall()
    except sqlite3.Error:
        return None
    vals = [r[0] for r in rows if r[0] and r[0] > 0]
    if not vals:
        return None
    import statistics
    return statistics.median(vals)


def _path_fingerprint(path: Path) -> tuple[float, int]:
    """Return (mtime, size) for cache-key purposes.

    For Bruker .d directories we use the directory mtime + the total
    size of the tree — single `stat()` on the dir isn't sufficient
    because internal file updates (mid-acquisition) don't always
    bump the dir mtime.
    """
    st = path.stat()
    if path.is_dir():
        total = 0
        latest_mtime = st.st_mtime
        try:
            for p in path.rglob("*"):
                try:
                    ps = p.stat()
                    total += ps.st_size
                    if ps.st_mtime > latest_mtime:
                        latest_mtime = ps.st_mtime
                except OSError:
                    continue
        except OSError:
            pass
        return (latest_mtime, total)
    return (st.st_mtime, st.st_size)


def get_cached_scan(path: Path, db_path: Path | None = None) -> dict | None:
    """Return cached `_extract_file_metadata` output if the file hasn't
    changed since the last scan. None on miss — caller should extract
    fresh and call `cache_scan_metadata` after."""
    if db_path is None:
        db_path = get_db_path()
    if not db_path.exists():
        return None
    try:
        mtime, size = _path_fingerprint(path)
    except OSError:
        return None
    try:
        with connect(db_path) as con:
            row = con.execute(
                "SELECT mtime, size, metadata FROM scan_cache WHERE raw_path = ?",
                (str(path),),
            ).fetchone()
    except sqlite3.Error:
        return None
    if not row:
        return None
    cached_mtime, cached_size, metadata_json = row
    # Accept a small mtime tolerance for network filesystems
    if abs(cached_mtime - mtime) > 1.0 or cached_size != size:
        return None
    try:
        return json.loads(metadata_json)
    except json.JSONDecodeError:
        return None


def cache_scan_metadata(path: Path, metadata: dict,
                        db_path: Path | None = None) -> None:
    """Persist `_extract_file_metadata` output keyed by (path, mtime, size)
    so subsequent baseline runs skip the slow TRFP re-extraction."""
    if db_path is None:
        db_path = get_db_path()
    try:
        mtime, size = _path_fingerprint(path)
    except OSError:
        return

    # AcquisitionMode enum isn't JSON-serializable — convert to .value string
    serializable: dict = {}
    for k, v in (metadata or {}).items():
        if hasattr(v, "value"):
            serializable[k] = {"__enum__": True, "value": v.value,
                               "class": v.__class__.__name__}
        elif isinstance(v, Path):
            serializable[k] = str(v)
        else:
            serializable[k] = v
    try:
        with connect(db_path) as con:
            con.execute(
                "INSERT OR REPLACE INTO scan_cache "
                "(raw_path, mtime, size, metadata, cached_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    str(path), float(mtime), int(size),
                    json.dumps(serializable, default=str),
                    datetime.now(timezone.utc).isoformat(),
                ),
            )
    except sqlite3.Error as e:
        logger.debug("scan_cache write failed for %s: %s", path.name, e)


def _hydrate_cached_metadata(raw: dict) -> dict:
    """Convert the JSON-serialized form from scan_cache back into the
    dict shape that baseline expects (AcquisitionMode enum restored)."""
    from stan.watcher.detector import AcquisitionMode
    out: dict = {}
    for k, v in raw.items():
        if isinstance(v, dict) and v.get("__enum__") and v.get("class") == "AcquisitionMode":
            try:
                out[k] = AcquisitionMode(v["value"])
            except ValueError:
                out[k] = AcquisitionMode.UNKNOWN
        else:
            out[k] = v
    return out


def insert_tic_trace(
    run_id: str,
    rt_min: list[float],
    intensity: list[float],
    db_path: Path | None = None,
    bp_intensity: list[float] | None = None,
) -> None:
    """Store a TIC trace for a run. Local-only — never uploaded to community.

    ``bp_intensity`` (added v0.2.300) is the parallel base-peak
    chromatogram. Bruker reads it for free from the Frames table; Thermo
    leaves it None until the fisher_py path is extended. Stored as a JSON
    array in the same shape as ``intensity`` so the dashboard can swap
    arrays at render time without a separate fetch.
    """
    if db_path is None:
        db_path = get_db_path()

    # Downsample to ~500 points max for storage efficiency
    n = len(rt_min)
    if n > 500:
        step = n // 500
        rt_min = rt_min[::step]
        intensity = intensity[::step]
        if bp_intensity is not None:
            bp_intensity = bp_intensity[::step]

    bp_json = (
        json.dumps([round(v, 0) for v in bp_intensity])
        if bp_intensity is not None and len(bp_intensity) == len(rt_min)
        else None
    )

    with connect(db_path) as con:
        con.execute(
            "INSERT OR REPLACE INTO tic_traces "
            "(run_id, rt_min, intensity, n_frames, bp_intensity) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                run_id,
                json.dumps([round(r, 3) for r in rt_min]),
                json.dumps([round(v, 0) for v in intensity]),
                n,
                bp_json,
            ),
        )


def update_peg_result(
    run_id: str,
    peg_score: float,
    peg_n_ions_detected: int,
    peg_intensity_pct: float,
    peg_class: str,
    db_path: Path | None = None,
    table: str = "runs",
) -> bool:
    """Write a PEG detection result onto an existing row.

    Args:
        table: "runs" or "sample_health" — both tables have the
            same peg_* columns, so one helper covers both write paths.

    Returns True if the row was updated, False if no such id exists.
    """
    if db_path is None:
        db_path = get_db_path()
    if table not in ("runs", "sample_health"):
        raise ValueError(f"table must be 'runs' or 'sample_health', got {table!r}")
    # PG mode: the row lives in the central store, not the local SQLite
    # file, so the SQLite UPDATE below would match zero rows and silently
    # throw the result away. Only `runs` is mirrored to PG; sample_health
    # stays SQLite-local.
    from stan.db_pg import update_peg_result_pg, use_pg
    if use_pg() and table == "runs":
        return update_peg_result_pg(
            run_id=run_id,
            peg_score=peg_score,
            peg_n_ions_detected=peg_n_ions_detected,
            peg_intensity_pct=peg_intensity_pct,
            peg_class=peg_class,
        )
    with connect(db_path) as con:
        cur = con.execute(
            f"UPDATE {table} SET peg_score = ?, peg_n_ions_detected = ?, "
            f"peg_intensity_pct = ?, peg_class = ? WHERE id = ?",
            (peg_score, peg_n_ions_detected, peg_intensity_pct, peg_class, run_id),
        )
        return cur.rowcount > 0


def update_drift_result(
    run_id: str,
    drift_coverage: float,
    drift_median_im: float,
    drift_p90_abs_im: float,
    drift_class: str,
    db_path: Path | None = None,
    table: str = "runs",
) -> bool:
    """Write a DIA window drift detection result.

    Args:
        table: "runs" or "sample_health" — shared column schema.

    Returns True if the row was updated, False if no such id exists.
    """
    if db_path is None:
        db_path = get_db_path()
    if table not in ("runs", "sample_health"):
        raise ValueError(f"table must be 'runs' or 'sample_health', got {table!r}")
    # PG mode: see update_peg_result — same reason.
    from stan.db_pg import update_drift_result_pg, use_pg
    if use_pg() and table == "runs":
        return update_drift_result_pg(
            run_id=run_id,
            drift_coverage=drift_coverage,
            drift_median_im=drift_median_im,
            drift_p90_abs_im=drift_p90_abs_im,
            drift_class=drift_class,
        )
    with connect(db_path) as con:
        cur = con.execute(
            f"UPDATE {table} SET drift_coverage = ?, drift_median_im = ?, "
            f"drift_p90_abs_im = ?, drift_class = ? WHERE id = ?",
            (drift_coverage, drift_median_im, drift_p90_abs_im, drift_class, run_id),
        )
        return cur.rowcount > 0


def insert_peg_ion_hits(
    run_id: str,
    matches: "list",
    table: str = "runs",
    db_path: Path | None = None,
) -> int:
    """Store the per-ion PEG breakdown for a run.

    ``matches`` is the PegResult.matches list from
    stan.metrics.peg.detect_peg_in_spectra — one entry per (peak, scan)
    match. We dedup to one row per (repeat_n, adduct, charge) using the
    highest-intensity match per ion so the DB doesn't bloat with one
    row per scan (a 30-ion detection across 80 scans would otherwise
    write 2400 rows; dedup gives ~30).

    Args:
        run_id: id in ``runs`` or ``sample_health`` depending on ``table``.
        matches: list of PegMatch dataclasses (duck-typed — anything
            with ``.ion.n``, ``.ion.adduct``, ``.ion.charge``,
            ``.observed_mz``, ``.intensity``, ``.ppm_error`` works).
        table: "runs" or "sample_health" — passed through to the
            ``source`` column so the API can join back to the parent row.

    Returns number of rows written.
    """
    if db_path is None:
        db_path = get_db_path()
    if table not in ("runs", "sample_health"):
        raise ValueError(f"table must be 'runs' or 'sample_health', got {table!r}")

    # Dedup by ion identity, keeping the highest-intensity observation.
    best_per_ion: dict[tuple[int, str, int], tuple[float, float, float]] = {}
    for m in matches or []:
        try:
            key = (int(m.ion.n), str(m.ion.adduct), int(m.ion.charge))
        except AttributeError:
            continue
        intensity = float(m.intensity)
        prev = best_per_ion.get(key)
        if prev is None or intensity > prev[0]:
            best_per_ion[key] = (intensity, float(m.observed_mz), float(m.ppm_error))

    if not best_per_ion:
        return 0

    rows = [
        (run_id, table, mz, intensity, adduct, n, charge, ppm)
        for (n, adduct, charge), (intensity, mz, ppm) in best_per_ion.items()
    ]
    # PG mode: the parent run lives centrally, so the breakdown must too or
    # the dashboard modal has nothing to draw. Dedup above is shared, so both
    # backends store identical rows.
    from stan.db_pg import insert_peg_ion_hits_pg, use_pg
    if use_pg() and table == "runs":
        return insert_peg_ion_hits_pg(run_id, rows, source=table)
    with connect(db_path) as con:
        # Clear any prior hits for this (run_id, source) so re-runs
        # (e.g. backfill-peg --force) replace rather than accumulate.
        con.execute(
            "DELETE FROM peg_ion_hits WHERE run_id = ? AND source = ?",
            (run_id, table),
        )
        con.executemany(
            "INSERT OR REPLACE INTO peg_ion_hits "
            "(run_id, source, mz, observed_intensity, adduct, repeat_n, charge, ppm_error) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
        return len(rows)


def get_detail_summary(
    run_id: str,
    table: str = "runs",
    cols: "tuple[str, ...]" = (),
    db_path: Path | None = None,
) -> dict:
    """Fetch a handful of scalar columns from ``runs``/``sample_health``.

    Backs the badge line above the PEG and drift detail charts ("score 62
    -- 14 ions detected"). The dashboard used to open sqlite3 directly for
    this, which meant those two endpoints kept reading SQLite even after
    everything around them moved to PG -- the chart would render with an
    empty summary. Routed through here so both backends answer it.

    ``table`` must be validated by the caller: it is interpolated into the
    SQL, not bound.
    """
    if table not in ("runs", "sample_health"):
        raise ValueError(f"table must be 'runs' or 'sample_health', got {table!r}")
    if not cols:
        return {}
    if db_path is None:
        db_path = get_db_path()

    from stan.db_pg import get_detail_summary_pg, use_pg
    if use_pg():
        return get_detail_summary_pg(run_id, table, cols)

    if not db_path.exists():
        return {}
    try:
        with connect(db_path) as con:
            con.row_factory = sqlite3.Row
            row = con.execute(
                f"SELECT {', '.join(cols)} FROM {table} WHERE id = ?", (run_id,),
            ).fetchone()
    except sqlite3.OperationalError as e:
        logger.warning("get_detail_summary(%s): %s", table, e)
        return {}
    return dict(row) if row else {}


def get_peg_ion_hits(
    run_id: str,
    table: str = "runs",
    db_path: Path | None = None,
) -> list[dict]:
    """Return all PEG ion hits for a run, sorted by m/z."""
    if db_path is None:
        db_path = get_db_path()
    from stan.db_pg import get_peg_ion_hits_pg, use_pg
    if use_pg():
        return get_peg_ion_hits_pg(run_id, source=table)
    with connect(db_path) as con:
        con.row_factory = sqlite3.Row
        try:
            return [
                dict(r) for r in con.execute(
                    "SELECT mz, observed_intensity, adduct, repeat_n, charge, ppm_error "
                    "FROM peg_ion_hits WHERE run_id = ? AND source = ? ORDER BY mz ASC",
                    (run_id, table),
                ).fetchall()
            ]
        except sqlite3.OperationalError:
            return []


# ── PEG Watch readers (v1.2.0) ──────────────────────────────────────────
# The PEG tab (/api/peg/overview) and the PEG share client (`stan peg-sync`)
# read through these. Every one applies the same filter (spec 4.1):
#
#   * a REAL measurement -- peg_score and peg_intensity_pct non-NULL and
#     peg_class one of clean/trace/moderate/heavy. 'unknown' is the pipeline's
#     failure sentinel, stored with score 0.0, i.e. exactly a clean run's
#     score; a reader that forgets the class check counts failed reads clean.
#   * QC only -- hidden = 0, run_date after 2015 (PG holds a 1980-01-02 row),
#     and no blank/wash names (the submit-all regex, via
#     stan.metrics.peg_trends.is_blank_or_wash).
#   * not a failed acquisition -- 0 precursors AND 0 PEG ions AND exactly 0 %
#     is what detect_peg_in_spectra answers when it summed no MS1 at all, and
#     it classifies 'clean' (peg_trends.is_failed_acquisition).
#   * one row per acquisition -- the same raw file sits in runs up to five
#     times with different PEG readings; peg_trends.pick_canonical keeps one,
#     the copy stan.db_pg's DISTINCT ON keeps on PG. An acquisition is
#     (instrument, basename(run_name), UTC second) -- exactly what the share
#     client's run_key hashes, so the tab and the board count the same runs.
#
# SQLite stores run_date as TEXT with whatever offset the acquisition PC wrote,
# so the date floor and every date bucket are computed after parsing to UTC in
# Python; PG does the same in SQL with AT TIME ZONE 'UTC'. Run names are read
# only to filter blanks and are stripped before a row leaves this module,
# except from get_peg_share_rows, whose client needs them to hash a run key.

def _peg_real_qc_sqlite(alias: str = "") -> str:
    """The SQL half of the PEG filter for SQLite (dates are checked in Python)."""
    p = f"{alias}." if alias else ""
    return (
        f"COALESCE({p}hidden, 0) = 0 "
        f"AND {p}peg_score IS NOT NULL AND {p}peg_intensity_pct IS NOT NULL "
        f"AND COALESCE({p}peg_class, '') IN ('clean', 'trace', 'moderate', 'heavy') "
        f"AND NOT (COALESCE({p}n_precursors, -1) = 0 "
        f"AND COALESCE({p}peg_n_ions_detected, -1) = 0 AND {p}peg_intensity_pct = 0)"
    )


def _sqlite_runs_columns(db_path: Path | None) -> set[str]:
    """Columns of ``runs`` in this SQLite file; empty when there is no file.

    A lock or I/O error is raised, not read as "no columns": answered as a
    missing ``stan_version``, one read would rank copies without it and the
    PEG tab would cache a different pick for ten minutes.
    """
    if db_path is None:
        db_path = get_db_path()
    if not db_path.exists():
        return set()
    with connect(db_path) as con:
        return {row[1] for row in con.execute("PRAGMA table_info(runs)")}


def _peg_identity_cols(db_path: Path | None) -> str:
    """Columns every SQLite PEG reader selects so ``pick_canonical`` can rank copies.

    ``stan_version`` arrived by migration (v0.2.219), so a file that was never
    migrated lacks it; selected blind, "no such column" turned the whole
    reader into "no PEG here". Without it every copy ranks as unversioned and
    hits then ``id`` still decide.
    """
    version = ("stan_version" if "stan_version" in _sqlite_runs_columns(db_path)
               else "NULL AS stan_version")
    return f"id, instrument, run_name, run_date, {version}"


def _sqlite_peg_rows(sql: str, params, db_path: Path | None, who: str) -> list[dict]:
    """Run one read-only PEG query on SQLite; [] if the DB or table is absent.

    Only a missing table or column means "no PEG here". Anything else -- a
    lock held past the busy timeout, SQLITE_IOERR on network storage -- is
    raised: answered as [], it rendered "no PEG measured" and the endpoint
    cached that for ten minutes after the lock cleared.
    """
    if db_path is None:
        db_path = get_db_path()
    if not db_path.exists():
        return []
    try:
        with connect(db_path) as con:
            con.row_factory = sqlite3.Row
            return [dict(r) for r in con.execute(sql, params).fetchall()]
    except sqlite3.OperationalError as e:
        msg = str(e).lower()
        if "no such table" in msg or "no such column" in msg:
            logger.warning("%s: %s (db=%s)", who, e, db_path)
            return []
        raise


def _sqlite_peg_hit_run_ids(db_path: Path | None) -> set:
    """Ids of runs whose PEG ion ladder was stored (``peg_ion_hits``, source 'runs')."""
    rows = _sqlite_peg_rows(
        "SELECT DISTINCT run_id FROM peg_ion_hits WHERE source = 'runs'",
        (), db_path, "peg hit run ids",
    )
    return {r["run_id"] for r in rows}


#: What ``pick_canonical`` ranked copies by. Stripped from every reader's
#: rows except the share reader's, whose client ranks by the same keys.
_PEG_RANK_KEYS = ("id", "stan_version", "has_hits")


def _finish_peg_rows(rows, keep_name: bool = False, hit_ids: set | None = None,
                     keep: tuple[str, ...] = ()) -> list[dict]:
    """The Python half of the PEG filter, shared by both backends.

    Drops blanks/washes, anything not a real measurement, failed
    acquisitions, and anything undated or dated before 2015; stamps
    ``run_date_utc`` in the shared-record format. With ``hit_ids`` (the
    SQLite path) it also sets ``has_hits`` and keeps one row per
    acquisition (``pick_canonical``); PG rows arrive already de-duplicated
    by ``DISTINCT ON``. Strips ``run_name`` unless ``keep_name``, in which
    case ``run_date`` is also set to that UTC string for the share client,
    and strips the ranking columns (``id``, ``stan_version``, ``has_hits``)
    except those named in ``keep``. Returns rows oldest first, ties in a
    fixed order, so which of two same-second runs comes first never
    depends on how the store happened to return them.
    """
    from stan.metrics.peg_trends import (
        MIN_RUN_DATE, is_blank_or_wash, is_failed_acquisition, is_real_peg,
        parse_utc, pick_canonical, utc_iso,
    )

    out: list[dict] = []
    for r in rows:
        d = dict(r)
        if is_blank_or_wash(d.get("run_name")):
            continue
        if not is_real_peg(d.get("peg_score"), d.get("peg_intensity_pct"),
                           d.get("peg_class")):
            continue
        if is_failed_acquisition(d.get("n_precursors"), d.get("peg_n_ions_detected"),
                                 d.get("peg_intensity_pct")):
            continue
        t = parse_utc(d.pop("run_date_utc", None) or d.get("run_date"))
        if t is None or t <= MIN_RUN_DATE:
            continue
        d["run_date_utc"] = utc_iso(t)
        if hit_ids is not None:
            d["has_hits"] = d.get("id") in hit_ids
        out.append(d)
    if hit_ids is not None:
        out = pick_canonical(out)
    out.sort(key=lambda x: (x["run_date_utc"], str(x.get("instrument") or ""),
                            str(x.get("run_name") or "")))
    for d in out:
        for k in _PEG_RANK_KEYS:
            if k not in keep:
                d.pop(k, None)
        if keep_name:
            d["run_date"] = d["run_date_utc"]
        else:
            d.pop("run_name", None)
            d.pop("run_date", None)
    return out


def get_peg_runs(instrument: str | None = None, db_path: Path | None = None) -> list[dict]:
    """Real-PEG QC runs for the PEG tab, oldest first. Never returns names.

    Args:
        instrument: Only this instrument; None for all.
        db_path: Optional override for the SQLite path.

    Returns:
        Dicts with ``run_date_utc`` (``YYYY-MM-DDTHH:MM:SSZ``), ``spd``,
        ``peg_score``, ``peg_intensity_pct``, ``peg_n_ions_detected``,
        ``peg_class``, ``n_precursors``, ``mode``, ``lc_system``,
        ``instrument`` and ``has_hits`` (its ion ladder was stored), one per
        acquisition.
    """
    from stan.db_pg import get_peg_runs_pg, use_pg
    if use_pg():
        return _finish_peg_rows(get_peg_runs_pg(instrument), keep=("has_hits",))

    sql = (
        f"SELECT {_peg_identity_cols(db_path)}, spd, peg_score, peg_intensity_pct, "
        "peg_n_ions_detected, peg_class, n_precursors, mode, lc_system "
        f"FROM runs WHERE {_peg_real_qc_sqlite()}"
    )
    params: list = []
    if instrument:
        sql += " AND instrument = ?"
        params.append(instrument)
    rows = _sqlite_peg_rows(sql, params, db_path, "get_peg_runs")
    return _finish_peg_rows(rows, hit_ids=_sqlite_peg_hit_run_ids(db_path),
                            keep=("has_hits",))


def get_peg_instruments(db_path: Path | None = None) -> list[dict]:
    """Instruments with real-PEG QC runs: ``[{instrument, n_runs, evosep}]``.

    Most runs first -- the PEG tab's default instrument is the first entry.
    ``evosep`` is True when Evosep is the most common LC on those runs.
    """
    from collections import Counter

    from stan.db_pg import get_peg_instrument_counts_pg, use_pg
    from stan.metrics.peg_trends import PG_BLANK_WASH_REGEX, instruments_from_counts
    if use_pg():
        return instruments_from_counts(get_peg_instrument_counts_pg(PG_BLANK_WASH_REGEX))

    rows = _sqlite_peg_rows(
        f"SELECT {_peg_identity_cols(db_path)}, lc_system, peg_score, peg_intensity_pct, "
        "peg_n_ions_detected, peg_class, n_precursors FROM runs "
        f"WHERE {_peg_real_qc_sqlite()}", (), db_path, "get_peg_instruments",
    )
    counts = Counter((r["instrument"], r.get("lc_system") or "")
                     for r in _finish_peg_rows(
                         rows, hit_ids=_sqlite_peg_hit_run_ids(db_path)))
    return instruments_from_counts((i, lc, n) for (i, lc), n in counts.items())


def get_peg_ladder_month_counts(
    instrument: str, db_path: Path | None = None,
) -> list[tuple[str, int, str, int]]:
    """Runs per (UTC month, oligomer n, adduct) in which that PEG ion fired.

    Joins ``peg_ion_hits`` (``source='runs'``) to its QC run, under the same
    real-PEG + QC filter and the same one-row-per-acquisition choice as
    ``get_peg_runs``, so the ladder's numerator and the monthly run count it
    is divided by describe the same runs. Counts distinct runs, not hits.
    Sorted by month, n, adduct.
    """
    from stan.db_pg import get_peg_ladder_month_counts_pg, use_pg
    from stan.metrics.peg_trends import PG_BLANK_WASH_REGEX
    if use_pg():
        return get_peg_ladder_month_counts_pg(instrument, PG_BLANK_WASH_REGEX)

    runs = _sqlite_peg_rows(
        f"SELECT {_peg_identity_cols(db_path)}, peg_score, peg_intensity_pct, "
        "peg_n_ions_detected, peg_class, n_precursors "
        f"FROM runs WHERE instrument = ? AND {_peg_real_qc_sqlite()}",
        (instrument,), db_path, "get_peg_ladder_month_counts",
    )
    month_of = {r["id"]: r["run_date_utc"][:7]
                for r in _finish_peg_rows(runs, hit_ids=_sqlite_peg_hit_run_ids(db_path),
                                          keep=("id",))}
    hits = _sqlite_peg_rows(
        "SELECT h.run_id, h.repeat_n, h.adduct "
        "FROM peg_ion_hits h JOIN runs r ON r.id = h.run_id "
        "WHERE h.source = 'runs' AND r.instrument = ?",
        (instrument,), db_path, "get_peg_ladder_month_counts",
    )
    runs_by_key: dict[tuple[str, int, str], set] = {}
    for h in hits:
        month = month_of.get(h["run_id"])
        if month is None:       # not a kept QC run: filtered, or a dropped copy
            continue
        runs_by_key.setdefault((month, int(h["repeat_n"]), h["adduct"]), set()).add(
            h["run_id"])
    return sorted((m, n, a, len(ids)) for (m, n, a), ids in runs_by_key.items())


def get_column_change_events(
    instrument: str, db_path: Path | None = None,
) -> list[tuple[str, str | None]]:
    """``(event_date, column_model)`` for an instrument's logged column changes.

    Oldest first. Only the date and the column model: notes and operator are
    free text that can name people and customers, and the PEG tab is public.
    """
    from stan.db_pg import get_column_change_events_pg, use_pg
    if use_pg():
        return get_column_change_events_pg(instrument)
    rows = _sqlite_peg_rows(
        "SELECT event_date, column_model FROM maintenance_events "
        "WHERE instrument = ? AND event_type = 'column_change' "
        "ORDER BY event_date ASC",
        (instrument,), db_path, "get_column_change_events",
    )
    return [(r["event_date"], r.get("column_model")) for r in rows]


def get_peg_share_rows(db_path: Path | None = None) -> list[dict]:
    """Every real-PEG QC run, any LC, for the PEG share client.

    The one PEG reader that returns ``run_name``: the client hashes it into
    ``run_key`` and must never send it. Rows with an empty ``lc_system`` are
    returned as they are; mapping and dropping LCs is the client's call.
    One row per acquisition, the same copy the PEG tab counts, in a fixed
    order: which reading of a duplicated raw file gets shared must not
    change between syncs, or the relay sees a "changed" record and the
    public value flips.

    Also returns the keys the copy was chosen by (``has_hits``,
    ``stan_version``, ``id``): the client ranks by the same
    ``peg_trends.canonical_rank`` as a second line of defence, and a rank
    with no keys to read would fall back to comparing records. None of them
    is sent.

    Returns:
        Dicts with ``run_name``, ``instrument``, ``run_date`` and
        ``run_date_utc`` (both ``YYYY-MM-DDTHH:MM:SSZ``, identical on either
        backend), ``spd``, ``mode``, ``amount_ng``, ``lc_system``, the four
        PEG fields, ``has_hits``, ``stan_version`` (None where the store has
        no such column), ``id``, and ``sample_type`` when ``runs`` has it.
    """
    from stan.db_pg import get_peg_share_rows_pg, use_pg
    if use_pg():
        return _finish_peg_rows(get_peg_share_rows_pg(), keep_name=True,
                                keep=_PEG_RANK_KEYS)

    extra = ", sample_type" if "sample_type" in _sqlite_runs_columns(db_path) else ""
    rows = _sqlite_peg_rows(
        f"SELECT {_peg_identity_cols(db_path)}, spd, mode, amount_ng, lc_system, "
        f"peg_score, peg_intensity_pct, peg_n_ions_detected, peg_class{extra} "
        f"FROM runs WHERE {_peg_real_qc_sqlite()}",
        (), db_path, "get_peg_share_rows",
    )
    return _finish_peg_rows(rows, keep_name=True, hit_ids=_sqlite_peg_hit_run_ids(db_path),
                            keep=_PEG_RANK_KEYS)


def get_peg_lab_lc_summary(as_of=None, db_path: Path | None = None) -> list[dict]:
    """PEG share per instrument, with its LC, for the "Evosep vs other LC" panel.

    One row per instrument with any real PEG: ``instrument, lc_system,
    n_90d, median_90d, clean_rate_90d, n_365d, median_365d, weekly`` (26
    medians over trailing 7-day buckets, oldest first, the last ending with
    ``as_of`` -- the relay's lc-compare buckets, so both sparklines in the
    panel mean the same week). Aggregated in SQL on PG
    (``percentile_cont``) so the payload is a few numbers per instrument.

    Args:
        as_of: UTC ``date`` the windows end on; today (UTC) when None.
        db_path: Optional override for the SQLite path.
    """
    from stan.db_pg import get_peg_lab_lc_summary_pg, use_pg
    from stan.metrics.peg_trends import PG_BLANK_WASH_REGEX, lab_lc_summary

    if as_of is None:
        as_of = datetime.now(timezone.utc).date()
    if use_pg():
        return get_peg_lab_lc_summary_pg(as_of, PG_BLANK_WASH_REGEX)
    rows = _sqlite_peg_rows(
        f"SELECT {_peg_identity_cols(db_path)}, lc_system, peg_score, peg_intensity_pct, "
        "peg_n_ions_detected, peg_class, n_precursors FROM runs "
        f"WHERE {_peg_real_qc_sqlite()}", (), db_path, "get_peg_lab_lc_summary",
    )
    return lab_lc_summary(
        _finish_peg_rows(rows, hit_ids=_sqlite_peg_hit_run_ids(db_path)), as_of)


def insert_drift_window_centroids(
    run_id: str,
    per_window: "list",
    table: str = "runs",
    db_path: Path | None = None,
) -> int:
    """Store the per-window drift breakdown for a run.

    ``per_window`` is the DriftResult.per_window list from
    stan.metrics.window_drift.detect_window_drift — one entry per
    sub-window. Idempotent: replaces any prior rows for this
    (run_id, source) pair so --force backfills get a clean write.

    Returns number of rows written.
    """
    if db_path is None:
        db_path = get_db_path()
    if table not in ("runs", "sample_health"):
        raise ValueError(f"table must be 'runs' or 'sample_health', got {table!r}")

    rows = []
    for idx, w in enumerate(per_window or []):
        try:
            mz_low, mz_high = float(w.mz_range[0]), float(w.mz_range[1])
            im_low, im_high = float(w.im_range[0]), float(w.im_range[1])
            # v0.2.182: default True for dataclasses without the flag
            in_zone = int(bool(getattr(w, "in_peptide_zone", True)))
            rows.append((
                run_id, table, idx, mz_low, mz_high, im_low, im_high,
                float(w.im_center), float(w.im_mode),
                float(w.drift_im), float(w.coverage), in_zone,
            ))
        except (AttributeError, TypeError, ValueError):
            continue

    if not rows:
        return 0

    # PG mode: see insert_peg_ion_hits — the breakdown follows the run.
    from stan.db_pg import insert_drift_window_centroids_pg, use_pg
    if use_pg() and table == "runs":
        return insert_drift_window_centroids_pg(run_id, rows, source=table)
    with connect(db_path) as con:
        # v0.2.182 migration: add in_peptide_zone column to legacy DBs
        # where the CREATE TABLE IF NOT EXISTS didn't include it.
        try:
            cols = {r[1] for r in con.execute(
                "PRAGMA table_info(drift_window_centroids)"
            ).fetchall()}
            if "in_peptide_zone" not in cols:
                con.execute(
                    "ALTER TABLE drift_window_centroids "
                    "ADD COLUMN in_peptide_zone INTEGER DEFAULT 1"
                )
        except sqlite3.OperationalError:
            pass
        con.execute(
            "DELETE FROM drift_window_centroids WHERE run_id = ? AND source = ?",
            (run_id, table),
        )
        con.executemany(
            "INSERT OR REPLACE INTO drift_window_centroids "
            "(run_id, source, window_idx, mz_low, mz_high, im_low, im_high, "
            "im_center, im_mode, drift_im, coverage, in_peptide_zone) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            rows,
        )
        return len(rows)


def get_drift_window_centroids(
    run_id: str,
    table: str = "runs",
    db_path: Path | None = None,
) -> list[dict]:
    """Return all drift windows for a run, sorted by window index."""
    if db_path is None:
        db_path = get_db_path()
    from stan.db_pg import get_drift_window_centroids_pg, use_pg
    if use_pg():
        return get_drift_window_centroids_pg(run_id, source=table)
    with connect(db_path) as con:
        con.row_factory = sqlite3.Row
        # v0.2.182: defensively check for in_peptide_zone column so
        # read-only legacy DBs (pre-migration) still return sensible
        # data. Any missing column → treat as True (the old behaviour).
        cols: set[str] = set()
        try:
            cols = {r[1] for r in con.execute(
                "PRAGMA table_info(drift_window_centroids)"
            ).fetchall()}
        except sqlite3.OperationalError:
            return []
        has_zone = "in_peptide_zone" in cols
        select_cols = (
            "window_idx, mz_low, mz_high, im_low, im_high, "
            "im_center, im_mode, drift_im, coverage" +
            (", in_peptide_zone" if has_zone else "")
        )
        try:
            rows = [dict(r) for r in con.execute(
                f"SELECT {select_cols} "
                f"FROM drift_window_centroids WHERE run_id = ? AND source = ? "
                f"ORDER BY window_idx ASC",
                (run_id, table),
            ).fetchall()]
        except sqlite3.OperationalError:
            return []
        # Normalize so API callers always see an int 0/1 on the key.
        for r in rows:
            r["in_peptide_zone"] = int(r.get("in_peptide_zone", 1) or 0)
        return rows


def insert_drift_peak_cloud(
    run_id: str,
    mz: "list[float]",
    im: "list[float]",
    log_intensity: "list[float]",
    table: str = "runs",
    db_path: Path | None = None,
) -> int:
    """Store the downsampled MS1 peak cloud for the drift detail view.

    Caller is responsible for downsampling to a reasonable point count
    (~5000) and taking log10(intensity) before storing. Same split-
    source pattern as peg_ion_hits / drift_window_centroids.
    Idempotent: REPLACE semantics so --force backfill gets a clean write.
    """
    if db_path is None:
        db_path = get_db_path()
    if table not in ("runs", "sample_health"):
        raise ValueError(f"table must be 'runs' or 'sample_health', got {table!r}")

    n = min(len(mz), len(im), len(log_intensity))
    if n == 0:
        return 0

    import json as _json
    mz_json = _json.dumps([round(float(x), 4) for x in mz[:n]])
    im_json = _json.dumps([round(float(x), 4) for x in im[:n]])
    li_json = _json.dumps([round(float(x), 3) for x in log_intensity[:n]])

    # PG mode: see insert_peg_ion_hits — the ion cloud follows the run.
    from stan.db_pg import insert_drift_peak_cloud_pg, use_pg
    if use_pg() and table == "runs":
        return insert_drift_peak_cloud_pg(
            run_id, mz_json, im_json, li_json, n, source=table,
        )
    with connect(db_path) as con:
        con.execute(
            "INSERT OR REPLACE INTO drift_peak_clouds "
            "(run_id, source, mz, im, log_intensity, n_points) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (
                run_id, table, mz_json, im_json, li_json, n,
            ),
        )
    return n


def get_drift_peak_cloud(
    run_id: str,
    table: str = "runs",
    db_path: Path | None = None,
) -> dict | None:
    """Return the stored cloud as {mz, im, log_intensity, n_points} dict.
    Returns None if no cloud exists for this run."""
    if db_path is None:
        db_path = get_db_path()
    from stan.db_pg import get_drift_peak_cloud_pg, use_pg
    if use_pg():
        return get_drift_peak_cloud_pg(run_id, source=table)
    import json as _json
    with connect(db_path) as con:
        try:
            row = con.execute(
                "SELECT mz, im, log_intensity, n_points "
                "FROM drift_peak_clouds WHERE run_id = ? AND source = ?",
                (run_id, table),
            ).fetchone()
        except sqlite3.OperationalError:
            return None
    if row is None:
        return None
    return {
        "mz": _json.loads(row[0]),
        "im": _json.loads(row[1]),
        "log_intensity": _json.loads(row[2]),
        "n_points": row[3],
    }


def insert_feature_cloud(
    run_id: str,
    mz: "list[float]",
    mobility: "list[float]",
    rt: "list[float]",
    charge: "list[int]",
    intensity: "list[float]",
    n_total: int = 0,
    features_path: str = "",
    table: str = "runs",
    db_path: Path | None = None,
) -> int:
    """Store a charge-labeled 4DFF ion cloud for one run.

    All five arrays must be the same length; caller downsamples (see
    ``stan.metrics.feature_cloud.extract_feature_cloud``). Routes to PG
    when the central backend is active, exactly like
    ``insert_drift_peak_cloud``. Idempotent — REPLACE/upsert semantics
    so ``--force`` re-backfills overwrite cleanly.

    Returns the number of points written.
    """
    import json as _json
    from datetime import datetime, timezone

    n = len(mz)
    if not (n == len(mobility) == len(rt) == len(charge) == len(intensity)):
        raise ValueError(
            "feature cloud arrays must be equal length: "
            f"mz={len(mz)} mobility={len(mobility)} rt={len(rt)} "
            f"charge={len(charge)} intensity={len(intensity)}"
        )
    if n == 0:
        return 0

    mz_json = _json.dumps(mz)
    mob_json = _json.dumps(mobility)
    rt_json = _json.dumps(rt)
    charge_json = _json.dumps([int(z) for z in charge])
    int_json = _json.dumps(intensity)
    created = datetime.now(timezone.utc).isoformat(timespec="seconds")

    from stan.db_pg import insert_feature_cloud_pg, use_pg
    if use_pg():
        return insert_feature_cloud_pg(
            run_id=run_id, mz_json=mz_json, mobility_json=mob_json,
            rt_json=rt_json, charge_json=charge_json,
            intensity_json=int_json, n_points=n, n_total=int(n_total or n),
            features_path=features_path, source=table,
        )

    if db_path is None:
        db_path = get_db_path()
    with connect(db_path) as con:
        con.execute(
            "INSERT OR REPLACE INTO feature_clouds "
            "(run_id, source, mz, mobility, rt, charge, intensity, "
            " n_points, n_total, features_path, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (
                run_id, table, mz_json, mob_json, rt_json, charge_json,
                int_json, n, int(n_total or n), features_path, created,
            ),
        )
    return n


def get_feature_cloud(
    run_id: str,
    table: str = "runs",
    db_path: Path | None = None,
) -> dict | None:
    """Return the stored 4DFF ion cloud, or None when absent.

    Shape mirrors the ``/api/runs/{id}/features-by-charge`` payload's
    needs: parallel arrays plus the provenance counters. A missing
    ``feature_clouds`` table (pre-migration DB) reads as None rather
    than raising, so an older dashboard keeps serving the rest of the
    drift modal.
    """
    from stan.db_pg import get_feature_cloud_pg, use_pg
    if use_pg():
        return get_feature_cloud_pg(run_id, source=table)

    if db_path is None:
        db_path = get_db_path()
    import json as _json
    with connect(db_path) as con:
        try:
            row = con.execute(
                "SELECT mz, mobility, rt, charge, intensity, n_points, "
                "n_total, features_path FROM feature_clouds "
                "WHERE run_id = ? AND source = ?",
                (run_id, table),
            ).fetchone()
        except sqlite3.OperationalError:
            return None
    if row is None:
        return None
    return {
        "mz": _json.loads(row[0]),
        "mobility": _json.loads(row[1]),
        "rt": _json.loads(row[2]),
        "charge": _json.loads(row[3]),
        "intensity": _json.loads(row[4]),
        "n_points": row[5],
        "n_total": row[6],
        "features_path": row[7] or "",
    }


@with_sqlite_retry
def insert_health_tic_trace(
    health_id: str,
    rt_min: list[float],
    intensity: list[float],
    db_path: Path | None = None,
    bp_intensity: list[float] | None = None,
) -> None:
    """Store a TIC trace for a sample_health row.

    Mirrors `insert_tic_trace` but writes to `health_tic_traces` instead.
    Same downsampling cap (~500 points) so the API + frontend can treat
    QC and non-QC traces interchangeably. ``bp_intensity`` (added v0.2.300)
    is the parallel BPC array; populated for Bruker, None for Thermo
    until that path is added.
    """
    if db_path is None:
        db_path = get_db_path()

    n = len(rt_min)
    if n > 500:
        step = n // 500
        rt_min = rt_min[::step]
        intensity = intensity[::step]
        if bp_intensity is not None:
            bp_intensity = bp_intensity[::step]

    bp_json = (
        json.dumps([round(v, 0) for v in bp_intensity])
        if bp_intensity is not None and len(bp_intensity) == len(rt_min)
        else None
    )

    rt_json = json.dumps([round(r, 3) for r in rt_min])
    int_json = json.dumps([round(v, 0) for v in intensity])

    # PG mode: follows sample_health, whose row this trace hangs off.
    from stan.db_pg import insert_health_tic_trace_pg, use_pg
    if use_pg():
        return insert_health_tic_trace_pg(
            health_id, rt_json, int_json, n, bp_json)

    with connect(db_path) as con:
        con.execute(
            "INSERT OR REPLACE INTO health_tic_traces "
            "(health_id, rt_min, intensity, n_frames, bp_intensity) "
            "VALUES (?, ?, ?, ?, ?)",
            (health_id, rt_json, int_json, n, bp_json),
        )


def run_ids_with_tic(run_ids: list[str], db_path: Path | None = None) -> set[str]:
    """Which of ``run_ids`` have a stored TIC trace, in one query.

    The trace is not on the rows ``get_runs`` returns (SQLite keeps it in
    ``tic_traces``; PG-direct listings drop the heavy columns), so readiness
    checks ask here instead of fetching every trace.
    """
    ids = [str(i) for i in run_ids if i is not None]
    if not ids:
        return set()
    from stan.db_pg import run_ids_with_tic_pg, use_pg
    if use_pg():
        return run_ids_with_tic_pg(ids)
    if db_path is None:
        db_path = get_db_path()
    found: set[str] = set()
    with connect(db_path) as con:
        for i in range(0, len(ids), 500):
            chunk = ids[i:i + 500]
            q = "SELECT DISTINCT run_id FROM tic_traces WHERE run_id IN (%s)" % ",".join("?" * len(chunk))
            found.update(str(r[0]) for r in con.execute(q, chunk).fetchall())
    return found


def get_tic_trace(run_id: str, db_path: Path | None = None) -> dict | None:
    """Fetch a TIC trace for a single run."""
    if db_path is None:
        db_path = get_db_path()

    # PG keeps the trace inline on the run row as JSONB rather than in a
    # side table; get_tic_trace_pg projects it into this same shape.
    from stan.db_pg import get_tic_trace_pg, use_pg
    if use_pg():
        return get_tic_trace_pg(run_id)

    with connect(db_path) as con:
        con.row_factory = sqlite3.Row
        row = con.execute(
            "SELECT * FROM tic_traces WHERE run_id = ?", (run_id,)
        ).fetchone()

    if not row:
        return None
    return {
        "run_id": row["run_id"],
        "rt_min": json.loads(row["rt_min"]),
        "intensity": json.loads(row["intensity"]),
        "n_frames": row["n_frames"],
    }


def get_tic_traces_for_instrument(
    instrument: str,
    limit: int = 20,
    db_path: Path | None = None,
) -> list[dict]:
    """Fetch recent TIC traces for an instrument, joined with run metadata."""
    if db_path is None:
        db_path = get_db_path()

    from stan.db_pg import get_tic_traces_for_instrument_pg, use_pg
    if use_pg():
        return get_tic_traces_for_instrument_pg(instrument, limit=limit)

    with connect(db_path) as con:
        con.row_factory = sqlite3.Row
        rows = con.execute(
            "SELECT t.run_id, t.rt_min, t.intensity, t.n_frames, "
            "r.run_name, r.run_date, r.gate_result "
            "FROM tic_traces t "
            "JOIN runs r ON t.run_id = r.id "
            "WHERE r.instrument = ? "
            "ORDER BY r.run_date DESC LIMIT ?",
            (instrument, limit),
        ).fetchall()

    return [
        {
            "run_id": row["run_id"],
            "rt_min": json.loads(row["rt_min"]),
            "intensity": json.loads(row["intensity"]),
            "n_frames": row["n_frames"],
            "run_name": row["run_name"],
            "run_date": row["run_date"],
            "gate_result": row["gate_result"],
        }
        for row in rows
    ]


def _filter_qc(rows: list[dict]) -> list[dict]:
    """Drop rows whose run_name isn't a QC standard.

    Shared by the SQLite and PG read paths so the two can't drift: both
    over-fetch 3x, then this decides what survives. Keeping one copy is
    the point -- a divergence here would silently change which runs a
    trend line is drawn from depending on the backend.
    """
    from stan.watcher.qc_filter import compile_qc_pattern
    pat = compile_qc_pattern()
    return [
        r for r in rows
        if r.get("run_name") and pat.search(Path(r["run_name"]).stem)
    ]


def spd_usage_by_instrument(
    days: int = 90, db_path: Path | None = None,
) -> dict[str, dict[int, int]]:
    """Count acquisitions per (instrument, SPD) over the last ``days``.

    Unions ``runs`` (QC injections) with ``sample_health`` (everything
    else the watcher saw), because "what gradient does this instrument
    actually run" is answered by the sample load, not by the handful of
    QC injections bracketing it. Rows with a NULL SPD are skipped rather
    than bucketed as zero.

    Returns:
        ``{instrument: {spd: n_acquisitions}}``, empty when nothing
        resolvable is stored.
    """
    from datetime import datetime, timedelta

    from stan.db_pg import spd_usage_by_instrument_pg, use_pg
    cutoff = (datetime.now() - timedelta(days=max(1, days))).strftime("%Y-%m-%d")
    if use_pg():
        return spd_usage_by_instrument_pg(cutoff)

    if db_path is None:
        db_path = get_db_path()
    if not db_path.exists():
        return {}
    sql = (
        "SELECT instrument, spd, COUNT(*) FROM ("
        "  SELECT instrument, spd, run_date FROM runs"
        "   WHERE hidden IS NULL OR hidden = 0"
        "  UNION ALL"
        "  SELECT instrument, spd, run_date FROM sample_health"
        ") WHERE spd IS NOT NULL AND substr(run_date, 1, 10) >= ? "
        "GROUP BY instrument, spd"
    )
    out: dict[str, dict[int, int]] = {}
    try:
        with connect(db_path) as con:
            for inst, spd, n in con.execute(sql, (cutoff,)).fetchall():
                if inst and spd is not None:
                    out.setdefault(inst, {})[int(spd)] = int(n)
    except sqlite3.OperationalError:
        # sample_health.spd predates v1.0.85; fall back to runs alone so
        # a not-yet-migrated DB still gets per-instrument capacities.
        try:
            with connect(db_path) as con:
                rows = con.execute(
                    "SELECT instrument, spd, COUNT(*) FROM runs "
                    "WHERE spd IS NOT NULL AND substr(run_date, 1, 10) >= ? "
                    "AND (hidden IS NULL OR hidden = 0) "
                    "GROUP BY instrument, spd", (cutoff,),
                ).fetchall()
            for inst, spd, n in rows:
                if inst and spd is not None:
                    out.setdefault(inst, {})[int(spd)] = int(n)
        except sqlite3.OperationalError:
            logger.debug("spd_usage_by_instrument unavailable", exc_info=True)
    return out


def get_runs(
    instrument: str | None = None,
    limit: int = 50,
    offset: int = 0,
    db_path: Path | None = None,
    qc_only: bool = False,
    include_hidden: bool = False,
) -> list[dict]:
    """Fetch recent runs from the database.

    Args:
        instrument: Filter by instrument name (None for all).
        limit: Maximum rows to return.
        offset: Pagination offset.
        db_path: Optional override for database path.
        qc_only: Post-filter to rows whose run_name matches the QC
            regex (hel[a5] | qc | std_he). Default False so the DB
            helper stays unsurprising for callers that want raw rows.
            The /api/runs endpoint flips this to True so the dashboard
            never shows legacy non-QC rows that older baseline runs
            polluted the table with.
        include_hidden: When False (default), rows soft-deleted by
            the operator (hidden=1) are excluded. Pass True to see
            every row, e.g. for a "show hidden" admin view.

    Returns:
        List of run dicts ordered by run_date descending.
    """
    if db_path is None:
        db_path = get_db_path()

    # PG mode: the fleet's canonical store answers directly, no SQLite
    # mirror in the loop. Shape is identical -- see stan.db_pg readers.
    from stan.db_pg import get_runs_pg, use_pg
    if use_pg():
        rows = get_runs_pg(
            instrument=instrument, limit=limit, offset=offset,
            qc_only=qc_only, include_hidden=include_hidden,
        )
        # Rows are DESC (newest first), so the head of the list is the
        # newest page -- slice from the front.
        return _filter_qc(rows)[:limit] if qc_only else rows

    # Fresh install or wrong host: no DB yet. Return an empty list
    # instead of crashing the dashboard.
    if not db_path.exists():
        return []

    query = "SELECT * FROM runs"
    params: list = []
    where: list[str] = []

    if instrument:
        where.append("instrument = ?")
        params.append(instrument)
    if not include_hidden:
        # Tolerate older DBs where the column may not be populated.
        where.append("(hidden IS NULL OR hidden = 0)")
    if where:
        query += " WHERE " + " AND ".join(where)

    query += " ORDER BY run_date DESC"
    # When qc-filtering we need to fetch more than `limit` rows and then
    # discard non-QC, otherwise pagination lands on a much smaller page.
    # Factor of 3 is empirically enough on real UC Davis DBs where ~2/3
    # of legacy baseline rows are QC; rare edge cases where this under-
    # shoots just return a shorter page, not an error.
    if qc_only:
        query += " LIMIT ? OFFSET ?"
        params.extend([limit * 3, offset])
    else:
        query += " LIMIT ? OFFSET ?"
        params.extend([limit, offset])

    try:
        with connect(db_path) as con:
            con.row_factory = sqlite3.Row
            rows = con.execute(query, params).fetchall()
    except sqlite3.OperationalError as e:
        logger.warning("get_runs: %s (db=%s)", e, db_path)
        return []

    result = [dict(row) for row in rows]
    if qc_only:
        result = _filter_qc(result)[:limit]
    return result


def get_run(run_id: str, db_path: Path | None = None) -> dict | None:
    """Fetch a single run by ID."""
    if db_path is None:
        db_path = get_db_path()

    from stan.db_pg import get_run_pg, use_pg
    if use_pg():
        return get_run_pg(run_id)

    if not db_path.exists():
        return None

    try:
        with connect(db_path) as con:
            con.row_factory = sqlite3.Row
            row = con.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    except sqlite3.OperationalError as e:
        logger.warning("get_run: %s", e)
        return None

    return dict(row) if row else None


def get_trends(
    instrument: str,
    limit: int = 100,
    db_path: Path | None = None,
    qc_only: bool = False,
    include_hidden: bool = False,
) -> list[dict]:
    """Fetch time-series metrics for trend plots.

    Returns runs ordered by date ascending for charting. The
    /api/trends endpoint passes qc_only=True so trend lines reflect
    only HeLa standard runs — mixing customer samples distorts the
    line. Default False here so the DB helper is unsurprising.
    """
    if db_path is None:
        db_path = get_db_path()

    from stan.db_pg import get_trends_pg, use_pg
    if use_pg():
        rows_pg = get_trends_pg(
            instrument=instrument, limit=limit,
            qc_only=qc_only, include_hidden=include_hidden,
        )
        # Rows are ASC (oldest first), so keep the TAIL after filtering --
        # slicing from the front would chart the oldest QC runs in the
        # fetch window instead of the most recent ones.
        return _filter_qc(rows_pg)[-limit:] if qc_only else rows_pg

    if not db_path.exists():
        return []

    fetch_limit = limit * 3 if qc_only else limit
    # Take the NEWEST `fetch_limit` runs, then hand them back oldest-first
    # for charting. Selecting `ORDER BY run_date ASC LIMIT n` instead pins
    # the trend to the oldest rows in the table -- invisible while the local
    # DB only held an instrument's recent runs, but once it mirrors the
    # fleet's full history (3+ years) every trend tab renders runs from
    # 2023 and the UI's "last month" filter then matches nothing.
    inner = "SELECT * FROM runs WHERE instrument = ?"
    params: list = [instrument]
    if not include_hidden:
        inner += " AND (hidden IS NULL OR hidden = 0)"
    inner += " ORDER BY run_date DESC LIMIT ?"
    params.append(fetch_limit)
    sql = f"SELECT * FROM ({inner}) ORDER BY run_date ASC"
    try:
        with connect(db_path) as con:
            con.row_factory = sqlite3.Row
            rows = con.execute(sql, params).fetchall()
    except sqlite3.OperationalError as e:
        logger.warning("get_trends: %s", e)
        return []

    result = [dict(row) for row in rows]
    if qc_only:
        result = _filter_qc(result)[-limit:]
    return result


def set_run_hidden(
    run_id: str,
    hidden: bool,
    reason: str = "",
    db_path: Path | None = None,
) -> bool:
    """Soft-delete or restore a run in the QC history.

    Returns True if the row was updated, False if no such run_id
    existed. The underlying SQL is INSERT-safe (UPDATE only — never
    creates rows) and is idempotent: calling hide on an already-hidden
    row just refreshes hidden_at and hidden_reason.
    """
    if db_path is None:
        db_path = get_db_path()
    from stan.db_pg import set_run_hidden_pg, use_pg
    if use_pg():
        return set_run_hidden_pg(run_id, hidden, reason=reason)
    if not db_path.exists():
        return False
    now = datetime.now(timezone.utc).isoformat() if hidden else None
    with connect(db_path) as con:
        cur = con.execute(
            "UPDATE runs SET hidden = ?, hidden_reason = ?, hidden_at = ? "
            "WHERE id = ?",
            (1 if hidden else 0, reason or None, now, run_id),
        )
        return cur.rowcount > 0


def mark_submitted(run_id: str, submission_id: str | None, db_path: Path | None = None) -> None:
    """Mark a run as submitted to the community benchmark."""
    if db_path is None:
        db_path = get_db_path()
    from stan.db_pg import mark_submitted_pg, use_pg
    if use_pg():
        mark_submitted_pg(run_id, submission_id)
    else:
        with connect(db_path) as con:
            con.execute(
                "UPDATE runs SET submitted_to_benchmark = 1, "
                "submission_id = COALESCE(?, submission_id) WHERE id = ?",
                (submission_id, run_id),
            )
    logger.info("Run %s marked as submitted (submission %s)", run_id[:8], (submission_id or '')[:8])


# ── High-throughput searches ───────────────────────────────────────
#
# STAN deliberately does NOT record what was searched. FRAN already does:
# `/api/internal/submission/{id}` returns the CoreOmics submission plus every
# search under it, with engine, organism and precursor/protein counts, keyed
# on the same submission number that appears in the raw filenames. A table
# here would be a second copy of that truth, and the copy is the one that
# goes stale. FRAN's own authorization also decides who may see a search --
# something STAN should not be re-implementing or proxying.
#
# So STAN links, and FRAN answers.

FRAN_BASE_URL = "https://fran.stan-proteomics.org"


def fran_submission_url(submission: str | None) -> str | None:
    """FRAN's page for a submission, or None.

    Hash route verified against FRAN's own router (`case 'submission':`),
    not assumed.
    """
    sub = str(submission or "").strip()
    return f"{FRAN_BASE_URL}/#/submission/{sub}" if sub else None


# ── Maintenance events ─────────────────────────────────────────────

EVENT_TYPES = [
    "column_change",   # New LC column installed
    "column_clog",     # Column clogged / overpressure -- a fault, not planned work
    "capillary_change",  # Glass capillary swapped (timsTOF source inlet)
    "emitter_change",  # CaptiveSpray emitter swapped -- a clog suspect in its own right
    "source_clean",    # Ion source cleaned
    "calibration",     # Mass calibration performed
    "pm",              # Scheduled preventive maintenance
    "lc_service",      # LC pump/valve/tubing service
    "downtime",        # Instrument unavailable — spans event_date..end_date
    "other",           # Free-text
]

#: Event types that make the instrument unavailable, i.e. that count against
#: availability rather than merely recording that work happened. Kept
#: separate from EVENT_TYPES so the reliability maths has one definition to
#: read: see the "Community downtime / reliability leaderboard" item in the
#: README (MTBF, availability, recovery time per instrument model).
DOWNTIME_EVENT_TYPES = frozenset({"downtime"})


@lru_cache(maxsize=1)
def _maintenance_columns(_cache_key: str) -> frozenset[str]:
    """Columns actually present on maintenance_events, cached per process.

    Probed rather than assumed because the attribution/downtime columns need
    a migration run by the table owner, and a dashboard must keep working in
    the window before that happens.
    """
    try:
        from stan.db_pg import use_pg
        if use_pg():
            from stan.db_pg import _connect as _pg_connect
            with _pg_connect() as pg, pg.cursor() as cur:
                cur.execute(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'maintenance_events'")
                return frozenset(r[0] for r in cur.fetchall())
        with connect(get_db_path()) as con:
            return frozenset(
                r[1] for r in con.execute("PRAGMA table_info(maintenance_events)"))
    except Exception:
        logger.debug("could not probe maintenance_events columns", exc_info=True)
        return frozenset()


def _event_column_exists(name: str, db_path: Path | None = None) -> bool:
    return name in _maintenance_columns(str(db_path or ""))


def log_event(
    instrument: str,
    event_type: str,
    notes: str = "",
    operator: str = "",
    event_date: str | None = None,
    column_vendor: str | None = None,
    column_model: str | None = None,
    column_serial: str | None = None,
    first_run: str | None = None,
    part_spec: str | None = None,
    end_date: str | None = None,
    created_by: str | None = None,
    share_community: bool = False,
    db_path: Path | None = None,
) -> str:
    """Record a maintenance event for an instrument.

    Args:
        instrument: Instrument name (must match instruments.yml).
        event_type: One of EVENT_TYPES.
        notes: Free-text description.
        operator: Who performed the maintenance.
        event_date: ISO 8601. Defaults to now.
        column_vendor/model/serial: For column_change events.
        first_run: For column_change events -- the first run acquired on the
            new column, as a run name or injection number. Lets the Evosep
            column-health analysis anchor the swap to an exact run instead of
            inferring it from the pressure series, which is unreliable.

    Returns:
        Event ID.
    """
    if db_path is None:
        db_path = get_db_path()
    if event_date is None:
        event_date = datetime.now(timezone.utc).isoformat(timespec="seconds")

    event_id = str(uuid.uuid4())[:12]
    row = {
        "id": event_id,
        "instrument": instrument,
        "event_type": event_type,
        "event_date": event_date,
        "notes": notes,
        "operator": operator,
        "column_vendor": column_vendor,
        "column_model": column_model,
        "column_serial": column_serial,
    }
    # Attribution and downtime span. `operator` is who did the work (free
    # text the user types); `created_by` is the authenticated identity that
    # recorded the entry, which is the one a reader can actually trust.
    # These columns arrive with migrations/2026-08-28_maintenance_downtime.sql
    # and that has to be applied by the table owner, so they are added only
    # when present -- a lab that has not migrated keeps logging events as
    # before rather than getting an UndefinedColumn error on every save.
    # Normalise the span end to the same shape as the start, so downstream
    # string comparisons (the API's own start<=end check, and any ORDER BY on
    # these TEXT columns) stay valid whichever form the caller sent.
    if end_date and event_date and len(str(end_date)) == 10 < len(str(event_date)):
        end_date = str(end_date) + str(event_date)[10:]
    optional = {
        "first_run": first_run,
        "part_spec": part_spec,
        "end_date": end_date,
        "created_by": created_by,
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "share_community": bool(share_community),
    }
    for k, v in optional.items():
        if _event_column_exists(k, db_path):
            row[k] = v

    # PG mode: the maintenance log must be fleet-wide, not stranded on the
    # machine the operator happened to log it from.
    from stan.db_pg import insert_event_pg, use_pg
    if use_pg():
        insert_event_pg(row)
    else:
        with connect(db_path) as con:
            cols = ", ".join(row.keys())
            placeholders = ", ".join(f":{k}" for k in row.keys())
            con.execute(
                f"INSERT INTO maintenance_events ({cols}) VALUES ({placeholders})",
                row,
            )

    logger.info("Logged event %s: %s on %s (%s)", event_id, event_type, instrument, notes[:50])
    return event_id


def get_events(
    instrument: str | None = None,
    limit: int = 100,
    db_path: Path | None = None,
) -> list[dict]:
    """Fetch maintenance events, newest first."""
    if db_path is None:
        db_path = get_db_path()
    if not db_path.exists():
        return []

    from stan.db_pg import get_events_pg, use_pg
    if use_pg():
        return get_events_pg(instrument=instrument, limit=limit)
    with connect(db_path) as con:
        con.row_factory = sqlite3.Row
        if instrument:
            rows = con.execute(
                "SELECT * FROM maintenance_events WHERE instrument = ? ORDER BY event_date DESC LIMIT ?",
                (instrument, limit),
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT * FROM maintenance_events ORDER BY event_date DESC LIMIT ?",
                (limit,),
            ).fetchall()
    return [dict(r) for r in rows]


def get_last_event(instrument: str, event_type: str, db_path: Path | None = None) -> dict | None:
    """Get the most recent event of a given type for an instrument."""
    if db_path is None:
        db_path = get_db_path()
    if not db_path.exists():
        return None

    from stan.db_pg import get_last_event_pg, use_pg
    if use_pg():
        return get_last_event_pg(instrument, event_type)
    with connect(db_path) as con:
        con.row_factory = sqlite3.Row
        row = con.execute(
            "SELECT * FROM maintenance_events WHERE instrument = ? AND event_type = ? ORDER BY event_date DESC LIMIT 1",
            (instrument, event_type),
        ).fetchone()
    return dict(row) if row else None


def _bruker_injection_number(run_name: str) -> int | None:
    """Extract the absolute injection counter from a Bruker .d filename.

    Bruker filenames end with _N_NNNN.d where the last number is the
    instrument's absolute injection counter (increments for every injection,
    not just QC). Example: 03jun2024_HeLa50ng_DIA_100spd_S1-B2_1_6205.d → 6205.
    """
    import re
    # Strip .d suffix
    name = run_name
    if name.endswith(".d"):
        name = name[:-2]
    # Match the last number group
    m = re.search(r"_(\d+)$", name)
    if m:
        n = int(m.group(1))
        # Sanity check: injection counters are typically >100
        if n > 50:
            return n
    return None


def get_column_lifetime(instrument: str, db_path: Path | None = None) -> dict:
    """Get column health stats since the last column change.

    For Bruker instruments: uses the absolute injection counter embedded in
    filenames (e.g., _6205.d) to give the REAL total injection count on the
    column, including non-QC samples STAN doesn't see.

    For Thermo instruments: does NOT attempt to count injections because
    STAN only sees QC runs while the instrument runs hundreds of real
    samples between them — showing "5 injections" when the column has
    done 500 would be misleading. Instead, tracks days-on-column +
    QC depth trend (% decline per week). The user logs column changes
    via `stan log column-change` and STAN shows "47 days on column,
    precursor trend: -2.1%/week".

    Returns:
        {
            column_installed: date string,
            column_vendor: str,
            column_model: str,
            qc_runs_since_change: int — QC runs STAN has processed
            total_injections_on_column: int | None — Bruker only (from filename counter)
            days_on_column: int,
            runs_since_change: list[dict],
            depth_trend_pct_per_week: float | None — precursor count trend
        }
    """
    from stan.db_pg import use_pg
    pg_mode = use_pg()

    if db_path is None:
        db_path = get_db_path()
    # In PG mode there may be no local SQLite at all (a hosted dashboard has
    # no Quobyte mount), so don't let a missing file short-circuit the answer.
    if not pg_mode and not db_path.exists():
        return {"qc_runs_since_change": 0, "runs_since_change": []}

    # Find last column change
    last_change = get_last_event(instrument, "column_change", db_path=db_path)
    since_date = last_change["event_date"] if last_change else "1970-01-01"

    _RUN_COLS = ("run_name", "run_date", "n_precursors", "n_psms",
                 "n_peptides", "n_proteins", "ips_score", "gate_result")
    if pg_mode:
        from stan.db_pg import _connect as _pg_connect
        with _pg_connect() as pg, pg.cursor() as cur:
            cur.execute(
                f"SELECT {', '.join(_RUN_COLS)} FROM runs "
                "WHERE instrument = %s AND run_date >= %s ORDER BY run_date ASC",
                (instrument, since_date),
            )
            runs_list = [dict(zip(_RUN_COLS, r)) for r in cur.fetchall()]
        # psycopg2 hands back a real datetime for a timestamp column while
        # SQLite hands back the ISO string this function parses. Normalise so
        # callers see one shape regardless of backend.
        for r in runs_list:
            if not isinstance(r.get("run_date"), str):
                r["run_date"] = r["run_date"].isoformat() if r.get("run_date") else ""
    else:
        with connect(db_path) as con:
            con.row_factory = sqlite3.Row
            runs_list = [dict(r) for r in con.execute(
                f"""SELECT {', '.join(_RUN_COLS)}
                    FROM runs
                    WHERE instrument = ? AND run_date >= ?
                    ORDER BY run_date ASC""",
                (instrument, since_date),
            ).fetchall()]

    result = {
        "column_installed": last_change["event_date"] if last_change else None,
        "column_vendor": last_change.get("column_vendor") if last_change else None,
        "column_model": last_change.get("column_model") if last_change else None,
        "qc_runs_since_change": len(runs_list),
        "total_injections_on_column": None,
        "days_on_column": 0,
        "runs_since_change": runs_list,
        "depth_trend_pct_per_week": None,
    }

    # With no logged change the column's age is unknown. Counting from the
    # oldest run showed "17130 days" for an Exploris with a 1980 file date.
    if runs_list and last_change:
        first = datetime.fromisoformat(runs_list[0]["run_date"].replace("Z", "+00:00"))
        last_dt = datetime.fromisoformat(runs_list[-1]["run_date"].replace("Z", "+00:00"))
        # Defend against tz-mixed legacy rows — same hazard as
        # time_since_last_qc. If first row is naive but last is
        # aware (or vice versa), subtraction crashes.
        if first.tzinfo is None:
            first = first.replace(tzinfo=timezone.utc)
        if last_dt.tzinfo is None:
            last_dt = last_dt.replace(tzinfo=timezone.utc)
        result["days_on_column"] = max(0, (last_dt - first).days)

        # Bruker: extract absolute injection counters from filenames
        first_inj = _bruker_injection_number(runs_list[0]["run_name"])
        last_inj = _bruker_injection_number(runs_list[-1]["run_name"])
        if first_inj is not None and last_inj is not None and last_inj > first_inj:
            result["total_injections_on_column"] = last_inj - first_inj

        # Compute depth trend (% change per week) via simple linear regression
        depths = [(i, r.get("n_precursors") or r.get("n_psms") or 0)
                  for i, r in enumerate(runs_list)
                  if (r.get("n_precursors") or r.get("n_psms") or 0) > 0]
        if len(depths) >= 5 and result["days_on_column"] > 7:
            xs = [d[0] for d in depths]
            ys = [d[1] for d in depths]
            n = len(xs)
            x_mean = sum(xs) / n
            y_mean = sum(ys) / n
            num = sum((x - x_mean) * (y - y_mean) for x, y in zip(xs, ys))
            den = sum((x - x_mean) ** 2 for x in xs)
            if den > 0 and y_mean > 0:
                slope = num / den  # IDs per run index
                # Convert to % per week: slope * (runs per week) / mean * 100
                runs_per_day = len(runs_list) / max(1, result["days_on_column"])
                runs_per_week = runs_per_day * 7
                pct_per_week = (slope * runs_per_week / y_mean) * 100
                result["depth_trend_pct_per_week"] = round(pct_per_week, 2)

    return result


def time_since_last_qc(instrument: str, db_path: Path | None = None) -> dict:
    """How long since the last QC run on this instrument?

    Returns:
        {
            last_run_date: str,
            last_run_name: str,
            hours_ago: float,
            status: 'ok' | 'overdue' | 'critical',
        }
    """
    if db_path is None:
        db_path = get_db_path()
    if not db_path.exists():
        return {"hours_ago": None, "status": "critical"}

    with connect(db_path) as con:
        con.row_factory = sqlite3.Row
        row = con.execute(
            "SELECT run_name, run_date FROM runs WHERE instrument = ? ORDER BY run_date DESC LIMIT 1",
            (instrument,),
        ).fetchone()

    if not row:
        return {"hours_ago": None, "status": "critical"}

    last_date = datetime.fromisoformat(row["run_date"].replace("Z", "+00:00"))
    # Defend against legacy rows whose run_date string lacked any tz
    # suffix — fromisoformat returns a naive datetime for those, and
    # subtracting from a tz-aware now() crashes with
    # "TypeError: can't subtract offset-naive and offset-aware datetimes".
    # Saw on Exploris dashboard 2026-05-08 in time_since_last_qc.
    # Treat naive timestamps as UTC.
    if last_date.tzinfo is None:
        last_date = last_date.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    hours = (now - last_date).total_seconds() / 3600

    # Status thresholds (configurable later)
    if hours < 24:
        status = "ok"
    elif hours < 72:
        status = "overdue"
    else:
        status = "critical"

    return {
        "last_run_date": row["run_date"],
        "last_run_name": row["run_name"],
        "hours_ago": round(hours, 1),
        "status": status,
    }


# ── Arcade leaderboard ───────────────────────────────────────────────
#
# One board shared by every STAN: PG Farm when the install has it, the
# local SQLite table otherwise. Unlike everything else in this module the
# rows hold a person's typed-in name and affiliation, so read the privacy
# notes in migrations/2026-08-26_arcade_scores.sql before extending them.

#: Length caps for the two player-supplied fields. Enforced here, not in
#: the API layer, so a CLI or a future relay path cannot bypass them.
ARCADE_NAME_MAX = 40
ARCADE_AFFILIATION_MAX = 60

#: Columns a leaderboard reader gets back. `submitted_by_host` is
#: provenance for moderation and de-duplication — never board content.
ARCADE_PUBLIC_COLUMNS = (
    "id", "game", "score", "level", "won", "player_name", "affiliation",
    "created_at",
)


def sanitize_arcade_text(value: str | None, max_len: int) -> str:
    """Normalize one player-typed field for storage.

    Strips control characters (a newline in a name breaks every list
    layout, and a NUL breaks the driver), collapses whitespace runs, and
    truncates. Deliberately does NOT strip ``<``/``>``/quotes: mangling
    them here would corrupt legitimate names and, worse, would invite the
    belief that stored text is safe to interpolate. It is not — escape at
    the render site. See the escapeHtml() comment in public/arcade.html.

    Args:
        value: Raw text as typed by the player, or None.
        max_len: Hard cap on the stored length.

    Returns:
        Cleaned single-line string, possibly empty.
    """
    s = "" if value is None else str(value)
    s = "".join(" " if (ch < " " or ch == "\x7f") else ch for ch in s)
    s = " ".join(s.split())
    return s[:max_len].strip()


def sanitize_arcade_game(game: str | None) -> str:
    """Normalize a game identifier to its stored form (may be empty).

    Lowercased and trimmed only — the caller decides whether an id it has
    never heard of is acceptable. The dashboard keeps that policy loose on
    purpose so a new game works without a server change.
    """
    return sanitize_arcade_text(game, 32).lower().replace(" ", "_")


def _normalize_arcade_row(row: dict) -> dict:
    """Coerce one stored row to the shape the API and UI expect."""
    out = {k: row.get(k) for k in ARCADE_PUBLIC_COLUMNS}
    out["score"] = int(out["score"] or 0)
    out["won"] = bool(out["won"])
    out["level"] = None if out.get("level") is None else int(out["level"])
    out["player_name"] = out.get("player_name") or "anonymous"
    out["affiliation"] = out.get("affiliation") or ""
    return out


def insert_arcade_score(
    game: str,
    score: int,
    level: int | None = None,
    won: bool = False,
    player_name: str = "",
    affiliation: str = "",
    submitted_by_host: str | None = None,
    score_id: str | None = None,
    db_path: Path | None = None,
) -> dict:
    """Record one arcade high score.

    Returns ``{"id", "backend", "player_name", "affiliation"}`` — the
    name fields as actually stored, so a caller can show the player the
    truncated form rather than what they typed.

    Both name fields are optional; a blank name is stored as
    ``anonymous`` so the board reads honestly no matter which client
    posted it. Text is length-capped here (see ``sanitize_arcade_text``).

    Backend choice follows the store of record: PG Farm under
    ``STAN_DB_BACKEND=pg`` so every install shares one board, SQLite
    otherwise. If PG is configured but unreachable the score falls back
    to the local table rather than being thrown away — a lost connection
    should not cost somebody their run.
    """
    import socket

    if db_path is None:
        db_path = get_db_path()
    row = {
        "id": score_id or uuid.uuid4().hex,
        "game": sanitize_arcade_game(game),
        "score": int(score),
        "level": None if level is None else int(level),
        "won": bool(won),
        "player_name": sanitize_arcade_text(player_name, ARCADE_NAME_MAX) or "anonymous",
        "affiliation": sanitize_arcade_text(affiliation, ARCADE_AFFILIATION_MAX),
        "submitted_by_host": submitted_by_host or socket.gethostname(),
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }

    stored = {
        "id": row["id"],
        "player_name": row["player_name"],
        "affiliation": row["affiliation"],
    }

    from stan.db_pg import insert_arcade_score_pg, use_pg
    if use_pg():
        try:
            insert_arcade_score_pg(row)
            return dict(stored, backend="pg")
        except Exception as e:  # noqa: BLE001 - a game-over must never crash
            logger.warning(
                "arcade: PG insert failed (%s) — keeping the score locally",
                str(e).strip().splitlines()[0][:120],
            )

    init_db(db_path)  # older stan.db files predate the arcade_scores table
    sqlite_row = dict(row, won=1 if row["won"] else 0)
    with connect(db_path) as con:
        cols = ", ".join(sqlite_row.keys())
        placeholders = ", ".join(f":{k}" for k in sqlite_row)
        con.execute(
            f"INSERT OR IGNORE INTO arcade_scores ({cols}) VALUES ({placeholders})",
            sqlite_row,
        )
    return dict(stored, backend="sqlite")


def get_arcade_leaderboard(
    game: str | None = None,
    limit: int = 10,
    db_path: Path | None = None,
) -> list[dict]:
    """Top arcade scores, highest first.

    Ties break on ``created_at`` ascending, so whoever set the score
    first keeps the higher rank. Never raises: an unreachable PG Farm or
    a stan.db predating the table returns an empty board, which the
    arcade renders as "no scores yet" instead of an error.
    """
    if db_path is None:
        db_path = get_db_path()
    limit = max(1, min(int(limit or 10), 100))
    game = sanitize_arcade_game(game) if game else None

    from stan.db_pg import get_arcade_leaderboard_pg, use_pg
    if use_pg():
        try:
            return [
                _normalize_arcade_row(r)
                for r in get_arcade_leaderboard_pg(game=game, limit=limit)
            ]
        except Exception as e:  # noqa: BLE001 - board is not worth a 500
            logger.warning(
                "arcade: PG leaderboard unavailable (%s)",
                str(e).strip().splitlines()[0][:120],
            )
            return []

    if not db_path.exists():
        return []
    cols = ", ".join(ARCADE_PUBLIC_COLUMNS)
    try:
        with connect(db_path) as con:
            con.row_factory = sqlite3.Row
            if game:
                rows = con.execute(
                    f"SELECT {cols} FROM arcade_scores WHERE game = ? "
                    f"ORDER BY score DESC, created_at ASC LIMIT ?",
                    (game, limit),
                ).fetchall()
            else:
                rows = con.execute(
                    f"SELECT {cols} FROM arcade_scores "
                    f"ORDER BY score DESC, created_at ASC LIMIT ?",
                    (limit,),
                ).fetchall()
    except sqlite3.OperationalError as e:  # table not created yet
        logger.debug("arcade: no local leaderboard (%s)", e)
        return []
    return [_normalize_arcade_row(dict(r)) for r in rows]
