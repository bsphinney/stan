"""ThermoRawFileParser management — auto-download, cache, and run.

TRFP extracts metadata and converts Thermo .raw files. STAN uses it for:
  - Acquisition date extraction (mode detection, timestamping)
  - DIA/DDA mode auto-detection from scan filter strings
  - mzML conversion for Sage DDA searches (Thermo only)

On first use, STAN downloads the correct TRFP build for the OS to
~/.stan/tools/ThermoRawFileParser/ and caches it. Subsequent calls
use the cached binary.

License: ThermoRawFileParser is Apache 2.0 (CompOmics / Ghent University).
"""

from __future__ import annotations

import io
import json
import logging
import platform
import re
import shutil
import subprocess
import zipfile
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)

# GitHub releases. Two pins:
#   Windows: v1.4.5 — last .NET-Framework build. ~3.6 MB zip,
#       standalone EXE that runs on every Windows since 7 without
#       any runtime install. v0.2.303 root-caused: v.2.0.0-dev's
#       Windows EXE is a 152 KB .NET-8 launcher that needs the .NET 8
#       runtime to be pre-installed; Thermo instrument PCs ship with
#       .NET Framework 4.x and the launcher fails with
#       ERROR_INVALID_DATA (0x8007000C) on every mode-detect call —
#       the Lumos lost weeks of ingests to exactly this.
#   Linux/Hive: v.2.0.0-dev's net8 DLL — Hive has the dotnet-core-sdk
#       module loaded, the new build performs better and supports
#       newer .raw firmware. Keeping the version diverged is OK
#       because TRFP's mzML output is byte-identical across versions
#       for the modes STAN uses.
TRFP_VERSION_WIN = "v1.4.5"
TRFP_VERSION_LINUX = "v.2.0.0-dev"
TRFP_BASE_URL_TEMPLATE = (
    "https://github.com/CompOmics/ThermoRawFileParser/releases/download/{ver}"
)

# Back-compat for any caller that imports TRFP_VERSION directly.
TRFP_VERSION = TRFP_VERSION_WIN

# OS → zip filename + how to run. Note v1.4.5's zip filename omits the
# platform suffix (single platform-agnostic .NET-Framework build);
# v.2.0.0-dev splits into per-platform zips.
_VARIANTS = {
    "Windows": {
        "zip": "ThermoRawFileParser1.4.5.zip",
        "version": TRFP_VERSION_WIN,
        "exe": "ThermoRawFileParser.exe",
        "needs_dotnet": False,
    },
    "Linux": {
        "zip": f"ThermoRawFileParser-{TRFP_VERSION_LINUX}-net8.zip",
        "version": TRFP_VERSION_LINUX,
        "exe": "ThermoRawFileParser.dll",
        "needs_dotnet": True,
    },
}


def _tools_dir() -> Path:
    """~/.stan/tools/ThermoRawFileParser/"""
    from stan.config import get_user_config_dir

    d = get_user_config_dir() / "tools" / "ThermoRawFileParser"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _variant() -> dict:
    system = platform.system()
    if system not in _VARIANTS:
        raise RuntimeError(
            f"ThermoRawFileParser is not available on {system}. "
            "Thermo .raw files can only be processed on Windows or Linux."
        )
    return _VARIANTS[system]


def is_installed() -> bool:
    """Check if TRFP is already cached locally."""
    v = _variant()
    return (_tools_dir() / v["exe"]).exists()


