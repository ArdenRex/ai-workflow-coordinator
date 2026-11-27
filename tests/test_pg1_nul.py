"""PG1: PostgreSQL cannot store a NUL character in text (SQLite could), so a NUL in an address, query or JSON body must end in a
clean 4xx, never a 500. Found by running the whole suite on real PostgreSQL."""
import uuid

from fastapi.testclient import TestClient

from tests.route_discovery import api_routes
from tests.test_isolation import world  # noqa: F401

NUL_KEYS = ("name", "email", "full_name", "password", "content", "goal", "title", "note", "key", "role", "text", "description",
            "label", "slug", "provider", "token", "workflow_key", "timezone", "time", "reason", "instruction", "id", "value")


def test_nul_in_the_address_or_query_is_a_clean_400(client, world):
    hs, a, b = world
    for path in (f"/workspaces/{a['id']}/members/x%00y", f"/workspaces/{a['id']}/activity?event_type=a%00b", "/auth/verify-email%00"):
        res = client.delete(path, headers=hs["a_owner"]) if "members" in path else client.get(path, headers=hs["a_owner"])
        assert res.status_code in (400, 404, 405), (path, res.status_code)
    assert client.delete(f"/workspaces/{a['id']}/members/x%00y", headers=hs["a_owner"]).status_code == 400
    assert client.get(f"/workspaces/{a['id']}/activity?x=%00", headers=hs["a_owner"]).status_code == 400


def test_nul_or_oversized_text_in_a_json_body_never_causes_a_5xx(app, world):
    hs, a, b = world
    client = TestClient(app, raise_server_exceptions=False)
    bad = []
    for route in api_routes(app, contains="{workspace_id}"):
        for method in route.methods:
            if method not in ("POST", "PUT", "PATCH"):
                continue
            path = route.path.replace("{workspace_id}", a["id"])
            for p in route.param_convertors:
                path = path.replace("{" + p + "}", str(uuid.uuid4()))
            for body in ({k: "a\u0000b" for k in NUL_KEYS}, {k: ["a\u0000b"] for k in NUL_KEYS}, {k: "z" * 20000 for k in NUL_KEYS}):
                res = client.request(method, path, headers=hs["a_owner"], json=body)
                if res.status_code >= 500:
                    bad.append((method, route.path, res.status_code))
    for path, body in (("/auth/register", {"email": "a\u0000b@x.com", "password": "Correct-Horse-9!", "full_name": "A\u0000B"}),
                       ("/auth/login", {"email": "a\u0000b@x.com", "password": "x\u0000y"})):
        res = client.post(path, json=body)
        if res.status_code >= 500:
            bad.append(("POST", path, res.status_code))
    assert bad == [], bad[:12]
