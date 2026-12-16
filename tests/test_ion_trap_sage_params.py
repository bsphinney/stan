"""Ion-trap MS2 must not be searched with orbitrap tolerances."""

from stan.search.community_params import COMMUNITY_SAGE_PARAMS, get_community_sage_params


def test_ion_trap_gets_its_own_tolerance():
    p = get_community_sage_params(cache_dir="/c", ms2_analyzer="IT")
    assert p["fragment_tol"] == {"da": [-0.35, 0.35]}
    assert p["deisotope"] is False
    # Same peptides and same precursor window as every other DDA search.
    ot = get_community_sage_params(cache_dir="/c", ms2_analyzer="OT")
    p["database"].pop("bucket_size")
    assert p["database"] == ot["database"]
    assert p["precursor_tol"] == ot["precursor_tol"]


def test_orbitrap_settings_are_unchanged():
    get_community_sage_params(cache_dir="/c", ms2_analyzer="IT")
    ot = get_community_sage_params(cache_dir="/c")
    assert ot["fragment_tol"] == {"ppm": [-20, 20]}
    assert ot["deisotope"] is True
    assert "bucket_size" not in COMMUNITY_SAGE_PARAMS["database"]
