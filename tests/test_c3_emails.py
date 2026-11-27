"""C3: allowance and payment emails. Proves: the warning and the used-up email each go out once a month per workspace, to confirmed owners and
admins only, with no content; the percent matches what the usage screen shows; a failed or missing provider never raises or repeats; payment
emails come only from a VERIFIED webhook transition, go only to confirmed owners, and never repeat for the same state."""
from datetime import date

from sqlalchemy import select

from app.config import get_settings
from app.email.sender import MemorySender
from app.llm import usage as u
from app.models.base import utcnow
from app.models.identity import User
from app.models.usage import UsageAlert, WorkspaceAiLimit
from app.workflows.alerts import send_usage_alerts
from tests.test_agent_runs_api import intent_json, rig  # noqa: F401
from tests.test_billing import SECRET, billing, hook, sub_event


def confirm(db, *names):
    for n in names:
        db.scalar(select(User).where(User.email == f"{n}@x.com")).email_verified_at = utcnow()
    db.commit()


def cfg(settings, **kw):
    return settings.model_copy(update={"frontend_url": "https://app.example.com", "ai_platform_monthly_cap_units": 1000, **kw})


def use(db, ws_id, units):
    u.record_usage(db, ws_id, "platform", input_units=units)
    db.commit()


def run(db, sender, s):
    return send_usage_alerts(s, lambda: db, sender)


# ------------------------------------------------------------------ allowance alerts
def test_warning_goes_once_to_confirmed_owners_and_admins_with_no_content(rig, db_session, settings):
    client, hs, ws, other, _ = rig
    confirm(db_session, "owner", "admin", "member", "viewer")
    s, mail = cfg(settings), MemorySender()
    use(db_session, ws["id"], 500)
    assert run(db_session, mail, s) == 0                       # 50%: nothing yet
    use(db_session, ws["id"], 350)
    assert run(db_session, mail, s) == 2
    assert sorted(m.to for m in mail.sent) == ["admin@x.com", "owner@x.com"]
    assert all("85%" in m.subject and "Acme" in m.text and "monthly AI allowance" in m.text for m in mail.sent)
    assert run(db_session, mail, s) == 0 and len(mail.sent) == 2    # never twice


def test_used_up_is_a_second_email_and_going_straight_to_full_sends_only_that_one(rig, db_session, settings):
    client, hs, ws, other, _ = rig
    confirm(db_session, "owner")
    s, mail = cfg(settings), MemorySender()
    use(db_session, ws["id"], 850); run(db_session, mail, s)
    use(db_session, ws["id"], 300); run(db_session, mail, s)
    assert [m.subject for m in mail.sent] == ["You have used 85% of your monthly AI allowance", "Your monthly AI allowance is used up"]
    assert run(db_session, mail, s) == 0
    use(db_session, other["id"], 5000); confirm(db_session, "outsider")
    before = len(mail.sent)
    run(db_session, mail, s)
    assert [m.subject for m in mail.sent[before:]] == ["Your monthly AI allowance is used up"]     # skipped the warning
    assert run(db_session, mail, s) == 0


def test_a_new_month_alerts_again(rig, db_session, settings, monkeypatch):
    client, hs, ws, other, _ = rig
    confirm(db_session, "owner")
    s, mail = cfg(settings), MemorySender()
    use(db_session, ws["id"], 900); run(db_session, mail, s)
    monkeypatch.setattr(u, "today", lambda: date(2099, 1, 5))
    use(db_session, ws["id"], 900)
    assert run(db_session, mail, s) == 1 and len(mail.sent) == 2
    assert {a.period for a in db_session.scalars(select(UsageAlert))} == {u.month_start(utcnow().date()).strftime("%Y-%m"), "2099-01"}


def test_the_workspaces_own_limit_counts_and_no_cap_means_no_alert(rig, db_session, settings):
    client, hs, ws, other, _ = rig
    confirm(db_session, "owner")
    mail = MemorySender()
    use(db_session, ws["id"], 10 ** 6)
    assert run(db_session, mail, settings.model_copy(update=dict(frontend_url="https://app.example.com", ai_platform_monthly_cap_units=0))) == 0
    db_session.add(WorkspaceAiLimit(workspace_id=ws["id"], monthly_cap_units=1_100_000, updated_by="x")); db_session.commit()
    assert run(db_session, mail, settings.model_copy(update=dict(frontend_url="https://app.example.com", ai_platform_monthly_cap_units=0))) == 1
    assert "90%" in mail.sent[0].subject                      # 1,000,000 of the workspace's own 1,100,000


def test_unconfirmed_admins_and_other_workspaces_are_never_written_to(rig, db_session, settings):
    client, hs, ws, other, _ = rig
    confirm(db_session, "owner", "outsider")                   # the admin never confirmed
    s, mail = cfg(settings), MemorySender()
    use(db_session, ws["id"], 900)
    run(db_session, mail, s)
    assert [m.to for m in mail.sent] == ["owner@x.com"]


def test_email_off_or_disabled_sends_and_marks_nothing(rig, db_session, settings):
    client, hs, ws, other, _ = rig
    confirm(db_session, "owner")
    use(db_session, ws["id"], 900)
    off = MemorySender(); off.available = False
    assert run(db_session, off, cfg(settings)) == 0
    assert run(db_session, MemorySender(), cfg(settings, usage_alerts_enabled=False)) == 0
    assert run(db_session, MemorySender(), settings.model_copy(update=dict(ai_platform_monthly_cap_units=1000, frontend_url=None))) == 0
    assert db_session.scalar(select(UsageAlert)) is None


