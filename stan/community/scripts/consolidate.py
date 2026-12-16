"""Nightly consolidation script for the community benchmark.

Runs via GitHub Actions at 4am UTC:
1. Downloads all submissions/*.parquet from HF Dataset
2. Validates each submission
3. Computes cohort percentiles and community scores
4. Writes benchmark_latest.parquet and cohort_percentiles_latest.json back

Usage:
    python stan/community/scripts/consolidate.py

Requires HF_TOKEN environment variable.
"""

from __future__ import annotations

import io
import json
import logging
import os
import sys

import polars as pl

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

HF_DATASET_REPO = "brettsp/stan-benchmark"
COHORT_MINIMUM = 5


def _dedupe_by_fingerprint(df: pl.DataFrame) -> pl.DataFrame:
    """Collapse re-submissions of the same run, keeping the newest.

    `fingerprint` is the relay's own identity for an acquisition — it
    already refuses a duplicate at submit time with "fingerprint ...
    already exists". Consolidation did not honour it, so any run that
    reached the dataset more than once (a ``--force`` repopulate, a retry
    storm) counted once per copy in :func:`_compute_cohort_percentiles`.
    On 2026-08-26 that was 1,024 of 4,095 rows: 749 runs duplicated up to
    6x, every copy carrying identical metrics and differing only in
    ``submission_id`` and ``submitted_at``. A run weighted 6x skews the
    very percentile distribution the benchmark exists to publish.

    Keeps the newest submission per fingerprint: when a lab re-submits a
    run after re-searching it, the latest result is the one that should
    count. Rows with no fingerprint are passed through untouched rather
    than collapsed together — a null is not evidence of sameness.
    """
    if "fingerprint" not in df.columns:
        return df

    before = df.height
    keyed = df.filter(pl.col("fingerprint").is_not_null())
    unkeyed = df.filter(pl.col("fingerprint").is_null())
    if "submitted_at" in df.columns:
        keyed = keyed.sort("submitted_at", nulls_last=False)
    keyed = keyed.unique(subset=["fingerprint"], keep="last", maintain_order=True)

    out = pl.concat([keyed, unkeyed], how="diagonal_relaxed")
    dropped = before - out.height
    if dropped:
        logger.info(
            "Deduplicated %d re-submission(s) by fingerprint: %d -> %d rows "
            "(%d without a fingerprint kept as-is)",
            dropped, before, out.height, unkeyed.height,
        )
    return out


# Same acquisition = same instrument model, start time (to the second), DDA or
# DIA, and the same four counts.
_ACQ_COUNTS = ("n_precursors", "n_peptides", "n_proteins", "n_psms")


def _dedupe_by_acquisition(df: pl.DataFrame) -> pl.DataFrame:
    """Collapse copies of one acquisition stored under different file names.

    The fingerprint contains the file name, so ``run_1.raw`` and its renamed
    copy ``run_1-good.raw`` both counted: 237 extra rows of 3,601 on
    2026-12-16. Keeps the newest. The counts must match as well as the start
    time, so a date with no time of day cannot merge a day's runs. Rows with
    no start time or no counts pass through.
    """
    need = {"instrument_model", "run_date", "acquisition_mode"}
    if not need <= set(df.columns):
        return df
    counts = [pl.col(c).cast(pl.Int64, strict=False).fill_null(0).alias(f"_k_{c}")
              for c in _ACQ_COUNTS if c in df.columns]
    if not counts:
        return df
    work = df.with_row_index("_row").with_columns(
        # "2021-06-13T03:58:24.183543+00:00" and "...24+00:00" are one run.
        pl.col("run_date").cast(pl.Utf8, strict=False).str.slice(0, 19)
        .str.replace(" ", "T").alias("_k_start"),
        pl.col("acquisition_mode").str.to_lowercase().str.contains("dda").alias("_k_dda"),
        *counts,
    )
    names = [c.meta.output_name() for c in counts]
    usable = (
        (pl.col("_k_start").str.len_chars() == 19) & (pl.sum_horizontal(names) > 0)
    ).fill_null(False)
    keyed = work.filter(usable)
    if "submitted_at" in df.columns:
        keyed = keyed.sort(pl.col("submitted_at").cast(pl.Utf8, strict=False), nulls_last=False)
    keyed = keyed.unique(
        subset=["instrument_model", "_k_start", "_k_dda", *names], keep="last",
    )
    out = pl.concat([keyed, work.filter(~usable)]).sort("_row").select(df.columns)
    if out.height < df.height:
        logger.info("Collapsed %d renamed copies of the same acquisition: %d -> %d rows",
                    df.height - out.height, df.height, out.height)
    return out


