"""C8: weekday and time-of-day schedules. Pure calendar maths (including daylight saving), arming through the API, firing without backfill or double fires,
role limits, isolation, and the audit trail."""
from datetime import datetime, timedelta, timezone

import pytest

from app.workflows import calendars as cal

UTC = timezone.utc
KARACHI, NY = "Asia/Karachi", "America/New_York"
MON_WED = cal.weekday_mask([0, 2])
WEEKDAYS = cal.weekday_mask([0, 1, 2, 3, 4])


def at(y, m, d, h=0, mi=0):
    return datetime(y, m, d, h, mi, tzinfo=UTC)


# ---------------------------------------------------------------- pure maths
def test_next_fire_picks_the_next_chosen_weekday_in_local_time():
    # 2026-03-09 is a Monday. 09:00 Karachi (UTC+5) = 04:00 UTC.
    assert cal.next_fire(at(2026, 3, 9, 3, 59), MON_WED, 9 * 60, KARACHI) == at(2026, 3, 9, 4, 0)
    assert cal.next_fire(at(2026, 3, 9, 4, 0), MON_WED, 9 * 60, KARACHI) == at(2026, 3, 11, 4, 0)      # strictly after: the same instant is not "next"
    assert cal.next_fire(at(2026, 3, 11, 4, 1), MON_WED, 9 * 60, KARACHI) == at(2026, 3, 16, 4, 0)     # wraps to next Monday


def test_the_weekday_is_the_local_one_not_the_utc_one():
    # Monday 01:00 Karachi is still Sunday 20:00 UTC.
    assert cal.next_fire(at(2026, 3, 8, 12), cal.weekday_mask([0]), 60, KARACHI) == at(2026, 3, 8, 20, 0)


def test_today_is_the_schedules_own_local_day_even_when_utc_is_already_tomorrow():
    # 2026-03-09 02:00 UTC is still Sunday 22:00 in New York, so Sunday 23:00 local (03:00 UTC, after the clocks moved) is still ahead.
    assert cal.next_fire(at(2026, 3, 9, 2, 0), cal.weekday_mask([6]), 23 * 60, NY) == at(2026, 3, 9, 3, 0)
    # and far ahead of UTC: 2026-03-08 20:00 UTC is already Monday 10:00 in Kiritimati (UTC+14); Monday 09:00 local has passed, so the next is Tuesday.
    assert cal.next_fire(at(2026, 3, 8, 20, 0), cal.weekday_mask([0, 1]), 9 * 60, "Pacific/Kiritimati") == at(2026, 3, 9, 19, 0)


def test_daylight_saving_gap_fires_once_just_after_the_gap_and_the_overlap_fires_once():
    sun = cal.weekday_mask([6])
    # US spring forward: 2026-03-08, 02:00 -> 03:00 in New York. 02:30 does not exist; it resolves to 03:30 local = 07:30 UTC.
    assert cal.next_fire(at(2026, 3, 7, 12), sun, 2 * 60 + 30, NY) == at(2026, 3, 8, 7, 30)
    assert cal.next_fire(at(2026, 3, 8, 7, 30), sun, 2 * 60 + 30, NY) == at(2026, 3, 15, 6, 30)        # the week after is a normal 02:30 EDT
    # fall back: 2026-11-01, 01:30 happens twice; the first (EDT, 05:30 UTC) is used and not repeated.
    assert cal.next_fire(at(2026, 10, 31, 12), sun, 60 + 30, NY) == at(2026, 11, 1, 5, 30)
    assert cal.next_fire(at(2026, 11, 1, 5, 30), sun, 60 + 30, NY) == at(2026, 11, 8, 6, 30)


def test_missed_slots_are_counted_not_backfilled():
    assert cal.missed_between(at(2026, 3, 9, 4), at(2026, 3, 9, 5), WEEKDAYS, 9 * 60, KARACHI) == 0
    assert cal.missed_between(at(2026, 3, 9, 4), at(2026, 3, 12, 5), WEEKDAYS, 9 * 60, KARACHI) == 3   # Tue, Wed, Thu


def test_validation_is_strict_and_the_wording_is_plain():
    for bad in ([], [7], [-1], [1, 1], [True], ["1"], list(range(8))):
        with pytest.raises(cal.CalendarError):
            cal.weekday_mask(bad)
    for bad in ("9:00", "09:60", "24:00", "09-00", "", None, "0900", "09:0"):
        with pytest.raises(cal.CalendarError):
            cal.parse_time(bad)
    for bad in ("Mars/Base", "../../etc/passwd", "", None, "asia/karachi"):
        with pytest.raises(cal.CalendarError):
            cal.zone(bad)
    assert cal.parse_time("00:00") == 0 and cal.parse_time("23:59") == 1439 and cal.format_time(540) == "09:00"
    assert cal.describe(WEEKDAYS, 540, KARACHI) == "Every weekday at 09:00 (Asia/Karachi)"
    assert cal.describe(MON_WED, 540, "UTC") == "Every Mon, Wed at 09:00 (UTC)"
    assert cal.describe(127, 0, "UTC") == "Every day at 00:00 (UTC)"


