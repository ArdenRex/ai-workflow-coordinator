"""A7b: the scheduler worker. Proves recurring tasks run without anyone pressing a button, as the admin who armed them,
one workspace at a time, with no new way in."""
import threading
from contextlib import contextmanager

import pytest
from sqlalchemy import select

from app.config import Settings
from app.llm import errors as llm_errors
from app.llm.credentials import workspace_llm
from app.models.workflows import WorkflowRunRecord, WorkflowScheduleRecord
from app.workflows import ticker
from tests.test_workflow_api import HOUR, PING, backdate, base, define, n, sched_body, wf
from tests.test_agent_runs_api import rig  # noqa: F401


def arm(client, h, ws):
    assert define(client, h, ws, wf(triggers=[{"type": "schedule", "interval_seconds": HOUR}])).status_code in (200, 201)
    assert client.post(f"{base(ws)}/workflow-schedules", json=sched_body(), headers=h).status_code == 200


def a_pass(app, db_session, settings, llm_for=workspace_llm):
    return ticker.run_pass(settings, lambda: db_session, app.state.agent_registry, app.state.tool_registry, llm_for)


def test_a_pass_with_nothing_due_does_no_work_and_never_asks_for_a_model(rig, app, db_session, settings):
    client, hs, ws, _, _ = rig
    arm(client, hs["admin"], ws)                                   # armed, but not due for an hour

    def never(*a, **k):
        raise AssertionError("a model was requested although nothing was due")
    out = a_pass(app, db_session, settings, never)
    assert (out.workspaces, out.fired, out.driven, out.no_model) == (0, 0, 0, 0) and n(db_session, WorkflowRunRecord) == 0


def test_a_pass_fires_and_drives_a_due_task_as_the_admin_who_armed_it_and_only_once(rig, app, db_session, settings):
    client, hs, ws, _, script = rig
    arm(client, hs["admin"], ws)
    backdate(db_session)
    script.extend(PING)
    out = a_pass(app, db_session, settings)
    assert (out.workspaces, out.fired, out.driven, out.errors) == (1, 1, 1, {})
    run = db_session.scalar(select(WorkflowRunRecord))
    assert run.trigger_type == "schedule" and run.status.value == "succeeded" and run.workspace_id == ws["id"]
    admin = client.get("/auth/me", headers=hs["admin"]).json()["id"]
    assert run.requested_by == admin                              # the run belongs to the admin who turned it on
    again = a_pass(app, db_session, settings)
    assert again.workspaces == 0 and n(db_session, WorkflowRunRecord) == 1


def test_a_workspace_without_a_usable_model_is_skipped_and_never_blocks_another(rig, app, db_session, settings):
    client, hs, ws, other, script = rig
    arm(client, hs["admin"], ws)
    assert define(client, hs["outsider"], other, wf(triggers=[{"type": "schedule", "interval_seconds": HOUR}])).status_code in (200, 201)
    assert client.post(f"{base(other)}/workflow-schedules", json=sched_body(), headers=hs["outsider"]).status_code == 200
    backdate(db_session)
    script.extend(PING)

    @contextmanager
    def llm_for(db, st, workspace_id, **kw):
        if workspace_id == ws["id"]:
            raise llm_errors.LLMConfigError("no key")
        with workspace_llm(db, st, workspace_id, **kw) as llm:
            yield llm
    out = a_pass(app, db_session, settings, llm_for)
    assert (out.workspaces, out.no_model, out.fired) == (1, 1, 1)
    runs = list(db_session.scalars(select(WorkflowRunRecord)))
    assert [r.workspace_id for r in runs] == [other["id"]]        # only the workspace with a model ran, and only its own work
    skipped = db_session.scalar(select(WorkflowScheduleRecord).where(WorkflowScheduleRecord.workspace_id == ws["id"]))
    assert skipped.enabled and skipped.fired_count == 0           # still armed and still due, nothing half-started


def test_a_removed_admins_task_switches_itself_off_instead_of_running(rig, app, db_session, settings):
    client, hs, ws, _, script = rig
    arm(client, hs["admin"], ws)
    admin = client.get("/auth/me", headers=hs["admin"]).json()["id"]
    assert client.delete(f"{base(ws)}/members/{admin}", headers=hs["owner"]).status_code == 204
    backdate(db_session)
    script.extend(PING)
    out = a_pass(app, db_session, settings)
    assert out.disabled == 1 and out.fired == 0 and n(db_session, WorkflowRunRecord) == 0
    sched = db_session.scalar(select(WorkflowScheduleRecord))
    assert sched.enabled is False and sched.disabled_reason == "owner_unavailable"


