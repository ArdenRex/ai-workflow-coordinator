import { errorText } from "./api";
import { schedulerStatus, definitionFor, FREQUENCIES, intervalText, isActiveRun, offReason, scheduleState, taskName, tickSummary, workflowKey } from "./recurring";

const TPL = { key: "changes", title: "What changed this week?", description: "A summary.", goal: "Summarise what changed this week across my connected systems." };
const WEEK = FREQUENCIES.find((f) => f.key === "weekly");

test("the definition is a one-step workflow with a manual and a schedule trigger, and a valid key", () => {
  const d = definitionFor(TPL, WEEK);
  expect(d.id).toBe("recurring_changes_weekly");
  expect(d.id).toMatch(/^[a-z][a-z0-9_]{0,39}$/);
  expect(d.steps).toEqual([{ id: "run", agent_id: "insight_agent", instruction: TPL.goal }]);
  expect(d.triggers).toEqual([{ type: "manual" }, { type: "schedule", interval_seconds: 604800 }]);
  expect(d.name).toBe("What changed this week? (every week)");
  expect(definitionFor(TPL, WEEK)).toEqual(d);                      // same input, same definition: re-sending is a no-op on the server
});
test("every frequency fits the server's 60 s to 30 day range and the longest key stays under 40 characters", () => {
  for (const f of FREQUENCIES) { expect(f.seconds).toBeGreaterThanOrEqual(60); expect(f.seconds).toBeLessThanOrEqual(30 * 86400); expect(workflowKey("meetings", f.key).length).toBeLessThanOrEqual(40); }
});
test("intervals read in plain words", () => {
  expect(intervalText(86400)).toBe("Every day");
  expect(intervalText(259200)).toBe("Every 3 days");
  expect(intervalText(600)).toBe("Every 10 minutes");
});
test("schedule state: on, due, or off with the reason", () => {
  const now = Date.parse("2026-11-18T12:00:00Z");
  expect(scheduleState({ enabled: true, next_fire_at: "2026-11-19T00:00:00" }, now)).toMatchObject({ tone: "ok", label: "On" });
  expect(scheduleState({ enabled: true, next_fire_at: "2026-11-18T11:00:00" }, now)).toMatchObject({ tone: "warn", label: "Due" });
  expect(scheduleState({ enabled: false, next_fire_at: "2026-11-19T00:00:00", disabled_reason: "owner_unavailable" }, now).detail).toContain("no longer has admin rights");
  expect(scheduleState({ enabled: false, next_fire_at: "2026-11-19T00:00:00", disabled_reason: null }, now).detail).toBe("You switched it off.");
  expect(offReason("something_new")).toBe("It was switched off.");
});
test("names, active runs and tick summaries", () => {
  expect(taskName("recurring_changes_weekly", [{ key: "recurring_changes_weekly", name: "What changed?" }])).toBe("What changed?");
  expect(taskName("my_custom_flow", [])).toBe("my custom flow");
  expect(isActiveRun({ status: "running" })).toBe(true);
  expect(isActiveRun({ status: "succeeded" })).toBe(false);
  expect(tickSummary({ fired: 1, driven: 2, skipped: 0, disabled: 0, errors: {} })).toBe("Checked. 1 started, 2 worked on.");
  expect(tickSummary({ fired: 0, driven: 0, skipped: 0, disabled: 0, errors: {} })).toBe("Checked. Nothing was due.");
  expect(tickSummary({ fired: 0, driven: 0, skipped: 1, disabled: 0, errors: { x: 2 } })).toContain("2 had a problem");
});
test("fixed workflow errors become plain sentences", () => {
  expect(errorText(422, { detail: "The workflow is not valid (invalid_trigger)" })).not.toContain("invalid_trigger");
  expect(errorText(409, { detail: "A workflow limit has been reached" })).toContain("limit for recurring tasks");
  expect(errorText(409, { detail: "The workflow is not in a state that allows this" })).toContain("Refresh");
});

test("A7b: scheduler status wording, and no guessing from unexpected answers", () => {
  const now = Date.parse("2026-11-18T10:00:00Z");
  expect(schedulerStatus({ state: "running", last_beat_at: "2026-11-18T09:59:30" }, now)).toMatchObject({ tone: "ok", label: "Scheduler running" });
  expect(schedulerStatus({ state: "running", last_beat_at: "2026-11-18T09:59:30" }, now).detail).toContain("30 s ago");
  const stale = schedulerStatus({ state: "stale", last_beat_at: "2026-11-18T07:00:00Z" }, now);
  expect(stale).toMatchObject({ tone: "bad", label: "Scheduler not running" }); expect(stale.detail).toContain("3 h ago");
  expect(schedulerStatus({ state: "never", last_beat_at: null }, now)).toMatchObject({ tone: "warn", label: "Scheduler not set up" });
  for (const bad of [null, undefined, {}, { state: 5 }, { state: "weird" }]) expect(schedulerStatus(bad, now)).toBeNull();
});

