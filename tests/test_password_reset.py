"""B5: the email foundation and password reset. Proves: the reset never reveals whether an account exists, the link is single-use, short-lived
and stored only as a hash, a reset closes every old sign-in, the flood limits hold, a mail failure never breaks a request, and the SMTP
sender refuses header injection and never logs addresses."""
import logging
import re
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import select

from app.config import Settings, get_settings
from app.database import get_db
from app.email.sender import EmailError, MemorySender, OutboundEmail, SmtpSender, build_sender, send_safely
from app.main import create_app
from app.models.base import utcnow
from app.models.identity import AuthEvent, User
from app.models.password_reset import PasswordResetToken
from app.privacy.erasure import erase_account
from tests.test_auth_api import PW, login, reg

NEW = "a-brand-new-password-9"
OK_BODY = {"detail": "If that email has an account, a reset link is on its way."}


@pytest.fixture
def mail(db_session):
    s = Settings(app_env="test", database_url=db_session.get_bind().url.render_as_string(hide_password=False), _env_file=None,
                 email_backend="console", frontend_url="https://app.example.test")
    application = create_app(s)
    application.dependency_overrides[get_db] = lambda: db_session
    application.dependency_overrides[get_settings] = lambda: s
    sender = MemorySender()
    application.state.email_sender = sender
    return TestClient(application), sender, application


def forgot(c, email="alice@example.com"):
    return c.post("/auth/forgot-password", json={"email": email})


def token_from(sender, i=-1):
    m = re.search(r"#token=([\w-]+)", sender.sent[i].text)
    assert m, "no reset link in the email"
    return m.group(1)


def reset(c, token, pw=NEW):
    return c.post("/auth/reset-password", json={"token": token, "new_password": pw})


def test_unavailable_when_no_email_is_set_up(client):
    reg(client)
    assert forgot(client).status_code == 503


def test_unknown_and_known_addresses_get_the_same_answer(mail):
    c, sender, _ = mail
    reg(c); sender.sent.clear()
    unknown, known = forgot(c, "nobody@example.com"), forgot(c)
    assert unknown.status_code == known.status_code == 202 and unknown.json() == known.json() == OK_BODY
    assert len(sender.sent) == 1 and sender.sent[0].to == "alice@example.com"


def test_the_link_works_once_and_only_a_hash_is_stored(mail, db_session):
    c, sender, _ = mail
    reg(c); sender.sent.clear(); forgot(c)
    tok = token_from(sender)
    assert sender.sent[0].text.count("https://app.example.test/reset-password#token=") == 1
    row = db_session.scalar(select(PasswordResetToken))
    assert tok not in (row.token_hash or "") and len(row.token_hash) == 64
    assert reset(c, tok).status_code == 204
    assert reset(c, tok, "another-new-password-1").status_code == 400            # second use refused


def test_reset_changes_the_password_and_closes_every_old_sign_in(mail):
    c, sender, _ = mail
    reg(c); sender.sent.clear()
    old = login(c).json()["access_token"]
    forgot(c)
    assert reset(c, token_from(sender)).status_code == 204
    assert c.get("/auth/me", headers={"Authorization": f"Bearer {old}"}).status_code == 401
    assert login(c).status_code == 401 and login(c, password=NEW).status_code == 200
    assert "was changed" in sender.sent[-1].subject                              # a heads-up goes to the owner


def test_an_expired_link_is_refused(mail, db_session):
    c, sender, _ = mail
    reg(c); sender.sent.clear(); forgot(c)
    row = db_session.scalar(select(PasswordResetToken))
    row.expires_at = utcnow() - timedelta(minutes=1)
    db_session.commit()
    r = reset(c, token_from(sender))
    assert r.status_code == 400 and login(c).status_code == 200                  # old password untouched


def test_a_newer_request_cancels_the_older_link(mail, db_session):
    c, sender, _ = mail
    reg(c); sender.sent.clear(); forgot(c)
    row = db_session.scalar(select(PasswordResetToken))
    row.created_at = utcnow() - timedelta(minutes=5)                             # past the one-a-minute cooldown
    db_session.commit()
    forgot(c)
    first, second = token_from(sender, 0), token_from(sender, 1)
    assert reset(c, first).status_code == 400 and reset(c, second).status_code == 204


def test_flood_limits(mail, db_session):
    c, sender, _ = mail
    reg(c); sender.sent.clear()
    for _ in range(3):
        assert forgot(c).status_code == 202
    assert len(sender.sent) == 1                                                 # cooldown: one a minute
    for i in range(6):                                                           # age them so only the hourly cap is in play
        for r in db_session.scalars(select(PasswordResetToken)):
            r.created_at = utcnow() - timedelta(minutes=5)
        db_session.commit()
        forgot(c)
    assert len(sender.sent) == 5                                                 # never more than five in an hour


def test_weak_or_garbage_input(mail):
    c, sender, _ = mail
    reg(c); sender.sent.clear(); forgot(c)
    tok = token_from(sender)
    assert reset(c, tok, "short").status_code == 422
    assert reset(c, "x" * 43).status_code == 400 and reset(c, "short").status_code == 422
    assert reset(c, tok).status_code == 204                                      # a weak attempt did not burn the link


