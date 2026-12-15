# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

> **Installing STAN for a lab other than UC Davis?** Stop here and follow
> [`INSTALL_FOR_AGENTS.md`](INSTALL_FOR_AGENTS.md) instead. Everything below describes the
> maintainer's own facility: its hosts, paths, accounts and database do not exist at your site.

> **Project**: STAN — Standardized proteomic Throughput ANalyzer  
> **Author**: Brett Stanley Phinney, UC Davis Proteomics Core  
> **GitHub**: https://github.com/bsphinney/stan  
> **HF Space**: https://huggingface.co/spaces/brettsp/stan  
> **HF Dataset**: https://huggingface.co/datasets/brettsp/stan-benchmark  
> **Master spec**: `STAN_MASTER_SPEC.md` — read this first, it is the authoritative design doc  
> **Last updated**: May 2026

---

## Golden Rule: Document Everything As You Go

**Every change to this project must be documented in the same commit.**

This means:
- Code change → update README.md (Implementation Status / TODO) + docs/user_guide.md
- Schema change → update HF Space relay API + dashboard
- New metric → update README, user guide, dashboard figures, submission schema
- HPC discovery → update memory files + docs/HPC_PATHS.md
- Bug found → add to docs/GOTCHAS_DELIMP.md or memory
- Design decision → save to memory with rationale (why, not just what)

If you can't explain where the documentation lives for a change you just made,
the change is not done yet.

**Reference files to always check before HPC work:**
- `docs/FEATURES.md` — STAN feature highlights, quick orientation
  (start here in new Claude Code sessions)
- `docs/HPC_PATHS.md` — container paths, FASTA locations, storage layout
- `docs/GOTCHAS_DELIMP.md` — 50+ hard-learned lessons (DIA-NN, SLURM, data)
- `docs/QUEUE_SWITCHING.md` — auto partition switching logic
- `docs/PG_FARM.md` — central Postgres at UC Davis Library: connection,
  schema, `STAN_DB_BACKEND=pg`, cron sync, orphan recovery, weekly
  token rotation. Read before any change to the DB write path.

---

## Build, Test, Lint Commands

```bash
pip install -e ".[dev]"              # install in dev mode
pip install "psycopg2-binary>=2.9"   # tests only: PG tests import it; not a package dep
stan init                             # creates ~/.stan/instruments.yml
stan watch                            # start watcher daemon
stan dashboard                        # serve dashboard at http://localhost:8421
pytest tests/ -v                      # run all tests
pytest tests/test_metrics.py -v       # run a single test file
pytest tests/ -k "not integration"    # skip tests requiring Hive/SLURM
pytest tests/ -k "test_ips"           # run a single test by name
ruff check stan/                      # lint
ruff check stan/ --fix                # lint with auto-fix
```

Tests marked `@pytest.mark.integration` require Hive SLURM access and are skipped in CI.

---

## Architecture Overview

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

**Data flow**: watcher detects new raw files → auto-detects DIA/DDA mode → submits SLURM search job (DIA-NN or Sage) → extracts QC metrics from search results → evaluates pass/fail thresholds → stores in SQLite + optionally submits to community benchmark.

**Key modules**: `watcher/` (file monitoring + mode detection), `search/` (DIA-NN/Sage local subprocess + SLURM dispatcher), `metrics/` (metric extraction + IPS scoring), `gating/` (threshold evaluation + HOLD flag), `community/` (HF Dataset submission/fetch), `dashboard/` (FastAPI + single-file React UI in public/index.html).

**Three external repos**: GitHub (code), HF Space (public dashboard), HF Dataset (community benchmark data).

---

## Current deployment — UC Davis Proteomics Core

**As of September 2026 this facility runs 100 % Hive + PG Farm.** The
instrument PCs acquire and nothing else: no watcher, no local `stan.db`,
no `stan dashboard`, no `update-stan.bat`. Anything in this file that
describes software running on an instrument PC is describing a
deployment *other labs* may use, not this one — those sections are
marked.

```
Instrument PC (acquire only)
    │  robocopy / vendor transfer
    ▼
Flinders archive        /nfs/lssc0/flinders/proteomics/Data/raw_data/<instrument>
    │                   (tTOF_HT | Lumos1 | Exploris480)
    ▼
Hive cron  ── every 5 min ─────────────────────────────────────────────┐
    │  symlink into the dispatcher watch dirs, sbatch the search       │
    │  DIA-NN / Sage on partition `low`, metrics, gating               │
    ▼                                                                  │
PG Farm  uc-davis-genome-center-proteomics-core/stan   ← store of record│
    │                                                                  │
    ├──► ucd.stan-proteomics.org   hosted dashboard (Azure)            │
    └──► HF Space relay            public community benchmark          │
```

### The three places code actually runs

| Where | What | Version check |
|---|---|---|
| Hive | `/quobyte/proteomics-grp/brett/stan` checkout, editable-installed into `/quobyte/proteomics-grp/brett/stan_venv`. **The venv imports straight from the checkout, so `git pull` there IS the deploy.** | `ssh hive "/quobyte/proteomics-grp/brett/stan_venv/bin/python -c 'import stan;print(stan.__version__)'"` |
| Azure | `ucd.stan-proteomics.org`, app `stan-ucd-proteomics` in `rg-fran`. Separate zip deploy — **does not** follow a `git push`. Runbook: `docs/AZURE_DEPLOY.md`. | `curl -s https://ucd.stan-proteomics.org/api/version` |
| HF Space | `brettsp/stan` relay + public community dashboard. Its own version line. | `curl -s https://brettsp-stan.hf.space/api/version` |

**These drift independently and routinely do.** Measured 2026-09-04:
Hive on 1.0.84, Azure on 1.0.82, main on 1.0.85. So "is the fix live?"
is three questions, not one, and pushing to GitHub answers none of them
by itself. Check the surface the person is actually looking at.

### Hive cron — what runs unattended

All in `/quobyte/proteomics-grp/STAN/`, from brettsp's crontab, each
wrapped in `flock` so a slow tick is skipped rather than stacked.
Canonical copies live in `scripts/`.

| Script | Cadence | Does |
|---|---|---|
| `cron_flinders_dispatch.sh` | */5 min | Walk the Flinders export, symlink new raws, sbatch up to 50 searches |
| `cron_count_acquisitions.sh` | */15 min (+ full 3×/day) | Per-day acquisition counts → utilisation snapshot |
| `cron_ht_watch.sh` | */20 min | timsTOF watch/status |
| `cron_evosep.sh` | */30 min | Evosep column health extractor |
| `cron_ioncloud.sh` | hourly | Feature-cloud backfill from existing 4DFF sidecars |
| `cron_community_sync.sh` | */6 h | Push to the community benchmark, then `stan peg-sync` (PEG board) |
| `cron_bruker_maintenance.sh` | daily 22:30 | Compass BACKUP → maintenance document. **After the copy, which lands by ~22:10** — at 20:00 it read yesterday's backup. **Runs via `bash`** |
| `cron_stan_db_backup.sh` | daily 03:17 | pg_dump PG Farm → Flinders. **Runs via `bash`, not as an executable** |
| `cron_stan_alerts.sh` | */20 min | Feed + publish staleness → Slack. **Runs via `bash`, not as an executable** |
| `cron_hystar_events.sh` | every minute | Relays timsTOF queue-stop events the PC could not post; pages if the PC watcher goes quiet. **Runs via `bash`, under `flock`; an idle tick starts no Python** |

`export STAN_DB_BACKEND=pg` is set inside these scripts — that is what
`use_pg()` keys off. A script that forgets it silently writes SQLite.

### Instrument-side copies install themselves

`instrument/scripts/copy_evosep_logs.ps1` and `copy_bruker_backup.ps1`
register their own scheduled task on first run — no flag, no separate
installer. Run once (double-click the `.bat`, accept the UAC prompt) and
the feed is permanent. Both are read-only on the instrument.

They were manual before, and both stopped: Evosep on 2026-09-03, Bruker
on 2026-09-01. The Evosep column panel then showed six-day-old numbers
about a column that had already been replaced, and the raw copy
(`flinders_copy.ps1`) kept working throughout — because it was the only
one that ever got a scheduled task.

Three things that must not regress, all covered by
`tests/test_instrument_copy_scripts.ps1`:

- **The Bruker destination is `Y:\STAN\BrukerDBBackup`**, preserving
  Bruker's `daily/<stamp>/` layout. `cron_bruker_maintenance.sh` finds
  the newest `*.backup` under that exact path and reads the snapshot date
  off the **parent directory name**. The old script wrote to
  `bruker_db/backup_<HOST>_<stamp>/`, which nothing reads — scheduling
  that version would have copied faithfully into a void while every part
  looked healthy.
