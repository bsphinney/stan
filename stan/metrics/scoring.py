"""Community scoring and cohort bucketing.

DIA_Score and DDA_Score are percentile-based composite scores computed
within cohorts (instrument_family × throughput_bucket × amount_bucket).

Throughput is expressed in SPD (samples per day) — the universal unit
across Evosep, Vanquish Neo, and traditional LC setups.
"""

from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

COHORT_MINIMUM = 5  # minimum submissions before leaderboard appears

# ── Throughput bucketing (SPD-first) ─────────────────────────────────

# Confirmed Evosep gradient times (evosep.com, April 2026):
#   500 SPD  ~2.2 min gradient    300 SPD  ~2.3 min gradient
#   200 SPD  ~4.8 min gradient    100 SPD  ~11 min gradient
#    60 SPD  ~21 min gradient      40 SPD  ~31 min (Whisper)
#    30 SPD  ~44 min gradient     Ext      ~88 min gradient


def spd_bucket(spd: int) -> str:
    """Classify throughput (samples per day) into a cohort bucket.

    This is the primary bucketing method.  Labs select their Evosep,
    Vanquish Neo, or equivalent method by SPD.

    Buckets:
        ≥200  "200+spd"   Evosep 500/300/200, Vanquish Neo 180
        80–199 "100spd"   Evosep 100 SPD
        40–79  "60spd"    Evosep 60 SPD (most popular)
        25–39  "30spd"    Evosep 30 SPD, Whisper 40
        10–24  "15spd"    Evosep Extended, traditional 1h
        <10    "deep"     Traditional 2h+ gradients
    """
    if spd >= 200:
        return "200+spd"
    if spd >= 80:
        return "100spd"
    if spd >= 40:
        return "60spd"
    if spd >= 25:
        return "30spd"
    if spd >= 10:
        return "15spd"
    return "deep"


def gradient_min_to_spd(minutes: int) -> int | None:
    """Estimate SPD from gradient length.

    For common Evosep methods (30/60/100 SPD), snaps to the exact value
    so cross-lab comparison works. Otherwise estimates from cycle time.

    Evosep ranges (gradient length → SPD):
        10-12 min → 100 SPD
        20-22 min → 60 SPD
        43-45 min → 30 SPD
    """
    # No measurable gradient means we do not know the throughput. This
    # used to return 30, which is indistinguishable from a genuine 30 SPD
    # Evosep method once it is stored -- a silent wrong answer in the
    # column the whole cohort key rests on. A derived value from a real
    # gradient is defensible (see below); a value conjured from no
    # gradient at all is not.
    if minutes <= 0:
        return None

    # Snap to known Evosep methods
    if 10 <= minutes <= 13:
        return 100
    if 19 <= minutes <= 23:
        return 60
    if 40 <= minutes <= 46:
        return 30

    # Otherwise derive throughput from cycle time with 25% overhead.
    # This is NOT a method name and will not match an Evosep label, but
    # it is an honest answer for the instruments that do not run Evosep
    # at all: a 30 min Orbitrap gradient really is ~38 samples/day, and
    # it is what the utilisation panel scores those instruments against.
    # It is also deterministic, so two runs on the same gradient land in
    # the same cohort. Do not replace it with None -- that blanks ~61 %
    # of runs.spd and sends the Orbitraps back to being scored against
    # an Evosep ladder they never run.
    cycle = minutes * 1.25
    return max(1, int(1440 / cycle))


# Gradient (min) of each named Evosep method, plus 200/40/15 SPD.
_METHOD_GRADIENT_MIN = {200: 6, 100: 11, 60: 21, 40: 30, 30: 44, 15: 88}


def gradient_min_for_spd(spd: int | None) -> int | None:
    """Estimate gradient length (min) from SPD; inverse of gradient_min_to_spd.

    A named method gives its own gradient. Any other SPD was derived from a
    gradient, so the same formula is run backwards: 38 -> 30 min. Rounding
    down to the nearest named method instead stored 44 min for every 30 min
    Orbitrap run, and 88 for every 60 min one (found 2026-12-15).
    """
    if not spd or int(spd) <= 0:
        return None
    spd = int(spd)
    if spd in _METHOD_GRADIENT_MIN:
        return _METHOD_GRADIENT_MIN[spd]
    return max(1, round(1440 / (spd * 1.25)))


