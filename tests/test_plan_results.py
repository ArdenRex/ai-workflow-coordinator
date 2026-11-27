"""A3: reading what a finished plan produced. Creator only, scoped to the plan's own executions, redacted, bounded, audited."""
import json

from sqlalchemy import select

from app.models import SystemEvent, ToolExecution
from app.models.orchestration import PlanStepRecord
from tests.test_agent_runs_api import rig, writer  # noqa: F401
from tests.test_plans_api import CANARY, PING, WRITE, base, create, run_body, st


def finished_plan(client, hs, ws, script, who="member", text="Check system status"):
    r = create(client, hs[who], ws, script, [st("a", text=text)], *PING)
    pid = r.json()["plan"]["id"]
    script.extend(PING)
    out = client.post(f"{base(ws)}/{pid}/run", json=run_body(r), headers=hs[who])
    assert out.json()["plan"]["status"] == "succeeded", out.text
    return pid


def results(client, ws, pid, h):
    return client.get(f"{base(ws)}/{pid}/results", headers=h)


def test_the_creator_reads_the_stored_output_of_each_finished_step(rig, db_session):
    client, hs, ws, _, script = rig
    pid = finished_plan(client, hs, ws, script)
    r = results(client, ws, pid, hs["member"])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["plan_id"] == pid and body["status"] == "succeeded" and len(body["results"]) == 1
    step = body["results"][0]
    execution = db_session.scalar(select(ToolExecution).where(ToolExecution.requested_by.isnot(None)))
    assert step["step"] == "a" and step["status"] == "succeeded" and step["outcome"] == "executed"
    assert step["tool_id"] == execution.tool_id and step["kind"] is None and step["truncated"] is False
    assert isinstance(step["output"], dict) and step["output"] == execution.output
    assert r.headers["cache-control"] == "no-store"


def test_reading_results_is_audited_with_ids_and_a_count_only(rig, db_session):
    client, hs, ws, _, script = rig
    pid = finished_plan(client, hs, ws, script, text=CANARY)
    r = results(client, ws, pid, hs["member"])
    events = [e for e in db_session.scalars(select(SystemEvent)) if e.event_type == "orchestration.results_read"]
    assert len(events) == 1 and events[0].payload == {"plan_id": pid, "steps_with_output": 1}
    assert events[0].actor and CANARY not in json.dumps(events[0].payload) and CANARY not in r.text   # the goal text is never returned


def test_only_the_creator_can_read_results_not_even_an_admin(rig, db_session):
    client, hs, ws, other, script = rig
    pid = finished_plan(client, hs, ws, script)
    assert client.get(f"{base(ws)}/{pid}", headers=hs["admin"]).status_code == 200            # admins may see that it exists
    for who in ("admin", "member2", "outsider"):
        assert results(client, ws, pid, hs[who]).status_code == 404
    assert results(client, ws, pid, hs["viewer"]).status_code == 403
    assert client.get(f"{base(ws)}/{pid}/results").status_code == 401
    assert client.get(f"/workspaces/{other['id']}/plans/{pid}/results", headers=hs["outsider"]).status_code == 404
    assert not [e for e in db_session.scalars(select(SystemEvent)) if e.event_type == "orchestration.results_read"]   # refusals read nothing
    assert results(client, ws, "no-such-plan", hs["member"]).status_code == 404


def test_secret_looking_keys_are_redacted_and_oversized_output_is_withheld(rig, db_session):
    client, hs, ws, _, script = rig
    pid = finished_plan(client, hs, ws, script)
    ex = db_session.scalar(select(ToolExecution))
    ex.output = {"ok": True, "api_key": "sk-LEAK", "nested": {"password": "hunter2", "items": [{"auth_token": "t"}]}}
    db_session.commit()
    body = results(client, ws, pid, hs["member"]).json()["results"][0]
    assert body["output"]["ok"] is True and "sk-LEAK" not in json.dumps(body) and "hunter2" not in json.dumps(body)
    assert body["output"]["api_key"] == "[REDACTED]" and body["output"]["nested"]["items"][0]["auth_token"] == "[REDACTED]"
    ex.output = {"blob": "x" * 70_000}
    db_session.commit()
    big = results(client, ws, pid, hs["member"]).json()["results"][0]
    assert big["output"] is None and big["truncated"] is True


def test_a_step_never_shows_an_execution_that_is_not_the_creators_own(rig, db_session):
    client, hs, ws, _, script = rig
    pid = finished_plan(client, hs, ws, script)
    ex = db_session.scalar(select(ToolExecution))
    ex.requested_by = "someone-else"
    db_session.commit()
    assert results(client, ws, pid, hs["member"]).json()["results"][0]["output"] is None
    step = db_session.scalar(select(PlanStepRecord))
    step.result = {**step.result, "execution_id": "does-not-exist"}
    db_session.commit()
    gone = results(client, ws, pid, hs["member"])
    assert gone.status_code == 200 and gone.json()["results"][0]["output"] is None            # no error that reveals anything


def test_the_four_ready_made_reports_are_labelled_so_the_app_can_lay_them_out(rig, db_session):
    client, hs, ws, _, script = rig
    pid = finished_plan(client, hs, ws, script)
    ex = db_session.scalar(select(ToolExecution))
    for tool, kind in (("insight.attention.read", "attention"), ("insight.changes.read", "changes"),
                       ("insight.meetings.read", "meetings"), ("sales.opportunity.list", "opportunities"), ("system.ping", None)):
        ex.tool_id = tool
        db_session.commit()
        assert results(client, ws, pid, hs["member"]).json()["results"][0]["kind"] == kind


def test_a_plan_that_has_not_produced_anything_returns_steps_without_output(writer, db_session):
    client, hs, ws, _, script = writer
    r = create(client, hs["member"], ws, script, [st("w", "task_writer")], *WRITE, execute=True)
    assert r.json()["drive_state"] == "paused_approval"
    body = results(client, ws, r.json()["plan"]["id"], hs["member"]).json()
    assert body["status"] == "running" and body["results"][0]["output"] is None and body["results"][0]["status"] == "waiting_approval"