# ---------------------------------------------------------------- service: arming and firing (reuses the 9.5 scheduler rig)
from sqlalchemy import select

from app.models import SystemEvent
from app.models.workflows import WorkflowScheduleRecord
from app.workflows.errors import InvalidWorkflowRequestError
from app.workflows.scheduler import CalendarSpec
from tests.test_agent_context import CALLS  # noqa: F401
from tests.test_agent_runs import Clock, agents, clock, member, svc, tools, users  # noqa: F401
from tests.test_workflow_engine import PING, flaky, world  # noqa: F401
from tests.test_workflow_scheduler import CANARY, HOUR, env, mkdef, n, sevents  # noqa: F401

pytestmark = pytest.mark.usefixtures("seed_workspaces")
SPEC = CalendarSpec((0, 2), 9 * 60, KARACHI)            # Mon and Wed at 09:00 Karachi; the test clock starts 2026-01-01 (a Thursday)


def now_of(e):
    return e.w.clock.now.astimezone(UTC)


def test_arming_a_calendar_schedule_stores_it_and_its_first_fire_is_the_next_slot(env, db_session):
    e = env(); e.define()
    s = e.sched.arm(__import__("tests.test_workflow_scheduler", fromlist=["admin"]).admin(), "nightly", HOUR, SPEC)
    assert (s.weekdays, s.time_of_day, s.timezone) == (cal.weekday_mask([0, 2]), 540, KARACHI)
    assert s.next_fire_at.replace(tzinfo=UTC) == at(2026, 1, 5, 4, 0)                    # Monday 09:00 Karachi
    ev = sevents(db_session, "workflow.schedule_armed")[0].payload
    assert ev["weekdays"] == [0, 2] and ev["time"] == "09:00" and ev["timezone"] == KARACHI and CANARY not in str(ev)


def test_one_run_fires_at_the_slot_then_the_next_slot_is_the_next_chosen_day_with_no_backfill(env, db_session):
    from tests.test_workflow_scheduler import admin
    e = env(); e.define()
    s = e.sched.arm(admin(), "nightly", HOUR, SPEC)
    e.w.clock.now = at(2026, 1, 5, 3, 59); assert e.scheduler.tick(drive=False).fired == 0
    e.w.clock.now = at(2026, 1, 5, 4, 0); assert e.scheduler.tick(drive=False).fired == 1
    s = e.row(s)
    assert s.fired_count == 1 and s.next_fire_at.replace(tzinfo=UTC) == at(2026, 1, 7, 4, 0)        # Wednesday
    assert e.scheduler.tick(drive=False).fired == 0                                                  # same moment: nothing more
    from sqlalchemy import update
    from app.models.enums import WorkflowRunStatus as R
    from app.models.workflows import WorkflowRunRecord
    db_session.execute(update(WorkflowRunRecord).values(status=R.SUCCEEDED)); db_session.commit()     # the first run finished, so the next slot may start
    e.w.clock.now = at(2026, 1, 20, 12, 0)                                                          # a long outage: one run, not one per missed day
    assert e.scheduler.tick(drive=False).fired == 1 and len(e.runs()) == 2
    s = e.row(s)
    assert s.next_fire_at.replace(tzinfo=UTC) == at(2026, 1, 21, 4, 0)
    missed = sevents(db_session, "workflow.schedule_fired")[-1].payload["missed_slots"]
    assert missed == cal.missed_between(at(2026, 1, 7, 4), at(2026, 1, 20, 12), SPEC.mask, 540, KARACHI) and missed >= 3


def test_arming_again_changes_the_one_schedule_instead_of_adding_another(env, db_session):
    from tests.test_workflow_scheduler import admin
    e = env(); e.define()
    s = e.sched.arm(admin(), "nightly", HOUR, SPEC)
    assert e.sched.arm(admin(), "nightly", HOUR, SPEC).id == s.id and len(sevents(db_session, "workflow.schedule_armed")) == 1   # same again: no change
    other = e.sched.arm(admin(), "nightly", HOUR, CalendarSpec((4,), 17 * 60, "UTC"))
    assert other.id == s.id and n(db_session, WorkflowScheduleRecord) == 1
    other = e.row(other)
    assert (other.weekdays, other.time_of_day, other.timezone) == (16, 1020, "UTC") and other.next_fire_at.replace(tzinfo=UTC) == at(2026, 1, 2, 17, 0)
    plain = e.sched.arm(admin(), "nightly", HOUR)                                                      # back to a plain interval
    plain = e.row(plain)
    assert plain.id == s.id and (plain.weekdays, plain.time_of_day, plain.timezone) == (None, None, None)
    assert plain.next_fire_at.replace(tzinfo=UTC) == now_of(e) + timedelta(hours=1)


