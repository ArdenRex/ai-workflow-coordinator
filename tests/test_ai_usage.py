"""B3: AI usage metering and caps. Proves: every model call is counted (counts only), the platform cap and the workspace cap stop calls
before they are made, a workspace's own key is not held to the operator's cap, the month rolls over, only admins can see or change it,
one workspace never sees or affects another's, the scheduler skips a workspace that is over its allowance, and nothing leaks."""
import json
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.config import Settings, get_settings
from app.llm import errors as llm_errors
from app.llm import usage as u
from app.llm.fake import FakeProvider
from app.llm.service import LLMService
from app.llm.types import LLMRequest, Message, MessageRole
from app.models import SystemEvent
from app.models.usage import AiUsageDaily, WorkspaceAiLimit
from app.models.workflows import WorkflowRunRecord, WorkflowScheduleRecord
from tests.test_agent_runs_api import intent_json, rig  # noqa: F401
from tests.test_llm_provider import URL, mk_llm_cred
from tests.test_ticker import a_pass, arm
from tests.test_workflow_api import PING, backdate, n

SECRET_PROMPT = "my-confidential-prompt-text-12345"


def req(text="hello"):
    return LLMRequest(messages=[Message(role=MessageRole.USER, content=text)])


def svc(db, provider=None, source="platform", **overrides):
    s = Settings(app_env="test", database_url="sqlite:///:memory:", _env_file=None, **overrides)
    return LLMService(db, provider or FakeProvider(), s, sleep=lambda _: None, source=source)


def go(s, ws="w1", text="hello"):
    return s.complete(workspace_id=ws, actor="u1", purpose="test_purpose", request=req(text))


def rows(db, ws="w1"):
    return list(db.scalars(select(AiUsageDaily).where(AiUsageDaily.workspace_id == ws)))


def cap_settings(app, settings, **kw):
    s = settings.model_copy(update=kw)
    app.dependency_overrides[get_settings] = lambda: s
    return s


# ------------------------------------------------------------------ metering
@pytest.mark.usefixtures("seed_workspaces")
class TestMetering:
    def test_a_call_is_counted_by_the_provider_token_counts_and_nothing_else(self, db_session):
        go(svc(db_session), text=SECRET_PROMPT)
        (r,) = rows(db_session)
        assert (r.calls, r.failed_calls, r.source) == (1, 0, "platform") and r.input_units > 0 and r.output_units > 0
        dump = json.dumps([[c.name, str(getattr(r, c.name))] for c in AiUsageDaily.__table__.c])
        assert SECRET_PROMPT not in dump and "[FAKE]" not in dump                      # counts only, never content

    def test_calls_the_same_day_add_to_one_row_per_source(self, db_session):
        go(svc(db_session)); go(svc(db_session)); go(svc(db_session, source="workspace"))
        got = {r.source: r.calls for r in rows(db_session)}
        assert got == {"platform": 2, "workspace": 1}

    def test_a_failed_call_is_counted_as_failed_and_uses_no_tokens(self, db_session):
        p = FakeProvider([llm_errors.LLMAuthError("bad key")])
        with pytest.raises(llm_errors.LLMAuthError):
            go(svc(db_session, p))
        (r,) = rows(db_session)
        assert (r.calls, r.failed_calls, r.input_units, r.output_units) == (1, 1, 0, 0)

    def test_a_workspace_only_ever_sees_its_own_totals(self, db_session):
        go(svc(db_session), ws="w1"); go(svc(db_session), ws="w2")
        assert u.month_totals(db_session, "w1")["platform"]["calls"] == 1
        assert u.month_totals(db_session, "w3")["platform"]["calls"] == 0


