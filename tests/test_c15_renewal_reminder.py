"""C15: "renews in N days" reminder. Proves: a confirmed owner gets one reminder per period end, only inside the window, with plan and date only;
wording is "renews" or "ends" according to what will really happen; admins, members, unconfirmed owners and other workspaces are never emailed;
only active plans count; a new period gets a new reminder; the claim is one atomic UPDATE (a second worker cannot also send); a workspace with no
confirmed owner is skipped without being marked; off switches, missing email and a failing provider never raise; the worker calls it."""
from datetime import timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy import event, select, text

from app.config import Settings
from app.email.sender import MemorySender
from app.email import templates
from app.models.base import utcnow
from app.models.billing import WorkspaceSubscription as Sub
from app.workflows.alerts import send_renewal_reminders
from tests.test_agent_runs_api import rig  # noqa: F401
from tests.test_c3_emails import cfg, confirm


def sub(db, ws_id, days, status="active", cancel=False):
    row = db.scalar(select(Sub).where(Sub.workspace_id == ws_id))
    end = utcnow() + timedelta(days=days)
    if row is None:
        row = Sub(workspace_id=ws_id, status=status, current_period_end=end, cancel_at_period_end=cancel)
        db.add(row)
    else:
        row.status, row.current_period_end, row.cancel_at_period_end = status, end, cancel
    db.commit()
    return row


def conf(settings, **kw):
    return cfg(settings, billing_enabled=True, **kw)


def run(db, mail, s):
    return send_renewal_reminders(s, lambda: db, mail)


def test_one_reminder_per_period_to_confirmed_owners_only_with_plan_and_date_only(rig, db_session, settings):
    client, hs, ws, other, _ = rig
    confirm(db_session, "owner", "admin", "member", "viewer")
    sub(db_session, ws["id"], 6)
    s, mail = conf(settings), MemorySender()
    assert run(db_session, mail, s) == 1
    m = mail.sent[0]
    assert m.to == "owner@x.com" and m.subject == "Your plan renews soon" and ws["name"] not in m.subject
    assert ws["name"] in m.text and "renews on" in m.text and "https://app.example.com" in m.text
    assert "$" not in m.text and "card" not in m.text.lower().replace("your saved payment method", "")
    assert run(db_session, mail, s) == 0 and len(mail.sent) == 1                      # once per period end
    assert db_session.scalar(select(Sub.renewal_reminded_for).where(Sub.workspace_id == ws["id"])) is not None


def test_an_unconfirmed_owner_and_other_workspaces_are_never_emailed(rig, db_session, settings):
    client, hs, ws, other, _ = rig
    confirm(db_session, "admin", "member")                                            # the owner stays unconfirmed
    sub(db_session, ws["id"], 3)
    s, mail = conf(settings), MemorySender()
    assert run(db_session, mail, s) == 0 and mail.sent == []
    confirm(db_session, "outsider")
    assert run(db_session, mail, s) == 0 and mail.sent == []                          # the other workspace has no subscription of its own


def test_a_workspace_with_no_confirmed_owner_is_not_marked_so_a_later_confirmation_still_gets_it(rig, db_session, settings):
    client, hs, ws, other, _ = rig
    sub(db_session, ws["id"], 5)
    s, mail = conf(settings), MemorySender()
    assert run(db_session, mail, s) == 0
    assert db_session.scalar(select(Sub.renewal_reminded_for).where(Sub.workspace_id == ws["id"])) is None
    confirm(db_session, "owner")
    assert run(db_session, mail, s) == 1


def test_only_the_window_counts(rig, db_session, settings):
    client, hs, ws, other, _ = rig
    confirm(db_session, "owner")
    s, mail = conf(settings), MemorySender()
    sub(db_session, ws["id"], 10)
    assert run(db_session, mail, s) == 0                                              # too early
    sub(db_session, ws["id"], -1)
    assert run(db_session, mail, s) == 0                                              # already past: the renewal webhook handles that
    sub(db_session, ws["id"], 7 - 0.01)
    assert run(db_session, mail, s) == 1                                              # just inside 7 days
    sub(db_session, ws["id"], 3)
    assert run(db_session, mail, conf(settings, renewal_reminder_days=2)) == 0       # the setting moves the window


@pytest.mark.parametrize("status", ["past_due", "trialing", "canceled", "unpaid", "incomplete", "revoked"])
def test_only_active_plans_are_reminded(rig, db_session, settings, status):
    client, hs, ws, other, _ = rig
    confirm(db_session, "owner")
    sub(db_session, ws["id"], 4, status=status)
    mail = MemorySender()
    assert run(db_session, mail, conf(settings)) == 0 and mail.sent == []


def test_a_plan_set_to_end_says_it_ends_not_that_it_renews(rig, db_session, settings):
    client, hs, ws, other, _ = rig
    confirm(db_session, "owner")
    sub(db_session, ws["id"], 5, cancel=True)
    mail = MemorySender()
    assert run(db_session, mail, conf(settings)) == 1
    m = mail.sent[0]
    assert m.subject == "Your paid plan is about to end" and "renews" not in m.text and "will stop on" in m.text and "free plan" in m.text


