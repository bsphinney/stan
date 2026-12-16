"""Per-step Hive pipeline functions for parallel SLURM DAG dispatch.

In parallel mode, ``stan hive-dispatch`` submits four SLURM jobs per
Bruker raw (or two for Thermo), three running in parallel:

    [search]    DIA-NN / Sage  → report.parquet
    [features]  4DFF           → <raw>.features sidecar (Bruker only)
    [pegdrift]  alphatims      → peg_result.json + drift_result.json
                                                  │
    [extract]   reads all artifacts ──────────────┴── → runs row + tic_traces
                                                       + peg_ion_hits +
                                                       drift_window_centroids
                                                       + drift_peak_clouds

The first three jobs read the same `.d` / `.raw` in shared-read mode —
no contention since none take exclusive locks. SLURM
``--dependency=afterany:<job_ids>`` makes the extract job wait for ALL
three to terminate (regardless of exit code), then reads whatever
artifacts landed and writes the row. Failures in features or pegdrift
leave their JSON missing; extract logs and proceeds, leaving those
columns NULL — same behavior as the single-job ``mode=full`` path.

Wall-time: max(steps) + extract instead of sum(steps). For Bruker
.d with a slow 4DFF (~5 min) and PEG/drift (~2 min), this trims a
~8 min sequential job to ~5.5 min — about 30% savings.

Backward compat: the existing all-in-one ``stan.pipeline.hive_process.
process_raw(mode='full')`` still works unchanged.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import asdict, is_dataclass
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)


def _as_jsonable(obj):
    """Recursively turn dataclasses + nested objects into JSON-safe dicts."""
    if is_dataclass(obj):
        return {k: _as_jsonable(v) for k, v in asdict(obj).items()}
    if isinstance(obj, dict):
        return {k: _as_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_as_jsonable(v) for v in obj]
    if isinstance(obj, (str, int, float, bool)) or obj is None:
        return obj
    return str(obj)


# ---------------------------------------------------------------------------
# step_search
# ---------------------------------------------------------------------------
def step_search(
    raw_path: Path,
    family: str,
    vendor: str,
    out_dir: Path,
    forced_mode: str = "",
) -> dict:
    """Run DIA-NN (DIA) or Sage (DDA), write report.parquet to out_dir.

    Returns ``{status, mode, report_path, error}``.
    """
    from stan.pipeline.hive_process import _detect_mode_str, _run_search
    out_dir.mkdir(parents=True, exist_ok=True)
    out: dict = {"status": "failed", "mode": None, "report_path": None, "error": None}
    try:
        if not raw_path.exists():
            out["error"] = f"raw not on Hive: {raw_path}"
            return out
        mode_str, _ = _detect_mode_str(raw_path, vendor, forced_mode)
        out["mode"] = mode_str
        report = _run_search(raw_path, out_dir, mode_str, vendor, family)
        if report is None:
            out["error"] = "search returned None"
            return out
        out.update(status="ok", report_path=str(report))
        return out
    except Exception as e:
        logger.exception("step_search failed for %s", raw_path)
        out["error"] = f"{type(e).__name__}: {e}"
        return out


# ---------------------------------------------------------------------------
# step_features (Bruker only)
# ---------------------------------------------------------------------------
def step_features(raw_path: Path) -> dict:
    """Run 4DFF on Bruker .d, write .features sidecar.

    Returns ``{status, features_path, error}``. Skips with status=skipped
    for Thermo / when 4DFF binary missing / when sidecar already exists.
    """
    out: dict = {"status": "failed", "features_path": None, "error": None}
    if not (raw_path.is_dir() and raw_path.suffix.lower() == ".d"):
        out.update(status="skipped", error="not Bruker .d")
        return out
    try:
        from stan.metrics.features import (
            find_features_file, is_4dff_installed, run_4dff,
        )
        existing = find_features_file(raw_path)
        if existing is not None:
            out.update(status="skipped", features_path=str(existing),
                       error="features sidecar already exists")
            return out
        if not is_4dff_installed():
            out.update(status="skipped", error="4DFF binary not installed")
            return out
        result = run_4dff(raw_path)
        # run_4dff returns FeatureFinderResult or path; pick what fits
        path_attr = getattr(result, "features_path", None) or str(result)
        out.update(status="ok", features_path=str(path_attr))
        return out
    except Exception as e:
        logger.exception("step_features failed for %s", raw_path)
        out["error"] = f"{type(e).__name__}: {e}"
        return out


# ---------------------------------------------------------------------------
# step_pegdrift (Bruker for both, Thermo for PEG only via fisher_py / TRFP)
# ---------------------------------------------------------------------------
def step_pegdrift(raw_path: Path, out_dir: Path) -> dict:
    """Run alphatims-based PEG + DIA window drift extraction.

    Writes ``peg_result.json`` (always attempted; PEG works for both
    vendors via read_ms1_any) and ``drift_result.json`` (Bruker only —
    diaPASEF window concept doesn't exist on Orbitrap). On either's
    failure leaves the corresponding JSON unwritten and proceeds.
    Extract step tolerates missing JSONs by leaving NULL columns.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    out: dict = {
        "status": "failed",
        "peg_path": None, "drift_path": None,
        "peg_class": None, "drift_class": None,
        "error": None,
    }
    is_bruker = raw_path.is_dir() and raw_path.suffix.lower() == ".d"

    try:
        from stan.metrics.peg import detect_peg_in_spectra
        from stan.metrics.peg_io import read_ms1_any, PegReaderUnavailable
    except Exception as e:
        out["error"] = f"PEG imports failed: {e}"
        return out

    # ----- PEG -----
    peg_ok = False
    try:
        spectra = list(read_ms1_any(raw_path))
        peg = detect_peg_in_spectra(spectra)
        if not spectra or peg.total_intensity <= 0:
            # Same rule as hive_process._run_peg_and_drift: an empty read
            # scores a clean 0.0, so write no peg_result.json at all.
            raise PegReaderUnavailable(
                f"no MS1 signal read from {raw_path.name} ({len(spectra)} spectra)"
            )
        peg_json = {
            "peg_score": float(peg.peg_score),
            "n_ions_detected": int(peg.n_ions_detected),
            "intensity_pct": float(peg.intensity_pct),
            "peg_class": peg.peg_class,
            "matches": [
                {
                    "ion": {
                        "n": int(m.ion.n),
                        "adduct": str(m.ion.adduct),
                        "charge": int(m.ion.charge),
                    },
                    "observed_mz": float(m.observed_mz),
                    "intensity": float(m.intensity),
                    "ppm_error": float(m.ppm_error),
                }
                for m in (peg.matches or [])
            ],
        }
        peg_path = out_dir / "peg_result.json"
        peg_path.write_text(json.dumps(peg_json))
        out["peg_path"] = str(peg_path)
        out["peg_class"] = peg.peg_class
        peg_ok = True
    except PegReaderUnavailable as e:
        # The reader's own reason: a Thermo .raw lands here too (fisher_py /
        # ThermoRawFileParser), where "alphatims missing" was simply wrong.
        out["error"] = f"PEG: {e}"
    except Exception as e:
        out["error"] = f"PEG: {type(e).__name__}: {e}"
        logger.exception("step_pegdrift PEG failed")

    # ----- Drift (Bruker only) -----
    if is_bruker and peg_ok:
        try:
            from stan.metrics.window_drift import detect_window_drift
            drift = detect_window_drift(raw_path)
            drift_json = _as_jsonable({
                "global_coverage": drift.global_coverage,
                "median_drift_im": drift.median_drift_im,
                "p90_abs_drift_im": drift.p90_abs_drift_im,
                "drift_class": drift.drift_class,
                "per_window": drift.per_window,
                "cloud_mz": drift.cloud_mz,
                "cloud_im": drift.cloud_im,
                "cloud_log_intensity": drift.cloud_log_intensity,
            })
            drift_path = out_dir / "drift_result.json"
            drift_path.write_text(json.dumps(drift_json, default=str))
            out["drift_path"] = str(drift_path)
            out["drift_class"] = drift.drift_class
        except Exception as e:
            logger.exception("step_pegdrift drift failed")
            existing = out.get("error") or ""
            out["error"] = (existing + " | drift: " if existing else "drift: ") + \
                f"{type(e).__name__}: {e}"

    if peg_ok or out["drift_path"]:
        out["status"] = "ok"
    return out


# ---------------------------------------------------------------------------
# step_extract — consolidator
# ---------------------------------------------------------------------------
def _apply_pegdrift_jsons(
    run_id: str, out_dir: Path, db_path: Path, is_bruker: bool,
) -> dict:
    """Read peg_result.json + drift_result.json (if they exist) and
    write the matching DB child rows. Best-effort.
    """
    from stan.db import (
        update_peg_result, update_drift_result,
    )
    summary = {"peg": "missing", "drift": "missing"}
    peg_path = out_dir / "peg_result.json"
    if peg_path.exists():
        try:
            peg = json.loads(peg_path.read_text())
            update_peg_result(
                run_id=run_id,
                peg_score=peg["peg_score"],
                peg_n_ions_detected=peg["n_ions_detected"],
                peg_intensity_pct=peg["intensity_pct"],
                peg_class=peg["peg_class"],
                db_path=db_path, table="runs",
            )
            # peg_ion_hits requires PegMatch objects — recreate
            # lightweight duck-typed objects from the JSON dicts.
            class _Ion:
                pass
            class _M:
                pass
            matches = []
            for d in peg.get("matches") or []:
                ion = _Ion()
                ion.n = d["ion"]["n"]
                ion.adduct = d["ion"]["adduct"]
                ion.charge = d["ion"]["charge"]
                m = _M()
                m.ion = ion
                m.observed_mz = d["observed_mz"]
                m.intensity = d["intensity"]
                m.ppm_error = d["ppm_error"]
                matches.append(m)
            try:
                from stan.db import insert_peg_ion_hits
                insert_peg_ion_hits(
                    run_id=run_id, matches=matches,
                    db_path=db_path, table="runs",
                )
            except Exception:
                logger.debug("peg_ion_hits write failed", exc_info=True)
            summary["peg"] = peg["peg_class"]
        except Exception as e:
            logger.exception("apply peg failed")
            summary["peg"] = f"error: {e}"
    else:
        # Mark unknown so dashboard doesn't show NULL as a missing-step bug
        try:
            update_peg_result(
                run_id=run_id, peg_score=0.0,
                peg_n_ions_detected=0, peg_intensity_pct=0.0,
                peg_class="unknown", db_path=db_path, table="runs",
            )
        except Exception:
            pass

    drift_path = out_dir / "drift_result.json"
    if is_bruker and drift_path.exists():
        try:
            drift = json.loads(drift_path.read_text())
            update_drift_result(
                run_id=run_id,
                drift_coverage=drift["global_coverage"],
                drift_median_im=drift["median_drift_im"],
                drift_p90_abs_im=drift["p90_abs_drift_im"],
                drift_class=drift["drift_class"],
                db_path=db_path, table="runs",
            )
            if drift["drift_class"] != "unknown":
                # per_window list re-create as duck-typed objects
                class _W:
                    pass
                per_window = []
                for w in drift.get("per_window") or []:
                    pw = _W()
                    for k, v in w.items():
                        setattr(pw, k, v)
                    per_window.append(pw)
                try:
                    from stan.db import insert_drift_window_centroids
                    insert_drift_window_centroids(
                        run_id=run_id, per_window=per_window,
                        db_path=db_path, table="runs",
                    )
                except Exception:
                    logger.debug("drift centroids write failed", exc_info=True)
                cloud_mz = drift.get("cloud_mz") or []
                if cloud_mz:
                    try:
                        from stan.db import insert_drift_peak_cloud
                        insert_drift_peak_cloud(
                            run_id=run_id,
                            mz=cloud_mz,
                            im=drift.get("cloud_im") or [],
                            log_intensity=drift.get("cloud_log_intensity") or [],
                            db_path=db_path, table="runs",
                        )
                    except Exception:
                        logger.debug("drift cloud write failed", exc_info=True)
            summary["drift"] = drift["drift_class"]
        except Exception as e:
            logger.exception("apply drift failed")
            summary["drift"] = f"error: {e}"
    return summary


def step_monitor(
    raw_path: Path,
    *,
    instrument: str,
    vendor: str,
    db_path: Path,
) -> dict:
    """Sample-health pipeline for non-QC raws.

    Patient/sample raws shouldn't run DIA-NN against the community
    HeLa library — they're not HeLa. Instead, this step:

      1. Extracts rawmeat metrics (TIC AUC, MS1 max intensity, MS2
         scan rate, peak counts, etc.) — vendor-specific.
      2. Classifies a sample-health verdict (good/marginal/bad)
         against the rolling-median baseline.
      3. Writes to ``sample_health`` table (NOT ``runs``).
      4. Persists the TIC trace to ``health_tic_traces``.
      5. Best-effort PEG via the same alphatims path (Bruker only).

    Mirrors the watcher's _on_monitor_complete (daemon.py:1040-1135).
    No search engine is invoked — much faster than the QC pipeline
    (~30s instead of 5-10 min).
    """
    from stan.db import (
        init_db, insert_sample_health, record_dispatch_attempt,
        rolling_median_ms1_max_intensity,
    )
    from stan.metrics.rawmeat import (
        evaluate_sample_health,
        extract_rawmeat_metrics,
        extract_rawmeat_thermo,
    )

    record: dict = {
        "status": "error", "health_id": None,
        "verdict": None, "reasons": None,
        "instrument": instrument, "raw": str(raw_path),
        "error": None,
    }

    def _fail(message: str, error_type: str) -> dict:
        """Record a terminal monitor failure, then return the record.

        These paths used to just `return record`, which left no row in
        `dispatch_attempts`. The Hive dispatcher's `_failed_too_many()`
        reads that table to stop retrying a broken raw, so with nothing
        written the cap could never engage and every tick re-submitted the
        same files forever. On 2026-08-27 that was 26 raws x 33 ticks =
        860 SLURM jobs in one day, all failing in ~1 s, for 28 distinct
        files — mostly `.d` directories with no `analysis.tdf`, which can
        never succeed no matter how often they are retried.

        The QC path (`step_extract`) already records both outcomes; this
        brings the monitor path in line with it.
        """
        record["error"] = message
        try:
            record_dispatch_attempt(
                raw_path=str(raw_path), status="failed",
                error=message, error_type=error_type, db_path=db_path,
            )
        except Exception:  # never let bookkeeping mask the real failure
            logger.debug("dispatch attempt record failed", exc_info=True)
        return record

    try:
        if not raw_path.exists():
            return _fail(f"raw not on Hive: {raw_path}", "MissingRaw")

        init_db(db_path)

        if vendor == "bruker":
            rawmeat = extract_rawmeat_metrics(raw_path)
        elif vendor == "thermo":
            rawmeat = extract_rawmeat_thermo(raw_path)
        else:
            return _fail(f"unknown vendor: {vendor}", "UnknownVendor")

        if not rawmeat:
            return _fail("rawmeat extraction returned empty", "EmptyRawmeat")

        rolling_median = rolling_median_ms1_max_intensity(
            instrument, db_path=db_path,
        )
        verdict = evaluate_sample_health(
            rawmeat,
            rolling_median_max_intensity=rolling_median,
        )

        # Acquisition date, NOT processing date. rawmeat only carries
        # metadata.acquisition_date for some vendors, and falling straight
        # back to now() stamped every monitor row with the time the backfill
        # ran — which piled every Sample/Blank run onto a single column in
        # the dashboard's week-at-a-glance grid. Use the same chain the QC
        # path uses (hive_process.process_raw): real acquisition timestamp,
        # then file mtime, and only then give up and use now().
        run_date = rawmeat.get("metadata", {}).get("acquisition_date") or ""
        if not run_date:
            try:
                from stan.watcher.acquisition_date import get_acquisition_date
                run_date = get_acquisition_date(raw_path) or ""
            except Exception:
                logger.debug("acquisition-date lookup failed", exc_info=True)
        if not run_date:
            try:
                run_date = datetime.fromtimestamp(
                    raw_path.stat().st_mtime, tz=timezone.utc
                ).isoformat()
            except OSError:
                run_date = datetime.now(timezone.utc).isoformat()

        health_id = insert_sample_health(
            instrument=instrument,
            run_name=raw_path.name,
            run_date=run_date,
            raw_path=str(raw_path),
            verdict=verdict["verdict"],
            reasons=verdict["reasons"],
            rawmeat_summary=rawmeat.get("summary", {}),
            db_path=db_path,
        )
        record["health_id"] = health_id
        record["verdict"] = verdict["verdict"]
        record["reasons"] = verdict["reasons"]

        # TIC trace into health_tic_traces (separate from runs.tic_traces).
        try:
            from stan.db import insert_health_tic_trace
            from stan.metrics.tic import (
                downsample_trace, extract_tic_bruker, extract_tic_thermo,
            )
            tic = (extract_tic_bruker(raw_path) if vendor == "bruker"
                   else extract_tic_thermo(raw_path))
            if tic is not None and health_id:
                tic = downsample_trace(tic, n_bins=128)
                insert_health_tic_trace(
                    health_id, tic.rt_min, tic.intensity,
                    bp_intensity=tic.bp_intensity,
                    db_path=db_path,
                )
        except Exception as e:
            logger.debug("monitor TIC failed: %s", e, exc_info=True)

        # PEG/drift on sample_health row. Bruker drift only (diaPASEF
        # window concept doesn't exist on Orbitrap). Best-effort.
        if health_id:
            try:
                from stan.pipeline.hive_process import _run_peg_and_drift_table  # noqa: F401
            except ImportError:
                # Fallback: reuse hive_process._run_peg_and_drift on
                # runs table — but we want sample_health here. Skip
                # if no sample-health-aware helper exists yet.
                pass

        record["status"] = "ok"
        # Mirrors step_extract: the QC path records both outcomes, so the
        # dispatcher's attempt history is complete for monitor raws too.
        # A success also clears any earlier "failed" status via the
        # ON CONFLICT update, so a raw that starts working again (a .d
        # that finished copying, say) is not left permanently capped.
        try:
            record_dispatch_attempt(
                raw_path=str(raw_path), status="ok", db_path=db_path,
            )
        except Exception:
            logger.debug("dispatch attempt record failed", exc_info=True)
        return record

    except Exception as e:
        logger.exception("step_monitor failed for %s", raw_path)
        # Unexpected crashes must count against max_attempts as well, or a
        # raw that reliably explodes here is re-dispatched on every tick
        # for as long as it sits in the watch directory.
        try:
            record_dispatch_attempt(
                raw_path=str(raw_path), status="failed",
                error=f"{type(e).__name__}: {e}",
                error_type=type(e).__name__, db_path=db_path,
            )
        except Exception:
            logger.debug("dispatch attempt record failed", exc_info=True)
        record["error"] = f"{type(e).__name__}: {e}"
        return record


def step_extract(
    raw_path: Path,
    *,
    instrument: str,
    family: str,
    vendor: str,
    db_path: Path,
    out_dir: Path,
    forced_mode: str = "",
    column_vendor: str = "",
    column_model: str = "",
    hela_amount_ng: float | None = None,
    spd: int | None = None,
    gradient_length_min: int | None = None,
    default_amount_ng: float | None = None,
    lc_flow: str = "",
) -> dict:
    """Read search + pegdrift artifacts, extract metrics, write runs row.

    The consolidator. Runs after search/features/pegdrift jobs end.
    Idempotent: short-circuits if a row already exists for this raw.

    ``hela_amount_ng`` (declared), ``default_amount_ng`` and ``lc_flow``
    mean what they mean in ``hive_process.process_raw``.
    """
    from stan.db import init_db, insert_run, record_dispatch_attempt
    from stan.db_pg import (
        insert_run_pg, host_origin_from_family, row_exists_pg, use_pg,
    )
    from stan.gating.evaluator import evaluate_gates
    from stan.watcher.acquisition_date import get_acquisition_date
    from stan.pipeline.hive_process import (
        _detect_mode_str, _extract_metrics, _resolve_run_amount,
        _resolve_spd_chain, _gradient_for_spd, _persist_tic, _row_exists,
    )

    record: dict = {
        "status": "error", "run_id": None, "mode": None, "gate_result": None,
        "instrument": instrument, "family": family, "raw": str(raw_path),
        "primary_count": None, "error": None,
    }
    pg_mode = use_pg()
    host_origin = host_origin_from_family(family) if pg_mode else None

    try:
        if not raw_path.exists():
            record["error"] = f"raw not on Hive: {raw_path}"
            return record

        normalized = instrument.strip().lower()
        if not normalized or normalized in ("auto", "unknown"):
            raise ValueError(f"placeholder instrument name: {instrument!r}")

        if not pg_mode:
            init_db(db_path)

        # STAN_FORCE_REINGEST=1 skips the existence short-circuit so a
        # re-ingest after a schema change actually re-extracts and
        # upserts via ON CONFLICT. The ingest-orphans CLI sets this
        # when invoked with --force.
        force_reingest = os.environ.get("STAN_FORCE_REINGEST") == "1"
        if not force_reingest:
            if pg_mode:
                existing = row_exists_pg(instrument, raw_path, host_origin=host_origin)
            else:
                existing = _row_exists(db_path, instrument, raw_path)
            if existing:
                record.update(status="skipped", run_id=existing)
                return record

        report_path = out_dir / "report.parquet"
        if not report_path.exists():
            record["error"] = (
                f"search artifact missing: {report_path}. "
                f"Did the search step succeed?"
            )
            return record

        mode_str, mode_enum = _detect_mode_str(raw_path, vendor, forced_mode)
        record["mode"] = mode_str

        resolved_spd = _resolve_spd_chain(raw_path, spd, report_path)
        resolved_grad = _gradient_for_spd(resolved_spd, gradient_length_min, raw_path)

        metrics = _extract_metrics(
            report_path=report_path,
            raw_path=raw_path,
            vendor=vendor,
            mode_str=mode_str,
            family=family,
            spd=resolved_spd,
            gradient_min=resolved_grad,
            column_vendor=column_vendor,
            column_model=column_model,
            lc_flow=lc_flow,
        )
        amount_ng, metrics["amount_source"] = _resolve_run_amount(
            raw_path, hela_amount_ng, default_amount_ng,
        )

        primary_count = (
            metrics.get("n_precursors") if mode_str == "dia"
            else metrics.get("n_psms")
        ) or 0
        record["primary_count"] = primary_count

        decision = evaluate_gates(
            metrics=metrics,
            instrument_model=instrument,
            acquisition_mode=mode_str,
        )

        acq_date = get_acquisition_date(raw_path)
        if not acq_date:
            try:
                acq_date = datetime.fromtimestamp(
                    raw_path.stat().st_mtime, tz=timezone.utc
                ).isoformat()
            except OSError:
                acq_date = None

        # STAN_RAW_PATH_CANONICAL overrides the stored raw_path so the
        # row's natural key stays stable across Mac/Hive runs. Set by
        # ``stan ingest-orphans`` when the local IO path differs from
        # the canonical Hive-side path stored in sbatch sidecars. IO
        # still uses `raw_path` (the local form); only the DB write
        # records the canonical form.
        storage_raw_path = os.environ.get("STAN_RAW_PATH_CANONICAL") or str(raw_path)
        insert_kwargs = dict(
            instrument=instrument,
            run_name=raw_path.name,
            raw_path=storage_raw_path,
            mode=mode_enum.value,
            metrics=metrics,
            gate_result=decision.result.value,
            failed_gates=decision.failed_gates,
            diagnosis=decision.diagnosis,
            amount_ng=amount_ng,
            spd=resolved_spd,
            gradient_length_min=resolved_grad,
            run_date=acq_date,
        )
        if pg_mode:
            # Direct-to-Postgres write. Inline-extract the TIC arrays and
            # pegdrift columns so the row carries every v1.0 community
            # submission field — previously these landed in SQLite-only
            # child tables (tic_traces, dispatch_attempts) which the PG
            # branch skipped, leaving the rows un-submittable to the
            # leaderboard. Pegdrift sidecars (peg_result.json /
            # drift_result.json) may not exist for orphan-recovered
            # rows — those columns stay NULL and the dashboard renders
            # them as "unknown" rather than blocking submission.
            try:
                from stan.metrics.tic import (
                    extract_tic_bruker, extract_tic_thermo, downsample_trace,
                )
                trace = None
                if raw_path.is_dir() and raw_path.suffix.lower() == ".d":
                    trace = extract_tic_bruker(raw_path)
                elif raw_path.is_file() and raw_path.suffix.lower() == ".raw":
                    trace = extract_tic_thermo(raw_path)
                if trace and trace.rt_min and trace.intensity:
                    trace = downsample_trace(trace, n_bins=128)
                    metrics["tic_rt_bins"] = [round(r, 3) for r in trace.rt_min]
                    metrics["tic_intensity"] = [round(v, 0) for v in trace.intensity]
            except Exception:
                logger.debug("TIC extract failed for %s", raw_path.name, exc_info=True)
            # Pegdrift JSON sidecar values land on the row dict too.
            peg_path = out_dir / "peg_result.json"
            if peg_path.exists():
                try:
                    import json as _json
                    peg = _json.loads(peg_path.read_text())
                    metrics.setdefault("peg_score", peg.get("peg_score"))
                    metrics.setdefault("peg_n_ions_detected", peg.get("n_ions_detected"))
                    metrics.setdefault("peg_intensity_pct", peg.get("intensity_pct"))
                    metrics.setdefault("peg_class", peg.get("peg_class"))
                except Exception:
                    pass
            drift_path = out_dir / "drift_result.json"
            is_bruker = raw_path.is_dir() and raw_path.suffix.lower() == ".d"
            if is_bruker and drift_path.exists():
                try:
                    import json as _json
                    drift = _json.loads(drift_path.read_text())
                    metrics.setdefault("drift_coverage", drift.get("global_coverage"))
                    metrics.setdefault("drift_median_im", drift.get("median_drift_im"))
                    metrics.setdefault("drift_p90_abs_im", drift.get("p90_abs_drift_im"))
                    metrics.setdefault("drift_class", drift.get("drift_class"))
                except Exception:
                    pass
            run_id = insert_run_pg(host_origin=host_origin, **insert_kwargs)
            record["run_id"] = run_id
            record["gate_result"] = decision.result.value
            record["pegdrift"] = {
                "peg": metrics.get("peg_class") or "missing",
                "drift": metrics.get("drift_class") or "missing",
            }
        else:
            run_id = insert_run(db_path=db_path, **insert_kwargs)
            record["run_id"] = run_id
            record["gate_result"] = decision.result.value

            is_bruker = raw_path.is_dir() and raw_path.suffix.lower() == ".d"
            pegdrift_summary = _apply_pegdrift_jsons(run_id, out_dir, db_path, is_bruker)
            record["pegdrift"] = pegdrift_summary

            _persist_tic(raw_path, run_id, db_path)

            record_dispatch_attempt(
                raw_path=str(raw_path), status="ok",
                last_run_id=run_id, db_path=db_path,
            )
        record["status"] = "search_empty" if primary_count == 0 else "ok"
        return record

    except Exception as e:
        logger.exception("step_extract failed for %s", raw_path)
        try:
            record_dispatch_attempt(
                raw_path=str(raw_path), status="failed",
                error=f"{type(e).__name__}: {e}",
                error_type=type(e).__name__, db_path=db_path,
            )
        except Exception:
            pass
        record["error"] = f"{type(e).__name__}: {e}"
        return record