def validate_spd_from_metadata(raw_path) -> int | None:
    """Infer the true SPD of a run from raw-file metadata.

    This is the authoritative SPD check used to catch mis-bucketed runs
    (e.g. a 30 SPD Whisper40 run accidentally tagged as 100 SPD because
    the cohort default was wrong).

    Resolution order:
      1. Bruker .d → read analysis.tdf GlobalMetadata MethodName and
         pattern-match known Evosep gradients ("30 SPD", "100 SPD",
         "Whisper40", etc).
      2. Bruker .d → derive gradient length from Frames.Time span and
         snap via gradient_min_to_spd().
      3. Thermo .raw → try fisher_py for InstrumentMethod; else use
         stan.tools.trfp.extract_metadata() to get gradient_length_min
         and snap via gradient_min_to_spd().

    Args:
        raw_path: Path or str to a .d directory or .raw file.

    Returns:
        Inferred SPD as int, or None if metadata doesn't support it.
    """
    from pathlib import Path as _Path
    import sqlite3

    from stan.tdf import connect_tdf

    path = _Path(raw_path)
    if not path.exists():
        return None

    # ── Bruker .d ──────────────────────────────────────────────
    if path.suffix.lower() == ".d" and path.is_dir():
        # 0. Richest source: XML files under .d/<N>.m/ that carry the
        #    plain-English Evosep method label ("100 samples per day").
        #    This is authoritative when present and works even when the
        #    operator used a cryptic PAC method name like
        #    "DIA_Bps_11x3-k07t13Ra85.proteoscape.m".
        spd_from_xml = _bruker_spd_from_xml(path)
        if spd_from_xml:
            return spd_from_xml

        tdf = path / "analysis.tdf"
        if not tdf.exists():
            return None
        try:
            with connect_tdf(tdf) as con:
                # 1. Pattern-match the PAC method name next — unreliable
                #    for UC Davis files but useful for labs that include
                #    an explicit "SPD" token in the method name.
                row = con.execute(
                    "SELECT Value FROM GlobalMetadata WHERE Key = 'MethodName'"
                ).fetchone()
                method_name = row[0] if row and row[0] else ""

                if method_name:
                    spd = _spd_from_method_string(method_name)
                    if spd:
                        return spd

                # 2. Try a runtime/gradient field if Bruker stored one.
                for key in ("Method_RunTime", "RunTime", "MethodRuntime"):
                    row = con.execute(
                        "SELECT Value FROM GlobalMetadata WHERE Key = ?", (key,)
                    ).fetchone()
                    if row and row[0]:
                        try:
                            minutes = float(row[0])
                            if minutes > 1:
                                return _bruker_spd_or_none(int(round(minutes)))
                        except (ValueError, TypeError):
                            pass

                # 3. Fall back to the Frames.Time span.
                row = con.execute(
                    "SELECT MIN(Time), MAX(Time) FROM Frames"
                ).fetchone()
                if row and row[0] is not None and row[1] is not None:
                    grad_sec = row[1] - row[0]
                    if grad_sec > 0:
                        grad_min = int(round(grad_sec / 60))
                        if grad_min > 0:
                            return _bruker_spd_or_none(grad_min)
        except sqlite3.Error:
            return None
        return None

    # ── Thermo .raw ────────────────────────────────────────────
    if path.suffix.lower() == ".raw" and path.is_file():
        # Try the instrument method via fisher_py (accurate, no TRFP needed).
        try:
            from fisher_py import RawFile  # type: ignore

            rf = RawFile(str(path))
            method = None
            for attr in ("instrument_method", "InstrumentMethod",
                         "method_text", "method"):
                val = getattr(rf, attr, None)
                if val:
                    method = str(val)
                    break
            if method:
                spd = _spd_from_method_string(method)
                if spd:
                    return spd
        except ImportError:
            # fisher_py is genuinely optional -- Hive does not install it
            # and the TRFP path below is the supported route. Not worth a
            # warning on every Thermo file.
            logger.debug("fisher_py unavailable for %s", path)
        except Exception:
            logger.debug("fisher_py SPD lookup failed for %s",
                         path, exc_info=True)

        # Fall back to TRFP-parsed gradient length.
        try:
            from stan.tools.trfp import extract_metadata
            meta = extract_metadata(path)
            # Method-name match first (Evosep names often appear here too).
            acq_method = meta.get("acquisition_method", "")
            if acq_method:
                spd = _spd_from_method_string(acq_method)
                if spd:
                    return spd
            grad_min = meta.get("gradient_length_min")
            if grad_min and int(grad_min) > 0:
                return gradient_min_to_spd(int(grad_min))
        except Exception:
            # WARNING, not debug, and deliberately so. This handler used to
            # swallow silently, which made a broken TOOL indistinguishable
            # from unresolvable DATA: TRFP's .NET runtime was missing from
            # the SLURM environment, every Thermo file answered None, and
            # 1,579 sample_health rows looked like they simply had no
            # recoverable gradient. It cost most of a day on 2026-09-04 and
            # three wrong root causes. DEBUG is stripped from synced logs
            # (see CLAUDE.md), so this has to be warning to be visible at
            # all on Hive.
            logger.warning(
                "TRFP gradient lookup failed for %s -- SPD will be NULL. "
                "A missing .NET runtime presents exactly like unresolvable "
                "data; check `module load dotnet-core-sdk` in the job env.",
                path, exc_info=True,
            )
            return None
        return None

    return None


