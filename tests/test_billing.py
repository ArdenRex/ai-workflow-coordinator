"""B4: billing with Polar. Proves: nothing is ever granted without a verified webhook, a missing secret or a bad signature is refused
(never skipped), only the owner can start checkout or open the portal, only a polar.sh link reaches the browser, plans change the AI cap,
a billed workspace cannot be deleted, and one workspace's subscription never touches another's."""
import base64
import hashlib
import hmac
import json
import time

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select

from app.billing import polar
from app.config import Settings, get_settings
from app.llm import usage as u
from app.models import SystemEvent
from app.models.billing import WorkspaceSubscription
from app.models.usage import AiUsageDaily
from tests.test_agent_runs_api import intent_json, rig  # noqa: F401
from tests.test_privacy import PW

SECRET = "whsec_c2VjcmV0LWtleS1mb3ItdGVzdHM="         # new style: the part after the prefix is base64
OLD_SECRET = "polar_whs_legacy-secret-value-1234"      # old style: the whole text is the key
PRODUCT = "prod_pro"


def billing(app, settings, **kw):
    cfg = dict(billing_enabled=True, polar_access_token=SecretStr("polar_oat_test"), polar_webhook_secret=SecretStr(SECRET),
               polar_product_id=PRODUCT, frontend_url="https://app.example.com", ai_free_monthly_cap_units=1000, ai_paid_monthly_cap_units=0)
    cfg.update(kw)
    s = settings.model_copy(update=cfg)
    app.dependency_overrides[get_settings] = lambda: s
    return s


def sign(secret, body: bytes, msg_id="msg_1", ts=None, scheme="new"):
    ts = str(int(time.time()) if ts is None else ts)
    if scheme == "new":
        key = base64.b64decode(secret[len("whsec_"):])
    else:
        key = secret.encode()
    sig = base64.b64encode(hmac.new(key, f"{msg_id}.{ts}.".encode() + body, hashlib.sha256).digest()).decode()
    return {"webhook-id": msg_id, "webhook-timestamp": ts, "webhook-signature": f"v1,{sig}", "content-type": "application/json"}


def sub_event(ws_id, status="active", product=PRODUCT, modified="2026-11-19T10:00:00Z", via="external_id", etype="subscription.updated", **extra):
    data = {"id": "sub_1", "status": status, "product_id": product, "modified_at": modified, "current_period_end": "2026-12-19T10:00:00Z",
            "cancel_at_period_end": False, "customer": {"id": "cus_1", "external_id": ws_id if via == "external_id" else None},
            "metadata": {"workspace_id": ws_id} if via == "metadata" else {}, **extra}
    return {"type": etype, "timestamp": modified, "data": data}


def hook(client, event, secret=SECRET, scheme="new", **kw):
    body = json.dumps(event).encode()
    return client.post("/billing/polar/webhook", content=body, headers=sign(secret, body, scheme=scheme, **kw))


def mock_polar(monkeypatch, handler):
    monkeypatch.setattr(polar, "HTTP_TRANSPORT", httpx.MockTransport(handler))


def url(ws, tail=""):
    return f"/workspaces/{ws['id']}/billing{tail}"


def paid_state(client, hs, ws):
    return client.get(url(ws), headers=hs["owner"]).json()


# ------------------------------------------------------------------ off and fail-closed
def test_with_billing_off_nothing_can_be_bought_or_granted(rig, app, settings):
    client, hs, ws, _, _ = rig
    body = client.get(url(ws), headers=hs["admin"]).json()
    assert (body["enabled"], body["plan"], body["status"]) == (False, "free", None)
    assert client.post(url(ws, "/checkout"), headers=hs["owner"]).status_code == 409       # a clean 4xx, never a 5xx, on workspace routes
    assert client.post(url(ws, "/portal"), headers=hs["owner"]).status_code == 409
    assert hook(client, sub_event(ws["id"])).status_code == 503                         # even a correctly signed event is refused while off
    assert paid_state(client, hs, ws)["plan"] == "free"


def test_a_missing_webhook_secret_refuses_everything_and_never_skips_the_check(rig, app, settings):
    client, hs, ws, _, _ = rig
    billing(app, settings, polar_webhook_secret=None)
    assert hook(client, sub_event(ws["id"])).status_code == 503
    assert client.post("/billing/polar/webhook", content=b"{}").status_code == 503
    assert paid_state(client, hs, ws)["plan"] == "free"


