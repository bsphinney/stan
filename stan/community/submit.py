"""Submit QC metrics to the community HeLa benchmark via the STAN relay.

Submissions are posted to the HF Space relay which handles HF Dataset
uploads server-side. No HF token is required on the client. Raw files
are NEVER uploaded — metrics only.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
import urllib.request
import urllib.error
from typing import NoReturn

from stan import __version__
from stan.community.amount import (
    AMOUNT_SOURCES, ASSUMED_AMOUNT_NG, amount_problem, derive_amount_source,
)
from stan.community.fingerprint_dedup import compute_submission_fingerprint
from stan.community.validate import validate_submission
from stan.config import load_community
from stan.db import mark_submitted
from stan.metrics.scoring import compute_cohort_id, normalize_lc_flow, normalize_lc_model
from stan.search.community_params import (
    check_diann_version_compatible, is_asset_hash_eligible_diann,
)

logger = logging.getLogger(__name__)

RELAY_URL = "https://brettsp-stan.hf.space"

# Relays before 1.9.0 answer a submission that carries X-STAN-Auth with a
# bare 500. After one such answer the token is left off until this time
# (time.monotonic()), so a long-running dashboard picks it up again once the
# relay is updated. TOKEN_RETRY_AFTER_SEC is how long that is.
TOKEN_RETRY_AFTER_SEC = 3600
_TOKEN_REFUSED_UNTIL = 0.0
_FALSY = frozenset({"0", "false", "no", "off"})



class DuplicateSubmission(RuntimeError):
    """The relay already holds this run (same fingerprint: lab, model, file, amount, SPD).

    ``existing_submission_id`` is the relay's id for it when the relay says
    (Space 1.2.3+), else None. Callers record the run as submitted either
    way; before 1.2.10 they counted it as failed and re-sent it on every
    sync, which is what inflated the dashboard's "Sync 699 runs" button
    (346 of those were already on the site).
    """

    def __init__(self, detail: str, existing_submission_id: str | None) -> None:
        super().__init__(f"Community relay rejected submission: {detail}")
        self.existing_submission_id = existing_submission_id


def _auth_token_to_send(community_config: dict) -> str:
    """The claim token (community.yml ``auth_token``) to send, or ''.

    Sent by default from STAN 1.2.18 (relay 1.9.0 checks it). Left off when
    ``STAN_SEND_AUTH`` is 0/false/no/off, and for TOKEN_RETRY_AFTER_SEC after
    a relay failed on it (_token_refused).
    """
    if os.environ.get("STAN_SEND_AUTH", "").strip().lower() in _FALSY:
        return ""
    if time.monotonic() < _TOKEN_REFUSED_UNTIL:
        return ""
    return str(community_config.get("auth_token") or "").strip()


def _token_refused() -> None:
    """Leave the token off for TOKEN_RETRY_AFTER_SEC: the relay failed on it."""
    global _TOKEN_REFUSED_UNTIL
    _TOKEN_REFUSED_UNTIL = time.monotonic() + TOKEN_RETRY_AFTER_SEC
    logger.warning(
        "The community relay failed on this install's auth token (a relay "
        "before 1.9.0); sending without it, unverified. The token is tried "
        "again in %d minutes.", TOKEN_RETRY_AFTER_SEC // 60,
    )


def _unhandled_server_error(code: int, body: str) -> bool:
    """A 500 that is not one of the relay's own answers.

    The relay's own errors carry a JSON ``detail``; an exception it did not
    handle is FastAPI's plain "Internal Server Error", which is what relays
    before 1.9.0 answer to every submission that carries a token.
    """
    if code != 500:
        return False
    try:
        parsed = json.loads(body)
    except ValueError:
        return True
    return not (isinstance(parsed, dict) and "detail" in parsed)


def _http_error_body(e: urllib.error.HTTPError) -> str:
    try:
        return e.read().decode("utf-8", errors="replace")
    except Exception:  # noqa: BLE001 - the status alone still says enough
        return ""


def _raise_relay_error(e: urllib.error.HTTPError, body: str, auth_token: str) -> NoReturn:
    """Turn a relay HTTP error into DuplicateSubmission or RuntimeError."""
    logger.error("Relay HTTP %s: %s", e.code, body)
    try:
        detail = json.loads(body).get("detail", body)
    except Exception:  # noqa: BLE001 - not JSON, or not an object
        detail = body
    if e.code == 409 and "Duplicate submission" in str(detail):
        m = re.search(r"Existing submission_id: ([0-9a-fA-F-]{36})", str(detail))
        raise DuplicateSubmission(str(detail), m.group(1) if m else None) from e
    if e.code == 403 and auth_token:
        detail = (f"{detail} The relay refused this install's auth_token for the lab name: "
                  "run `stan community-claim` to re-verify by email and store a fresh one.")
    raise RuntimeError(f"Community relay rejected submission: {detail}") from e


def _post_submission(data: bytes, auth_token: str) -> dict:
    """POST one submission to the relay; its JSON answer.

    Retries transient network errors (URLError) only. Hive compute nodes
    intermittently fail to resolve hf.space -- v1_smoke 2026-05-01 lost 31
    otherwise-good submissions to "[Errno -5] No address associated with
    hostname". HTTPErrors are the relay's answers and are raised as they are.
    """
    headers = {
        "Content-Type": "application/json",
        "User-Agent": f"STAN/{__version__}",
    }
    if auth_token:
        headers["X-STAN-Auth"] = auth_token
    req = urllib.request.Request(f"{RELAY_URL}/api/submit", data=data, headers=headers)
    last_err: urllib.error.URLError | None = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError:
            raise
        except urllib.error.URLError as e:
            last_err = e
            logger.warning("Relay reach attempt %d/3 failed: %s", attempt + 1, e)
            if attempt < 2:
                time.sleep(2 ** attempt)  # 1s, 2s
    logger.error("Failed to reach relay after 3 attempts: %s", last_err)
    raise RuntimeError(f"Could not reach community relay: {last_err}") from last_err


# Metrics the relay requires for a v1 DIA row (hf_space/app.py
# V1_REQUIRED_DIA_NUM / _LIST) that submit_to_benchmark copies straight from
# the run row. A row missing any of them is rejected as "incomplete v1
# schema", so it is waiting for a backfill, not ready to send.
DIA_ROW_METRICS_REQUIRED: tuple[str, ...] = (
    "ms1_signal", "ms2_signal", "fwhm_rt_min",
    "median_mass_acc_ms1_ppm", "median_mass_acc_ms2_ppm",
    "peak_capacity", "dynamic_range_log10",
    "median_points_across_peak", "median_peak_width_sec",
)
DIA_ROW_LISTS_REQUIRED: tuple[str, ...] = ("tic_rt_bins", "tic_intensity")


def _has_list(value: object) -> bool:
    if isinstance(value, (list, tuple)):
        return len(value) > 0
    if isinstance(value, str):
        return value.strip() not in ("", "[]", "null")
    return value is not None


def attach_tic(run: dict) -> dict:
    """Put the run's TIC trace on the row when the row doesn't carry it.

    SQLite keeps traces in ``tic_traces`` and PG-direct run listings drop the
    heavy columns, so a row from ``get_runs`` usually has no TIC even though
    one is stored. The relay requires it for DIA; without this every DIA run
    from the dashboard's Sync was rejected as "incomplete v1 schema".
    """
    mode = str(run.get("mode") or run.get("acquisition_mode") or "").lower()
    if "dda" in mode or all(_has_list(run.get(k)) for k in DIA_ROW_LISTS_REQUIRED):
        return run
    try:
        from stan.db import get_tic_trace

        tic = get_tic_trace(str(run.get("id")))
    except Exception:  # noqa: BLE001 - a missing trace is reported by readiness
        logger.debug("no TIC trace for %s", run.get("id"), exc_info=True)
        tic = None
    if tic and tic.get("rt_min") and tic.get("intensity"):
        run["tic_rt_bins"] = tic["rt_min"]
        run["tic_intensity"] = tic["intensity"]
    return run


ION_TRAP_HELD = ("ion-trap MS2: held until the community site shows it "
                 "separately from Orbitrap MS2")


def _is_ion_trap(run: dict) -> bool:
    return str(run.get("ms2_analyzer") or "").strip().lower() in ("it", "itms", "ion_trap", "iontrap")


def submission_readiness(run: dict) -> tuple[str, str]:
    """Would this run be accepted by the relay right now?

    One rule for both ``stan submit-all`` and the dashboard's Sync button, so
    the count on the button is what a sync would actually send.

    Returns:
        ``("ready", "")``, ``("needs_metrics", what)`` when a backfill would
        make it sendable, or ``("ineligible", why)`` when it never will be
        (hard gates such as too few IDs, or an incompatible DIA-NN version).
    """
    mode = str(run.get("mode") or run.get("acquisition_mode") or "").lower()
    is_dda = "dda" in mode
    validation = validate_submission(dict(run), "dda" if is_dda else "dia")
    if validation.rejected_gates:
        return "ineligible", "; ".join(validation.rejected_gates)
    # Ion-trap and Orbitrap MS2 give different PSM counts for the same sample
    # and the public site has one Lumos DDA group, so ion-trap runs wait until
    # it shows the two apart (v1.2.28).
    if is_dda and _is_ion_trap(run):
        return "ineligible", ION_TRAP_HELD
    # submit_to_benchmark checks the DIA-NN version for EVERY mode (DDA rows
    # included) and, when the row has none, falls back to the `diann` on this
    # host's PATH. That fallback is not taken here: it answers "unknown" on the
    # Hive login node and on Azure, which is where these counts are made, and
    # a DDA row from Sage never records one (review of 1.2.10: all 18 "ready"
    # rows were DDA without a version and every one failed).
    ok, msg = check_diann_version_compatible(str(run.get("diann_version") or ""))
    if not ok:
        return "ineligible", msg or "DIA-NN version not recorded"
    # An amount the file name contradicts, or one above 5,000 ng, is never
    # sent silently (v1.2.16). It waits for a correction rather than being
    # refused for good: fix the stored amount and it becomes ready.
    problem = _row_amount_problem(run)
    if problem:
        return "needs_metrics", problem
    if not is_dda:
        missing = [k for k in DIA_ROW_METRICS_REQUIRED if run.get(k) is None]
        has_tic = run.get("_has_tic") or all(_has_list(run.get(k)) for k in DIA_ROW_LISTS_REQUIRED)
        if not has_tic:
            missing += list(DIA_ROW_LISTS_REQUIRED)
        if missing:
            return "needs_metrics", ", ".join(missing)
    if validation.errors:
        return "needs_metrics", "; ".join(validation.errors)
    return "ready", ""

def _stored_amount(run: dict) -> float:
    """The amount a sync would send for this row (callers default to 50)."""
    amount = run.get("amount_ng")
    return float(amount) if amount else ASSUMED_AMOUNT_NG


def _row_amount_problem(run: dict) -> str | None:
    return amount_problem(
        run.get("run_name") or "", _stored_amount(run), run.get("amount_source"),
    )


def _amount_source_for(run: dict, amount_ng: float) -> str:
    """``amount_source`` to send: the stamped one, or for a row stored
    before 1.2.16 recorded it, derived now from the file name."""
    src = run.get("amount_source")
    if isinstance(src, str) and src in AMOUNT_SOURCES:
        return src
    return derive_amount_source(run.get("run_name") or "", amount_ng)


def _faims_for(run: dict) -> bool | None:
    """FAIMS as sent: True / False / None (not recorded). Stored as 1/0/NULL."""
    v = run.get("faims")
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)) and v in (0, 1):
        return bool(v)
    if isinstance(v, str) and v.strip().lower() in ("1", "true"):
        return True
    if isinstance(v, str) and v.strip().lower() in ("0", "false"):
        return False
    return None


def _detect_sample_type(run_name: str) -> str:
    """Detect QC standard from the run filename.

    Returns a short identifier for the cell line / digest used as the QC
    standard.  Default is "hela" (most common).  This drives cohort
    separation so that K562, yeast, etc. are never compared against HeLa.
    """
    name_lower = run_name.lower()
    if "k562" in name_lower:
        return "k562"
    if "yeast" in name_lower or "sc_" in name_lower:
        return "yeast"
    if "ecoli" in name_lower or "e.coli" in name_lower or "e_coli" in name_lower:
        return "ecoli"
    if "hek293" in name_lower or "hek-293" in name_lower or "hek_293" in name_lower:
        return "hek293"
    # Default: HeLa (most common QC standard)
    return "hela"


def submit_to_benchmark(
    run: dict,
    spd: int | None = None,
    gradient_length_min: int | None = None,
    amount_ng: float = 50.0,
    hela_source: str = "Pierce HeLa Protein Digest Standard",
    asset_hashes: dict[str, str] | None = None,
    diann_version: str | None = None,
) -> dict:
    """Submit a QC run to the community benchmark.

    Args:
        run: Run dict from the local SQLite database.
        spd: Samples per day (primary throughput — e.g. 60 for Evosep 60 SPD).
            If not provided, falls back to gradient_length_min.
        gradient_length_min: Gradient length in minutes (fallback for custom LC).
        amount_ng: Amount of HeLa digest injected (ng).
        hela_source: HeLa digest source/vendor.
        asset_hashes: MD5 hashes of the speclib and FASTA used in the search.
            Keys: "fasta_md5", "speclib_md5". Used to verify the correct
            community library was used.

    Returns:
        Dict with submission_id and status.

    Raises:
        ValueError: If submission fails validation.
    """
    try:
        community_config = load_community()
    except Exception:
        community_config = {}

    display_name = community_config.get("display_name", "") or "Anonymous Lab"
    mode = run.get("mode", "").lower()

    # Every submit path comes through here, not only submit-all and Sync.
    if "dda" in mode and _is_ion_trap(run):
        raise ValueError(f"Not submitted: {ION_TRAP_HELD}")

    # Validate (including library hash verification)
    from stan.search.community_params import SEARCH_PARAMS_VERSION

    validation = validate_submission(
        run, mode,
        search_params_version=SEARCH_PARAMS_VERSION,
        asset_hashes=asset_hashes,
    )
    if not validation.is_valid:
        # Include BOTH rejected_gates and errors in the message.
        # rejected_gates = threshold failures (n_proteins<1500, etc.)
        # errors = "Missing required metric: foo" from extractor gaps
        # Previously only gates were shown — runs with missing metrics
        # produced empty "Submission rejected: " messages and were
        # impossible to diagnose from the submit-all log.
        parts = list(validation.rejected_gates) + list(validation.errors)
        reason = "; ".join(parts) if parts else "no reason reported"
        raise ValueError(f"Submission rejected: {reason}")

    # Version check — community benchmark requires the pinned DIA-NN version
    # because different versions produce non-comparable results
    if diann_version is None:
        # Try to detect from run metadata or system
        from stan.search.version_detect import detect_diann_version
        diann_version = run.get("diann_version") or detect_diann_version() or "unknown"

    is_compat, msg = check_diann_version_compatible(diann_version)
    if not is_compat:
        raise ValueError(f"Submission rejected: {msg}")

    # Never send an amount the file name contradicts, or one above
    # 5,000 ng (v1.2.16; submission_readiness holds these back first).
    problem = amount_problem(run.get("run_name") or "", amount_ng, run.get("amount_source"))
    if problem:
        raise ValueError(f"Submission rejected: {problem}")

    # Build submission
    # Coerce None → "" for every string field the relay expects. SQLite
    # NULLs come back as None, and `.get(key, default)` only returns the
    # default when the key is absent, not when the value is None. Without
    # this, runs with a NULL column_vendor/column_model (pre-parser runs)
    # are rejected by the relay Pydantic validator with 422 errors.
    instrument = run.get("instrument") or ""
    instrument_family = _instrument_family(instrument)

    column_model = run.get("column_model") or ""
    sample_type = run.get("sample_type") or _detect_sample_type(run.get("run_name") or "")
    # NOTE: sample_type is sent to the relay as its own payload field (see
    # below) but is intentionally NOT passed to compute_cohort_id() — the
    # installed scoring.py on in-field instrument PCs may be stale (v<=0.2.109
    # signature, no sample_type kwarg). Hotfix: keep the call compatible with
    # both old and new bytecode. Re-enable once all PCs have updated.
    # v1.0: column_model is preserved as its own payload field but is NOT
    # folded into cohort_id anymore. Free-form column strings ("10cm x 150um,
    # 1.5um c18 (evosep)") fragmented historical cohorts — see migrate_v1.py.
    # Drilldown by column happens client-side via the column_model column.
    cohort_id = compute_cohort_id(
        instrument_family, amount_ng, spd=spd, gradient_min=gradient_length_min,
    )

    # Compute fingerprint for dedup — same (lab, instrument, run_name, amount, spd)
    # will always produce the same fingerprint so resubmissions are detectable
    fingerprint = compute_submission_fingerprint(
        display_name=display_name,
        instrument_model=instrument,
        run_name=run.get("run_name", ""),
        amount_ng=amount_ng,
        spd=spd,
    )

    # Build payload matching the relay's BenchmarkSubmission schema
    # The relay generates submission_id, submitted_at, community_score, is_flagged
    submit_payload = {
        "stan_version": __version__,
        "schema_version": SEARCH_PARAMS_VERSION,
        "display_name": display_name,
        "instrument_family": instrument_family,
        "instrument_model": instrument,
        # Always lowercase — historical mix of "DIA" / "dia" fragmented cohorts
        "acquisition_mode": (run.get("mode") or "").lower(),
        "spd": spd or 0,
        "gradient_length_min": gradient_length_min or 0,
        "amount_ng": amount_ng,
        "n_precursors": run.get("n_precursors") or 0,
        # n_peptides is the relay's single peptide count for both
        # modes. DIA fills it via extract_dia_metrics. DDA fills it
        # via extract_dda_metrics' n_peptides_dda key — fall back so
        # DDA submissions don't ship 0 peptides.
        "n_peptides": run.get("n_peptides") or run.get("n_peptides_dda") or 0,
        "n_proteins": run.get("n_proteins") or 0,
        "n_psms": run.get("n_psms") or 0,
        "median_cv_precursor": run.get("median_cv_precursor") or 0.0,
        "median_fragments_per_precursor": run.get("median_fragments_per_precursor") or 0.0,
        "ips_score": run.get("ips_score") or 0,
        "missed_cleavage_rate": run.get("missed_cleavage_rate") or 0.0,
        "cohort_id": cohort_id,
        "sample_type": sample_type,
        "fingerprint": fingerprint,
        "diann_version": diann_version or "",
        # Default to "Unknown" when the source row has no column metadata
        # (orphan-recovered archive rows from sbatch dispatches that
        # didn't pass --column-vendor / --column-model). Relay v1.0
        # requires both fields non-empty.
        "column_vendor": run.get("column_vendor") or "Unknown",
        "column_model": column_model or "Unknown",
        "lc_system": run.get("lc_system") or "",
        # 2026-05-20: the relay's v1.0 completeness check rejected
        # rows with empty run_name, so we send it again. Relay 1.2.2
        # (2026-09-29) makes it optional and never returns it from
        # its API or shows it on the page; the stored row, and so the
        # public dataset parquet, still carries it. The original
        # v0.2.310 privacy stance (Brett 2026-05-05: "we don't need to
        # ever know the file name") still applies in spirit —
        # operators who need to strip the filename set the
        # ``STAN_STRIP_RUN_NAME`` env var. The fingerprint hash
        # remains the canonical de-dup key.
        "run_name": "" if os.environ.get("STAN_STRIP_RUN_NAME") else run.get("run_name", ""),
        "run_date": run.get("run_date") or "",
        # Stats from DIA-NN report.stats.tsv
        "ms1_signal": run.get("ms1_signal"),
        "ms2_signal": run.get("ms2_signal"),
        "fwhm_rt_min": run.get("fwhm_rt_min"),
        "median_mass_acc_ms1_ppm": run.get("median_mass_acc_ms1_ppm"),
        "median_mass_acc_ms2_ppm": run.get("median_mass_acc_ms2_ppm"),
        "peak_capacity": run.get("peak_capacity"),
        "dynamic_range_log10": run.get("dynamic_range_log10"),
        # Matthews & Hayes 1976 quantitation-quality metric — was in
        # the relay schema but never shipped by the client, leaving
        # the dashboard's Throughput vs Quantitation Quality plot
        # empty even after every other field landed.
        "median_points_across_peak": run.get("median_points_across_peak"),
        "median_peak_width_sec": run.get("median_peak_width_sec"),
        # MS2 mass analyzer for Thermo runs: "OT" (orbitrap),
        # "IT" (ion trap, Tribrid Lumos/Eclipse/Ascend), "tof"
        # (timsTOF), or "" / "unknown". Forward-compat: stamped on
        # every submission from v0.2.294 onward so the relay can
        # split the OT-OT vs OT-IT cohort cards once the schema
        # lands, without backfilling old runs.
        "ms2_analyzer": run.get("ms2_analyzer") or "",
        # False marks an ion-trap (IT) row that was searched with the
        # orbitrap Sage settings, as every IT row was before 1.2.28. Those
        # clients sent False themselves; from 1.2.28 IT has its own settings
        # (community_params.COMMUNITY_SAGE_PARAMS_IT), so it is always True.
        "it_params_tuned": True,
        # v1.2.16 (P3a, spec §A.5 B4 + decision 12). Relay 1.7.0 stores
        # them; an older relay ignores unknown fields, so sending is safe.
        # lc_model: canonical LC name read from the raw file at ingest (the
        #   relay stores only names from the same vocabulary).
        # lc_flow: nano | capillary | micro from instruments.yml / dispatch.yml.
        # amount_source: declared | parsed | assumed; derived from the file
        #   name for rows stored before it was recorded.
        # faims: true / false / null (not recorded).
        "lc_model": normalize_lc_model(run.get("lc_model")) or "",
        "lc_flow": normalize_lc_flow(run.get("lc_flow")),
        "amount_source": _amount_source_for(run, amount_ng),
        "faims": _faims_for(run),
    }

    # Add identified TIC trace if available (128 bins, ~500 bytes)
    tic_rt = run.get("tic_rt_bins")
    tic_int = run.get("tic_intensity")
    if tic_rt and tic_int:
        submit_payload["tic_rt_bins"] = tic_rt
        submit_payload["tic_intensity"] = tic_int

    # Library saturation — DIA only. DDA does not search a spectral
    # library, so the metric is undefined and the relay's v1.0 schema
    # only requires it for DIA submissions. ``mode.startswith`` covers
    # the Bruker ``diaPASEF`` form alongside the canonical ``dia``;
    # without it library_coverage_pct was silently absent from every
    # Bruker submission, and the relay's v1 completeness check
    # rejected them as incomplete.
    if mode.startswith("dia"):
        from stan.search.community_params import (
            COMMUNITY_LIBRARY_PRECURSOR_COUNT,
            SATURATION_THRESHOLD_PCT,
        )

        vendor_for_lib = (run.get("vendor") or "").lower()
        if "bruker" in vendor_for_lib or instrument_family == "timsTOF":
            lib_size = COMMUNITY_LIBRARY_PRECURSOR_COUNT.get("bruker", 0)
        else:
            lib_size = COMMUNITY_LIBRARY_PRECURSOR_COUNT.get("thermo", 0)
        n_prec = run.get("n_precursors") or 0
        coverage_pct = round(n_prec / lib_size * 100, 1) if (lib_size and n_prec) else 0.0
        submit_payload["library_coverage_pct"] = coverage_pct
        if coverage_pct >= SATURATION_THRESHOLD_PCT * 100:
            logger.warning(
                "Library saturation: run %s identified %d/%d precursors "
                "(%.1f%% of community library). Consider expanding the "
                "community library — see post-1.0 brainstorm.",
                run.get("run_name", "?"), n_prec, lib_size, coverage_pct,
            )

    # Library/FASTA hashes — the validator computed these but the original
    # payload silently dropped them, leaving 100% of historical rows
    # unverifiable. Wire them through so the v1.0 normalizer can stamp
    # assets_verified=True on every new submission.
    #
    # Gating policy (Brett 2026-05-05, widened 2026-09-29):
    # - Caller-supplied `asset_hashes` always wins — that's a row whose
    #   producer literally hashed the FASTA + speclib it consumed.
    # - Otherwise auto-fill from EXPECTED_ASSET_HASHES when the
    #   submission's diann_version has the pinned major.minor (2.3.x).
    #   Until 2026-09-29 only an exact 2.3.0 qualified; see
    #   is_asset_hash_eligible_diann for why that changed.
    from stan.community.validate import EXPECTED_ASSET_HASHES

    asset_hash_eligible = is_asset_hash_eligible_diann(diann_version)

    fasta_md5 = (asset_hashes or {}).get("fasta_md5")
    if not fasta_md5 and asset_hash_eligible:
        fasta_md5 = EXPECTED_ASSET_HASHES.get("human_hela_202604.fasta", "")
    if fasta_md5:
        submit_payload["fasta_md5"] = fasta_md5

    speclib_md5 = (asset_hashes or {}).get("speclib_md5")
    if not speclib_md5 and asset_hash_eligible:
        # Vendor-aware fallback to the right frozen library hash.
        vendor = (run.get("vendor") or "").lower()
        if "bruker" in vendor or instrument_family == "timsTOF":
            speclib_md5 = EXPECTED_ASSET_HASHES.get(
                "hela_timstof_202604.parquet", ""
            )
        else:
            speclib_md5 = EXPECTED_ASSET_HASHES.get(
                "hela_orbitrap_202604.parquet", ""
            )
    # DDA submissions don't use a speclib, so leave the field unset
    # for non-DIA runs.
    if speclib_md5 and "dia" in (run.get("mode") or "").lower():
        submit_payload["speclib_md5"] = speclib_md5

    # The claim token from community.yml (`stan community-claim`) goes with
    # every submission, so the relay can mark the row name_verified (relay
    # 1.9.0+): a claimed name with its token is verified, a claimed name with
    # another token is refused (403), and a name without a claim is accepted
    # unverified, as a submission without a token still is.
    data = json.dumps(submit_payload).encode("utf-8")
    auth_token = _auth_token_to_send(community_config)
    try:
        result = _post_submission(data, auth_token)
    except urllib.error.HTTPError as e:
        body = _http_error_body(e)
        if not (auth_token and _unhandled_server_error(e.code, body)):
            _raise_relay_error(e, body, auth_token)
        # Relays before 1.9.0 answer any submission that carries a token with
        # a bare 500 (an undefined helper on their auth path): send this one
        # again without it, and leave it off for a while.
        _token_refused()
        try:
            result = _post_submission(data, "")
        except urllib.error.HTTPError as e2:
            _raise_relay_error(e2, _http_error_body(e2), "")

    if result.get("status") != "accepted":
        raise RuntimeError(
            f"Relay rejected submission: {result.get('detail', result.get('error', 'unknown'))}"
        )

    # Get submission_id from relay response
    submission_id = result.get("submission_id", "")

    # Mark as submitted in local DB
    run_id = run.get("id", "")
    if run_id and submission_id:
        try:
            mark_submitted(run_id, submission_id)
        except Exception:
            logger.exception("Failed to mark run as submitted locally")

    logger.info(
        "Submitted to community benchmark: %s (cohort: %s)", submission_id[:8], cohort_id
    )

    return {
        "submission_id": submission_id,
        "cohort_id": result.get("cohort_id", cohort_id),
        "is_flagged": len(validation.flags) > 0,
        "flags": validation.flags,
        "status": "submitted",
    }


def _instrument_family(model: str) -> str:
    """Map instrument model name to family for cohort bucketing.

    Returns the broad instrument class, not the full model variant.
    This is the single authoritative source for the family string —
    both baseline.py and submit_to_benchmark() call through here so
    cohort_ids, dashboard scatter colors, and community TIC overlay
    groupings stay consistent.
    """
    model_lower = model.lower()
    if "timstof" in model_lower or "tims tof" in model_lower:
        return "timsTOF"
    if "astral" in model_lower:
        return "Astral"
    if "exploris" in model_lower:
        return "Exploris"
    if "lumos" in model_lower or "fusion" in model_lower:
        return "Lumos"
    if "eclipse" in model_lower:
        return "Eclipse"
    if "orbitrap" in model_lower:
        return "Orbitrap"
    return model
