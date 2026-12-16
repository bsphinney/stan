"""The hosted dashboard's copy of PG must survive a dropped connection."""

import sys
import types

from stan import db_pg
from stan.sync.pg_to_sqlite import _DETAIL_TABLES


def test_connections_use_keepalives(monkeypatch):
    seen = {}
    fake = types.SimpleNamespace(connect=lambda **k: seen.update(k) or "conn", OperationalError=OSError)
    monkeypatch.setitem(sys.modules, "psycopg2", fake)
    monkeypatch.setattr(db_pg, "_resolve_pgpassword", lambda: "x")
    assert db_pg._connect_with_retry() == "conn"
    assert seen["keepalives"] == 1
    assert seen["keepalives_idle"] + seen["keepalives_interval"] * seen["keepalives_count"] <= 60


def test_the_large_cloud_table_is_copied_last():
    assert _DETAIL_TABLES[-1] == "drift_peak_clouds"
