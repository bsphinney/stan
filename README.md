<p align="center">
  <a href="https://community.stan-proteomics.org"><img src="docs/screenshots/stan-banner.png" alt="STAN: automated QC for proteomics mass spectrometers. Know your instrument." width="880"></a>
</p>

<h1 align="center">STAN — Standardized proteomic Throughput ANalyzer</h1>

<p align="center"><em>Know your instrument.</em></p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-Academic-blue.svg" alt="License: STAN Academic"></a>
  <a href="https://creativecommons.org/licenses/by/4.0/"><img src="https://img.shields.io/badge/Data_License-CC_BY_4.0-green.svg" alt="Dataset: CC BY 4.0"></a>
  <a href="https://www.python.org/"><img src="https://img.shields.io/badge/Python-3.10%2B-blue.svg" alt="Python 3.10+"></a>
  <a href="https://github.com/bsphinney/stan"><img src="https://img.shields.io/github/stars/bsphinney/stan?style=social" alt="Star STAN on GitHub"></a>
</p>

<p align="center">
  <a href="https://community.stan-proteomics.org"><b>Community benchmark</b></a> ·
  <a href="https://ucd.stan-proteomics.org"><b>Live dashboard (UC Davis)</b></a> ·
  <a href="#quick-install--pick-your-mode"><b>Install</b></a> ·
  <a href="docs/user_guide.md"><b>User guide</b></a> ·
  <a href="https://community.stan-proteomics.org/arcade"><b>Arcade</b></a> ·
  <a href="https://community.stan-proteomics.org/museum"><b>Museum</b></a>
</p>

<p align="center">⭐ <b>Find STAN useful?</b> <a href="https://github.com/bsphinney/stan">Star the repo</a> with the <b>Star</b> button at the top right of this page. It takes one click and helps other labs find it.</p>

STAN watches the place where your instruments' finished raw files land, runs a standardized DIA-NN or Sage search on every HeLa QC injection, and scores the result against your instrument's historical cohort. It can also gate each run against pass/fail thresholds you write (none ship, so every run passes until you do). A web dashboard tracks everything. Community benchmark submission is opt-in.

**Author**: Brett Stanley Phinney, UC Davis Proteomics Core · **Version**: see [CHANGELOG.md](CHANGELOG.md) (first public release: 1.0.0, 2026-05-30) · **License**: [STAN Academic License](LICENSE), free for academic and non-profit use