# Known Evosep method-name patterns. The first match wins.
# Patterns are ordered so that longer/more-specific tokens come first.
# We use (?<!\d) instead of \b before the number because method names
# often separate tokens with underscores (e.g. "Evosep_60SPD"), and
# underscores are word characters so \b fails to match there.
#: Separator class between the number and "spd" is ``[-_\s]*``, NOT ``\s*``.
#:
#: It was ``\s*`` until 2026-09-02, which meant "100spd" and "100 spd" matched
#: while "60-spd-dia" — the way this facility spells it in a third of its
#: filenames — did not. Silently. Measured over 2,672 timsTOF acquisitions,
#: that one missing character left 10.7 % of runs with no gradient at all:
#: they fell through to the cohort default in the search pipeline and into an
#: "other/unspecified" bucket on the Bruker panel, where they were the single
#: largest bar (11,164 runs, more than 60 SPD and 100 SPD combined).
#:
#: The same shape of bug bit the HeLa QC filename pattern the same morning —
#: it required a digit immediately after "hel", so "Hel50" was searched and
#: "Hel-50" was not, and half a submission's standards were silently skipped.
#: Twice in one day: when a pattern must match names typed by hand, be
#: permissive about separators and strict about boundaries.
#:
#: The boundary guards are what keep that safe and MUST stay. ``(?<!\d)``
#: stops a number running out of a date being read as a throughput —
#: "0604202560Spd" is a date followed by "60Spd" and is correctly refused,
#: because guessing there would silently mislabel a run.
_EVOSEP_METHOD_PATTERNS: list[tuple[str, int]] = [
    # Explicit "<N> SPD" or "SPD<N>" tokens win over method-name shortcuts.
    # Names like "Whisper40_SPD30_44min" must resolve to 30 (the SPD)
    # not 40 (the Whisper variant).
    (r"(?<!\d)500[-_\s]*spd(?!\d)", 500),
    (r"(?<!\d)300[-_\s]*spd(?!\d)", 300),
    (r"(?<!\d)200[-_\s]*spd(?!\d)", 200),
    (r"(?<!\d)100[-_\s]*spd(?!\d)", 100),
    (r"(?<!\d)60[-_\s]*spd(?!\d)", 60),
    (r"(?<!\d)40[-_\s]*spd(?!\d)", 40),
    (r"(?<!\d)30[-_\s]*spd(?!\d)", 30),
    (r"(?<!\d)15[-_\s]*spd(?!\d)", 15),
    # "SPD<N>" ordering (Bruker PAC sometimes writes it this way).
    (r"spd[-_\s]*500(?!\d)", 500),
    (r"spd[-_\s]*300(?!\d)", 300),
    (r"spd[-_\s]*200(?!\d)", 200),
    (r"spd[-_\s]*100(?!\d)", 100),
    (r"spd[-_\s]*60(?!\d)", 60),
    (r"spd[-_\s]*40(?!\d)", 40),
    (r"spd[-_\s]*30(?!\d)", 30),
    (r"spd[-_\s]*15(?!\d)", 15),
    # Bruker PAC shortcut names (no explicit SPD token).
    (r"whisper100_20min", 60),
    (r"whisper100_40min", 30),
    # Whisper fallbacks — only if nothing more specific matched.
    (r"whisper\s*40", 40),
    (r"whisper\s*20", 40),   # Whisper20 = 40 SPD equivalent throughput
    (r"extended\b", 15),
]


def _spd_from_method_string(method: str) -> int | None:
    """Parse a method/filename string for a known throughput label.

    Returns an SPD value if the string contains a recognised Evosep or
    Whisper token, else None. Case-insensitive; tolerates whitespace.
    """
    import re
    if not method:
        return None
    text = method.lower()
    for pattern, spd in _EVOSEP_METHOD_PATTERNS:
        if re.search(pattern, text):
            return spd
    return None