def main() -> None:
    """Run nightly consolidation."""
    token = os.environ.get("HF_TOKEN", "")
    if not token:
        logger.error("HF_TOKEN not set")
        sys.exit(1)

    from huggingface_hub import HfApi

    api = HfApi(token=token)

    # 1. List all submission files
    logger.info("Listing submissions...")
    files = api.list_repo_files(repo_id=HF_DATASET_REPO, repo_type="dataset")
    submission_files = [f for f in files if f.startswith("submissions/") and f.endswith(".parquet")]
    logger.info("Found %d submission files", len(submission_files))

    if not submission_files:
        logger.info("No submissions to consolidate")
        return

    # 2. Download and concatenate all submissions
    from huggingface_hub import hf_hub_download

    dfs: list[pl.DataFrame] = []
    for fname in submission_files:
        try:
            local_path = hf_hub_download(
                repo_id=HF_DATASET_REPO,
                filename=fname,
                repo_type="dataset",
                token=token,
            )
            df = pl.read_parquet(local_path)
            dfs.append(df)
        except Exception:
            logger.exception("Failed to read %s — skipping", fname)

    if not dfs:
        logger.warning("No valid submissions loaded")
        return

    all_submissions = pl.concat(dfs, how="diagonal_relaxed")
    logger.info("Total submissions: %d", all_submissions.height)

    all_submissions = _dedupe_by_fingerprint(all_submissions)
    all_submissions = _dedupe_by_acquisition(all_submissions)

    # 3. v1.0 normalization — splits into v1 / historical / quarantine.
    # Shared with migrate_v1.py so the nightly run stays in lockstep with
    # the one-shot migration.
    from stan.community.normalize_v1 import normalize

    splits = normalize(all_submissions)

    # Cohort percentiles + community scores are computed against the v1
    # cohort only — historical rows are reference-only and shouldn't
    # influence rankings on the official leaderboard.
    cohort_stats = _compute_cohort_percentiles(splits["v1"])
    scored_v1 = _compute_community_scores(splits["v1"], cohort_stats)

    # 5. Separate flagged vs clean within v1
    has_flag = "is_flagged" in scored_v1.columns
    if has_flag:
        flagged = scored_v1.filter(pl.col("is_flagged").fill_null(False))
        clean = scored_v1.filter(~pl.col("is_flagged").fill_null(False))
    else:
        flagged = scored_v1.head(0)
        clean = scored_v1

    # 6. Upload results
    _upload_parquet(api, token, clean, "benchmark_latest.parquet")
    if flagged.height > 0:
        _upload_parquet(api, token, flagged, "benchmark_flagged.parquet")
    if splits["historical"].height > 0:
        _upload_parquet(api, token, splits["historical"], "benchmark_historical.parquet")
    if splits["quarantine"].height > 0:
        _upload_parquet(api, token, splits["quarantine"], "benchmark_quarantine.parquet")

    _upload_json(api, token, cohort_stats, "cohort_stats/cohort_percentiles_latest.json")

    logger.info(
        "Consolidation complete. v1 clean=%d flagged=%d, historical=%d, quarantine=%d",
        clean.height, flagged.height, splits["historical"].height, splits["quarantine"].height,
    )


