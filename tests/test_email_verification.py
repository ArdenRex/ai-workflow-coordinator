"""B6a: email verification. Proves: a link works once, expires, is stored only as a hash, belongs to one address, cannot be replayed after the
address changes, is flood-limited, never fails registration, is erased with the account, and nothing is granted without the link."""
import re
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.models.base import utcnow
from app.models.email_verification import EmailVerificationToken
from app.models.identity import AuthEvent, User
from app.privacy.erasure import erase_account
from tests.test_auth_api import PW, login, reg
from tests.test_password_reset import mail  # noqa: F401


def link_token(sender, i=-1):
    m = re.search(r"/verify-email#token=([\w-]+)", sender.sent[i].text)
    assert m, "no confirmation link in the email"
    return m.group(1)


def verify(c, token):
    return c.post("/auth/verify-email", json={"token": token})


def hdr(c):
    return {"Authorization": f"Bearer {login(c).json()['access_token']}"}


def user_of(db):
    return db.scalar(select(User).where(User.email == "alice@example.com"))


def test_register_sends_one_link_and_account_starts_unverified(mail, db_session):
    c, sender, _ = mail
    r = reg(c)
    assert r.status_code == 201 and r.json()["email_verified"] is False
    assert len(sender.sent) == 1 and sender.sent[0].to == "alice@example.com"
    assert user_of(db_session).email_verified_at is None


def test_link_confirms_once_and_only_once(mail, db_session):
    c, sender, _ = mail
    reg(c)
    t = link_token(sender)
    assert verify(c, t).status_code == 204
    db_session.expire_all()
    assert user_of(db_session).email_verified_at is not None
    assert verify(c, t).status_code == 400
    assert c.get("/auth/me", headers=hdr(c)).json()["email_verified"] is True
    assert db_session.scalar(select(AuthEvent).where(AuthEvent.event_type == "email_verified")) is not None


def test_only_a_hash_is_stored(mail, db_session):
    c, sender, _ = mail
    reg(c)
    t = link_token(sender)
    row = db_session.scalar(select(EmailVerificationToken))
    assert row.token_hash != t and t not in row.token_hash and len(row.token_hash) == 64


def test_expired_link_is_refused(mail, db_session):
    c, sender, _ = mail
    reg(c)
    t = link_token(sender)
    row = db_session.scalar(select(EmailVerificationToken))
    row.expires_at = utcnow() - timedelta(seconds=1)
    db_session.commit()
    assert verify(c, t).status_code == 400
    assert user_of(db_session).email_verified_at is None


def test_garbage_and_forged_tokens_are_refused(mail):
    c, _, _ = mail
    reg(c)
    assert verify(c, "x" * 43).status_code == 400
    assert verify(c, "short").status_code == 422


def test_link_for_an_old_address_cannot_confirm_a_new_one(mail, db_session):
    c, sender, _ = mail
    reg(c)
    t = link_token(sender)
    u = user_of(db_session)
    u.email = "changed@example.com"
    db_session.commit()
    assert verify(c, t).status_code == 400
    db_session.expire_all()
    assert db_session.get(User, u.id).email_verified_at is None


def test_a_newer_link_cancels_the_older_one(mail, db_session):
    c, sender, _ = mail
    reg(c)
    old = link_token(sender)
    for row in db_session.scalars(select(EmailVerificationToken)):
        row.created_at = utcnow() - timedelta(minutes=5)      # step past the cooldown
    db_session.commit()
    assert c.post("/auth/verify-email/request", headers=hdr(c)).status_code == 202
    assert len(sender.sent) == 2
    assert verify(c, old).status_code == 400
    assert verify(c, link_token(sender)).status_code == 204


def test_request_is_cooled_down_and_capped(mail, db_session):
    c, sender, _ = mail
    reg(c)
    h = hdr(c)
    for _ in range(3):
        assert c.post("/auth/verify-email/request", headers=h).status_code == 202
    assert len(sender.sent) == 1                               # inside the one-minute cooldown: nothing more sent
    uid = user_of(db_session).id
    for i in range(4):                                         # fill the hour: 5 links in total, each past the cooldown
        db_session.add(EmailVerificationToken(user_id=uid, email="alice@example.com", token_hash=f"{i:064d}",
                                              created_at=utcnow() - timedelta(minutes=10 + i), expires_at=utcnow() + timedelta(hours=1)))
    db_session.commit()
    first = db_session.scalar(select(EmailVerificationToken).where(EmailVerificationToken.token_hash.notlike("000%")))
    first.created_at = utcnow() - timedelta(minutes=5)
    db_session.commit()
    assert c.post("/auth/verify-email/request", headers=h).status_code == 202
    assert len(sender.sent) == 1                               # hourly cap reached: still nothing more sent


def test_request_needs_sign_in_and_email_being_set_up(mail, client):
    c, _, _ = mail
    assert c.post("/auth/verify-email/request").status_code == 401
    reg(client)
    assert client.post("/auth/verify-email/request", headers=hdr(client)).status_code == 503    # app without email


def test_already_verified_sends_nothing(mail):
    c, sender, _ = mail
    reg(c)
    verify(c, link_token(sender))
    n = len(sender.sent)
    r = c.post("/auth/verify-email/request", headers=hdr(c))
    assert r.status_code == 202 and len(sender.sent) == n


def test_registration_works_with_email_off_and_when_mail_fails(client, mail):
    assert reg(client).status_code == 201                      # no email set up
    c, sender, _ = mail
    sender.fail = True
    assert reg(c, email="bob@example.com").status_code == 201  # provider down: still registered


def test_tokens_are_erased_with_the_account(mail, db_session):
    c, _, _ = mail
    reg(c)
    u = user_of(db_session)
    erase_account(db_session, u)
    db_session.commit()
    assert db_session.scalar(select(EmailVerificationToken)) is None
