"""C11: retry for failed emails. Proves: a temporary failure is tried again and then delivered; the number of tries is bounded; a permanent failure
is not repeated; the wait doubles; a message is delivered at most once; nothing is ever raised or logged with an address or content; the settings
are validated and reach the real sender; and the callers (alerts) see a recovered send as sent."""
import logging

import pytest

from tests.test_password_reset import mail  # noqa: F401

from app.config import Settings
from app.email import sender as S
from app.email.sender import EmailError, MemorySender, OutboundEmail, build_sender, send_safely

MSG = OutboundEmail(to="secret.person@example.com", subject="SUBJECT-LEAK", text="BODY-LEAK")


@pytest.fixture
def sleeps(monkeypatch):
    waited = []
    monkeypatch.setattr(S.time, "sleep", lambda s: waited.append(s))
    return waited


def test_a_temporary_failure_is_retried_and_delivered_once(sleeps):
    m = MemorySender(fail_times=2, attempts=3)
    m.retry_delay = 1.0
    assert send_safely(m, MSG) is True
    assert m.calls == 3 and len(m.sent) == 1                       # delivered exactly once
    assert sleeps == [1.0, 2.0]                                    # the wait doubles


def test_tries_are_bounded_and_the_failure_is_reported_not_raised(sleeps):
    m = MemorySender(fail=True, attempts=3)
    m.retry_delay = 1.0
    assert send_safely(m, MSG) is False
    assert m.calls == 3 and m.sent == [] and sleeps == [1.0, 2.0]  # no wait after the last try


def test_one_attempt_means_no_retry(sleeps):
    m = MemorySender(fail=True, attempts=1)
    assert send_safely(m, MSG) is False and m.calls == 1 and sleeps == []


@pytest.mark.parametrize("code", sorted(S.PERMANENT_CODES))
def test_a_permanent_failure_is_not_repeated(code, sleeps):
    m = MemorySender(fail=True, code=code, attempts=5)
    assert send_safely(m, MSG) is False and m.calls == 1 and sleeps == []


def test_an_unexpected_error_in_a_custom_sender_is_retried_and_never_raised(sleeps):
    class Boom(S.EmailSender):
        available = True
        retry_attempts = 2
        calls = 0

        def send(self, msg):
            Boom.calls += 1
            raise RuntimeError("boom with secret.person@example.com")
    assert send_safely(Boom(), MSG) is False and Boom.calls == 2


def test_the_log_holds_codes_only_never_the_address_subject_or_body(sleeps):
    records = []

    class Keep(logging.Handler):
        def emit(self, record):
            records.append(record)
    log = logging.getLogger("app.email.sender")
    h, old = Keep(level=logging.DEBUG), (log.level, log.disabled)
    log.addHandler(h); log.setLevel(logging.INFO); log.disabled = False         # own handler: other tests may change propagation
    try:
        m = MemorySender(fail=True, attempts=3)
        m.retry_delay = 0.5
        send_safely(m, MSG)
    finally:
        log.removeHandler(h); log.setLevel(old[0]); log.disabled = old[1]
    text = " ".join(r.getMessage() + " " + str(r.__dict__) for r in records)
    assert records and "secret.person" not in text and "SUBJECT-LEAK" not in text and "BODY-LEAK" not in text
    assert any(getattr(r, "attempts", None) == 3 for r in records)


def test_a_disabled_sender_does_not_try_or_wait(sleeps):
    assert send_safely(S.DisabledSender(), MSG) is False and sleeps == []


def test_settings_are_validated_and_reach_the_real_sender():
    base = dict(app_env="test", database_url="sqlite://", _env_file=None)
    for bad in ({"email_send_attempts": 0}, {"email_send_attempts": 6}, {"email_retry_delay_seconds": -1}, {"email_retry_delay_seconds": 31}):
        with pytest.raises(ValueError):
            Settings(**base, **bad)
    s = Settings(**base, email_backend="console", frontend_url="https://x.test", email_send_attempts=4, email_retry_delay_seconds=0.5)
    b = build_sender(s)
    assert (b.retry_attempts, b.retry_delay) == (4, 0.5)
    assert build_sender(Settings(**base)).available is False


def test_the_smtp_sender_gets_the_settings_and_wraps_provider_errors_as_codes(monkeypatch, sleeps):
    s = Settings(app_env="test", database_url="sqlite://", _env_file=None, email_backend="smtp", smtp_host="smtp.example.test",
                 email_from="no-reply@example.test", frontend_url="https://x.test", smtp_security="none", email_send_attempts=3, email_retry_delay_seconds=1)
    b = build_sender(s)
    n = {"c": 0}

    def flaky(self, host, port, timeout=None):
        n["c"] += 1
        raise ConnectionRefusedError("down")
    monkeypatch.setattr(S.smtplib.SMTP, "__init__", flaky)
    assert send_safely(b, MSG) is False and n["c"] == 3 and sleeps == [1.0, 2.0]       # a refused connection is temporary: tried 3 times


def test_an_approval_alert_survives_a_temporary_failure_and_is_sent_once(sleeps, db_session, mail):
    from app.models.enums import Role  # noqa: F401
    from tests.test_approval_alerts import pend, run as run_approvals, workspace
    c, _, _ = mail
    ws = workspace(c, db_session)
    pend(db_session, ws)
    m = MemorySender(fail_times=1, attempts=3)
    assert run_approvals(db_session, m) == 1 and len(m.sent) == 1 and m.calls == 2
    assert run_approvals(db_session, m) == 0 and len(m.sent) == 1                  # marked first: never twice


def test_an_unavailable_sender_is_never_used_even_if_it_could_deliver(sleeps):
    m = MemorySender()
    m.available = False
    assert send_safely(m, MSG) is False and m.calls == 0 and m.sent == []
