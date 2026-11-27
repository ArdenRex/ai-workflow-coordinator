"""C4: error tracking and the scheduler watchdog. Proves: nothing sensitive can leave through error tracking (allow-list scrubber, checked
end to end with the real SDK), it is off without a DSN and can never stop the app, and the operator hears about a stopped worker once, again
only after the gap, and once on recovery, with no customer data in the message."""
import json
import sys
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
from sqlalchemy import select

from app import observability as obs
from app.config import Settings
from app.email.sender import MemorySender
from app.models.base import utcnow
from app.models.operator_alert import OperatorAlert
from app.models.scheduler import SchedulerHeartbeat
from app.workflows import watchdog as wd

DSN = "https://publickey@o0.ingest.example.invalid/1"


# ------------------------------------------------------------------ scrubbing
def test_redact_removes_secrets_but_keeps_ids_and_plain_words():
    uid = "3f2b8a52-0b5c-4a52-9c25-0d3f6a3a9e11"
    s = obs.redact(f"failed for ann@acme.co with Bearer abc.def.ghi password=hunter2 token: sk-live-AAAAAAAAAAAAAAAAAAAAAAAAAAAA "
                   f"at /x?code=SECRETCODE jwt eyJhbGciOi.eyJzdWIiOi.SflKxwRJSM workspace {uid} timeout")
    for leaked in ("ann@acme.co", "abc.def.ghi", "hunter2", "sk-live", "SECRETCODE", "eyJhbGciOi"):
        assert leaked not in s
    assert uid in s and "timeout" in s and "failed for" in s
    assert len(obs.redact("x " * 1000)) <= obs.MAX_LEN


def nasty_event():
    return {"event_id": "e1", "level": "error", "platform": "python", "timestamp": "2026-11-21T00:00:00Z", "environment": "production",
            "future_field": "LEAK-future", "server_name": "LEAK-host", "user": {"email": "LEAK-user@x.com", "ip_address": "1.2.3.4"},
            "extra": {"api_key": "LEAK-extra"}, "breadcrumbs": {"values": [{"message": "LEAK-crumb"}]}, "contexts": {"x": "LEAK-ctx"},
            "modules": {"secret_pkg": "1"}, "tags": {"component": "api", "customer": "LEAK-tag"},
            "request": {"url": "https://api.example.com/workspaces/w1/goals?token=LEAK-query", "method": "POST", "query_string": "token=LEAK-query",
                        "headers": {"Authorization": "Bearer LEAK-header"}, "cookies": {"s": "LEAK-cookie"}, "data": {"password": "LEAK-body"},
                        "env": {"REMOTE_ADDR": "1.2.3.4"}},
            "logentry": {"message": "Unhandled error on %s", "formatted": "Unhandled error on POST /x password=LEAK-log", "params": ["LEAK-param"]},
            "exception": {"values": [{"type": "ValueError", "module": "builtins", "value": "bad thing for LEAK-mail@x.com password=LEAK-exc",
                                      "stacktrace": {"frames": [{"filename": "app/api/goals.py", "function": "create", "lineno": 42, "in_app": True,
                                                                 "vars": {"token": "LEAK-var"}, "context_line": "token = 'LEAK-src'",
                                                                 "pre_context": ["LEAK-pre"], "post_context": ["LEAK-post"], "abs_path": "/srv/LEAK-path/goals.py"}]}}]}}


def test_scrub_event_is_an_allow_list_and_keeps_what_helps_debugging():
    out = obs.scrub_event(nasty_event())
    assert "LEAK" not in json.dumps(out)
    ex = out["exception"]["values"][0]
    assert ex["type"] == "ValueError" and "bad thing" in ex["value"]
    assert ex["stacktrace"]["frames"] == [{"filename": "app/api/goals.py", "function": "create", "lineno": 42, "in_app": True}]
    assert out["request"] == {"method": "POST", "url": "/workspaces/w1/goals"} and out["tags"] == {"component": "api"}
    assert out["environment"] == "production" and out["level"] == "error"


# ------------------------------------------------------------------ initialisation
def settings_with(settings, **kw):
    return settings.model_copy(update=kw)