def test_the_worker_keeps_going_after_a_failed_pass_and_stops_when_told(settings, monkeypatch):
    calls, stop = [], threading.Event()

    def fake_pass(*a, **k):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("database briefly down")
        stop.set()
        return ticker.PassResult()
    monkeypatch.setattr(ticker, "run_pass", fake_pass)
    ticker.serve(settings, stop=stop)
    assert len(calls) == 2


def test_once_runs_exactly_one_pass(settings, monkeypatch):
    calls = []
    monkeypatch.setattr(ticker, "run_pass", lambda *a, **k: calls.append(1) or ticker.PassResult(fired=3))
    assert ticker.serve(settings, once=True).fired == 3 and calls == [1]


def test_worker_settings_are_bounded():
    assert Settings(app_env="test", _env_file=None).scheduler_interval_seconds == 60
    for bad in ({"scheduler_interval_seconds": 5}, {"scheduler_interval_seconds": 7200}, {"scheduler_max_workspaces": 0}):
        with pytest.raises(ValueError):
            Settings(app_env="test", _env_file=None, **bad)


def test_the_worker_cannot_be_started_or_driven_over_http_and_is_not_imported_by_the_app(app):
    paths = app.openapi()["paths"]
    assert "ticker" not in " ".join(paths)
    assert list(paths["/workspaces/{workspace_id}/workflow-scheduler"]) == ["get"]      # read-only status, nothing that starts work
    import app.main as main
    assert "ticker" not in open(main.__file__).read()


# ------------------------------------------------------------------ heartbeat
from datetime import timedelta  # noqa: E402

from app.models.base import utcnow  # noqa: E402
from app.models.scheduler import SchedulerHeartbeat  # noqa: E402


def status(client, h, ws):
    return client.get(f"{base(ws)}/workflow-scheduler", headers=h)


def test_status_is_never_until_the_worker_has_reported_then_running(rig, db_session, settings):
    client, hs, ws, _, _ = rig
    assert status(client, hs["member"], ws).json() == {"state": "never", "last_beat_at": None, "interval_seconds": None}
    ticker.record_heartbeat(settings, lambda: db_session)
    out = status(client, hs["member"], ws).json()
    assert out["state"] == "running" and out["interval_seconds"] == settings.scheduler_interval_seconds and out["last_beat_at"]
    ticker.record_heartbeat(settings, lambda: db_session)                  # a second beat updates the one row
    assert n(db_session, SchedulerHeartbeat) == 1


def test_status_turns_stale_after_three_missed_intervals_and_recovers(rig, db_session, settings):
    client, hs, ws, _, _ = rig
    ticker.record_heartbeat(settings, lambda: db_session)
    row = db_session.scalar(select(SchedulerHeartbeat))
    row.beat_at = utcnow() - timedelta(seconds=2 * row.interval_seconds); db_session.commit()
    assert status(client, hs["member"], ws).json()["state"] == "running"   # two intervals late is still within the grace
    row.beat_at = utcnow() - timedelta(seconds=4 * row.interval_seconds); db_session.commit()
    assert status(client, hs["member"], ws).json()["state"] == "stale"
    ticker.record_heartbeat(settings, lambda: db_session)
    assert status(client, hs["member"], ws).json()["state"] == "running"


def test_status_needs_a_signed_in_member_of_that_workspace_who_can_run_tasks(rig, db_session, settings):
    client, hs, ws, other, _ = rig
    ticker.record_heartbeat(settings, lambda: db_session)
    assert client.get(f"{base(ws)}/workflow-scheduler").status_code == 401
    assert status(client, hs["viewer"], ws).status_code == 403             # no agent:run
    assert status(client, hs["outsider"], ws).status_code in (403, 404)    # not a member of this workspace
    body = status(client, hs["member"], ws).json()
    assert set(body) == {"state", "last_beat_at", "interval_seconds"}      # a timestamp and a word, no tenant data


def test_serve_writes_a_heartbeat_after_each_completed_pass_and_not_after_a_failed_one(settings, monkeypatch):
    beats, stop = [], threading.Event()
    monkeypatch.setattr(ticker, "record_heartbeat", lambda *a, **k: beats.append(1))
    calls = []

    def fake_pass(*a, **k):
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("down")
        stop.set()
        return ticker.PassResult()
    monkeypatch.setattr(ticker, "run_pass", fake_pass)
    ticker.serve(settings, stop=stop)
    assert len(calls) == 2 and beats == [1]                                 # the failed pass left no heartbeat