#: Throughputs that correspond to a real method someone can select. Derived
#: from _EVOSEP_METHOD_PATTERNS, which is the list of labels an operator can
#: actually load in HyStar.
KNOWN_METHOD_SPD = frozenset({500, 300, 200, 100, 60, 40, 30, 15})


def _bruker_spd_or_none(minutes: int) -> int | None:
    """Snap a Bruker gradient to a METHOD, or answer None.

    On Bruker/Evosep, spd is a method IDENTITY -- "100 SPD" is a thing the
    operator loaded -- so a value derived from cycle time that matches no
    method is not a weaker answer, it is a wrong one. Measured 2026-09-17,
    285 sample_health rows carried exactly that: 128 SPD on 278 blanks whose
    method XML says nothing (they are blanks, they have no throughput), plus
    192/230/576/1152 on calibration runs of one to six minutes.

    Thermo is the opposite case and deliberately keeps the derived value:
    those instruments run no Evosep ladder, so 76 SPD for a 15 min gradient
    is simply a true statement about that gradient. See CLAUDE.md, "spd means
    two different things".
    """
    spd = gradient_min_to_spd(minutes)
    if spd in KNOWN_METHOD_SPD:
        return spd
    return None


def spd_from_filename(name) -> int | None:
    r"""Last-resort SPD from a run name, when the raw file can't answer.

    Delegates to the same whitelist the method-name parser uses rather
    than a bare ``(\d+)[\s_-]*spd`` regex, because the loose form reads
    "0604202560Spd" — a date with a throughput token glued to it — as
    604,202,560 SPD. The whitelist only recognises throughputs that
    exist, and its ``(?<!\d)``/``(?!\d)`` guards refuse to pull a
    number out of a longer digit run. Refusing to guess is the correct
    outcome here: a NULL renders as "SPD unknown", a wrong value
    silently bucket-mixes a cohort.

    Args:
        name: A run name, filename, or Path. The suffix is ignored.

    Returns:
        SPD as int if the name carries a recognised throughput token,
        else None.
    """
    from pathlib import Path as _Path
    if not name:
        return None
    stem = _Path(str(name)).stem
    return _spd_from_method_string(stem)


def _bruker_spd_from_xml(d_path) -> int | None:
    """Read the Evosep method label from Bruker `.d` XML method files.

    Bruker HyStar writes an XML method tree under `<N>.m/` inside every
    `.d` directory. The HyStar_LC submethod carries the plain-English
    method name (e.g. "100 samples per day"), which is the authoritative
    source for Evosep throughput. Also checks the UTF-16 SampleInfo.xml
    at the top of the .d as a secondary source.

    Args:
        d_path: Path to a `.d` directory.

    Returns:
        SPD as int if the method label parses, else None.
    """
    from pathlib import Path as _Path
    import re
    import xml.etree.ElementTree as ET

    d = _Path(d_path)
    if not d.is_dir():
        return None

    # 1. submethods.xml (UTF-8, clean schema). There's one <N>.m/ per
    #    .d, where N is some integer — glob for it rather than guessing.
    for m_dir in d.glob("*.m"):
        submeth = m_dir / "submethods.xml"
        if not submeth.exists():
            continue
        try:
            tree = ET.parse(str(submeth))
            root = tree.getroot()
            for sm in root.iter("submethod"):
                if sm.attrib.get("program") == "HyStar_LC":
                    name_el = sm.find("name")
                    if name_el is not None and name_el.text:
                        spd = _spd_from_evosep_label(name_el.text)
                        if spd:
                            return spd
        except (ET.ParseError, OSError):
            logger.debug("Failed to parse %s", submeth, exc_info=True)

    # 2. SampleInfo.xml (UTF-16, flat attribute list) as a fallback.
    sample_info = d / "SampleInfo.xml"
    if sample_info.exists():
        try:
            text = sample_info.read_text(encoding="utf-16")
            # The HyStar property is stored as:
            #   <Property ... Name="HyStar_LC_Method_Name" Value="100 samples per day" />
            m = re.search(
                r'Name="HyStar_LC_Method_Name"\s+Value="([^"]+)"',
                text,
            )
            if m:
                spd = _spd_from_evosep_label(m.group(1))
                if spd:
                    return spd
            # Also look at the Sample@Method attribute which often
            # points at the Evosep LC method file (e.g. "100spd.m").
            m = re.search(r'Method="[^"]*?(\d+)\s*spd[^"]*"', text, re.IGNORECASE)
            if m:
                return int(m.group(1))
        except (UnicodeError, OSError):
            logger.debug("Failed to read %s", sample_info, exc_info=True)

    return None