- **No local variable may reuse a parameter's name.** PowerShell names are
  case-insensitive, so `$all = @(Get-ChildItem ...)` in
  `copy_bruker_backup.ps1` *was* the `[switch] $All` parameter. The
  assignment threw, and under `ErrorActionPreference=Stop` every scheduled
  run died right after logging `mirror:`, copying nothing and logging no
  error. The Hive mirror sat at 2026-09-07 until 2026-09-22 (fixed in
  v1.1.9; section 9 of the test pins it).
- **The `ReadKey` must stay inside `Pause-IfInteractive`**, which returns
  early under `-Scheduled`. A scheduled run has no console; an ungated
  ReadKey holds the task open until the execution time limit kills it,
  every tick.

**Both carry `$ScriptVersion` and print it on every run**, including
scheduled runs, where it lands in the log so you can tell which version
produced a given line. The version equals `stan/__init__.py`, and
`tests/test_instrument_copy_scripts.ps1` fails if they drift — these
files get copied onto instrument PCs and then live there alone, so "is
the copy in front of me current?" has to be answerable without a git
checkout, and a banner that has rotted answers it wrongly and
confidently. Bump both when you touch either script.

**The HyStar queue-stop watcher is the third self-installing copy** (v1.2.23).
`instrument/scripts/watch_hystar_errors.ps1` + `.bat` register the task
`STAN HyStar watcher` on first run, every minute, as the desktop user,
not elevated. It tails HyStar's `CompassHyStarErrorLogbook.log` and
@mentions Brett in Slack within a minute of every `EmergencyShutdown`,
naming the vial, sample and time. Design:
`docs/superpowers/specs/2026-10-26-hystar-instant-alerts-design.md`.

- **It exists because of 2026-10-24.** An Evotip was missing, the Evosep
  aborted at 02:04, and HyStar stopped the queue for the rest of the
  weekend. The existing path posted at 03:00 with no @mention (so no
  push), and Brett learned of it on Sunday. The hourly log copy plus the
  30 min check made an Evosep stop about an hour late; Bruker-only faults
  waited for the nightly backup.
- **The task runs through a hidden `wscript` shim**
  (`C:\ProgramData\STAN\watch_hystar_errors.vbs`), not
  `powershell.exe -WindowStyle Hidden`. Even hidden, powershell.exe flashes
  a console, 1,440 times a day, on a PC operators use and where it may take
  focus from HyStar. A window every minute on an acquisition PC is
  unacceptable. Where VBScript is missing the installer falls back to
  `-WindowStyle Hidden` and prints a warning.
- **Read-only on everything Bruker and Evosep own**, and every read opens
  with `FileShare ReadWrite, Delete` so HyStar can still rename the
  logbook on rotation. Its own state is `C:\ProgramData\STAN\hystar_watch`.
- **The Slack webhook is DPAPI-encrypted** (`webhook.dpapi`, user +
  Administrators only), never in config.json, a log, an event file or on
  the share. The member ID is not secret and lives in config.json.
- **The .ps1 stays pure ASCII** (PS 5.1 reads a BOM-less file as ANSI); the
  middle dot and em dash are built with `[char]` at runtime, and a test
  asserts it. What it writes for Hive is UTF-8 without a BOM.
- **Hive's half** is `scripts/cron_hystar_events.sh` -> `stan hystar-events`
  (`stan/reports/hystar_events.py`): relay, suppression keys (so the hourly
  Evosep/Bruker alerts stay quiet about a stop already reported), and the
  watcher-down page. The heartbeat is judged by `heartbeat.json`'s **mtime
  on Hive's clock**, never the timestamp the PC wrote, so a skewed PC clock
  can neither fake freshness nor staleness.
- **A PC reboot at night pages once** ("watcher down" after 10 min). That is
  the call most likely to be revisited; `/pause 8h` covers planned downtime.
  The "HyStar restarted (no shutdown logged)" message is therefore posted
  **without** an @mention (R18): an `S:` line means someone is already
  restarting HyStar, and a night reboot must not page twice.
- **The vial is named only where it can be right** (R20): Evotip only if the
  Evosep procedure started <= 10 min before the stop (older = the previous,
  finished sample); pressure / MS-connection / MS-error <= 90 min; every
  other category never. No vial or sample at an ambiguous local time (the
  01:00-02:00 hour that repeats at DST fall-back); `Get-EvosepVial` and
  `Get-HyStarSample` take a `-TimeZone` seam so the tests do not depend on
  the Mac's zone. Procedure names are listed per day
  (`Get-ProcedureDayPatterns`), never all 31,000.
- **Age cap** (R19): a stop read more than 2 h after it happened (PC off,
  reinstall after a long gap) is filed `"stale": true` with `posted_by_pc:
  true` and never paged or relayed; the tick posts ONE un-mentioned
  `stale_summary` ("N older stops while the watcher wasn't running (latest
  HH:MM)"). Hive's `_wants_relay` refuses `stale` events too.
- **A state folder it cannot write posts nothing directly.** `state.json` and
  `delivered.txt` share it, so a full C: or a broken ACL loses both and the
  same stop used to page every minute. Each tick probes it
  (`Test-StateDirWritable`); on failure every event goes to the share with
  `posted_by_pc: false` (same id each tick, so Hive relays it once) and
  heartbeat `last_error` says why.
- **The every-minute trigger has a UTC `StartBoundary`** (R21, ends in `Z`):
  a local `-Once` trigger can stop ticking for an hour at fall-back. If Task
  Scheduler refuses it, the installer registers the local one with a red
  warning, and its read-back (`Get-TaskRepeatBoundary`) says which it got.
- Tests: `pwsh -NoProfile -File tests/test_hystar_watcher.ps1` and
  `tests/test_hystar_events.py`. Bump `$ScriptVersion` with `stan/__init__.py`.

