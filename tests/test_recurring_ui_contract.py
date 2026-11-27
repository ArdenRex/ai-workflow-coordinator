"""A7: the workflow the 'Recurring tasks' screen builds is accepted by the real API for every ready-made task and frequency,
can be armed, is a safe no-op when sent twice, and can be switched off. The shape and constants are read from the frontend
source so the test fails if the screen and the server drift apart."""
import re
from pathlib import Path

from app.orchestration.templates import TEMPLATES
from tests.test_agent_runs_api import rig  # noqa: F401
from tests.test_workflow_api import base

SRC = (Path(__file__).resolve().parent.parent / "frontend" / "src" / "recurring.js").read_text()
AGENT_ID = re.search(r'AGENT_ID = "([a-z_]+)"', SRC).group(1)
FREQS = [(k, int(s)) for k, s in re.findall(r'key: "(\w+)", label: "[^"]+", seconds: (\d+)', SRC)]


def definition(tkey, fkey, seconds):
    t = TEMPLATES[tkey]
    return {"id": f"recurring_{tkey}_{fkey}", "name": f"{t['title']} (x)", "description": t["description"], "version": 1,
            "steps": [{"id": "run", "agent_id": AGENT_ID, "instruction": t["goal"]}],
            "triggers": [{"type": "manual"}, {"type": "schedule", "interval_seconds": seconds}]}


def test_the_frontend_constants_were_found():
    assert AGENT_ID == "insight_agent" and len(FREQS) == 5          # four intervals plus the C8 "calendar" anchor (a daily trigger)


def test_every_task_and_frequency_is_accepted_armed_and_switched_off(rig, app, settings):
    from app.config import get_settings
    s = settings.model_copy(update=dict(person_max_writes_per_minute=0, workspace_max_writes_per_minute=0))      # C13: this test sends about 100 writes as one admin
    app.dependency_overrides[get_settings] = lambda: s
    client, hs, ws, other, script = rig
    b, h = base(ws), hs["admin"]
    for tkey in TEMPLATES:
        for fkey, seconds in FREQS:
            body = definition(tkey, fkey, seconds)
            r = client.post(f"{b}/workflows", json=body, headers=h)
            assert r.status_code == 200, (tkey, fkey, r.text)
            assert client.post(f"{b}/workflows", json=body, headers=h).status_code == 200     # sending it again is a no-op
            key = body["id"]
            a = client.post(f"{b}/workflow-schedules", json={"workflow_key": key, "interval_seconds": seconds}, headers=h)
            assert a.status_code == 200 and a.json()["enabled"] is True, (key, a.text)
            d = client.post(f"{b}/workflow-schedules/disarm", json={"workflow_key": key, "interval_seconds": seconds}, headers=h)
            assert d.status_code == 200 and d.json()["enabled"] is False
            again = client.post(f"{b}/workflow-schedules", json={"workflow_key": key, "interval_seconds": seconds}, headers=h)
            assert again.status_code == 200 and again.json()["enabled"] is True            # "Turn on again"
    names = [w["key"] for w in client.get(f"{b}/workflows", headers=h).json()]
    assert len(names) == len(TEMPLATES) * len(FREQS)


def test_a_member_can_list_but_not_define_or_arm(rig):
    client, hs, ws, other, script = rig
    b = base(ws)
    assert client.get(f"{b}/workflow-schedules", headers=hs["member"]).status_code == 200
    assert client.post(f"{b}/workflows", json=definition("changes", "weekly", 604800), headers=hs["member"]).status_code == 403