def test_billing_on_with_missing_settings_stops_the_app_from_starting():
    base = dict(_env_file=None, billing_enabled=True)
    with pytest.raises(Exception):
        Settings(**base)
    with pytest.raises(Exception):
        Settings(**base, polar_access_token=SecretStr("t"), polar_webhook_secret=SecretStr("s"), polar_product_id="p")      # no FRONTEND_URL
    ok = Settings(**base, polar_access_token=SecretStr("t"), polar_webhook_secret=SecretStr("s"), polar_product_id="p", frontend_url="https://a.example")
    assert ok.billing_enabled
    with pytest.raises(Exception):
        Settings(_env_file=None, polar_api_base="http://api.polar.sh")


# ------------------------------------------------------------------ webhook signature
def test_a_genuine_event_in_either_key_style_makes_the_workspace_paid(rig, app, settings):
    client, hs, ws, other, _ = rig
    billing(app, settings)
    r = hook(client, sub_event(ws["id"]))
    assert r.status_code == 200 and r.json() == {"status": "applied"}
    got = paid_state(client, hs, ws)
    assert (got["plan"], got["status"], got["cancel_at_period_end"], got["monthly_ai_cap_units"]) == ("paid", "active", False, None)
    assert client.get(url(other), headers=hs["outsider"]).json()["plan"] == "free"             # the other company is untouched
    billing(app, settings, polar_webhook_secret=SecretStr(OLD_SECRET))
    assert hook(client, sub_event(other["id"]), secret=OLD_SECRET, scheme="old", msg_id="msg_2").json()["status"] == "applied"
    assert client.get(url(other), headers=hs["outsider"]).json()["plan"] == "paid"


@pytest.mark.parametrize("mutate", ["body", "secret", "stale", "future", "no_headers", "garbage_ts", "no_v1"])
def test_a_forged_tampered_stale_or_incomplete_event_is_refused_and_changes_nothing(rig, app, settings, db_session, mutate):
    client, hs, ws, _, _ = rig
    billing(app, settings)
    ev = json.dumps(sub_event(ws["id"])).encode()
    h = sign(SECRET, ev)
    if mutate == "body":
        ev = ev.replace(b"active", b"actives")
    elif mutate == "secret":
        h = sign("whsec_" + base64.b64encode(b"another-key").decode(), ev)
    elif mutate == "stale":
        h = sign(SECRET, ev, ts=int(time.time()) - 3600)
    elif mutate == "future":
        h = sign(SECRET, ev, ts=int(time.time()) + 3600)
    elif mutate == "no_headers":
        h = {"content-type": "application/json"}
    elif mutate == "garbage_ts":
        h["webhook-timestamp"] = "yesterday"
    elif mutate == "no_v1":
        h["webhook-signature"] = h["webhook-signature"].replace("v1,", "v2,")
    r = client.post("/billing/polar/webhook", content=ev, headers=h)
    assert r.status_code == 401 and r.json()["detail"]["code"] == "invalid_signature"
    assert db_session.scalar(select(WorkspaceSubscription)) is None and paid_state(client, hs, ws)["plan"] == "free"


def test_several_signatures_in_one_header_are_accepted_if_any_matches(rig, app, settings):
    client, hs, ws, _, _ = rig
    billing(app, settings)
    ev = json.dumps(sub_event(ws["id"])).encode()
    h = sign(SECRET, ev)
    h["webhook-signature"] = "v1,AAAA " + h["webhook-signature"]
    assert client.post("/billing/polar/webhook", content=ev, headers=h).status_code == 200


# ------------------------------------------------------------------ what an event may and may not do
def test_events_for_another_product_an_unknown_workspace_an_unknown_status_or_a_non_subscription_are_ignored(rig, app, settings, db_session):
    client, hs, ws, _, _ = rig
    billing(app, settings)
    cases = [(sub_event(ws["id"], product="prod_other"), "ignored_product"), (sub_event("no-such-workspace"), "ignored_workspace"),
             (sub_event(ws["id"], status="wonderful"), "ignored_status"), ({"type": "order.paid", "data": {}}, "ignored_event"),
             ({"type": "subscription.updated", "data": "x"}, "ignored_event"), (sub_event(ws["id"], via="none"), "ignored_workspace")]
    for i, (ev, want) in enumerate(cases):
        assert hook(client, ev, msg_id=f"m{i}").json() == {"status": want}, want
    assert db_session.scalar(select(WorkspaceSubscription)) is None and paid_state(client, hs, ws)["plan"] == "free"
    assert hook(client, b"not json".decode() and {"type": 1}).json() == {"status": "ignored_event"}


