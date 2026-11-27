"""C7: audit export by date. Proves: UTC day boundaries are inclusive; open-ended ranges work; event filter works; only audit:read roles may use it;
another workspace's events never appear; the row cap reports truncation; bad ranges are refused; the export itself is recorded (counts and dates only)."""
from datetime import datetime, timedelta, timezone

import pytest

from app.api import approvals as ap
from app.models.kernel import SystemEvent
from tests.test_agent_runs_api import rig  # noqa: F401


def url(ws):
    return f"/workspaces/{ws['id']}/activity/export"


def add(db, ws, when, etype="execution.created"):
    ev = SystemEvent(workspace_id=ws["id"], event_type=etype, payload={}, created_at=when)
    db.add(ev); db.commit()
    return ev.id


def utc(y, m, d, h=0, mi=0, s=0):
    return datetime(y, m, d, h, mi, s, tzinfo=timezone.utc)


@pytest.fixture
def seeded(rig, db_session):
    client, hs, ws, other, _ = rig
    ids = {
        "before": add(db_session, ws, utc(2026, 3, 9, 23, 59, 59)),
        "first": add(db_session, ws, utc(2026, 3, 10, 0, 0, 0)),
        "mid": add(db_session, ws, utc(2026, 3, 11, 12), "approval.requested"),
        "last": add(db_session, ws, utc(2026, 3, 12, 23, 59, 59)),
        "after": add(db_session, ws, utc(2026, 3, 13, 0, 0, 0)),
        "foreign": add(db_session, other, utc(2026, 3, 11, 12)),
    }
    return client, hs, ws, other, ids


def got(r):
    assert r.status_code == 200, r.text
    return {e["id"] for e in r.json()["events"]}


def test_day_boundaries_are_inclusive_and_utc(seeded):
    client, hs, ws, other, ids = seeded
    r = client.post(url(ws), json={"start": "2026-03-10", "end": "2026-03-12"}, headers=hs["admin"])
    assert got(r) == {ids["first"], ids["mid"], ids["last"]}
    assert r.json()["count"] == 3 and r.json()["truncated"] is False


def test_open_ended_ranges_and_event_filter(seeded):
    client, hs, ws, other, ids = seeded
    assert {ids["last"], ids["after"]} <= got(client.post(url(ws), json={"start": "2026-03-12"}, headers=hs["admin"]))
    assert ids["after"] not in got(client.post(url(ws), json={"end": "2026-03-12"}, headers=hs["admin"]))
    only = got(client.post(url(ws), json={"event_type": "approval.requested"}, headers=hs["admin"]))
    assert only == {ids["mid"]}


def test_only_audit_readers_and_never_another_workspace(seeded):
    client, hs, ws, other, ids = seeded
    for who in ("member", "viewer"):
        assert client.post(url(ws), json={}, headers=hs[who]).status_code == 403
    assert client.post(url(ws), json={}, headers=hs["outsider"]).status_code == 404
    assert client.post(url(ws)).status_code in (401, 422) and client.post(url(ws), json={}).status_code == 401
    assert ids["foreign"] not in got(client.post(url(ws), json={}, headers=hs["owner"]))
    assert ids["foreign"] in got(client.post(url(other), json={}, headers=hs["outsider"]))


def test_bad_ranges_are_refused_with_fixed_text(seeded):
    client, hs, ws, *_ = seeded
    r = client.post(url(ws), json={"start": "2026-03-12", "end": "2026-03-10"}, headers=hs["admin"])
    assert r.status_code == 422 and r.json()["detail"]["code"] == "invalid_range"
    r = client.post(url(ws), json={"start": "2025-01-01", "end": "2026-03-10"}, headers=hs["admin"])
    assert r.status_code == 422 and r.json()["detail"]["code"] == "range_too_long"
    assert client.post(url(ws), json={"start": "not-a-date"}, headers=hs["admin"]).status_code == 422
    assert client.post(url(ws), json={"surprise": 1}, headers=hs["admin"]).status_code == 422


def test_the_row_cap_is_reported(seeded, monkeypatch):
    client, hs, ws, *_ = seeded
    monkeypatch.setattr(ap, "EXPORT_MAX_ROWS", 2)
    j = client.post(url(ws), json={"start": "2026-03-10", "end": "2026-03-12"}, headers=hs["admin"]).json()
    assert j["count"] == 2 and j["truncated"] is True and len(j["events"]) == 2
    assert j["events"][0]["created_at"] >= j["events"][1]["created_at"]          # newest first, so the cap drops the oldest


def test_the_export_is_itself_recorded_with_counts_and_dates_only(seeded, db_session):
    client, hs, ws, *_ = seeded
    client.post(url(ws), json={"start": "2026-03-10", "end": "2026-03-12", "event_type": "approval.requested"}, headers=hs["admin"])
    ev = db_session.query(SystemEvent).filter_by(workspace_id=ws["id"], event_type="audit.exported").one()
    me = client.get("/auth/me", headers=hs["admin"]).json()["id"]
    assert ev.actor == me
    assert ev.payload == {"rows": 1, "truncated": False, "start": "2026-03-10", "end": "2026-03-12", "filtered": True}
    seen = client.get(f"/workspaces/{ws['id']}/activity?event_type=audit.exported", headers=hs["admin"]).json()
    assert len(seen) == 1 and seen[0]["details"] == {}                             # visible in the trail; the payload stays out of it


def test_the_one_year_limit_is_exact(seeded):
    client, hs, ws, *_ = seeded
    assert client.post(url(ws), json={"start": "2026-03-10", "end": "2027-03-10"}, headers=hs["admin"]).status_code == 200      # 365 days apart
    assert client.post(url(ws), json={"start": "2026-03-10", "end": "2027-03-11"}, headers=hs["admin"]).status_code == 422      # 366 days apart
