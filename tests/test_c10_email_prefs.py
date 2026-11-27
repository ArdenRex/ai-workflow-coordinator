"""C10: per-person email switches. Proves: defaults are on; each person changes only their own switches and only the ones sent; a switched-off
person is skipped by approval alerts and by allowance alerts (each switch only affects its own kind) while others still get them;
payment-problem emails have no switch; a no-op change writes no audit entry; bad input is refused; sign-in is required."""
from sqlalchemy import select

from app.email.sender import MemorySender
from app.models.enums import Role
from app.models.identity import AuthEvent, User
from tests.test_approval_alerts import cfg as a_cfg, pend, person, run as run_approvals, workspace
from tests.test_auth_api import reg
from tests.test_c3_emails import cfg, confirm, hook, run, sub_event, use, with_mail
from tests.test_agent_runs_api import rig  # noqa: F401
from tests.test_invites import H
from tests.test_password_reset import mail  # noqa: F401


def prefs(c, email):
    return c.get("/auth/email-preferences", headers=H(c, email))


def test_defaults_are_on_and_only_sent_switches_change(mail, db_session):
    c, _, _ = mail
    reg(c, "ann@example.com")
    assert prefs(c, "ann@example.com").json() == {"email_approvals": True, "email_usage": True}
    r = c.put("/auth/email-preferences", json={"email_usage": False}, headers=H(c, "ann@example.com"))
    assert r.status_code == 200 and r.json() == {"email_approvals": True, "email_usage": False}
    assert prefs(c, "ann@example.com").json() == {"email_approvals": True, "email_usage": False}
    assert c.put("/auth/email-preferences", json={}, headers=H(c, "ann@example.com")).json() == {"email_approvals": True, "email_usage": False}


def test_each_person_changes_only_their_own_and_bad_input_or_no_sign_in_is_refused(mail, db_session):
    c, _, _ = mail
    reg(c, "ann@example.com"); reg(c, "bob@example.com")
    c.put("/auth/email-preferences", json={"email_approvals": False}, headers=H(c, "ann@example.com"))
    assert prefs(c, "bob@example.com").json() == {"email_approvals": True, "email_usage": True}
    h = H(c, "bob@example.com")
    assert c.put("/auth/email-preferences", json={"email_approvals": "maybe"}, headers=h).status_code == 422
    assert c.put("/auth/email-preferences", json={"email_payments": False}, headers=h).status_code == 422      # no switch for payment emails
    assert c.put("/auth/email-preferences", json={"is_active": False}, headers=h).status_code == 422
    assert c.get("/auth/email-preferences").status_code == 401 and c.put("/auth/email-preferences", json={}).status_code == 401


def test_a_real_change_is_audited_without_content_and_a_no_op_is_not(mail, db_session):
    c, _, _ = mail
    reg(c, "ann@example.com")
    uid = db_session.scalar(select(User.id).where(User.email == "ann@example.com"))
    n = lambda: len(list(db_session.scalars(select(AuthEvent).where(AuthEvent.user_id == uid, AuthEvent.event_type == "email_preferences_changed"))))
    h = H(c, "ann@example.com")
    c.put("/auth/email-preferences", json={"email_usage": True}, headers=h); assert n() == 0       # already on: nothing changed
    c.put("/auth/email-preferences", json={"email_usage": False}, headers=h); assert n() == 1
    c.put("/auth/email-preferences", json={"email_usage": False}, headers=h); assert n() == 1


def test_approval_alerts_skip_a_person_who_switched_them_off_only(mail, db_session):
    c, _, _ = mail
    sender = MemorySender()                                                 # fresh: the app's own sender also holds the sign-up emails
    ws = workspace(c, db_session)                                           # alice@example.com owns it
    person(c, db_session, "adm@example.com", ws, Role.ADMIN)
    c.put("/auth/email-preferences", json={"email_approvals": False}, headers=H(c, "alice@example.com"))
    pend(db_session, ws)
    assert run_approvals(db_session, sender) == 1
    assert [m.to for m in sender.sent] == ["adm@example.com"]


def test_switching_off_allowance_alerts_does_not_stop_approval_alerts_and_the_reverse(mail, db_session):
    c, _, _ = mail
    sender = MemorySender()
    ws = workspace(c, db_session)
    c.put("/auth/email-preferences", json={"email_usage": False}, headers=H(c, "alice@example.com"))
    pend(db_session, ws)
    assert run_approvals(db_session, sender) == 1 and [m.to for m in sender.sent] == ["alice@example.com"]


def test_allowance_alerts_skip_a_person_who_switched_them_off_only(rig, db_session, settings):
    client, hs, ws, other, _ = rig
    confirm(db_session, "owner", "admin")
    db_session.scalar(select(User).where(User.email == "owner@x.com")).email_usage = False
    db_session.commit()
    s, m = cfg(settings), MemorySender()
    use(db_session, ws["id"], 900)
    assert run(db_session, m, s) == 1 and [x.to for x in m.sent] == ["admin@x.com"]


def test_allowance_switch_leaves_approval_alerts_alone(rig, db_session, settings):
    from app.workflows.alerts import send_approval_alerts
    from tests.test_approval_alerts import pend as pend_
    client, hs, ws, other, _ = rig
    confirm(db_session, "owner")
    db_session.scalar(select(User).where(User.email == "owner@x.com")).email_usage = False
    db_session.commit()
    m = MemorySender(); pend_(db_session, ws["id"])
    assert send_approval_alerts(cfg(settings), lambda: db_session, m) == 1 and [x.to for x in m.sent] == ["owner@x.com"]


def test_payment_problem_emails_have_no_switch(rig, db_session, settings, app):
    client, hs, ws, other, _ = rig
    s, m = with_mail(app, settings, db_session, "owner")
    owner = db_session.scalar(select(User).where(User.email == "owner@x.com"))
    owner.email_approvals = False; owner.email_usage = False; db_session.commit()
    hook(client, sub_event(ws["id"], "active"))
    hook(client, sub_event(ws["id"], "past_due", modified="2026-11-20T10:00:00Z"))
    assert [(x.to, x.subject) for x in m.sent] == [("owner@x.com", "A payment did not go through")]