# ------------------------------------------------------------------ caps
@pytest.mark.usefixtures("seed_workspaces")
class TestCaps:
    def test_the_platform_cap_stops_the_next_call_before_it_is_made(self, db_session):
        p = FakeProvider()
        s = svc(db_session, p, ai_platform_monthly_cap_units=3)
        go(s)                                                                            # first call pushes usage over 3
        assert u.month_totals(db_session, "w1")["platform"]["units"] >= 3
        with pytest.raises(llm_errors.LLMBudgetExceededError) as ei:
            go(s)
        assert ei.value.scope == "platform" and ei.value.retryable is False and len(p.requests) == 1   # the provider was NOT called again
        assert u.month_totals(db_session, "w1")["platform"]["calls"] == 1                # a blocked call is not counted

    def test_a_workspace_using_its_own_key_is_not_held_to_the_platform_cap(self, db_session):
        db_session.add(AiUsageDaily(workspace_id="w1", day=u.today(), source="platform", calls=1, failed_calls=0, input_units=5000, output_units=0))
        db_session.commit()                                                              # platform use is already far over the cap
        s = svc(db_session, source="workspace", ai_platform_monthly_cap_units=1)
        for _ in range(3):
            go(s)                                                                         # never blocked
        assert u.month_totals(db_session, "w1")["workspace"]["calls"] == 3

    def test_the_workspace_cap_counts_both_keys(self, db_session):
        db_session.add(WorkspaceAiLimit(workspace_id="w1", monthly_cap_units=1000)); db_session.commit()
        go(svc(db_session))                                                              # small
        r = rows(db_session)[0]; r.input_units = 1000; db_session.commit()
        assert u.blocked_scope(db_session, Settings(_env_file=None), "w1", "workspace") == "workspace"
        with pytest.raises(llm_errors.LLMBudgetExceededError) as ei:
            go(svc(db_session, source="workspace"))
        assert ei.value.scope == "workspace"

    def test_a_cap_in_one_workspace_never_blocks_another(self, db_session):
        db_session.add(WorkspaceAiLimit(workspace_id="w1", monthly_cap_units=1000))
        db_session.add(AiUsageDaily(workspace_id="w1", day=u.today(), source="platform", calls=1, failed_calls=0, input_units=5000, output_units=0))
        db_session.commit()
        with pytest.raises(llm_errors.LLMBudgetExceededError):
            go(svc(db_session), ws="w1")
        go(svc(db_session), ws="w2")                                                     # unaffected

    def test_last_months_usage_does_not_count_this_month(self, db_session):
        last = u.month_start() - timedelta(days=1)
        db_session.add(AiUsageDaily(workspace_id="w1", day=last, source="platform", calls=9, failed_calls=0, input_units=10 ** 6, output_units=0))
        db_session.commit()
        go(svc(db_session, ai_platform_monthly_cap_units=100))                           # allowed: a new month
        assert u.month_totals(db_session, "w1", last)["platform"]["units"] == 10 ** 6

    def test_no_cap_means_unlimited(self, db_session):
        for _ in range(4):
            go(svc(db_session))
        assert u.blocked_scope(db_session, Settings(_env_file=None), "w1", "platform") is None

    def test_cap_settings_are_bounded(self):
        with pytest.raises(Exception):
            Settings(_env_file=None, ai_platform_monthly_cap_units=-1)
        with pytest.raises(Exception):
            Settings(_env_file=None, ai_usage_warn_percent=100)


# ------------------------------------------------------------------ HTTP
def usage_url(ws):
    return f"/workspaces/{ws['id']}/ai-usage"


def test_only_admins_and_owners_can_see_usage_and_outsiders_get_nothing(rig):
    client, hs, ws, other, _ = rig
    for who in ("owner", "admin"):
        r = client.get(usage_url(ws), headers=hs[who])
        assert r.status_code == 200, who
    for who in ("member", "viewer"):
        assert client.get(usage_url(ws), headers=hs[who]).status_code == 403
    assert client.get(usage_url(ws), headers=hs["outsider"]).status_code == 404
    assert client.get(usage_url(ws)).status_code == 401