> 📖 **Installing STAN?** [Give it to an AI coding agent](#quick-install--pick-your-mode): copy one prompt, and it adapts the install to your lab. For daily use, the dashboard tour and troubleshooting, see the [**User Guide**](docs/user_guide.md).

---

## See it running

Every screenshot below is from a live, public site: the UC Davis Proteomics Core's own dashboard at [ucd.stan-proteomics.org](https://ucd.stan-proteomics.org) and the community benchmark at [community.stan-proteomics.org](https://community.stan-proteomics.org). The high-throughput plate and the maintenance log are the real dashboard showing simulated data, because the live ones name customers and staff. Click any image to open it full size.

### The dashboard: one instrument's health at a glance

<p align="center">
  <a href="docs/screenshots/dashboard-this-week.png"><img src="docs/screenshots/dashboard-this-week.png" alt="This Week's QCs tab: a DIA window drift alert above per-run gauges for precursors, peptides, proteins and IPS" width="880"></a>
</p>

**This Week's QCs.** Each HeLa run is placed against that instrument's own history, and problems are named at the top of the page. Here STAN has flagged diaPASEF window drift on the timsTOF HT.

<table>
<tr>
<td width="50%" valign="top">
<a href="docs/screenshots/dashboard-ion-cloud.png"><img src="docs/screenshots/dashboard-ion-cloud.png" alt="Ion cloud for a healthy run: ions sit inside the diaPASEF isolation windows"></a>
<br><b>Ion mobility cloud, healthy run.</b> MS1 features by charge state, plotted over the diaPASEF isolation windows. The ions sit inside the windows.
</td>
<td width="50%" valign="top">
<a href="docs/screenshots/dashboard-ion-cloud-drifted.png"><img src="docs/screenshots/dashboard-ion-cloud-drifted.png" alt="Ion cloud for a drifted run: the ion band has slipped below the isolation windows"></a>
<br><b>Ion mobility cloud, drifted run.</b> Two days later the ion band has slipped below the windows, and the run identified far fewer precursors. STAN scores this on every Bruker DIA run.
</td>
</tr>
<tr>
<td width="50%" valign="top">
<a href="docs/screenshots/dashboard-peg-watch.png"><img src="docs/screenshots/dashboard-peg-watch.png" alt="PEG Watch tab: PEG share of MS1 over time with contamination episodes marked"></a>
<br><b>PEG contamination.</b> PEG Watch tracks the polyethylene-glycol ladder in every QC run, marks contamination episodes, and shows which oligomers are present.
</td>
<td width="50%" valign="top">
<a href="docs/screenshots/dashboard-trends.png"><img src="docs/screenshots/dashboard-trends.png" alt="Trends tab: precursors, peptides and proteins over time by gradient"></a>
<br><b>Trends.</b> Precursors, peptides, proteins, IPS, peak width, mass accuracy and more over time, split by gradient, with maintenance events marked.
</td>
</tr>
</table>

<p align="center">
  <a href="docs/screenshots/dashboard-tic-overlay.png"><img src="docs/screenshots/dashboard-tic-overlay.png" alt="TIC overlay of the last seven days of 60 SPD QC runs" width="880"></a>
</p>

**TIC overlay.** The last week's chromatograms on one plot, filterable by QC, sample or blank and by gradient. Shown here: the week's 15 QC runs at 60 SPD. A trace that leaves the pack points to the LC or the spray.

### Maintenance, LC health and utilization

<table>
<tr>
<td width="50%" valign="top">
<a href="docs/screenshots/dashboard-maintenance.png"><img src="docs/screenshots/dashboard-maintenance.png" alt="Maintenance and downtime calendar with its event log (simulated entries)"></a>
<br><b>Maintenance and downtime.</b> Column changes, source cleans, calibrations, PMs and downtime spans for every instrument on one timeline, with the log underneath. STAN adds its own entries when it detects a clog. <i>Simulated entries.</i>
</td>
<td width="50%" valign="top">
<a href="docs/screenshots/dashboard-utilization.png"><img src="docs/screenshots/dashboard-utilization.png" alt="Instrument health tiles, monthly acquisition throughput and duty cycle"></a>
<br><b>Utilization.</b> Acquisitions, success rate, monthly throughput and duty cycle, read from the instrument's own acquisition history.
</td>
</tr>
<tr>
<td width="50%" valign="top">
<a href="docs/screenshots/dashboard-evosep-column-health.png"><img src="docs/screenshots/dashboard-evosep-column-health.png" alt="Evosep column health panel with backpressure statistics and flagged runs"></a>
<br><b>Evosep column health.</b> Backpressure from the Evosep's own logs gives days and injections on the column, and flags clogs and unseated Evotips run by run.
</td>
<td width="50%" valign="top">
<a href="docs/screenshots/dashboard-plate-96well.png"><img src="docs/screenshots/dashboard-plate-96well.png" alt="96-well plate view showing which wells completed"></a>
<br><b>96-well plate view.</b> The latest plate from the acquisition queue, well by well: completed, failed or still running.
</td>
</tr>
</table>

### High-throughput plates

<p align="center">
  <a href="docs/screenshots/dashboard-ht-plate.png"><img src="docs/screenshots/dashboard-ht-plate.png" alt="HT tab: a 96-well plate coloured by total ion current, with HeLa standards and flagged wells (simulated submission)" width="880"></a>
</p>

**The HT tab.** Enter a submission number and STAN lays every run out on its 96-well plate, coloured by signal. HeLa standards in the queue are marked, edge wells are compared with the interior, and wells that look unlike their plate-mates are outlined. *Simulated submission.*

<table>
<tr>
<td width="50%" valign="top">
<a href="docs/screenshots/dashboard-ht-queue-trend.png"><img src="docs/screenshots/dashboard-ht-queue-trend.png" alt="Queue trend: HeLa standards and sample signal by injection order (simulated)"></a>
<br><b>Queue trend.</b> The HeLa standards across the queue show whether the instrument is losing depth as the plate runs.
</td>
<td width="50%" valign="top">
<a href="docs/screenshots/dashboard-ht-rerun.png"><img src="docs/screenshots/dashboard-ht-rerun.png" alt="Needs re-run list with the numbers behind each flag (simulated)"></a>
<br><b>Needs re-run.</b> Each flagged sample comes with its well and the numbers behind the flag, and the list exports as a ready-made sample queue.
</td>
</tr>
</table>

### The community benchmark: how does your instrument compare?

<p align="center">
  <a href="https://community.stan-proteomics.org"><img src="docs/screenshots/community-home.png" alt="Community benchmark home page with run, lab and instrument counts" width="880"></a>
</p>

<table>
<tr>
<td width="50%" valign="top">
<a href="docs/screenshots/community-reference-ranges.png"><img src="docs/screenshots/community-reference-ranges.png" alt="Reference range cards per instrument, gradient and load"></a>
<br><b>Reference ranges.</b> One card per instrument model, gradient and load: the median and middle half of precursors, peptides and proteins.
</td>
<td width="50%" valign="top">
<a href="docs/screenshots/community-depth-by-platform.png"><img src="docs/screenshots/community-depth-by-platform.png" alt="Violin plots of identification depth by platform and gradient"></a>
<br><b>Identification depth by platform.</b> One violin per instrument and gradient, so like is compared only with like.
</td>
</tr>
</table>

The benchmark is young: today almost every run comes from one facility. [Add your lab](https://community.stan-proteomics.org/#join) and the ranges become a real cross-lab reference. Only run-level metrics leave your building; see [Community benchmark](#community-benchmark).

### The Arcade: because QC runs take a while

Five games are built into the dashboard, with a high-score board. [Play them in your browser](https://community.stan-proteomics.org/arcade).

<table>
<tr>
<td width="50%" valign="top">
<a href="https://community.stan-proteomics.org/static/keratin-invaders.html"><img src="docs/screenshots/arcade-keratin-invaders.png" alt="Keratin Invaders: rows of keratin contaminants descending on a HEPA filter"></a>
<br><b>Keratin Invaders.</b> Filter the hair before it ruins your HeLa digest. Cats have three times the hit points, because cat hair is forever.
</td>
<td width="50%" valign="top">
<a href="https://community.stan-proteomics.org/static/mzork.html"><img src="docs/screenshots/arcade-mzork.png" alt="m/zork: a green-on-black text adventure set in a proteomics core"></a>
<br><b>m/zork.</b> A text adventure in a proteomics core at 11:47 PM. The master DIA-NN library has gone missing.
</td>
</tr>
<tr>
<td width="50%" valign="top">
<a href="https://community.stan-proteomics.org/static/massmatch.html"><img src="docs/screenshots/arcade-mass-match.png" alt="Mass Match: a match-3 board of mass spectrometer tiles"></a>
<br><b>Mass Match.</b> Match three instruments and keep the PEG off your column.
</td>
<td width="50%" valign="top">
<a href="https://community.stan-proteomics.org/static/coredefense.html"><img src="docs/screenshots/arcade-core-defense.png" alt="Core Defense: a tower defense map from the autosampler to the mass spec"></a>
<br><b>Core Defense.</b> Tower defense where the creeps are keratin, PEG, salt and air bubbles, and nothing gets to the mass spec.
</td>
</tr>
</table>

<p align="center">
  <a href="https://community.stan-proteomics.org/static/karatemass.html"><img src="docs/screenshots/arcade-karatemass.png" alt="KarateMass: two fighters facing off, DIA-NN versus an LCQ Deca XP" width="880"></a>
</p>

**KarateMass.** Earn your belt one instrument at a time, from the LCQ Deca XP up to the Astral. Each opponent fights only with the MS2 modes its real instrument supports.

### The Museum

<p align="center">
  <a href="https://community.stan-proteomics.org/museum"><img src="docs/screenshots/museum.png" alt="STAN Historical Mass Spec QC Museum" width="880"></a>
</p>

Two decades of QC injections at the UC Davis Proteomics Core, from the LTQ ion trap to today: an instrument timeline, a long-run trend chart and BSA coverage maps.

---

## What it is

Proteomics core facilities need continuous, automated QC. The existing options are either vendor-locked (Bruker ProteoScape), expensive, or require bespoke scripting. STAN is a source-available alternative (free for academic and non-profit use) that runs on the lab's SLURM cluster or on a separate Linux box (running it on the instrument workstation itself is possible but not recommended; see the modes below). It reads Bruker `.d` directories and Thermo `.raw` files natively, and calls DIA-NN or Sage as subprocesses — no proprietary middleware.

The approach is watcher-based: a daemon monitors your acquisition directory, waits for each file to finish writing (vendor-specific stability detection), identifies DIA vs. DDA acquisition mode from the raw file itself, dispatches the appropriate search engine, extracts a fixed set of QC metrics, and gates the result against configurable thresholds. Everything lands in a local SQLite database and is visible on a single-page dashboard. On a SLURM cluster (Mode C), a login-node cron job does the watching instead and submits one SLURM job per raw file.

The community benchmark uses a frozen FASTA + spectral library so that precursor and PSM counts are comparable across labs. Submission is run-level metrics plus the QC run's file name (which you can turn off) — no raw files and no sample metadata leave your building. A public leaderboard is hosted at [community.stan-proteomics.org](https://community.stan-proteomics.org), faceted by instrument family, gradient length (SPD), and injection amount.

---

## Quick install — pick your mode

**Let an AI coding agent install it.** Every lab's instruments, storage, cluster and IT rules
are different, so there is no one installer that fits. An agent that can run commands
(Claude Code, Codex, Cursor, Aider or similar) can look at your setup, ask you what it
can't see, and adapt. Start it on the machine that will run STAN, and paste this:

```text
Install STAN, the proteomics QC tool at https://github.com/bsphinney/stan, for our lab.
First read https://raw.githubusercontent.com/bsphinney/stan/main/INSTALL_FOR_AGENTS.md
and follow it. Ask me its Step 1 questions before you install anything. Tell me which
mode you chose and why. Stop and ask me before any step that needs administrator rights,
a license acceptance, my email address, or a change on an instrument PC. When you finish,
give me the report described in its "Report back" section.
```

[`INSTALL_FOR_AGENTS.md`](INSTALL_FOR_AGENTS.md) holds the rules, version pins and success
checks that the agent follows, and the agent stops to ask you before anything that needs
your consent. **Installing by hand?** Follow the same file; it is written so a person can too.

It picks one of three modes with you:

| Mode | Where searches run | Use it when | Install guide |
|---|---|---|---|
| **C — SLURM cluster** (recommended) | On the lab's cluster. Instrument PCs only copy raw files. | You have a SLURM account, shared storage the instruments can reach, and someone to keep a cron job running. | [`docs/INSTALL_MODE_C_HPC.md`](docs/INSTALL_MODE_C_HPC.md) |
| **B — separate Linux box (native or WSL2)** | On one Linux machine that is not an acquisition PC. Instrument PCs only copy raw files. | You have no cluster, but you do have a spare Linux machine, or a Windows workstation that can run WSL2. | [`docs/INSTALL_MODE_B_LINUX.md`](docs/INSTALL_MODE_B_LINUX.md), plus [`docs/INSTALL_MODE_B_WSL.md`](docs/INSTALL_MODE_B_WSL.md) for WSL2 |
| **A — instrument PC (Windows)** ⚠️ not recommended | On the acquisition PC itself. | The instrument PC is the only machine you have. Read its warning first. | [`docs/INSTALL_MODE_A_WINDOWS.md`](docs/INSTALL_MODE_A_WINDOWS.md) |

### Mode A — instrument PC (Windows)

Not recommended: searches on the acquisition PC have frozen a timsTOF mid-run. If it is
your only machine, follow [`docs/INSTALL_MODE_A_WINDOWS.md`](docs/INSTALL_MODE_A_WINDOWS.md).

---

## The dashboard

Open `http://localhost:8421` after `stan dashboard`. The main tabs:

- **This Week's QCs** — gauge, weekly table, or metric-matrix view of recent HeLa runs. IPS badge front and center.
- **QC History** — every run, sortable and filterable. Click a row for the full modal: metric breakdown, gate verdicts, PEG lollipop chart, diaPASEF drift cloud (Bruker), 4DFF Ion Cloud (Bruker, optional).
- **Trends** — longitudinal sparklines for IPS, precursor/PSM count, peptide count, iRT deviation, TIC area, column age. Maintenance events render as vertical markers.
- **PEG** (PEG Watch) — each instrument's PEG history: timeline with auto-detected contamination episodes, a daily calendar, the oligomer-ladder fingerprint, PEG per LC-column period, what PEG costs in precursors, the community PEG leaderboard, and an Evosep vs other LC comparison. Deep link `?tab=peg`. See [`docs/PEG_WATCH.md`](docs/PEG_WATCH.md).
- **Sample Health** — non-QC Bruker `.d` acquisitions monitored for TIC dropout and injection failures.
- **Fleet** — all instruments on the shared drive in one view; send remote commands.
- **Config** — live view of `instruments.yml` and `thresholds.yml`.
- **Community** — your benchmark standing within your cohort, submission log, TIC overlay vs. community runs, and a **Sync** button that pushes eligible runs to the public benchmark (pseudonym generated on first use; the count shown is what would actually be sent).
- **Arcade** — retro mini-games with global community leaderboard (opt-in).
- **Museum** — interactive historical QC archive: 28,812 unique BSA/HSA QC injections (2005–2026) and 8,918 HeLa QC runs across every instrument era the UC Davis Proteomics Core has operated, with the searched BSA runs done in Sage v0.14.7. Timeline, trend chart, coverage maps, and "Then vs Now" comparison panel. See `docs/MUSEUM_DEPLOY.md` to deploy the standalone page to the community HF Space.

---

## Architecture

```
Raw data dir (watched by watcher daemon)
    │  file stable for stable_secs
    ▼
detector.py → reads .d/analysis.tdf or .raw metadata → DIA or DDA?
    │
    ├─ DIA → diann.py → SLURM job → report.parquet
    └─ DDA → sage.py  → SLURM job → results.sage.parquet
                                │
                        extractor.py + chromatography.py
                                │
                        evaluator.py → PASS / WARN / FAIL
                            │                │
                    SQLite (Hive)      queue.py (HOLD flag)
                            │
                    dashboard (FastAPI + React, port 8421)
                            │
                    community/submit.py → HF Dataset
```

---

## Key design decisions

- **Precursor count (DIA) and PSM count (DDA) are the primary metrics** — not protein count. Protein count is confounded by FASTA choice and inference settings and is shown only as a contextual secondary. This is what makes cross-lab comparison valid.
- **Community benchmark is the cross-lab surface** — submissions are compared only within `(instrument family, SPD bucket, injection amount bucket)`. Opt-in; default off.
- **Privacy** — raw files never leave your lab. Only run-level metrics are submitted, along with each QC run's file name. The community site and its API never show the file name, but it is stored in the public dataset, so keep patient, customer and project identifiers out of QC file names, or set `STAN_STRIP_RUN_NAME=1` to send none. Serial numbers are stored server-side but never exposed in the API or downloads.
- **SPD-first cohort bucketing** — cohorts are keyed on samples-per-day, not gradient minutes, because SPD directly encodes throughput intent. The layered SPD resolution chain reads Bruker method XML first, then TDF metadata, then gradient frame span, then filename tokens.
- **All three modes share the same `stan.db` schema** — a run processed locally on an instrument PC looks identical in the database to one processed via SLURM on a cluster.

---

## Supported instruments

| Vendor | Models | Raw format | Modes |
|---|---|---|---|
| Bruker | timsTOF Ultra 2, Ultra, HT, Pro 2, SCP | `.d` directory | diaPASEF, ddaPASEF |
| Thermo | Astral, Exploris 480/240, Orbitrap Fusion Lumos, Eclipse | `.raw` file | DIA, DDA |

---

## Key metrics

| Metric | Modes | What it tells you |
|---|---|---|
| **IPS** (0–100) | DIA + DDA | Cohort-calibrated composite of precursor/PSM + peptide + protein depth. The single number to check first. |
| **Precursor count @ 1% FDR** | DIA | Primary DIA metric. |
| **PSM count @ 1% FDR** | DDA | Primary DDA metric. |
| **Peptide count** | both | Secondary depth metric. |
| **Protein count** | both | Contextual. Never used for ranking. |
| **Missed cleavage rate** | both | Digestion quality. Healthy: < 0.15. |
| **Median CV (precursor)** | DIA, replicates | Quantitative reproducibility. Healthy timsTOF Ultra: 4–9%. |
| **iRT max deviation** | DIA | Retention-time drift from the empirical cIRT panel. |
| **Points across peak** | both | Median MS2 scans per elution peak. Quantitation quality. |
| **PEG share of MS1** + PEG class | Bruker + Thermo | MS1 scan for the polyethylene-glycol ladder. The share is compared only within one instrument family. Thermo on Hive reads through the ThermoRawFileParser container. |
| **diaPASEF window drift** | Bruker | Detects MS2 windows walking off their 1/K0 calibration. |

Full definitions, reference ranges, and formulas: [`docs/user_guide.md`](docs/user_guide.md) and [`docs/ips_metric.md`](docs/ips_metric.md).

---

## Community benchmark

| | |
|---|---|
| Public dashboard | [community.stan-proteomics.org](https://community.stan-proteomics.org) · [HF Space](https://huggingface.co/spaces/brettsp/stan) |
| Public dataset | [huggingface.co/datasets/brettsp/stan-benchmark](https://huggingface.co/datasets/brettsp/stan-benchmark) · CC BY 4.0 |

To take part: put a pseudonym in `display_name` in `community.yml` and run `stan community-claim` (it emails a 6-digit code and stores an auth token), set `community_submit: true`, then run `stan submit-all` (or press **Sync** on the dashboard's Community tab). The watcher never submits by itself, so schedule `stan submit-all` if you want regular submissions. Submissions go through the HF Space relay — no HF token required on your end. Each install guide has the exact steps.

DDA runs with ion-trap MS2 are searched locally but not sent to the benchmark for now (v1.2.28); they wait until the site shows them apart from Orbitrap MS2.

Three tracks: Track A (DDA, PSM primary), Track B (DIA, precursor primary), Track C (both within 24 h from the same instrument — unlocks a six-axis radar fingerprint).

**Evosep PEG Watch** is a separate, opt-in channel: `peg_share: true` in `community.yml`, then `stan peg-sync` sends per-run PEG (never file names) to the relay's PEG board, ranked within instrument family × Evosep method. It needs no community search. See [`docs/PEG_WATCH.md`](docs/PEG_WATCH.md).

---

## Implementation Status

What ships today vs. what's still planned.

<details>
<summary><b>Show the full status table</b></summary>

| Component | Status | Notes |
|---|---|---|
| CLI (65 commands) | Done | Full list in `docs/user_guide.md`. |
| Watcher daemon | Done | File-stability detection, hot-reloaded config, recursive monitoring, startup catch-up sweep. Each start writes a log to `<config dir>/logs/watch_<ts>.log`. |
| Acquisition mode detection | Done | Bruker via `analysis.tdf.Frames.MsmsType`; Thermo from the data-dependent mark in its own scan filters, via ThermoRawFileParser; method name, then file name, only if scans cannot be read. |
| Local DIA-NN execution | Done | Default. Subprocess on the machine that runs `stan watch` (Mode B box, or the instrument PC in Mode A), community-standard params. |
| Local Sage execution | Done | Default. Bruker `.d` native, Thermo `.raw` via ThermoRawFileParser → mzML. Ion-trap MS2 is detected per run and searched at ±0.35 Da (v1.2.28). |
| SLURM HPC execution (optional) | Done | Mode C: a login-node cron runs `stan hive-dispatch`, which submits one `stan hive-process` job per raw file. See `docs/INSTALL_MODE_C_HPC.md`. The older per-instrument `execution_mode: slurm` path (the watcher submits over SSH with `paramiko`, the `[hpc]` extra) still exists but is not for new installs. |
| Metric extraction (DIA + DDA) | Done | Polars-based, from `report.parquet` and `results.sage.parquet`. |
| IPS scoring | Done | 3-component depth composite (precursors / peptides / proteins), 0–100, percentile-mapped against an `(instrument family, SPD bucket)` cohort. See `docs/ips_metric.md`. |
| QC gating + HOLD flag | Done | Hard gates with plain-English diagnosis. |
| Column health | Done | TIC AUC + peak RT trend analysis. |
| SQLite database | Done | All metrics, gate results, sample-health verdicts, maintenance events, PEG/drift breakdowns, 4DFF features-by-charge (`feature_clouds`). |
| PostgreSQL / PG Farm backend | Done | Optional central source-of-truth for Hive bulk + fleet dashboards. `STAN_DB_BACKEND=pg`; single-lab installs stay on SQLite. See `docs/PG_FARM.md`. |
| Egress-aware PG readers (v1.1.8) | Done | PG Farm bills every byte read out of it. The dashboard mirror is xmin-fingerprinted, so a quiet refresh costs ~3 KB instead of 73 MB. The Hive crons ask PG only about what is new. Together they cut ~20 GB/day to well under 1 GB/day. See `docs/PG_FARM.md` → "Egress is billed". |
| Parallel ingest sharding | Done | `stan ingest-orphans --shard N/M` for SLURM-array recovery of orphaned parquets. |
| FastAPI dashboard backend | Done | All routes wired (runs, trends, instruments, thresholds, fleet, community, PEG, drift, 4DFF, sample-health, hide). Swagger at `/docs`. |
| Single-file React dashboard | Done | `stan/dashboard/public/index.html`, React + Babel via CDN. Tabs listed under "The dashboard" above. |
| Historical QC Museum | Done | `stan/dashboard/public/museum.html` — 28,812 unique BSA/HSA QC injections 2005–2026 and 8,918 HeLa runs, the searched subset in Sage; timeline, trend chart (log-scale), BSA coverage maps, Then vs Now table. Deploy guide: `docs/MUSEUM_DEPLOY.md`. |
| Setup wizard | Done | 6 questions, dedupes `instruments.yml`, offers baseline at the end. |
| Baseline builder | Done | Recursive discovery, auto-detect gradient/LC, pre-flight DIA-NN/Sage tests, resume on interrupt, scheduling (now / tonight / weekend). |
| Windows installer + updater | Done | `stan.bat` — single entry point: installs on first run, self-updates on every run, supervises the watcher. `install-stan.bat` handles the one-time install step internally. |
| timsTOF → Flinders raw copier | Done | `scripts/install_flinders_copy.bat` — scheduled task on the instrument PC, every 5 min. Pure PowerShell + `robocopy`; no Python, no STAN install, nothing resident between passes. Mirrors the local layout: timsControl acquires into `D:\Data\Aug26\`, so the run lands in `tTOF_HT\Aug26\`, reusing an existing folder that means that month if it is spelled differently (`july26` → `JUL26`). A run is finished when its file-count + byte total is unchanged across two passes — a `.d` is a directory, so its mtime does not move when a file inside it grows. Copy-only; the source is never touched. |
| Community submission | Done | Hard gates, soft flags, asset MD5 verification, no HF token needed (relay). |
| Community sync button | Done | Dashboard Community tab; mints a pseudonym if the install has none. Refused on the public read-only host. |
| Community sync cron | Done | Hive, every 6 h (`scripts/cron_community_sync.sh`). Idempotent via `submitted_to_benchmark`. |
| Community auth token | Done | `stan community-claim` (or `stan setup`) claims a pseudonym via an emailed code; relay enforces `X-STAN-Auth` on PATCH, and from relay 1.9.0 / STAN 1.2.18 checks it on every submission (`name_verified`; a claimed name with the wrong token is refused, no token still accepted unverified); a name that differs from another email's claimed name only in case or spacing cannot be claimed. |
| Community FASTA | Done | UniProt human + universal contaminants, MD5-verified, auto-downloaded on first need. |
| Community speclibs | Done | HeLa empirical libraries for timsTOF (`hela_timstof_202604.parquet`) and Orbitrap/Astral (`hela_orbitrap_202604.parquet`) on HF Dataset; MD5-verified at submission time. |
| Cohort scoring + percentiles | Done | Computed nightly within `(family, SPD, amount)` cohorts. |
| HF Space community dashboard | Done | Live at `community.stan-proteomics.org`. |
| Arcade → shared leaderboard | Done | Game over prompts for an optional name + affiliation and posts to `POST /api/arcade/score`; scores live in the PG Farm `arcade_scores` table (shared by every install) or local SQLite when there is no PG. The public dashboard reads the board and refuses writes (`STAN_DASHBOARD_READONLY`). The HF Space relay endpoints are still undeployed and are only a read fallback. |
| Bruker `.d` XML method-tree parser | Done | Reads `<N>.m/submethods.xml`, `hystar.method`, `SampleInfo.xml` for authoritative SPD + Evosep detection. |
| `validate_spd_from_metadata()` | Done | XML → MethodName → `Frames.Time` span fallback chain. |
| SPD on non-QC acquisitions | Done | `sample_health.spd`, resolved per-file at ingest (metadata, then filename token — never the cohort default). Backfill with `stan fix-sample-spds`. Lets the dashboard's TIC overlay filter Sample and Blank traces by gradient instead of dropping them. |
| Per-instrument utilisation capacity | Done | Utilisation is scored against each instrument's two most-used gradients (`spd_usage_by_instrument()`), not a fixed Evosep 100/60 pair. |
| `detect_lc_system()` | Done | Evosep vs custom from `.d` method tree + TrayType; powers the LC filter on the community TIC overlay. |
| Cohort attributes per run (v1.2.16, P3a) | Done | `lc_model` (`detect_lc_model`: Thermo DriverIds, Bruker HyStar method), `lc_flow` (`stan setup` / `add-watch --lc-flow` / dispatch.yml), `amount_source` (declared / parsed / assumed, `stan/community/amount.py`) and `faims` (`cv=` in Thermo scan filters) stamped at ingest and sent to the relay (1.7.0). Amount conflicts and amounts above 5,000 ng are held back from submission. PG gets the columns by `migrations/2026-10-05_runs_lc_faims.sql` (owner, pending); until then the PG writer skips them. Hive has no `fisher_py`, so Hive Thermo runs record FAIMS as unknown. |
| Labs counted as facilities (v1.2.18, relay 1.9.0, P3c) | Done | Admin-written `identity/facilities.json` (`scripts/set_facilities.py`, `scripts/community_facilities.json`) maps an opaque id (`f1` = UC Davis) to a facility's lab names and its 'Anonymous Lab' window; `/api/leaderboard` publishes `facility`, and every lab count on the community page (and the TIC summaries) counts facilities. |
| Read-time amount and FAIMS check (v1.2.17, relay 1.8.0, P3b) | Done | The relay works out `amount_check`, `faims` and `faims_source` from the run's file name, which the site and API never serve (it is in the public dataset; see Privacy above). Runs whose file name contradicts the stored amount are held back from every range and ranking and listed under the submissions table; FAIMS runs form their own cohorts ("· FAIMS"), with no filter. Stored data unchanged (P4 corrects it). |
| Real acquisition-date preservation | Done | Bruker `analysis.tdf.AcquisitionDateTime` / Thermo `fisher_py` CreationDate, not insertion time. |
| DIA-NN filename `--` sanitizer | Done | Junction/symlink workaround for the DIA-NN argv-parsing bug. |
| Today TIC overlay | Done | `/api/today/tic-overview` powers the at-a-glance pump-and-spray view. |
| PEG contamination panel | Done | `stan backfill-peg`, scoring, lollipop chart in the run modal. |
| PEG Watch tab (v1.2.0) | Done | `GET /api/peg/overview`: timeline + 14-day median, contamination episodes, best 90-day baseline, daily calendar, ladder fingerprint, PEG by column period, precursor cost, Evosep vs other LC. One row per acquisition (duplicate ingests collapsed); failed acquisitions and the `unknown` sentinel never count as clean. See `docs/PEG_WATCH.md`. |
| Community PEG board (v1.2.0) | Done | `stan peg-sync` (opt-in `peg_share`) → relay `POST /api/peg/submit` → `peg/peg_latest.parquet`; `GET /api/peg/leaderboard`, `/trend`, `/lc-compare`. Evosep-only ranking within family × SPD; claimed names need their token (`stan community-claim`). Runs on the Hive community-sync cron. |
| Thermo PEG on Hive (v1.2.0) | Done | No `fisher_py` in the Hive venv, so `.raw` goes through the ThermoRawFileParser container (`stan/metrics/peg_trfp.py`), inside SLURM only. `scripts/peg_backfill_thermo.sbatch` backfills the historical Orbitrap runs. |
| Relay source in the repo (v1.2.0) | Done | `hf_space/app.py` is the canonical HF Space source; deploy only with `scripts/deploy_hf_space.py`, which refuses to overwrite edits made in the Space. |
| diaPASEF window drift | Done | `stan backfill-window-drift`, drift cloud scatter in the run modal. |
| 4DFF Ion Cloud | Done | `stan install-4dff`, `run-4dff`, `backfill-features`, `backfill-feature-cloud`. Plotly per-charge view, SVG fallback. Clouds are stored in `feature_clouds` and served from the DB, so the view no longer needs the raw `.d` mounted on the dashboard host. |
| cIRT panel + trends | Done | `stan backfill-cirt`, `derive-cirt-panel`, Trends tab visualisation. |
| Maintenance log UI | Done | Trends-tab form. Events render as vertical markers on every trend chart. |
| Hide / restore a run | Done | `POST /api/runs/{id}/hide`. UI button on the QC History row. |
| Sample Health (rawmeat) | Done | Bruker `.d` and Thermo `.raw` non-QC files monitored; verdict (pass/warn/fail) stored in `sample_health` table. |
| Fleet sync (SMB / HF Space / none) | Done | `~/.stan/fleet.yml`, configured by `stan/fleet_setup.py`. |
| STAN Godmode (multi-instrument view) | Done | `STAN_DB_PATH=<global stan.db> stan dashboard` serves a fleet-wide view across instruments (honored in `stan/db.py` + `stan/dashboard/server.py`); pairs with Tailscale for remote phone access. See `docs/user_guide.md` → "STAN Godmode". |
| Fleet command queue | Done | 12 whitelisted actions (`ping`, `status`, `tail_log`, `export_db_snapshot`, `watcher_debug`, `qc_filter_report`, `apply_config`, `update_stan`, `restart_watcher`, `cleanup_excluded`, `fix_instrument_names`, `v1_prep`). |
| Email reports | Done | Daily 07:00 + optional Monday weekly, via Resend with the lab's own key (`resend_api_key` in community.yml or `RESEND_API_KEY`; since 1.2.7). |
| Slack alerts | Done | Webhook in `community.yml`. `stan test-alert` to verify. |
| Error telemetry (opt-in) | Done | Off unless `error_telemetry: true` is set in `community.yml` (off by default since v1.2.6). A report carries the error message, which can include file paths, a traceback stripped to file names, the raw file's name and the STAN, Python and OS versions. Local log at `~/.stan/error_log.json` either way. |
| Front-page view selector | Done | Gauges / Weekly table / Metric matrix on This Week's QCs. |
| Test fixtures (real DIA-NN / Sage output) | Planned | `tests/fixtures/` is mostly empty. |
| Outlier detection (amount / SPD mismatch) | Planned | Flag submissions whose metrics don't match the declared cohort. |
| Maintenance & downtime log | Done | Calendar view; downtime recorded as a span. Hosted writes need UC Davis sign-in and record who logged it and when. |
| Community downtime / reliability leaderboard | Groundwork | Schema carries downtime spans + a per-entry `share_community` opt-in. MTBF / availability / recovery-time and the relay side are still to build. |
| Instant timsTOF queue-stop alerts (v1.2.23) | Done | `instrument/scripts/watch_hystar_errors.ps1` on the instrument PC (self-installing, every minute, no window) tails HyStar's error logbook and @mentions the operator in Slack within a minute of every `EmergencyShutdown`. Hive relays what the PC cannot post and pages if the watcher goes quiet (`stan hystar-events`, `scripts/cron_hystar_events.sh`). Hourly Evosep/Bruker alerts lead with `vial · sample · time`; an aborted injection's QC line reads `no data: injection aborted`. Alert memory fixed (`stan/notify.py`). timsTOF only. See the user guide, "Instant queue-stop alerts". |
| PyPI release | Planned | `pip install stan-proteomics` not yet published. |
| Auto-start `stan watch` as a Windows service | Planned | `stan.bat` supervises the watcher when running, but still requires the operator to double-click it. A Windows Scheduled Task (`stan install-service`) that starts at login/boot without any manual step is not yet shipped. |
| Mobile PWA (install) | Partial | Installable PWA shipped — `manifest.json` + icons + iOS "Add to Home Screen" meta (full-screen, app icon). Service worker (offline) + push-on-FAIL not yet shipped. Setup in `docs/user_guide.md`. |

</details>

---

## Roadmap / TODO

The shortlist of things actively being worked on or queued. (Bug fixes and shipped features have been moved out of this list — see Implementation Status above.)

<details>
<summary><b>Show the roadmap</b></summary>

**High priority**

- [ ] **`backfill-tic --push` HF error capture.** Push-side relay errors aren't logged. Add a `push_errors` section to the summary log with response codes and bodies.
- [ ] **Normalize `runs.instrument` + `sample_health.instrument`.** Some hosts split into two cards (`timsTOF HT` + `data_bruker`) because old rows hold the model name from metadata while newer rows use `name:` from `instruments.yml`. One-time migration that maps config name → model derived from the raw file.
- [ ] **Drift trend lines on the Trends tab.** We already store the per-run scalars and breakdowns. Add sparklines (drift_median_im, drift_coverage) so slow weeks-long drifts are visible. (PEG trends shipped as the PEG tab in v1.2.0.)
- [ ] **PEG Watch follow-ups.** PEG on blanks / `sample_health`; persist `ladder_coherence` and `lc_model` (owner DDL); delete the duplicate `runs` rows in PG; guard `stan backfill-peg` against empty reads. List in `docs/PEG_WATCH.md` → "Known limitations".
- [ ] **Rolling 3-month IPS baselines.** Recompute `IPS_REFERENCES` quarterly from each instrument's own history per SPD bucket. Decouples short-term variance from long-term drift. New `ips_baselines` table; `stan recalibrate-ips`; auto-monthly from the watcher.
- [ ] **Auto-start `stan watch`.** New `stan install-service` CLI registers a Windows Scheduled Task with "At user logon" + "At system startup" triggers and "Restart on failure". `install-stan.bat` calls it; `update_stan.ps1` cycles it on update so post-update watch is never forgotten.
- [ ] **`stan backfill-all`.** One wrapper that chains `backfill-metrics` + `backfill-cirt` + `backfill-tic` + `backfill-peg` + `backfill-window-drift` so a post-update sweep truly fills every gap.
- [ ] **Consolidate entry-point scripts.** Operators don't know which `.bat` to click. Rename `update-stan.bat` → `stan.bat`, make the update step a fast no-op when versions match, drop `start_stan.bat` and `start_stan_loop.bat`.
- [ ] **Integration tests on Hive.** Pre-push gate (`stan dev smoke-test`) that runs the real pipeline against real `.d` / `.raw` files. Would have caught most of the v0.2.147–0.2.161 regressions.
- [ ] **Investigate jaggy Bruker TIC artifact.** STAN's "Today's TIC overlay" sometimes renders ~30 sharp evenly-spaced peaks where Compass shows a smooth chromatogram. Diagnose first (raw resolution vs downsample artifact); fix per finding.
- [ ] **Fleet `disk_free_gb`.** Today reports the user-config drive (usually C:) instead of the watch_dir's drive. Report one entry per watch_dir.

- [ ] **Off-host watchdog: partly done.** Since v1.2.23 the timsTOF PC watches Hive's alerting back when it can post to Slack. Still open: a check for sites with no PC route to Slack, Thermo instruments, a HyStar hang that writes nothing to its logbook, and the false "stopped arriving 52 days ago" critical of 2026-10-23.

**Medium priority**

- [ ] **Sample Health TIC chart.** Under the table, render TICs for the currently-listed runs in overlaid + faceted modes. Pull from `tic_traces` joined on the visible row IDs.
- [ ] **Thermo TIC failures on Lumos.** `fisher_py` throws `ArgumentOutOfRangeException` on some firmwares; TRFP also exits non-zero. Test `SelectInstrument(Device.MS, 0)` or document a per-instrument skip flag.
- [ ] **Thermo ion-injection-time drift.** Add `median_ion_injection_time_ms` and a mid-run upward-drift flag. Catches marginal sprays that the TIC dropout test misses.
- [ ] **Remote `run_baseline` / `baseline_status`.** Kick off a baseline from the fleet dashboard or `stan send-command`; poll progress via a mirrored `baseline_progress.json`.
- [ ] **PWA service worker + push.** The installable PWA (manifest + icons + Add to Home Screen) shipped; still needed: a service worker for offline caching and push notifications on FAIL.
- [ ] **Lumos / Exploris Thermo TIC backfill** via Hive-side `report.parquet` identified-TIC path.
- [ ] **Thermo `.raw` `fisher_py`-based SPD extraction** from the InstrumentMethod header.
- [ ] **Outlier detection** for community submissions: flag runs where metrics are inconsistent with the declared amount/SPD.
- [ ] **PyPI release.**
- [ ] **End-to-end watcher integration test** with real instrument data.
- [ ] **Community dashboard figures**: SPD vs. points-across-peak, faceted by LC column model.
- [ ] **TIC filter by pseudonym** (your traces vs community vs all). Color by lab when showing all traces.
- [ ] **Migration-keyed `backfill-tic` sentinel** instead of version-keyed (so trivial bumps don't re-force the whole sweep).
- [ ] **Install wizard for shared-drive selection.** First-run prompt for the fleet root (SMB path / HF Space URL / none). Today: `stan init` runs `stan/fleet_setup.py` (default: none) and saves `fleet.yml`, but nothing reads that file yet; the mirror path still comes from `HIVE_MIRROR_DIR` or `hive_mirror_dir` in `community.yml`.
- [ ] **Community downtime / reliability leaderboard** — heartbeat-gap detection, MTBF, recovery time, availability normalized by `institution_type`.
  - Groundwork landed v1.0.34: `maintenance_events` records downtime as a
    span (`event_date`..`end_date`, `event_type='downtime'`), plus
    `created_by`/`created_at` for attribution and a per-entry
    `share_community` flag. Sharing is **opt-in per entry and off by
    default** because maintenance notes can name people and customers.
  - Still to build: the relay endpoint that accepts shared entries, the
    MTBF/availability/recovery-time maths, and automatic heartbeat-gap
    detection to complement manually-marked downtime.

</details>

---

## Documentation index

| Doc | Contents |
|---|---|
| [`STAN_MASTER_SPEC.md`](STAN_MASTER_SPEC.md) | Authoritative design doc. Read before changing core behavior. |
| [`INSTALL_FOR_AGENTS.md`](INSTALL_FOR_AGENTS.md) | **Start here to install.** Written for an AI agent: choosing a mode, the rules and version pins every install needs, success checks, what to report. |
| [`docs/INSTALL_MODE_C_HPC.md`](docs/INSTALL_MODE_C_HPC.md) | Mode C — SLURM cluster install (recommended), including the site patch and hardened cron jobs. |
| [`docs/INSTALL_MODE_B_LINUX.md`](docs/INSTALL_MODE_B_LINUX.md) | Mode B — separate Linux box install: search engines, raw-file delivery, config, systemd services, end-to-end test. |
| [`docs/INSTALL_MODE_B_WSL.md`](docs/INSTALL_MODE_B_WSL.md) | Mode B on a Windows workstation through WSL2: only what differs from the Linux guide. |
| [`docs/user_guide.md`](docs/user_guide.md) | Day-to-day manual: all CLI commands, dashboard tour, config reference, troubleshooting. |
| [`docs/ips_metric.md`](docs/ips_metric.md) | IPS formula, cohort references, why protein count is excluded. |
| [`docs/qc_gating_and_slack_summary.md`](docs/qc_gating_and_slack_summary.md) | The per-run Slack QC summary, the IPS colour bands, and why `stan/gating/` is inert. |
| [`docs/external_tools.md`](docs/external_tools.md) | DIA-NN, Sage, ThermoRawFileParser: CLI flags, version pins, container paths, gotchas. |
| [`docs/HPC_PATHS.md`](docs/HPC_PATHS.md) | UC Davis Hive, the Mode C reference deployment: paths, accounts, containers, crontab. For comparison only; never copy into another lab's config. |
| [`docs/PG_FARM.md`](docs/PG_FARM.md) | UC Davis only. PG Farm Postgres backend: connection, schema, `STAN_DB_BACKEND=pg`, sync, token rotation. Other labs stay on SQLite. |
| [`docs/PEG_WATCH.md`](docs/PEG_WATCH.md) | PEG tab + community PEG board: the metric, ranking rules, duplicate rule, relay API, identity, privacy, deploy and backfill runbooks. |
| [`docs/GOTCHAS_DELIMP.md`](docs/GOTCHAS_DELIMP.md) | 50+ hard-learned lessons: DIA-NN edge cases, SLURM quirks, raw-file parsing traps. |
| [`docs/INSTALL_REGRESSION_CHECKLIST.md`](docs/INSTALL_REGRESSION_CHECKLIST.md) | Mode A (instrument PC) reference: what the Windows scripts really do, every config key, sharing, load, 10 post-install checks, troubleshooting, known defects. |
| [`CLAUDE.md`](CLAUDE.md) | Development context for AI agents working on this codebase. It describes UC Davis's own deployment, so it is not install guidance for other labs: use `INSTALL_FOR_AGENTS.md`. |

---

## Search engines

STAN does not bundle DIA-NN or Sage. Each is called as a subprocess and must be installed separately, at the pinned versions: DIA-NN 2.3.0 and Sage v0.14.7 (see [`INSTALL_FOR_AGENTS.md`](INSTALL_FOR_AGENTS.md#23-version-pins)). The community benchmark rejects any DIA-NN other than 2.3.x. The Windows one-click installer and `update-stan.bat` keep an installed DIA-NN 2.3.x or install DIA-NN 2.3.2, and install Sage v0.14.7, each checked against a pinned sha256. Upstream ships 2.3.0 for Windows only as a "Preview" MSI. Rows from any 2.3.x are asset-verified, so the installers' 2.3.2 is as good for the benchmark as the 2.3.0 that the install guides install by hand. ThermoRawFileParser is downloaded by STAN on first use.

| Tool | Used for | License |
|---|---|---|
| [DIA-NN](https://github.com/vdemichev/DiaNN) | All DIA searches (Bruker `.d` and Thermo `.raw` natively, no conversion) | Free for academic research; commercial use requires a paid license from Aptila Biotech or Thermo. |
| [Sage](https://github.com/lazear/sage) | All DDA searches. Bruker `.d` native. Thermo `.raw` requires mzML conversion first. | MIT |
| [ThermoRawFileParser](https://github.com/compomics/ThermoRawFileParser) | Every Thermo `.raw`: DIA vs DDA detection and metadata. Thermo DDA also: `.raw` → indexed mzML for Sage. Auto-downloaded on first use (1.4.5 on Windows, the .NET 8 build on Linux, which needs `dotnet` 8); cached in the config dir's `tools/` folder (`~/.stan/tools/` on Linux, `%USERPROFILE%\STAN\tools\` on Windows). | Apache 2.0 |

---

## Citing STAN

No paper yet. Until one lands, please cite:

> Phinney BS. STAN: Standardized proteomic Throughput ANalyzer. UC Davis Proteomics Core (2026). <https://github.com/bsphinney/stan>

Also cite the search engine(s) STAN runs on your data:

> Demichev V, et al. DIA-NN: neural networks and interference correction enable deep proteome coverage in high throughput. *Nature Methods*. 2020;17:41–44. <https://doi.org/10.1038/s41592-019-0638-x>

> Lazear MR. Sage: An Open-Source Tool for Fast Proteomics Searching and Quantification at Scale. *J. Proteome Research*. 2023;22(11):3652–3659. <https://doi.org/10.1021/acs.jproteome.3c00486>

---

## Contributing

Open an issue for design discussion first, then submit a PR. Run `ruff check stan/` and `pytest tests/ -v` before submitting. Prefer real DIA-NN or Sage output snippets in `tests/fixtures/` over synthetic data.

---

## License

**Code**: [STAN Academic License](LICENSE) — free for academic, non-profit, educational, and personal research use. Commercial use (CROs, pharma, biotech) requires a separate agreement. Contact <bsphinney@ucdavis.edu>.

**Community dataset**: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

---

## Links

| | |
|---|---|
| GitHub | <https://github.com/bsphinney/stan> |
| ⭐ Star STAN | Open <https://github.com/bsphinney/stan> and click **Star** at the top right |
| Live dashboard (UC Davis, read-only) | <https://ucd.stan-proteomics.org> |
| Community dashboard | <https://community.stan-proteomics.org> · <https://huggingface.co/spaces/brettsp/stan> |
| Community dataset | <https://huggingface.co/datasets/brettsp/stan-benchmark> |
| DE-LIMP (sister project) | <https://github.com/bsphinney/DE-LIMP> |

<p align="center">⭐ If STAN saved you an instrument-day, <a href="https://github.com/bsphinney/stan">give it a star</a>. Stars are how other labs find it.</p>