def test_a_new_period_gets_a_new_reminder(rig, db_session, settings):
    client, hs, ws, other, _ = rig
    confirm(db_session, "owner")
    s, mail = conf(settings), MemorySender()
    sub(db_session, ws["id"], 6)
    assert run(db_session, mail, s) == 1
    sub(db_session, ws["id"], 36)                                                     # renewed: the period end moved a month on
    assert run(db_session, mail, s) == 0
    sub(db_session, ws["id"], 6.5)                                                    # a month later, inside the window again
    assert run(db_session, mail, s) == 1 and len(mail.sent) == 2


def test_a_second_worker_cannot_also_send_because_the_claim_is_one_atomic_update(rig, db_session, settings):
    client, hs, ws, other, _ = rig
    confirm(db_session, "owner")
    sub(db_session, ws["id"], 5)
    s, mail = conf(settings), MemorySender()
    fired = {"done": False}

    @event.listens_for(db_session.get_bind(), "before_cursor_execute")
    def other_worker(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("UPDATE WORKSPACE_SUBSCRIPTIONS") and not fired["done"]:
            fired["done"] = True                                                      # between our read and our claim, another worker claims it
            conn.execute(text("UPDATE workspace_subscriptions SET renewal_reminded_for = current_period_end"))
    try:
        assert run(db_session, mail, s) == 0 and mail.sent == []
    finally:
        event.remove(db_session.get_bind(), "before_cursor_execute", other_worker)
    assert fired["done"]


def test_switches_missing_email_and_a_failing_provider_never_raise(rig, db_session, settings):
    client, hs, ws, other, _ = rig
    confirm(db_session, "owner")
    sub(db_session, ws["id"], 5)
    for s in (conf(settings, renewal_reminders_enabled=False), cfg(settings, billing_enabled=False), conf(settings, frontend_url="")):
        mail = MemorySender()
        assert run(db_session, mail, s) == 0 and mail.sent == []
        assert db_session.scalar(select(Sub.renewal_reminded_for).where(Sub.workspace_id == ws["id"])) is None   # nothing marked
    off = MemorySender(); off.available = False
    assert run(db_session, off, conf(settings)) == 0 and off.calls == 0
    assert run(db_session, MemorySender(fail=True), conf(settings)) == 0              # a failed send never raises; it is marked, so not repeated
    assert run(db_session, MemorySender(), conf(settings)) == 0


def test_the_emails_escape_the_workspace_name_and_say_nothing_about_money():
    for make in (templates.plan_renewal_reminder, templates.plan_ending_reminder):
        m = make("AIOS", "o@x.com", "<script>alert(1)</script>", "01 January 2027", "https://app.example.com")
        assert "<script>" not in m.html and "&lt;script&gt;" in m.html
        assert "01 January 2027" in m.text and "$" not in m.text and "price" not in m.text.lower()


def test_the_setting_is_bounded():
    base = dict(app_env="test", database_url="sqlite://", _env_file=None)
    assert Settings(**base).renewal_reminder_days == 7 and Settings(**base).renewal_reminders_enabled is True
    for bad in (0, 31, -1):
        with pytest.raises(ValidationError):
            Settings(**base, renewal_reminder_days=bad)
    assert Settings(**base, renewal_reminder_days=30).renewal_reminder_days == 30


def test_the_worker_calls_it_every_pass(monkeypatch, settings):
    import app.agents.starter as starter
    import app.runtime as runtime
    from app.workflows import ticker
    calls = []
    monkeypatch.setattr(runtime, "build_runtime", lambda s: (None, type("C", (), {"close": lambda self: None})()))
    monkeypatch.setattr(starter, "build_agent_registry", lambda tools: None)
    monkeypatch.setattr(ticker, "run_pass", lambda *a, **k: ticker.PassResult())
    monkeypatch.setattr(ticker, "record_heartbeat", lambda *a, **k: None)
    monkeypatch.setattr(ticker, "get_session_factory", lambda: (lambda: None))
    monkeypatch.setattr(ticker, "send_approval_alerts", lambda *a, **k: 0)
    monkeypatch.setattr(ticker, "send_usage_alerts", lambda *a, **k: 0)
    monkeypatch.setattr(ticker, "send_renewal_reminders", lambda *a, **k: calls.append("renewal") or 0)
    ticker.serve(settings, once=True)
    assert calls == ["renewal"]


def test_an_inactive_workspace_is_not_emailed(rig, db_session, settings):
    from app.models.identity import Workspace
    client, hs, ws, other, _ = rig
    confirm(db_session, "owner")
    sub(db_session, ws["id"], 5)
    db_session.get(Workspace, ws["id"]).is_active = False; db_session.commit()
    mail = MemorySender()
    assert run(db_session, mail, conf(settings)) == 0 and mail.sent == []
