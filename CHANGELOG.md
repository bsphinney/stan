# Changelog

All notable changes to STAN (Standardized proteomic Throughput ANalyzer) are documented here.

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).
Versions correspond to tags in `pyproject.toml` / `stan/__init__.py`; both files
are always bumped together on every push.

**v1.0.0** is the first public release, cut 2026-05-30. Release process and
deferred items: [`docs/V1_PRERELEASE_CHECKLIST.md`](docs/V1_PRERELEASE_CHECKLIST.md).

---

## [1.2.30] - 2026-12-21

Community site and README only (Space **1.9.2**). Nothing in the STAN client changes.

- **The community site's footer asks visitors to star STAN on GitHub.**
- **The README says QC file names reach the public dataset** and names the
  opt-out (`STAN_STRIP_RUN_NAME=1`). It had said only aggregate metrics were
  submitted. It also notes that ion-trap DDA runs are held back.

## [1.2.29] - 2026-12-21

Community site only (`hf_space/app.py`, Space **1.9.1**). Nothing in the STAN
client changes.

- **Gradient names no longer repeat the gradient as a "run".** Thermo entries
  now store the gradient itself, so "~30 min gradient (38 SPD) · 30 min run" was
  wrong. The run length is shown only when it is more than 2 min longer than
  the gradient.
- **The footer says "source-available, free for academic and non-profit use"**
  instead of "open source", to match the licence.
- **Public benchmark data corrected the same day**: 245 Orbitrap DDA runs that
  had been searched as DIA now carry their Sage DDA results, 235 entries were
  removed (duplicates, runs whose mode could not be checked, or under 2,000
  PSMs), and 1,910 Thermo gradient lengths were taken from the run itself.

## [1.2.28] - 2026-12-16

- **DDA runs with ion-trap MS2 get their own Sage settings** (±0.35 Da fragment
  tolerance instead of ±20 ppm). On our Lumos files the old setting found few or
  no PSMs; the same files now give a median of about 14,000. STAN also reads the
  MS2 detector on machines without fisher_py, such as a Linux cluster, where it
  used to answer "unknown". Orbitrap DDA and DIA settings are unchanged.
- **Ion-trap DDA runs are not sent to the community benchmark for now.** They
  wait until the site shows them separately from Orbitrap MS2.
- **Thermo gradients come from the run itself.** A 40 min gradient was stored as
  Evosep's 44.
- **DDA peak width, points across the peak and peak capacity are left empty.**
  The old values came from how often a peptide was picked again, not from its
  peak.
- **The nightly benchmark build counts each acquisition once**, even when the raw
  file was renamed (`run_1.raw` and `run_1-good.raw`).

## [1.2.27] - 2026-12-15

- **Orbitrap DDA runs are recognized whatever the file is called.** STAN now
  reads Thermo's data-dependent mark from the scans themselves. Before, a DDA
  run with no "DDA" in its file or method name was searched as DIA and gave
  believable but wrong numbers. Labs with Orbitrap DDA runs should check any
  that are stored as DIA.
- **A dropped PG connection no longer stalls the hosted dashboard** for 15
  minutes. It is noticed in about a minute, and the small tables (samples,
  maintenance, cIRT) are copied before the large cloud tables.

## [1.2.26] — 2026-12-15

- **The public dashboard no longer shows staff email addresses** in the
  maintenance log. Visitors see the name before the @; signed-in operators see
  the whole address.
- **Trends said "No runs in database yet" while loading.** It now says it is
  loading, and reports an error if the request fails. Fleet no longer flashes
  "No QC data" either.
- **Fleet:** the Week at a glance card ran past the page edge with three
  instruments. An instrument with no logged column change says so, instead of
  an age counted from its oldest run ("17130 days").
- **Maintenance:** falling column wear read "+-11%".
- The Config tab no longer appears and then vanishes on read-only sites.

## [1.2.25] — 2026-12-15

Fixes found by installing STAN from scratch, as a new lab would, before
announcing it.

### Fixed
- **A Bruker run copied in during another run's search was never searched.**
  The watcher waited to see a `.d` grow, and its check loop stops while a
  search runs, so a run copied in meanwhile was already complete when first
  measured. It was ignored until STAN restarted. This affects Modes A and B,
  not Mode C. The watcher now proves such a `.d` complete from its own frame
  index, and it also waits while the data file's modification time is still
  moving, so a preallocated copy is not searched early.
- **Thermo DIA runs were searched but never stored** by `stan watch`. Reading
  the results crashed on a path type, and only the log said so. Modes A and B
  only. To recover such a run, copy its `.raw` in again, or restart the watcher
  with `startup_catchup_days` covering its date.
- **Thermo DIA/DDA detection failed on an instrument's first run, and on every
  run on Windows**, so a DDA run was searched as DIA. The output folder did not
  exist yet, and the Windows build was started through `dotnet`.
- **Orbitrap DDA runs were searched as DIA** when the raw file's metadata did not
  settle it, even with "DDA" in the file name. The name now decides before the
  MS2/MS1 ratio and before the DIA default. All modes, including Hive.
- **Orbitrap gradients were stored wrong**, rounded to an Evosep method: 44 min
  for a 30 min run, 88 for 60. The gradient is now derived from the run's own
  SPD. Peak capacity is computed from it, so it was also too high. Rows already
  stored are not changed by this release.
- **Hive jobs asked for a `dotnet` module version that no longer exists**, and the
  error was discarded. Orbitrap metadata and DDA searches would have failed from
  2026-12-14. Jobs now load the cluster's default version and warn if `dotnet`
  is missing.
- **The dashboard no longer opens to every network when Tailscale is running.**
  It listened on `0.0.0.0`, and it has no login. It now listens on `127.0.0.1`
  and the Tailscale address only. `--host` is now always used exactly as given;
  pass `--host 0.0.0.0` for the old behaviour, behind a firewall.
- **`flinders_copy.ps1` no longer copies SQLite `-wal`, `-shm` and `-journal`
  files**, and it keeps folder timestamps. A stale `analysis.tdf-wal` can
  destroy a run's frame index the next time something opens it read-write.
- **The `peg` and `full` extras pin `pyarrow<26`.** pyarrow 26 does not import
  with the `numpy<2` those extras need.
- **Python 3.10 lost the acquisition date of some Thermo files.** It cannot parse
  .NET's 7-digit fractions of a second, so STAN stored a fallback date.
- `stan doctor` and `stan test` no longer say "Synced to Hive mirror" where
  there is no mirror, and `doctor` lists only STAN's own processes.
- `stan --help` no longer lists an internal helper as a command.

### Changed
- **Installing with an AI agent is now the default in the README**, with the
  prompt to paste. The Windows instrument-PC steps moved to
  `docs/INSTALL_MODE_A_WINDOWS.md`.
- CI runs on Python 3.10 and 3.12, with and without the Bruker extra, and
  weekly. It had stopped at test collection since 2026-09-29, so no test ran.

## [1.2.23] and [1.2.24] — 2026-10-26

UC Davis timsTOF only.

### Added
- Slack page within about a minute when the HyStar queue stops (1.2.23), and a
  read-only security-software check to run before installing that watcher
  (1.2.24). See `docs/user_guide.md`.

---

## [1.2.22] — 2026-10-21

Closes the known gap left in 1.2.21. Hive only: nothing changes on the
instrument PCs, and nothing stored changes.

### Added
- **The watchdog now reports a scheduled job that has stopped finishing
  runs.** The failing-job check judges runs that finish, and waits for an
  unfinished run's verdict. A run held in the queue, or hung, never gives
  one. Its cron logs "already queued" every tick, so the cron heartbeat
  stays green too. Both happened in the last 30 days, unreported:
  - **2026-10-19:** an ion-cloud task hung from 16:17 until its 8 h time
    limit at 00:17, and the cron skipped seven times;
  - **2026-10-07:** counter run 24684245 waited in the queue from 11:30 to
    13:57.
- **How it works:**
  - **The limit.** Each of `stan-ioncloud`, `stan_count_acq` and
    `stan_db_backup` may go its cron's heartbeat limit without finishing a
    run, completed or failed: 6 h, 6 h and 30 h. So the 2.5 h queue wait
    was not news, and the 8 h hang would have posted at 21:20.
  - **What counts.** A cancelled or preempted run is not a finish, so a
    job preempted every time is reported.
  - **What it catches.** A held or hung run, a cron that ABORTs before
    submitting every tick, and an `sbatch` that fails. Failed runs followed
    by nothing at all are reported as this, not as a failing streak, which
    would have hidden it for two days.
  - **What it leaves alone.** A cron whose log has gone stale is the
    heartbeat's to report, so one cause does not post twice a day. If
    `sacct` lists no readable jobs at all, that is one "cannot check"
    warning rather than a critical alert about every job.
  - **The message.** It gives the last finished run, what the job is doing
    now (waiting in the queue, running since when, or nothing queued) and
    the cron log's last line.
  - **Cadence.** Warning, then critical at 24 h (at once for the backup),
    and at most once a day.
  - **Which host.** A job counts as scheduled here only when its cron's log
    is here (`SLURM_JOB_CRON`), so another lab's SLURM install is not told
    about jobs it never runs.
- **Replayed on the last 30 days,** with each cron log written on its
  schedule, it adds two messages and no false alarms:
  - the 19 Oct hang, at 21:20;
  - one counter line at 10:00 on 2026-09-29. From 18:15 the day before,
    nothing on login2's crontab ran, the watchdog included. On its first
    tick back, the counter had finished nothing for 15 h. That line would
    have gone out beside the heartbeat's alerts for the ion-cloud and backup
    crons' stale logs.

  The replay sees a run from its start, so it does not exercise the
  queue-wait wording; the tests do.
- **Known:** on the first tick after one of these crons is installed, or
  is back after an outage longer than its limit, its first run may not have
  finished yet. It then posts one critical "has not finished a run" (for
  48 h when nothing earlier is visible). That is true, but by the time it
  is read the job is usually running again. The 29 Sep counter line is this
  case.

## [1.2.21] — 2026-10-21

The watchdog (`stan instrument-watch`, every 20 min via
`cron_stan_alerts.sh`) now also reports a SLURM job that keeps failing. Hive
only: nothing changes on the instrument PCs, and nothing stored changes.

