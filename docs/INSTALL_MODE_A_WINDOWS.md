# Mode A — STAN on the instrument PC (Windows)

> Read [`INSTALL_FOR_AGENTS.md`](../INSTALL_FOR_AGENTS.md) first: it chooses the mode and holds
> the rules for every install. Modes [C](INSTALL_MODE_C_HPC.md) and [B](INSTALL_MODE_B_LINUX.md) are preferred.

> [!WARNING]
> **Not recommended.** Running searches on the acquisition PC has frozen
> UC Davis's timsTOF mid-run, and a stalled acquisition can cost you the run
> or the sample. STAN holds each DIA-NN and Sage search to
> `max(2, cores/2)` threads. The optional Bruker 4DFF feature finder, the
> per-run PEG/drift scan and the backfill commands are not capped, and each
> watch folder can run its own search at the same time. If you have a separate Linux box
> (**Mode B**) or a SLURM cluster (**Mode C**), use that instead. UC Davis
> runs Mode C, and its instrument PCs only acquire.

These steps are written for an AI agent working in Windows PowerShell 5.1
on the instrument PC. Run them as the instrument's normal Windows user, not
as Administrator, because STAN installs into that user's profile. Do the
steps in order, and run each **Check** before you move on. The reference
behind every step (config keys, sharing, load, network, troubleshooting) is
[`docs/INSTALL_REGRESSION_CHECKLIST.md`](INSTALL_REGRESSION_CHECKLIST.md).

**Ask the human first.** Do not guess these answers:

| Ask | Why it matters |
|---|---|
| Which instruments (Bruker `.d` or Thermo `.raw`), and which folder does each one write to? | You need one `instruments.yml` block per folder. |
| Will this PC acquire while STAN runs? | If yes, follow the [load controls](INSTALL_REGRESSION_CHECKLIST.md#6-load-on-an-acquiring-pc). |
| Do you accept the DIA-NN license? It is free for academic and non-profit use; commercial use needs a paid license. | DIA-NN runs every DIA search. |
| Should STAN share with the community benchmark or the PEG board, and may it send error reports? | Each option sends data off-site. Error reports are off unless `community.yml` sets `error_telemetry: true`. See [sharing](INSTALL_REGRESSION_CHECKLIST.md#7-sharing-data-off-site). |

**0. Prepare the PowerShell session.** Run this in every new window. It
turns on TLS 1.2 so GitHub downloads work, and turns off the progress bar,
which makes large downloads very slow on PowerShell 5.1.

```powershell
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$ProgressPreference = 'SilentlyContinue'
$S = "$env:USERPROFILE\STAN"    # holds config, database, logs, venv and tools
```

**1. Install Python 3.12.** Python 3.10, 3.11 and 3.12 all work. Do not use
3.13 or newer: the Bruker PEG extra needs `numpy<2`, which has no wheels for
3.13+. If `py -3.12 --version` already works, run
`$Py = py -3.12 -c "import sys; print(sys.executable)"` and skip the download.

```powershell
Invoke-WebRequest https://www.python.org/ftp/python/3.12.4/python-3.12.4-amd64.exe -OutFile "$env:TEMP\python-3.12.4-amd64.exe" -UseBasicParsing
Start-Process "$env:TEMP\python-3.12.4-amd64.exe" -ArgumentList '/passive', 'InstallAllUsers=0', 'PrependPath=0', 'Include_test=0' -Wait
$Py = "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe"
```

**Check:** `& $Py --version` prints `Python 3.12.x`.

**2. Install STAN into its own venv** with the extra that matches your
vendor:

| Extra | Use for | Adds |
|---|---|---|
| `peg` | Bruker | PEG and DIA-window drift (`alphatims<1.0.9`, `numpy<2`, `pandas<3`) |
| `thermo` | Thermo | PEG and a fast TIC (`fisher_py`, which needs .NET through pythonnet) |
| `full` | Both vendors | Both of the above |

```powershell
& $Py -m venv "$S\venv"
& "$S\venv\Scripts\python.exe" -m pip install --upgrade pip
& "$S\venv\Scripts\python.exe" -m pip install "stan-proteomics[peg] @ https://github.com/bsphinney/stan/archive/refs/heads/main.zip"
$Stan = "$S\venv\Scripts\stan.exe"
$p = [Environment]::GetEnvironmentVariable('Path', 'User')
if (($p -split ';') -notcontains "$S\venv\Scripts") { [Environment]::SetEnvironmentVariable('Path', "$p;$S\venv\Scripts", 'User') }
```

This installs the current `main` branch. For pinning, see
[updating](INSTALL_REGRESSION_CHECKLIST.md#11-updating-pinning-uninstalling).
The last two lines put `stan` on the user `PATH` for new windows.

**Check:** `& $Stan version` prints `STAN v<version>`, and the version matches
`version` in [`pyproject.toml`](../pyproject.toml) on `main`. `& $Stan doctor`
should list alphatims 1.0.8, numpy 1.26.x and pandas 2.x (`peg`), or
fisher_py (`thermo`). There is no `stan --version`.

**3. Install the search engines at the pinned versions.** The community
benchmark accepts only DIA-NN 2.3.x, and runs made with any 2.3.x (2.3.0,
2.3.1 or 2.3.2) are asset-verified. The lines below install 2.3.0, the exact
pin; upstream labels its 2.3.0 Windows build "Preview". The 2.3.2 that the
one-click installer puts in is equally good for the benchmark: if it is
already here, you can skip the first two lines (the DIA-NN download and
install) and use its `DiaNN.exe` below. Sage is pinned at 0.14.7.

Install DIA-NN only after the human has accepted its license. The MSI may
show a UAC prompt, which a human must approve.

```powershell
Invoke-WebRequest https://github.com/vdemichev/DiaNN/releases/download/2.0/DIA-NN-2.3.0-Academia-Preview.msi -OutFile "$env:TEMP\DIA-NN-2.3.0.msi" -UseBasicParsing
Start-Process msiexec.exe -ArgumentList '/i', "`"$env:TEMP\DIA-NN-2.3.0.msi`"", '/passive', '/norestart' -Wait
Get-ChildItem 'C:\DIA-NN', 'C:\Program Files\DIA-NN' -Recurse -Filter DiaNN.exe -ErrorAction SilentlyContinue | Select-Object -ExpandProperty FullName

Invoke-WebRequest https://github.com/lazear/sage/releases/download/v0.14.7/sage-v0.14.7-x86_64-pc-windows-msvc.zip -OutFile "$env:TEMP\sage-v0.14.7.zip" -UseBasicParsing
Expand-Archive "$env:TEMP\sage-v0.14.7.zip" -DestinationPath "$S\tools\sage" -Force
```

Put that DIA-NN 2.3.x folder first on the user `PATH`, ahead of any other DIA-NN
(the one-click installer, if it ran, put its own DIA-NN first). For DDA runs, community
submission reads the version of the first `diann` on `PATH`, not
`diann_path`.

```powershell
$Diann = '<the DiaNN.exe path printed above>'
$d = Split-Path $Diann
$p = [Environment]::GetEnvironmentVariable('Path', 'User')
$rest = @(($p -split ';') | Where-Object { $_ -and ($_ -ne $d) })
[Environment]::SetEnvironmentVariable('Path', ((@($d) + $rest) -join ';'), 'User')
```

**Check:**

- `& $Diann` (no arguments) prints a header containing `DIA-NN 2.3.0`
  (`DIA-NN 2.3.2` if you kept the one-click installer's).
- In a new PowerShell window, the first line of `where.exe diann` is that
  same `DiaNN.exe`.
- `& "$S\tools\sage\sage-v0.14.7-x86_64-pc-windows-msvc\sage.exe" --version`
  prints `sage 0.14.6`. The v0.14.7 release binary still carries the old
  version string.
- **Thermo only.** ThermoRawFileParser 1.4.5 downloads itself on the first
  `.raw`, and STAN uses it to tell DIA from DDA on every `.raw`. Fetch it now
  so that a download failure shows up here:
  `& "$S\venv\Scripts\python.exe" -c "from stan.tools.trfp import ensure_installed; print(ensure_installed())"`
  prints a path that ends in `ThermoRawFileParser.exe`.

**4. Download the spectral library and FASTA.** Nothing downloads a library
for the watcher, so without these files every DIA search fails. Put them
where `stan baseline` also looks:

```powershell
New-Item -ItemType Directory -Force "$S\community_assets" | Out-Null
foreach ($f in 'human_hela_202604.fasta', 'hela_timstof_202604.parquet') {   # Thermo: hela_orbitrap_202604.parquet
    Invoke-WebRequest "https://github.com/bsphinney/stan/releases/download/v0.1.0-assets/$f" -OutFile "$S\community_assets\$f" -UseBasicParsing
}
Get-FileHash "$S\community_assets\*" -Algorithm MD5
```

**Check:** the MD5 of each file matches. `Get-FileHash` prints them in upper
case.

| File | MD5 |
|---|---|
| FASTA | `8de1d9bd0a052b175f88f66f82500d92` |
| timsTOF library | `ad72bfb2730644c69147ba8f34bfe982` |
| Orbitrap library | `ac84e40f5b2f23e1286f28a7baeccec2` |

**5. Write the config.** On Windows the live config is
`%USERPROFILE%\STAN\instruments.yml`. Write one block per watch folder.
Save the file as ASCII or as UTF-8 without a BOM: Python on Windows reads it
with the system code page, so a BOM or UTF-16 file (the PowerShell 5.1
`Out-File` default) will not parse. From PowerShell, use
`Set-Content -Encoding ASCII`. Put single quotes around Windows paths.
Do not run the `stan setup` wizard for the human: it asks about community
sharing, email and error reports, which are theirs to answer. `stan init` is
not needed. It only creates config files that are missing, and asks one
fleet-sync question whose default, `3` (None), is right for every lab
outside UC Davis.

```yaml
instruments:
- name: timsTOF HT             # stable label; runs are stored under it
  vendor: bruker               # bruker | thermo
  watch_dir: 'D:\Data'         # watched recursively
  extensions: ['.d']           # ['.raw'] for Thermo
  stable_secs: 60              # 30 for Thermo
  enabled: true                # without this the watcher skips the block
  qc_only: true                # search only names that match the HeLa/QC pattern
  output_dir: 'C:\Users\<user>\STAN\qc_output\timsTOF_HT'   # one folder per instrument
  lib_path: 'C:\Users\<user>\STAN\community_assets\hela_timstof_202604.parquet'
  fasta_path: 'C:\Users\<user>\STAN\community_assets\human_hela_202604.fasta'
  diann_path: '<the DiaNN.exe path step 3 printed>'
  sage_path: 'C:\Users\<user>\STAN\tools\sage\sage-v0.14.7-x86_64-pc-windows-msvc\sage.exe'
  startup_catchup_days: 0      # default 30: the first start searches 30 days of old QC files
  hela_amount_ng: 50           # your usual amount; a file name that states one (50ng, 1ug) wins
  # lc_flow: nano              # non-Evosep LC only: nano | capillary | micro (stan add-watch --lc-flow)
```

`stan add-watch <dir> --vendor bruker --name "<label>" -y` writes the keys
from `name` to `output_dir`, plus `lc_flow` with `--lc-flow nano|capillary|micro`
(its `output_dir` is
`%USERPROFILE%\STAN\qc_output\<label>`, with spaces turned into `_`). Add
every key from `lib_path` down by hand. If the one-click installer ran, its
`%USERPROFILE%\.stan\instruments.yml` is the only one; the first `add-watch`
copies it into `$S\instruments.yml` and writes there from then on.
Error reports are off unless `community.yml` sets `error_telemetry: true`.
Only if the human agreed to them, also create `$S\community.yml` containing
that line. Every key is
explained in [instruments.yml keys](INSTALL_REGRESSION_CHECKLIST.md#3-instrumentsyml-keys).

**Check:** `& $Stan list-watch` shows each folder with a tick under
*Exists* and *Enabled*, and its extension under *Extensions*. Then run:

```powershell
& "$S\venv\Scripts\python.exe" -c "from stan.config import load_instruments; [print(i.get('name'), i.get('enabled'), i.get('vendor'), i.get('extensions'), i.get('output_dir')) for i in load_instruments()[1]]"
```

It prints `True`, a vendor, an extension list and an output folder for
every block.

**6. Start STAN.** `stan.bat` is the supervisor. It starts the dashboard,
runs `stan watch`, and restarts the watcher 5 s after it exits. On every
launch it also upgrades STAN from `main`: extras you installed stay
installed, and DIA-NN and Sage are never touched.

```powershell
Invoke-WebRequest https://raw.githubusercontent.com/bsphinney/stan/main/stan.bat -OutFile "$S\stan.bat" -UseBasicParsing
Start-Process "$S\stan.bat" -WorkingDirectory $S
```

**Check:** wait 1–2 minutes for the launch-time upgrade to finish. Then:

- `Invoke-RestMethod http://127.0.0.1:8421/api/version` returns the version.
- `Get-ChildItem "$S\logs\watch_[0-9]*.log" | Sort-Object LastWriteTime | Select-Object -Last 1 | Select-String 'Active watchers'`
  shows `Active watchers: N`, where N is your number of blocks. `0` means a
  block is missing `enabled: true`.

Tell the human to open <http://localhost:8421> in Chrome or Edge, not
Internet Explorer. To start STAN at logon, put a shortcut to `stan.bat` in
`shell:startup`.

**7. Confirm the first QC run.** Wait for the next QC injection, or copy a
recent QC `.raw` or `.d` into the watch folder. STAN searches only file names that
match the QC pattern (for example `HeLa` or `QC`; change it with
`qc_pattern`). Copy the file; do not
move it. A move within one drive is a rename, which the watcher does not see.

**Check:** `& $Stan watch-status --days 1` shows the file as matched and in
`runs`, and the run appears on the dashboard. `& $Stan test --n 1` lists
which fields were filled. The DIA-NN log is
`<output_dir>\<run name>\diann.log`.

**8. Optional steps. Do these only after the human says yes:**

- [community benchmark and PEG-board sharing](INSTALL_REGRESSION_CHECKLIST.md#7-sharing-data-off-site)
- [QC gating thresholds](INSTALL_REGRESSION_CHECKLIST.md#8-qc-gating-thresholdsyml). None ship, so every run is gated PASS.
- The Bruker 4DFF ion cloud (`stan install-4dff`). Do not install it on a PC
  that acquires: see [load](INSTALL_REGRESSION_CHECKLIST.md#6-load-on-an-acquiring-pc).

## One-click install (for a person at the keyboard)

Save [`stan.bat`](https://raw.githubusercontent.com/bsphinney/stan/main/stan.bat)
and double-click it. On a PC with no STAN it looks for
[`install-stan.bat`](https://raw.githubusercontent.com/bsphinney/stan/main/install-stan.bat)
next to itself and then in `Downloads`, and if neither has it, downloads it
from GitHub next to itself. The installer then:

1. asks the operator to type `yes` to accept the DIA-NN license;
2. uses any Python 3.10 or newer it finds (including 3.13), or installs 3.12.4;
3. pip-installs `main` into `%USERPROFILE%\STAN\venv` with **no extras**;
4. keeps a DIA-NN 2.3.x already installed (2.3.0 if there is one, else the
   newest), or else installs DIA-NN 2.3.2, refusing the download unless its
   sha256 matches a pinned value. The benchmark accepts any 2.3.x and marks
   2.3.2 rows asset-verified just like 2.3.0 rows. It puts that DIA-NN's
   folder first on the user `PATH`;
5. installs Sage v0.14.7 the same way (sha256-checked) into
   `%USERPROFILE%\STAN\tools\sage\`, unless that exact binary is already on
   `PATH` or there, and puts it first on the user `PATH`;
6. offers `stan setup`.

A one-click install is not finished. Afterwards, do steps 2 (add the extra),
3 (its checks; installing DIA-NN 2.3.0 is optional, because the installer's
2.3.x is equally good for the benchmark and its Sage is already the pinned
one), 4 and 5 above. The full list of what the scripts do, and
their known defects, is in
[what the Windows scripts do](INSTALL_REGRESSION_CHECKLIST.md#1-what-the-windows-scripts-do).
Never run `update-stan.bat` on a PC that acquires, or while `stan.bat` is
running. It kills every `stan.exe`, relaunches the watcher and dashboard, and
starts a multi-hour backfill chain.

## Not on Windows

Instrument PCs run Windows, so Mode A is Windows-only. A Linux machine that
processes raws is [Mode B](INSTALL_MODE_B_LINUX.md). A Mac cannot process
raws: DIA-NN has no macOS build, and ThermoRawFileParser refuses to run on
macOS. A Mac can still run `stan dashboard`. To develop STAN, use
`pip install -e ".[dev,full]"` in a clone, on Python 3.10–3.12. `dev`
installs only the test tooling (pytest, ruff, mypy), not the runtime extras.