def test_a_new_workspace_shows_zero_use_no_caps_and_status_ok(rig):
    client, hs, ws, _, _ = rig
    body = client.get(usage_url(ws), headers=hs["admin"]).json()
    assert (body["total_units"], body["calls"], body["status"], body["platform_cap_units"], body["workspace_cap_units"]) == (0, 0, "ok", None, None)
    assert body["source"] == "platform" and body["days"] == [] and body["percent"] is None


def test_a_real_ai_call_shows_up_and_a_member_can_still_use_the_ai(rig):
    client, hs, ws, other, script = rig
    script.append(intent_json())
    assert client.post(f"/workspaces/{ws['id']}/ai/understand", json={"message": "Check the status"}, headers=hs["member"]).status_code == 200
    body = client.get(usage_url(ws), headers=hs["owner"]).json()
    assert body["calls"] == 1 and body["total_units"] > 0 and body["platform_units"] == body["total_units"] and len(body["days"]) == 1
    assert client.get(usage_url(other), headers=hs["outsider"]).json()["calls"] == 0          # the other company sees none of it


def test_setting_a_cap_is_admin_only_bounded_audited_and_clearable(rig, db_session):
    client, hs, ws, _, _ = rig
    put = lambda who, v: client.put(f"{usage_url(ws)}/limit", json={"monthly_cap_units": v}, headers=hs[who])
    assert put("member", 50_000).status_code == 403 and put("viewer", 50_000).status_code == 403 and put("outsider", 50_000).status_code == 404
    for bad in (0, 10, -5, 10 ** 11):
        assert put("admin", bad).status_code == 422, bad
    assert client.put(f"{usage_url(ws)}/limit", json={"monthly_cap_units": 50_000, "x": 1}, headers=hs["admin"]).status_code == 422
    r = put("admin", 50_000)
    assert r.status_code == 200 and r.json()["workspace_cap_units"] == 50_000
    ev = db_session.scalar(select(SystemEvent).where(SystemEvent.event_type == "ai.limit_changed"))
    assert ev.workspace_id == ws["id"] and ev.payload == {"from": None, "to": 50_000}
    assert put("owner", None).json()["workspace_cap_units"] is None                        # null clears it
    assert db_session.scalar(select(SystemEvent).where(SystemEvent.event_type == "ai.limit_changed").order_by(SystemEvent.created_at.desc())).payload == {"from": 50_000, "to": None}


def test_reaching_the_cap_blocks_ai_requests_with_402_and_a_clear_status_until_it_is_raised(rig, db_session):
    client, hs, ws, other, script = rig
    assert client.put(f"{usage_url(ws)}/limit", json={"monthly_cap_units": 1_000}, headers=hs["admin"]).status_code == 200
    db_session.add(AiUsageDaily(workspace_id=ws["id"], day=u.today(), source="platform", calls=1, failed_calls=0, input_units=1_000, output_units=0))
    db_session.commit()
    script.append(intent_json())
    r = client.post(f"/workspaces/{ws['id']}/ai/understand", json={"message": "Check the status"}, headers=hs["member"])
    assert r.status_code == 402 and "allowance" in r.json()["detail"] and "1000" not in r.text
    body = client.get(usage_url(ws), headers=hs["admin"]).json()
    assert (body["status"], body["blocked_by"], body["percent"]) == ("blocked", "workspace", 100)
    script.append(intent_json())
    assert client.post(f"/workspaces/{other['id']}/ai/understand", json={"message": "Check the status"}, headers=hs["outsider"]).status_code == 200
    assert client.put(f"{usage_url(ws)}/limit", json={"monthly_cap_units": 5_000}, headers=hs["admin"]).json()["status"] == "ok"
    script.append(intent_json())
    assert client.post(f"/workspaces/{ws['id']}/ai/understand", json={"message": "Check the status"}, headers=hs["member"]).status_code == 200