def test_off_without_a_dsn(settings, monkeypatch):
    import sentry_sdk
    monkeypatch.setattr(sentry_sdk, "init", lambda *a, **k: pytest.fail("must not start without a DSN"))
    assert obs.init_error_tracking(settings, "api") is False
    assert obs.init_error_tracking(settings_with(settings, sentry_dsn=SecretStr("  ")), "api") is False


def test_on_with_the_safe_options(settings, monkeypatch):
    import sentry_sdk
    seen = {}
    monkeypatch.setattr(sentry_sdk, "init", lambda **k: seen.update(k))
    monkeypatch.setattr(sentry_sdk, "set_tag", lambda k, v: seen.update(tag=(k, v)))
    assert obs.init_error_tracking(settings_with(settings, sentry_dsn=SecretStr(DSN)), "worker") is True
    assert seen["dsn"] == DSN and seen["send_default_pii"] is False and seen["max_breadcrumbs"] == 0 and seen["include_local_variables"] is False
    assert seen["traces_sample_rate"] == 0.0 and seen["max_request_body_size"] == "never" and seen["before_send"] is obs.scrub_event
    assert seen["before_send_transaction"](None, None) is None and seen["tag"] == ("component", "worker")


def test_a_dsn_without_the_sdk_stops_startup_and_a_broken_init_never_does(settings, monkeypatch):
    import sentry_sdk
    s = settings_with(settings, sentry_dsn=SecretStr(DSN))
    monkeypatch.setattr(sentry_sdk, "init", lambda **k: (_ for _ in ()).throw(RuntimeError("boom")))
    assert obs.init_error_tracking(s, "api") is False
    monkeypatch.setitem(sys.modules, "sentry_sdk", None)
    with pytest.raises(RuntimeError, match="not installed"):
        obs.init_error_tracking(s, "api")


def test_end_to_end_a_real_crash_reaches_the_transport_scrubbed(settings, app, monkeypatch):
    import sentry_sdk
    from sentry_sdk.transport import Transport
    sent = []

    class Capture(Transport):
        def capture_envelope(self, envelope):
            for item in envelope.items:
                if item.headers.get("type") == "event":
                    sent.append(item.payload.json)

    def boom():
        raise ValueError("exploded for LEAK-mail@x.com password=LEAK-secret")
    app.add_api_route("/__boom", boom, methods=["POST"])
    try:
        assert obs.init_error_tracking(settings_with(settings, sentry_dsn=SecretStr(DSN)), "api", transport=Capture()) is True
        r = TestClient(app, raise_server_exceptions=False).post("/__boom?token=LEAK-query", json={"password": "LEAK-body"},
                                                                 headers={"Authorization": "Bearer LEAK-header", "Cookie": "s=LEAK-cookie"})
        assert r.status_code == 500 and r.json() == {"detail": "Internal server error"}
        sentry_sdk.flush(2)
    finally:
        sentry_sdk.get_client().close()
        sentry_sdk.init()
    assert sent, "the crash was not reported"
    blob = json.dumps(sent)
    assert "LEAK" not in blob and "ValueError" in blob and "/__boom" in blob and '"component": "api"' in blob


# ------------------------------------------------------------------ settings
def test_settings_are_validated():
    base = dict(app_env="test", database_url="sqlite://", _env_file=None)
    assert Settings(**base, sentry_dsn=SecretStr(f"  {DSN} ")).sentry_dsn.get_secret_value() == DSN
    assert Settings(**base, sentry_dsn=SecretStr("")).sentry_dsn is None
    for bad in ("http://k@h/1", "not a dsn", "https://nokey.example.com/1 extra"):
        with pytest.raises(ValidationError):
            Settings(**base, sentry_dsn=SecretStr(bad))
    assert Settings(**base, operator_alert_email=" ops@acme.co ").operator_alert_email == "ops@acme.co"
    for bad in ("ops@acme.co, x@y.co", "no-at", "a@b", "a@b.co\nBcc: x@y.co"):
        with pytest.raises(ValidationError):
            Settings(**base, operator_alert_email=bad)
    for bad in (4, 1441):
        with pytest.raises(ValidationError):
            Settings(**base, watchdog_repeat_minutes=bad)


