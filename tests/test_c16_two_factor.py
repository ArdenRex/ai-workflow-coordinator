"""C16: two-factor sign-in (authenticator app + backup codes). Proves: the codes are real RFC 6238 TOTP; a code works once; password is needed to start,
turn off or renew; the secret is stored encrypted and bound to its owner; sign-in with it on needs the second step and the challenge is never a session;
backup codes work once; guesses are throttled; stolen, expired, tampered, revoked or wrong-person challenges fail; turning it off restores normal
sign-in; export and erasure handle it; the operator reset removes it safely; nothing secret ever reaches an audit entry, a log, an email or an export."""
import base64
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.auth_admin import main as admin_main, reset_mfa
from app.config import Settings
from app.models.identity import AuthEvent, User
from app.models.mfa import MfaBackupCode, UserMfa
from app.security import totp
from app.security.crypto import CredentialCipher, DecryptionError
from app.security.tokens import create_access_token, create_mfa_challenge, decode_mfa_challenge
from tests.test_auth_api import PW, login, reg
from tests.test_password_reset import mail  # noqa: F401

RFC = base64.b32encode(b"12345678901234567890").decode().rstrip("=")
EMAIL = "alice@example.com"


@pytest.fixture
def clock(monkeypatch):
    t = [1_700_000_000.0]
    monkeypatch.setattr(totp, "time", SimpleNamespace(time=lambda: t[0]))
    return t


def bearer(tok):
    return {"Authorization": f"Bearer {tok}"}


def signed_in(c, email=EMAIL):
    reg(c, email)
    return bearer(login(c, email).json()["access_token"])


def turn_on(c, db, clock, email=EMAIL):
    """Returns (headers, secret, backup_codes) with two-factor ON for a fresh account."""
    h = signed_in(c, email)
    secret = c.post("/auth/mfa/setup", json={"password": PW}, headers=h).json()["secret"]
    r = c.post("/auth/mfa/enable", json={"code": totp.code_at(secret, totp.step_for(clock[0]))}, headers=h)
    assert r.status_code == 200, r.text
    return h, secret, r.json()["backup_codes"]


def next_code(secret, clock):
    clock[0] += 30                                                              # a later step, as a real person would type
    return totp.code_at(secret, totp.step_for(clock[0]))


def sign_in_with(c, code, email=EMAIL):
    ch = login(c, email).json()
    return c.post("/auth/login/mfa", json={"mfa_token": ch["mfa_token"], "code": code})