def _compute_cohort_percentiles(df: pl.DataFrame) -> dict:
    """Compute percentile arrays per cohort for scoring."""
    cohorts: dict = {}

    for cohort_id in df["cohort_id"].unique().to_list():
        cohort_df = df.filter(pl.col("cohort_id") == cohort_id)
        n = cohort_df.height

        stats: dict = {"n_submissions": n}

        if n >= COHORT_MINIMUM:
            for metric in [
                # Primary IDs
                "n_precursors", "n_peptides", "n_proteins",
                "n_psms", "n_peptides_dda",
                # Scoring inputs
                "median_cv_precursor", "ips_score",
                "pct_delta_mass_lt5ppm", "ms2_scan_rate",
                # Chromatography / signal — used as reference lines
                # on the local dashboard's Trends tab. Adding here so
                # the Sparkline component can overlay a community
                # median on MS1 Signal / FWHM / Points-Across-Peak
                # cards once the next consolidation run completes.
                "ms1_signal", "ms2_signal", "fwhm_rt_min",
                "median_points_across_peak", "peak_capacity",
                "dynamic_range_log10",
                "median_mass_acc_ms1_ppm", "median_mass_acc_ms2_ppm",
            ]:
                if metric in cohort_df.columns:
                    values = cohort_df[metric].drop_nulls().sort().to_list()
                    stats[metric] = values

        cohorts[cohort_id] = stats

    return cohorts


def _compute_community_scores(df: pl.DataFrame, cohort_stats: dict) -> pl.DataFrame:
    """Recompute community_score for each submission based on cohort percentiles."""
    scores: list[float] = []

    for row in df.iter_rows(named=True):
        cohort_id = row.get("cohort_id", "")
        cohort = cohort_stats.get(cohort_id, {})
        mode = (row.get("acquisition_mode") or "").lower()

        if cohort.get("n_submissions", 0) < COHORT_MINIMUM:
            scores.append(0.0)
            continue

        if "dia" in mode:
            score = _dia_score(row, cohort)
        elif "dda" in mode:
            score = _dda_score(row, cohort)
        else:
            score = 0.0

        scores.append(round(score, 1))

    return df.with_columns(pl.Series("community_score", scores, dtype=pl.Float32))


def _dia_score(row: dict, cohort: dict) -> float:
    """DIA composite score within cohort."""
    return (
        0.40 * _pctile(row.get("n_precursors", 0), cohort.get("n_precursors", []))
        + 0.25 * _pctile(row.get("n_peptides", 0), cohort.get("n_peptides", []))
        + 0.20 * (100 - _pctile(row.get("median_cv_precursor", 0), cohort.get("median_cv_precursor", [])))
        + 0.15 * _pctile(row.get("ips_score", 0), cohort.get("ips_score", []))
    )


def _dda_score(row: dict, cohort: dict) -> float:
    """DDA composite score within cohort."""
    return (
        0.35 * _pctile(row.get("n_psms", 0), cohort.get("n_psms", []))
        + 0.25 * _pctile(row.get("n_peptides_dda", 0), cohort.get("n_peptides_dda", []))
        + 0.20 * _pctile(row.get("pct_delta_mass_lt5ppm", 0), cohort.get("pct_delta_mass_lt5ppm", []))
        + 0.20 * _pctile(row.get("ms2_scan_rate", 0), cohort.get("ms2_scan_rate", []))
    )


def _pctile(value: float, sorted_values: list) -> float:
    """Percentile rank of value within sorted_values (0–100)."""
    if not sorted_values:
        return 50.0
    n = len(sorted_values)
    below = sum(1 for v in sorted_values if v < value)
    equal = sum(1 for v in sorted_values if v == value)
    return min(100.0, max(0.0, (below + 0.5 * equal) / n * 100))


def _upload_parquet(api, token: str, df: pl.DataFrame, path_in_repo: str) -> None:
    """Upload a Polars DataFrame as parquet to HF Dataset."""
    buf = io.BytesIO()
    df.write_parquet(buf)
    buf.seek(0)
    api.upload_file(
        path_or_fileobj=buf,
        path_in_repo=path_in_repo,
        repo_id=HF_DATASET_REPO,
        repo_type="dataset",
    )
    logger.info("Uploaded %s (%d rows)", path_in_repo, df.height)


def _upload_json(api, token: str, data: dict, path_in_repo: str) -> None:
    """Upload a dict as JSON to HF Dataset."""
    buf = io.BytesIO(json.dumps(data, default=str).encode())
    buf.seek(0)
    api.upload_file(
        path_or_fileobj=buf,
        path_in_repo=path_in_repo,
        repo_id=HF_DATASET_REPO,
        repo_type="dataset",
    )
    logger.info("Uploaded %s", path_in_repo)


if __name__ == "__main__":
    main()