# "<N> samples per day" → N. Evosep writes this label both in
# submethods.xml and in the Agilent ICF method file.
import re as _re  # noqa: E402
_EVOSEP_SPD_LABEL_RE = _re.compile(
    r"(\d+)\s*samples?\s*per\s*day", _re.IGNORECASE
)


def _spd_from_evosep_label(label: str) -> int | None:
    """Parse an Evosep HyStar LC label like '100 samples per day'."""
    if not label:
        return None
    m = _EVOSEP_SPD_LABEL_RE.search(label)
    if m:
        try:
            return int(m.group(1))
        except ValueError:
            return None
    # Fallback: try the generic Evosep method string matcher (catches
    # "Whisper40", "Extended", explicit "100 SPD" tokens, etc.).
    return _spd_from_method_string(label)


def detect_lc_system(raw_path) -> str | None:
    """Identify the LC system from raw-file metadata.

    Returns one of "evosep", "custom", or None if unknown. Used to
    split the community TIC overlay so Evosep standardized traces
    aren't mixed with custom nanoLC gradients in the same bucket.
    """
    from pathlib import Path as _Path
    import re

    path = _Path(raw_path)
    if not path.exists():
        return None

    # Bruker .d: authoritative signals inside the XML method tree.
    if path.suffix.lower() == ".d" and path.is_dir():
        # submethods.xml with an HyStar_LC submethod → Evosep One (it's
        # the only LC HyStar ships with this tag for our instruments).
        for m_dir in path.glob("*.m"):
            hystar = m_dir / "hystar.method"
            if hystar.exists():
                try:
                    text = hystar.read_text(errors="replace")
                    if "Evosep One" in text or "EVOSEP_ONE" in text:
                        return "evosep"
                except OSError:
                    pass
            submeth = m_dir / "submethods.xml"
            if submeth.exists():
                try:
                    t = submeth.read_text()
                    if 'program="HyStar_LC"' in t and "samples per day" in t:
                        return "evosep"
                except OSError:
                    pass
        # SampleInfo.xml TrayType="96Evotip" is a strong Evosep indicator
        sample_info = path / "SampleInfo.xml"
        if sample_info.exists():
            try:
                text = sample_info.read_text(encoding="utf-16")
                if re.search(r'TrayType"\s+Value="96Evotip"', text):
                    return "evosep"
                if re.search(r'Method="[^"]*evosep', text, re.IGNORECASE):
                    return "evosep"
            except (UnicodeError, OSError):
                pass
        return "custom"

    # Thermo .raw: scan the embedded InstrumentMethod XML for the
    # LC DriverId. v0.2.218: previously this returned None and every
    # Thermo row got empty lc_system. The trfp helper does the actual
    # binary scan + classification (Evosep / Vanquish / EASY-nLC /
    # Dionex UltiMate 3000). Lower-case the result to match the
    # community schema convention ("evosep" not "Evosep One").
    if path.suffix.lower() == ".raw" and path.is_file():
        try:
            from stan.tools.trfp import _extract_lc_from_raw_binary
            info = _extract_lc_from_raw_binary(path)
            sys_name = (info.get("lc_system") or "").lower()
            if "evosep" in sys_name:
                return "evosep"
            if sys_name:
                return "custom"
        except Exception:
            pass
    return None


