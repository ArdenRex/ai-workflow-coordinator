"""B6c: approval alerts. Proves: only owners/admins with a CONFIRMED address are told, only a count is sent, nobody is told twice, bursts are
batched, decided/expired approvals are ignored, one workspace never alerts another's admins, email off marks nothing, and a send failure
or a missing audience never breaks the worker."""
from datetime import timedelta

from sqlalchemy import select

from app.config import Settings
from app.email.sender import MemorySender
from app.models.base import utcnow
from app.models.enums import ApprovalStatus, Role, RiskLevel
from app.models.identity import Membership, User
from app.models.kernel import Approval, ToolExecution
from app.workflows import ticker
from app.workflows.alerts import send_approval_alerts
from tests.test_auth_api import reg
from tests.test_invites import H
from tests.test_password_reset import mail  # noqa: F401


def cfg(db, **kw):
    return Settings(app_env="test", database_url=db.get_bind().url.render_as_string(hide_password=False), _env_file=None,
                    email_backend="console", frontend_url="https://app.example.test", **kw)


def person(c, db, email, ws, role, verified=True):
    reg(c, email)
    u = db.scalar(select(User).where(User.email == email))
    u.email_verified_at = utcnow() if verified else None
    db.add(Membership(workspace_id=ws, user_id=u.id, role=role))
    db.commit()


def workspace(c, db, name="Acme Co", owner="alice@example.com"):
    reg(c, owner)
    db.scalar(select(User).where(User.email == owner)).email_verified_at = utcnow()
    db.commit()
    return c.post("/workspaces", json={"name": name}, headers=H(c, owner)).json()["id"]


def pend(db, ws, status=ApprovalStatus.PENDING, expires=None, age_minutes=0):
    e = ToolExecution(workspace_id=ws, tool_id="crm.lead.create", requested_by="u", risk_level=RiskLevel.HIGH, input={"secret": "top-secret-detail"})
    db.add(e)
    db.flush()
    a = Approval(workspace_id=ws, execution_id=e.id, status=status, requested_by="u", expires_at=expires or utcnow() + timedelta(hours=1))
    a.alert_sent_at = None
    db.add(a)
    db.commit()
    return a


def run(db, sender, settings=None):
    return send_approval_alerts(settings or cfg(db), lambda: db, sender)


def test_tells_confirmed_owners_and_admins_with_a_count_only(mail, db_session):
    c, _, _ = mail
    ws = workspace(c, db_session)
    person(c, db_session, "adm@example.com", ws, Role.ADMIN)
    person(c, db_session, "mem@example.com", ws, Role.MEMBER)
    person(c, db_session, "view@example.com", ws, Role.VIEWER)
    person(c, db_session, "unconf@example.com", ws, Role.ADMIN, verified=False)
    pend(db_session, ws); pend(db_session, ws)
    s = MemorySender()
    assert run(db_session, s) == 2
    assert sorted(m.to for m in s.sent) == ["adm@example.com", "alice@example.com"]
    assert all("2 AI actions" in m.text and "crm.lead.create" not in m.text + m.html and "top-secret" not in m.text + m.html for m in s.sent)
    assert all("Acme Co" not in m.subject for m in s.sent)


def test_nobody_is_told_twice(mail, db_session):
    c, _, _ = mail
    ws = workspace(c, db_session)
    pend(db_session, ws)
    s = MemorySender()
    assert run(db_session, s) == 1
    assert run(db_session, s) == 0 and len(s.sent) == 1
    assert db_session.scalar(select(Approval)).alert_sent_at is not None


def test_a_burst_is_batched_by_the_gap(mail, db_session):
    c, _, _ = mail
    ws = workspace(c, db_session)
    pend(db_session, ws)
    s = MemorySender()
    run(db_session, s)
    newer = pend(db_session, ws)                       # arrives right after the first email
    assert run(db_session, s) == 0 and newer.alert_sent_at is None
    first = db_session.scalars(select(Approval).where(Approval.alert_sent_at.is_not(None))).one()
    first.alert_sent_at = utcnow() - timedelta(minutes=30)
    db_session.commit()
    assert run(db_session, s) == 1 and "1 AI action is" in s.sent[-1].text


def test_decided_and_expired_approvals_are_ignored(mail, db_session):
    c, _, _ = mail
    ws = workspace(c, db_session)
    pend(db_session, ws, status=ApprovalStatus.APPROVED)
    pend(db_session, ws, status=ApprovalStatus.REJECTED)
    pend(db_session, ws, expires=utcnow() - timedelta(minutes=1))
    s = MemorySender()
    assert run(db_session, s) == 0 and s.sent == []


def test_another_workspaces_admins_are_never_told(mail, db_session):
    c, _, _ = mail
    ws1 = workspace(c, db_session)
    ws2 = workspace(c, db_session, "Other Co", "zed@example.com")
    pend(db_session, ws1)
    s = MemorySender()
    run(db_session, s)
    assert [m.to for m in s.sent] == ["alice@example.com"] and ws2 != ws1


def test_email_off_or_alerts_disabled_sends_and_marks_nothing(mail, db_session):
    c, _, _ = mail
    ws = workspace(c, db_session)
    pend(db_session, ws)
    off = MemorySender(); off.available = False
    assert run(db_session, off) == 0
    assert run(db_session, MemorySender(), cfg(db_session, approval_alerts_enabled=False)) == 0
    assert run(db_session, MemorySender(), Settings(app_env="test", database_url=db_session.get_bind().url.render_as_string(hide_password=False),
                                                    _env_file=None, email_backend="console", frontend_url="https://x.test", approval_alerts_enabled=True)) == 1
    assert db_session.scalar(select(Approval)).alert_sent_at is not None


def test_a_failing_provider_never_raises_and_never_repeats(mail, db_session):
    c, _, _ = mail
    ws = workspace(c, db_session)
    pend(db_session, ws)
    bad = MemorySender(fail=True)
    assert run(db_session, bad) == 0                  # nothing handed over, nothing raised
    good = MemorySender()
    assert run(db_session, good) == 0 and good.sent == []     # marked first: at most once


def test_no_audience_marks_but_sends_nothing(mail, db_session):
    c, _, _ = mail
    ws = workspace(c, db_session)
    db_session.scalar(select(User).where(User.email == "alice@example.com")).email_verified_at = None
    db_session.commit()
    pend(db_session, ws)
    s = MemorySender()
    assert run(db_session, s) == 0 and s.sent == []
    assert db_session.scalar(select(Approval)).alert_sent_at is not None


def test_the_worker_loop_runs_the_alerts_each_pass(settings, monkeypatch):
    import threading
    calls = []
    stop = threading.Event()
    monkeypatch.setattr(ticker, "run_pass", lambda *a, **k: ticker.PassResult())
    monkeypatch.setattr(ticker, "record_heartbeat", lambda *a, **k: None)
    monkeypatch.setattr(ticker, "send_approval_alerts", lambda *a, **k: calls.append(1) or 0)
    ticker.serve(settings, once=True)
    assert calls == [1]


def test_settings_are_bounded():
    import pytest
    from pydantic import ValidationError
    for bad in (0, 1441):
        with pytest.raises(ValidationError):
            Settings(app_env="test", database_url="sqlite://", _env_file=None, approval_alert_gap_minutes=bad)