import { CALENDAR_FREQ, DAYS, calendarBody, calendarError, calendarText, scheduleText } from "./recurring";

test("C8: the calendar option reuses a daily anchor trigger and a valid key", () => {
  const d = definitionFor(TPL, CALENDAR_FREQ);
  expect(d.id).toBe("recurring_changes_calendar"); expect(d.id).toMatch(/^[a-z][a-z0-9_]{0,39}$/);
  expect(d.triggers).toEqual([{ type: "manual" }, { type: "schedule", interval_seconds: 86400 }]);
});

test("C8: the body is sorted and de-duplicated, and the checks need a day and a valid 24-hour time", () => {
  expect(calendarBody([2, 0, 2], "09:00", "Asia/Karachi")).toEqual({ weekdays: [0, 2], time: "09:00", timezone: "Asia/Karachi" });
  expect(calendarError([], "09:00")).toBe("Choose at least one day.");
  for (const t of ["", "9:00", "24:00", "09:60", "0900", null]) expect(calendarError([0], t)).toBe("Enter a time.");
  expect(calendarError([0], "00:00")).toBe(""); expect(calendarError([6], "23:59")).toBe("");
  expect(DAYS.map((d) => d.n)).toEqual([0, 1, 2, 3, 4, 5, 6]);
});

test("C8: a calendar schedule reads in plain words, the same as the server's wording", () => {
  const s = (weekdays) => ({ weekdays, time: "09:00", timezone: "Asia/Karachi", interval_seconds: 86400 });
  expect(calendarText(s([2, 0]))).toBe("Every Mon, Wed at 09:00 (Asia/Karachi)");
  expect(calendarText(s([0, 1, 2, 3, 4]))).toBe("Every weekday at 09:00 (Asia/Karachi)");
  expect(calendarText(s([0, 1, 2, 3, 4, 5, 6]))).toBe("Every day at 09:00 (Asia/Karachi)");
  expect(scheduleText(s([6]))).toBe("Every Sun at 09:00 (Asia/Karachi)");
  expect(scheduleText({ weekdays: null, interval_seconds: 604800 })).toBe("Every week");
});

import { stepOutcome as _so, runDetails as _rd } from "./recurring";
describe("C9: what a run did", () => {
  test("each fixed outcome reads as a plain sentence", () => {
    expect(_so({ status: "succeeded", result: { outcome: "no_action", reason: "SECRET FREE TEXT" } })).toBe("The AI looked and found nothing to do.");
    expect(_so({ status: "succeeded", result: { outcome: "executed", tool_id: "crm.lead.create" } })).toBe("The AI carried out an action (crm.lead.create).");
    expect(_so({ status: "succeeded", result: { outcome: "needs_information", missing_count: 2 } })).toBe("The AI needs 2 more details from you.");
    expect(_so({ status: "succeeded", result: { outcome: "needs_information", missing_count: 1 } })).toBe("The AI needs 1 more detail from you.");
    expect(_so({ status: "succeeded", result: {} })).toBe("Finished.");
  });
  test("the AI's free-text reason is never shown", () => {
    for (const o of ["no_action", "needs_information", "executed"]) expect(_so({ status: "succeeded", result: { outcome: o, reason: "LEAK" } })).not.toContain("LEAK");
  });
  test("non-success states and failure codes", () => {
    expect(_so({ status: "waiting_approval" })).toContain("Approvals");
    expect(_so({ status: "failed", error_code: "llm_timeout" })).toContain("did not answer");
    expect(_so({ status: "failed", error_code: "weird_new_code" })).toContain("did not finish");
    expect(_so({ status: "skipped" })).toContain("Skipped");
    expect(_so({ status: "cancelled" })).toContain("stopped");
    expect(_so(null)).toBe("");
  });
  test("runDetails tolerates missing steps", () => { expect(_rd({})).toEqual([]); expect(_rd(null)).toEqual([]); expect(_rd({ steps: [{ status: "running" }] })).toEqual(["Still working."]); });
});