def ensure_installed() -> Path:
    """Download TRFP if not already cached. Returns path to the executable/DLL."""
    v = _variant()
    exe_path = _tools_dir() / v["exe"]

    if exe_path.exists():
        return exe_path

    url = f"{TRFP_BASE_URL_TEMPLATE.format(ver=v['version'])}/{v['zip']}"
    logger.info("Downloading ThermoRawFileParser from %s", url)

    import urllib.request

    try:
        req = urllib.request.Request(url, headers={"User-Agent": "STAN"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = resp.read()
    except Exception as e:
        raise RuntimeError(
            f"Failed to download ThermoRawFileParser: {e}\n"
            f"URL: {url}\n"
            "Check your internet connection, or download manually and place in:\n"
            f"  {_tools_dir()}"
        ) from e

    # Extract zip
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        zf.extractall(_tools_dir())

    if not exe_path.exists():
        raise RuntimeError(
            f"Downloaded and extracted TRFP but {v['exe']} not found in {_tools_dir()}"
        )

    # Make executable on Linux
    if platform.system() != "Windows":
        exe_path.chmod(0o755)

    logger.info("ThermoRawFileParser installed at %s", exe_path)
    return exe_path


def _find_dotnet() -> str:
    """Find the dotnet binary (Linux only)."""
    # Check PATH first
    dotnet = shutil.which("dotnet")
    if dotnet:
        return dotnet

    # Common HPC module locations
    common = [
        "/usr/bin/dotnet",
        "/usr/local/bin/dotnet",
        "/opt/dotnet/dotnet",
    ]
    for p in common:
        if Path(p).exists():
            return p

    raise RuntimeError(
        "dotnet not found. On HPC, try: module load dotnet-core-sdk\n"
        "On Ubuntu/Debian: sudo apt install dotnet-sdk-8.0"
    )


def _build_command(exe_path: Path) -> list[str]:
    """Build the base command (dotnet DLL on Linux, exe on Windows)."""
    v = _variant()
    if v["needs_dotnet"]:
        dotnet = _find_dotnet()
        return [dotnet, str(exe_path)]
    else:
        return [str(exe_path)]


def run_trfp(
    raw_path: Path,
    output_dir: Path | None = None,
    metadata_only: bool = False,
    convert_mzml: bool = False,
    timeout: int = 300,
) -> subprocess.CompletedProcess:
    """Run ThermoRawFileParser on a .raw file.

    Args:
        raw_path: Path to the .raw file.
        output_dir: Directory for output files. Defaults to a temp dir.
        metadata_only: If True, extract metadata JSON only (no spectra, fast).
        convert_mzml: If True, convert to indexed mzML.
        timeout: Subprocess timeout in seconds.

    Returns:
        CompletedProcess with stdout/stderr.
    """
    exe = ensure_installed()
    cmd = _build_command(exe)

    if output_dir is None:
        import tempfile

        output_dir = Path(tempfile.mkdtemp(prefix="stan_trfp_"))
    output_dir.mkdir(parents=True, exist_ok=True)

    cmd += [f"-i={raw_path}"]

    if metadata_only:
        cmd += ["-m=0", "-f=4", f"-o={output_dir}/"]
    elif convert_mzml:
        cmd += ["-f=2", "-m=0", f"-o={output_dir}/"]
    else:
        cmd += [f"-o={output_dir}/"]

    return subprocess.run(
        cmd, capture_output=True, text=True, timeout=timeout, check=False
    )


def extract_metadata(raw_path: Path) -> dict:
    """Extract metadata from a .raw file. Returns a dict with parsed fields.

    Keys:
        creation_date: ISO 8601 datetime string
        instrument_model: str
        instrument_serial: str
        software_version: str
    """
    import tempfile

    out_dir = Path(tempfile.mkdtemp(prefix="stan_meta_"))
    result = run_trfp(raw_path, output_dir=out_dir, metadata_only=True)

    meta_file = out_dir / f"{raw_path.stem}-metadata.json"
    if not meta_file.exists():
        logger.warning("TRFP metadata not produced for %s: %s", raw_path, result.stderr)
        return {}

    try:
        raw_meta = json.loads(meta_file.read_text())
    except json.JSONDecodeError:
        return {}
    finally:
        shutil.rmtree(out_dir, ignore_errors=True)

    parsed: dict = {}

    # Extract from FileProperties
    for prop in raw_meta.get("FileProperties", []):
        name = prop.get("name", "")
        value = prop.get("value", "")
        if "Creation Date" in name and value:
            try:
                dt = datetime.strptime(value, "%m/%d/%Y %H:%M:%S")
                parsed["creation_date"] = dt.isoformat(timespec="seconds")
            except ValueError:
                parsed["creation_date"] = value

    # Extract from InstrumentProperties
    for prop in raw_meta.get("InstrumentProperties", []):
        name = prop.get("name", "")
        value = prop.get("value", "")
        if "instrument model" in name.lower():
            parsed["instrument_model"] = value
        elif "serial number" in name.lower():
            parsed["instrument_serial"] = value
        elif "software version" in name.lower():
            parsed["software_version"] = value

    # Extract MS scan counts and compute DIA window size
    ms1_count = ms2_count = 0
    ms_min_mz = ms_max_mz = 0.0
    ms_data = raw_meta.get("MsData", [])
    if isinstance(ms_data, list):
        for item in ms_data:
            name = item.get("name", "")
            value = item.get("value", "")
            if "Number of MS1" in name:
                ms1_count = int(value) if value else 0
            elif "Number of MS2" in name:
                ms2_count = int(value) if value else 0
            elif "MS min MZ" in name:
                ms_min_mz = float(value) if value else 0
            elif "MS max MZ" in name:
                ms_max_mz = float(value) if value else 0

    parsed["n_ms1_scans"] = ms1_count
    parsed["n_ms2_scans"] = ms2_count

    # Compute DIA window size from scan counts + m/z range
    # DIA: each cycle has 1 MS1 + N MS2 windows. N = ms2/ms1.
    # Window width ≈ (ms2_max_mz - ms2_min_mz) / N
    if ms1_count > 0 and ms2_count > 0 and ms_max_mz > ms_min_mz:
        windows_per_cycle = ms2_count / ms1_count
        mz_range = ms_max_mz - ms_min_mz
        if windows_per_cycle > 1:
            # This is the center-to-center SPACING, not the isolation width.
            # For non-overlapping windows (Lumos w22) these are ~equal.
            # For overlapping windows (Astral 3Th) the spacing is larger
            # than the isolation width. Use dia_isolation_width_th for the
            # real width; this is just a derived stat.
            computed_spacing = round(mz_range / windows_per_cycle, 1)
            parsed["dia_windows_per_cycle"] = round(windows_per_cycle)
            parsed["dia_window_spacing_da"] = computed_spacing
            parsed["dia_mz_range"] = f"{ms_min_mz:.0f}-{ms_max_mz:.0f}"

    # Parse the REAL isolation width from the method name and/or filename.
    # This is more reliable than computing from scan counts because:
    #  - Astral uses overlapping windows (3 Th isolation, 9 Da spacing)
    #  - The method name encodes the actual quadrupole isolation width
    #  - The filename often does too (e.g. _3Th, _4Th, _w22)
    import re

    for prop in raw_meta.get("SampleData", []):
        name = prop.get("name", "")
        value = prop.get("value", "")
        if "method" in name.lower() and value:
            parsed["acquisition_method"] = value
            # Look for NTh (isolation width in Th/Da — Astral convention)
            m = re.search(r"[_\-](\d+)[Tt]h", value)
            if m:
                parsed["dia_isolation_width_th"] = int(m.group(1))
            # Look for wNN (window width in Da — Lumos/Exploris convention)
            m = re.search(r"[wW](\d+)", value)
            if m:
                parsed["dia_isolation_width_th"] = parsed.get("dia_isolation_width_th") or int(m.group(1))
            # Look for DIA/DDA
            if "dia" in value.lower():
                parsed["acquisition_mode"] = "dia"
            elif "dda" in value.lower():
                parsed["acquisition_mode"] = "dda"

    # Check scan filters or isolation m/z for DIA vs DDA.
    # DIA: MS2 scans have fixed, repeating isolation windows → few unique m/z values
    # DDA: MS2 scans have data-dependent precursor selection → many unique m/z values
    if "acquisition_mode" not in parsed:
        scans = raw_meta.get("Scans", raw_meta.get("scans", []))
        if scans:
            # Method 1: check for 'd' flag in scan filters (most reliable)
            ms2_filters = []
            for scan in scans:
                filt = scan.get("ScanFilter", scan.get("scanFilter", ""))
                if filt and "ms2" in filt.lower():
                    ms2_filters.append(filt)

            if ms2_filters:
                # The 'd' flag before "Full ms2" means data-dependent
                dda_count = sum(1 for f in ms2_filters if " d " in f)
                if dda_count > len(ms2_filters) * 0.5:
                    parsed["acquisition_mode"] = "dda"
                    logger.info("Mode from scan filter 'd' flag: DDA for %s", raw_path.name)
                elif dda_count == 0:
                    parsed["acquisition_mode"] = "dia"
                    logger.info("Mode from scan filter (no 'd' flag): DIA for %s", raw_path.name)

        # Method 2: check isolation m/z uniqueness from scan data
        if "acquisition_mode" not in parsed and scans:
            iso_mzs = []
            for scan in scans[:500]:  # sample first 500 scans
                mz = scan.get("IsolationMz", scan.get("isolationMz", scan.get("precursorMz")))
                ms_level = scan.get("MsLevel", scan.get("msLevel", 0))
                if mz and ms_level == 2:
                    iso_mzs.append(round(float(mz), 1))

            if len(iso_mzs) > 20:
                unique_mzs = len(set(iso_mzs))
                total_mzs = len(iso_mzs)
                uniqueness_ratio = unique_mzs / total_mzs

                if uniqueness_ratio < 0.15:
                    # Very few unique values — DIA (same windows repeat)
                    parsed["acquisition_mode"] = "dia"
                    logger.info(
                        "Mode from isolation m/z: DIA (%d unique / %d total = %.0f%%) for %s",
                        unique_mzs, total_mzs, uniqueness_ratio * 100, raw_path.name,
                    )
                elif uniqueness_ratio > 0.5:
                    # Many unique values — DDA (each precursor different)
                    parsed["acquisition_mode"] = "dda"
                    logger.info(
                        "Mode from isolation m/z: DDA (%d unique / %d total = %.0f%%) for %s",
                        unique_mzs, total_mzs, uniqueness_ratio * 100, raw_path.name,
                    )

    # Fallback mode detection from MS1/MS2 scan ratio when method name doesn't help.
    # DIA typically has 10+ windows per cycle. DDA top-N is usually 5-20.
    # The ratio alone can't distinguish them reliably (top-8 DDA ≈ 8-window DIA).
    # Only classify as DIA if the ratio is high enough that DDA is unlikely (>15).
    # Low ratios are left as UNKNOWN for folder/filename fallback to handle.
    if "acquisition_mode" not in parsed and ms1_count > 10 and ms2_count > 0:
        ratio = ms2_count / ms1_count
        if ratio >= 15:
            # Very high ratio — almost certainly DIA (top-N DDA rarely exceeds 15)
            parsed["acquisition_mode"] = "dia"
            logger.info(
                "Mode from scan ratio: DIA (MS2/MS1=%.1f, ~%d windows/cycle)",
                ratio, round(ratio),
            )
        else:
            # Ambiguous ratio — don't guess, leave for folder/filename check
            logger.info(
                "Scan ratio ambiguous (MS2/MS1=%.1f) — leaving mode unset for %s",
                ratio, raw_path.name,
            )

    # Also check the raw filename for window info (backup if method name is absent)
    if "dia_isolation_width_th" not in parsed:
        raw_name = str(raw_path.name)
        m = re.search(r"[_\-](\d+)[Tt]h", raw_name)
        if m:
            parsed["dia_isolation_width_th"] = int(m.group(1))
        else:
            m = re.search(r"[wW](\d+)", raw_name)
            if m:
                parsed["dia_isolation_width_th"] = int(m.group(1))

    # Expected runtime (gradient length in minutes)
    for prop in raw_meta.get("ScanSettings", []):
        name = prop.get("name", "")
        value = prop.get("value", "")
        if "expected runtime" in name.lower() and value:
            try:
                parsed["gradient_length_min"] = int(float(value))
            except ValueError:
                pass

    # Extract LC system from embedded binary strings in the .raw file.
    # Thermo .raw files embed the full Chromeleon/Xcalibur instrument method
    # as XML inside the binary. The DriverId values identify the LC components.
    # This is faster than TRFP and works without .NET — just scan the binary.
    lc_info = _extract_lc_from_raw_binary(raw_path)
    parsed.update(lc_info)

    return parsed


# Known LC driver ID → human-readable name mappings
_LC_DRIVERS = {
    "Dionex.PumpNCS3500RS": "Dionex NCS-3500RS (nano/cap pump)",
    "Dionex.PumpHPG3400RS": "Dionex HPG-3400RS (high-pressure gradient)",
    "Dionex.PumpLPG3400RS": "Dionex LPG-3400RS (low-pressure gradient)",
    "Dionex.PumpDGP3600RS": "Dionex DGP-3600RS (dual gradient)",
    "Dionex.ChromatographySystem": "Dionex UltiMate 3000",
    "Thermo.Vanquish.Neo": "Thermo Vanquish Neo",
    "Thermo.Vanquish.Horizon": "Thermo Vanquish Horizon",
    "Thermo.Vanquish.Flex": "Thermo Vanquish Flex",
    "Thermo.EasyNLC": "Thermo Easy-nLC",
    "Thermo.EasyNLC1200": "Thermo Easy-nLC 1200",
    "WPS-3000": "Dionex WPS-3000 (Well Plate Sampler)",
    "Dionex.WPS3000": "Dionex WPS-3000 (Well Plate Sampler)",
    "Dionex.VWD3400RS": "Dionex VWD-3400RS (UV detector)",
    "Dionex.DAD3000RS": "Dionex DAD-3000RS (diode array)",
    "Evosep": "Evosep One",
}


# detect_lc_system and detect_lc_model both read the LC from the same raw
# file at ingest; `strings` over a ~1 GB .raw takes seconds, so the answer is
# kept per (path, size, mtime) for the life of the process. Only a scan that
# found something is kept: an empty answer may be a timeout or a read error,
# and caching it would hide the LC from every later call.
_LC_BINARY_CACHE: dict[tuple[str, int, float], dict] = {}
_LC_BINARY_CACHE_MAX = 64


def _extract_lc_from_raw_binary(raw_path: Path) -> dict:
    """Memoised :func:`_scan_lc_from_raw_binary` (see there)."""
    try:
        st = Path(raw_path).stat()
        key = (str(raw_path), st.st_size, st.st_mtime)
    except OSError:
        return _scan_lc_from_raw_binary(raw_path)
    hit = _LC_BINARY_CACHE.get(key)
    if hit is None:
        hit = _scan_lc_from_raw_binary(raw_path)
        if hit:
            if len(_LC_BINARY_CACHE) >= _LC_BINARY_CACHE_MAX:
                _LC_BINARY_CACHE.clear()
            _LC_BINARY_CACHE[key] = hit
    return {k: (list(v) if isinstance(v, list) else v) for k, v in hit.items()}


def _scan_lc_from_raw_binary(raw_path: Path) -> dict:
    """Scan the .raw binary for embedded LC device identifiers.

    The Thermo .raw format embeds the full instrument method XML which
    contains DriverId values for every connected LC component. This is
    much faster than parsing through TRFP and works without .NET.

    Returns dict with:
        lc_system: str — the main LC system name (e.g. "Dionex UltiMate 3000")
        lc_pump: str — the pump module
        lc_autosampler: str — the autosampler
        lc_drivers: list[str] — all unique DriverId values found
    """
    result: dict = {}
    try:
        import shutil as _sh
        import subprocess
        # v0.2.218: Windows instrument PCs have no `strings` utility.
        # Fall back to a pure-Python ASCII string extractor so the LC
        # system can be identified everywhere this code runs (the
        # production Lumos / Exploris installs were always going down
        # this branch and getting empty results pre-fix).
        text_blob = ""
        if _sh.which("strings"):
            proc = subprocess.run(
                ["strings", str(raw_path)],
                capture_output=True, text=True, timeout=30,
            )
            if proc.returncode == 0:
                text_blob = proc.stdout
        if not text_blob:
            # Pure-Python fallback. Scan the first ~50 MB which contains
            # the InstrumentMethod XML — DriverId entries always live in
            # the file header, not the spectrum data, so a partial read
            # is sufficient and avoids loading 5 GB into memory.
            import re as _re
            CHUNK = 50 * 1024 * 1024
            try:
                with open(raw_path, "rb") as f:
                    raw_bytes = f.read(CHUNK)
                # ASCII printable run extractor (≥4 chars, like Unix strings)
                for m in _re.finditer(rb"[\x20-\x7e]{4,}", raw_bytes):
                    text_blob += m.group().decode("ascii", "ignore") + "\n"
            except OSError:
                return result

        # Extract all DriverId values
        import re
        drivers = set(re.findall(r'DriverId value="([^"]+)"', text_blob))
        # Also catch DriverId="..." variant
        drivers.update(re.findall(r'DriverId="([^"]+)"', text_blob))

        if not drivers:
            return result

        result["lc_drivers"] = sorted(drivers)

        # Classify components
        for d in drivers:
            dl = d.lower()
            # LC system
            if "chromatographysystem" in dl and "dionex" in dl:
                result["lc_system"] = "Dionex UltiMate 3000"
            elif "vanquish" in dl:
                result["lc_system"] = _LC_DRIVERS.get(d, d)
            elif "easynlc" in dl:
                result["lc_system"] = _LC_DRIVERS.get(d, d)
            elif "evosep" in dl:
                result["lc_system"] = "Evosep One"

            # Pump
            if "pump" in dl or "ncs" in dl or "hpg" in dl or "lpg" in dl or "dgp" in dl:
                result["lc_pump"] = _LC_DRIVERS.get(d, d)

            # Autosampler
            if "wps" in dl or "sampler" in dl:
                result["lc_autosampler"] = _LC_DRIVERS.get(d, d)

            # UV detector
            if "vwd" in dl or "dad" in dl:
                result["lc_detector"] = _LC_DRIVERS.get(d, d)

    except Exception:
        logger.debug("Failed to extract LC info from %s", raw_path, exc_info=True)

    return result


def get_acquisition_date(raw_path: Path) -> str | None:
    """Get just the acquisition datetime from a .raw file.

    Returns ISO 8601 string or None.
    """
    meta = extract_metadata(raw_path)
    return meta.get("creation_date")


# FAIMS compensation voltage in a Thermo scan filter, e.g.
# "FTMS + p NSI cv=-45.00 Full ms [350.0000-1400.0000]". Format taken from
# ProteoWizard's Thermo filter parser (pwiz_aux/msrc/utility/vendor_api/
# thermo/ScanFilter.cpp), whose case-insensitive pattern has
# "(?:cv=(?<compensationVoltage>-?\d+(?:\.\d+)?))?" after the source,
# corona, photo-ionization, source-CID and detector tokens and before the
# scan mode; a match sets its faimsOn flag.
# TODO: verify against a real FAIMS .raw read through fisher_py (none of
# this lab's 2022 FaimHe1ug Lumos files is reachable with fisher_py: it is
# not installed on Hive or the dev Mac).
_FAIMS_CV_RE = re.compile(r"(?<![a-z])cv=-?\d+(?:\.\d+)?", re.IGNORECASE)


def scan_facts_from_filters(filters) -> dict:
    """``{ms2_analyzer, faims}`` from an iterable of scan filter strings.

    Split out of :func:`detect_scan_facts` so the rules can be tested on
    fake filter strings without a raw file.

    * ``ms2_analyzer``: "IT" if any filter is ITMS (tribrids always do MS1
      in the orbitrap, so an ITMS scan means ion-trap MS2), else "OT" if
      any is FTMS, else "unknown".
    * ``faims``: True if any filter carries a ``cv=`` compensation voltage,
      False if filters were read and none does, None if none were read.
    """
    saw_itms = saw_ftms = saw_cv = False
    n_read = 0
    for filter_str in filters:
        if not filter_str:
            continue
        n_read += 1
        f = str(filter_str).lower()
        if "itms" in f:
            saw_itms = True
        elif "ftms" in f:
            saw_ftms = True
        if _FAIMS_CV_RE.search(f):
            saw_cv = True
    if saw_itms:
        analyzer = "IT"
    elif saw_ftms:
        analyzer = "OT"
    else:
        analyzer = "unknown"
    return {"ms2_analyzer": analyzer, "faims": (saw_cv if n_read else None)}


def _filters_from_trfp(raw_path: Path) -> list[str]:
    """Scan filters of ~40 mid-run scans, read by ThermoRawFileParser.

    Mid-run, because the first scans of a run can all be MS1. Empty if
    ThermoRawFileParser is not installed (this never downloads it) or cannot
    read the file.
    """
    import tempfile

    try:
        if not is_installed():  # raises on macOS, which TRFP does not support
            logger.debug("Neither fisher_py nor TRFP installed — no scan filters")
            return []
        meta = extract_metadata(raw_path)
        total = meta.get("n_ms1_scans", 0) + meta.get("n_ms2_scans", 0)
        first = max(1, total // 2) if total else 1000
        last = min(first + 40, total) if total else first + 40
        with tempfile.TemporaryDirectory(prefix="stan_filters_") as tmp:
            out = Path(tmp) / "scans.json"
            subprocess.run(
                [*_build_command(ensure_installed()), "query",
                 f"-i={raw_path}", f"-n={first}-{last}", f"-b={out}"],
                check=True, capture_output=True, text=True, timeout=120,
            )
            scans = json.loads(out.read_text())
        return [
            str(a.get("value", ""))
            for scan in scans for a in scan.get("attributes", [])
            if a.get("name") == "filter string"
        ]
    except (OSError, RuntimeError, subprocess.SubprocessError,
            ValueError, AttributeError, TypeError) as e:
        logger.warning("Could not read scan filters of %s: %s", raw_path.name, e)
        return []


def detect_scan_facts(raw_path: Path, max_scans: int = 200) -> dict:
    """MS2 analyzer and FAIMS from one pass over the scan filter strings.

    Returns ``{"ms2_analyzer": "OT"|"IT"|"unknown", "faims": bool|None}``.

    Tribrid instruments (Lumos, Eclipse, Ascend, Tribrid Fusion) can
    acquire MS2 in either the orbitrap (FTMS, ~5-20 ppm fragment
    accuracy) or the ion trap (ITMS, ~0.4-0.6 Da). The community v1.0
    Sage params freeze ``fragment_tol: ±20 ppm`` which is wrong for
    ITMS — searches return 0 PSMs at 1% FDR despite the data being
    fine. Detect once per file before search and route IT-acquired
    runs to a wider tolerance set.

    Strategy: walk the first ``max_scans`` and bucket each filter
    string by analyzer. Lumos/Eclipse/Ascend always do MS1 in the
    orbitrap, so any ITMS filter means MS2 is in the ion trap → "IT".
    Only FTMS filters → "OT". Tribrid filter strings sometimes elide
    the explicit "ms2" token (e.g. "FTMS + p NSI d Full ms2 ..." vs the
    older "FTMS + p NSI sa d Full") so the analyzer-prefix heuristic is
    more robust than substring-matching "ms2". A FAIMS run carries a
    ``cv=`` compensation voltage in every filter (see ``_FAIMS_CV_RE``).

    Without fisher_py (Hive does not have it) the filters come from
    ThermoRawFileParser's ``query``, if that is installed.

    ``ms2_analyzer`` is "unknown" and ``faims`` None when neither can read
    the file.
    Exploris is always OT (no ion trap). Thermo-only: a Bruker ``.d``
    answers "unknown"/None here; callers stamp "tof"/False themselves.
    """
    unknown = {"ms2_analyzer": "unknown", "faims": None}
    if raw_path.suffix.lower() != ".raw":
        return unknown
    try:
        from fisher_py import RawFile
    except ImportError:
        return scan_facts_from_filters(_filters_from_trfp(raw_path))

    try:
        raw = RawFile(str(raw_path))
    except Exception:
        logger.debug("Could not open %s with fisher_py", raw_path, exc_info=True)
        return unknown

    def _filters():
        for scan_num in range(1, max_scans + 1):
            try:
                _mzs, _ints, _charge, filter_str = raw.get_scan_from_scan_number(scan_num)
            except Exception:
                continue
            yield filter_str

    try:
        return scan_facts_from_filters(_filters())
    finally:
        try:
            raw.close()
        except Exception:
            pass


def detect_ms2_analyzer(raw_path: Path, max_scans: int = 200) -> str:
    """Thermo MS2 mass analyzer: "OT", "IT" or "unknown".

    Kept for its callers (``run_one_v1.run_sage`` and older code);
    :func:`detect_scan_facts` reads the same filters once and also
    answers FAIMS.
    """
    return detect_scan_facts(raw_path, max_scans=max_scans)["ms2_analyzer"]