def test_the_workspace_can_also_be_found_from_checkout_metadata(rig, app, settings):
    client, hs, ws, _, _ = rig
    billing(app, settings)
    assert hook(client, sub_event(ws["id"], via="metadata")).json()["status"] == "applied"
    assert paid_state(client, hs, ws)["plan"] == "paid"


def test_cancel_ends_the_plan_past_due_keeps_it_with_a_warning_and_old_events_cannot_undo_newer_ones(rig, app, settings):
    client, hs, ws, _, _ = rig
    billing(app, settings)
    hook(client, sub_event(ws["id"], modified="2026-11-19T10:00:00Z"), msg_id="a")
    hook(client, sub_event(ws["id"], status="past_due", modified="2026-11-19T11:00:00Z"), msg_id="b")
    got = paid_state(client, hs, ws)
    assert (got["plan"], got["payment_problem"]) == ("paid", True)
    assert hook(client, sub_event(ws["id"], status="active", modified="2026-11-19T10:30:00Z"), msg_id="c").json()["status"] == "ignored_stale"
    assert paid_state(client, hs, ws)["status"] == "past_due"                                    # the older "active" did not win
    hook(client, sub_event(ws["id"], status="canceled", modified="2026-11-19T12:00:00Z"), msg_id="d")
    assert paid_state(client, hs, ws)["plan"] == "free"
    hook(client, sub_event(ws["id"], status="active", cancel_at_period_end=True, modified="2026-11-19T13:00:00Z"), msg_id="e")
    got = paid_state(client, hs, ws)
    assert (got["plan"], got["cancel_at_period_end"]) == ("paid", True)


def test_a_plan_change_is_written_to_the_audit_trail_without_payment_details(rig, app, settings, db_session):
    client, hs, ws, _, _ = rig
    billing(app, settings)
    hook(client, sub_event(ws["id"]))
    ev = db_session.scalar(select(SystemEvent).where(SystemEvent.event_type == "billing.subscription_changed"))
    assert ev.workspace_id == ws["id"] and ev.payload == {"from": None, "to": "active", "paid": True}


# ------------------------------------------------------------------ checkout and portal
def test_only_the_owner_can_start_checkout_and_it_talks_to_polar_correctly_and_grants_nothing(rig, app, settings, monkeypatch):
    client, hs, ws, _, _ = rig
    billing(app, settings)
    seen = []

    def handler(req):
        seen.append((str(req.url), req.headers["authorization"], json.loads(req.content)))
        return httpx.Response(201, json={"url": "https://sandbox.polar.sh/checkout/abc", "id": "c1"})
    mock_polar(monkeypatch, handler)
    for who, code in (("admin", 403), ("member", 403), ("viewer", 403), ("outsider", 404)):
        assert client.post(url(ws, "/checkout"), headers=hs[who]).status_code == code
    assert not seen
    r = client.post(url(ws, "/checkout"), headers=hs["owner"])
    assert r.status_code == 200 and r.json() == {"url": "https://sandbox.polar.sh/checkout/abc"}
    (u_, auth, body), = seen
    assert u_ == "https://api.polar.sh/v1/checkouts/" and auth == "Bearer polar_oat_test"
    assert body["products"] == [PRODUCT] and body["external_customer_id"] == ws["id"] and body["customer_email"] == "owner@x.com"
    assert body["success_url"] == "https://app.example.com/billing?checkout=done" and body["metadata"] == {"workspace_id": ws["id"]}
    assert paid_state(client, hs, ws)["plan"] == "free"                      # starting checkout, or coming back from it, grants nothing


def test_a_provider_failure_or_an_odd_link_never_reaches_the_browser(rig, app, settings, monkeypatch):
    client, hs, ws, _, _ = rig
    billing(app, settings)
    for resp in (httpx.Response(500, json={}), httpx.Response(201, json={"url": "https://evil.example/pay"}), httpx.Response(201, json={"url": "http://polar.sh/x"}),
                 httpx.Response(201, json={"url": "https://polar.sh.evil.example/x"}), httpx.Response(201, json={}), httpx.Response(201, text="nope")):
        mock_polar(monkeypatch, lambda req, resp=resp: resp)
        r = client.post(url(ws, "/checkout"), headers=hs["owner"])
        assert r.status_code == 502 and "polar_oat_test" not in r.text

    def boom(req):
        raise httpx.ConnectError("down")
    mock_polar(monkeypatch, boom)
    assert client.post(url(ws, "/checkout"), headers=hs["owner"]).status_code == 502