### Added
- **`check_job_failures`: a job that fails while it still writes its log.**
  The cron heartbeat measures silence, so it counted `stan-ioncloud` healthy
  for the four weeks its shard 1 failed every hour (fixed in 1.2.20). This
  asks `sacct` how each run of STAN's jobs ended over the last 48 h.
  - **Scheduled jobs, each with its own bar:** `stan-ioncloud` 3 failed runs
    in a row, `stan_count_acq` 4, `stan_db_backup` 1. Critical once the
    failures span 24 h, and always for the backup. A cancelled or preempted
    run neither extends a streak nor ends it, and a run still going is
    waited for.
  - **Per-file QC jobs (`stan-mon-<run>` and the dispatcher's `stan-<run>`
    searches):** 3 raw files whose latest attempt failed within 24 h. Not
    counted:
    - a file whose retry worked;
    - blanks and washes (`is_blank_or_wash`, the same rule the PEG tab and
      the benchmark use): the monitor finds nothing to measure in a blank
      and records a failure;
    - array jobs (`stan-peg-thermo`, `stan-4dffcloud`), which are bulk runs
      started by hand, not files.
  - Each message gives the cause from the job's own log: the JSON status
    line's `error` when there is one, else the first error line. Streak
    messages also give the log's path.
  - One message when it starts, then at most one a day while it continues,
    however the failures fall: a job that works now and then between
    failures is not news every time it fails again. It goes quiet once
    runs succeed.
  - If `sacct` fails, or is missing on a host that has STAN's cron logs, or
    the check itself raises, that is said once a day too, and the rest of
    the tick's alerts still go out.
  - Only STAN's job names are watched. FRAN runs under the same account and
    its jobs never post to STAN's channel.
  - **Replayed against the last 30 days of Hive's real job history,** it
    would have posted:
    - the ion-cloud alert at 15:20 on 2026-09-21, two hours after the job's
      first failed run (on other shards; shard 1's four weeks began on
      2026-09-23), then once a day;
    - the backup's one real failure on 2026-10-18 (`could not obtain a PG
      Farm token`), which nothing reported at the time;
    - one per-file message, on 2026-10-02. Counting blanks, it would have
      posted on six days.
  - **Known gap:** a run held in the queue indefinitely is waited for
    indefinitely, and the cron heartbeat stays green too, because the cron
    logs "already queued" every tick. Fixing it needs sacct's Submit time.

## [1.2.20] — 2026-10-21

Nothing changes on the instrument PCs, and nothing stored is rewritten. The
fix is in the Hive backfill. The dashboard's sidecar fallback changes too,
so it reaches every `stan dashboard` host.

### Fixed
- **The hourly ion-cloud job (`stan-ioncloud`) failed every hour for four
  weeks on one run.** Shard 1 had exited 1 every tick since 2026-09-23. The
  cause was tTOF run `09212026_HE50_60-spd-dia_S1-A2_1_24515`: its finished
  `.features` sidecar (19,710 features, 11,009 pages) arrived on Flinders
  beside a 512-byte `-journal` copied off the instrument. The journal holds
  no page record, and its write began on an empty file: 4DFF wrote the
  whole sidecar and never deleted the journal. SQLite treats a journal that
  no process holds as "hot" and will not read the database until it has
  rolled that journal back, which a `mode=ro` connection cannot do
  (`attempt to write a readonly database`).
  - **The new open.** `connect_sidecar` (in `stan.metrics.feature_cloud`) now
    reads such a file as it lies, with `immutable=1`, which writes nothing.
    It does so only when all of these hold:
    - the journal holds no page;
    - the pair has been untouched for an hour, so a 4DFF is unlikely to
      still be writing it;
    - when the file grew under the unfinished write, `PRAGMA quick_check`
      passes.

    Otherwise it raises an error that names the reason. A rollback is never
    attempted: for this run, SQLite's own recovery would truncate the
    sidecar to 0 bytes.
  - **Verified against the real file on Hive:** quick_check ok, 4,927 of
    19,710 points, z = 1–4, and the file and journal byte-identical
    afterwards.
- **Three readers opened sidecars read-write, which would have destroyed this
  one.** On a host that can write the `.d`, SQLite would recover the
  journal and leave the file empty. The three readers:
  - the feature-based drift detector (`feature_drift._query_z2_features`,
    reached through `stan backfill-window-drift`);
  - the dashboard's sidecar fallback for the ion cloud;
  - `features.read_features`.

  All three now go through `connect_sidecar`.

## [1.2.19] — 2026-10-20

The feed-freshness alerts (`stan instrument-watch`, via
`cron_stan_alerts.sh`) stop crying wolf. Hive-side only: nothing changes on
the instrument PCs, and nothing stored changes.

### Fixed
- **The Bruker "backup stopped arriving" alert fired every day on a healthy
  feed.** The instrument's copy lands at ~20:41, `cron_bruker_maintenance.sh`
  ran at 20:00 and so always read the previous day's backup, and the age was
  counted from that day's midnight in UTC. The document was already 2.1 days
  "old" when published, past the 2-day line. Now the cron runs at **22:30**
  (via `bash`), the age is taken from the backup folder's own stamp
  (`daily/<date>_180000`) in instrument-local time, and the line is
  **2.5 days**: one missed backup (routine — 10, 14 and 17 Oct have none)
  stays quiet, two in a row alert the next morning. 22:30 rather than 21:30
  because the copy task repeats every 240 min from whenever it was
  registered, so ~20:41 is an accident of registration; any slot up to ~22:10
  is possible.
- Naive instrument timestamps are read as `America/Los_Angeles` when measuring
  an age, so the Evosep check no longer adds 7–8 hours either. Failure alert
  keys still use the old parse, so no reported event is re-sent.

### Changed
- **A silent Evosep feed now says why.** The Compass backup records every
  acquisition and reaches Hive by its own copy, so when it was taken after
  the last Evosep log it decides between two messages:
  - no acquisitions since the last log → *"timsTOF idle since …"*, severity
    info, sent **once** per idle spell;
  - acquisitions after the last log → *"Evosep logs stopped arriving N days
    ago while the timsTOF kept acquiring"*, **critical**, daily.
  Nothing is muted. Deciding "idle" from new raws on Flinders was rejected:
  they come off the same PC, so a PC that stopped sending everything would
  read as idle and silence the alert exactly when it mattered.
  Each verdict needs its own evidence or the plain alert stands: "idle" needs
  a backup that is itself current (not past `BRUKER_STALE_DAYS`), and "kept
  acquiring" needs an Evosep document written ≥ 2 h after those acquisitions.
  The published Evosep document is only rebuilt every 20 h, so when the
  timsTOF returns from an idle spell the Compass backup can show the new runs
  a whole evening first; that tick sends nothing rather than a false critical.

## [1.2.18] — 2026-10-06

Community redesign **P3c**: labs counted as facilities, and the token checked
on every submission (spec
`docs/superpowers/specs/2026-09-29-community-redesign-and-precursor-lookup-design.md`
§A.5, §A.3 D2, §A.6; Brett's decision 1 of 2026-10-05). Relay
(`hf_space/app.py`) is Space **1.9.0**. Nothing stored changes, and
`compute_cohort_id`, the cohort collapse in `normalize_v1`, the P3b hold-back,
the TIC overlay's page code and PEG Watch are untouched.

**Deploy order.** Upload the facility records first
(`python scripts/set_facilities.py`, then `--yes`): relay 1.8.0 ignores the
file, so it is safe before the relay. Then the relay (1.9.0), then Hive and
Azure (1.2.18). A 1.2.18 client against relay 1.8.0 still submits (see below).
Without the file, 1.9.0 counts and words lab counts exactly as 1.8.0 did.

### Added
- **Facility records**, `identity/facilities.json` in the dataset: an opaque
  id (`f` and a number, never a name) per facility, with every lab name it
  submits under and the window in which it submitted under the default name
  'Anonymous Lab'. Written only by the admin with the new
  **`scripts/set_facilities.py`** (dry run by default: the relay's own parser,
  a diff against the dataset's copy, and what the records attribute on the live
  `benchmark_latest.parquet`; a file with any problem is refused; `--yes`
  uploads), from **`scripts/community_facilities.json`**, which holds Brett's
  decision:

  ```json
  {"f1": {"names": ["Clogged PeakTail", "Clogged Peaktail", "CloggedPeakTail"],
          "anonymous_from": "2026-04-30T23:29:00Z",
          "anonymous_until": "2026-05-01T18:27:00Z"}}
  ```

  "Clogged Peaktail" and "CloggedPeakTail" are the two other spellings claimed
  on the relay (`/api/names`); neither has a row yet. A name matches exactly
  as the claim registry matches it: in the relay's canonical form (doubled,
  leading and trailing spaces and invisible characters do not count), with
  its case and every space kept, so each spelling is listed; another email
  could claim "clogged peaktail", and it must not be folded in. A run sent
  under a listed name without its token (`name_verified` false) is not
  stamped; rows stored before 1.9.0 (null) and verified rows are. A key given
  twice anywhere in the file (`{"f1": A, "f1": B}`) makes it unreadable,
  in the relay and in the script, instead of silently keeping B. The
  window takes in the 127 'Anonymous Lab' rows of STAN 0.2.282–0.2.290
  (58 / 32 / 30 / 3 / 4), both ends included; it ends at 18:27:00Z because the
  last of them was submitted at 18:26:10.097Z. Every later 'Anonymous Lab'
  row stays unattributed. The file is kept apart from `claims.json`, whose
  record for a name `/api/verify-claim` replaces on every re-claim.
- **`facility` on every `/api/leaderboard` row** (`_leaderboard_frame`): the
  id, or '' when no record covers the row. The relay reads the file with a
  5-minute cache (`/api/admin/refresh-cache` re-reads it at once) and never
  writes it. No file means no facilities; a file that cannot be read keeps
  the last good copy and is retried after a minute; a malformed entry is
  logged and left out, never guessed at; a name or an anonymous window two
  records claim attributes nothing.
- **`name_verified`** on every stored submission (bool; null on rows stored
  before 1.9.0) and in the parquet schema. It cannot be sent or patched.

### Fixed
- **`/api/submit` with a token.** It called an undefined
  `_load_claimed_names` (NameError, a 500 for any submission carrying
  `X-STAN-Auth`) and compared a plain `token` that claims never store (they
  keep `token_hash`); that is why the client stopped sending the header in May.
  The token is now checked by `_peg_identity`, as PEG and `/api/update` do: a
  claimed name with its token is accepted and stored `name_verified`; a
  claimed name with another token is refused with 403 ("This lab name is
  claimed. Run `stan community-claim` …"); an unclaimed name with a token,
  and any submission without one (the grace period, unchanged), is accepted
  unverified. With a token the claims registry must be read, so an outage is
  503, never a claimed name taken as free. A token that verified is remembered
  for 5 minutes, so a `submit-all` backlog costs one registry read instead of
  one per run; failures are never remembered, so a just re-claimed name's new
  token is checked at once.

- **`/api/claim-name` refuses a lookalike of another lab's name.** A name
  that differs from a claimed one only in case or in runs of spaces
  ("clogged peaktail" for "Clogged PeakTail") is refused with 409 when that
  name is held by a different email, since it would read as that lab on the
  page; the owner's own email may claim such a spelling, and re-claiming a
  name one already holds is never blocked by a lookalike.

### Changed
- **Labs are counted as facilities** on the community page: `labCount()` and
  its Python port `_page_lab_count()` (the TIC summaries' lab counts) count a
  row with a facility as that facility, under whatever name it was sent, and a
  row without one by its lab name, as before; 'Anonymous Lab' without a
  facility still never counts as a second lab. A run the relay left unstamped
  because it was sent under a facility's name without the token still counts
  with that facility (`facilityOf` / `_page_facility`, from the names the
  stamped rows of the whole table carry), as a run under the same name always
  has: UC Davis's own runs from machines that send no token never make it a
  second lab. That reaches every count: the
  stats tile, the bar's "runs in view", the reference cards, Best
  Configurations (and its "best" badges, still off below 2 labs), the chart
  legends and hovers, the TIC take line, the lab trend and the lookup. The
  TIC summaries' cache key includes the records, so a new file rebuilds them.
- **The stats tile** reads "Contributing facility" / "Contributing facilities"
  once a facility record covers the names, with "under n lab names" when the
  counted facilities sent under more names than there are facilities, and
  "n runs sent as Anonymous Lab, not counted" when unattributed 'Anonymous
  Lab' runs sit beside other labs. With no file, or no record covering a name,
  it keeps the 1.8.0 wording. A glossary line says that a lab is a
  contributing facility and that 'Anonymous Lab' runs no record covers never
  count as a second lab; the Join card lists the facility code and the token
  flag among the published fields, and says that the code publicly links a
  facility's names.
- **The lab trend** never draws the selected lab's own facility, under another
  name, as "other labs": picking 'Anonymous Lab' no longer compares UC Davis
  with itself as Clogged PeakTail.
- **The client sends its claim token by default** (`stan/community/submit.py`):
  the `auth_token` from `community.yml`, whenever one is stored.
  `STAN_SEND_AUTH=0` (or false/no/off) sends none. Against a relay before 1.9.0,
  whose answer to a token is FastAPI's bare "Internal Server Error", the
  client sends the run again without the token and leaves it off for an hour,
  so a `submit-all` against relay 1.8.0 costs one extra request and loses
  nothing; a 500 that is the relay's own (JSON `detail`), a 403, 409 or 503 is
  never retried this way. A 403 for the token says to run
  `stan community-claim`. Hive's `community.yml` holds the current token for
  Clogged PeakTail: its `peg-sync` of 2026-10-06 06:25 was accepted as
  "(verified)", and PEG refuses a claimed name without its token.
- **What moves**, on the live table of 2026-10-06 (3,393 rows, all `f1`:
  3,266 Clogged PeakTail and the 127 'Anonymous Lab'), relay 1.8.0 → 1.9.0
  with the file: the stats tile "1 · Contributing lab · under 2 lab names" →
  "1 · Contributing facility · under 2 lab names". Nothing else: the in-view
  line, all 14 / 4 / 14 / 18 reference cards (DIA 50 ng, DDA, DIA all amounts,
  both modes), Best Configurations, the lab count of all 26 / 6 / 43 / 49
  cohorts in those views (what the lookup quotes), every TIC summary and the
  lab trend for every lab it lists read 1 lab before and after. Without the
  file nothing moves at all: the tile still reads "1 · Contributing lab ·
  under 2 lab names".

### Tests
- New `tests/test_relay_community_p3c.py` (115 tests): the token on
  `/api/submit` for claimed and unclaimed names with the right, a wrong, an
  empty and no token, a non-canonical claim key, a registry outage, the
  verified-token memory and a re-claim, and the stored `name_verified`
  column; the records (Brett's file parses cleanly; every live claimed and row
  name; exact matching, with case and spacing variants left out; unverified
  runs not stamped; the window to the microsecond, as datetimes and strings;
  every kind of bad entry, and a key given twice, reported and left out;
  conflicts attribute nothing); the claim-name lookalike refusal, peppered or
  not, and an owner's re-claim; `facility` on `/api/leaderboard`, never a name;
  no, bad, unreachable and changed files, the cache and the admin refresh; the
  relay never writes the file; `labCount()` against `_page_lab_count()` on 16
  row sets and 3 cohorts counted against the whole table's names, and through
  the TIC summaries with and without the file (the 1.8.0 rule when there is
  none; unstamped runs and a case variant included); the stats tile with and
  without a covering record, glossary and Join card; the lab trend, with some
  of a lab's runs unstamped; the 2026-09-29 snapshot as one facility; the client against the new
  relay (verified), the real 1.8.0 relay from git (resends without the token,
  once, then an hour off), a wrong token (an error, not resent), the opt-out,
  and which errors drop the token; and `scripts/set_facilities.py` (dry run
  uploads nothing; a bad file and a key given twice are refused; `--yes`
  uploads the exact bytes; an
  unreachable Hub is an error, not an empty dataset).
- Version pins move to 1.9.0, and the stored-row column checks take
  `name_verified` after the four P3a columns. The P2a rule, lookup, TIC and PEG
  hash pins are unchanged: P3c edits none of their regions.

## [1.2.17] — 2026-10-05

Community redesign **P3b**: the amount and FAIMS check at read time (spec
`docs/superpowers/specs/2026-09-29-community-redesign-and-precursor-lookup-design.md`
§A.3 B4/D8, §A.6; Brett's decision 3 of 2026-10-05). Relay (`hf_space/app.py`)
is Space **1.8.0**. Relay and page only: nothing stored changes (correcting the
stored amounts is P4, gated), and the STAN client is unchanged apart from the
version.

### Added
- **`/api/leaderboard` carries three fields worked out from the file name**,
  which still never leaves the server (`_leaderboard_frame`):
  - `amount_check` — `mismatch` when the file name states an amount and the
    stored one (from above 0 to 5,000 ng) disagrees with it: another amount,
    two different amounts, or a unit typo above 5,000 ng such as "HeL50ug".
    The parser is a copy of `stan/community/amount.py` (`parse_amount_ng`,
    `amount_problem`), since the relay cannot import stan; one fixture list
    runs through both copies in the tests. A stored amount above 5,000 ng is
    left to the page's existing hold-back, so the two never overlap.
  - `faims` — the stored value when there is one (STAN 1.2.16's scan-filter
    check), else true from the file-name hint, else null (nothing known; the
    page reads anything but true as no FAIMS). `faims_source` says which:
    `stored`, `filename` or ''. The hint is UC Davis's token, "Faim" or
    "Faims" ("FL271022_FaimHe1ug_…", "Ex150421_HeLa50ng_FaimsCV-60…"), on its
    own or joined CamelCase after a letter with a capital F ("HeLaFAIMS_CV45",
    "200ngFAIMS", "DIAFAIMS", "withFAIMS"), not followed by a lower-case
    letter except "pro" ("FAIMSpro"), not negated ("no_FAIMS", "noFAIMS",
    "FAIMS_off"), never on a timsTOF. A CV alone is not read. The rule lives in
    the relay only (the client reads FAIMS from the Thermo scan filters). On
    the 2026-09-29 snapshot and the live table of 2026-10-06 it marks exactly
    the 15 names containing "faim" (13 Lumos "FaimHe1ug", 2 Exploris 480
    "FaimsCV-60"), none of the 6 containing "Fail", and no timsTOF.
- **The submissions table marks amounts**: "assumed" where the run recorded
  that its amount is the lab's default (`amount_source`, sent from STAN
  1.2.16). The live table of 2026-10-06 has 15 such rows (12 Exploris 480, 2
  timsTOF HT, 1 Lumos, all 50 ng, submitted that day); older rows record no
  source and carry no mark. A row with no amount reads "not recorded" instead
  of an invented 50 ng. Under the table, a closed list of the held-back runs
  in view, each marked "unconfirmed" or "above 5,000 ng" with the reason, so a
  lab can find a run that left the rankings.

### Changed
- **A run whose file name contradicts its stored amount is held back** from
  every range, ranking, percentile and the TIC summaries (`isHeldBack` and its
  Python port `_page_held_back`, changed together and checked against each
  other). The stats row counts it apart from the >5,000 ng hold-back: "69 runs
  held back as amount unconfirmed". On the 2026-09-29 snapshot that is 71 rows,
  all STAN 0.2.376 Clogged PeakTail rows stored as 50 ng: 15 Lumos at 1 µg (13
  "FaimHe1ug" FAIMS runs, "qCHeL1ug", "He1000ng"), 18 timsTOF HT at 100 ng, 10
  at 40 ng, 10 "HeL50ug" (9 timsTOF HT, 1 Exploris 480), 8 Lumos at 100 ng and
  10 others; 69 runs once duplicate copies are removed. The four 1 µg FAIMS
  runs that led the DIA table (84,857 / 84,461 / 82,477 / 69,682 precursors)
  are in the held-back list.
- **The duplicate rule never lets an unconfirmed amount choose the copy.**
  `dedupeRuns` (and `_page_dedupe`) still prefer a copy that is not flagged
  and not stored above 5,000 ng, exactly as in 1.7.0, so the copy kept is the
  one kept before. For 5 acquisitions an older 0.2.282/0.2.283 "Anonymous Lab"
  seed copy stores the amount the name states, but it carries an
  identified-ion TIC, another run length and SPD (130 min / 10 SPD against
  164 min / 7 SPD for `FL010719_Hela200ng160m`), no LC and another lab; the
  0.2.376 copy stays, and the acquisition is held back as a whole. No amount
  is copied between copies.
- **FAIMS is part of the cohort key** (B2): a FAIMS run never shares a cohort
  with runs acquired without it, and every cohort title built from the key
  (reference cards, Best Configurations, violins, Column Comparison, the lab
  trend, the table) adds "· FAIMS". Per decision 9 there is no FAIMS filter:
  the bar's gradient menu is unchanged, and a run without FAIMS keeps the key
  it had. The lookup has no FAIMS field, so it compares a run with runs
  acquired without FAIMS, and says so under its run fields. On the snapshot
  the two Exploris 480 FAIMS runs become their own 1-run cohorts (12 and 19
  SPD, unranked).
- **No chart invents an amount.** The Depth by Throughput and platform-violin
  hovers read "amount not recorded" where they showed 50 ng, and such a point
  is an open circle rather than the 50 ng circle.
- **What moves** (relay 1.7.0 → 1.8.0):
  - 2026-09-29 snapshot (3,305 rows): runs in the stats tile 3,035 → 2,966;
    HeLa DIA 50 ng in view 2,975 → 2,906; the Lumos 9 SPD cohort 55 → 41 runs
    (median unchanged at 47,291, so Best Configurations keeps its order but
    for Exploris 19 and 38 SPD swapping 10th and 11th; DDA unchanged); Evosep
    100 SPD 626 → 585 (median 35,419 → 35,501); TIC usable rows 3,059 → 2,990,
    traces 3,023 → 2,954, menu entries 38 → 37 (7 SPD nanoLC empties).
  - live table, 2026-10-06 (3,393 rows): 71 rows unconfirmed, 69 runs held
    back, 15 FAIMS; stats tile 3,112 → 3,043; TIC usable 3,136 → 3,067, traces
    3,100 → 3,031; Evosep 100 SPD 628 → 587.
  - In both, the TIC now opens on 60 SPD (597 / 607 runs) instead of 100 SPD
    Evosep (585 / 587). The TIC code is byte-identical: only the held-back set
    it is built from moved.
- The Join card says what the file name is now also used for, and lists the
  amount source and FAIMS among the published fields.

### Tests
- New `tests/test_relay_community_p3b.py`: both parser copies on one fixture
  list; the amount check and the FAIMS rule on real snapshot names and edge
  cases (CamelCase, "FAIMSpro", negations); the derived fields on
  `/api/leaderboard`, `faims` null when nothing is known; no response (page,
  API, TIC summaries and every cohort's traces) contains any 6-character
  piece of a file name; the Python port against the page's JavaScript on the
  snapshot's five seed-copy acquisitions, with no seed copy kept; the stats
  note, FAIMS cohorts and titles, the lookup and its line of text, the table
  marks and held-back list (escaped), and "amount not recorded" hovers with
  open-circle points, in node; and the snapshot (71 / 69 / 15).
- The P1 no-file-name sweep now covers the TIC summaries and traces and names
  that P3b reads. The P2a read-time rule and lookup hash pins keep their
  fc5cb33 / ede086b values: the tests put P3b's listed edits back before
  hashing (the dedupe's usable() comes back as fc5cb33's own rule), so any
  other change still fails. TIC and PEG pins are unchanged.
- The TIC snapshot parity numbers moved as above, with the reason in the test;
  the P3a test now expects `faims` null with `faims_source` '' on an old row.

## [1.2.16] — 2026-10-05

Community redesign **P3a**: capture and accept four per-run cohort attributes,
for new runs only (spec
`docs/superpowers/specs/2026-09-29-community-redesign-and-precursor-lookup-design.md`
§A.3 B4, §A.5, decision 12; Brett's decisions of 2026-10-05). Relay
(`hf_space/app.py`) is Space **1.7.0**. No existing row is rewritten: nothing is
backfilled, and `compute_cohort_id`, the broad cohort collapse in
`normalize_v1`, the facility id (P3c) and the read-time amount check (P3b) are
untouched. Two things do change what gets stored from now on:

- **New rows store the amount the file name states.** 1.2.15 on Hive stamped
  every run 50 ng (dispatch.yml has no `amount_ng`); 1.2.16 stamps
  "FL010921_HeLa100ng_PeSe60m_1Good.raw" as 100 ng (`parsed`), keeps 50 ng
  (`assumed`) for a name with no unit such as "HeL50", and stores
  "…HeLa100ug…" as 100,000 ng, which is then held back from submission.
- **A forced re-ingest overwrites an old row's `amount_ng`.** The PG upsert's
  `COALESCE(EXCLUDED.x, runs.x)` keeps the old value only when the new one is
  NULL, and the amount is never NULL, so `STAN_FORCE_REINGEST=1` /
  `stan ingest-orphans --force` replaces a stored 50 with the parsed amount.
  Ordinary dispatch skips rows that already exist. The community page does not read the new fields yet; its TIC,
lookup and P2 code are byte-identical to 1.6.0 (hash pins unchanged).

### Added
- **Four fields on every new run**, stamped at ingest by the watcher, the Hive
  pipeline (`stan hive-process`, full and per-step) and `run_one_v1`, stored in
  `runs` and sent with each community submission:
  - `lc_model` — the LC named canonically ("UltiMate 3000", "Evosep One",
    "Vanquish Neo", "EASY-nLC 1200", "nanoElute", ...) by the new
    `stan.metrics.scoring.detect_lc_model`: the instrument-method DriverIds of
    a Thermo `.raw` (`_extract_lc_from_raw_binary`), the HyStar method of a
    Bruker `.d` (entity-escaped XML in `<N>.m/hystar.method`, then
    `HyStarMetadata.xml`). Checked on real files: a 2026-10-05 Exploris 480
    and a 2026-09-29 Lumos raw ("UltiMate 3000"), timsTOF HT `.d` folders from
    2023, 2024 and 2026 ("Evosep One"). An unrecognised device is NULL, never a
    guess. `detect_lc_system` (evosep/custom) is unchanged.
  - `lc_flow` — nano (<1 µL/min) | capillary (1–10) | micro (>10), set per
    instrument: `stan setup` asks it (skippable), `stan add-watch --lc-flow`
    sets it on a new or existing block, and on Hive it is `lc_flow:` in
    `dispatch.yml` (passed as `stan hive-process --lc-flow`; a `--raw`
    dispatch takes it from the same entry).
  - `amount_source` — declared | parsed | assumed, from the new
    `stan/community/amount.py`: a per-run declaration (`--amount-ng`) wins, then
    a unit-anchored amount in the file name (ng, ug, µg U+00B5, μg U+03BC, mcg,
    optional `_`/`-` before the unit), then the instrument default
    (`hela_amount_ng` / dispatch.yml `amount_ng`, recorded as assumed), then
    50 ng. A number without a unit never parses ("HeL50", "Hela4", "2ugli").
  - `faims` — FAIMS on (1), off (0) or unknown (NULL), from a `cv=`
    compensation voltage in the Thermo scan filters, read in the same fisher_py
    pass as the MS2 analyzer (`stan.tools.trfp.detect_scan_facts`;
    `detect_ms2_analyzer` is now a wrapper). Bruker is always 0. The filter
    format follows ProteoWizard's Thermo filter parser; it is not yet checked
    against a real FAIMS raw through fisher_py (TODO in `trfp.py`).
- **Owner migration** `migrations/2026-10-05_runs_lc_faims.sql` adds the four
  columns to PG `runs` (`faims` INTEGER, never BOOLEAN). Brett applies it when
  convenient, from the Mac:

  ```bash
  pgfarm auth login
  export PGPASSWORD="$(pgfarm auth token | tail -n1)"
  python scripts/apply_pg_migration.py migrations/2026-10-05_runs_lc_faims.sql --user brettsp --dry-run
  python scripts/apply_pg_migration.py migrations/2026-10-05_runs_lc_faims.sql --user brettsp
  ```

  The new columns change the runs table shape, so the Azure dashboard's
  PG→SQLite mirror re-fetches `runs` once (~73 MB egress).
- **Relay 1.7.0** accepts the four as optional `BenchmarkSubmission` fields
  and stores them as parquet columns (string, string, string, bool). An
  unknown `lc_flow` / `amount_source` is stored as '', an unclear `faims` as
  null, and `lc_model` is mapped onto the canonical vocabulary (a copy of
  `stan.metrics.scoring._LC_MODEL_VOCAB`, kept identical by a test) after
  `_clean_text`, with anything unrecognised stored as '': `lc_model` will be a
  cohort key (decision 12), so free text would make every spelling its own
  cohort. A bad value never rejects a submission. They are not in the v1
  completeness gate. `/api/update` may patch them, but refuses an unusable
  value with 422 and leaves the stored one alone ('' or null clears). A
  client that does not send them is stored exactly as before, plus four empty
  columns.

### Changed
- **PG writes no longer break when STAN gains a field.** `insert_run_pg`
  reads the live `public.runs` column list from information_schema once per
  process and drops row keys PG does not have, with one WARNING naming them
  and the migration. Shipping 1.2.16 before the migration is safe: verified
  read-only against the live table (2026-10-05, service account, read-only
  session) that the four new keys are the only ones dropped.
- **An amount is never sent silently when it cannot be trusted.** A declared
  amount the file name contradicts, a file name naming two amounts, or an
  amount (stored or parsed) above 5,000 ng makes `submission_readiness` answer
  needs_metrics with the reason (counted as waiting by `stan submit-all` and
  the dashboard's Sync), and `submit_to_benchmark` refuses it. Rows stored
  before 1.2.16 send `amount_source` derived from the file name. Measured
  read-only on PG (2026-10-05): of 577 unsubmitted rows, 172 pass submit-all's
  QC, blank and zero-ID gates; 10 of those have such a problem, none of them
  was ready, and no row moves from ready to held.
- `stan hive-process --amount-ng` now defaults to none (it means "declared for
  this run"); the new `--default-amount-ng` carries dispatch.yml's
  per-instrument `amount_ng`, which the dispatcher used to pass as
  `--amount-ng`. `stan ingest-orphans` reads an old sbatch's `--amount-ng` as
  that default. The watcher now lets a unit-anchored amount in the file name
  win over `hela_amount_ng`.
- **`run_one_v1` reads the LC from the raw file** (`detect_lc_system`,
  `detect_lc_model`), with the synced instruments.yml only as the fallback, and
  uses the shared amount parser in place of its own regex (which missed the
  MICRO SIGN and `50_ng` / `1-ug`).
- SQLite: `_SCHEMA` and `_migrate` add `lc_model`, `lc_flow`, `amount_source`
  (TEXT) and `faims` (INTEGER 1/0/NULL; compare `faims = 1`). Old rows stay
  NULL.
- `scripts/migrate_sqlite_to_pgfarm.py` skips columns the live PG table does
  not have yet (same information_schema read), instead of failing every row.
- The mockup v3.1 sources (`docs/community-redesign/mockup/build_mockup.py`
  and its template, with the nanoLC gradient bands) come over from the plan
  branch for P3d.

### Known gaps
- **Deploy order for `dispatch.yml`.** The dispatcher writes `--lc-flow` and
  `--default-amount-ng` into every sbatch when dispatch.yml has `lc_flow` /
  `amount_ng`, and a `stan hive-process` older than 1.2.16 rejects both with
  "No such option", which stops all ingestion. So: edit dispatch.yml only after Hive is on ≥1.2.16; remove `lc_flow`/`amount_ng` from dispatch.yml before any rollback below 1.2.16.
- Hive has no `fisher_py`, so Hive-ingested Thermo runs keep `faims` NULL (as
  their `ms2_analyzer` is already 'unknown'). P3b's file-name hint covers the
  UC Davis FAIMS runs at read time; a Hive-side reader is a follow-up.
- Hive's `/quobyte/proteomics-grp/STAN/dispatch.yml` needs `lc_flow: nano`
  on its "Orbitrap Fusion Lumos" and "Orbitrap Exploris 480" entries (both
  nanoflow, Brett 2026-10-05; the timsTOF HT's Evosep entry stays without one)
  before their runs carry a flow. The template
  (`stan hive-dispatch --print-default-config`) now has them.

---

## [1.2.15] — 2026-10-05

Community site redesign: the TIC overlay (spec
`docs/superpowers/specs/2026-09-29-community-redesign-and-precursor-lookup-design.md`
§A.4 items 1–8 and the page-weight half of §A.3 B5), in the relay
(`hf_space/app.py`, Space **1.6.0**), as in mockup v3.1. No STAN client
behaviour changes; the bump carries the relay release. No schema change and
no stored row changes. PEG Watch and the lookup are byte-identical to 1.5.0,
and so are the P2a read-time rules (the D8 dedupe, the >5,000 ng hold-back,
`colKey()`) and the B2 cohort key, pinned by hash in the tests.

### Changed
- **The page no longer downloads every stored trace.** It loaded
  `/api/tic-overlay` after the first render: 8.7 MB raw, 3.1 MB gzipped, more
  than half of a cold load. It now loads `/api/tic-summary`, 87 KB raw and
  30 KB gzipped on the 2026-09-29 snapshot, and the whole default load went
  from 5.02 MB to 1.96 MB on the wire (local relay, same snapshot, headless
  Chrome). Every run of a cohort loads from `/api/tic-traces` only when "show
  all traces" is ticked, for that cohort (100 SPD Evosep: 119 KB gzipped).
- **DIA / DDA and the QC standard follow the filter bar.** The panel's own
  acquisition-mode menu is gone; its SPD and LC menus (All LC systems ·
  Evosep only · Custom / nanoLC only), each run scaled to its own peak, the
  dashed median with its IQR and 10–90% bands, "show all traces", Plotly's
  zoom, pan, legend toggles and PNG download, and the ⛶ full-screen button
  are kept. Under the bar's "Both" the panel shows DIA, and under "All
  standards" the standard with the most runs, and its badge says so: one
  median never mixes DIA with DDA or HeLa with K562.
- **It says what it plots:** the MS1 total-ion chromatogram from the raw
  file. The identified-ion traces of older submissions (STAN 0.2.282 and
  0.2.283 among others; they start at the first identification) stay out of
  every median, as since 1.2.2, behind their own legend entry.
- **Percentiles at the same minute.** Each trace is interpolated onto the
  cohort's median time axis, and a minute has bands only where at least half
  the runs, and never fewer than 5, cover it. The page used to take them at
  the same bin index on the first trace's axis.
- **Opens on the largest cohort** (100 SPD Evosep, 626 runs on the
  snapshot). Bands only from 5 runs or more; below that each run is drawn on
  its own time axis, coloured by instrument, and the line reads "each of N
  runs (too few for a median)".
- **The page's own rows and LC rule.** The relay builds each summary from
  the same rows as every other panel: the `/api/leaderboard` rows put through
  a Python port of the page's read-time rules (one copy per acquisition, a
  usable copy first; held-back and flagged rows out) and grouped with
  `lcClass()`, not the old `inferLcSystem()`. Evosep is named only at a real
  Evosep method; an Evosep run at 36 or 46 SPD is "SPD unverified"; a run with
  no LC at an Evosep-method SPD is "LC not recorded", never Evosep, and
  appears only under All LC systems. On the snapshot: 3,305 rows, 3,061
  acquisitions, 3,059 usable, 3,023 traces (the old page counted 3,268).
- **Menu labels** use the stored run length (`gradient_length_min`), name
  nanoLC by the gradient its SPD implies as the rest of the page does
  ("38 SPD · nanoLC · ~30 min gradient · 44 min run · 515 runs +2
  identified-ion"), say "(no bands)" under 5 runs, and say what "All LC
  systems" mixes ("30 SPD · Evosep 44 min + nanoLC 44 min + LC not recorded
  43 min"); the line above the chart spells the mix out.
- **The take line** counts runs and labs with `labCount()` ("626 runs · 1
  lab") and carries the single-lab tag.
- **The DDA empty state** turns the SPD and LC menus and the checkbox off and
  says its message once, in the chart box.
- **An outage reads as one.** With no benchmark table (the dataset could not
  be read and there is no earlier copy) both new endpoints answer 503 with
  `"unavailable": true`, and the panel says "The TIC summaries could not be
  loaded", never "no traces have been submitted". When `/api/leaderboard`
  fails, the summaries are not requested and the panel says so instead of
  "Loading" for good.
- **The bar's Reset** also takes the TIC back to how it opens: All LC
  systems, the largest cohort, "show all traces" off.

### Fixed
- **Leaving full screen puts every chart back to its size.** Full screen
  stretches the plot through Plotly's autosize, which drops its height and
  width, so on the way out every chart with the ⛶ button kept the
  full-screen size (920 px tall on a 1000 px screen) until redrawn. The
  height is saved on the way in and restored on the way out, from the button
  and from the browser's own exit (Esc), with `width: null` so the width
  follows the card again (restoring the height with `autosize: false` left
  the full-screen width). Measured in Chrome on all 12 charts at 1280 and
  400 px: width and height return exactly. A rejected `requestFullscreen`
  no longer leaves an unhandled promise.

### Added
- **`GET /api/tic-summary`**: one entry per QC standard × mode × SPD × LC
  class, plus an "all LC" entry where an SPD holds more than one class, with
  its runs, identified-ion traces, labs, instruments, run lengths, the
  cohort's median time axis and p10/p25/p50/p75/p90 per mille of each run's
  peak, and for cohorts under 5 runs each run on its own axis. Built once per
  load of the submissions table (a fingerprint of the rows skips the rebuild
  when the 5-minute cache refills with the same data) and served from memory;
  0.5–0.8 s per build on the snapshot, stdlib only.
- **`GET /api/tic-traces?sample=&mode=&spd=&lc=`**: every raw MS1 trace of
  one cohort, each on its own time axis. 404 for a cohort that does not
  exist. `/api/tic-overlay` still serves every stored trace, unchanged.
- Neither new endpoint carries a file name, lab name or submission id.
- The port reads run dates as V8's `Date.parse` does on every ISO form:
  offsets with or without the colon (`+0700`), a day past the month's end
  rolled over (2026-02-30 is 2 March; month 13 and day 0 or 32 are undated),
  24:00 as the next midnight, lower-case `t`/`z`, short dates and signed
  6-digit years. So two copies with the same odd date stay one acquisition,
  as on the page, and a TIC cohort never holds more runs than the page
  counts. LC names are trimmed as JS `trim()` does (a BOM goes, U+001C
  stays). Offset-less times stay UTC on the relay (a browser reads them as
  local); STAN always writes an offset.
- `/api/leaderboard` sorts with `maintain_order=True`, so the summaries read
  the rows in exactly its order.

### Tests
- `tests/test_relay_community_tic.py` (28): SPACE_VERSION 1.6.0; the
  summary's shape; built once per data refresh (not per request, not when the
  cache refills with the same rows, once when they change); the traces
  endpoint and the old one; an outage answered 503; 71 run-date strings and
  24 LC names read identically by node's V8 and the port; no file, lab or submission names; the
  percentiles against a hand computation at the same minute (and different
  from the bin-index method); the 5-run band rule; the `lcClass()` grouping;
  the Python port against the page's own `dedupeRuns`/`isHeldBack`/`lcClass`/
  `labCount`/`runLenText` on edge-case rows (copies across offsets with and
  without colons, rolled-over days, 24:00, held-back and flagged copies,
  float counts, date-only and unparseable dates, a half SPD, LC with spaces,
  a BOM and U+001C) and on the 2026-09-29 snapshot (identical
  kept rows, usable rows and cohort membership; skipped when the snapshot is
  not on the machine); and in node: opening on the largest cohort, the menu
  labels, small cohorts, the DDA empty state, the filter bar driving the
  panel, "show all traces" fetching that cohort only and once, the page load
  fetching the summary and not `/api/tic-overlay`, a failed summary, a failed
  leaderboard, the bar's Reset, the full-screen restore in both exit paths, hostile
  instrument names and versions escaped in the menu, take line, legend and
  hovers; the new TIC code, card and CSS pinned; the lookup and PEG's server
  code pinned to ede086b; and the summaries without numpy.
- The P1, P2a, P2b, P2c and PEG tests read SPACE_VERSION 1.6.0. P1's three
  TIC tests moved to the new file. P2b's TIC pins are replaced by the new
  file's; P2c's view-state pin allows exactly the one changed `PANELS` line
  (the TIC follows `['sample', 'mode']`).

## [1.2.14] — 2026-10-01

Community site redesign, phase P2c ("Where does my run sit?"), in the relay
(`hf_space/app.py`, Space **1.5.0**). Spec
`docs/superpowers/specs/2026-09-29-community-redesign-and-precursor-lookup-design.md`
§A.3 B1, Part B §B.2/§B.4/§B.10, decision 11. Brett's decision (2026-10-01):
ship the lookup for **matching searches only**. No STAN client behaviour
changes; the bump carries the relay release. No schema change, no endpoint
and no stored row changes. The TIC overlay and PEG Watch are byte-identical to
1.4.0, and so are the P2a read-time rules (the D8 dedupe, the >5,000 ng
hold-back, `colKey()`) and the B2 cohort key, pinned by hash in the tests.

### Added
- **"Where does my run sit?" (B1)** now holds the `#where` anchor ("Where do
  I stand" in the nav), under the filter bar; the reference ranges follow it
  at `#ranges`. Enter one run's precursors (PSMs for DDA), how it was
  searched (engine and version, library or database, FDR, and for DIA
  whether it was searched alone or with other runs, and MBR), the instrument
  model, the LC and gradient (an Evosep method, one of the instrument's
  nanoLC cohorts, or a typed gradient length matched within 15% in SPD) and
  the amount.