def test_a_failing_provider_never_raises_and_never_repeats(rig, db_session, settings):
    client, hs, ws, other, _ = rig
    confirm(db_session, "owner")
    s = cfg(settings)
    use(db_session, ws["id"], 900)
    assert run(db_session, MemorySender(fail=True), s) == 0
    good = MemorySender()
    assert run(db_session, good, s) == 0 and good.sent == []   # marked first: at most once


def test_the_percent_matches_the_usage_screen(rig, db_session, settings, app):
    client, hs, ws, other, _ = rig
    s = cfg(settings)
    app.dependency_overrides[get_settings] = lambda: s
    for units in (0, 250, 900):
        if units:
            use(db_session, ws["id"], units if units == 250 else 650)
        shown = client.get(f"/workspaces/{ws['id']}/ai-usage", headers=hs["admin"]).json()["percent"]
        assert u.usage_percent(db_session, s, ws["id"]) == shown


# ------------------------------------------------------------------ payment emails
def with_mail(app, settings, db, *names):
    s = billing(app, settings)
    mail = MemorySender()
    app.state.email_sender = mail
    confirm(db, *names)
    return s, mail


def test_a_failed_payment_emails_the_confirmed_owner_once(rig, db_session, settings, app):
    client, hs, ws, other, _ = rig
    s, mail = with_mail(app, settings, db_session, "owner", "admin", "member")
    assert hook(client, sub_event(ws["id"], "active")).json() == {"status": "applied"}
    assert mail.sent == []                                     # a new subscription is not a "renewal"
    assert hook(client, sub_event(ws["id"], "past_due", modified="2026-11-20T10:00:00Z")).status_code == 200
    assert [(m.to, m.subject) for m in mail.sent] == [("owner@x.com", "A payment did not go through")]
    assert "Acme" in mail.sent[0].text and "card" in mail.sent[0].text and "paid plan stays active" in mail.sent[0].text
    hook(client, sub_event(ws["id"], "past_due", modified="2026-11-21T10:00:00Z"))
    assert len(mail.sent) == 1                                 # same state again: no second email


def test_a_renewal_is_told_only_when_the_period_moves_forward(rig, db_session, settings, app):
    client, hs, ws, other, _ = rig
    s, mail = with_mail(app, settings, db_session, "owner")
    hook(client, sub_event(ws["id"], "active"))
    hook(client, sub_event(ws["id"], "active", modified="2026-11-20T10:00:00Z"))          # same period end: nothing
    assert mail.sent == []
    hook(client, sub_event(ws["id"], "active", modified="2026-12-19T10:00:00Z", current_period_end="2027-01-19T10:00:00Z"))
    assert [m.subject for m in mail.sent] == ["Your plan was renewed"] and "19 January 2027" in mail.sent[0].text


def test_the_end_of_a_paid_plan_is_told_once(rig, db_session, settings, app):
    client, hs, ws, other, _ = rig
    s, mail = with_mail(app, settings, db_session, "owner")
    hook(client, sub_event(ws["id"], "active"))
    hook(client, sub_event(ws["id"], "canceled", modified="2026-11-20T10:00:00Z"))
    assert [m.subject for m in mail.sent] == ["Your paid plan has ended"]
    hook(client, sub_event(ws["id"], "canceled", modified="2026-11-21T10:00:00Z"))
    assert len(mail.sent) == 1


def test_nothing_is_sent_for_forged_stale_or_foreign_events_or_unconfirmed_owners(rig, db_session, settings, app):
    client, hs, ws, other, _ = rig
    s, mail = with_mail(app, settings, db_session)             # nobody confirmed
    hook(client, sub_event(ws["id"], "active"))
    hook(client, sub_event(ws["id"], "past_due", modified="2026-11-20T10:00:00Z"))
    assert mail.sent == []                                     # owner address not confirmed
    confirm(db_session, "owner")
    assert hook(client, sub_event(ws["id"], "canceled", modified="2026-11-19T00:00:00Z")).json() == {"status": "ignored_stale"}
    assert hook(client, sub_event(ws["id"], "canceled", modified="2026-11-22T10:00:00Z"), secret="whsec_Zm9yZ2VkLWtleQ==").status_code == 401
    assert hook(client, sub_event(ws["id"], "canceled", modified="2026-11-22T10:00:00Z", product="prod_other")).json() == {"status": "ignored_product"}
    assert mail.sent == []


def test_email_off_or_failing_never_changes_the_webhook_answer_or_the_plan(rig, db_session, settings, app):
    client, hs, ws, other, _ = rig
    s, mail = with_mail(app, settings, db_session, "owner")
    mail.available = False
    hook(client, sub_event(ws["id"], "active"))
    assert hook(client, sub_event(ws["id"], "past_due", modified="2026-11-20T10:00:00Z")).json() == {"status": "applied"}
    assert mail.sent == []
    app.state.email_sender = MemorySender(fail=True)
    assert hook(client, sub_event(ws["id"], "canceled", modified="2026-11-21T10:00:00Z")).json() == {"status": "applied"}
    assert client.get(f"/workspaces/{ws['id']}/billing", headers=hs["owner"]).json()["plan"] == "free"


def test_no_warning_follows_the_used_up_email_when_the_limit_is_raised_within_the_month(rig, db_session, settings):
    client, hs, ws, other, _ = rig
    confirm(db_session, "owner")
    s, mail = cfg(settings, ai_platform_monthly_cap_units=0), MemorySender()
    db_session.add(WorkspaceAiLimit(workspace_id=ws["id"], monthly_cap_units=1000, updated_by="x")); db_session.commit()
    use(db_session, ws["id"], 1000)
    assert run(db_session, mail, s) == 1 and "used up" in mail.sent[0].subject
    db_session.scalar(select(WorkspaceAiLimit)).monthly_cap_units = 1180        # now 84%: below full, above the warning level
    db_session.commit()
    assert run(db_session, mail, s) == 0 and len(mail.sent) == 1