# ------------------------------------------------------------------ watchdog
def beat(db, seconds_ago, interval=60):
    row = db.scalar(select(SchedulerHeartbeat))
    t = utcnow() - timedelta(seconds=seconds_ago)
    if row is None:
        db.add(SchedulerHeartbeat(name="workflow_ticker", beat_at=t, interval_seconds=interval))
    else:
        row.beat_at = t
    db.commit()


def ops(settings, **kw):
    return settings.model_copy(update=dict(operator_alert_email="ops@acme.co", **kw))


def test_state_follows_three_intervals(db_session):
    assert wd.heartbeat_state(db_session)[0] == "never"
    beat(db_session, 100)
    assert wd.heartbeat_state(db_session)[0] == "running"
    beat(db_session, 200)
    assert wd.heartbeat_state(db_session)[0] == "stale"


def test_down_is_told_once_then_after_the_gap_and_recovery_once(db_session, settings):
    s, mail = ops(settings), MemorySender()
    t0 = utcnow()
    beat(db_session, 600)
    assert wd.check(s, lambda: db_session, mail, t0) == "stale" and [m.subject.split(": ")[1] for m in mail.sent] == ["scheduler worker is down"]
    assert mail.sent[0].to == "ops@acme.co" and "Last heartbeat" in mail.sent[0].text and "never reported" not in mail.sent[0].text
    assert wd.check(s, lambda: db_session, mail, t0 + timedelta(minutes=5)) == "stale" and len(mail.sent) == 1          # inside the gap
    assert wd.check(s, lambda: db_session, mail, t0 + timedelta(minutes=61)) == "stale" and len(mail.sent) == 2          # reminder
    beat(db_session, 5)
    assert wd.check(s, lambda: db_session, mail, utcnow()) == "running" and mail.sent[-1].subject.endswith("scheduler worker recovered")
    assert db_session.scalar(select(OperatorAlert)) is None
    assert wd.check(s, lambda: db_session, mail, utcnow()) == "running" and len(mail.sent) == 3                          # nothing more


def test_never_reported_is_worded_differently_and_a_healthy_worker_sends_nothing(db_session, settings):
    s, mail = ops(settings), MemorySender()
    assert wd.check(s, lambda: db_session, mail) == "never" and "never reported" in mail.sent[0].text
    beat(db_session, 5)
    db_session.query(OperatorAlert).delete(); db_session.commit()
    mail2 = MemorySender()
    assert wd.check(s, lambda: db_session, mail2) == "running" and mail2.sent == []


def test_no_operator_address_email_off_or_failing_provider_never_raises(db_session, settings):
    beat(db_session, 600)
    for s, mail in ((settings, MemorySender()), (ops(settings), MemorySender(fail=True))):
        assert wd.check(s, lambda: db_session, mail) == "stale"
    off = MemorySender(); off.available = False
    assert wd.check(ops(settings), lambda: db_session, off) == "stale" and off.sent == []
    assert db_session.scalar(select(OperatorAlert)) is not None                       # recorded first: at most once per gap


def test_a_database_failure_is_reported_as_unknown_not_raised(settings):
    def broken():
        raise RuntimeError("db down")
    assert wd.check(ops(settings), broken, MemorySender()) == "unknown"


def test_the_command_exits_by_state(db_session, settings, monkeypatch, capsys):
    import app.database as database
    monkeypatch.setattr(database, "get_session_factory", lambda: (lambda: db_session))
    monkeypatch.setattr(wd, "get_settings", lambda: settings)
    monkeypatch.setattr(wd, "build_sender", lambda s: MemorySender())
    assert wd.main() == 1 and "never" in capsys.readouterr().out
    beat(db_session, 5)
    assert wd.main() == 0 and "running" in capsys.readouterr().out


def test_the_public_worker_health_endpoint_answers_one_word(client, db_session):
    r = client.get("/health/worker")
    assert r.status_code == 503 and r.json() == {"status": "never"}
    beat(db_session, 5)
    r = client.get("/health/worker")
    assert r.status_code == 200 and r.json() == {"status": "running"}
    beat(db_session, 900)
    r = client.get("/health/worker")
    assert r.status_code == 503 and r.json() == {"status": "stale"}