def test_checkout_is_refused_when_already_paid_and_the_portal_needs_a_subscription(rig, app, settings, monkeypatch):
    client, hs, ws, _, _ = rig
    billing(app, settings)
    mock_polar(monkeypatch, lambda req: httpx.Response(201, json={"customer_portal_url": "https://polar.sh/portal/xyz"}))
    assert client.post(url(ws, "/portal"), headers=hs["owner"]).status_code == 409
    hook(client, sub_event(ws["id"]))
    assert client.post(url(ws, "/checkout"), headers=hs["owner"]).status_code == 409
    seen = []
    mock_polar(monkeypatch, lambda req: (seen.append(json.loads(req.content)), httpx.Response(201, json={"customer_portal_url": "https://polar.sh/portal/xyz"}))[1])
    r = client.post(url(ws, "/portal"), headers=hs["owner"])
    assert r.json() == {"url": "https://polar.sh/portal/xyz"} and seen == [{"external_customer_id": ws["id"], "return_url": "https://app.example.com/billing"}]
    assert client.post(url(ws, "/portal"), headers=hs["admin"]).status_code == 403


def test_admins_can_see_the_plan_but_members_and_outsiders_cannot(rig, app, settings):
    client, hs, ws, _, _ = rig
    billing(app, settings)
    assert client.get(url(ws), headers=hs["admin"]).status_code == 200
    assert client.get(url(ws), headers=hs["member"]).status_code == 403 and client.get(url(ws), headers=hs["outsider"]).status_code == 404
    assert client.get(url(ws)).status_code == 401


# ------------------------------------------------------------------ plan -> AI allowance
def test_the_plan_sets_the_ai_cap_free_is_limited_paid_is_not_and_billing_off_uses_the_single_operator_cap(rig, app, settings, db_session):
    client, hs, ws, other, script = rig
    s = billing(app, settings)
    db_session.add(AiUsageDaily(workspace_id=ws["id"], day=u.today(), source="platform", calls=1, failed_calls=0, input_units=5000, output_units=0)); db_session.commit()
    assert client.get(f"/workspaces/{ws['id']}/ai-usage", headers=hs["owner"]).json()["status"] == "blocked"      # free cap is 1000
    script.append(intent_json())
    assert client.post(f"/workspaces/{ws['id']}/ai/understand", json={"message": "Check the status"}, headers=hs["member"]).status_code == 402
    hook(client, sub_event(ws["id"]))                                                                               # upgrade
    assert client.get(f"/workspaces/{ws['id']}/ai-usage", headers=hs["owner"]).json()["status"] == "ok"
    script.append(intent_json())
    assert client.post(f"/workspaces/{ws['id']}/ai/understand", json={"message": "Check the status"}, headers=hs["member"]).status_code == 200
    billing(app, settings, ai_paid_monthly_cap_units=2000)
    assert client.get(url(ws), headers=hs["owner"]).json()["monthly_ai_cap_units"] == 2000
    billing(app, settings, billing_enabled=False, ai_platform_monthly_cap_units=777)
    assert client.get(url(ws), headers=hs["owner"]).json()["monthly_ai_cap_units"] == 777                          # off: the old single cap


# ------------------------------------------------------------------ deletion, export
def test_a_workspace_with_a_paid_plan_cannot_be_deleted_until_it_is_cancelled(rig, app, settings, db_session):
    client, hs, ws, _, _ = rig
    billing(app, settings)
    hook(client, sub_event(ws["id"]))
    body = {"password": PW, "confirm_name": ws["name"]}
    r = client.request("DELETE", f"/workspaces/{ws['id']}", json=body, headers=hs["owner"])
    assert r.status_code == 409 and "Cancel" in r.json()["detail"]
    assert client.get(url(ws), headers=hs["owner"]).status_code == 200                                              # still there
    hook(client, sub_event(ws["id"], status="canceled", modified="2026-11-19T12:00:00Z"), msg_id="z")
    assert client.request("DELETE", f"/workspaces/{ws['id']}", json=body, headers=hs["owner"]).status_code == 204
    assert db_session.scalar(select(WorkspaceSubscription)) is None                                                # erased with the workspace


def test_the_export_shows_the_plan_state_but_no_payment_ids(rig, app, settings):
    client, hs, ws, _, _ = rig
    billing(app, settings)
    hook(client, sub_event(ws["id"]))
    doc = client.get(f"/workspaces/{ws['id']}/export", headers=hs["owner"]).json()
    row = doc["workspace_subscriptions"][0]
    assert row["status"] == "active" and set(row) == {"id", "status", "current_period_end", "cancel_at_period_end", "created_at"}
    assert "cus_1" not in json.dumps(doc) and "sub_1" not in json.dumps(doc)