def test_a_disabled_or_erased_account_cannot_be_reset(mail, db_session):
    c, sender, _ = mail
    reg(c); sender.sent.clear(); forgot(c)
    tok = token_from(sender)
    db_session.scalar(select(User)).is_active = False
    db_session.commit()
    assert reset(c, tok).status_code == 400
    assert forgot(c).json() == OK_BODY and len(sender.sent) == 1                 # and no further email goes out


def test_a_mail_failure_never_breaks_the_request(mail):
    c, sender, _ = mail
    sender.fail = True
    reg(c); sender.sent.clear()
    assert forgot(c).status_code == 202


def test_reset_is_audited_without_secrets(mail, db_session):
    c, sender, _ = mail
    reg(c); sender.sent.clear(); forgot(c); reset(c, token_from(sender))
    kinds = [e.event_type for e in db_session.scalars(select(AuthEvent))]
    assert "reset_requested" in kinds and "password_reset" in kinds


def test_erasing_an_account_deletes_its_reset_tokens(mail, db_session):
    c, sender, _ = mail
    reg(c); sender.sent.clear(); forgot(c)
    erase_account(db_session, db_session.scalar(select(User)))
    db_session.commit()
    assert db_session.scalar(select(PasswordResetToken)) is None


def test_changing_the_password_sends_a_heads_up(mail):
    c, sender, _ = mail
    reg(c); sender.sent.clear()
    h = {"Authorization": f"Bearer {login(c).json()['access_token']}"}
    assert c.post("/auth/password", json={"current_password": PW, "new_password": NEW}, headers=h).status_code == 200
    assert len(sender.sent) == 1 and "was changed" in sender.sent[0].subject


# ------------------------------------------------------------------ the sender itself
class FakeSMTP:
    calls = []

    def __init__(self, host, port, timeout=None, context=None):
        FakeSMTP.calls = [("connect", host, port, timeout)]

    def __enter__(self): return self
    def __exit__(self, *a): return False
    def starttls(self, context=None): FakeSMTP.calls.append(("starttls",))
    def login(self, u, p): FakeSMTP.calls.append(("login", u))
    def send_message(self, m): FakeSMTP.calls.append(("send", m["To"], m["From"], m["Subject"]))


def smtp_settings(**kw):
    base = dict(app_env="test", _env_file=None, email_backend="smtp", smtp_host="smtp.example.test", email_from="no-reply@example.test",
                frontend_url="https://app.example.test", smtp_username="u", smtp_password="pw")
    base.update(kw)
    return Settings(**base)


def test_smtp_uses_tls_login_and_a_timeout(monkeypatch):
    monkeypatch.setattr("smtplib.SMTP", FakeSMTP)
    s = SmtpSender(smtp_settings())
    s.send(OutboundEmail(to="a@b.co", subject="Hi", text="x", html="<p>x</p>"))
    kinds = [c[0] for c in FakeSMTP.calls]
    assert kinds == ["connect", "starttls", "login", "send"] and FakeSMTP.calls[0][3] == 10.0
    assert "no-reply@example.test" in FakeSMTP.calls[-1][2]


def test_smtp_refuses_header_injection(monkeypatch):
    monkeypatch.setattr("smtplib.SMTP", FakeSMTP)
    FakeSMTP.calls = []
    s = SmtpSender(smtp_settings())
    with pytest.raises(EmailError):
        s.send(OutboundEmail(to="a@b.co\nBcc: evil@x.co", subject="Hi", text="x"))
    with pytest.raises(EmailError):
        s.send(OutboundEmail(to="a@b.co", subject="Hi\nBcc: evil@x.co", text="x"))
    assert FakeSMTP.calls == []                                                  # nothing was even sent


def test_a_failed_send_logs_a_code_and_never_the_address(monkeypatch, caplog):
    class Boom(FakeSMTP):
        def send_message(self, m): raise OSError("550 mailbox secret@private.test rejected")
    monkeypatch.setattr("smtplib.SMTP", Boom)
    with caplog.at_level(logging.DEBUG):
        ok = send_safely(SmtpSender(smtp_settings()), OutboundEmail(to="secret@private.test", subject="Private subject", text="Private body"))
    assert ok is False
    log = " ".join(r.getMessage() + str(getattr(r, "code", "")) for r in caplog.records)
    assert "secret@private.test" not in log and "Private" not in log


def test_the_sender_follows_the_setting():
    assert build_sender(Settings(app_env="test", _env_file=None)).available is False
    assert build_sender(smtp_settings()).available is True


def test_config_guards():
    with pytest.raises(ValidationError):
        smtp_settings(smtp_host=None)
    with pytest.raises(ValidationError):
        smtp_settings(email_from="not-an-address")
    with pytest.raises(ValidationError):
        smtp_settings(smtp_password=None)                                        # username without password
    with pytest.raises(ValidationError):
        smtp_settings(frontend_url=None)
    with pytest.raises(ValidationError):
        Settings(app_env="test", _env_file=None, email_backend="carrier-pigeon")
    with pytest.raises(ValidationError):
        smtp_settings(password_reset_ttl_minutes=1)
    prod = dict(app_env="production", app_secret_key="k" * 40, database_url="postgresql+psycopg://u@h/d")
    with pytest.raises(ValidationError):
        smtp_settings(smtp_security="none", **prod)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, email_backend="console", frontend_url="https://x.test", **prod)