# ── LC model (decision 12, P3a) ─────────────────────────────────────
#
# detect_lc_system() collapses the LC to evosep/custom for the TIC split.
# The nanoLC cohort key needs the model itself, named the same way however
# the vendor software spells it. Each entry is (needle, canonical name);
# needles are matched against the name lower-cased with everything but
# letters and digits removed, so "Thermo.EasyNLC1200", "EASY-nLC 1200" and
# "Easy nLC1200" all match "easynlc1200". More specific needles come first,
# and a vendor-qualified family before a bare model number ("Eksigent ...
# nanoLC" is checked before "nlc1200"). "Agilent ICF System" (HyStar's
# control framework) matches nothing and stays None.
# A name no needle matches is not returned: an unrecognised device answers
# None rather than a guess.
#
# The relay (hf_space/app.py) keeps an identical copy, because the Space runs
# that file alone; tests/test_relay_community_p3a.py fails if they differ.
_LC_MODEL_VOCAB: tuple[tuple[str, str], ...] = (
    ("vanquishneo", "Vanquish Neo"),
    ("vanquishhorizon", "Vanquish Horizon"),
    ("vanquishflex", "Vanquish Flex"),
    ("vanquishduo", "Vanquish Duo"),
    ("ekspert", "Eksigent nanoLC"),
    ("eksigent", "Eksigent nanoLC"),
    ("nlc1200", "EASY-nLC 1200"),
    ("nlc1000", "EASY-nLC 1000"),
    ("easynlc", "EASY-nLC"),
    ("evosepone", "Evosep One"),
    ("evosepeno", "Evosep Eno"),
    ("evosep", "Evosep"),
    ("nanoelute2", "nanoElute 2"),
    ("nanoelute", "nanoElute"),
    ("ultimate3000", "UltiMate 3000"),
    # Chromeleon's system driver for an UltiMate 3000 stack (verified on
    # Exploris 480 + Lumos raws, 2026-10-05: DriverId "Dionex.Chromatography
    # System" next to "Dionex.PumpNCS3500RS" and "WPS-3000").
    ("dionexchromatographysystem", "UltiMate 3000"),
    ("mclass", "ACQUITY UPLC M-Class"),
    ("iclass", "ACQUITY UPLC I-Class"),
    ("nanoacquity", "nanoACQUITY UPLC"),
    ("agilent1290", "Agilent 1290"),
    ("1290infinity", "Agilent 1290"),
    ("agilent1260", "Agilent 1260"),
    ("1260infinity", "Agilent 1260"),
    ("nexeramikros", "Shimadzu Nexera Mikros"),
    ("nexera", "Shimadzu Nexera"),
)

#: Flow regimes for the nanoLC cohort key (decision 12): nanoflow
#: (<1 µL/min), capillary (1–10 µL/min), microflow (>10 µL/min). Set per
#: instrument (``lc_flow`` in instruments.yml / dispatch.yml); not reliably
#: in raw files.
LC_FLOW_VALUES: tuple[str, ...] = ("nano", "capillary", "micro")

_LC_FLOW_SYNONYMS = {
    "nano": "nano", "nanoflow": "nano", "nanolc": "nano",
    "capillary": "capillary", "cap": "capillary", "capflow": "capillary",
    "capillaryflow": "capillary",
    "micro": "micro", "microflow": "micro", "microlc": "micro",
}


def normalize_lc_flow(value: object) -> str:
    """``nano`` | ``capillary`` | ``micro``, or '' for anything else.

    Accepts the obvious spellings ("nanoflow", "Capillary flow",
    "microflow"); everything unrecognised is '' (not recorded) rather
    than a guess.
    """
    if not isinstance(value, str):
        return ""
    key = _re.sub(r"[^a-z]", "", value.lower())
    return _LC_FLOW_SYNONYMS.get(key, "")


def normalize_lc_model(name: object) -> str | None:
    """Map a vendor's LC device name onto the canonical vocabulary.

    >>> normalize_lc_model("Dionex UltiMate 3000")
    'UltiMate 3000'
    >>> normalize_lc_model("Thermo.EasyNLC1200")
    'EASY-nLC 1200'
    >>> normalize_lc_model("Agilent ICF System") is None
    True
    """
    import unicodedata

    if not isinstance(name, str) or not name.strip():
        return None
    # NFKC and a 200-character window, as the relay's _clean_lc_model does,
    # so both sides name any input the same way (tests/test_relay_community_p3a.py).
    text = unicodedata.normalize("NFKC", name)[:200]
    compact = _re.sub(r"[^a-z0-9]", "", text.lower())
    for needle, canonical in _LC_MODEL_VOCAB:
        if needle in compact:
            return canonical
    return None


def _first_lc_model(candidates) -> str | None:
    for c in candidates:
        model = normalize_lc_model(c)
        if model:
            return model
    return None