def test_the_platform_cap_shows_as_read_only_and_warns_near_the_limit(rig, app, settings, db_session):
    client, hs, ws, _, _ = rig
    cap_settings(app, settings, ai_platform_monthly_cap_units=10_000, ai_usage_warn_percent=80)
    db_session.add(AiUsageDaily(workspace_id=ws["id"], day=u.today(), source="platform", calls=2, failed_calls=0, input_units=8_500, output_units=0))
    db_session.commit()
    body = client.get(usage_url(ws), headers=hs["admin"]).json()
    assert (body["platform_cap_units"], body["status"], body["percent"]) == (10_000, "warning", 85)
    assert client.put(f"{usage_url(ws)}/limit", json={"monthly_cap_units": 20_000}, headers=hs["admin"]).json()["platform_cap_units"] == 10_000


def test_a_workspace_with_its_own_key_is_reported_as_such_and_ignores_the_platform_cap(rig, app, settings, db_session):
    client, hs, ws, _, _ = rig
    cap_settings(app, settings, ai_platform_monthly_cap_units=1_000)
    assert mk_llm_cred(client, hs["owner"], ws, "sk-ownkey-1234567").status_code == 201
    db_session.add(AiUsageDaily(workspace_id=ws["id"], day=u.today(), source="workspace", calls=1, failed_calls=0, input_units=900_000, output_units=0))
    db_session.commit()
    body = client.get(usage_url(ws), headers=hs["admin"]).json()
    assert body["source"] == "workspace" and body["status"] == "ok" and body["own_key_units"] == 900_000 and body["percent"] is None


# ------------------------------------------------------------------ scheduler
def test_the_scheduler_skips_a_workspace_over_its_allowance_and_leaves_its_task_due(rig, app, db_session, settings):
    client, hs, ws, other, script = rig
    arm(client, hs["admin"], ws)
    backdate(db_session)
    script.extend(PING)
    assert client.put(f"{usage_url(ws)}/limit", json={"monthly_cap_units": 1_000}, headers=hs["admin"]).status_code == 200
    db_session.add(AiUsageDaily(workspace_id=ws["id"], day=u.today(), source="platform", calls=1, failed_calls=0, input_units=2_000, output_units=0))
    db_session.commit()
    out = a_pass(app, db_session, settings)
    assert (out.workspaces, out.over_budget, out.fired) == (0, 1, 0)
    assert n(db_session, WorkflowRunRecord) == 0
    sch = db_session.scalar(select(WorkflowScheduleRecord).where(WorkflowScheduleRecord.workspace_id == ws["id"]))
    assert sch.enabled and sch.fired_count == 0                                            # still armed and still due
    assert client.put(f"{usage_url(ws)}/limit", json={"monthly_cap_units": None}, headers=hs["admin"]).status_code == 200
    again = a_pass(app, db_session, settings)                                               # cap lifted: it runs
    assert (again.over_budget, again.fired) == (0, 1)


# ------------------------------------------------------------------ privacy
def test_usage_is_in_the_workspace_export_without_secrets_and_is_deleted_with_the_workspace(rig, db_session):
    client, hs, ws, _, script = rig
    script.append(intent_json())
    client.post(f"/workspaces/{ws['id']}/ai/understand", json={"message": "Check the status"}, headers=hs["member"])
    client.put(f"{usage_url(ws)}/limit", json={"monthly_cap_units": 50_000}, headers=hs["owner"])
    exp = client.get(f"/workspaces/{ws['id']}/export", headers=hs["owner"])
    assert exp.status_code == 200, exp.text
    doc = exp.json()
    assert doc["ai_usage_daily"][0]["calls"] == 1 and doc["workspace_ai_limits"][0]["monthly_cap_units"] == 50_000
    from app.privacy.erasure import delete_workspace_data
    delete_workspace_data(db_session, ws["id"]); db_session.commit()
    assert not rows(db_session, ws["id"]) and db_session.scalar(select(WorkspaceAiLimit)) is None