def test_a_bad_calendar_is_refused_and_nothing_is_stored(env, db_session):
    from tests.test_workflow_scheduler import admin
    e = env(); e.define()
    for bad in (CalendarSpec((), 540, KARACHI), CalendarSpec((7,), 540, KARACHI), CalendarSpec((1, 1), 540, KARACHI), CalendarSpec((1,), 540, "Mars/Base")):
        with pytest.raises(InvalidWorkflowRequestError):
            e.sched.arm(admin(), "nightly", HOUR, bad)
    assert n(db_session, WorkflowScheduleRecord) == 0


def test_a_disabled_calendar_schedule_turns_back_on_with_a_fresh_next_slot(env, db_session):
    from tests.test_workflow_scheduler import admin
    e = env(); e.define()
    s = e.sched.arm(admin(), "nightly", HOUR, SPEC)
    e.sched.disarm(admin(), "nightly", HOUR)
    e.w.clock.now = at(2026, 1, 8, 12)
    back = e.row(e.sched.arm(admin(), "nightly", HOUR, SPEC))
    assert back.enabled and back.id == s.id and back.next_fire_at.replace(tzinfo=UTC) == at(2026, 1, 12, 4, 0)


# ---------------------------------------------------------------- HTTP
from tests.test_workflow_api import HOUR as H, base, define, rig, wf  # noqa: F401,E402


def arm(client, h, ws, **cal_fields):
    return client.post(f"{base(ws)}/workflow-schedules", json={"workflow_key": "nightly", "interval_seconds": H, **cal_fields}, headers=h)


def test_http_arms_lists_and_describes_a_calendar_schedule(rig):
    client, hs, ws, other, _ = rig
    assert define(client, hs["admin"], ws, wf(triggers=[{"type": "manual"}, {"type": "schedule", "interval_seconds": H}])).status_code in (200, 201)
    r = arm(client, hs["admin"], ws, weekdays=[2, 0], time="09:00", timezone=KARACHI)
    assert r.status_code == 200, r.text
    j = r.json()
    assert j["weekdays"] == [0, 2] and j["time"] == "09:00" and j["timezone"] == KARACHI and j["enabled"] is True
    listed = client.get(f"{base(ws)}/workflow-schedules", headers=hs["admin"]).json()
    assert len(listed) == 1 and listed[0]["time"] == "09:00"
    plain = arm(client, hs["admin"], ws).json()
    assert plain["id"] == j["id"] and plain["weekdays"] is None and plain["time"] is None and plain["timezone"] is None


def test_http_refuses_bad_or_partial_calendars_with_plain_text(rig):
    client, hs, ws, *_ = rig
    define(client, hs["admin"], ws, wf(triggers=[{"type": "manual"}, {"type": "schedule", "interval_seconds": H}]))
    for body in ({"weekdays": [0], "time": "09:00"}, {"time": "09:00", "timezone": "UTC"}, {"weekdays": [0]}):
        assert arm(client, hs["admin"], ws, **body).status_code == 422                     # all three or none
    for body, text in (({"weekdays": [7], "time": "09:00", "timezone": "UTC"}, "weekdays"),
                       ({"weekdays": [0], "time": "9:00", "timezone": "UTC"}, "HH:MM"),
                       ({"weekdays": [0], "time": "09:00", "timezone": "Mars/Base"}, "timezone"),
                       ({"weekdays": [], "time": "09:00", "timezone": "UTC"}, "weekdays")):
        r = arm(client, hs["admin"], ws, **body)
        assert r.status_code == 422 and text in str(r.json()), (body, r.text)
    assert arm(client, hs["admin"], ws, weekdays=[0], time="09:00", timezone="UTC", surprise=1).status_code == 422


def test_http_only_admins_arm_and_other_workspaces_never_see_it(rig):
    client, hs, ws, other, _ = rig
    define(client, hs["admin"], ws, wf(triggers=[{"type": "manual"}, {"type": "schedule", "interval_seconds": H}]))
    for who in ("member", "viewer"):
        assert arm(client, hs[who], ws, weekdays=[0], time="09:00", timezone="UTC").status_code == 403
    assert arm(client, hs["outsider"], ws, weekdays=[0], time="09:00", timezone="UTC").status_code == 404
    assert arm(client, hs["admin"], ws, weekdays=[0], time="09:00", timezone="UTC").status_code == 200
    assert client.get(f"{base(other)}/workflow-schedules", headers=hs["outsider"]).json() == []