def _bruker_lc_device_names(d_path) -> list[str]:
    """LC device names from a Bruker ``.d``'s HyStar files, best first.

    Verified on real timsTOF HT ``.d`` folders from 2023-08, 2024-06 and
    2026-09/10 (Flinders + hela_qcs, 2026-10-05), all Evosep One:

    * ``<N>.m/hystar.method`` holds the LC method as XML that is
      entity-escaped one to three levels deep
      (``&amp;lt;SubDeviceName&amp;gt;Evosep One&amp;lt;/...``). After
      unescaping: ``<SubDeviceName>Evosep One``, ``<DeviceName>`` "Agilent
      ICF System" (the control framework, not an LC) and "Evosep One",
      ``<ModuleType>EVOSEP_ONE``.
    * ``HyStarMetadata.xml`` (2026 files only) lists modules as
      ``<Module ID="SAMPLER0" Name="Evosep One (Sampler0)" Type="ALS">``.

    No nanoElute ``.d`` was available to check, so another LC is found
    only if it writes its name into the same elements; otherwise the
    vocabulary matches nothing and the caller gets None.
    """
    import html
    from pathlib import Path as _Path

    path = _Path(d_path)
    names: list[str] = []
    for m_dir in sorted(path.glob("*.m")):
        hystar = m_dir / "hystar.method"
        if not hystar.is_file():
            continue
        try:
            text = hystar.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for _ in range(6):  # undo the nested entity escaping
            unescaped = html.unescape(text)
            if unescaped == text:
                break
            text = unescaped
        for tag in ("SubDeviceName", "DeviceName", "ModuleType"):
            names += _re.findall(rf"<{tag}>([^<]{{1,120}})</{tag}>", text)
    meta = path / "HyStarMetadata.xml"
    if meta.is_file():
        try:
            text = meta.read_text(encoding="utf-8", errors="replace")
            names += _re.findall(r'<Module\b[^>]*\bName="([^"]{1,120})"', text)
        except OSError:
            pass
    return names


def detect_lc_model(raw_path) -> str | None:
    """The LC model that acquired a run, from the raw file, or None.

    Canonical names from ``_LC_MODEL_VOCAB`` ("Vanquish Neo",
    "EASY-nLC 1200", "Evosep One", "nanoElute", "UltiMate 3000", ...).

    * Thermo ``.raw``: the embedded instrument-method DriverIds read by
      ``stan.tools.trfp._extract_lc_from_raw_binary`` (no .NET needed).
    * Bruker ``.d``: the HyStar method XML (``_bruker_lc_device_names``).

    ``detect_lc_system`` is unchanged and still answers evosep/custom.
    """
    from pathlib import Path as _Path

    path = _Path(raw_path)
    try:
        if path.suffix.lower() == ".d" and path.is_dir():
            return _first_lc_model(_bruker_lc_device_names(path))
        if path.suffix.lower() == ".raw" and path.is_file():
            from stan.tools.trfp import _extract_lc_from_raw_binary

            info = _extract_lc_from_raw_binary(path)
            return _first_lc_model(
                [info.get("lc_system") or ""] + list(info.get("lc_drivers") or [])
            )
    except Exception:
        return None
    return None


def throughput_bucket(spd: int | None = None, gradient_min: int | None = None) -> str:
    """Resolve throughput bucket from SPD (preferred) or gradient length (fallback).

    Args:
        spd: Samples per day (primary — use this when known).
        gradient_min: Gradient length in minutes (fallback for custom LC methods).

    Returns:
        Throughput bucket string for cohort ID.
    """
    if spd is not None and spd > 0:
        return spd_bucket(spd)
    if gradient_min is not None and gradient_min > 0:
        # gradient_min_to_spd may now answer None (no measurable
        # gradient). spd_bucket takes an int and `None >= 200` raises,
        # so guard rather than pass it through.
        derived = gradient_min_to_spd(gradient_min)
        if derived:
            return spd_bucket(derived)
    # TODO(brett): this default is the same class of bug as the
    # `minutes <= 0 -> 30` fallback just removed -- a run with no
    # throughput information is bucketed as though it were a 30 SPD
    # method, and nothing downstream can tell the two apart. Fixing it
    # properly means an "unknown" cohort bucket, which is a new value in
    # the community benchmark's cohort ids, so it needs your call rather
    # than a quiet change here.
    return spd_bucket(30)  # default: 30 SPD


def amount_bucket(ng: float) -> str:
    """Classify injection amount (ng) into a cohort bucket.

    Buckets reflect modern proteomics workflows where many labs inject
    10–200 ng on Astral/timsTOF platforms.  Submissions are compared
    only within the same bucket so that a 50 ng run isn't penalised
    against a 500 ng run.
    """
    if ng <= 25:
        return "ultra-low"  # single-cell / very low input
    if ng <= 75:
        return "low"  # 50 ng standard QC (default)
    if ng <= 150:
        return "mid"
    if ng <= 300:
        return "standard"
    if ng <= 600:
        return "high"
    return "very-high"


def _normalize_column_name(column_model: str) -> str:
    """Normalize a column model string for cohort grouping.

    Strips whitespace, lowercases, removes vendor prefixes that might
    vary between submissions of the same column.
    """
    if not column_model:
        return ""
    # Keep the essential info: dimensions + chemistry
    return column_model.strip().lower().replace("  ", " ")


