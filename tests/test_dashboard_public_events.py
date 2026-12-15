"""Public maintenance log and column age (found on the live site 2026-12-15)."""

import pytest
from fastapi.testclient import TestClient

from stan import db
from stan.dashboard import server


@pytest.mark.parametrize("readonly,operator,expected", [
    (True, False, "someone"),
    (True, True, "someone@example.edu"),
    (False, False, "someone@example.edu"),
])
def test_visitors_do_not_get_email_addresses(monkeypatch, readonly, operator, expected):
    monkeypatch.setattr(db, "get_events", lambda **k: [{"id": 1, "created_by": "someone@example.edu"},
                                                       {"id": 2, "created_by": None}])
    monkeypatch.setattr(server, "is_readonly", lambda: readonly)
    monkeypatch.setattr("stan.dashboard.auth.is_privileged", lambda request: operator)
    got = TestClient(server.app).get("/api/instruments/X/events").json()
    assert [e["created_by"] for e in got] == [expected, None]


def test_column_age_is_unknown_without_a_logged_change(tmp_path):
    path = tmp_path / "stan.db"
    db.init_db(path)
    for day in ("1980-01-02", "2026-11-26"):
        db.insert_run(instrument="Exploris", run_name=f"{day}.raw", raw_path=f"/x/{day}.raw", mode="DIA",
                      metrics={"n_precursors": 10}, run_date=f"{day}T00:00:00+00:00", db_path=path)
    life = db.get_column_lifetime("Exploris", db_path=path)
    assert life["column_installed"] is None
    assert life["qc_runs_since_change"] == 2
    assert life["days_on_column"] == 0
    assert life["depth_trend_pct_per_week"] is None