- **Only the community search is placed.** DIA-NN 2.3.x against the frozen
  community library (`hela_timstof_202604.parquet` /
  `hela_orbitrap_202604.parquet`) at 1% run-level FDR, searched without MBR
  (alone, or with other runs and MBR off, which carries a note); for DDA,
  Sage 0.14.x against the frozen FASTA at 1% PSM FDR. Such a count gets its
  percentile in the page's own cohort (QC standard × model × mode × gradient
  × amount bucket, the same rows as the reference cards), the cohort median
  and middle half, "n runs · n labs", the single-lab tag and a strip of every
  run with the visitor's marked. The percentile is the mid-rank of the count
  among the cohort's runs. The P2b rules hold: no percentile below 5 runs
  (the values are listed, with how many the count is above), values listed
  instead of a middle half below 10, and a cohort that is missing names the
  runs at that SPD that are not ranked and why, the same gradient at other
  amounts, and the nearest ranked cohort (without a percentile against it).
  Every answer names its reference population ("one lab's history, not a
  ranking of labs; failed runs included"), and DIA answers on the timsTOF HT
  and Exploris 480 say that UC Davis's runs there used a subset library
  (decision 11).
- **Everything else is refused, with the reason.** Spectronaut, other
  engines, DIA-NN other than 2.3.x, a library-free or predicted search
  (including `--predictor` with any `--lib`), a lab-built, project or public
  library (including STAN's own `instrument_library.parquet`, and any library
  renamed to the frozen file name), MBR (`--reanalyse`), a global 1% filter,
  any other FDR (a `--qvalue 0.05` log is refused as such); for DDA another
  engine, Sage version, FASTA or FDR. A log whose frozen library belongs to
  the other vendor than the chosen instrument asks the visitor to pick the
  instrument they ran. Each refusal names
  what differs, shows the exact community command (`--lib … --fasta …
  --qvalue 0.01 --min-pep-len 7 --max-pep-len 30 --missed-cleavages 1
  --min-pr-charge 2 --max-pr-charge 4`, as in STAN's production log) with
  links to the library and FASTA, and says that cross-version calibration is
  planned, nothing is scaled until it passes validation, and not to rescale
  the number by hand. No scaling factor is applied anywhere, and the lookup
  quotes no conversion-like magnitude: the mockup's "Example (preliminary)"
  DIA-NN 2.7.0 library-free path is a refusal.
- **The search fields start unchosen.** Until the visitor says how the count
  was searched (or drops the log), the cohort is shown but the count is not
  placed. The run's fields (mode, instrument, gradient, amount) start from
  the filter bar and follow it until set in the form; the form never changes
  the bar, except through "Show this cohort in the reference ranges".
- **Drop a DIA-NN `report.log.txt`.** Read with FileReader, first 2 MB only,
  parsed into numbers and fixed vocabulary with linear patterns, skipping any
  line over 4,096 characters: the version banner, `--lib` (frozen, lab-built,
  or predicted), `--fasta-search`, `--predictor`, `--reanalyse` and the "MBR
  enabled" line, `--qvalue` or "Output will be filtered at" (no FDR stated:
  the visitor chooses), the number of files, `--cfg` (flagged), and for a
  one-file search the last "Number of IDs at 0.01 FDR" line as the count
  (STAN's count). The frozen library is recognised by its file name **and**
  the number of precursors DIA-NN reports loading from it (53,580 for
  `hela_timstof_202604.parquet`, from real DIA-NN 2.3.2 logs on Hive;
  170,284 for `hela_orbitrap_202604.parquet`), not by checksum, and the page
  says so; a log without that line is "matched by name only", and a count
  typed in without a log is labelled self-reported. When the visitor has not
  chosen an instrument and the log's frozen library is the other vendor's,
  the lookup takes that vendor's instrument with the most runs and says so.
  Checked against real DIA-NN 1.9, 2.3.0, 2.3.2 and 2.7.0 logs from Hive (GUI
  and command line, CRLF and LF) and the DIA-NN README. The library file
  name, the only free text kept, is capped at 120 characters and escaped
  wherever it is shown. On submit or a drop the answer is scrolled into view.
- **Privacy.** Nothing typed or dropped leaves the page: the lookup makes no
  network call, uses no browser storage and writes nothing to the address;
  the form says so under its fields.

### Tests
- `tests/test_relay_community_p2c.py` (29): SPACE_VERSION 1.5.0; the `#where`
  anchor and the ranges after it; no preliminary scaling or engine ratio in
  the lookup; no network, storage or address call in its code; TIC, PEG,
  `esc()`, the dedupe, hold-back, `colKey()`, cohort key and view state
  pinned to fc5cb33; the real-log fixtures' text; and in node: the
  percentile against a hand computation (ties, extremes), the cohort rules,
  missing cohorts, nanoLC minutes, defaults from the bar, unchosen search
  fields, each refusal reason (DIA and DDA), matches with their notes, the
  five real logs parsed field by field, dropping logs through a FileReader
  (placed and refused), hostile file contents (tags, bad versions, huge
  counts, `__proto__`, 5 MB, over-long lines, binary), a 2 MB hostile log
  parsed in under 200 ms, the frozen library by name and size (real, renamed,
  name only), `--predictor`, a `--qvalue 0.05` log, the instrument moved to
  the log's vendor, scrolling to the answer, hostile names in the data, and
  no network call on any interaction.
- Real DIA-NN logs of HeLa QC searches from Hive under
  `tests/fixtures/diann_logs/`, with only identifying text replaced (user and
  project directories, host names, project raw-file prefixes, an output
  name); options, echo lines, counts and CRLF line ends are DIA-NN's own
  (`.gitattributes` keeps the bytes).
- The P1, P2a, P2b and PEG tests read SPACE_VERSION 1.5.0.

## [1.2.13] — 2026-09-30

Community site redesign, phase P2b ("one cohort key, one filter bar, lab
trend"), in the relay (`hf_space/app.py`, Space **1.4.0**). Approved by Brett
2026-09-29 (mockup v3.1); spec
`docs/superpowers/specs/2026-09-29-community-redesign-and-precursor-lookup-design.md`
§A.1 item 3, §A.3 B2 and B3, §A.6 P2. No STAN client behaviour changes; the
bump carries the relay release. No schema change and no stored row changes.
Every chart §A.2 keeps is still on the page. The TIC overlay (its code and
its card, with its own SPD, LC and acquisition-mode menus) and PEG Watch
(section, CSS and script) are byte-identical to 1.3.0, pinned by hash in the
tests. The P2a read-time rules are unchanged: the D8 dedupe (a usable copy,
then the lab with more runs, then the earliest submitted, inheriting only
`column_vendor`/`column_model`), stored amounts above 5,000 ng held back, and
`colKey()` mapping "Unknown" to ''.

### Added
- **Sticky filter bar (§A.1 item 3, B2).** One state for every panel that
  ranks or compares: QC standard · DIA / DDA / Both · instrument model ·
  gradient · amount · column, with the runs in view and a Reset button. It
  sits under the stats row and stays at the top of the screen while the page
  scrolls. At phone width it folds to a one-line summary ("HeLa · DIA · 50
  ng · 2,975 runs") and a Filters button that opens the controls. Every
  option shows how many runs it would hold. The menus cascade: instruments
  follow the QC standard, mode and amount; gradients also follow the
  instrument; columns follow everything else; picking a value resets a later
  field it rules out. The root's `scroll-padding-top` is the bar's height,
  so `#join`, `#where`, `#explore`, `#methods` and `#peg` land just below
  it. Nothing is persisted: a reload starts at HeLa · DIA · 50 ng, and the
  page makes no browser-storage call.
- **Every panel says what it follows.** A badge on the reference ranges, Best
  Configurations, each Explorer chart, the four ID-free charts, the lab trend
  and the table ("HeLa · DIA · timsTOF HT · 50 ng"). A panel that leaves a
  field out says so: Depth by Amount Loaded shows "all amounts", Depth by
  Throughput and Throughput vs. Quantitation Quality "all gradients", Column
  Comparison "all columns". A filter change re-renders only the panels that
  follow the changed field.
- **Submissions table: Cohort column.** Each run's percentile is within its
  cohort, named in the new column ("Evosep 60 SPD · 50 ng (n=599)"); a
  cohort that is not ranked shows a dash and the reason. The CSV gains a
  `cohort` column.

### Changed
- **One cohort key (B2)** for the reference cards, Best Configurations, the
  violins, Column Comparison, the lab trend and the table percentiles:
  QC standard × instrument model × mode × gradient × amount bucket, from
  `lc_class()`, `grad_label()` and `abucket()` in `build_mockup.py`. Evosep
  runs are named by their method ("Evosep 60 SPD"); an Evosep run at another
  SPD is "Evosep, 30 min run (SPD 46 unverified)"; nanoLC runs by the
  gradient their SPD implies (1440 ÷ (1.25 × SPD)) and then the stored
  `gradient_length_min` run length ("~30 min gradient (38 SPD) · 44 min run",
  so two 44 min runs at 38 and 32 SPD no longer read as a contradiction); a
  run with no LC at an Evosep-method SPD is "60 SPD, LC not recorded", never
  inferred. The cohort key itself is unchanged by the naming. Amount buckets are ≤25, 50 (26–75), 100–250 and >250 ng. The
  card titles read the gradient instead of P2a's "gradients seen: 46–60 SPD"
  over a throughput tier.
- **Ranked cohorts.** A cohort is ranked with 5 or more runs and its LC known
  (evosep or nanoLC). Unranked cohorts are folded under their instrument on
  the reference cards with the reason, and left out of Best Configurations
  (whose minimum rises from 3 to 5 runs), the violins and the table
  percentiles, each of which says how many it left out.
- **The per-chart amount selects and the DIA / DDA / All tabs are views of
  the bar.** The three Explorer amount selects mirror the bar's amount and
  set it; the tabs above the table set the bar's mode. The instrument-family
  and mode checkboxes above the reference cards are gone (the bar's
  Instrument and Mode), as are the lab trend's own amount and instrument
  selects.
- **Lab trend vs. reference (B3)**, the rebuilt "Your Lab vs. Community",
  still one lab's runs over time against the community. It opens on the lab
  with the most recent runs, in its busiest recent cohort, and lists only
  cohorts in the bar's view where the lab has 5 or more dated runs (an
  undated run is never plotted, so it never counts). "Anonymous Lab", the
  relay's name for every unclaimed install, is listed as "Anonymous Lab
  (unclaimed; may be several labs)". The reference
  is the same cohort **without** the selected lab, and never "Anonymous Lab"
  (which may be the lab itself), as grey 10th–90th and 25th–75th percentile
  bands, replacing mean ± 1/2/3 σ over the whole instrument family (1,008 of
  whose 1,026 runs were the lab's own for Clogged PeakTail on Exploris). The
  baseline is the median ± 3 robust SD (1.4826 × MAD, the usual robust-σ
  control-chart convention) of the lab's own first 30 runs in the cohort. It
  is drawn from 20 runs and provisional until the 30th (every run so far,
  nothing flagged), then fixed; later runs outside it are ringed, and a white
  line follows the median of the last 15. "No other lab in this cohort yet" when
  none has 5 runs in the window. Metrics: precursors or PSMs, peptides, MS1
  mass error, MS1 signal (proteins dropped, per B3), with readable axis
  titles; window 12 months or all. Only lab pseudonyms appear, escaped.
- ID-free charts under DDA say "Not measured for DDA runs" (DIA-NN reports
  those metrics; Sage does not).
- **Every count in the bar is the view it leads to.** Each option's count is
  the runs the page shows after picking it, cascade included: with Evosep 60
  chosen, "DDA" counts the DDA runs it shows once the gradient clears, not 0.
  `setView()` and the counts share one `resolveView()`.
- Under a column filter the table's Cohort label names the column, so each
  percentile says it is among that column's runs.
- The runs tile under the header says it counts every mode and amount of the
  QC standard, and that the filter bar below narrows the view (3,035 HeLa
  against 2,975 in view by default).
- The Explorer intro names Depth by Amount Loaded as the one chart that puts
  DIA and DDA on one axis under "Both"; the reference-ranges intro lists "no
  SPD recorded" among the reasons a cohort is not ranked.

### Tests
- `tests/test_relay_community_p2b.py`: SPACE_VERSION 1.4.0; the bar's markup,
  sticky CSS, phone fold and scroll padding; the amount selects and tabs as
  views; a badge on every panel; TIC overlay and PEG Watch byte-identical to
  1.3.0 (sha256); no browser storage, and the page loads with storage that
  throws; and in node: the B2 key, the filter state driving each panel, which
  panels re-render for each field, the facet cascade, the bar's counts, tabs
  and 400 px summary, escaping of hostile names in the bar, badges and lab
  trend, the lab trend's cohort matching and reference, no file names, 8
  filter changes over 3,400 rows, every option's count against the runs in
  view after picking it (from seven starting views), the Anonymous Lab label,
  dated-run counts, the provisional baseline, the nanoLC names on every panel,
  the column in the table's cohort, and the runs tile.
- `tests/test_relay_community_p1.py`, `tests/test_relay_community_p2a.py`,
  `tests/test_relay_peg.py`: version 1.4.0; the fixture rows record an LC and
  run length; cohorts of 5; `view.mode` instead of `currentTab`; the B2 card
  titles, violin ticks and column labels; the rebuilt lab trend; the family
  checkbox test is now the bar's instrument filter.

## [1.2.12] — 2026-09-30

Community site redesign, phase P2a ("layout and cards"), in the relay
(`hf_space/app.py`, Space **1.3.0**). Approved by Brett 2026-09-29 (mockup
v3.1); spec
`docs/superpowers/specs/2026-09-29-community-redesign-and-precursor-lookup-design.md`
§A.1, §A.2, §A.3 D5–D8 and B6, §A.6 P2. No STAN client behaviour changes;
the bump carries the relay release. No schema change and no stored row
changes. Every chart §A.2 keeps is still on the page; PEG Watch, the TIC
overlay and the lab trend are byte-identical to 1.2.3.

### Changed
- **Page order (§A.1).** Header with the purpose line ("Compare your QC HeLa
  against reference ranges from labs running the same frozen search.") and
  the one-facility disclosure; nav Join · Where do I stand · Instrument
  Health Explorer · Methods · PEG Watch · Dataset · API · GitHub · Museum ·
  Arcade, the first five in-page anchors (`#join`, `#where`, `#explore`,
  `#methods`, `#peg`; "Where do I stand" lands on the reference ranges until
  the P2c lookup). Then stats, glossary (SPD, IQR, IPS), reference ranges,
  Join, How the numbers are made, the Instrument Health Explorer (Best
  Configurations moved in as its first card), LC / instrument health
  (ID-free), lab trend, PEG Watch, submissions, footer. The "Seeded with …"
  banner and the "Understanding the Metrics" section are gone; their
  content moved to the stats row and the Methods section.
- **Stats row.** Runs · labs · instrument models · latest run, all from one
  array, and a Join tile in place of the inert "Hide failed runs · 0
  flagged" card (flagged rows are always left out).
- **Reference cards (D5).** Grouped under instrument-model headings (on a
  phone only the first opens), primary metric large as the median with the
  middle half and a range bar, peptides and proteins smaller, "n runs · n
  labs" and the single-lab tag kept, cohorts of fewer than 5 runs folded
  behind "Show N sparse cohorts". Titles read "gradients seen: 46–60 SPD"
  from the runs, not the tier name. `colKey()` returns '' for "Unknown", so
  unlabelled runs never form a column card (and the table shows "--").
  Library coverage on timsTOF DIA cards, "Library-limited" above 90%.
- **Join the benchmark (D6).** Three steps (install STAN and inject Pierce
  HeLa 88328; set `display_name` in `community.yml` (`~/.stan/` on macOS and
  Linux, `%USERPROFILE%\STAN\` on Windows) or run `stan setup`, then `stan
  community-claim`; `community_submit: true` then `stan submit-all`), a link
  to `INSTALL_FOR_AGENTS.md`, "appears after the nightly rebuild at 04:00
  UTC" with comparisons called close but not yet exact, what is published,
  what is sent but not shown (the file name, which the public dataset parquet
  still carries until decision 5b), what never leaves the lab, and the exact
  published field list, read at runtime from what `/api/leaderboard` served.
- **How the numbers are made (D7 + D3).** DIA-NN 2.3.x (pinned 2.3.0; the
  relay refuses a stated version outside 2.3.x, and does not check a missing
  one) and Sage 0.14.x (pinned 0.14.7) with their frozen parameters, SEARCH_PARAMS_VERSION v1.0.0, what each count is
  (unique `Precursor.Id` at run-level `Q.Value` ≤ 0.01, from
  `stan/metrics/extractor.py`), the two empirical libraries and the FASTA
  with md5s, and plainly that the checksums on a row are stamped from the
  frozen set for any 2.3.x run (`submit.py`), not computed from the files
  searched, so they do not prove which library was used, and that UC Davis's
  timsTOF HT and Exploris 480 cohorts were searched against instrument
  subsets of those libraries (their coverage reads slightly low) with a
  full-library re-search planned (decision 11). IPS v2 definition, still hidden
  until the scores are recomputed and recalibrated. Within-vendor caveat.
- **Charts (§A.2).** Identification Depth by Platform: one violin per SPD
  cohort and acquisition mode (5+ runs), grouped by vendor with its library
  named, horizontal when a violin would get under 70 px. Depth by
  Throughput: one facet per instrument model (HT, Pro, Pro 2 apart), per
  mode under "All", stacked on phones, within-vendor caveat. Column
  Comparison: always visible, "Unknown" not a column, runs · labs · date span
  on each bar, and the empty state "needs a second known column in one
  cohort". The four ID-free charts: one colour and a monthly-median line per
  instrument model, detector-family note on MS1 signal and dynamic range,
  legends below the axis. Throughput vs. Quantitation Quality: colour by
  model, "Column not recorded" an open circle. Depth by Amount: the
  saturation sentence is replaced by the share of runs at 50 ng. Phone
  layouts no longer clip labels.
- **Best Configurations (B6).** Amount select, default 50 ng; the primary
  metric column right after Instrument; within-vendor caveat.

### Fixed
- **D8 at read time.** The page counts each acquisition once: rows with the
  same instrument, mode and all four ID counts, run dates within 2 s, are one
  run (3,305 → 3,061 on the 2026-09-29 snapshot). Of each set it keeps a
  usable copy (not flagged or held back), then the larger contributor's,
  then the first submitted. When the kept copy records no LC column and a
  dropped copy does, the kept row takes only that `column_vendor` and
  `column_model` (on a copy of the row; the fetched rows are never changed),
  so 126 of the 127 column-labelled rows keep their column (one pair are
  copies of each other) where they had been cut to 87. Choosing the copy
  that records a column instead would have swapped in 39 older seed rows
  (identified-ion TICs, no `lc_system`, other SPDs and amounts). Stored amounts above 5,000 ng are held back from
  every range and ranking (2 rows). A note under the stats row says both.
- Bug 21: the site icon is served inline and at `/favicon.ico`, and
  `mobile-web-app-capable` is set.
- Reference-card filter checkboxes escaped the family name only in text;
  it now goes through `esc()` and a data attribute. The family and mode
  filters are rebuilt from the rows in view on every render, keeping only the
  reader's unticks, so a family that appears after a QC-standard switch is
  ticked (it used to read "No data yet").
- Review fixes before deploy: a cohort split across several columns keeps
  its "All columns combined" card; column colours no longer change between
  tabs; undated rows no longer make "Latest run" read as today; the ID-free
  and Throughput vs. Quantitation Quality legends have one solid key per
  model (timsTOF Pro now lime, not a second blue), and the guideline note
  sits above that plot; the phone violin axis title is no longer cut off;
  the Explorer intro says which charts follow the DIA/DDA tab; edge-case
  wording ("the 1 submitted row", no "0 of N" clause, no field count when
  the API returned nothing); unused `.ref-*` CSS removed.

### Tests
- `tests/test_relay_community_p2a.py`: SPACE_VERSION, favicon, nav and
  anchors, page order, stats and glossary, Join card, Methods checked
  against `community_params`, `validate` and the extractor, and in node:
  card grouping and folding, `colKey()`, escaping, dedupe, held-back
  amounts, the Best Configurations amount select, violins, facets, column
  comparison, ID-free charts, the 50 ng share, the field list.
- `tests/test_relay_community_p1.py`, `tests/test_relay_peg.py`: version
  1.3.0 and the new card, badge and label markup.

## [1.2.11] — 2026-09-30

### Added
- **"Your last 5 QC runs" at the top of the PEG tab.** Brett: "easy to see
  the PEG in the last 5 runs … right at the top and compare this to
  historical averages". One tile per run, newest outlined: PEG share and
  class, "× its SPD's year median", and the percentile among this
  instrument's runs at the same SPD (gradient length changes how much PEG
  shows). A sentence compares the median of the five with the last year and
  the cleanest 90 days; a log-scale ruler and table add the last 30 days and
  every run since the first. Computed in the browser from the overview the
  tab already loads; no new endpoint. Covered by `scripts/render_check.js`
  (strip above the hero, 5 tiles, verdict, history table) on live timsTOF
  and Exploris overviews. Mockup approved 2026-09-30.

## [1.2.10] — 2026-09-29

### Fixed
- **The dashboard's "Sync N runs" button offered runs that could not be
  sent.** On UC Davis it read 699: 346 were already on the community site
  (the relay answered "duplicate" every night and nothing recorded it), 215
  lacked a metric the site requires (TIC trace, peak capacity, peak width),
  121 were below the hard gates and 18 had an unknown DIA-NN version. One rule,
  `submission_readiness()` in `stan/community/submit.py`, now decides for
  both `stan submit-all` and the button: *ready*, *waiting for metrics*
  (shown under the button), or *ineligible* (not counted).
- **A duplicate is recorded as submitted.** The relay (Space 1.2.3) names the
  existing `submission_id` in its 409 reply; the client raises
  `DuplicateSubmission` and marks the run with that id, instead of counting
  it as failed and re-sending it on every sync. With Brett's approval the 346
  UC Davis duplicates were marked in PG on 2026-09-29, each matched to its
  community row (backup `logs/mark_duplicates_20260929_192250.json`).
- **The dashboard's Sync sent DIA runs without their TIC trace.** Rows from
  `get_runs` never carry it (SQLite keeps it in `tic_traces`; PG-direct
  listings drop it), so every DIA run was rejected as incomplete.
  `attach_tic()` loads it before submitting, and the count asks once which
  runs have one (`run_ids_with_tic`) instead of fetching every trace.
- **Fleet tab** no longer tells the central dashboard to "mount the share":
  the per-host mirror card is shown only where instrument PCs run STAN.
- **Community tab** drops the stale "967 QC runs … run `stan baseline`" text.

## [1.2.9] — 2026-09-29

Community site redesign, phase P1 ("correctness"), in the relay
(`hf_space/app.py`, Space **1.2.2**). Approved by Brett 2026-09-29; spec
`docs/superpowers/specs/2026-09-29-community-redesign-and-precursor-lookup-design.md`
§A.6 P1, evidence `docs/community-redesign/REVIEW.md`. No STAN client
behaviour changes; the bump carries the relay release. Page layout and
every chart are kept, except the two Brett dropped (decisions 3 and 4).

### Changed
- **DIA and DDA never share a cohort (D1).** The reference cards and the
  column comparison key on model × SPD × amount × track (`cohortKey()`,
  shared by both), and each cohort's primary metric comes from its own
  track. The DDA rows that sat in DIA cohorts with 0 precursors ("0 -
  37,360") now get their own DDA cards; the column bars that plotted PSMs
  as precursors are gone. Best Configurations ranks DIA by precursors and
  DDA by PSMs, hides the other track's column, takes "best depth" from the
  maximum of the track's metric whatever the sort, resets its sort on every
  tab switch, and shows two tables under "All". The submissions table's
  percentile cohorts include the track, and under "All" each row shows and
  ranks on its own track's primary.
- **One facility, said so (D2).** Header disclosure line (decision 8
  wording). The banner count is the same array as the Submissions tile
  (3,279 HeLa rows, not "3,800+"). Cards, Best Configurations rows, the TIC
  line and the lab-trend note say "n runs · n labs", with a *single-lab
  reference* tag below 2 labs; "best …" badges appear only on a row with
  2+ labs; cards under 10 runs list their values instead of an IQR.
  "Established by the community" and "First-of-its-kind cross-lab" are
  gone. Labs are still counted by pseudonym until a facility id exists
  (P3), so rows mixing UC Davis's two pseudonyms count as 2 labs.
- **IPS off the public page (D3).** No IPS badge, table column, card row,
  lab-trend metric or CSV column until the reference-key fix and recompute
  ship (decision 6). The IPS card states the v2 definition (50/30/20,
  359-run calibration set) and says why scores are hidden; the proteins
  line reads "context only; not used for leaderboards; 20% of IPS"; IPS is
  out of the "Health" line. The Identification Depth vs. IPS scatter and
  the Instrument Health Fingerprint radar are deleted with their code.
- **No file names in public responses (D4, decision 5).** `/api/leaderboard`
  and `/api/cohorts` no longer return `run_name` or `fingerprint`
  (`PRIVATE_SUBMISSION_FIELDS`; `/api/cohorts` strips them at any depth).
  Chart hovers show instrument, date and SPD; the page no longer parses
  dates out of file names. `run_name` is optional at submit, so
  `STAN_STRIP_RUN_NAME=1` rows are accepted. Stored rows keep both fields
  (dedupe, `/api/update`); the published dataset parquet still carries them
  until the history scrub (decision 5b, gated).
- **TIC overlay.** Says what it plots: the MS1 total-ion chromatogram from
  the raw file. Traces whose first bin starts more than 0.1 min in are
  identified-ion traces from older STAN versions; they are kept out of the
  median and shown as their own legend entry (drawn alone where a cohort
  has nothing else). Opens on the SPD with the most runs (100 SPD, not
  7 SPD); bands only from 5 or more runs, below that each run is drawn on
  its own ("each of N runs (too few for a median)"); DDA says "No DDA TIC
  traces have been submitted yet." once, with its other controls off.
- Text: "predicted spectral library" → empirical HeLa libraries, one per
  vendor (timsTOF ~54k, Orbitrap ~170k precursors), with a within-vendor
  caveat; footer license → STAN Academic License, linked to LICENSE
  (decision 7).

### Fixed
- Both Matthews & Hayes links pointed at unrelated papers; they now go to
  doi:10.1021/ac50003a028, and the 6 / 12 point thresholds are labelled
  STAN guidelines that cite it (bug 6).
- "Not enough community data" stayed under the lab-trend plot after a QC
  standard round trip; every renderer that can write an empty state now
  clears its chart first (bug 10).
- Ordinals: 93rd, 82nd, 72nd, 11th–13th (bug 12).
- "Populated going forward by the STAN watcher" deleted from Dynamic Range
  (bug 19).

### Tests
- `tests/test_relay_community_p1.py`: no `run_name`/`fingerprint` in any
  public GET (checked against the stored values), submit without
  `run_name` (DIA and DDA, empty and absent), SPACE_VERSION, the page text,
  and the page logic run in node (cohort split, Best Configurations sort
  and badges, ordinals, TIC default/bands/DDA, bug 10, hovers).
- `tests/test_relay_peg.py`: version 1.2.2; the column-comparison label
  carries the track.

---
### Security (independent review before the P1 deploy)
- **`/api/update` checked nothing but a non-empty token.** Any
  `X-STAN-Auth` value could rewrite any submission's metadata (display
  name, flags, counts). The relay now requires the admin secret, or the
  token of the claimed lab that owns the row (and of the new name, on a
  rename); unclaimed rows, including 'Anonymous Lab', are admin-only.
- **`/api/error-reports` was public.** Reports carry the raw file's name and
  unsanitised error messages (full search command lines); now admin-only,
  with `limit` capped at 500.
- **Stored XSS in the submissions table.** Instrument, column, SPD and
  amount values from `/api/submit` were written into the page unescaped;
  they are escaped now, like the cards and Best Configurations.

### Fixed (same review)
- Best Configurations counted "Clogged PeakTail" + "Anonymous Lab" as two
  labs and showed a "best accuracy" badge under the one-facility banner; it
  now uses the same `labCount()` as every other panel.
- Under "All", the submissions table lists DIA then DDA, each by its own
  metric, and the CSV export carries both `n_precursors` and `n_psms`.
- The TIC menu is cleared for a QC standard with no traces; the header
  banner counts every standard ("Seeded with 0" under E. coli).
- The Space card (`hf_space/README.md`) declares the STAN Academic License.

## [1.2.8] — 2026-09-29

### Fixed
- **IPS scored timsTOF and Exploris runs against the wrong reference.**
  The pipeline passes the instrument family ("timsTOF", "Exploris",
  "Lumos") but `IPS_REFERENCES` is keyed "timsTOF HT" / "Exploris 480" /
  "Lumos", so only Lumos found its own cohort and the other two fell back to
  the pooled global reference (DDA likewise). Over 4,264 PG DIA runs the
  Exploris median IPS read 38 (fixed: 52) and timsTOF 66 (fixed: 53); 96% of
  Exploris runs showed below 60. `_reference_key()` now maps family and model
  names to the reference keys. Stored `runs.ips_score` values in PG were
  recomputed with Brett's approval (2026-09-29), old values backed up to
  `/quobyte/proteomics-grp/STAN/logs/ips_rewrite_*.json`. Even fixed, both
  medians sit near 52-53 rather than 60: the April references need
  recalibrating (separate decision). Tests: `tests/test_ips_reference_key.py`.

## [1.2.7] — 2026-09-29

### Security
- **Removed the built-in Resend API key.** `stan/reports/daily_email.py`
  fell back to a live key hardcoded in the (public) repository since
  April 2026, so every install sent report and alert email on one account.
  Email now needs the lab's own key: `resend_api_key` in community.yml or
  `RESEND_API_KEY`. Without one, sending fails with "No Resend API key
  configured" (`stan email-report` prints it; the Hive HT alert logs it and
  retries). The old key is being rotated; the relay's `RESEND_API_KEY`
  secret is set separately. Regression test: `tests/test_email_resend_key.py`.

## [1.2.6] — 2026-09-29

Installer and setup fixes found by the agent-install-docs audit, with the
install docs rewritten for AI agents (`INSTALL_FOR_AGENTS.md`).

### Changed
- **Error reports are off until you opt in** (Brett, 2026-09-29).
  `telemetry._is_opted_in()` now needs `error_telemetry: true` in
  community.yml; a missing key or file means off. `stan setup` question 6
  defaults to No, and its wording now says what a report actually holds:
  the error message (a failed search's message is its command line, paths
  included), the raw file's name, and the STAN/Python/OS versions.
- **Any DIA-NN 2.3.x is asset-verified** (Brett, 2026-09-29).
  `is_exact_pinned_diann` is replaced by `is_asset_hash_eligible_diann`,
  the same major.minor rule as acceptance, so 2.3.1 and 2.3.2 rows get the
  canonical FASTA and library hashes and `assets_verified=True`. On the
  same timsTOF raws 2.3.2 vs 2.3.0 measured 1.007x (219 pairs in PG).
- **Search threads respect the CPUs a process may actually use**
  (`default_search_threads()`: affinity mask, cgroup v2 quota). Instrument
  PCs keep `max(2, n // 2)`; inside a SLURM job the whole allocation is
  used, so Hive's DDA Sage jobs keep 8 threads. Sage is capped through
  `RAYON_NUM_THREADS`, and DIA-NN no longer gets `--threads` twice.
- **The dashboard's PG mirror starts only on hosts that have PG**
  (`STAN_DB_BACKEND=pg` or a PG Farm credential). An unreadable credential
  path turns the mirror off with one warning instead of failing start-up.
  `/api/capabilities` and `/api/refresh` report what start-up decided, so a
  share mounted later can't make them claim a mirror that never started.
- **An old per-instrument `community_submit: true` is not consent.** Older
  `stan setup` wrote the answer (default yes) into each instruments.yml
  block, where nothing read it. STAN still ignores it there and now says
  so once, pointing at `community_submit: true` in community.yml.

### Fixed
- **Windows installer and updater pin DIA-NN 2.3.2 and Sage v0.14.7**,
  each checked against a pinned sha256. They used to take the newest MSI
  (2.7.0 by now), whose rows the relay rejects. The pinned folder goes
  first on the user PATH; an existing 2.3.x is kept.
- **`stan.bat` downloads `install-stan.bat` when it is missing** instead
  of stopping.
- **`stan baseline` searched with the newest DIA-NN on disk** and labelled
  its rows with whatever `diann` was on PATH, so a PC with 2.7.0 beside the
  pinned 2.3.2 produced rows the relay rejects, under the wrong version.
  `_find_diann()` now prefers the pinned 2.3.x (exact pin first) and warns
  when there is none; rows carry the version of the binary that searched.
  The version is read from the last version-like token in the folder path,
  as the installer does, so `D:\Tools v1.0\DIA-NN\2.3.2` reads as 2.3.2.
- **`stan setup` and `stan add-watch` write blocks the watcher runs**
  (`enabled: true`, vendor, extensions, output_dir). Before, the watcher
  skipped every folder `add-watch` added. `setup` writes `community_submit`
  to community.yml, where `submit-all` reads it, and no longer deletes other
  instruments when you decline a folder.
- **`stan init` creates missing config files** (sharing and telemetry off)
  instead of copying templates that no longer exist; the fleet question
  defaults to None.
- **Config files with a BOM parse** (Windows PowerShell 5.1 writes one):
  instruments.yml everywhere it is read (watcher, dashboard, `setup`,
  `add-watch`, `list-watch`, `remove-watch`, the Config tab's delete),
  community.yml writes, and the Hive dispatcher's config.
- **`stan setup` could erase a lab's verified-name token.** Its email step
  re-wrote community.yml with only `email_reports` whenever the file failed
  to parse (for example a BOM file read as cp1252), dropping `auth_token`,
  `display_name` and `community_submit`. Email settings now go through the
  same safe writer as `stan community-claim`, which refuses to overwrite a
  file it cannot parse.
- **The Config tab's raw editor planted `community_submit` in
  instruments.yml** after `/api/instruments` began returning the lab-wide
  flag; the editor and the save handler now leave it out.
- **`stan setup`'s QC-filter preview scanned the whole watch folder**,
  including inside every `.d`; it now stops after 5,000 entries and never
  descends into a run.
- **The Config tab's "Community" row** shows the lab-wide
  `community_submit` from community.yml, not a stale per-instrument "No".
- **`pg_configured()` no longer lets an unreadable credential path hide a
  readable one** later in the list.

### Docs
- New `INSTALL_FOR_AGENTS.md` (instructions an AI agent follows to install
  STAN: instrument PC, separate Linux box, or SLURM cluster) and
  `docs/INSTALL_MODE_B_LINUX.md`; README, user guide, WSL and HPC guides and
  the regression checklist brought in line with the code.

## [1.2.5] — 2026-09-29

### Fixed
- **The dashboard jammed after every restart.** The PG→SQLite mirror
  (`stan/sync/pg_to_sqlite.py`) ran its pull inside `with pg:` on the
  SAME cached connection `_connect()` hands every request thread, and
  psycopg2 refuses a second `with conn:` on a connection another thread is
  inside ("the connection cannot be re-entered recursively"). A quiet
  5-minute tick is over in a moment, but the first pull after a restart
  re-copies the whole mirror and held that connection for minutes: after
  the 1.2.4 deploy every PG-direct request on Azure (`/api/runs`,
  `/api/peg/overview`) failed with 500/503 and the app stopped answering
  until it was restarted. The mirror now opens its own connection per
  pull (`_connect_with_retry()`) and closes it; request threads keep the
  cached one. Pre-existing since the mirror went PG-direct; a restart is
  what exposes it. Regression test in `tests/test_pg_mirror_incremental.py`.

## [1.2.4] — 2026-09-29

### Changed
- **Evosep vs other LC shows the side that has data.** Brett, from the
  live community page: the panel was one empty note ("So far timsTOF has
  179 QC runs from 1 Evosep lab and no non-Evosep lab sharing…"). It
  compares LCs only within one instrument family, and every family on the
  relay today has one LC side: UC Davis runs Evosep only on the timsTOF
  and its own LC only on the Exploris and Lumos. Both the STAN tab's
  community half and the relay's community page now draw a family's two
  LC slots side by side as before. A slot with runs is its full card
  (median PEG share, p25–p75 bar, clean %, labs and runs, weekly line); a
  slot without is a dashed placeholder of the same size ("Other LC · no
  lab yet — labs running timsTOF with a nanoElute or other LC can join";
  "Evosep · no lab yet" on the Orbitrap families), with one line saying
  only that family's labs are compared and the empty side fills in as
  labs join. A slot whose runs are all older than the 90-day window says
  "none in the last 90 days" instead, since its 26-week line reaches
  further back than the window. Still no cross-family side by side; a
  family no lab shares keeps its empty state; the "Your instruments" half
  and its cross-family caveat are unchanged.
  - **STAN tab:** off a timsTOF family the cards' clean rate is tagged
    *timsTOF-calibrated*, like every class-based element since 1.2.1.
    This change is the first time an Orbitrap community card reaches the
    screen (Exploris, other LC: clean 1 %).
  - **Relay page:** Space 1.2.1 (`SPACE_VERSION`), `pegLcHtml` in
    `hf_space/app.py`.
  - `scripts/render_check.js` renders one-sided answers in both
    directions, two-sided, no-data and older-runs-only answers, and a
    hostile family name, and renders each live overview against the LC
    answer its family gets today. `--peg DIR` also reads
    `relay_lc_compare_other.json` and `relay_lc_compare_none.json`.

## [1.2.3] — 2026-09-29

### Fixed
- **Every Bruker `analysis.tdf` is opened read-only and immutable.**
  Merges Brett's `fix/tdf-immutable-opens` (e328906, written 2026-09-21):
  12 of 18 production opens were read-write, and a read-write open of a
  `.d` copied off the instrument with a stale, mid-acquisition
  `analysis.tdf-wal` checkpoints that WAL into the finished file and
  truncates its frame index, making the run unrecoverable (350 damaged
  `.d` on the cluster, 63 of them in 77 minutes on 2026-04-27).
  `stan.tdf.connect_tdf()` is now the only way in, and
  `tests/test_tdf_immutable_guard.py` fails on any other open, including
  the PEG Watch code added since.

## [1.2.2] — 2026-09-29

### Fixed
- **timsTOF PEG and window drift read shifted frames since 2026-05-07.**
  The Hive venv got pandas 3.0.2 that evening (with alphatims 1.0.8).
  Under pandas 3's Copy-on-Write, alphatims' chained assignments that zero
  its dummy frame 0 do nothing, so the dummy keeps frame 1's values and
  every `TimsTOF[fid]` window starts NumPeaks(frame 1) (~30,000) events
  early: an "MS1 frame" was the tail of the preceding diaPASEF MS2 frames
  plus most of the MS1 frame, minus its own last events. Proven
  event-for-event against `analysis.tdf_bin` (Hive jobs 24190826,
  24191566): a heavy HeLa QC read 19.51 % PEG share under pandas 3 and
  16.38 % with the true frame; stored timsTOF PEG since May 7 is biased
  +15–26 % relative. `window_drift` reads the same windows.
  - `stan[peg]` / `stan[full]` pin `pandas<3`.
  - New `stan.metrics.alphatims_guard.frame_table_problem`: after
    alphatims loads a `.d`, frame 0 must be the zeroed dummy. If it is
    not (any pandas/alphatims combination), the PEG reader raises
    `PegReaderUnavailable` (PEG stays NULL) and window drift returns
    `unknown`, so a shifted read never becomes a number.
  - Hive venv downgraded to pandas 2.2.3 (see docs/PEG_WATCH.md); the
    affected timsTOF rows are re-scored only after Brett reviews the
    before/after.

## [1.2.1] — 2026-09-29

### Fixed
- **The PEG tab implied the Orbitraps were dirtier than the timsTOF.**
  They are not. STAN's PEG measurement is not comparable across
  instrument families: the Bruker reader yields raw per-push TOF events
  stored as uint16 (recorded timsTOF PEG ions: median 24,365, max 65,260
  against a 65,535 ceiling), while Orbitrap centroids run from a median of
  110–190k to a max of 4.5–6.0 × 10⁹, so at
  the same absolute 10⁴ floor a timsTOF run records ~3 PEG ions to an
  Orbitrap's ~27. The ion-count-driven score and its classes follow: the
  live tab showed the timsTOF 15 % clean against 1 % on Orbitraps whose
  90-day median PEG share is 25–35× lower (timsTOF 4.66 %, Lumos 0.14 %,
  Exploris 0.19 %). All three show the same ladder (PEG8–13, mostly
  [M+NH₄]⁺). Interim UI fix, no data or colour changes:
  - **Evosep vs other LC → Your instruments** drops the clean column
    whenever its rows span more than one instrument family, and the
    caveat says the score and classes are calibrated on timsTOF data;
    PEG share is the closer measure. The community half (one family) keeps
    its clean %.
  - **Off a timsTOF**, the Clean and Heavy QC tiles, the timeline's class
    legend and the calendar legend are tagged *timsTOF-calibrated*, with a
    one-line note to compare PEG share instead, and the headline no longer
    quotes the best-90-day clean rate ("…when N % of QCs came back
    clean").
  - `scripts/render_check.js` renders the tab once per
    `peg_overview_<name>.json` in the `--peg` directory (and a synthetic
    Exploris view without one) and asserts all of the above.
  The measurement itself is unchanged; a fix needs a design
  (`docs/PEG_WATCH.md`, Known limitations). A read-only prototype since
  found most of the Orbitraps' ~27 matches are chance hits on dense
  centroid spectra (decoy ladders shifted 40–200 ppm match 20–23), so the
  Orbitrap ion count is not evidence of more PEG either.

---

## [1.2.0] — 2026-09-28

PEG Watch: STAN's per-run PEG score leaves the run modal and becomes a
history and a community board. Reference: `docs/PEG_WATCH.md`; design:
`docs/superpowers/specs/2026-09-28-peg-watch-design.md`.

### Added
- **PEG tab** on the dashboard (`?tab=peg`, `GET /api/peg/overview`). Per
  instrument: timeline with a 14-day median, auto-detected contamination
  episodes (median ≥ 3 % for ≥ 14 days), best 90-day baseline, daily
  calendar, oligomer-ladder fingerprint, PEG per LC-column period, median
  precursors per PEG class, the community leaderboard, an Evosep vs other
  LC comparison, the one-night isolation protocol, and what the lab shares.
  Ranks and trends use **PEG share of MS1** (`peg_intensity_pct`), because
  the 0–100 score saturates: 29 % of UC Davis timsTOF runs score exactly
  0 and 95 score exactly 100.
- **Community PEG board**, a channel separate from the benchmark tracks:
  PEG comes from MS1 and needs no search. `stan peg-sync [--backend pg]
  [--dry-run]` (opt-in `peg_share: true` or `STAN_PEG_SHARE=1`) resends
  every shareable QC run in batches of 2,000; the relay keeps what changed.
  Relay: `POST /api/peg/submit`, `GET /api/peg/leaderboard`, `/trend`,
  `/lc-compare`, stored as `peg/peg_latest.parquet` + `peg/submissions/`.
  Evosep runs only are ranked, within instrument family × Evosep SPD,
  ≥ 5 runs; a public "Evosep PEG Watch" section on the community page.
  File names never leave the lab (`run_key` is a truncated sha256).
  `scripts/cron_community_sync.sh` runs `peg-sync` after `submit-all`.
- **`stan community-claim`**: re-verify the lab name by email and store a
  fresh `auth_token`. Claimed names must present it on the PEG channel.
- **Thermo PEG on Hive.** The Hive venv has no `fisher_py`, so 0 of 2,924
  Orbitrap QC rows had a score. `.raw` now falls back to the
  ThermoRawFileParser container (`stan/metrics/peg_trfp.py`, ~35 s and
  1.3 GB per file, inside SLURM only). `scripts/peg_backfill_thermo.sbatch`
  scores the history on `low`.
- **The relay source is in the repo** (`hf_space/`), deployed only by
  `scripts/deploy_hf_space.py`, which refuses to overwrite edits made in
  the Space, avoids the sync window, and waits for the new version.

### Fixed
- **The relay would not have survived its next rebuild.** Its Dockerfile
  installed every package unpinned, and huggingface_hub 2.0 dropped the
  `huggingface_hub.hf_api.CommitOperationAdd` re-export `app.py` imported
  (the live 1.1.0 relay too). CI caught it on 2026-09-29. `app.py` now
  imports the public top-level name, `hf_space/Dockerfile` pins the
  versions the relay tests pass against, and `deploy_hf_space.py` ships
  the Dockerfile with `app.py` in one guarded commit.
- **Duplicate ingests counted twice.** PG held 1,674 timsTOF rows for
  1,404 acquisitions, and copies disagreed on PEG in 168 of 241 groups.
  Every PEG reader keeps one row per `(instrument, basename, UTC second)`:
  stored ion hits, then newest `stan_version` by number, then highest id.
  The share client ranks by the same keys, so the tab and the board agree.
- **Empty reads stored as clean.** A run with no MS1 signal scored 0.0 /
  `clean`. The watcher, the Hive pipeline and the Thermo path now leave
  PEG NULL, and the readers drop old rows with 0 precursors, 0 ions and
  0 % (19 timsTOF acquisitions).
- `PegBadge` shows `unknown` as grey "n/a" instead of a green 0.0; the
  QC History PEG column sorts by score; the PEG sparkline counts exact
  zeros; the Samples tab badge reads `sample_health`.
- The tab row no longer wraps onto two lines at desktop width and scrolls
  on its own on a phone.
- Docstrings: `intensity_pct` is over sampled MS1 peaks above 1e4, not the
  TIC; heavy runs are not held from the community.

### Security
- Claim email hashes are peppered with the Space secret `CLAIMS_PEPPER`
  (HMAC, entries marked `"v": 2`) so a public ranking cannot be joined to
  a list of candidate emails. Never remove or rotate it once set.
- Lab names are canonicalised (NFKC, invisible characters dropped) before
  any claim lookup, so a look-alike cannot pass as an unclaimed name.
- Claim limits are keyed by the caller, with a `claim_id` binding the
  wrong-guess budget to whoever asked for the code.

### Deploy
- Each surface separately, in the order of spec §6: merge; HF Space via
  `scripts/deploy_hf_space.py` + `CLAIMS_PEPPER`; re-claim the lab name;
  Hive `git pull` + copy `cron_community_sync.sh`; Azure zip deploy +
  `STAN_PEG_SHARE=1`; then the Thermo backfill. `$ScriptVersion` in both
  instrument copy scripts is 1.2.0 (no behaviour change there).

---

## [1.1.12] — 2026-09-24

### Fixed
- **CI had not run a test since 2026-08-31** (540 passed, the last green run). From
  09-02 a ruff error failed the job before pytest; from 09-05, once that was fixed,
  pytest aborted at collection: three PG test modules import `psycopg2.extensions`,
  and `psycopg2` is deliberately not a package dependency, so `pip install -e ".[dev]"`
  never installed it. The CI job now installs `psycopg2-binary` explicitly, as Azure's
  requirements and the Hive venv already do. CI configuration only; no runtime change.
- The `No url found for submodule path '.claude/worktrees/agent-a0ce599b'` line in
  CI logs was the gitlink removed in 1.1.11 -- a post-job warning that appears in
  green runs too, never the cause of a failure.

## [1.1.11] — 2026-09-24

### Fixed
- README no longer states a version (it said 1.0.0 against a 1.1.10 package); it points
  here instead, so it cannot drift again.
- Removed `.claude/worktrees/agent-a0ce599b`, a local agent worktree committed as a
  submodule entry in `fad533a` (2026-04-10), before `.gitignore` excluded `.claude/`;
  the later ignore rule never untracked it. No code change.

## [1.1.10] — 2026-09-23

### Fixed
- **Maintenance events logged in PG mode lost six of their fields.**
  `insert_event_pg` inserted only a hardcoded list of nine columns that
  predated `migrations/2026-08-28_maintenance_downtime.sql`. `log_event` put
  `first_run`, `part_spec`, `end_date`, `created_by`, `created_at` and
  `share_community` into the row, and the insert then dropped them. Every event
  from the hosted dashboard's form lost them too, so:
  - column changes never anchored to their first run (hence the panel's
    persistent "No `first_run` is recorded");
  - emitter changes lost their bore;
  - downtime spans lost their end;
  - entries lost the signed-in identity that logged them.
  The one row that ever had a `first_run` got it from a hand-written UPDATE.
  Values already lost can't be recovered. The existing tests all mocked the
  insert out, and new tests run the real one.

### Added
- A Michrom C18 10cm x 150um, 1.5um column in `config/columns.yml`, the same
  geometry as the PepSep Max. It went into the timsTOF HT on 2026-09-16 at
  12:09 PDT (first run 24444). This was logged on 2026-09-23 and dated from
  the Evosep HP pressure log: resistance stepped from 190.6 to 179.0
  bar/(uL/min) across the Preparation run, and there was no other step
  between Sep 2 and Sep 22.

---

## [1.1.9] — 2026-09-23

### Fixed
- **The Bruker backup mirror had copied nothing since 2026-09-08.** In
  `copy_bruker_backup.ps1`, `$all = @(Get-ChildItem ...)` assigned to the
  declared `[switch] $All` parameter: PowerShell variable names are
  case-insensitive. The assignment threw, and under
  `ErrorActionPreference=Stop` every scheduled run ended right after logging
  `mirror:`, exit 1, with no error in the log. The Hive mirror stayed at
  2026-09-07, so the Maintenance panel and `bruker_alert.py` had no new data
  for two weeks.
  - Found by a Claude session on TIMS-10878, which ran a hand-patched copy
    and copied 3 backups (7.1 GB) in 45 s.
  - The variable is renamed to `$sourceFiles`.
  - `tests/test_instrument_copy_scripts.ps1` now rejects any assignment that
    reuses a parameter's name. A scan of all 15 `.ps1` files in the repo
    found no other case.
  - Both `$ScriptVersion` banners go to 1.1.9. The installers refresh a PC's
    copy only when the version differs, and the test had been failing since
    v1.1.6 on that drift.

---

## [1.1.8] — 2026-09-22

### Fixed
- **PG Farm egress: ~20 GB/day of reads for data that had not changed.** PG
  Farm is on Google Cloud, and every byte read out of it is billed to the
  Library. On 2026-09-22 they reported ~$150/month, mostly ours.
  - **Dashboard mirror** (`stan/sync/pg_to_sqlite.py`): each refresh used to
    copy `runs`, every TIC array and seven detail tables in full: 73 MB,
    every ~5.5 minutes, from the always-on Azure app. Each table is now
    fingerprinted on `xmin`, and only the keys whose fingerprint moved are
    fetched. Measured on live PG: 3 KB per quiet tick, and the local copy
    matches PG row for row.
  - **Rollout-safe:** a change in which columns are copied re-fetches that
    table once.
  - **Ion clouds** go through the same path. A re-backfilled cloud now
    arrives on its own, and `STAN_PG_CLOUD_FULL_REFRESH` is ignored: while
    set, it used to re-download 50 clouds on every tick.
  - **Hive crons**, measured on the wire:
    - Dispatcher: 263 → 3 MB/day. It sends PG the walked paths and gets back
      only the unknown ones, and a failure still falls back to per-file checks.
    - ht-watch: 340 → ~115 MB/day, reading a 50-day window.
    - Watchdog/Evosep documents: 72 → 1 MB/day, via an xmin-keyed cache and
      `STAN_PG_DOC_CACHE_DIR`.
    - Ion-cloud backfill: 36 → 5 MB/day.
    - Evosep index: 7 → 0.06 MB/day.
  - Community sync is deliberately unchanged. A 30-day window would save
    ~11 MB/day, but it would silently never push a run that becomes
    submittable late.
- **Dispatcher: one unreadable watch dir no longer aborts the tick for every
  instrument.** The walk now happens before dispatch, so an ESTALE on one
  share would otherwise have stopped them all.
- The weekly `delimp` pg_dump, FRAN's backup and ~500 GB on the wire each
  Saturday, now runs monthly. That change is in the FRAN repo and the Hive
  crontab.

---

## [1.0.89] — 2026-09-04

### Fixed
- **CI lint had been red on `main` for three days.** `ruff check stan/` has
  failed since v1.0.52 on 2026-09-01, and `ci.yml` runs it on every push and
  PR, so every build in between was red. The cause was one character:
  `rows = ROWS = "ABCDEFGH"` in the sample queue export, where `ROWS` is never
  read (F841). Worth noting for anyone reading the ruff config comment — the
  deliberately narrow selection is doing its job: a broader run reports 145
  line-length and ~200 style findings that are noise here, and the one real
  defect sat inside the four families that were kept.

---

## [1.0.88] — 2026-09-04

### Fixed
- **A broken SPD tool now says so instead of returning `None`.**
  `validate_spd_from_metadata`'s TRFP branch ended in a bare
  `except Exception: return None`. TRFP's .NET runtime is missing from the
  SLURM environment, so every Thermo file answered `None` and 1,579
  `sample_health` rows looked as though they simply had no recoverable
  gradient. Nothing distinguished "this file has no gradient" from "the tool
  that reads gradients is broken."

  That cost most of 2026-09-04 and produced three successive wrong root causes,
  two of them artifacts of probe scripts placed in
  `/quobyte/proteomics-grp/brett`, where the checkout is itself named `stan`
  and shadows the package. None of it would have started if the handler had
  logged the `RuntimeError` it was already catching.

  It logs at WARNING, not DEBUG, and the level is the point: DEBUG is stripped
  from synced logs, so a debug line would have been as invisible on Hive as no
  line at all. Behaviour is unchanged — still returns `None`, still never
  raises into the ingest path. Only the silence is fixed.

  Found while scanning for this bug class: **67 handlers across the codebase
  turn an exception into a return value with no log**, 8 of them in
  `stan/metrics` where the result becomes a stored scientific value. The other
  7 are reported rather than changed.

---

## [1.0.87] — 2026-09-04

### Added
- **PG Farm is backed up to Flinders, daily.** PG Farm is the store of record
  for every run, every `sample_health` row and the whole community submission
  history; it is not known to keep its own backups, and STAN had none — that
  was the only copy. Daily rather than FRAN's weekly, because STAN's dump is
  42.7 MB in 15 s against FRAN's 228 GB in 5.5 h, so there is no reason to
  accept a week of data loss. 30 generations is ~1.3 GB against 70 TB free.

  Every correctness guard is carried over from `fran_db_backup.sbatch`:
  container-pinned `pg_dump`, `--bind` for `/nfs`, `APPTAINERENV_PGPASSWORD`
  rather than `--env` (argv is world-readable on nodes without hidepid),
  `.part`-then-rename, `pg_restore --list` verification, and retention that can
  never prune below one surviving dump. Two additions of our own: a **TABLE
  DATA check**, because `pg_restore --list` succeeding only proves the archive
  parses and a schema-only dump parses perfectly while restoring an empty
  database; and size reported from `stat` rather than `du -h`, which on this
  NFS export printed "512" for a 44,754,852-byte dump. The cron entry is
  staged, not installed.

### Fixed
- **Stopped conjuring an SPD when there is no gradient.**
  `gradient_min_to_spd` returned a hardcoded 30 for minutes <= 0. Stored in
  `runs.spd` that is indistinguishable from a genuine 30 SPD Evosep method. It
  answers `None` now.

  The *derived* values are deliberately kept, against an earlier recommendation
  to make the function refuse outside its three Evosep snap windows. Measuring
  the live table first showed that would have been the wrong change: 2,751 of
  4,524 rows (60.8%) of `runs.spd` are derived, and inverting the arithmetic
  shows they are right — 38 SPD from a 30 min Exploris gradient, 32 from a
  36 min Lumos one. Those instruments do not run Evosep. Returning `None` would
  have blanked 61% of the column and sent both Orbitraps back to being measured
  against an Evosep ladder they never run.

---

## [1.0.86] — 2026-09-04

### Fixed
- **The PG capacity query could not execute at all.** v1.0.85 shipped
  per-instrument utilisation capacities with a query that fails on PG:
  `function substr(timestamp with time zone, integer, integer) does not exist`.
  `runs.run_date` is `timestamptz`, `sample_health.run_date` is text, and
  `runs.hidden` is integer rather than boolean, so the UNION fails,
  `spd_usage_by_instrument_pg` catches it and returns `{}`, and
  `_instrument_capacities` reads that as "nothing resolved" and falls back to
  the global Evosep 100/60 pair — leaving the Exploris and Lumos showing the
  exact numbers the fix was meant to correct.

  SQLite stores every column as TEXT, so 744 local tests pass and nothing on a
  dev Mac touches this. **A try/except around a query converts a type error
  into a wrong answer, so a fallback path has to prove itself against PG.**
  Verified live: Exploris [38, 19], Lumos [32, 12], timsTOF [100, 60].

---

## [1.0.85] — 2026-09-04

### Fixed
- **Sample runs had no SPD, so the TIC overlay read 0.** Brett: *"there has
  been a few hundred samples run in the last 7 days on the timstof and it is
  reading 0."* Not a data problem — `sample_health` never had an `spd` column,
  so the API stubbed `spd: None` on every Sample and Blank row and the UI
  filters on string equality. Selecting any gradient dropped 100% of both
  facets. The same week held 138 samples and 27 blanks on that instrument,
  every one with a stored TIC trace.

  The column is now resolved per-file at ingest, inside `insert_sample_health`
  rather than at its two call sites, so the watcher and the Hive pipeline
  cannot drift apart. The chain deliberately stops one step short of the
  watcher's: raw metadata, then a filename token, and **not** the
  `instruments.yml` cohort default — a blanket default is tolerable for a QC
  injection and wrong for sample runs, where the facility switches gradients
  between users through the day. Backfill is `stan fix-sample-spds`.

  Rows that genuinely cannot resolve are no longer silently dropped: there is
  an explicit "SPD unknown" bucket and the panel says how many traces the
  filter is holding back. A silent zero is what made this look like an outage.

  Two more from the same report: sample health ignored the Samples tab's
  instrument selector, and utilisation was scored against a hardcoded Evosep
  100/60 pair for every instrument.

### Changed
- **The docs were rewritten around 100% Hive + PG Farm.** Brett: *"we have
  transitioned to be 100% hive and PG farm."* CLAUDE.md described a facility
  that no longer exists, and several of its claims were repeated back as fact —
  that instrument PCs run STAN, that the per-host Hive mirror is worth
  troubleshooting from, that the Hive checkout is an unpulled fork, that Hive
  has no psycopg2, that the dashboard is reached over a tunnel. Every one was
  wrong.

  The part worth the most: **three surfaces drift independently.** Measured
  that day, Hive was on 1.0.84, ucd.stan-proteomics.org on 1.0.82, and `main`
  on 1.0.85. "Is the fix live?" is three questions, and a GitHub push answers
  none of them by itself.

---

## [1.0.84] — 2026-09-04

### Fixed
- **The QC summary is coloured off IPS, not the gate.** The first real runs
  posted a GREEN circle on `FL030926_HeL50_90m_3.raw` — IPS 0, no precursors,
  no proteins. Not a formatting slip: the icon was keyed on
  `GateDecision.result`, and that is a constant.

  `evaluate_gates` loads a `thresholds.yml` that **no deployment has**. Nothing
  in the tree writes it, there is no template, and it is not gitignored — it
  was never created. With no thresholds the function returns PASS at
  `evaluator.py:96` before comparing a single metric. Every one of the 4,540
  rows in the runs table is `pass`, including 398 that identified nothing. See
  [`docs/qc_gating_and_slack_summary.md`](docs/qc_gating_and_slack_summary.md).

  The icon now reads `ips_score`, using the exact bands from `IpsBadge` in
  `dashboard/public/index.html` (>=80 green, >=60 yellow, else red). IPS is
  cohort-calibrated from the lab's own accumulated baselines and is what the
  front-page gauges display, so Slack and the gauges agree by construction
  rather than by coincidence. The gate decision survives only as a fallback for
  runs carrying no IPS.

  Also flags "no identifications" on an explicit zero — guarded on the key
  being present, not merely falsy, so monitor-pipeline runs that were never
  searched are not mislabelled dead.

---

## [1.0.83] — 2026-09-04

### Added
- **A one-line QC summary to Slack for every run.** Brett asked for *"a one
  line with the precursors and proteins id'd and anything that flagged like
  high peg or mass out of calibration"*. Posts what was identified plus
  anything that flagged.

  Placement is the whole point: the call sits **after** `_run_peg_and_drift` in
  `process_raw`, not beside `evaluate_gates`, because on the Hive path PEG is
  computed after `insert_run` — a call at gate-evaluation time would report
  every run as PEG-free. `_run_peg_and_drift` previously returned `None` on
  three of its four paths; it now returns a dict on every path, and the caller
  guards anyway.

  PEG is reported only from `peg_score >= 50` (moderate). `classify_peg_score`
  calls 20–50 "trace", which is the normal background of shared plasticware and
  would fire on nearly every run.

  Never raises and no-ops without a webhook: a QC run must not fail because
  Slack is unreachable. `STAN_SLACK_QC_SUMMARY=0` turns it off.

---

## [1.0.82] — 2026-09-04

### Fixed
- **The column boundary was drawn from the logged placeholder, not the
  detection.** Brett: *"shouldn't it be after the last red dot that was an
  overpressure?"* Yes. The chart drew `column.installed`, the logged
  maintenance event, and a logged date carries a placeholder time — 05:00
  against a real change at 11:50. Drawn 6.8 h early, the rule put the old
  column's last two runs on the new column's side of the line, including the
  452.6 bar cut-out, so the panel showed a fresh column apparently hitting the
  pump limit in its first hour. The lifetimes table below already used the
  detected boundary, so the two halves of the same page disagreed about when
  the column was fitted.

---

## [1.0.81] — 2026-09-04

### Changed
- **The wear tile says what the pressure actually is, not "baseline".** Brett:
  *"it's just confusing what a baseline of 281 bar really means."* It is —
  "baseline 281 bar" omits the two facts that give the number meaning, which
  method and at what flow. The tile now reads `187 bar per µL/min`, with
  `fresh 187 · 281 bar at 1.50 µL/min (100-samples-per-day)` beneath it and a
  hover explaining that resistance is comparable across methods and columns
  while raw pressure is not, and that the 520 bar cut-out trips on the raw
  pressure rather than on this. The flow is derived (pressure / resistance)
  rather than carried as a new field, so it cannot disagree with the two
  numbers beside it.

### Changed
- **The Evosep full-extract wall was raised from 2 h to 4 h.** Runtimes are
  creeping as the log mirror grows — 1:10, 1:20, 1:26, 1:41, 1:53, 1:45 against
  a 2:00:00 limit. When one crosses the wall SLURM kills it, no document is
  published, and the panel silently serves yesterday's numbers.

---

## [1.0.80] — 2026-09-04

### Changed
- **The wear tile leads with resistance, not pressure.** It answers "how worn
  is this column", and pressure cannot: the retired column read 124–418 bar
  across four methods in one week purely from their flows, so no single
  pressure describes it. Resistance divides flow out, and the lab knows its
  fresh value by heart — 186.1 / 185.5 / 186.9 on three separate columns — so
  the number arrives with its own reference.

  Kept deliberately: raw pressure in the note and on the over-pressure tile,
  because the 520 bar cut-out trips on pressure; the wording "bar per µL/min"
  rather than "at 1 µL/min", because it is a slope and not a forecast; and the
  method named in the note, because resistance is only comparable like-for-like.

---

## [1.0.79] — 2026-09-04

### Fixed
- **`config/` was never shipped, so the column catalogue did not exist.**
  `/api/columns` answered `{"columns": []}` because `resolve_config_path()`
  looks in `<package>/config/`, which on the App Service is
  `/home/site/wwwroot/config`, and the deploy package never contained it. The
  banner fell through from "PepSep Max C18 · assumed" to "not recorded". Only
  the YAML ships — the JSON files in `config/` are the file-fallback for the
  maintenance endpoints, and a shipped snapshot would serve months-old data as
  current.

### Changed
- **Wash flow and column ageing use the same log-age axis as backpressure**, via
  a shared `evAgeTicks()` so 30d sits the same distance along on all three. On a
  linear axis the column in use got a few pixels, and one 1101-day column
  squeezed every other line into the left tenth.
- **"Runs left on this column" is now a banner tile.** The projection already
  existed but rendered two panels down. Its percentage line said "at 7670% of
  fresh flow" — `pct_of_fresh` is already a percentage and the UI multiplied by
  100 again.

---

## [1.0.77] — 2026-09-03

### Fixed
- **Wash-flow tiles were empty.** Brett: *"for the column wash flow the ul min
  are still empty."* The extractor suffixes every flow figure with its unit —
  `median_ul_min`, `p5_ul_min`, `p95_ul_min` — and this one call site dropped
  it. `evNum(undefined)` returns an em-dash, so each tile showed "— µL/min"
  under a live count ("median of 830 washes"), which reads as missing data
  rather than a bug.

  `render_check.js` now renders `EvWashFlow`, `EvColumnLifetimes` and
  `EvColumnAging` too. The first version of that assertion **passed a broken
  build** — a bare `out.includes("2.284")` matched the number in a hover title
  while the tile said "—" — so it now scopes the search to the tile and fails
  on an em-dash there.

---

## [1.0.76] — 2026-09-03

### Fixed
- **The backpressure chart drew 90 days while labelling it 2023.** Brett:
  *"90-days, 1 year and all look almost identical."* `methods[].series` is
  windowed to the last 90 days at the source, but the chart labelled its x-axis
  with the method's all-time extent — so every window claimed to start
  2023-07-13 while plotting from 2026-06-04, and the range filter appeared
  broken when it was never at fault.

  Beyond the per-run window the chart now draws `methods[].steps`, which is not
  windowed: the detected baseline level and every time it moved, back to 2023.
  "All" spans 2023-07-14 → 2026-09-02 for a few kilobytes instead of shipping
  13 MB.

  `scripts/render_check.js` answers "why didn't any of the tests catch this?".
  `check_jsx.js` proves the file is valid JavaScript, which is why it passed
  v1.0.69 and v1.0.71 — both blank Maintenance tabs. The new check transpiles
  the page, evaluates it with browser stubs and server-renders the charts
  against a real document for all four windows.

### Security
- **A test fixture imitated a real bot token's layout.** GitHub push protection
  blocked the v1.0.73–76 push over `tests/test_slack_threading.py`. The value
  was synthetic — all-zero and all-one digit groups — but copied a real token's
  digits-digits-alnum shape, which is what the detector matches. **No credential
  was ever committed.**

---

## [1.0.75] — 2026-09-03

### Changed
- **Hovering a flagged run now names it.** The run comes first in the tooltip,
  since "which run was that?" is the question a dot prompts and everything else
  is context for it, followed by severity, plateau, percent over baseline and
  peak.

- **Intervention rules no longer look like the age ruler.** Sustained baseline
  drops — a wash or a new column — are now solid teal with a tick at the top,
  because they mean something *happened to the instrument*. The age ruler
  behind them stays faint and dashed because it is only a scale. Adding the
  age ticks in v1.0.71 made the two indistinguishable, which is a regression I
  introduced and did not notice.

### Fixed
- **The redaction was over-broad and stripped `run`.** That field holds the
  Evosep procedure directory name (`100-samples-per-day_2026-06-05_11-47-40`) —
  a method and a timestamp, with no sample in it — and the chart tooltips need
  it. `run_name`, which holds the `.d` acquisition and carries names like
  `COH-21`, is a different field and stays redacted. The audit that found the
  original leak never flagged `run`; I added it to the list from caution rather
  than evidence.

---

## [1.0.74] — 2026-09-03

### Fixed
- **The Maintenance tab was still blank — I had deleted the Y-axis scale.**
  The v1.0.71 log-axis change replaced everything between `const X` and
  `const path`, and `const Y` sat between them. A `ReferenceError` inside the
  path map took the whole tab down.

  Two blank-tab bugs in two releases, from the same root cause: **the JSX
  parser I added that morning proves the file is valid JavaScript and nothing
  more.** It cannot see a hook called after an early return, and it cannot see
  a deleted identifier. Both bugs left the file perfectly parseable. The real
  tool is eslint with `react-hooks/rules-of-hooks` and `no-undef`, which
  catches both classes; a hand-rolled scope checker was tried and produced 15
  false positives on existing code, which is worse than nothing.

---

## [1.0.73] — 2026-09-03

### Fixed
- **The Maintenance tab was blank.** A `useFetch` added to
  `EvosepColumnPanel` in v1.0.69 sat *below* the component's early return, so
  React saw a different number of hooks depending on whether the document had
  loaded. The whole tab rendered as a React error. My mistake, and the second
  time in two edits — the `useState` above it was placed correctly for exactly
  this reason.

  Neither the 800-test Python suite nor the JSX parser could catch it: the
  suite never renders the dashboard, and hook ordering is a *runtime* rule, not
  a syntax one. The file parses perfectly. A comment now sits above the hook
  block saying every hook must stay above the early return, and why.

### Security
- **`/api/maintenance/evosep` was serving customer sample identifiers to
  anonymous callers.** `PROT_0793`, 45 full acquisition names such as
  `20260828_100spd_COH-48_S5-H6_1_24180.d`, and 100 plate wells — attached to
  `sample_impact`, i.e. to an assertion that those samples fouled a column.

  `readonly.py` already gates `/api/ht` for precisely this reason: *"keyed by a
  customer's submission number and carries their sample names … a different
  kind of information from 'this instrument identified 30,000 precursors on a
  HeLa standard'."* The column-health document grew the same content later and
  landed on an ungated route.

  Identifying fields (`run_name`, `file`, `well`, `submission`, `sample`,
  `vial`) are now stripped for callers without a signed-in principal, along
  with `by_submission` — which exists solely to attribute fouling to a named
  customer — and free-text `notes`. Both the PG and file-cache paths are
  covered, so a local install is not the hole the hosted one just closed.
  Everything quantitative is kept: the pressures, lifetimes and wear curves are
  the point of the panel and are not sensitive.

  Redacted per-field rather than gating the document whole, because
  `readonly.py` warns that per-field gating fails silently —
  `test_evosep_public_payload_carries_no_identifiers` therefore re-runs the
  same pattern audit that found the leak, so a new field carrying an identifier
  fails loudly.

---

## [1.0.72] — 2026-09-03

### Added
- **`instrument/` — the instrument-side tooling is now in version control.**
  `extract_evosep.py` (~156 KB, 97 tests), the Bruker Compass extract and its
  SQL, both crons, and the Windows-side collectors had been running production
  jobs on Hive from a scratch directory and a copy on the Quobyte share, with
  no history, no review and no way to revert. Generated artefacts are excluded
  — the JSON documents, HTML previews and a 291 KB schema dump are regenerated
  nightly and do not belong in git.

  The README records the two traps that cost real time: the **deployed copy is
  on the share, not a checkout**, so a change made only in git does not run;
  and **the extract does not publish**, so a correct file on disk while PG
  serves yesterday's document is indistinguishable from a fix that failed.

### Note
- This closes a gap that had been widening for two days. Everything in that
  directory was written, deployed and depended on before any of it was
  recorded anywhere durable.

---

## [1.0.71] — 2026-09-03

### Changed
- **The backpressure time axis is now logarithmic in age** rather than split in
  half. Brett's suggestion, and better than the piecewise version it replaces:
  a split axis has a point where slope jumps, and a jump on a pressure chart
  reads as an event. A log axis compresses smoothly, so nothing looks like it
  happened at the seam.

  It also lands where the split was aiming, without the seam. Over a three-year
  record: **last 24 h 10%, last 7 days 30%, last 30 days 49%, last 90 days 64%,
  last year 84%** of the panel width.

  Age ticks (`now · 7d · 30d · 90d · 6mo · 1y · 2y · 3y`) run along the bottom
  with the 30-day mark emphasised. Their uneven spacing is the point — it makes
  the compression visible rather than implicit. Slope is still magnified toward
  the right, which is unavoidable if recent time is enlarged; the per-method
  trend in each header is computed from the data, never measured off the axis.

---

## [1.0.70] — 2026-09-03

### Changed
- **The backpressure charts use a split time axis.** The right half is the last
  30 days; everything older is compressed into the left half, with the break
  drawn and labelled. Three years on a linear axis makes a month a few pixels
  wide, and the month is what an operator is actually looking at.

  The cost is stated rather than hidden: **slope is not comparable across the
  break** — a line rising 1 bar/day looks far steeper on the compressed side.
  That is why the divider is solid and labelled on both sides, and why the
  caption says so. The per-method trend figure in each header is computed from
  the data rather than read off the axis, so it stays correct either way.

  The split is skipped when the visible window is under 45 days or when no data
  predates the cut, degrading to an ordinary linear axis rather than drawing a
  meaningless divider.

---

## [1.0.69] — 2026-09-03

### Added
- **`default_column_id` in the column catalogue.** This lab has run the same
  column type for years, so "Column not recorded" was technically true and
  practically useless — it told an operator nothing they did not know and
  implied the figures were unattributable when in fact everyone knew what was
  fitted. The panel now falls back to the lab's standard column and labels the
  attribution **"assumed"**, keeping the amber accent so it still reads as
  something to confirm rather than a record.

  The distinction between a *record* and a *default* is the point, and the
  banner never blurs it: a recorded column shows its LOT and a blue accent, an
  assumed one says so in the same breath as the name.

  Independent support that it really has been one column type: three separate
  columns measured **186.1, 185.5 and 186.9 bar/(µL/min)** when fresh — within
  0.7%. A change of length, bore or particle size would move that materially,
  so the agreement is evidence of continuity rather than coincidence, and it is
  what makes the cross-column comparisons on this panel sound.

---

## [1.0.68] — 2026-09-03

### Changed
- **The column these figures describe is now a banner, not a caption.** Every
  absolute number on the Evosep panel — baseline, expected pressure, headroom
  to the 520 bar limit, the 77% replacement line — is a property of *one*
  column type. Read against a different column they are simply wrong, and a
  small line of grey text is too quiet to prevent that. It now sits above the
  tiles with the column name, model and LOT.

  When no column is recorded on the current change the banner turns amber and
  says so, rather than staying silent. Silence reads as "these apply to any
  column", which is the failure this exists to prevent.

---

## [1.0.67] — 2026-09-03

### Changed
- **The backpressure charts default to the current column's life**, with
  controls for 90 days, 1 year and all history. With three years on one axis a
  33-day column is a few pixels wide, which made the chart unreadable for the
  question people actually ask it.

  Deliberately a **window, not a compressed axis**. Squeezing older time to
  enlarge recent time changes every visible slope, and slope is what this chart
  is read for — the label "trend −3.5 bar/day" would stop matching what the
  line does. A window keeps one minute the same width everywhere.

- **"Cut-out" is now said in plain words.** It is Evosep's term for the pump's
  520 bar safety limit shutting the run off, and nothing on the panel explained
  that. The tile reads "Runs stopped by over-pressure … hit the 520 bar pump
  limit and were cut off".

- **The two cut-out counts now say which population each covers.** The tile
  counted every run on record while the "Anatomy of a clog" button counted only
  runs with a usable reference curve — 32 against 6, with nothing saying why
  they differed.

### Added
- **The panel names the column its absolute numbers belong to.** Baseline,
  expected pressure and headroom to the 520 bar limit are properties of one
  column type; a different column has a different baseline, so an unlabelled
  panel invites reading them as universal. When no column is recorded on the
  current change it says so in warning colour rather than staying silent —
  silence reads as "these apply to anything".

---

## [1.0.66] — 2026-09-02

### Changed
- **The Maintenance tab is a snapshot first.** The Evosep panel had grown to
  nine stacked sections in a day, so an operator had to scroll past several
  tall charts to learn the instrument's current state. What stays visible is
  what answers "how is it right now": the column tiles, column lifetimes,
  runs remaining, and the recent flagged runs. Everything diagnostic —
  per-method pressure traces, the wash-flow trend, the ageing curves, the
  wear counters, the validation provenance — now sits behind a collapsed
  section.

  **Collapsing hides depth, never the existence of a problem.** Every section
  header states what is inside and how much of it (`3 methods`, `142 washes`),
  so a closed section is never mistaken for an absent one. "Anatomy of a clog"
  in particular is now a button carrying its own count — it draws one tall
  chart *per* cut-out run, so on a bad week it pushed everything below it off
  the screen, and it is a forensic view consulted after an incident rather
  than something to monitor.

---

## [1.0.65] — 2026-09-02

### Added
- **Column ageing chart** — every column overlaid on a common *days since
  fitted* axis, so the current one can be compared with its predecessors at
  the same age rather than on a calendar. The y-axis is wash flow as a
  fraction of each column's **own** value when new, which makes the comparison
  survive a change of column type: absolute flow differs between columns, the
  fraction does not. A line falling faster than the ones beneath it is a
  column fouling faster than the last one did.

  The 77% line is marked, because that is where the previous column was
  actually replaced (2.267 → 1.738 µL/min) — so the chart shows not just the
  trajectory but how far it is from the point at which the last column came
  out.

---

## [1.0.64] — 2026-09-02

### Changed
- **The clog threshold is now measured rather than borrowed.** Against the
  live document the two populations separate cleanly with **nothing between
  8.7% and 24.2%**: healthy runs sit at 0.0–8.7 (median 0.6), flagged runs at
  24.2–61.9 (median 30.2). 20% falls in that empty band, so the number did not
  change — but the reasoning behind it was wrong even though the value was
  right. It had been justified as having "margin both ways"; in fact the
  healthy side cannot produce a false positive at all, because the rule only
  reclassifies runs the extractor has *already flagged*. An unflagged run is
  never tested, so the threshold's only job is to catch the weakest real flag,
  and 24.2 is the weakest observed.

- **A lower bound is deliberately NOT treated the same way here as it is for
  wear**, and the asymmetry is the point. For wear a lower bound *understates*
  and must be excluded, or a worn column reads healthy. For "percent over
  expected" a lower bound means "at least this far over" — so a lower bound
  crossing the threshold is a *sound* detection, because the truth is worse,
  not better. Applying the wear guard here out of symmetry would have been the
  intuitive move and would have discarded real detections; a test asserts a
  lower-bound flag still counts.

### Note
- With the absolute expectation deployed, the case for a column-specific
  threshold over a flat pump-limit one is now demonstrated rather than
  argued. Three runs the trailing baseline had demoted are promoted back to
  critical, including **2026-09-02 10:33 — peak 500.2 bar, below the 520 limit
  so no ceiling rule can ever reach it, and only +14% against a baseline that
  had drifted up with the clog, but +42.7% against the column's own
  expectation.** Paired with 10:47 that makes two consecutive criticals, so the
  clog alert now fires where previously only the over-pressure rule caught a
  single run.

---

## [1.0.63] — 2026-09-02

### Added
- **"Runs left on this column"**, estimated from the wash-flow decline. Washes
  are pressure-controlled, so flow *is* resistance and needs no baseline or
  reference — which makes it the cleanest signal available for extrapolating.

  Validated retrospectively on the retired column (982 injections): usable
  from roughly half-life onward, bracketing the truth in 4 of 5 open-gate
  cases, and **consistently under-predicting** — it warns early, which is the
  correct direction for a warning to err.

  **The gate matters more than the estimate.** Extrapolating a column that has
  not yet declined produces nonsense: at 266 injections the column read 97.4%
  of fresh and a linear fit predicted **31,744** runs remaining. So no estimate
  is emitted until the flow has fallen at least 8% from fresh and at least 12
  qualifying washes exist. That kills the degenerate regime by construction
  rather than with a tuned constant. When the gate is shut it says *which*
  reason — "not enough washes" and "not enough decline yet" are different
  statements, and neither means the column is fine.

  Always a range, never a point, floored at ±15%. The fit's standard error
  alone would collapse to zero on a tidy run of washes and read as precision
  the method does not have — and it only measures uncertainty in the *line*,
  not in the assumption that the decline stays linear, which is what actually
  does the work.

  The replacement trigger is **~77% of that column's own fresh wash flow**,
  derived from the retired column (2.267 → 1.738). Being relative, it carries
  no geometry and transfers to any column type. It is also, honestly, derived
  from the same column it was tested on — the current column is the first
  genuine prospective test, and `limits` says so.

---

## [1.0.62] — 2026-09-02

### Fixed
- **SPD resolution silently dropped every method name spelled with a
  separator.** `_EVOSEP_METHOD_PATTERNS` allowed whitespace between the number
  and `spd` but not `-` or `_`, so `01132026_HE50_`**`60-spd-dia`**`_...`
  returned `None` while `..._100spd_...` resolved. Measured over 2,673 timsTOF
  names, widening the separator class took resolution from **68.4% to 78.8%**
  — 287 runs recovered (266× 60 SPD, 20× 100, 1× 30).

  This is the second bug of exactly this shape found on the same day: the HeLa
  QC pattern required a digit immediately after `hel`, so `Hel-50` was dropped
  while `Hel50` matched, and half the standards went unsearched. The lesson is
  in a comment at the pattern: *when a pattern must match names typed by hand,
  be permissive about separators and strict about boundaries.* The boundary
  guards are what make the permissiveness safe — `0604202560Spd` must keep
  returning `None`, and there is a test saying so in its docstring.

  Reach is wider than the panel that prompted it: four call sites inside
  `scoring.py`, and `validate_spd_from_metadata` is consumed by
  `stan/baseline.py`, `stan/pipeline/hive_process.py`, `stan/cli.py` (×2),
  `stan/watcher/daemon.py` and `stan/community/scripts/run_one_v1.py` — so it
  reaches the watcher, the Hive search pipeline and the community submit path.
  The change is one-directional: previously-`None` names now resolve, and
  nothing that already resolved resolves differently.

  *(Recorded after the fact — this shipped in 1.0.62 alongside the panel work
  without its own changelog entry.)*

### Added
- **Column lifetimes on the Evosep panel** — injections delivered by the
  current and previous column, with the full table. The first real figure:
  **982 injections over 33.8 days** for the column retired on 2026-09-02.

  Boundaries are found in the **pressure record**, not the maintenance log:
  the log says *which* column, the pressure says *when*. Where they disagree
  the panel shows the gap rather than reconciling it silently — on
  2026-09-02 the logged event sat **6.8 h before** the real swap (a
  placeholder noon), which put the old column's last two runs on the new
  column's account and produced a false "the new column has not fixed the
  pressure" conclusion. Every boundary carries its provenance
  (`logged+detected`, `detected-confirmed`, `detected`, `logged`,
  `start-of-record`), a column spanning a gap in the record is marked as a
  lower bound, and the newest column is shown as provisional rather than
  dropped.

  Detecting the boundary needed three tests, not two. A sustained resistance
  drop finds candidates, but clearing a blockage also produces one — and it
  also lifts wash flow, so wash flow *confirmed* a false positive rather than
  rejecting it. What separates them is where the drop **lands**: clearing a
  blockage returns resistance to the level the column already held, while a
  new column goes materially below anything the old one sustained. Measured
  against each column's own settled baseline, that rejects the 08-19 capillary
  swap and the 08-21 and 08-29 recoveries while keeping both real changes.

  Both fresh columns measured **187.5 and 187.8 bar/(µL/min)** — the first
  reproducible "this is what new looks like" figure this system has produced.
  The retired column ended at 239.9, +28% over its life.

---

## [1.0.61] — 2026-09-02

### Added
- **`emitter_change` event type, with the emitter's bore recorded.** A
  CaptiveSpray emitter comes in 10 µm and 20 µm, and bore is what drives
  backpressure — so without recording it, swapping emitter size is invisible
  to the pressure analysis and reads as a column problem or a clog. The picker
  defaults to whatever `config/columns.yml` marks as the lab's standard (20 µm
  here, in use for years), so the common case is one click. The new
  `part_spec` column is deliberately generic rather than `emitter_um`:
  emitters, capillaries and columns all have a bore, and one column per part
  type multiplies for no gain.

  This is not hypothetical. On 2026-09-02 a column was replaced for
  over-pressure and the restriction did not clear until the post-change
  washes, leaving the emitter, capillary and fittings as live suspects with no
  recorded history to check against.

- **Wash-flow trend on the Evosep panel.** System-and-column washes are
  *pressure*-controlled at a setpoint, so pressure is pinned and **flow is the
  resistance measurement**. That makes it the one column-health signal needing
  no trailing baseline, no flow normalisation and no reference table — every
  point is measured under an identical condition, so a falling line is a
  closing column and nothing else. It renders only when the extractor
  publishes `wash_flow`; older documents simply omit it.

  Measured on the real data it reads clearly: 08-31 11:04 2.137 µL/min
  (recovered after washing) → 15:29 1.996 → 09-02 09:22 1.894 → 10:17 1.738
  (four washes in and still worsening) → column swapped → 11:24 **2.256**.
  Consecutive washes making it *worse* is the signature of a blocked column
  rather than a dirty one.

---

## [1.0.60] — 2026-09-02

### Fixed
- **A sustained clog got quieter the longer it lasted.** Severity was scored
  against a *trailing* baseline, and that baseline chases the clog. Across one
  real episode the same restriction scored +29.8% (critical) and then +13.1%
  (elevated) while the plateau barely moved — 417.8 to 408.3 bar — because the
  baseline had climbed 321.8 to 361.1 and absorbed 12% of it. The clog rule
  needs two consecutive criticals, so an episode could go quiet by
  construction, and a slow creep would never fire at all.

  The clog rule now also considers `pct_over_expected`, measured against the
  column's own flow-normalised healthy floor, which cannot drift. Deliberately
  scoped: it feeds the *existing* rule and can only reclassify a run the
  extractor already flagged, so the risk is one-directional — it can stop a
  real clog going silent, and cannot invent one on healthy runs. A missing
  value means *no opinion*, never zero: defaulting absent-to-zero would
  quietly reintroduce the cross-column comparison that was deliberately
  refused (borrowing the previous column's 321 bar floor for a column running
  399–453 bar would report +24% and +41% on a bed fitted hours earlier).

  The 20% threshold is **uncalibrated** and says so in the source: healthy runs
  sit at 0–4% and observed clogs at 27–30%, so it has margin both ways, but it
  wants one pass over a week of real documents.

### Known gap
- **Slow creep is still not caught.** Detecting gradual drift means scanning
  every run rather than only the flagged ones, and that needs calibration data
  we do not yet have. Named here rather than papered over with a threshold
  nobody can defend.

---

## [1.0.59] — 2026-09-02

### Added
- **Clog alerts now name what was in the column when the pressure stepped.**
  "What was running?" is the first operational question and the extractor
  already answers it, so the sample is carried into the existing clog message
  rather than sent as a second notification — every step found so far
  coincides with a clog that alert already reports, and two messages for one
  incident is how alerting becomes noise.

  Because this names someone's sample, three deliberate constraints: the
  correlation caveat is a literal line in the message rather than something
  paraphrased away, low-confidence joins are dropped rather than hedged (a
  hedged name still names someone), and `is_control` is surfaced when known,
  because a blank fouling the column is a different conversation from a
  customer's sample doing it. The enrichment is never load-bearing — an older
  document without the key produces the same alert as before.

  `by_submission` is deliberately **not** wired to Slack. It is empty, there is
  no repeat offender in the data, and a push notification naming a submitter
  off one medium-confidence correlation is not withdrawable. If it ships it
  belongs in the panel, where its limits can be read alongside it.

---

## [1.0.58] — 2026-09-02

### Fixed
- **A freshly fitted column could be called worn.** The column-wear gate
  required a trustworthy install date and a baseline that actually reaches the
  install. Both are satisfied by a column installed this morning — the 30-minute
  document legitimately covers its whole (very short) life — so drift measured
  from a first-hour baseline, while the bed is still settling, would fire
  "column worn" on a column fitted hours earlier. Wear now also requires
  3 days and 100 injections. Wear takes weeks, so the wait costs nothing, and
  the alternative is a confident false positive on the day someone does the
  right thing. All three conditions fail closed; an absent field is falsy, and
  a test asserts alerting resumes once they hold so the gate cannot quietly
  become permanent.

---

## [1.0.57] — 2026-09-02

### Fixed
- **The PG→SQLite mirror never ended its transaction, pinning locks for the
  life of the dashboard process.** `pull_from_pg` took the module-level cached
  connection and ran every statement bare; its `finally` closed only the local
  SQLite handle. psycopg2's connection context manager is the only thing that
  ends a transaction on a cached connection, so the read transaction opened by
  the first SELECT stayed open and *grew with every* `STAN_PG_REFRESH_SECONDS`
  *tick*. Observed live: transaction age crossing 350 s while idle time reset
  to 24 s — each tick appending to one never-ending transaction.

  This is not cosmetic. A schema migration on 2026-09-02 could not run for 25
  minutes because this transaction held `AccessShareLock` on
  `maintenance_events` (taken by `_pull_detail_tables`, several statements
  before the feature-cloud read that showed as the session's "last query"). A
  *queued* `AccessExclusiveLock` blocks every new reader behind it, so the
  blocked `ALTER` took the maintenance calendar offline for ~3 minutes. A long
  read transaction also pins `VACUUM`'s cleanup horizon, so this was quietly
  bloating the database the whole time.

  Four standalone scripts had the same bare-`_connect()` shape;
  `feature_cloud_4dff.py` was the worst, holding its opening SELECT open for
  the entire 45-minute 4DFF run.

### Added
- **Slack alerting for instrument errors and over-pressure.** Flagged runs are
  grouped into *episodes* — consecutive flags on one method less than 2 h
  apart — so a clog spanning 40 runs is one message, not 40. Re-sends only on
  a real escalation (severity, or a 10-bar band change) or a 12 h cool-off,
  and only while the condition is still live. Replayed against the real
  2026-08-14→09-01 window it fires on the 08-31 23:18 clog within half an hour
  of onset, and produces roughly one alert every other day rather than 27.
  Bruker's lookback is 72 h, not 24: the Compass document is rebuilt nightly
  at 20:00 from an 18:00 backup, so a 14:38 failure is not visible for ~29 h
  and a 24 h window would have silently dropped exactly the errors this was
  built to report.
- **`stan doctor` now reports PG Farm idle transactions** — pid, transaction
  age, idle time, last query, and the `pg_terminate_backend` line. The leak
  above was invisible until a migration happened to collide with it.
- **LC column catalogue and picker.** `config/columns.yml` (hot-reloaded)
  populates a dropdown on a `column_change` entry, with a LOT/serial field and
  an "Other" free-text escape. Column vendor/model were previously free text
  typed differently every time, and reachable only from the Trends form — not
  the Maintenance tab where entries are actually made — which made per-column
  history impossible to group.

### Note
- `migrations/2026-09-02_idle_in_transaction_timeout.sql` is **not applied**.
  `idle_in_transaction_session_timeout` is USERSET and neither role is
  superuser or CREATEROLE, so the owner cannot set it on another role — the
  service account must apply it to itself. `rolconfig` is NULL on both roles
  today, i.e. currently unlimited. This matters more than defence in depth:
  connections arrive through PG Farm's proxy (`client_addr = 10.100.6.6`), so
  a backend outlives its client process — which is why the leaking session
  survived a web-app restart. A database-side timeout is the only thing that
  can clear a leak whose client is already gone.

---

## [1.0.56] — 2026-09-02

### Added
- **"First run on the new column" on a `column_change` entry.** The Evosep
  panel infers when a column went in by finding a step in the plateau
  pressure. That inference is not trustworthy: three extracts of the same
  instrument on the same day, differing only in how much history each
  covered, put the install at 2026-08-19, 2026-09-01 and (correctly)
  2026-07-31. The 08-19 answer was the day a new glass *capillary* went in.
  Everything downstream was confidently wrong — the panel showed "13.2 days"
  for a column fitted ~32 days earlier, undercounted its injections, and
  measured `baseline_change_pct` from a false origin. An operator naming the
  first run acquired on the new column gives the analysis an anchor that
  cannot drift with the extraction window. Free text on purpose: a bare
  injection counter ("23229") and a full run name are both things an operator
  will type, and both resolve against `runs`.

### Fixed
- **`json` was never imported at module scope in `stan/db_pg.py`**, though
  four functions import it locally. `upsert_bruker_maintenance_pg` used a
  bare `json.dumps` and would have raised `NameError` on first use. It has no
  callers today (the Hive publisher does its own import), so nothing was
  broken — this was a trap set for whoever wired it up next.
- **`scripts/apply_pg_migration.py` now sets `lock_timeout` and aborts rather
  than queueing.** A migration WAITING for `AccessExclusiveLock` blocks every
  new reader that arrives behind it, so a blocked `ALTER` does not merely
  stall, it takes the table offline for the whole application. A timed-out run
  of this script left a backend queued server-side and stalled the dashboard's
  maintenance calendar for ~3 minutes. The docstring also no longer recommends
  `$(pgfarm auth token)`: the CLI prints "Registry created" on its first line,
  so that form captures two lines and the server rejects the result as an
  invalid token — indistinguishable from a genuinely expired one.

### Note
- `migrations/2026-08-28_maintenance_downtime.sql` had **never been applied to
  PG Farm**. `maintenance_events` there was missing `created_by`, `created_at`,
  `end_date` and `share_community`, so every hosted write silently dropped
  them — downtime spans had no recorded end and no attribution. The
  probe-based degradation in `log_event` worked exactly as designed, which is
  precisely why it went unnoticed for eight versions. Applied 2026-09-02
  alongside the `first_run` migration. Existing rows are not retro-filled.

---

## [1.0.55] — 2026-09-02

### Fixed
- **Saving a maintenance log on the hosted dashboard 403'd with "not a STAN
  dashboard origin", even signed in.** The CSRF origin gate allowed only
  `localhost:8421`, `127.0.0.1:8421` and whatever `STAN_DASHBOARD_EXTRA_ORIGINS`
  listed — and that variable was never set on the Azure app, so every write
  from `https://ucd.stan-proteomics.org` was rejected before auth was even
  consulted. The gate now also accepts an Origin matching the origin the app
  is *actually being served on*, so the dashboard works at whatever hostname
  it is deployed to instead of needing an allowlist entry hand-added per
  domain.

  This is not a weakening. The browser writes `Host` itself from the URL being
  fetched and forbids script from overriding it, so a page at
  `https://evil.example` fetching this app still sends `Origin:
  https://evil.example` alongside `Host: ucd.stan-proteomics.org` — they
  disagree and the request is rejected exactly as before. Only a document
  served from our own origin can make them agree. `X-Forwarded-Proto` is
  honoured because Azure terminates TLS at the front end (the container sees
  `http` while the browser sends an `https` Origin); `X-Forwarded-Host` is
  deliberately **not**, since unlike `Host` any non-browser client can set it
  and thereby declare its own origin to be ours. 8 tests, verified as genuine
  regressions by reverting the fix: the two same-origin cases fail without it
  while all six security cases pass both before and after.

### Added
- **`column_clog` and `capillary_change` maintenance event types.** A clog is a
  fault, not planned work, and a glass capillary swap is not a column swap —
  previously both had to be logged as "other", which is why an inferred column
  install date of 2026-08-19 was in fact the day a new *capillary* went in
  (the real column change was 2026-07-31). `column_clog` renders amber rather
  than red: red stays reserved for `downtime`, because a clog often costs a run
  without taking the instrument out of service and conflating the two would
  corrupt the availability/MTBF maths the community leaderboard computes from
  downtime spans.

### Changed
- Evosep column-health panel now sits **above** the Bruker acquisition panel on
  the Maintenance tab — the column is what actually fails week to week.
- Column and capillary changes moved to the top of both event-type pickers,
  ahead of the rarer entries.

---

## [1.0.54] — 2026-09-02

### Fixed
- **`dispatch_attempts` moved to PG Farm, ending the recurring SQLite
  corruption.** This was the last table with live data and no PG path — the
  code said so: *"Lives in SQLite in both backends because dispatch_attempts
  was never migrated to PG."* It is also exactly where the corruption kept
  landing: on 2026-09-01 the database was found malformed at 10:20 (every
  `stan-mon` job died at `init_db()`; **7,357 jobs failed in one day** before
  anyone noticed, because the cron kept submitting into a DB it could not
  open), and corrupt again 8 hours after the repair, both times on this
  table's indexes. The cause is the write pattern — the dispatcher UPSERTs
  50–60 rows every 5 minutes while SLURM jobs write their own outcomes
  concurrently, against one SQLite file on Quobyte, whose locking semantics
  SQLite's b-tree maintenance depends on and does not get. Writes and the
  retry-cap query now go to PG Farm when `STAN_DB_BACKEND=pg`, falling back to
  SQLite otherwise and if PG is unreachable, so a local install is unchanged.
  848 existing rows were migrated with `attempt_count` preserved so retry caps
  carry over.

---

## [1.0.53] — 2026-09-01

### Added
- **Evosep One column-health / clog early-warning panel on the Maintenance
  tab.** A new `/api/maintenance/evosep` endpoint plus an `EvosepColumnPanel`
  React component turn the Evosep's own per-run pressure logs into column
  health: backpressure per run against a trailing baseline, per-method
  distributions, detected interventions, instrument wear counters, and a
  triage list of flagged runs. Data comes from a Hive-side extractor that
  reads the mirrored logs read-only and publishes to PG Farm (falling back to
  the JSON cache in the config dir, as the Bruker panel does). The panel hides
  itself when no extract exists yet.
- The point of the feature is that Compass records an LC failure only as a
  post-mortem error string, while the Evosep writes a full pressure
  time-series. Against 568 runs (2026-08-14 → 09-01) the pressure trace
  independently found **every** LC-clog failure Compass logged (3/3) and every
  Evotip failure (3/3), with no false negatives — and it found them
  **8.5–20.2 minutes before** each run actually hit the 520 bar pump cut-out.
- Two independent channels, because they are different faults: `Pump-HP`
  backpressure is the analytical column (300–520 bar at ~1.7 µL/min), while a
  spike on low-pressure pumps A/B at >60 bar is an Evotip that is missing or
  not seated. Both of the "No Evotip was present" failures show as 0.9 min
  aborts at 65–68 bar on that second channel.
- **Honest negative result, stated in the panel:** run-to-run baseline does
  *not* forecast these clogs days ahead. The five runs before the 2026-08-28
  02:07 clog sat at 333.9 bar with a run-to-run sd of 0.70 bar — dead flat.
  These blockages are sudden, single-run events; the warning is *within* the
  run, not across runs. What the baseline does track well is column ageing and
  interventions.
- The panel also surfaces what the error log structurally cannot: runs that
  ran 20–37 % over baseline and reached 519 bar but *completed*, so Compass
  never recorded them. A 14-run episode on 2026-08-31/09-01 is the worked
  example.

### Changed
- `MANIFEST.in` now ships `config/*.json`, so the bundled Bruker and Evosep
  documents survive an sdist build.

---

## [1.0.52] — 2026-09-01

### Added
- **Export sample queue** and a **re-run plate map** in the HT tab's "Needs
  re-run" section. The new `/api/ht/rerun-queue` endpoint streams a HyStar
  SampleTable `.xlsx` of the flagged wells — the format the instrument loads
  directly to re-inject — filled column-major onto a fresh plate, matching the
  Core's exported-queue format. Beside it, a compact SVG plate map lights the
  flagged wells so their layout (clustered = plate/prep, scattered = sample) is
  visible at a glance. Adds `openpyxl` to the hosted requirements.

---

## [1.0.51] — 2026-09-01

### Added
- **Bruker acquisition-health panel on the Maintenance tab.** A new
  `/api/maintenance/bruker` endpoint plus a `BrukerAcquisitionPanel` React
  component surface maintenance signals extracted from the timsTOF's Compass
  Server database: acquisition throughput over time, duty cycle, a 96-well plate
  map, the failure taxonomy, and method usage. The data comes from a Hive-side
  extractor that reads Bruker's own nightly BACKUP (never the live DB, no
  password); the endpoint reads it from PG Farm when present, else the JSON
  cache in the config dir. Read-only throughout. The panel hides itself when no
  data has been produced yet.
- Notably, the failure taxonomy identified that submission 0793's two empty
  wells (COH-46, COH-48) failed with "Evosep One: No Evotip was present" — a
  consumables miss, not an instrument fault — and that this is the single most
  common failure mode on the instrument.

---

## [1.0.50] — 2026-09-01

### Fixed
- **The "Colour samples by" dropdown never did anything.** The stats loop in
  `analyse_submission` used `metric` as its loop variable, shadowing the
  function parameter of the same name, so `plate_map()` always received
  whichever key came last out of the stats dict — `n_ms2_frames`. Confirmed
  against the live API: requesting `ms1_total_tic` returned
  `plate.metric = n_ms2_frames`.
- **The dropdown's option values could not resolve.** `stats` keys are
  plate-scoped (`S5:n_ms2_frames`) because outliers are scored per plate, but a
  well is coloured with a bare `r.get(metric)`. The prefixed key asked for a
  column no run carries, and left `<select>` with no option matching the metric
  in use — so it displayed the first option regardless, which is why the control
  read "MS1 max intensity" while the legend said `n_ms2_frames`.
- **Half the HeLa standards were never searched.** The QC filename pattern
  required a digit immediately after `hel`, so `Hel50` (plate S6) matched and
  `Hel-50` (plate S5) did not. The S5 standards went to the monitor pipeline,
  arrived with no precursor counts, and the plate reported "0 HeLa standards"
  while drawing them as ordinary samples. A separator now may precede the
  digits. The pattern is duplicated in six files plus `dispatch.yml` and the
  Hive fork; all were updated together.
- **Blanks and washes are no longer scored as samples.** A blank is meant to be
  empty, so judging it against the sample cohort flagged it for being exactly
  that — submission 0793 put four blanks on an 11-entry rerun list. They also
  sat in the cohort the median and MAD derive from (16 of S5's 94 "samples"),
  dragging the median down and widening the spread a real failure must clear.
  Now held out of scoring, the colour scale and the edge comparison; still drawn
  on the plate map and the queue chart, just never flagged. Detection is more
  sensitive as a result.

### Note
Versions 1.0.44, 1.0.45 and 1.0.49 have no entries here. 1.0.44 is the build
currently deployed, so the running version is not described by this changelog;
`GET /api/version` is the reliable way to ask what is live.

---

## [1.0.48] — 2026-08-31

### Added
- **The copier publishes its own logs to the Hive mirror.** It writes
  `flinders_status.txt`, `flinders_copy.log`, `flinders_copied.txt` and the
  robocopy log into `<share>\STAN\<hostname>\flinders\`, so a failure on
  an instrument PC is readable from a Mac or from Hive without anyone
  screenshotting a console. It finds the share by looking for
  `STAN\<COMPUTERNAME>` across the mapped drives rather than trusting a
  letter, and stores the UNC.
  - It does this itself rather than calling `sync_to_hive_mirror`: that is
    Python, and this script has no Python dependency by design. It is also
    not a hypothetical — `TIMS-10878/logs/` in the mirror had not been
    updated since **11 Aug 2026**, so anything relying on STAN's own sync
    would have been invisible.
  - The one-line status file goes every pass, since its timestamp is the
    proof the task is alive now that there is no tray icon. The bulkier
    files go only when a copy happened or the destination was unreachable,
    so an idle instrument is not pushing hundreds of KB over SMB every five
    minutes.
  - Wrapped so it can never break a pass: a share being down must not stop
    a copy. Asserted by a test that runs it with no mirror mapped at all.

### Known issue (not this script)
- **STAN's own mirror sync on TIMS-10878 appears dead** — nothing in
  `TIMS-10878/logs/` since 11 Aug 2026, which breaks the autonomous
  troubleshooting protocol in CLAUDE.md for that instrument. Unrelated to
  the copier and worth chasing separately.

---

## [1.0.47] — 2026-08-31

### Added
- **A run is not copied while anything still holds its data file open.**
  Size-across-passes was the only completion signal, and it has a gap: a
  `.d` can sit almost unchanged for several minutes early in a run, during
  LC equilibration before MS data starts flowing. Two passes would then
  agree, the partial run would be copied, marked done, and never looked at
  again — a truncated run in the archive permanently. Now both signals
  must agree: the tree stopped changing *and* nothing holds
  `analysis.tdf_bin` open. timsControl keeps that file open for the whole
  acquisition (~680 MB for a 100 SPD HeLa run), so an exclusive open fails
  outright while acquiring. This is an OS-level question, not a guess about
  Bruker's format, and the lock is never actually held during a run. A wash
  can finish without ever writing an `analysis.tdf_bin`, so a missing one
  is not read as "still writing" — those fall back to the size check.

### Notes
- **Already-archived runs are not re-transferred.** robocopy skips files
  whose size and timestamp already match, so the first pass over a backlog
  is a fast comparison that fills gaps rather than a re-copy.
- **`/E`, never `/MIR` or `/PURGE`.** The `.d` folders on Flinders contain
  `.features` sidecars written on Hive by 4DFF that do not exist in
  `D:\Data`; a mirroring switch would delete them. `/E` leaves extra files
  at the destination alone. Do not change this.

---

## [1.0.46] — 2026-08-31

### Fixed
Three things found by putting v1.0.43 on TIMS-10878. None were caught by
the tests because all three were assumptions about the machine, not logic.

- **It scanned the wrong shape of directory, and would have found almost
  nothing.** timsControl acquires into month folders — `D:\Data\Aug26\`,
  `D:\Data\july26\`, `D:\Data\June26\` — and the scan only looked at the
  top level of `D:\Data`. It now looks one level down as well, and never
  descends *into* a `.d`, which is itself a directory full of files.
- **A run now mirrors the folder it was acquired into** rather than having
  its month worked out from the filename: `D:\Data\Aug26\<run>.d` goes to
  `tTOF_HT\Aug26\<run>.d`. Both sides already use the same month names,
  because the archive has always been fed by a robocopy of the whole tree,
  so mirroring is both simpler and closer to what the lab actually does.
  The cross-spelling match survives for the case where they disagree — a
  local `july26` lands in the archive's `JUL26` rather than creating a
  second folder for the same month. Runs are keyed by their path relative
  to `D:\Data`, so two runs with the same name in different months cannot
  be confused; a bare name in the done list is still honoured.
- **`Register-ScheduledTask` was refused with `0x80070005`, and the
  installer said "Done" anyway.** UAC hands a filtered token even to an
  account in Administrators. Only the task-registration step now elevates,
  and it re-launches itself through UAC — elevating the whole installer
  would have broken it differently, since an elevated process cannot see
  the operator's mapped network drives, which is exactly what the
  destination lookup needs. Registration is verified with
  `Get-ScheduledTask` before success is reported, and the `.bat` checks the
  exit code and says **NOTHING is scheduled** when it fails.
- The destination is stored as a **UNC path** (`\\128.120.208.24\proteomics\...`)
  rather than a drive letter, so it survives elevation, a different logon
  session and a remap. If it is ever unreachable, a pass re-scans the
  mapped drives for the instrument folder before giving up.

### Added
- **`-SkipBacklog`** marks every run currently in `D:\Data` as archived, so
  only new acquisitions get copied. This replaces the `dir /b /ad` recipe
  in the v1.0.43 notes, which could not see the month subfolders either.

---

## [1.0.43] — 2026-08-31

### Added
- **`scripts/flinders_copy.ps1` — copies finished timsTOF acquisitions from
  `D:\Data` to the Flinders archive.** Replaces running
  `robocopy D:\Data ...` over the whole watch dir by hand. Set up by
  double-clicking `scripts/install_flinders_copy.bat`; removed with
  `install_flinders_copy.bat /remove`.
- **Runs as a scheduled task every 5 minutes, with nothing resident between
  passes.** The process lives a few seconds and exits, so it cannot leak,
  hang, or be left paused by someone who forgot. It returns by itself after
  a reboot, which a tray app in the Startup folder does not reliably do —
  the deciding argument, since these PCs get rebooted after Bruker service
  visits and nobody remembers to restart things.
- **Pure PowerShell.** No Python, no pip, no venv, no STAN install, no
  database — the only external program is `robocopy.exe`, which ships with
  Windows, and it needs no admin rights. Deliberate: STAN's own watcher on
  the instrument PC has been implicated in timsTOF freezes (README Mode A
  warning), so the copier stays entirely outside it. Asserted by the tests,
  which grep the shipped code for `python`, `pip`, `stan.db`, `sqlite` and
  `venv`, and for any `Start-Process` that is not robocopy.
- **The task runs as the logged-on user, never SYSTEM.** Mapped network
  drives are per-session, so a SYSTEM task could not see the Flinders drive
  at all. Pinned by a test.
- **Finished-acquiring is decided by size across passes, not mtime.** A
  Bruker `.d` is a directory and its timestamp does not move when a file
  inside it grows, so each pass records the tree's file count and byte
  total and copies a run once that total matches what the previous pass saw
  five minutes earlier. That is a stronger signal than the 60-second timer a
  resident watcher would use, at the cost of up to ~10 minutes of latency,
  which does not matter for an archive.
- **Runs land in the month folder the archive already uses.** `tTOF_HT` is
  nested by month and the spellings drifted — `June26`, `jun25`, `JUL26`,
  `july26`, `March25`, `Mar26` all exist. The copier matches an existing
  folder for that month instead of adding a spelling beside it, and takes
  the month from the run's own `YYYYMMDD` name prefix, so a run acquired at
  23:50 on the 31st is not filed under the next month.
- **Low impact while acquiring.** Per pass: one listing of `D:\Data`, then a
  recursive size total of only those `.d` folders touched in the last 72 h.
  Listing a directory does not open the files, so it does not contend with
  acquisition. Copies run one at a time through `robocopy /IPG:20`, which
  paces the transfer so it yields network bandwidth back to the instrument,
  at `BelowNormal` priority.
- **Copy only.** The source in `D:\Data` is never renamed, modified or
  deleted. Archived run names are appended to a plain text file, one per
  line, so a restart never re-copies.
- **Proof of life without a tray icon.** `logs\flinders_status.txt` is
  overwritten every pass, so its timestamp shows the task is alive even
  when nothing has happened for days; `logs\flinders_copy.log` is appended
  only on real events, so it stays readable at 288 passes a day. Both sit
  under the tree that syncs to the Hive mirror, so a failure is diagnosable
  remotely without touching the instrument PC. Pausing is creating
  `flinders_pause.txt`.
- **`tests/test_flinders_copy.ps1`** — loads the real functions out of the
  shipped `.ps1` through the PowerShell AST, so the tests cannot drift from
  what ships. The month cases are the actual folder names in
  `/nfs/lssc0/flinders/proteomics/Data/raw_data/tTOF_HT`. Run with
  `pwsh -NoProfile -File tests/test_flinders_copy.ps1`; not part of the
  pytest suite, since CI is Python-only.

### Notes
- v1.0.41 and v1.0.42 shipped this as a resident system-tray app, first with
  a hand-built WinForms drive picker and then at a third the size. Both were
  replaced the same day: asked which design was better for a PC that is
  acquiring data, the honest answer was that the footprint difference is
  negligible — both do identical I/O — but a scheduled task cannot leak or
  be left paused, and comes back after a reboot on its own. The tray
  versions are in git history if the glanceable status icon is ever wanted
  back.
- Two PowerShell traps found while building this are now recorded in
  CLAUDE.md: returning a collection from a function unrolls it (a `HashSet`
  came back as a bare `String`, so nothing was ever recorded as archived and
  the same `.d` would re-copy forever), and passing a PS array where .NET
  wants `string[]` binds the scalar overload and stringifies it to
  `"System.Object[]"` (so `TryParseExact` matched no month at all).

---

## [1.0.34] — 2026-08-28

### Added
- **Maintenance log works on the hosted dashboard, behind UC Davis sign-in.**
  Reading events already worked; the "Log event" button returned 403 because
  the read-only gate refused every write. The events route is now reachable
  by a signed-in, allow-listed operator. The gate learned anchored path
  patterns for this (`_PRIVILEGED_PATTERNS`), with a test asserting the
  pattern does not also open `/api/instruments/{x}/config` or the
  fleet-command route.
- **Entries record who logged them and when.** The table had `operator` (who
  did the work, free text) but nothing about who *recorded* the line.
  `created_by` now holds the authenticated Easy Auth identity and
  `created_at` the server timestamp. These entries drive LC-column age, so an
  entry nobody can trace is worse than none.
- **Downtime is a first-class event type with a span.** An instrument being
  down is an interval, not an instant: `event_type='downtime'` plus
  `end_date`. `DOWNTIME_EVENT_TYPES` gives the reliability maths one
  definition to read. The API rejects an `end_date` before the start.
- **Maintenance tab with a calendar and a "Mark downtime" form.** Downtime
  renders as a span across its days; point events as markers. New
  `GET /api/maintenance/calendar?days=` returns the whole fleet in one call
  rather than fanning out per instrument.

### Groundwork
- **Community downtime / reliability leaderboard** (README "Planned"): the
  schema now carries what it needs — downtime spans, attribution, and a
  per-entry `share_community` flag. Sharing is **opt-in and off by default**
  because maintenance notes can name people and customers. Still to build:
  the relay endpoint, the MTBF / availability / recovery-time maths, and
  heartbeat-gap detection to complement manually-marked downtime.

### Notes
- The new columns need `migrations/2026-08-28_maintenance_downtime.sql`, which
  must run as the table owner (the service account gets `must be owner of
  table`). `log_event()` probes for the columns and omits them when absent, so
  logging keeps working before that migration is applied.
- Arcade score posts are now accepted without a login — the single entry in
  `_PUBLIC_WRITE_PATHS`. A leaderboard shared across the community site and
  every local STAN is pointless if only signed-in operators can add to it, and
  the payload is a game score with no lab data. Lengths are truncated
  server-side, as they already were.

---

## [1.0.33] — 2026-08-27

### Fixed
- **The hosted dashboard invented a lab identity.** With no
  `~/.stan/community.yml` (a container reading PG is not a lab install),
  sync-status fell through to `generate_pseudonym()` and pre-filled a brand
  new name into the Sync box. Publishing from there would have created a
  SECOND identity on the community site, splitting the runs from the 3,388
  already there — with nothing in the UI showing the name was wrong.
  - `STAN_DISPLAY_NAME` supplies the real name in a hosted container.
  - A pseudonym is now offered **only when nothing has ever been published**
    from that database. Where a lab already has an identity the box is left
    empty, so the operator types the real name instead of accepting a
    plausible-looking wrong one.

---

## [1.0.32] — 2026-08-27

### Fixed
- **Week-at-a-glance attributed runs to the wrong day, and dropped today's
  evening runs entirely.** The 7-day columns are built from **local**
  midnight, but each run was bucketed with `d.toISOString().slice(0,10)`,
  which converts to **UTC** first. West of Greenwich every acquisition after
  17:00 local therefore landed in the next day's column, and a run later
  today produced a key with no matching column at all, so the `k in grid`
  guard discarded it silently. Totals were conserved, which is why this read
  as "half the runs are missing" rather than as an obvious error — the counts
  were real, just under the wrong headings.
  - Replaced with a shared `localDay()` helper used everywhere a calendar day
    is derived. The same `toISOString()` mistake was also pre-filling
    *tomorrow's* date into the maintenance-event form after 17:00 local, and
    those events drive LC-column age, so it is fixed there too.
- **Non-QC acquisitions were never ingested, so the Samples views were
  empty.** `cron_flinders_dispatch.sh` called the linker without
  `--all-runs`, which symlinks QC raws only. Customer samples and blanks
  never reached a watch dir, never got a monitor job, and never appeared in
  `sample_health`. The rows that did exist were there only because someone
  ran the linker by hand with the flag on 2026-08-26 16:32 — ingestion of
  sample health was effectively manual, and stopped the moment that run
  finished. Verified: of 60 non-QC timsTOF acquisitions on Aug 26-27, **0**
  were linked.
  - Safe by construction: `_classify_raw()` routes non-QC raws to the
    lightweight monitor pipeline (rawmeat metadata only, no search engine)
    and they are never submitted to the community benchmark.
  - The catch-up is 429 files and self-throttling — `max_submissions_per_run`
    caps each tick at 50, and the month pruning from v1.0.29 bounds the walk.

### Notes
- `sample_health.run_date` is TEXT in PG while `runs.run_date` is
  `timestamptz`. It was **not** dropping rows: the server compares with
  `substr(run_date, 1, 10)`, and all 117 rows in the Aug 21-27 window match
  that clause. Worth migrating for consistency, but it is not a live defect.
- An earlier disk count in this session (72 acquisitions on Aug 26) was
  wrong: it used `.d` **directory** mtime, which is bumped by writing
  `.features` sidecars into the directory. Counting `analysis.tdf_bin` mtime
  gives the true figure of 36.

---

## [1.0.31] — 2026-08-27

### Added
- **Sign-in on the hosted dashboard, unlocking the community Sync button.**
  The public site stays open — anyone may read the QC data — but publishing
  acts on the lab's behalf under its pseudonym, so it now requires a
  signed-in, allow-listed operator. Visitors see a "Sign in with UC Davis"
  button instead of a dead-end message.
  - `stan/dashboard/auth.py` mirrors FRAN's `corpus_browser/app/auth.py`
    deliberately: same platform (App Service Easy Auth in
    allow-unauthenticated mode), same UC Davis tenant — which is what puts
    CAS + Duo in front of the login — and the same header contract, so there
    is one pattern to reason about across both deployments.
  - Authorization is per request from the platform-verified
    `X-MS-CLIENT-PRINCIPAL` blob, never a process-wide flag. Either
    `STAN_ALLOWED_USERS` (comma-separated UPNs) or `STAN_REQUIRED_GROUP`
    (Entra group object id) grants access.
  - **Fail-closed throughout.** No principal, an undecodable principal, the
    `-NAME` header without the signed blob, or *neither gate configured*
    all resolve to read-only. Authenticated never implies authorized —
    anyone can obtain a Microsoft account.
  - Sign-in unlocks **only** `/api/community/sync`. The fleet-command and
    config-write routes remain refused on a public host no matter who is
    signed in, because they are remote code execution against instrument
    PCs. `_PRIVILEGED_PATHS` is an explicit allow-list, not
    "everything except".
  - 11 tests in `tests/test_dashboard_auth.py`, including that a signed-in
    operator still cannot reach `/api/fleet/command`.

---

## [1.0.30] — 2026-08-27

### Fixed
- **The dedup preload silently never ran in PG mode: dispatch 559 s -> 6 s.**
  `dispatch_attempts` lives only in SQLite — it was never migrated to PG,
  which is exactly why `_failed_too_many()` reads SQLite unconditionally
  while the other two predicates switch on the backend. v1.0.28's preload
  queried all three tables in PG, so PG raised `relation
  "dispatch_attempts" does not exist`; because the three queries shared one
  `try`, the whole preload took its fallback path and left the per-file
  queries in place. The fallback kept results correct, so the only symptom
  was that the optimisation did nothing in the one environment that needed
  it — visible solely as a `dedup preload failed` warning that the cron's
  `tail -2` discarded.
  - `runs` and `sample_health` come from PG; `dispatch_attempts` comes from
    SQLite via `_capped_from_sqlite()`, matching `_failed_too_many()`.
  - `tests/test_dispatch_preload.py` now asserts the PG path never issues a
    `dispatch_attempts` query and does not fall back.

### Performance summary for the dispatch tick
| Phase | Before | After |
|---|---|---|
| Flinders walk (v1.0.29) | 122 s | 1 s |
| Dispatch (this release) | 559 s | 6 s |

A tick now completes in seconds rather than 10-25 minutes, so the 5-minute
cron schedule set in v1.0.28 actually delivers 5-minute latency instead of
being skipped by `flock`.

---

## [1.0.29] — 2026-08-27

### Fixed
- **The Flinders linker walked the entire archive every tick: 122 s -> 1 s.**
  `_qc_raws()` ran `os.walk()` over all 33 month directories and called
  `stat()` on every `.d` it found. The export holds **9,310 `.d`
  directories** — a bare `find` over the tree takes 132 s — so each cron
  tick spent 80-122 s of NFS round-trips to establish that nothing had
  changed in 2025.
  - `_recent_month_dirs()` now prunes the walk to recently-**created**
    directories. Measured after: 2 of 25 dirs under `tTOF_HT`, and the same
    walk completes in ~1 s.
  - Selection is by creation time, deliberately not by name or mtime. The
    names are unparseable (`Aug26`, `JUL26`, `july26`, `jan25AndPM`,
    `Bruker_FAS_Promega_samples_Mar26`, `desktop.ini`), and mtime is
    misleading — a bulk relink bumps decade-old months, so a 30-day mtime
    filter kept 20 of 32 dirs where creation time kept 2.
  - Creation time is read with `stat -c %W`, **not** `os.stat()`: CPython
    does not expose `st_birthtime` on Linux before 3.12 and Hive runs 3.11,
    so the Python attribute is simply absent there and reading it would have
    silently disabled the whole optimisation.
  - Safety: the newest directories are always kept so a month boundary can
    never select nothing; a directory whose creation time cannot be read is
    kept rather than skipped; and with no window (a full backfill) the walk
    is unrestricted as before.
- **Non-acquisition directories are no longer walked or dispatched.**
  `Libraries`, `MSmeth`, `Reports`, `diaNN`, `EvoSepLCmeth`, `Service` and
  `ServiceBrukerEngineers` sit beside the month dirs under the instrument's
  `raw_data` root. `Service/` is why post-digitizer-replacement tune files
  were being submitted as monitor jobs every tick and failing every time — a
  tune file has no `analysis.tdf`. `QC` and `HeLSTDs` are deliberately kept,
  since they may hold real HeLa standards.

### Added
- **Prominent "Sync to public STAN" button.** The Community tab's sync
  control is now the full-width primary action of the panel rather than a
  button among buttons, labelled with the number of runs it would send.

---

## [1.0.28] — 2026-08-27

### Changed
- **Hive dispatch cron now runs every 5 minutes** (was 15), so a raw that
  robocopy lands is picked up in minutes rather than up to a quarter hour.
  `flock -n` still means a slow tick is skipped rather than stacked.

### Fixed
- **The dispatch walk issued three DB queries per raw.** `_already_processed`,
  `_already_health_processed` and `_failed_too_many` were each called inside
  the per-file loop, and in PG mode every one is a separate round-trip to PG
  Farm over SSL. Scanning ~2,500 files meant ~2,500 remote queries per tick,
  all against the instance FRAN shares.
  - Measured on 2026-08-27: the linker phase took ~2 min while the full tick
    took 10-25 min, so `flock` skipped four consecutive 5-minute slots. The
    schedule was never the limit — the tick duration was.
  - `_preload_dedup_sets()` now loads the three key sets in **three queries
    total** and the walk tests membership in memory. The tables are only
    thousands of rows, so this is both far faster and much gentler on PG.
  - Falls back to the original per-file queries if the preload fails for any
    reason: a tick must never be lost to an optimisation.
  - `tests/test_dispatch_preload.py` asserts the preload returns identical
    verdicts to the three functions it replaces, including the
    `max_attempts` threshold behaviour.

---

## [1.0.27] — 2026-08-27

### Fixed
- **Monitor raws were re-dispatched on every cron tick, forever.**
  `step_monitor` returned early on its three terminal error paths — raw not
  on Hive, unknown vendor, empty rawmeat — without calling
  `record_dispatch_attempt`. The Hive dispatcher's `_failed_too_many()`
  reads `dispatch_attempts` to stop retrying a broken raw, so with nothing
  ever written the `max_attempts: 3` cap could not engage. On 2026-08-27
  that produced **860 SLURM jobs for 28 distinct files**: 26 raws submitted
  33 times each, once per tick, every one failing in about a second.
  - The stuck files are `.d` directories with no `analysis.tdf`
    (`rawmeat: analysis.tdf not found`), so they can never succeed however
    often they are retried — exactly what the cap exists to stop.
  - The QC path (`step_extract`) already recorded both outcomes; the
    monitor path now matches it. Success records `ok` too, which clears an
    earlier `failed` via the existing `ON CONFLICT` update, so a raw that
    starts working again (a `.d` that had not finished copying) is not
    left permanently capped.
  - The outer `except` records as well: an unexpected crash was another
    silent path back into the same loop.
  - Regression cover in `tests/test_monitor_dispatch_attempts.py`.

---

## [1.0.26] — 2026-08-26

### Fixed
- **The community benchmark counted duplicated runs, skewing cohort
  percentiles.** `consolidate.py` concatenated every `submissions/*.parquet`
  with no deduplication, so a run that reached the dataset more than once —
  a `--force` repopulate, a retry storm — contributed one row per copy to
  `_compute_cohort_percentiles`. In the published file that was **1,024 of
  4,095 rows**: 749 runs duplicated up to 6x. Every copy in every one of
  those 749 groups carried identical metrics, differing only in
  `submission_id` and `submitted_at` (one storm put six copies of the same
  run in a 52-second window), so the duplicates were pure weight with no
  added information — and a run weighted 6x distorts the very distribution
  the benchmark publishes.
  - Consolidation now collapses on `fingerprint`, which is the relay's own
    identity for an acquisition and what it already uses to refuse a
    duplicate at submit time (*"fingerprint ... already exists"*). Honouring
    it here brings consolidation in line with the relay instead of leaving
    the two disagreeing.
  - Keeps the **newest** submission per fingerprint, so a re-searched run
    supersedes its stale result rather than losing to it.
  - Rows with no fingerprint pass through untouched: a null is not evidence
    that two rows are the same run.
  - The drop is logged with before/after counts rather than being silent.
  - Extracted as `_dedupe_by_fingerprint()` with regression tests
    (`tests/test_consolidate_dedup.py`).

---

## [1.0.25] — 2026-08-26

### Fixed
- **`/api/community/sync-status` 500'd wherever no `community.yml` exists.**
  `load_community()` raises `FileNotFoundError` when the file is absent, and
  that is the normal state of both the public read-only host and a brand-new
  install. Worse, the same raise sat in the sync POST *ahead of* the
  pseudonym-minting branch, so the very first sync from a fresh install —
  precisely the case that feature exists for — could never run. Both now go
  through `_load_community_cfg()`, which treats a missing file as an empty
  config. The read-only host also short-circuits: it cannot publish on a
  lab's behalf, so counting runs and minting a name there was wasted work.
- **The Sync button's count was too high.** `_pending_community_runs()`
  applied two of the three exclusions `stan submit-all` applies, omitting the
  QC-filename check, so non-QC files inflated the number the operator saw and
  it would then silently shrink during the sync. All three are applied now
  (668 rather than 679 eligible on this install).

### Added
- `tests/test_community_sync_endpoints.py` — regression cover for the missing
  config, the read-only short-circuit, and agreement between the button's
  count and the CLI's skip rules.

### Deployed
- Azure (`ucd.stan-proteomics.org`) was still serving **v1.0.19**, so the
  arcade endpoints added in 1.0.22 did not exist there. That is why the
  community site's leaderboard was empty: it proxies
  `ucd.stan-proteomics.org/api/arcade/leaderboard`, which was returning 404
  (`{"scores":[],"read_only":true,"reason":"upstream 404"}`). Redeployed to
  current; the proxy now answers 200.

---

## [1.0.24] — 2026-08-26

### Fixed
- **CI's lint step is green again — the real cause was a floating
  dependency.** `dev` depended on unpinned `ruff`, and 0.16 widened the
  *default* rule selection to include isort, bugbear, bandit, pylint and
  pyupgrade. CI installed 0.16.4 and reported **633 findings on code nobody
  had touched**, while a local 0.15.9 reported none. Fixed by declaring the
  rule set explicitly (`[tool.ruff.lint] select = ["E4", "E7", "E9", "F"]` —
  what STAN has actually been linted against) and pinning `ruff>=0.15,<0.17`.
  A ruff upgrade is now a deliberate change instead of a surprise build break.
  Verified by running 0.16.4, the exact version CI installs, against the new
  config: `All checks passed!`
  - The 633 findings are mostly style opinions (blind `except`,
    `try/except/pass`, naive `datetime.now()`); adopting any of those families
    is a separate decision, not something a dependency bump should impose.

---

## [1.0.23] — 2026-08-26

### Added
- **Sync button on the local dashboard.** The Community tab now carries a
  *Community sync* panel: it shows how many runs are eligible, pre-fills the
  lab name, and pushes them to the public benchmark on one click. If the
  install has no `display_name` yet, a pseudonym is generated
  (`generate_pseudonym()`, e.g. *Oxidized Cottrell*) and offered as the
  default, so nobody publishes as "anonymous" purely for having skipped setup.
  - `GET /api/community/sync-status` → `{display_name, suggested_name,
    pending, readonly}`; `POST /api/community/sync` runs the submissions and
    persists the chosen name to `community.yml`.
  - The eligible-run count reuses `_pending_community_runs()`, which mirrors
    `stan submit-all`'s own skip rules (washes/blanks, zero-ID runs), so the
    number on the button matches what the CLI would actually push.
  - On the public read-only dashboard the panel renders an explanatory note
    instead of a button — the read-only gate would 403 the POST anyway.

- **Hive cron for community sync** (`scripts/cron_community_sync.sh`, every
  6 h at :25). Newly-processed runs now reach the public site without anyone
  pushing from the Mac.
  - Login-node safe: HTTP POSTs over PG-resident rows — no raw-file IO, no
    search, no meaningful CPU.
  - Idempotent by construction: `submit-all --backend pg` selects
    `submitted_to_benchmark = 0` and sets it to 1 on success, so a tick with
    nothing new costs one query.
  - Seeds `LOGNAME`/`USER` and sources the profile scripts outside `set -u` —
    the exact omission that kept the Flinders dispatch cron silent from
    2026-06-10 to 2026-08-26.

### Fixed
- **Nightly benchmark consolidation was disabled**, which is why no QC newer
  than 2026-05-21 appeared on the community site even after runs were
  submitted: 4,091 submission parquets existed against 3,843 consolidated
  rows. Re-enabled the workflow and re-ran it.
- **`ruff check stan/` passes again.** CI's lint step had failed on every push
  today, so the gate was effectively off. All 23 findings were style-only
  (unused bindings, late imports, one-line compound statements). Unused
  bindings whose right-hand side has side effects (`subprocess.run`,
  `urlopen`, a validating `yaml.safe_load`) were renamed rather than deleted;
  only `needs_install`, a flag assigned in four branches and never read, was
  removed outright.

### Notes
- Hive had no `~/.stan/community.yml` at all, so its first sync exited early
  with "community_submit is not enabled". Created it with the same
  `display_name`/`auth_token` as the Mac so runs attribute to one lab, and
  deliberately **without** `email_reports` so Hive does not duplicate the
  daily and weekly reports the Mac already sends.

---

## [1.0.22] — 2026-08-26

### Added
- **Shared arcade leaderboard.** Game over now prompts for a name and a
  lab/affiliation — **both optional**, blank scores as `anonymous` — and posts
  to the new `POST /api/arcade/score`. `GET /api/arcade/leaderboard?game=&limit=`
  serves the board. Scores land in the central PG Farm `arcade_scores` table
  (`migrations/2026-08-26_arcade_scores.sql`) when the install has PG, so every
  STAN and the hosted dashboard share one board; installs without PG Farm get
  the same table in local SQLite and keep a working arcade.
  - Prompt + POST live in `public/arcade.html` alone. Games are unchanged: they
    still `postMessage({type:'arcade-score', game, score, won, level})`, so a
    new game gets the whole flow for free.
  - Name/affiliation are remembered in `localStorage` — a repeat player hits
    Enter.
  - The board is read local-first, with the (still undeployed) HF Space relay
    as a read-only fallback. The old client-side relay POST is gone; it 404'd.

### Security / privacy
- Name and affiliation are player-typed, world-readable on the PG board, and
  therefore untrusted: capped server-side at 40 / 60 characters, control
  characters flattened, stored verbatim and HTML-escaped at every render site.
  `submitted_by_host` is kept for moderation and never returned by the reader.
- `POST /api/arcade/score` is refused with 403 on a publicly-hosted dashboard
  (`STAN_DASHBOARD_READONLY=1`); the client says so instead of erroring. No
  exemption — a public instance cannot tell a player from a script.

---

## [1.0.2] — 2026-06-10

### Changed
- **PG Farm auth migrated to a service account.** Writes now connect as
  `genome-proteomics-service-account` (was the personal `brettsp` CAS token).
  The 7-day token is minted from a long-lived secret (`service-account.json`)
  via `scripts/pgfarm_refresh_token.py` instead of `pgfarm auth login` — no
  more manual weekly refresh. Secret lives at
  `/quobyte/proteomics-grp/brett/.pgfarm_secret.json` (chmod 600). See
  `docs/PG_FARM.md`.

### Fixed
- **Hive dispatch was writing to PG but deduping against SQLite** — a
  split-brain that, with PG-only writes, made the dispatcher re-submit the
  whole backlog every tick. `dispatch_hive._already_processed` and
  `hive_process._row_exists` now consult PG (`db_pg.raw_run_id_pg`) when
  `STAN_DB_BACKEND=pg`.
- **`_walk_raws` now resolves symlinks to their real target** so a flat farm
  of symlinks into the Flinders archive dispatches the canonical `/nfs/...`
  path — keeping the PG natural key aligned (no duplicate rows).
- Reset a **corrupted** global SQLite (`/quobyte/.../STAN/stan.db`); it now
  holds only the dispatch-audit + sample_health tables (runs live in PG).

### Added
- `stan/community/scripts/link_flinders_qc.py` — flattens Flinders QC raws
  (recursive, QC-pattern-filtered) into the dispatcher's flat watch dirs.
  Instruments sync raws to Flinders, which the flat/non-recursive dispatcher
  couldn't see.
- `scripts/cron_flinders_dispatch.sh` — 15-min Hive cron: refresh token →
  link Flinders → dispatch (the dispatch cron was never installed before).
- `scripts/pgfarm_refresh_token.py` — mint a 7-day PG token from the secret.
- `submit-all --since <ISO date>` — scope a community push to recent runs;
  `scripts/push_recent_community.sh` wraps it for the Mac (Hive has no
  egress to the relay).

## [1.0.1] — 2026-05-31

### Fixed
- CI: nightly `consolidate_benchmark` workflow — set the repo `HF_TOKEN`
  secret (was unset → "HF_TOKEN not set") and added `PYTHONPATH: .` so the
  consolidate script can import the `stan` package when run by path.

### Changed
- Docs: README marks the installable PWA as Partial (manifest + icons + iOS
  "Add to Home Screen" shipped; service worker + push-on-FAIL not yet) and adds
  a STAN Godmode (`STAN_DB_PATH` multi-instrument view) row.

_(Community HF Space perf work — gzip + lazy-TIC `/api/tic-overlay`, ~27× lighter
leaderboard — lives in the separate Space repo, not this package.)_

---

## [1.0.0] — 2026-05-30

First public release of STAN — Standardized proteomic Throughput ANalyzer.

### Highlights
- Watcher daemon with vendor-aware file-stability detection and DIA/DDA
  auto-detection; search runs locally or dispatches to SLURM/Hive (DIA-NN, Sage).
- QC metric extraction, IPS depth score (0–100), threshold gating + HOLD flag.
- Community benchmark: relay submission (no HF token required), frozen
  community-standardized search, SPD-bucketed cohorts.
- FastAPI + React dashboard (Trends, Plotly ion cloud, PEG/drift, sample health),
  with PG Farm (Postgres) and SQLite backends.

### Notes
- Folds in the v0.2.377 hardening (three F821 runtime-bug fixes, lint cleanup,
  documentation accuracy) and the v0.2.305–312 pre-release audit fixes.
- Known follow-ups deferred to 1.1 — see the "Out of scope for 1.0" section of
  [`docs/V1_PRERELEASE_CHECKLIST.md`](docs/V1_PRERELEASE_CHECKLIST.md). Operational
  follow-ups at cut time: update the timsTOF HT PC off v0.2.301 (DIA-NN `--`
  output-path fix) and the community-dataset wipe + repopulate.

---

## [0.2.377] — 2026-05-29

### Fixed
- **Three `NameError` runtime bugs** (Ruff F821), all on reachable paths:
  - `stan/cli.py` update-push path: `community_config` was never defined — now
    loaded via `load_community()` with a defensive fallback, matching the
    sibling `backfill-tic --push` block.
  - `stan/cli.py` cIRT `--auto` path: stale `cv_ladder[-1]` reference (left over
    from a removed CV-ladder design) now reports the in-scope `max_cv`.
  - `stan/sync/upload_to_hive.py`: `get_pending_uploads()` was called but its
    `def` had been lost, leaving the body as dead code after a `return` — the
    signature is restored so resume-on-restart no longer crashes when wired in.

### Changed
- Lint cleanup: 48 Ruff safe fixes across the package (F541 f-strings without
  placeholders, F401 unused imports). No behavior change; frozen community
  search params untouched.
- Documentation accuracy: README Implementation Status (CLI 57 commands, PG Farm
  + ingest-sharding rows, Thermo sample-health, Arcade→relay corrected to
  *Partial*/deferred-to-1.1), `docs/FEATURES.md` (Sage 0.14.7, cli.py line count,
  `backfill-from-dir`/`hive-upload`), and a stale "Thermo support TBD" comment in
  `stan/watcher/daemon.py`.
- Added this `CHANGELOG.md`.

---

## [0.2.376] — 2026-05-26

### Fixed
- Inline TIC is now captured correctly in the Postgres `process_raw` path; previously
  the TIC write was skipped when `STAN_DB_BACKEND=pg`.

---

## [0.2.375] — 2026-05-22

### Added
- `--shard N/M` flag on `stan ingest` — splits the raw-file list into M equal
  buckets and processes only shard N, enabling parallel ingest across multiple
  worker processes or SLURM array tasks.

---

## [0.2.374] — 2026-05-21

### Fixed
- `peak_width` was absent from the per-row dict written to Postgres, causing
  KeyError on runs that exercised that code path.
- Canonical path normalisation in PG storage (v0.2.373).
- `COALESCE` logic on PG upsert to avoid overwriting non-NULL columns with NULL
  on repeated ingests (v0.2.372).

---

## [0.2.371] — 2026-05-20

### Added
- `--force` flag on `stan ingest` — re-ingests a run even if it already exists
  in the database, overwriting the existing row.
- All v1.0 community fields (cohort_id, spd_bucket, it_params_tuned, etc.) are
  now populated in the Postgres write path, matching the SQLite path (v0.2.370).

### Fixed
- ISO 8601 serialisation of datetime columns before PG write — previously caused
  psycopg2 type errors on timezone-naive datetimes (v0.2.369).
- `diaPASEF` and `ddaPASEF` mode-detection gate now routes correctly; previously
  both could fall through to the DIA default (v0.2.368).

---

## [0.2.367] — 2026-05-19

### Added
- `stan submit-all --backend pg` — submits community benchmark rows read from
  the Postgres backend rather than local SQLite.
- PG-direct `sbatch` template for SLURM jobs that write directly to the central
  Postgres farm (v0.2.365).

### Fixed
- `insert_run` now routes to Postgres when `STAN_DB_BACKEND=pg` is set; previously
  the env-var gate was missing (v0.2.366).
- Upsert key is now the natural (instrument, run_date, raw_stem) triple rather
  than a synthetic surrogate, preventing duplicate rows on re-ingest (v0.2.364).

---

## [0.2.363] — 2026-05-18

### Added
- Mac-side path translation for `stan ingest` — Windows UNC paths in the DB are
  rewritten to local `/Volumes/` mounts automatically (v0.2.362).

### Performance
- Direct `sqlite3` read of Bruker TDF frames instead of going through timsrust,
  cutting ingest time by ~40% on large `.d` files (v0.2.363).
- PG connection is now cached for the lifetime of a CLI invocation rather than
  opened per query (v0.2.361).
- Bulk-load of PG run keys at ingest start to avoid per-row existence checks
  (v0.2.360).

---

## [0.2.359] — 2026-05-18

### Added
- Postgres-direct write path (`STAN_DB_BACKEND=pg`): STAN can now write QC metrics
  directly to the UC Davis Library central Postgres farm, enabling fleet-wide
  aggregation without manual SQLite syncing. See `docs/PG_FARM.md`.

---

## [0.2.357] — 2026-05-16

### Added
- `stan ingest-orphans` CLI — finds raw files that exist on disk but are absent
  from the database and queues them for ingest/backfill.

### Fixed
- DIA-NN version is now stamped from the search log file rather than hardcoded,
  so version strings stay accurate after DIA-NN upgrades (v0.2.356).
- Recovery preflight checks added to guard against partially-written DB state
  (v0.2.358).

---

## [0.2.355] — 2026-05-11

### Added
- Historical MS QC museum: a dashboard tab showing landmark QC runs from the
  lab's full instrument history (QE, Lumos, timsTOF SCP, Astral), with context
  annotations.
- Installation regression test and checklist (`stan test --install`) to verify
  all external tool binaries are reachable and return expected exit codes (v0.2.354).
- Arcade leaderboard wired through to the public community leaderboard on the
  HF Space dashboard (v0.2.353).

### Fixed
- Thermo DDA scan-filter detection was matching DIA windows as DDA on certain
  Exploris methods; fixed the regex (v0.2.352).

---

## [0.2.348] — 2026-05-08

### Added
- PWA manifest, icons, and `LICENSE` file; updated `docs/user_guide.md` and
  `README.md` with full rewrite for v1.0 audience.
- Auto-install of DIA-NN and Sage community search assets (Mode A + Mode C) via
  `stan install-assets` (v0.2.347).
- Cluster install guides and `stan setup` flows for Lumos and timsTOF HT on
  Hive (`lumos+timsTOF cluster install`, v0.2.346).
- WSL2 Mode B installer for labs that want to run searches locally on a Windows
  workstation without an HPC cluster (v0.2.345).
- `submit-after-upload` flag — automatically triggers `stan submit-all` after a
  successful Hive upload completes (v0.2.346).
- `STAN_DB_PATH` environment variable override — point the dashboard and CLI at
  any SQLite file, enabling the "STAN-Godmode" fleet view over Tailscale (v0.2.341).
- Monitor pipeline (`stan monitor`) with auto-classify: watches a Hive output
  directory and classifies finished SLURM jobs as pass/fail in real time (v0.2.336).
- `stan backfill-from-dir` CLI and corresponding remote action — backfill metrics
  for an entire directory of raw files without a running watcher (v0.2.331–332).

### Fixed
- Dashboard no longer auto-opens Internet Explorer on Windows (v0.2.338).
- Dashboard process is now killed before `pip install` during self-update, preventing
  file-lock errors on Windows (v0.2.337).
- Backfill defaults to `--qc-only` mode to avoid accidentally re-processing
  non-QC runs (v0.2.335).
- UTF-8 and ASCII arrow rendering in backfill output for Windows cmd.exe (v0.2.334).
- Backfill subprocess crash on Python 3.10 Windows (v0.2.333).
- 7-day staleness calculation and flip script for resetting `submitted_to_benchmark`
  flags (v0.2.329).
- `~tan-proteomics` ghost directory auto-cleaned on Windows (v0.2.330).
- Timezone-naive datetime in `last_qc` field caused comparison errors (v0.2.339).
- Dashboard restart after pip-install self-update now works reliably (v0.2.340).
- `sbatch` output directory and job classification in monitor mode (v0.2.344).

---

## [0.2.328] — 2026-05-07

### Added
- Parallel SLURM DAG per raw file: each `.d`/`.raw` now fans out to independent
  SLURM steps (mode-detect, search, extract, submit) that can run concurrently
  across the cluster.
- `stan hive-dispatch` — CLI to dispatch a single raw file to the Hive SLURM
  pipeline from the instrument PC (v0.2.318).
- `stan hive-process` — end-to-end Hive pipeline command: upload → dispatch →
  monitor → extract (v0.2.317).
- `stan hive-upload` CLI and per-instrument self-submit upload (v0.2.319–321).
- `stan time-hive-partitions` — benchmark Hive partition I/O speeds to inform
  optimal `--partition` selection (v0.2.320).

### Fixed
- 4DFF and alphatims paths on Hive corrected (v0.2.327).
- `extract_dia_metrics` now receives a `Path` object, fixing a string/Path
  mismatch on Hive (v0.2.326).
- `hive-dispatch --raw` argument now parsed correctly via Typer CLI (v0.2.325).
- Instrument vendor and family are now auto-derived from the raw file when not
  present in `instruments.yml` (v0.2.323).
- Y: drive mapping corrected to share root rather than a subdirectory (v0.2.322).

---

## [0.2.317] — 2026-05-06 / 2026-05-07

### Added
- Auto-detect Tailscale MagicDNS URL for godmode dashboard access (v0.2.315).
- `STAN_DASHBOARD_EXTRA_ORIGINS` env var — whitelist additional origins for the
  dashboard CORS policy without editing source (v0.2.314).

---

## [0.2.305–0.2.313] — 2026-05-05

Pre-release audit sprint — 8 commits resolving v1.0 blockers identified in
the v0.2.305–312 audit pass.

### Added
- `stan.bat` self-updates from GitHub on every launch; a fresh download is forced
  if the local copy is stale (v0.2.302, v0.2.297).
- `stan doctor` now probes ThermoRawFileParser (TRFP) and reports binary size and
  `--help` exit code (v0.2.296).
- Single-click `stan.bat` launcher for Windows instrument PCs (v0.2.295).
- `reinstall_trfp` remote control action via the fleet API (v0.2.298).
- TIC/BPC toggle on the Bruker dashboard tab; DIA fallback mode for TIC when
  BPC is unavailable (v0.2.301).
- BPC (base-peak chromatogram) capture alongside TIC at ingest (v0.2.300).
- Inline 4DFF ion-cloud feature extraction fires inside the watcher immediately
  after a Bruker `.d` acquisition completes (v0.2.299).

### Fixed
- Exact-match gate on community asset hashes — prevents submissions that were
  searched with a non-canonical FASTA or spectral library (v0.2.305).
- `spd_bucket` vocabulary reconciled between SQLite schema and IPS scoring code;
  mismatched keys caused NULL IPS scores (v0.2.306).
- Three audit blockers: CSRF protection on fleet API, secrets redaction in logs,
  and `it_params_tuned` flag initialisation (v0.2.307–308).
- `run_name` dropped from relay submission payload to prevent accidental filename
  leakage; relay accepts empty string (v0.2.310).
- Arcade XSS vulnerability patched; BPC backfill skip condition corrected (v0.2.309).
- `dispatch_attempts` retry table schema corrected (v0.2.312).
- `PRAGMA user_version` stamp added to DB migrations (v0.2.311).
- TRFP v1.4.5 path corrected on Windows (v0.2.303).
- `stan.bat` pip install now uses `--upgrade` supervisor flag (v0.2.313).

---

## [0.2.294] — 2026-05-04 / 2026-05-05

### Added
- `ms2_analyzer` column stamped on every run (`OT` or `IT`) for Thermo
  instruments — prerequisite for the OT vs IT cohort split on the leaderboard.
- IT MS2 detection using scan-filter regex; IT runs get ±0.5 Da fragment tolerance
  in Sage searches (v0.2.291–292).

### Fixed
- IT fragment tolerance reverted to OT default after over-correction (v0.2.293).
- DIA-NN `--` path separator in SLURM commands and relay retry logic (v0.2.290).
- DDA library-coverage-pct field dropped from community payload (DDA doesn't use
  a spectral library) (v0.2.288).
- TRFP invoked via `dotnet` on Hive for DDA `.raw` conversion (v0.2.287).
- DDA `n_peptides` correctly mapped from Sage TSV output (v0.2.281).
- Sage TSV-to-parquet bridge fixed for updated column names (v0.2.279).

---

## [0.2.282] — 2026-04-xx

### Added
- Amount detection from raw filename and metadata (50 ng, 200 ng, etc.); runs
  with a pre-2020 acquisition date are deferred to prevent contaminating cohort
  references with legacy data.
- `godmode submit_all` remote action (v0.2.286).
- DDA `n_proteins` metric and payload field (v0.2.280).

---

## [0.2.268–0.2.276] — 2026-04-xx

### Added
- Per-instrument subset spectral libraries — each instrument gets a library
  pre-filtered to peptides detected in that instrument's own HeLa history,
  reducing search time without sacrificing sensitivity (v0.2.268).
- Column metadata (column_vendor, column_model, lc_system) sourced from
  `instruments.yml` (v0.2.267).
- Cluster runs now ship TIC trace and gradient length to the community relay
  (v0.2.266).
- Dispatcher `--partition` flag with default `high`; account/QoS pairing
  validated (v0.2.261–262).
- Library saturation warning fires when >95% of library peptides are detected,
  indicating a library that is too small for the instrument's depth (v0.2.269).
- Bruker DDA via Sage: `ddaPASEF` files now route to a Sage search on Hive
  (v0.2.273).

### Fixed
- SPD extracted from DIA-NN report when metadata chain returns NULL (v0.2.274).
- Real acquisition date read from raw file metadata rather than filesystem mtime
  (v0.2.272).
- `TICTrace.rt_min` attribute name corrected (v0.2.270).
- Apptainer bind-mount flags corrected for Hive DIA-NN container (v0.2.263).
- Thermo `pts_per_peak` computed from FWHM scan count rather than total scans
  (v0.2.276).
- `huggingface-cli` replaced with `hf` (CLI was renamed in Hub ≥0.22) (v0.2.260).
- CV removed as a hard gate on community submission; it is now diagnostic-only
  (v0.2.264–265).

---

## [0.2.254–0.2.259] — 2026-04-xx

### Added
- v1.0 community schema reset: new submission parquet schema with all required
  v1.0 fields; old submissions are treated as legacy (v0.2.254).
- Raw QC file sync to Hive mirror on ingest completion (v0.2.255).
- Auto-inject asset hashes into community submissions at submit time (v0.2.256).
- Time-stratified backlog sampler — selects representative runs across the
  instrument's date range for bulk re-search (v0.2.257).
- Writable asset cache with loud failure messages when the cache directory is
  not writable (v0.2.259).

---

## [0.2.238–0.2.253] — 2026-04-xx

### Added
- `stan setup` auto-verifies instrument config after interactive setup (v0.2.230).
- `stan list-stale` audit command — lists runs that predate a given version and
  lack the full v1.0 metadata complement (v0.2.220).
- `stan_version` column on the `runs` table — every row now records the STAN
  version that ingested it (v0.2.219).
- Column flow + cIRT borrow: LC column metadata flows from `instruments.yml`
  through to community submissions; missing cIRT panels borrow from sibling
  instruments in the same family (v0.2.223).
- `--force-auto` flag on `stan derive-cirt-panel` (v0.2.226).
- Screencap remote actions — `screencap_install`, `screencap_list_windows`,
  `sync_now`, `multi-window screencap`, `capture_all` (v0.2.242–252).
- Atomic DB sync with rolling backups: the SQLite file is written atomically
  (write to `.tmp`, rename) to prevent corrupt mid-write snapshots (v0.2.243).
- Five backfill remote actions via the fleet API (v0.2.241).
- `v1_prep` remote action: runs the full backfill sequence in one command from
  the fleet API (v0.2.238).
- v1.0 runbook (`docs/V1_RUNBOOK.md`) and `stan submit-all --force` flag (v0.2.237).
- Watcher crash visibility: fatal watcher exceptions now write a `failures/`
  entry to the Hive mirror rather than silently dying (v0.2.235).
- Windows keep-awake: prevents the instrument PC from sleeping while the watcher
  is active (v0.2.253).

### Fixed
- Instrument model resolution unified to a single code path; `runs` and
  `sample_health` tables no longer write `"auto"` as the instrument name
  (v0.2.229–234).
- cIRT CV is now diagnostic only, not a filter that blocks ingest (v0.2.224).
- `backfill-metrics` reads column metadata from YAML rather than expecting it in
  the raw file (v0.2.225).
- Lumos run-resolution and watcher restart after Hive pipeline failures (v0.2.236).

---

## [0.2.217–0.2.219] — 2026-04-10 (session sweep)

### Added
- Bruker method XML parser for SPD extraction — reads `submethods.xml` (UTF-8)
  and `SampleInfo.xml` (UTF-16) to get the operator-selected HyStar method name,
  which is authoritative over TDF metadata and filename heuristics.
- DIA-NN output filename sanitiser to handle non-ASCII and path-length edge cases.
- `/api/update` endpoint on the dashboard for remote version-check and self-update.
- HF Dataset backfill for runs submitted before `stan_version` was tracked.
- `stan test --extract` command for per-field extraction smoke tests (v0.2.217).

### Fixed
- SPD resolution chain now mirrors the watcher chain; NULL SPD rows that had
  SPD tokens in their filenames were being missed (v0.2.218–275 series).

---

*Entries above v0.2.217 are reconstructed from `git log` commit messages.
Earlier history predates this changelog and is not included.*

[Unreleased]: https://github.com/bsphinney/stan/compare/v0.2.376...HEAD
[0.2.376]: https://github.com/bsphinney/stan/compare/v0.2.375...v0.2.376
[0.2.375]: https://github.com/bsphinney/stan/compare/v0.2.374...v0.2.375
[0.2.374]: https://github.com/bsphinney/stan/compare/v0.2.373...v0.2.374
[0.2.371]: https://github.com/bsphinney/stan/compare/v0.2.370...v0.2.371
[0.2.367]: https://github.com/bsphinney/stan/compare/v0.2.364...v0.2.367
[0.2.363]: https://github.com/bsphinney/stan/compare/v0.2.359...v0.2.363
[0.2.359]: https://github.com/bsphinney/stan/compare/v0.2.357...v0.2.359
[0.2.357]: https://github.com/bsphinney/stan/compare/v0.2.355...v0.2.357
[0.2.355]: https://github.com/bsphinney/stan/compare/v0.2.348...v0.2.355
[0.2.348]: https://github.com/bsphinney/stan/compare/v0.2.328...v0.2.348
[0.2.328]: https://github.com/bsphinney/stan/compare/v0.2.317...v0.2.328
[0.2.317]: https://github.com/bsphinney/stan/compare/v0.2.313...v0.2.317
[0.2.305]: https://github.com/bsphinney/stan/compare/v0.2.294...v0.2.313
[0.2.294]: https://github.com/bsphinney/stan/compare/v0.2.282...v0.2.294
[0.2.282]: https://github.com/bsphinney/stan/compare/v0.2.268...v0.2.282
[0.2.268]: https://github.com/bsphinney/stan/compare/v0.2.254...v0.2.268
[0.2.254]: https://github.com/bsphinney/stan/compare/v0.2.238...v0.2.254
[0.2.238]: https://github.com/bsphinney/stan/compare/v0.2.217...v0.2.238