def compute_cohort_id(
    instrument_family: str,
    amount_ng: float,
    spd: int | None = None,
    gradient_min: int | None = None,
    column_model: str = "",
    sample_type: str = "hela",
) -> str:
    """Build a column-specific cohort ID for benchmark grouping.

    Returns the most specific cohort that includes the LC column.
    The broader cohort (without column) can be derived by splitting on
    the last underscore group.

    Args:
        instrument_family: e.g. "timsTOF", "Astral", "Exploris".
        amount_ng: Injection amount in nanograms.
        spd: Samples per day (primary throughput measure).
        gradient_min: Gradient length in minutes (fallback if spd not set).
        column_model: LC column model string (e.g. "Aurora Ultimate 25cm x 75um").
        sample_type: QC standard — "hela", "k562", "yeast", "ecoli", etc.
            Accepted for forward-compatibility but NOT yet included in the
            cohort_id string (doing so would invalidate every existing
            cohort_id in the benchmark dataset). A later migration will
            append `_{sample_type}` only when it differs from "hela".
    """
    tb = throughput_bucket(spd=spd, gradient_min=gradient_min)
    ab = amount_bucket(amount_ng)
    _ = sample_type  # reserved — see docstring
    base = f"{instrument_family}_{tb}_{ab}"

    if column_model:
        col_norm = _normalize_column_name(column_model)
        return f"{base}_{col_norm}"
    return base


def compute_broad_cohort_id(cohort_id: str) -> str:
    """Strip the column suffix from a cohort ID to get the broad cohort.

    A column-specific cohort like 'Astral_60spd_low_aurora ultimate 25cm...'
    maps to broad cohort 'Astral_60spd_low'.

    Used for fallback when column-specific cohort has < COHORT_MINIMUM submissions.
    """
    # Broad cohort is always the first 3 segments: family_spd_amount
    parts = cohort_id.split("_", 3)
    return "_".join(parts[:3])


def compute_dia_score(
    metrics: dict,
    cohort_percentiles: dict,
) -> float:
    """Compute DIA community composite score (0–100).

    DIA_Score =
      40 × percentile_rank(n_precursors)
    + 25 × percentile_rank(n_peptides)
    + 20 × (100 - percentile_rank(median_cv_precursor))  # lower CV = better
    + 15 × percentile_rank(ips_score)
    """
    pr = _percentile_rank

    score = (
        0.40 * pr(metrics.get("n_precursors", 0), cohort_percentiles.get("n_precursors", []))
        + 0.25 * pr(metrics.get("n_peptides", 0), cohort_percentiles.get("n_peptides", []))
        + 0.20 * (100 - pr(
            metrics.get("median_cv_precursor", 0),
            cohort_percentiles.get("median_cv_precursor", []),
        ))
        + 0.15 * pr(metrics.get("ips_score", 0), cohort_percentiles.get("ips_score", []))
    )
    return round(score, 1)


def compute_dda_score(
    metrics: dict,
    cohort_percentiles: dict,
) -> float:
    """Compute DDA community composite score (0–100).

    DDA_Score =
      35 × percentile_rank(n_psms)
    + 25 × percentile_rank(n_peptides_dda)
    + 20 × percentile_rank(pct_delta_mass_lt5ppm)
    + 20 × percentile_rank(ms2_scan_rate)
    """
    pr = _percentile_rank

    score = (
        0.35 * pr(metrics.get("n_psms", 0), cohort_percentiles.get("n_psms", []))
        + 0.25 * pr(
            metrics.get("n_peptides_dda", 0), cohort_percentiles.get("n_peptides_dda", [])
        )
        + 0.20 * pr(
            metrics.get("pct_delta_mass_lt5ppm", 0),
            cohort_percentiles.get("pct_delta_mass_lt5ppm", []),
        )
        + 0.20 * pr(
            metrics.get("ms2_scan_rate", 0), cohort_percentiles.get("ms2_scan_rate", [])
        )
    )
    return round(score, 1)


def _percentile_rank(value: float, sorted_values: list[float]) -> float:
    """Compute percentile rank (0–100) of value within sorted_values."""
    if not sorted_values:
        return 50.0  # no cohort data → assume middle

    n = len(sorted_values)
    count_below = sum(1 for v in sorted_values if v < value)
    count_equal = sum(1 for v in sorted_values if v == value)

    # Average rank method
    percentile = (count_below + 0.5 * count_equal) / n * 100
    return min(100.0, max(0.0, percentile))