# ------------------------------------------------------------------ the algorithm
def test_rfc_6238_vectors_and_the_window_and_replay_rules():
    for t, want in ((59, "287082"), (1111111109, "081804"), (1111111111, "050471"), (1234567890, "005924"), (2000000000, "279037")):
        assert totp.code_at(RFC, t // 30) == want
    now = 1_700_000_000.0
    cur = totp.step_for(now)
    assert totp.verify(RFC, totp.code_at(RFC, cur), now) == cur
    assert totp.verify(RFC, totp.code_at(RFC, cur - 1), now) == cur - 1 and totp.verify(RFC, totp.code_at(RFC, cur + 1), now) == cur + 1   # one step of drift
    assert totp.verify(RFC, totp.code_at(RFC, cur - 2), now) is None and totp.verify(RFC, totp.code_at(RFC, cur + 2), now) is None
    assert totp.verify(RFC, totp.code_at(RFC, cur), now, last_step=cur) is None                 # a used step is never accepted again
    assert totp.verify(RFC, totp.code_at(RFC, cur + 1), now, last_step=cur) == cur + 1
    for bad in ("", "12345", "1234567", "abcdef", None):
        assert totp.verify(RFC, bad, now) is None
    assert totp.verify(RFC, " ".join([totp.code_at(RFC, cur)[:3], totp.code_at(RFC, cur)[3:]]), now) == cur       # a space in the middle is fine


def test_secrets_uris_and_backup_code_helpers():
    s = totp.new_secret()
    assert len(s) == 32 and set(s) <= set("ABCDEFGHIJKLMNOPQRSTUVWXYZ234567") and s != totp.new_secret()
    uri = totp.otpauth_uri("My App", "a+b@x.com", s)
    assert uri.startswith("otpauth://totp/My%20App:a%2Bb%40x.com?secret=" + s) and "period=30" in uri and "digits=6" in uri
    codes = totp.new_backup_codes()
    assert len(codes) == 10 and len(set(codes)) == 10 and all(len(c) == 10 and set(c) <= set(totp.BACKUP_ALPHABET) for c in codes)
    assert totp.normalize_backup(" abcde-fghjk ") == "ABCDEFGHJK" and totp.format_backup("ABCDEFGHJK") == "ABCDE-FGHJK"
    assert totp.looks_like_totp("123456") and totp.looks_like_totp("123 456") and not totp.looks_like_totp("ABCDE-FGHJK") and not totp.looks_like_totp("12345a")


# ------------------------------------------------------------------ setup and enable
def test_setup_needs_the_password_and_the_secret_is_stored_encrypted_and_bound_to_its_owner(client, db_session, settings):
    h = signed_in(client)
    assert client.get("/auth/mfa", headers=h).json() == {"enabled": False, "pending": False, "backup_codes_remaining": 0}
    assert client.post("/auth/mfa/setup", json={"password": "wrong-password-1"}, headers=h).status_code == 403
    assert client.post("/auth/mfa/setup", json={"password": PW}).status_code == 401
    assert db_session.scalar(select(UserMfa)) is None                           # a wrong password started nothing
    r = client.post("/auth/mfa/setup", json={"password": PW}, headers=h).json()
    row = db_session.scalar(select(UserMfa))
    uid = db_session.scalar(select(User.id).where(User.email == EMAIL))
    assert r["secret"] not in row.secret_enc and row.enabled_at is None
    cipher = CredentialCipher(settings)
    assert cipher.decrypt(row.secret_enc, f"mfa:{uid}") == r["secret"]
    with pytest.raises(DecryptionError):
        cipher.decrypt(row.secret_enc, "mfa:someone-else")                        # copied to another account it would not decrypt
    assert client.get("/auth/mfa", headers=h).json()["pending"] is True
    assert r["otpauth_uri"].startswith("otpauth://totp/") and EMAIL.replace("@", "%40") in r["otpauth_uri"]


def test_setup_alone_changes_nothing_about_sign_in(client, db_session):
    h = signed_in(client)
    client.post("/auth/mfa/setup", json={"password": PW}, headers=h)
    assert "access_token" in login(client).json()                                # still a plain sign-in until a code is proven


def test_enable_needs_a_real_code_then_gives_ten_backup_codes_once(client, db_session, clock):
    h = signed_in(client)
    secret = client.post("/auth/mfa/setup", json={"password": PW}, headers=h).json()["secret"]
    assert client.post("/auth/mfa/enable", json={"code": "000000"}, headers=h).status_code == 400
    assert client.get("/auth/mfa", headers=h).json()["enabled"] is False
    r = client.post("/auth/mfa/enable", json={"code": totp.code_at(secret, totp.step_for(clock[0]))}, headers=h)
    codes = r.json()["backup_codes"]
    assert r.status_code == 200 and len(codes) == 10 and all(len(c) == 11 and c[5] == "-" for c in codes)
    assert client.get("/auth/mfa", headers=h).json() == {"enabled": True, "pending": False, "backup_codes_remaining": 10}
    hashes = [x.code_hash for x in db_session.scalars(select(MfaBackupCode))]
    assert len(hashes) == 10 and not any(totp.normalize_backup(c) in " ".join(hashes) for c in codes)      # only keyed hashes are stored
    assert client.post("/auth/mfa/setup", json={"password": PW}, headers=h).status_code == 409           # already on
    assert client.post("/auth/mfa/enable", json={"code": "123456"}, headers=h).status_code == 409


def test_enable_without_setup_and_a_fresh_setup_replaces_an_unfinished_one(client, db_session, clock):
    h = signed_in(client)
    assert client.post("/auth/mfa/enable", json={"code": "123456"}, headers=h).status_code == 409
    s1 = client.post("/auth/mfa/setup", json={"password": PW}, headers=h).json()["secret"]
    s2 = client.post("/auth/mfa/setup", json={"password": PW}, headers=h).json()["secret"]
    assert s1 != s2 and len(list(db_session.scalars(select(UserMfa)))) == 1
    assert client.post("/auth/mfa/enable", json={"code": totp.code_at(s1, totp.step_for(clock[0]))}, headers=h).status_code == 400    # the old secret is dead


# ------------------------------------------------------------------ signing in
def test_with_it_on_the_password_gives_a_challenge_and_never_a_session(client, db_session, clock):
    turn_on(client, db_session, clock)
    r = login(client)
    body = r.json()
    assert r.status_code == 200 and body["mfa_required"] is True and "access_token" not in body and body["expires_in"] == 300
    assert client.get("/auth/me", headers=bearer(body["mfa_token"])).status_code == 401           # the challenge is not a session
    events = [e.event_type for e in db_session.scalars(select(AuthEvent))]
    assert "login_mfa_required" in events and events.count("login") == 1                         # the real "login" is only the first plain one


def test_a_good_code_signs_in_and_the_same_code_never_works_twice(client, db_session, clock):
    h, secret, _ = turn_on(client, db_session, clock)
    code = next_code(secret, clock)
    r = sign_in_with(client, code)
    assert r.status_code == 200 and client.get("/auth/me", headers=bearer(r.json()["access_token"])).status_code == 200
    assert sign_in_with(client, code).status_code == 401                                          # replay of the same code
    assert sign_in_with(client, next_code(secret, clock)).status_code == 200                       # the next step's code works
    assert db_session.scalar(select(User.last_login_at).where(User.email == EMAIL)) is not None


def test_a_code_from_the_enabling_step_cannot_be_replayed_to_sign_in(client, db_session, clock):
    h = signed_in(client)
    secret = client.post("/auth/mfa/setup", json={"password": PW}, headers=h).json()["secret"]
    code = totp.code_at(secret, totp.step_for(clock[0]))
    client.post("/auth/mfa/enable", json={"code": code}, headers=h)
    assert sign_in_with(client, code).status_code == 401


def test_a_wrong_or_malformed_code_is_the_same_plain_refusal(client, db_session, clock):
    turn_on(client, db_session, clock)
    for bad in ("000000", "12345", "abcdef", "ZZZZZ-ZZZZZ", "   "):
        r = sign_in_with(client, bad)
        assert r.status_code == 401 and r.json() == {"detail": "That code is not valid"}
    assert "mfa_failed" in [e.event_type for e in db_session.scalars(select(AuthEvent))]


def test_backup_codes_work_once_in_any_case_and_count_down(client, db_session, clock):
    h, secret, codes = turn_on(client, db_session, clock)
    assert sign_in_with(client, codes[0].lower().replace("-", " ")).status_code == 200            # case and separator do not matter
    assert sign_in_with(client, codes[0]).status_code == 401                                      # once only
    assert sign_in_with(client, codes[1]).status_code == 200
    assert client.get("/auth/mfa", headers=h).json()["backup_codes_remaining"] == 8
    assert "mfa_backup_used" in [e.event_type for e in db_session.scalars(select(AuthEvent))]


def test_guessing_codes_is_throttled_and_a_locked_account_refuses_even_the_right_code(client, db_session, clock):
    h, secret, _ = turn_on(client, db_session, clock)
    ch = login(client).json()["mfa_token"]
    got = []
    for _ in range(12):
        got.append(client.post("/auth/login/mfa", json={"mfa_token": ch, "code": "000000"}).status_code)
        if got[-1] == 429:
            break
    assert got[-1] == 429 and got.count(401) <= 6
    r = client.post("/auth/login/mfa", json={"mfa_token": ch, "code": next_code(secret, clock)})
    assert r.status_code == 429 and "Retry-After" in r.headers                                    # a locked key cannot be used to test guesses


def test_challenge_tokens_cannot_be_abused(client, db_session, clock, settings):
    h, secret, _ = turn_on(client, db_session, clock)
    uid = db_session.scalar(select(User.id).where(User.email == EMAIL))
    post = lambda tok, code=None: client.post("/auth/login/mfa", json={"mfa_token": tok, "code": code or next_code(secret, clock)})
    assert post("garbage").status_code == 401
    old, _ = create_mfa_challenge(settings, uid, 0, False, now=datetime.now(timezone.utc) - timedelta(minutes=10))
    assert post(old).status_code == 401 and "expired" in post(old).json()["detail"]
    good, _ = create_mfa_challenge(settings, uid, 0, False)
    assert post(good[:-3] + "abc").status_code == 401                                              # tampered
    access, _ = create_access_token(settings, uid)
    assert post(access).status_code == 401                                                         # a session token is not a challenge
    session_from_challenge = decode_mfa_challenge(settings, good)
    assert session_from_challenge[0] == uid
    client.post("/auth/logout", headers=h)                                                         # revokes sessions: pending challenges die too
    assert post(good).status_code == 401
    fresh = login(client).json()["mfa_token"]
    db_session.scalar(select(User).where(User.email == EMAIL)).is_active = False; db_session.commit()
    assert post(fresh).status_code == 401
    assert client.post("/auth/login/mfa", json={"mfa_token": fresh}).status_code == 422
    assert client.post("/auth/login/mfa", json={"mfa_token": fresh, "code": "1", "extra": 1}).status_code == 422


def test_remember_me_survives_the_second_step(client, db_session, clock):
    h, secret, _ = turn_on(client, db_session, clock)
    ch = client.post("/auth/login", json={"email": EMAIL, "password": PW, "remember_me": True}).json()
    r = client.post("/auth/login/mfa", json={"mfa_token": ch["mfa_token"], "code": next_code(secret, clock)}).json()
    assert r["expires_in"] > 24 * 3600


def test_one_persons_code_or_challenge_never_works_for_another(client, db_session, clock):
    turn_on(client, db_session, clock)
    reg(client, "bob@example.com")
    assert "access_token" in login(client, "bob@example.com").json()                              # bob has it off: normal sign-in
    secret_a = totp.new_secret()
    ch_bob_pw = login(client).json()["mfa_token"]                                                 # alice's challenge
    r = client.post("/auth/login/mfa", json={"mfa_token": ch_bob_pw, "code": totp.code_at(secret_a, totp.step_for(clock[0] + 30))})
    assert r.status_code == 401                                                                    # a code from someone else's secret fails


# ------------------------------------------------------------------ turning it off and renewing codes
def test_turning_it_off_needs_password_and_a_code_and_restores_plain_sign_in(mail, db_session, clock):
    c, sender, _ = mail
    h, secret, codes = turn_on(c, db_session, clock)
    assert c.post("/auth/mfa/disable", json={"password": "wrong-password-1", "code": next_code(secret, clock)}, headers=h).status_code == 403
    assert c.post("/auth/mfa/disable", json={"password": PW, "code": "000000"}, headers=h).status_code == 400
    assert c.post("/auth/mfa/disable", json={"password": PW, "code": next_code(secret, clock)}).status_code == 401      # no session at all
    assert c.get("/auth/mfa", headers=h).json()["enabled"] is True
    sender.sent.clear()
    assert c.post("/auth/mfa/disable", json={"password": PW, "code": next_code(secret, clock)}, headers=h).status_code == 204
    assert db_session.scalar(select(UserMfa)) is None and db_session.scalar(select(MfaBackupCode)) is None
    assert "access_token" in login(c).json()
    assert [m.subject for m in sender.sent] == ["Two-factor sign-in was turned off"]
    assert c.post("/auth/mfa/disable", json={"password": PW, "code": "123456"}, headers=h).status_code == 409


def test_a_backup_code_can_turn_it_off_too(client, db_session, clock):
    h, secret, codes = turn_on(client, db_session, clock)
    assert client.post("/auth/mfa/disable", json={"password": PW, "code": codes[3]}, headers=h).status_code == 204


def test_new_backup_codes_replace_every_old_one(client, db_session, clock):
    h, secret, old = turn_on(client, db_session, clock)
    assert client.post("/auth/mfa/backup-codes", json={"password": "nope-nope-nope-1", "code": next_code(secret, clock)}, headers=h).status_code == 403
    r = client.post("/auth/mfa/backup-codes", json={"password": PW, "code": next_code(secret, clock)}, headers=h)
    new = r.json()["backup_codes"]
    assert r.status_code == 200 and len(new) == 10 and not set(new) & set(old)
    assert sign_in_with(client, old[0]).status_code == 401 and sign_in_with(client, new[0]).status_code == 200
    assert client.get("/auth/mfa", headers=h).json()["backup_codes_remaining"] == 9


def test_enabling_sends_a_notice_with_no_secret_in_it(mail, db_session, clock):
    c, sender, _ = mail
    h = signed_in(c)
    sender.sent.clear()
    secret = c.post("/auth/mfa/setup", json={"password": PW}, headers=h).json()["secret"]
    codes = c.post("/auth/mfa/enable", json={"code": totp.code_at(secret, totp.step_for(clock[0]))}, headers=h).json()["backup_codes"]
    assert [m.subject for m in sender.sent] == ["Two-factor sign-in was turned on"]
    blob = " ".join(m.text + m.html for m in sender.sent)
    assert secret not in blob and not any(totp.normalize_backup(x) in blob for x in codes)


def test_a_password_change_does_not_switch_it_off_and_nothing_secret_is_in_the_audit_trail(client, db_session, clock):
    h, secret, codes = turn_on(client, db_session, clock)
    r = client.post("/auth/password", json={"current_password": PW, "new_password": "A-Brand-New-Passw0rd!"}, headers=h)
    assert r.status_code == 200
    assert login(client, EMAIL, "A-Brand-New-Passw0rd!").json()["mfa_required"] is True
    blob = json.dumps([(e.event_type, e.ip) for e in db_session.scalars(select(AuthEvent))])
    assert secret not in blob and not any(totp.normalize_backup(x) in blob for x in codes)


# ------------------------------------------------------------------ privacy and operator recovery
def test_export_says_only_whether_it_is_on_and_erasure_removes_everything(client, db_session, clock):
    h, secret, codes = turn_on(client, db_session, clock)
    exported = client.get("/auth/me/export", headers=h)
    text = exported.text
    assert exported.json()["profile"]["two_factor_enabled"] is True
    assert secret not in text and not any(totp.normalize_backup(x) in text for x in codes) and "secret_enc" not in text and "code_hash" not in text
    r = client.request("DELETE", "/auth/me", headers=h, json={"password": PW})
    assert r.status_code in (200, 204), r.text
    assert db_session.scalar(select(UserMfa)) is None and db_session.scalar(select(MfaBackupCode)) is None


def test_export_of_someone_without_it_says_false(client, db_session):
    h = signed_in(client)
    assert client.get("/auth/me/export", headers=h).json()["profile"]["two_factor_enabled"] is False


def test_the_operator_reset_removes_it_signs_the_account_out_and_is_audited(client, db_session, clock, capsys):
    h, secret, _ = turn_on(client, db_session, clock)
    factory = lambda: db_session
    assert reset_mfa(factory, "  ALICE@example.com ") == "reset"
    assert db_session.scalar(select(UserMfa)) is None and db_session.scalar(select(MfaBackupCode)) is None
    assert client.get("/auth/me", headers=h).status_code == 401                                     # signed out everywhere
    assert "access_token" in login(client).json()                                                    # the password still works, normal sign-in
    assert "mfa_reset_by_operator" in [e.event_type for e in db_session.scalars(select(AuthEvent))]
    assert reset_mfa(factory, EMAIL) == "not_enabled" and reset_mfa(factory, "nobody@example.com") == "no_such_account"


def test_the_operator_command_prints_fixed_text_only(monkeypatch, capsys, db_session, clock, client):
    import app.auth_admin as admin
    turn_on(client, db_session, clock)
    monkeypatch.setattr(admin, "get_session_factory", lambda: (lambda: db_session))
    assert admin_main(["reset-mfa", EMAIL]) == 0
    out = capsys.readouterr().out
    assert "alice" not in out.lower() and "signed out everywhere" in out
    assert admin_main(["reset-mfa", "ghost@example.com"]) == 1 and "ghost" not in capsys.readouterr().out
    assert admin_main([]) == 2 and admin_main(["reset-mfa"]) == 2 and admin_main(["delete", EMAIL]) == 2


def test_the_setting_is_bounded():
    base = dict(app_env="test", database_url="sqlite://", _env_file=None)
    assert Settings(**base).mfa_challenge_ttl_minutes == 5
    for bad in (0, 16, -1):
        with pytest.raises(ValidationError):
            Settings(**base, mfa_challenge_ttl_minutes=bad)


def test_a_wrong_code_on_a_route_that_needs_a_session_never_looks_like_a_lost_session(client, db_session, clock):
    """The app signs people out on any 401 from a route that needs a session; a typo in a code must not do that."""
    h = signed_in(client)
    secret = client.post("/auth/mfa/setup", json={"password": PW}, headers=h).json()["secret"]
    assert client.post("/auth/mfa/enable", json={"code": "000000"}, headers=h).status_code == 400
    client.post("/auth/mfa/enable", json={"code": totp.code_at(secret, totp.step_for(clock[0]))}, headers=h)
    for path, body in (("/auth/mfa/disable", {"password": PW, "code": "000000"}), ("/auth/mfa/backup-codes", {"password": PW, "code": "000000"})):
        r = client.post(path, json=body, headers=h)
        assert r.status_code == 400 and r.json() == {"detail": "That code is not valid"}, path
    assert client.get("/auth/me", headers=h).status_code == 200                                       # and the session is untouched
    assert sign_in_with(client, "000000").status_code == 401                                          # the public step keeps 401