**The Evosep mirror is incremental by memory, not by scanning.** The
source is `<serial>\<method>_YYYY-MM-DD_HH-MM-SS\` with ~28 files
inside; 31,463 of those folders is where its 880,903 files come from.
Folders proven complete are recorded in
`<ProgramData>\STAN\copy_evosep_logs.done` and never re-checked, because
a finished procedure run is immutable — that is the difference between
listing 31,463 folders on the share and listing the two dozen that are
new. Enumerating the names is cheap (measured: 0.89 s for all 31,463);
the cost was always the per-folder SMB round-trip, so that is what the
memory removes. Each pass is capped at `-MaxFolders` and resumes further
back next run, so a cold ~16 GB mirror fills newest-first over several
hours instead of blocking one. `-Recheck` discards the memory.

There is no PowerShell on the dev Mac. Verify with a portable `pwsh`:
`pwsh -NoProfile -File tests/test_instrument_copy_scripts.ps1`. The test
reads the shipped files through the AST rather than by regex over the
text — an earlier version compared over-escaped patterns and its
"old path is gone" check passed because the pattern matched nothing,
which is the worst way for a test to be green.

### Do not relocate STAN's processing output without telling FRAN

FRAN's corpus scanner treats any directory holding a DIA-NN report as a
customer search. STAN writes a `report.parquet` for **every QC run** —
3,147 under `/quobyte/proteomics-grp/STAN/processing` alone — so a sweep
that could see them returns 4,493 candidates of which 4,427 are QC.

The only thing preventing that is a hardcoded path prefix in FRAN:

```python
# ~/Documents/FRAN/ingest/find_uningested.py:143
DEFAULT_EXCLUDES = [
    "/quobyte/proteomics-grp/STAN/",   # STAN QC — a separate system with its own database
```

That exclusion is **load-bearing and lives in the other repo**. Moving
STAN's processing output out from under `/quobyte/proteomics-grp/STAN/`
would silently ingest every QC run as a customer search and corrupt
every count in the FRAN corpus — with nothing in this repo to warn you.
If the path ever changes, update the exclude in the same change.

### Database backups

PG Farm is the store of record and **is not known to keep its own
backups**. STAN had none at all until 2026-09-04 — `de-limp-db-backups`
sat next to an empty space where STAN's should have been. The dump is
now `scripts/stan_db_backup.sbatch` (running copy at
`/quobyte/proteomics-grp/STAN/`), writing to
`/nfs/lssc0/flinders/proteomics/Data/stan-db-backups`. 50.2 MB, ~15 s,
30 daily generations.

**The cron was only installed on 2026-09-17**, thirteen days after the job
was written and tested by hand. For those thirteen days the directory held
exactly the two dumps from the afternoon it was built, which is the shape
this failure always takes: a backup that has been *written* reads as a
backup that is *running*, and nothing distinguishes them but the crontab.

And it would not have worked if it had been installed on day one. The
preamble seeded `LOGNAME` **after** sourcing `/etc/profile.d/modules.sh`
and never dropped `set -u` across it — so under cron's environment the
shell exited inside the source, before the script could write the log line
that would have reported it. Two things make that worth remembering:

- **`|| true` does not catch it.** Under `set -u` an unbound variable exits
  the *shell*, not the sourced file, so the `|| true` is never evaluated.
- **`LOGNAME` is only the first unbound variable.** modules.sh line 19
  reads `MANPATH`, which cron does not set either, so seeding LOGNAME alone
  still died — measured under `env -i`: exit 127, zero bytes logged. The
  guard must be `set +u` **around the sourcing**, the way
  `cron_flinders_dispatch.sh` has always done it.

`bash -n` and a `diff` against this repo both pass on the broken version,
which is why this is now asserted by position in
`tests/test_cron_scripts_executable.py` rather than left to care. All ten
cron scripts that source the system profile were audited; this was the only
one wrong, and the only one that had never actually run.

Modelled on FRAN's `fran_db_backup.sbatch`, which paid for each guard
once. The ones that matter:

- **No `pg_dump` on Hive** — use `/quobyte/proteomics-grp/apptainers/postgres16.sif`
  (16.15 client vs 16.14 server; a client OLDER than the server is
  refused outright). Dumps written by an 18.4 client are archive 1.16 and
  `pg_restore` 16.15 cannot even list them, so pin the client.
- **`--bind /nfs/lssc0/flinders/proteomics` is required** — apptainer
  mounts `$HOME` and defaults but NOT `/nfs`, so pg_dump fails with "No
  such file or directory" even though the job can stat the destination.
- **`APPTAINERENV_PGPASSWORD`, never `--env PGPASSWORD=`** — an `--env`
  flag lands in apptainer's own argv and argv is world-readable; /proc on
  the compute nodes has no hidepid.
- **`--no-owner --no-privileges`** — the 15 tables are owned by
  `brettsp` while the dump runs as the service account.
- **`.part` → verify → rename** — and verification checks for TABLE DATA
  sections, not just that `pg_restore --list` parses. A schema-only dump
  parses perfectly and restores an empty database.
- **Report bytes with `stat`, not `du -h`** — on this NFS export `du`
  reports block usage that reads as "512" for a 44 MB file, which looks
  exactly like an empty dump in the log.

The service account can SELECT all 15 public tables, so the dump is
complete and runs unattended off the self-refreshing secret — no CAS
dependency and no 7-day expiry to babysit.

### PG Farm bills every byte you read out of it

PG Farm is on **Google Cloud** (`pgfarm.library.ucdavis.edu` →
34.170.150.232, AS396982 Google LLC). Ingress is free and egress is billed
to the Library, so every reader is a cost, whether it is Azure, a Hive cron,
a Mac `stan dashboard` or pg_dump. On 2026-09-22 Justin Merz (Library)
reported ~$150/month of egress, most of it from our databases. The
diagnosis found two sources, both of them ours:

| Source | Volume | Fix |
|---|---|---|
| Azure dashboard mirror (`stan/sync/pg_to_sqlite.py`) re-copying `runs`, every TIC array and 7 detail tables on every 5-min tick | 73 MB × ~264 ticks = **~19 GB/day** | v1.1.8: xmin-fingerprinted incremental sync. Measured live: 3 KB per quiet tick |
| Weekly pg_dump of the `delimp` database (FRAN's backup, Hive crontab) | **~500 GB every Saturday** on the wire — pg_dump compresses on the client, so the 49 GB file is not what crossed | Monthly since 2026-09-22 (`41 2 1 * *`; `~/Documents/FRAN/ingest/fran_db_backup.sbatch`) |

Neither was a leak. Nobody outside was pulling data: in three days of
Azure logs the site served ~50 real API calls, and the internet scanners
probing for `.env` and `.git/config` got 404s.

The Hive crons were a third, smaller source: ~720 MB/day between them. Each
was re-downloading a whole table to find out that nothing was new. v1.1.8
cut them, measured on the wire against live PG:

| Reader | Before | After | How |
|---|---|---|---|
| Dispatcher (*/5) | 263 MB/day | ~3 MB/day | Walks the dirs first, then sends the candidate paths to PG (`unknown_raw_paths_pg`), which returns only the unknown ones. On any failure it falls back to per-file checks, never to "everything is new" |
| ht-watch (*/20) | 340 MB/day | ~115 MB/day | Reads 50 days (`since=` on `get_*_pg`), widening only when a watched submission reaches further back. 50 = the 14-day watch window + 35 days, the most time 300 injections have taken on the HT (32 d over idle weeks) |
| Alert docs (watchdog + evosep) | 72 MB/day | ~1 MB/day | xmin-keyed cache for the Evosep/Bruker docs, in memory and in `STAN_PG_DOC_CACHE_DIR` (`/quobyte/proteomics-grp/STAN/cache`, set in both cron scripts) |
| Ion-cloud backfill (hourly × 4) | 36 MB/day | ~5 MB/day | NOT EXISTS plus the shard filter in SQL |
| Community sync (6-hourly) | 11 MB/day | unchanged, on purpose | A 30-day `--since` would silently never push a run that becomes submittable late (run_date is the acquisition date). Worth a narrower candidate query in `submit-all` someday, not a window |
| Evosep sample index (*/30) | 7 MB/day | 0.06 MB/day | The 3-day `--since` extract filters in SQL |

`sample_health` only started filling in late August, so most of what
ht-watch still reads is inside its window. The window caps it as history
grows.

**The rule that follows: a scheduled reader may only move what changed.**
`drift_peak_clouds` cost 40 MB a tick for 81 rows. Every table in the
mirror was small on the day it was added, and that is exactly how the
full-copy approach grew to 73 MB. Before adding any loop that reads PG,
either fingerprint it (`_XMIN_FP` in `pg_to_sqlite.py`: count plus an md5 of
the sorted xmins, so a quiet tick costs ~50 bytes), or send PG the keys
and have it return only the rows that are wanted. Do not load every key in
order to diff locally.

**How to measure a reader** (the three methods used on 2026-09-22):
- **Size one query:** run it wrapped as `SELECT count(*),
  sum(octet_length(t::text)) FROM (<query>) t`. psycopg2 uses the text
  protocol and the wire is uncompressed, so this matches the bytes out to
  within ~0.2%.
- **Find who is reading on a schedule:** take deltas of
  `pg_stat_user_tables.seq_scan` and `last_seq_scan`. A full-copy loop shows
  up as every table ticking together on a fixed period.
- **Don't identify clients from PG:** `pg_stat_activity.client_addr` is
  always the PG Farm proxy (10.100.5.19). Justin's per-connection view has
  the real IPs: 169.237.253.42 is the Hive login node, 169.237.233.14 the
  compute nodes, and 52.183.85.212 the outbound IP both Azure apps share.

`STAN_PG_REFRESH_SECONDS` on Azure was raised to 3600 as the stop-gap on
2026-09-22, before v1.1.8 existed. Once v1.1.8 is on Azure it can go back
to 300: a quiet tick is now 3 KB.

### A watchdog must not live inside what it watches

Feed alerting used to be a line inside `cron_evosep.sh`. On 2026-09-09
that script lost its execute bit, cron answered `Permission denied` into
nothing, and the alerting died with it — eight days of silence that
looked exactly like "nothing is wrong". The alarm was wired to the thing
it was meant to alarm about.

It is now `cron_stan_alerts.sh`, on its own crontab entry, and the
crontab line invokes it as **`bash <script>`** rather than executing it
— so a lost execute bit cannot repeat the failure on the watchdog
itself. Worth considering for the other entries.

It still shares a crontab, and a host, with everything it watches. From
18:15 on 2026-09-28 to 10:00 the next day nothing on login2's crontab ran
— the watchdog included — and nothing said so. No check on that host can
report the host stopping; that needs something elsewhere watching for the
`stan_alerts` heartbeat.

**Update 2026-10-26: the PC now watches Hive back.** When the HyStar
watcher can post to Slack directly, it also reads the newest
`cron_stan_alerts_*.log` and says (no @mention) when that log is more than
45 min old, and again when it recovers. That is the first check on Hive's
alerting that does not run on Hive. It does nothing without a route to
Slack, and a log folder it cannot see (share down) decides nothing.

**One alert memory, shared.** `cron_evosep.sh`, `cron_stan_alerts.sh` and
`cron_hystar_events.sh` all export
`STAN_ALERT_STATE=/quobyte/proteomics-grp/STAN/alert_state.json`. On
2026-10-25 21:30 the PG `alert_state` lookup failed, the file fallback was
a different, empty file per cron, and Friday's two failures were re-sent
as new. `stan/notify.py` now retries PG, writes through to this one file
and syncs pending rows back to PG; with a PG-configured store and PG down
it holds point events older than 1 h and posts a single notice saying how
many are held. A fallback that is empty looks identical to "nothing has
been sent", which is the whole bug.

**Four different questions, and all are needed:**

- `check_feed_freshness` — has the DATA stopped arriving? Reads
  `summary.last_run` / `backup_date`.
- `check_publish_freshness` — has the JOB that publishes it stopped?
  Reads `updated_at` straight from PG.
- `check_cron_heartbeat` — has a scheduled JOB stopped saying anything at
  all? Reads the mtime of `logs/cron_<name>_*.log`. This is the generic
  form: it measures silence, not failure, so it catches a lost execute
  bit, a syntax error, a dead interpreter, an unmounted share or a
  deleted crontab line identically — all of which look the same from
  outside and all of which matter. `stan_alerts` is in the table too, so
  the watchdog's own silence is reported by anything else still watching.
- `check_job_failures` — is a SLURM job FAILING while it still talks? Reads
  `sacct`, the scheduler's own record of how each run ended. From
  2026-09-23 to 2026-10-21 shard 1 of `stan-ioncloud` failed every hour
  while its log was written every hour, so the heartbeat counted it healthy
  for four weeks. Only the jobs named in `SLURM_JOBS` (each with its own
  run-in-a-row bar) and STAN's per-file `stan-*` jobs (3 files in 24 h,
  blanks and washes left out) are watched; FRAN shares the account and its
  jobs never post here. It also asks the question in between: has a
  scheduled job FINISHED a run lately, by its cron's heartbeat limit? A run
  held in the queue, or hung, gives the streak no verdict to judge, and its
  cron logs "already queued" every tick so the heartbeat stays green. On
  2026-10-19 an ion-cloud task hung for 8 h exactly like that, unreported.
  A cron whose log is itself stale is left to the heartbeat.

On 2026-09-17 only the second was true: Evosep logs were landing through
the current day while the panel served a document written eight days
earlier. The data check could not see it, because `cron_evosep.sh` hands
`instrument-watch` a freshly generated extract via `--evosep-json` and a
fresh document always looks fresh. That is why the watchdog passes no
`--evosep-json` — it must read what the dashboard reads.

### PG and SQLite do not share column types

SQLite stores everything as TEXT, so **nothing you can run locally
reproduces a PG type error**. Confirmed against the live DB 2026-09-04:

| Column | PG | SQLite |
|---|---|---|
| `runs.run_date` | `timestamp with time zone` | TEXT |
| `sample_health.run_date` | `text` | TEXT |
| `runs.hidden` | `integer` (not boolean) | INTEGER |

So `substr(run_date, 1, 10)` works on `sample_health` and raises
*"function substr(timestamp with time zone, integer, integer) does not
exist"* on `runs`, and a UNION of the two without casts fails outright.
Cast both arms (`run_date::text AS run_date`) and compare `hidden` to
`0`, never `false`.

This shipped as a bug in v1.0.85: `spd_usage_by_instrument_pg` caught
the error and returned `{}`, so per-instrument utilisation capacities
silently fell back to the global Evosep 100/60 pair and the feature
looked unimplemented rather than broken. **A `try/except` around a
query turns a type error into a wrong answer** — when you add one, make
the fallback path prove itself against PG, not just against SQLite.

Login-node rules still apply: these only walk the filesystem, make
symlinks and call `sbatch`. All real compute lands inside SLURM.

### PG Farm auth — two credentials, and only one of them rots

`/quobyte/proteomics-grp/brett/.pgfarm_token` holds the **long-lived
512-char service-account secret**, not a token, despite the name.
`_resolve_pgpassword()` checks `_is_jwt()` and, finding a secret,
exchanges it for a fresh JWT *on every use* — so that path is
self-healing and **its mtime tells you nothing about validity**. Do not
"fix" it because it looks old; it was last touched 23 Jul 2026 and works.
This on-demand design replaced a cron-refresh one precisely because the
cron dying on 2026-06-10 expired the JWT a week later.

What does rot is `/quobyte/proteomics-grp/brett/.pgfarm_secret.json`,
read only by `scripts/pgfarm_refresh_token.py`. The service account is
shared with FRAN, so **a rotation there silently kills every other copy
of the secret**. A stale copy mints nothing:

```
HTTP 400: {"error":"No access_token received from auth server"}
```

That is the signature of a superseded secret, not of a network or
account problem. (Happened 2026-09-04: the file held the Jun 10 secret
after a Jun 15 rotation. Fixed in place; dead copy kept at
`.pgfarm_secret.json.dead-jun10.bak`.)

DDL needs the table **owner**. Verified against the live DB 2026-09-04:
all 15 public tables in the `stan` database are owned by `brettsp`, and
`has_schema_privilege('genome-proteomics-service-account','public','CREATE')`
is **false**. So a migration needs `pgfarm auth login` — a UCD CAS
browser flow that cannot be automated. Note that `pgfarm auth whoami`
will happily print `brettsp` from cache while the cached token is
already rejected by the server, so it is not a login check.
**This is stan-specific**: in the `delimp` database the service account
owns its tables and can migrate itself. See `docs/PG_FARM.md`.

---

## CRITICAL: Always Check Primary Sources

STAN depends on external tools (DIA-NN, Sage, timsrust, ThermoRawFileParser, Percolator)
whose CLIs, flags, and output formats change between versions. **Never guess, assume, or
rely on training knowledge** for these tools — fetch primary docs first.

**Full reference (tables, gotchas, container paths, CLI flags, version pins):**
[`docs/external_tools.md`](docs/external_tools.md)

Quick `web_fetch` examples:
```
web_fetch("https://raw.githubusercontent.com/vdemichev/DiaNN/master/README.md")
web_fetch("https://raw.githubusercontent.com/lazear/sage/master/README.md")
web_fetch("https://github.com/vdemichev/DiaNN/releases/latest")
web_fetch("https://github.com/lazear/sage/releases/latest")
```

If a flag/column isn't in the primary source, add `# TODO: verify against vX.X` and tell Brett.

**The single most-misused fact:** on Hive, DIA-NN container with `.raw` support is
`/quobyte/proteomics-grp/dia-nn/diann_2.3.0.sif` (underscore). The lookalike
`/quobyte/proteomics-grp/apptainers/diann2.3.0.sif` (no underscore) silently skips `.raw`
files. Binary inside is `/diann-2.3.0/diann-linux`, not `diann`. Details in `docs/external_tools.md`.

---

## Repository Layout

```
stan/
├── CLAUDE.md                    ← you are here
├── STAN_MASTER_SPEC.md          ← authoritative design document, read before coding
├── pyproject.toml
├── README.md
├── stan/
│   ├── cli.py                   # `stan` CLI (typer)
│   ├── watcher/                 # watchdog daemon, file stability, mode detection
│   ├── search/                  # DIA-NN + Sage job builders (local subprocess + SLURM dispatcher)
│   ├── metrics/                 # metric extraction, IPS, iRT, drift, PEG, features
│   ├── gating/                  # threshold evaluation, HOLD flag, queue control
│   ├── community/               # HF Dataset submit/fetch/validate
│   └── dashboard/               # FastAPI backend + single-file React UI in public/index.html

# Runtime YAMLs live under ~/.stan/ (instruments.yml, thresholds.yml,
# community.yml, fleet.yml). They are not checked into the repo.
├── .github/workflows/
│   ├── ci.yml
│   └── consolidate_benchmark.yml
├── docs/
└── tests/
```

---

## Key Design Decisions (do not change without discussion)

### Metric hierarchy — the whole point of STAN

```
Fragment XICs/precursor  ← purest instrument signal
Precursor count @ 1% FDR ← PRIMARY metric for DIA community benchmark
PSM count @ 1% FDR       ← PRIMARY metric for DDA community benchmark
Peptide count             ← secondary for both
Protein count             ← contextual only, never used for ranking
```

Protein count is NOT the primary metric. This is an intentional and important design
decision that differentiates STAN from ProteoScape and every other QC tool. Do not
promote proteins to primary metric status anywhere in the UI, API, or docs.

### Community benchmark tracks

- Track A = DDA, Sage search, PSM count primary
- Track B = DIA, DIA-NN search, precursor count primary
- Track C = both submitted from same instrument within 24h → unlocks radar fingerprint
- Tracks are completely separate leaderboards — never mix DDA and DIA metrics

### Search standardization

All community benchmark submissions use the **community-standardized search** with
pinned FASTA + library from the HF Dataset repo. This is what makes cross-lab
comparisons valid. The frozen parameters are defined in:
- DIA: `stan/search/community_params.py` → `COMMUNITY_DIANN_PARAMS_FROZEN`
- DDA: `stan/search/community_params.py` → `COMMUNITY_SAGE_PARAMS`

Do not change these without updating the version tag and migrating old submissions.

### Instrument config hot-reload

`instruments.yml` must be hot-reloaded without restarting the watcher daemon.
The watcher polls for config changes every 30 seconds using file mtime.

### File stability detection — vendor-specific

- Bruker `.d`: directory size check every 10s, trigger after `stable_secs` (default 60s)
  consecutive checks with no size change. The `.d` is a directory, not a file.
- Thermo `.raw`: single binary file, check mtime + size, trigger after `stable_secs`
  (default 30s). File handle is closed at acquisition end.

Do not swap these — they're different because the vendors handle file writing differently.

### SPD resolution chain (v0.2.188+)

`spd` (samples per day) is the cohort key for Trends / community
benchmarks. Never hardcode SPD extraction — always go through
`InstrumentWatcher._resolve_spd(raw_path)` on ingest OR
`validate_spd_from_metadata(raw_path)` in backfills. Both apply
the same layered fallback:

1. **Bruker `.d` method XML** — `_bruker_spd_from_xml()` reads
   the HyStar_LC `<name>` element from `<N>.m/submethods.xml`
   (UTF-8) or the `HyStar_LC_Method_Name` property from
   `SampleInfo.xml` (UTF-16). Parses labels like
   `"100 samples per day"` → 100. This is authoritative when
   present because it's what the operator actually loaded in
   HyStar. Works even with cryptic PAC method names like
   `DIA_Bps_11x3-k07t13Ra85.proteoscape.m`.

2. **Bruker TDF `GlobalMetadata.MethodName`** — pattern-match
   via `_spd_from_method_string()` (e.g. `100 SPD`, `Whisper40`,
   `30spd`). Weaker than XML because the method name is
   user-defined and often inconsistent, but fills gaps when
   the XML is missing.

3. **Bruker TDF `Frames.Time`** — compute gradient length from
   first/last frame timestamps, snap to nearest known SPD via
   `gradient_min_to_spd()`. Thermo `.raw` gets this path via
   `fisher_py` InstrumentMethod or `stan.tools.trfp` metadata.

4. **`instruments.yml` cohort default** — `spd:` field on the
   instrument block. Last-resort fallback when raw-file reading
   fails (e.g. network issue, corrupt .d). Do NOT rely on this
   as the primary source — it's a blanket that stamps every run
   with the same value, which bucket-mixes cohorts when an
   operator switches gradients mid-day.

5. **Filename regex** — `(\d+)[\s_-]*spd` catches inline tokens
   like `60spd`, `60-spd`, `60 SPD`, `100SPD`. Ordered LAST so
   a mistyped filename can't override real metadata.

6. **NULL** — Trends panel renders as "SPD unknown" and the
   community benchmark treats the row as unusable for cohort
   stats.

**Backfill old NULL rows** with `stan fix-spds` — walks the
`runs` table, re-reads each raw file, and updates `spd` where
the chain now produces a definitive answer. Idempotent; safe to
re-run.

**Sample runs carry an SPD too (v1.0.85).** `sample_health.spd` is
resolved in `stan.db._resolve_sample_spd` — raw metadata first, then
`spd_from_filename()`, and *deliberately not* the instruments.yml
cohort default: a QC injection is always the same method, while a
core facility switches gradients between users through the day, so
the blanket would bucket-mix. Backfill with `stan fix-sample-spds`
(backend-aware — writes PG when `STAN_DB_BACKEND=pg`; run it where
the raw files are).

Without that column the dashboard's TIC overlay reported
`Sample (0) · Blank (0)` on a week with 185 sample acquisitions,
because the API stubbed `spd: None` and the UI filter compares
`String(r.spd) === String(spdFilter)`. Any new panel that filters by
SPD must therefore decide what an *unresolved* gradient means — the
overlay offers an explicit "SPD unknown" bucket and says how many
traces it is holding back, rather than showing a silent zero.

**Utilisation capacity is per-instrument**, from the gradients that
instrument actually runs (`spd_usage_by_instrument()` over `runs` +
`sample_health`, top two by count). The Hive counter's global
`CAPACITIES = (100, 60)` is Evosep's timsTOF ladder and is only the
fallback — scoring an Exploris against 100 SPD reports a percentage
of a method that lab has never run.

### Derived SPD is honest; conjured SPD is not

**`spd` means two different things depending on the instrument, and
that is the whole reason this function is easy to get wrong.** On the
Bruker/Evosep side SPD is a *method identity* — "100 SPD" is a named
method an operator selected, so a derived 128 invents a method that
does not exist. On the Orbitraps there is no Evosep ladder at all and
SPD is a *throughput estimate* — 1440/(30x1.25) = 38 for a 30 min
gradient is simply a true statement about that gradient. One function,
two meanings. Applying the Bruker meaning to both is what makes
"refuse anything outside the snap windows" look correct when it is not.

The cut that follows from this: kill fabrication-from-nothing, keep
derivation-from-a-real-gradient.

`gradient_min_to_spd()` snaps three Evosep windows (10-13 -> 100,
19-23 -> 60, 40-46 -> 30) and otherwise **derives** throughput as
`1440 / (minutes x 1.25)`. Measured against the live DB 2026-09-04,
60.8 % of `runs.spd` (2,751 of 4,524) holds a derived value rather than
an Evosep number, and that is correct, not a bug:

| runs.spd | gradient | instrument |
|---|---|---|
| 38 (728 rows) | 30 min | Exploris 480 |
| 19 (701) | 61 min | Exploris 480 |
| 32 (614) | 36 min | Lumos |
| 12 (541) | 96 min | Lumos |

These labs do not run Evosep. A 30 min gradient really is ~38
samples/day, the derivation is deterministic so equal gradients share a
cohort, and it is what the utilisation panel scores those instruments
against. **Do not "fix" this by returning None outside the snap
windows** — that blanks 61 % of the column and sends both Orbitraps back
to being measured against an Evosep ladder they never touch.

What is *not* defensible is inventing a number with no gradient behind
it. `minutes <= 0` returned a hardcoded 30 until v1.0.87 — a value
indistinguishable from a real 30 SPD method once stored. It answers
None now. `throughput_bucket()` still has the same shape in its final
`return spd_bucket(30)`, left in place with a TODO because fixing it
means adding an "unknown" cohort bucket, which changes community
benchmark cohort ids.

Two known-suspect populations, both awaiting a decision rather than a
patch: 265 `sample_health` rows at **128 SPD** (a 9 min gradient, just
below the 100 SPD window — probably real 100 SPD blanks) and 4 rows at
576/192/230 (2/6/5 min runs).

**Adding a new Evosep gradient**: extend `_EVOSEP_METHOD_PATTERNS`
in `stan/metrics/scoring.py` AND `GRADIENT_TO_SPD` snapping table,
and add a regression test against a real `.d` method XML in
`tests/fixtures/`.

**Never pull SPD from cohort default alone** in new code paths.
The real-time watcher did this pre-v0.2.188 and left 58 timsTOF
runs NULL despite their filenames containing `60spd` — the XML
lookup would have caught them all.

### IPS score (0–100)

Instrument Performance Score — a cohort-calibrated depth score:
```
DIA: IPS = 0.50 × s_precursors + 0.30 × s_peptides + 0.20 × s_proteins
DDA: IPS = 0.50 × s_psms       + 0.30 × s_peptides + 0.20 × s_proteins
```
Each `s_*` is a piecewise-linear percentile against an
`(instrument_family, SPD_bucket)` reference cohort. Stored as
`runs.ips_score` in SQLite, included in every community submission,
and shown as the IPS badge on the dashboard. Implementation:
`stan/metrics/chromatography.py`. Full rationale: `docs/ips_metric.md`.

The previous GRS (Gradient Reproducibility Score) was retired — it
required components (TIC reference, blank carryover) that STAN does
not collect, so it was replaced by IPS.

### Privacy — hard rules

- Raw files are NEVER uploaded anywhere
- Patient/sample metadata is NEVER collected
- The community benchmark collects aggregate metrics only
- Serial numbers (optional) are stored server-side but never exposed in API/downloads
- CC BY 4.0 on the community dataset

---

## Infrastructure

### Three repositories

| Repo | URL | Purpose |
|------|-----|---------|
| GitHub code | https://github.com/bsphinney/stan | Application code, CI, spec |
| HF Space | https://huggingface.co/spaces/brettsp/stan | Public community dashboard |
| HF Dataset | https://huggingface.co/datasets/brettsp/stan-benchmark | Community benchmark data |

### HPC: Hive (UC Davis)

- Host: `hive.hpc.ucdavis.edu` (user `brettsp`, SSH alias `hive`)
- Scheduler: SLURM
- DIA-NN, Sage, 4DFF, etc. run as SLURM batch jobs
- **PG Farm is the database** (`STAN_DB_BACKEND=pg`). The SQLite file on
  Quobyte is a leftover: ~100 concurrent SLURM writers on a network FS
  surfaced as `SQLITE_IOERR`, not a clean `SQLITE_BUSY`, and a
  2026-08-26 drain lost ~37 monitor jobs in 11 minutes. That is what
  moved the monitor pipeline to PG. Do not add a concurrent SQLite
  writer on Quobyte.
- Read the dashboard at `ucd.stan-proteomics.org`, not an SSH tunnel
- Full context doc at `/Users/brettphinney/Documents/claude_private/HIVE_CLAUDE_GUIDE.md`
  (read at session start for partition/QOS/path details)

**Hive rules of engagement — violate at your peril:**

1. **Never run compute on the login node (`login1`)**. CPU/memory-heavy
   work gets flagged. Always use `sbatch` for real work or `srun --pty`
   for interactive. Brett caught me running `uff-cmdline2` directly on
   login1 on 2026-04-24 — stop, `pkill`, resubmit as a SLURM job.

2. **Never use `~/` or `/home/brettsp/` for large artifacts** — the home
   quota is tight and others can't see it. All shared binaries, FASTA
   files, analysis outputs, and generated `.features` live under
   `/quobyte/proteomics-grp/...`. Brett's personal scratch dir is
   `/quobyte/proteomics-grp/brett/` — writable + visible to the lab.

3. **SLURM commands need module environment loaded**. Non-interactive
   `ssh hive "sbatch ..."` won't find `sbatch` on PATH. Either:
   - `ssh hive "bash -l -c 'sbatch ...'"` (login shell), or
   - `ssh hive "source /etc/profile.d/modules.sh && source
     /etc/profile.d/hpccf.sh && sbatch ..."`

4. **Partitions + QOS + account** (each row is a valid `sbatch` triple):
   | Partition | QOS | Account | Use |
   |---|---|---|---|
   | `high` | `genome-center-grp-high-qos` | `genome-center-grp` | **Default for STAN community searches.** Priority CPU; 64-CPU per-user cap. |
   | `high` | `publicgrp-high-qos` | `publicgrp` | Open-access alternative when genome-center is capped. |
   | `gpu-a100` | `genome-center-grp-gpu-a100-qos` | `genome-center-grp` | 1 A100, use for Casanovo inference/training. |
   | `low` | `publicgrp-low-qos` | `publicgrp` | Preemptible, huge capacity. Fine for fast (<30 min) jobs. `Requeue=1` recommended. |

   QOS is bound to an account — passing `--qos=genome-center-grp-high-qos`
   without `--account=genome-center-grp` returns
   `sbatch: error: Batch job submission failed: Invalid qos specification`.
   Brett's default account is `publicgrp`, so genome-center jobs MUST set
   `--account=genome-center-grp` explicitly.

   When `high` shows `(QOSGrpCpuLimit)` as the reason, fall back to `low`
   — different quota, usually works. List allowed combinations with:
   ```bash
   sacctmgr -nP list assoc user=brettsp format=account,partition,qos
   ```

5. **Check queue state** with:
   ```bash
   squeue -u brettsp -o '%.10i %.12j %.9P %.2t %.10M %.6C %.8m %R'
   ```
   Look for the REASON column — `(None)` means just waiting for scheduler,
   `(QOSGrpCpuLimit)` / `(QOSGrpGRES)` mean quota is capped.

6. **SSH ControlMaster** speeds up repeated invocations:
   ```bash
   ssh -o ControlMaster=auto -o ControlPath=/tmp/.stan_brettsp_hive \
       -o ControlPersist=300 brettsp@hive.hpc.ucdavis.edu "<cmd>"
   ```
   macOS socket path must be ≤104 bytes — keep `ControlPath` under
   `/tmp/` not `/Users/.../...`.

**Bruker 4DFF on Hive** (v0.2.200+):
- Binary: `/quobyte/proteomics-grp/brett/bruker_ff/linux/uff-cmdline2`
- `LD_LIBRARY_PATH` must include that dir (for `libtbb.so.2`)
- STAN's `_install_dir()` in `stan/metrics/features.py` respects the
  `STAN_BRUKER_FF_DIR` env var — set it to the shared path on Hive
  so `stan install-4dff` doesn't fill up the home directory:
  `export STAN_BRUKER_FF_DIR=/quobyte/proteomics-grp/brett/bruker_ff`

---

## Autonomous troubleshooting (CRITICAL)

**Answer from PG first. Do not ask Brett to run anything on an
instrument PC — nothing runs there** (see Current deployment above).

### The Hive mirror is dead — do not reason from it

`/quobyte/proteomics-grp/STAN/<HOSTNAME>/` was a per-instrument mirror
of each PC's local state. The PCs stopped writing it and then stopped
running STAN altogether. Measured 2026-09-04:

| | newest `status.json` |
|---|---|
| `TIMS-10878/` | 11 Aug 2026 |
| `DESKTOP-FOT3DAA/` | 11 May 2026 |
| `lumosRox/` | 14 May 2026 |

**A stale mirror is worse than no mirror**, because it answers
confidently with data from before the problem you are looking at. These
files are historical only. If you open one anyway, `ls -lat` it first
and say the date out loud when you quote it.

The same applies to `~/.stan/stan.db` on Brett's Mac: it is a local
read-cache that a `stan dashboard` fills from PG, not a source of truth,
and it holds whatever it last synced. Check its mtime before quoting it.

### Diagnosis protocol

1. **Ask PG.** It is the store of record for runs, sample_health,
   metrics, and dispatch state.
   ```bash
   ssh hive "bash -lc 'export PGPASSWORD=\$(cat /quobyte/proteomics-grp/brett/.pgfarm_token); \
     /quobyte/proteomics-grp/brett/stan_venv/bin/python -'" < query.py
   ```
   Pipe the script over stdin rather than nesting quotes in `ssh "..."` —
   nested `"` inside a remote `bash -lc` is the single most reliable way
   to waste a round trip here. If the connection reports an expired JWT,
   re-mint the token before believing any other conclusion.
2. **Check which version serves the surface in question** (see the table
   above). A "bug" is very often a fix that is live on main and not yet
   on Azure.
3. **Check the Hive cron logs** for the tick that should have done the
   work — `/quobyte/proteomics-grp/STAN/logs/`, and `squeue -u brettsp`
   for jobs actually queued.
4. **For raw-file questions**, the files are on the Flinders export
   (`/nfs/lssc0/flinders/proteomics/Data/raw_data/<instrument>`),
   readable from Hive.
5. **Only escalate to Brett** for things genuinely outside the cluster —
   what is physically on the instrument, or which hosted surface he has
   open.

### New jobs must publish their own logs

Any new CLI command, backfill, or background job that could fail
silently MUST write `~/STAN/logs/<command>_<timestamp>.{log,jsonl}` with
per-step status and a summary, and log errors at `logger.warning` or
above. On Hive that lands under the shared `/quobyte/proteomics-grp/STAN/`
tree where it is readable over ssh.

`sync_to_hive_mirror()` is retained for other labs' installs and is a
harmless no-op here — do not rely on it to make anything visible, and
never let a dead share break the job reporting through it.

### Config file locations

Hive + hosted read config from the package and PG. `~/.stan/*.yml` is
the single-lab install path (other labs), not this facility.

- `~/.stan/instruments.yml` — watch directories (single-lab installs)
- `~/.stan/thresholds.yml` — QC thresholds; falls back to `config/thresholds.yml`.
  **No deployment currently ships one**, so `evaluate_gates` returns PASS
  before comparing a single metric — which is why gate results are inert
  and the dashboard colours off `ips_score` instead.
- `config/` ships inside the Azure zip; `resolve_config_path()` looks in
  `~/STAN/` then `<package>/config/`.

---

## Development Workflow

### Test fixtures

`tests/fixtures/` is intentionally empty. Mock `.d` / `.raw` paths and
search-output samples are constructed by `tests/conftest.py` per-test —
add new fixture builders there rather than committing binary artifacts.

### Adding a new instrument model

1. Add entry to `~/.stan/thresholds.yml` (or the in-tree fallback in
   `stan/config/thresholds.yml` if you ship a default) with
   model-specific thresholds
2. Add model to `~/.stan/instruments.yml` example
3. Add model to the `instrument_model` enum in the community submission schema
4. Update the reference range table in `STAN_MASTER_SPEC.md` appendix

### Adding a new QC metric

1. Implement extraction in `stan/metrics/extractor.py`
2. Add column to SQLite schema in `stan/dashboard/server.py` (with migration)
3. Add field to the HF Dataset parquet schema in `stan/community/submit.py`
4. Add to the dashboard UI in `stan/dashboard/public/index.html`
5. Update `STAN_MASTER_SPEC.md` metric tables

---

## Common Mistakes to Avoid

DIA-NN, Sage, ThermoRawFileParser, Polars, HF Hub gotchas + Thermo `.raw` → mzML
conversion details live in [`docs/external_tools.md`](docs/external_tools.md).

**STAN-specific reminders that aren't in those docs:**

- **DIA-NN 2.0 column changes** — extractor must handle both 1.x and 2.0:
  `File.Name` (full path) replaces `Run` (basename); `Fragment.Info`, `Fragment.Quant.Corrected`,
  `Missed.Cleavages` may be absent. Always check `if col in df.columns` before access.
- **Bruker `.d` is a directory**, not a file — stability detection must check total
  directory size, not file mtime.
- **`analysis.tdf.Frames.MsmsType`**: 0=MS1, 8=ddaPASEF, 9=diaPASEF (verify against
  current Bruker docs — could change).
- **Thermo conversion routing**: DIA-NN 2.1+ reads `.raw` natively (no conversion);
  Sage always needs ThermoRawFileParser → mzML for `.raw`. `instruments.yml` has
  `raw_handling: "native" | "convert_mzml"` per Thermo instrument as a fallback toggle.

---

## Dashboard: Ion Cloud View (v0.2.192+, DB-backed since v1.0.16)

The drift "Ion cloud" tab has two render modes that switch automatically
depending on whether charge-labeled 4DFF data is available for the run:

- **Plotly per-charge scatter** (`DriftCloudPlotly` in `public/index.html`)
  is the preferred view. It fetches `/api/runs/{run_id}/features-by-charge`,
  which resolves in two steps: **the `feature_clouds` table first**, then
  the `LcTimsMsFeature` table in the on-disk `.features` sidecar via a raw
  `sqlite3` connection — **never import from `stan.metrics.features`
  here**. One trace per charge state, Ziggy palette (`+2` blue, `+1` teal, `+3` green,
  `+4` orange, `+5` purple, `+6` red, unassigned yellow). DIA windows are
  overlaid as rectangles grouped by `window_group` with an 8-color palette
  cycled modulo the group count. Click the legend entries to toggle charges.
- **Legacy SVG cloud** (`DriftCloudSvg`) is the fallback when neither a
  stored cloud nor a reachable `.features` exists. The friendly stub names
  both halves that are missing.

### Never make this view depend on the raw file being local

The sidecar-only lookup was the bug that made this tab useless in the
fleet, and it is easy to reintroduce. `stan dashboard` is a SQLite reader
that syncs from PG; it runs on Brett's Mac or an instrument PC, while the
`.d` lives on Hive / the Flinders NFS export. So `raw_path` almost never
resolves on the host serving the API, and every run showed *"no .features
file found next to raw data"* even though 4DFF had written a perfectly
good sidecar hours earlier. The `.features` files existed for 38 of the 40
newest runs the whole time.

The fix is a store-and-serve path, populated where the files are:

```
Hive:  .d/<name>.d.features        (4DFF, already written by the pipeline)
         │  stan backfill-feature-cloud       ← run on Hive
         ▼
       feature_clouds (PG)          run_id, source, mz, mobility, rt,
         │                          charge, intensity, n_points, n_total
         │  stan.sync.pg_to_sqlite  ← bounded, newest-first, missing keys only
         ▼
Mac:   feature_clouds (SQLite) → /api/runs/{id}/features-by-charge
```

- `stan/metrics/feature_cloud.py` does the extraction: a deterministic
  `rowid % step` stride down to `DEFAULT_MAX_POINTS` (5,000 — the same
  budget `drift_peak_clouds` uses), which
  preserves relative density so the cloud still *looks* like the run.
- Storage is a **separate table from `drift_peak_clouds`** on purpose.
  That one holds raw MS1 peaks from `detect_window_drift`; this one holds
  4DFF features with an exact charge per point. Different writers — a
  shared `(run_id, source)` key means whichever backfill finished last
  silently clobbers the other.
- `feature_clouds` rows are ~150 KB each (88 MB for 597 rows, measured
  2026-09-22), so `_pull_feature_clouds` pulls only keys the local DB is
  missing or whose xmin fingerprint moved, newest first, capped per refresh
  (`STAN_PG_CLOUD_MAX_PULL`, default 50). So a *re-backfilled* cloud now
  arrives on its own. `STAN_PG_CLOUD_FULL_REFRESH` is ignored since v1.1.8:
  while set, it used to re-download the newest 50 clouds on every tick,
  about 2 GB/day as an Azure app setting. No mirrored table has a blanket
  copy any more; see "PG Farm bills every byte you read out of it".
- PG DDL needs the table **owner** (`brettsp`, CAS login) —
  `genome-proteomics-service-account` has DML but no CREATE on schema
  public. When the table is missing, the Hive driver falls back to a JSON
  cache at `/quobyte/proteomics-grp/STAN/feature_clouds/<run_id>.json`
  (visible on the Mac as `/Volumes/...`), loadable with
  `stan backfill-feature-cloud --from-cache <dir>`.

**Hive-side scripts** (canonical copies in `scripts/`, running copies in
`/quobyte/proteomics-grp/STAN/`). They wrap the CLI with the sharding,
SLURM plumbing and JSON-cache fallback the bare command does not do.
(The Hive checkout was once described here as an unpulled patched fork;
that is no longer true — `stan_venv` imports straight from it and it
tracks main, so `git pull` there is the deploy.)

| Script | Does |
|---|---|
| `feature_cloud_backfill.py` + `.sbatch` | Extract + publish clouds from sidecars that already exist. Cheap (~80 s for a full 1,600-run scan), idempotent, 4 shards on `low`. |
| `feature_cloud_4dff.py` + `.sbatch` | Generate the *missing* sidecars with 4DFF first, then publish. Expensive (minutes + ~100 MB per run). |
| `cron_ioncloud.sh` | Hourly tick that submits the cheap one. Installed at `17 * * * *`. |

**One unreadable sidecar fails its shard every hour, forever.** The
backfill exits 1 on any extraction error, and the run is re-offered each
tick because it still has no cloud. From 2026-09-23 to 2026-10-21 shard 1
failed hourly on a single tTOF run (`09212026_HE50_60-spd-dia_S1-A2_1_24515`)
whose finished `.features` had arrived beside a 512-byte `-journal` copied
off the instrument. A `mode=ro` open refuses a file with a hot journal
(`attempt to write a readonly database`). **Open every sidecar with
`stan.metrics.feature_cloud.connect_sidecar`, never `sqlite3.connect`.**
- **What it does.** It reads past a stale journal that holds no page, with
  `immutable=1`, which writes nothing. It does so only once the pair is an
  hour old and, if the file grew under the unfinished write, after `PRAGMA
  quick_check` passes. It refuses anything else.
- **Why not read-write.** A read-write open lets SQLite roll the journal
  back. That journal's write began on an empty file, so the rollback
  truncates the 19,710-feature sidecar to 0 bytes. The drift detector, the
  dashboard fallback and `read_features` all opened read-write until 1.2.20.
- **Why nothing alerted.** The job wrote its log every hour, so the
  heartbeat counted it healthy.

Anything new placed on Hive must go under `/quobyte/proteomics-grp/STAN/`,
**not** `/quobyte/proteomics-grp/brett/` — Python puts the script's own
directory first on `sys.path` and the `stan/` checkout there shadows the
installed package, so `import stan` picks up a bare source tree.

Plotly is loaded from `cdn.plot.ly/plotly-2.35.2.min.js` — pure client-side,
same CDN pattern as React + Babel. No build step needed. If the CDN is
unreachable the Plotly component renders a "failed to load" note and the
SVG fallback still works from its own code path.

---

## Implementation Rules

**Never guess what data is available — always read the code first.**

Before implementing any new feature or metric, read the actual extractor functions
(`stan/metrics/extractor.py`) and search engine output schemas to confirm what columns
and values are available. Do not assume a field exists because it "should" be there.
The original GRS score (now retired in favor of IPS) was designed with components
(TIC reference, blank carryover) that STAN could never actually measure. Don't repeat
that mistake — confirm every input field exists in the extractor before specifying
a composite metric.

**Verify end-to-end before shipping:** trace the data path from raw file → search →
extraction → DB → dashboard to confirm every value is actually populated.

---

## Deployment & Versioning

- **Always bump both** `pyproject.toml` AND `stan/__init__.py` on every push. The
  version is how you tell which of the three surfaces a fix has reached.
- **A push to GitHub deploys nothing by itself.** Each surface updates separately:
  | Surface | How it updates |
  |---|---|
  | Hive | `ssh hive "cd /quobyte/proteomics-grp/brett/stan && git pull"` — `stan_venv` is editable, so that is the whole deploy |
  | Azure (`ucd.stan-proteomics.org`) | zip deploy, `docs/AZURE_DEPLOY.md`. Run `node scripts/check_jsx.js stan/dashboard/public/index.html` first — a JSX syntax error blanks the page rather than degrading |
  | HF Space | `hf_space/app.py` is the canonical source (v1.2.0+). `python scripts/deploy_hf_space.py` (dry run), then `--yes --record-base`. Never edit `app.py` in the Space: the script refuses to deploy over a Space that no longer matches its recorded base |
- **Say which surface you mean** when reporting a fix as shipped. "Pushed" is not "live".
- `update-stan.bat` targets instrument PCs and is **not used at UC Davis** — those
  boxes acquire only. It remains for single-lab installs elsewhere.
- Baseline Builder has its own version banner (e.g. "v3") — bump it when baseline behavior changes.

---

## PowerShell 5.1 Compatibility (instrument PCs)

> **Not used at UC Davis** — this facility's instrument PCs acquire only.
> Kept because `scripts/*.ps1` still ships for single-lab installs elsewhere.

Instrument PCs run Windows with PowerShell 5.1. When editing `.ps1` files:
- **Always rewrite the entire file** — never patch individual lines (subtle parsing traps)
- **Never use `+` string concatenation** — use `"$var;$var"` interpolation instead
- **No inline ternary `if`** — use separate `if`/`else` blocks
- **No `Where-Object { }` pipelines** — use explicit `foreach` loops
- **Use `Join-Path`** instead of string concatenation for paths
- **Never name a local variable like a parameter, in any case.** Variable
  names are case-insensitive, so `$all` IS `[switch] $All`; assigning an
  array to it throws. It killed every Bruker backup run for two weeks.
- **`return ,$collection` when returning a set/list from a function** —
  PowerShell unrolls collections on return, so a plain `return $set`
  hands back a bare `String` when it holds one item and `$null` when it
  is empty. The caller's `.Add()` then throws on a fixed-size result.
  Only needed when the caller does *not* wrap the call in `@()`; adding
  the comma to a plain array whose caller *does* wrap turns an empty
  result into a 1-element array, which is its own bug.
- **Never pass a PS array where .NET wants `string[]`** — PowerShell
  prefers the scalar overload and stringifies the array to
  `"System.Object[]"`. `[datetime]::TryParseExact($s, @("MMMyy","MMMMyy"),
  ...)` silently matches nothing. Loop the formats one at a time.

Both of the above shipped as bugs in `scripts/flinders_copy.ps1` and
were caught only because `tests/test_flinders_copy.ps1` exercises the
real functions. **There is no PowerShell on the dev Mac**, so verify `.ps1`
work with a portable `pwsh` (`PowerShell/PowerShell` release tarball,
extract and run — no install, no sudo): parse with
`[System.Management.Automation.Language.Parser]::ParseFile`, then load the
functions out of the shipped file through the AST and test them. A parse
check plus tests is stronger evidence than a blind full-file rewrite.

---

## Instrument PC Constraints

> **Not used at UC Davis** — all search runs on Hive under SLURM (see
> the cluster-only search policy). These constraints govern the
> single-lab install path that other labs run.

- **Half CPU cores** for DIA-NN/Sage — `max(2, cpu_count // 2)`. These are instrument
  workstations that may be acquiring data simultaneously.
- **No library-free DIA-NN** — too slow for QC, produces non-comparable community results.
  Always require a spectral library; raise ValueError if none provided.
- **Dual venv installs** — old `.stan\venv` and new `STAN\venv` may both exist on PATH.
  The updater must detect and migrate, removing old PATH entries.
- **thresholds.yml may not exist** — `load_thresholds()` must not crash; default to PASS.

---

## Community Submission Architecture

Community benchmark submissions go through the HF Space relay — **no HF token required**.
- Client (`stan/community/submit.py`) POSTs JSON to `https://brettsp-stan.hf.space/api/submit`
- Relay has `HF_TOKEN` secret, handles auth + parquet upload to `brettsp/stan-benchmark`
- Never re-introduce HF token requirements in client-side code
- `tests/test_pipeline.py` has 7 tests that catch version desync, schema mismatch, and token regressions

### PEG Watch (v1.2.0) — full reference `docs/PEG_WATCH.md`

- **Code**: maths `stan/metrics/peg_trends.py`; readers `get_peg_*` in
  `stan/db.py` / `stan/db_pg.py`; `GET /api/peg/overview` in
  `server.py`; share client `stan/community/peg_submit.py`
  (`stan peg-sync`, `stan community-claim`); relay `/api/peg/*` in
  `hf_space/app.py`; Thermo reader `stan/metrics/peg_trfp.py`.
- **PEG is its own channel**, not a benchmark track: it is an MS1
  property, so DDA and DIA runs share it, and it needs no search.
- **One acquisition, one row.** PG holds duplicate ingests that disagree
  on PEG. Every PEG reader, the share client and the Thermo backfill agree
  on one copy per `(instrument, basename(run_name), UTC second)`: stored
  ion hits, then newest `stan_version` (numeric), then highest `id`. A new
  PEG reader must use `_peg_canonical_sql` (PG) or `pick_canonical`
  (SQLite), or its counts will disagree with the tab and the board.
- **Never compare PEG share across instrument families.** The 1e4 floor
  is absolute, the denominator is sampled above-floor MS1 (not the TIC),
  and vendor intensity scales differ (alphatims also wraps at 65,535).
  Rank within `family × Evosep SPD`; label any cross-family view.
- **An empty read is NULL, never clean.** `'unknown'` and a
  no-signal 0.0 both look like a spotless run by score alone.
- **Thermo on Hive** goes through `trfp.sif` (no `fisher_py` in the venv).
  Conversion (~35 s, 1.3 GB RSS per file) runs **only inside SLURM**;
  nothing in the code enforces that, the callers' location does.
- **`CLAIMS_PEPPER`** on the Space: never remove or rotate once set.

---

## Documentation Maintenance

**When you implement a new feature or complete a TODO item, update ALL of the following:**

1. Check `README.md` — move the item from the TODO list to the Implementation Status table.
   Remove any **(planned)** markers from the feature description.
2. Check `docs/user_guide.md` — remove **(planned)** markers and update instructions
   to reflect actual working behavior.
3. If the feature changes config format, update the YAML examples in both files.
4. If the feature adds a new CLI command, add it to the Quick Start and user guide.

The README has an [Implementation Status](#implementation-status) table and a [TODO](#todo)
checklist. These are the source of truth for what works vs what's planned. Keep them current.

5. Check the **HF Space relay API** (`hf_space/app.py`, deployed to `brettsp/stan` with
   `scripts/deploy_hf_space.py`) — if schemas, field names,
   or metrics changed, the relay must be updated and redeployed. The submission schema in
   the relay MUST match the client-side submission code in `stan/community/submit.py`.
6. Check the **HF Space dashboard HTML** — if metrics are renamed, added, or removed,
   update the figures, table columns, reference range cards, and info cards on the dashboard.

---

## Code Style

- Python 3.10+, type hints everywhere
- Ruff for linting (`ruff check stan/`)
- Docstrings on all public functions (Google style)
- No print() — use `rich.console.Console` or Python `logging`
- All file paths as `pathlib.Path`, never raw strings
- All subprocess calls via `subprocess.run(..., check=True)` with explicit timeout
- All HF API calls wrapped in try/except with meaningful error messages
- All SQLite operations use context managers (`with sqlite3.connect(...) as con:`)

---

## Testing

```bash
pytest tests/ -v                        # run all tests
pytest tests/test_metrics.py -v        # metrics only
pytest tests/ -k "not integration"     # skip tests requiring Hive connection
```

Tests that require Hive SLURM or real instrument files are marked `@pytest.mark.integration`
and skipped in CI. They can be run manually on Hive.

When adding a test that parses DIA-NN or Sage output, add a small real
output file under `tests/fixtures/` (currently empty — commit artifacts
as you need them) rather than generating synthetic data. Synthetic data
won't catch format changes between tool versions.

---

## CI/CD

### GitHub Actions

- `ci.yml` — runs on every push/PR: install, ruff lint, pytest (no integration tests)
- `consolidate_benchmark.yml` — runs nightly at 4am UTC: downloads HF Dataset
  submissions, validates, recomputes percentiles, writes `benchmark_latest.parquet`

### Required secrets (GitHub repo settings → Secrets)

- `HF_TOKEN` — Hugging Face token with write access to `brettsp/stan-benchmark`

---

## Links

External-tool URLs and public Astral HeLa benchmark datasets:
[`docs/external_tools.md`](docs/external_tools.md). STAN's own repos:

- GitHub: https://github.com/bsphinney/stan
- HF Space: https://huggingface.co/spaces/brettsp/stan
- HF Dataset: https://huggingface.co/datasets/brettsp/stan-benchmark

---

## Questions? Ambiguities?

If anything in the spec is unclear or contradictory, check `STAN_MASTER_SPEC.md` first.
If the spec doesn't resolve it, ask Brett before guessing. Wrong assumptions about
search engine flags or output formats will cause silent failures that are hard to debug.

The spec is the source of truth. This CLAUDE.md is the development context.
Primary source docs are the oracle for external tool behavior.

**When in doubt: fetch, don't guess.**
