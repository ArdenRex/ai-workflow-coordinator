import { headlineOf, hintForError, isActive, isFinished, newKey, stepOrder } from "./plans";

test("headline prefers the summary's word (waiting_approval) over the raw status", () => {
  expect(headlineOf({ status: "running", summary: { headline: "waiting_approval" } })).toBe("waiting_approval");
  expect(headlineOf({ status: "pending", summary: null })).toBe("pending");
});
test("active and finished states do not overlap", () => {
  for (const s of ["pending", "running"]) { expect(isActive({ status: s })).toBe(true); expect(isFinished({ status: s })).toBe(false); }
  for (const s of ["succeeded", "failed", "cancelled"]) { expect(isActive({ status: s })).toBe(false); expect(isFinished({ status: s })).toBe(true); }
});
test("keys are unique per call", () => { expect(newKey()).not.toBe(newKey()); });
test("steps sort naturally (s2 before s10)", () => {
  expect(stepOrder([{ key: "s10" }, { key: "s2" }, { key: "s1" }]).map((s) => s.key)).toEqual(["s1", "s2", "s10"]);
});
test("a missing AI gives a plain message that does not ask for technical setup", () => {
  expect(hintForError({ status: 502 })).toMatch(/administrator/);
  expect(hintForError({ status: 502 })).not.toMatch(/model|key|Connections/i);
  expect(hintForError({ status: 500 })).toBe("");
});

import { planTitle } from "./plans";
test("U4: plan history shows a ready-made title or a neutral label for custom goals", () => {
  expect(planTitle({ title: "What changed this week?" })).toBe("What changed this week?");
  expect(planTitle({ title: null })).toBe("Your own goal");
  expect(planTitle(undefined)).toBe("Your own goal");
});

import { approvalVerdict, isWaitingApproval, waitingExecutionIds } from "./plans";
const waitingPlan = (ids) => ({ status: "running", summary: { headline: "waiting_approval", needs_attention: { approvals: ids.map((e, i) => ({ step: `s${i + 1}`, agent: "ops", run_id: `r${i}`, execution_id: e })) } } });
test("A1: only a running plan with a waiting step counts as waiting for approval", () => {
  expect(isWaitingApproval(waitingPlan(["e1"]))).toBe(true);
  expect(isWaitingApproval({ status: "running", summary: { headline: "running", needs_attention: { approvals: [] } } })).toBe(false);
  expect(isWaitingApproval({ status: "succeeded", summary: { headline: "waiting_approval" } })).toBe(false);
  expect(isWaitingApproval(null)).toBe(false);
});
test("A1: the waiting approvals are read from the plan summary, ignoring steps with no known approval", () => {
  expect(waitingExecutionIds(waitingPlan(["e1", "e2"]))).toEqual(["e1", "e2"]);
  expect(waitingExecutionIds({ summary: { needs_attention: { approvals: [{ step: "s1", execution_id: null }] } } })).toEqual([]);
  expect(waitingExecutionIds({})).toEqual([]);
});
test("A1: a plan continues only when every approval it waits for has been decided", () => {
  const plan = waitingPlan(["e1", "e2"]);
  expect(approvalVerdict(plan, [{ execution_id: "e1", status: "APPROVED" }, { execution_id: "e2", status: "REJECTED" }])).toBe("decided");
  expect(approvalVerdict(plan, [{ execution_id: "e1", status: "EXPIRED" }, { execution_id: "e2", status: "EXECUTED" }])).toBe("decided");
  expect(approvalVerdict(plan, [{ execution_id: "e1", status: "APPROVED" }, { execution_id: "e2", status: "PENDING" }])).toBe("waiting");
});
test("A1: an approval that is missing from the list is never guessed at", () => {
  const plan = waitingPlan(["e1", "e2"]);
  expect(approvalVerdict(plan, [{ execution_id: "e1", status: "APPROVED" }])).toBe("unknown");
  expect(approvalVerdict(plan, [])).toBe("unknown");
  expect(approvalVerdict(plan, undefined)).toBe("unknown");
  expect(approvalVerdict(waitingPlan([null]), [{ execution_id: "e1", status: "APPROVED" }])).toBe("unknown");
  expect(approvalVerdict({ summary: null }, [])).toBe("unknown");
});
