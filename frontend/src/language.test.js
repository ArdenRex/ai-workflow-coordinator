import { actionPhrase, actionTitle, approvalSentence, fieldLabel, PAGE_HELP } from "./language";
import { errorText } from "./api";

test("tool ids become sentences a business owner understands", () => {
  expect(actionPhrase("email.message.list")).toBe("look through your emails");
  expect(actionPhrase("email.send")).toBe("send an email");
  expect(actionPhrase("calendar.meeting.create")).toBe("create a meeting");
  expect(actionPhrase("sales.opportunity.list")).toBe("look through your sales opportunities");
  expect(actionTitle("insight.attention.read")).toBe("Review what needs your attention");
  expect(approvalSentence("email.send")).toBe("The AI wants to send an email.");
});

test("unknown actions still read sensibly and never crash", () => {
  expect(actionTitle("notes.task.update")).toBe("Notes task update");
  expect(approvalSentence("notes.task.update")).toContain("notes task update");
  expect(actionTitle(null)).toBe("An action");
  expect(fieldLabel("to_address")).toBe("To address");
});

test("every page has a short help line", () => {
  for (const k of ["connections", "goals", "approvals", "monitoring"]) expect(PAGE_HELP[k].length).toBeGreaterThan(20);
});

test("errors say what happened and what to do next, without technical detail", () => {
  expect(errorText(403, { detail: "Missing permission: connection:write" })).toMatch(/admin/);
  expect(errorText(403, { detail: "Missing permission: connection:write" })).not.toMatch(/connection:write/);
  expect(errorText(404, { detail: "Not Found" })).toMatch(/Refresh/);
  expect(errorText(401, { detail: "Not authenticated" })).toMatch(/sign in again/);
  expect(errorText(502, { detail: "The AI is not set up yet. Please contact your workspace administrator" })).toMatch(/not set up/);
  expect(errorText(503, {})).toMatch(/try again/);
  expect(errorText(500, { detail: "Traceback secret" })).not.toMatch(/Traceback|secret/);
  expect(errorText(500, {})).toMatch(/contact support/);
  expect(errorText(413, {})).toMatch(/shorter/);
  expect(errorText(418, {})).toMatch(/try again/);
});
