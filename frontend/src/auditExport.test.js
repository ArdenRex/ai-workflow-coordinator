import { auditFilename, buildAuditCsv, csvCell, CSV_COLUMNS } from "./auditExport";

test("A8: cells with commas, quotes or line breaks are quoted and quotes doubled", () => {
  expect(csvCell("plain")).toBe("plain");
  expect(csvCell('a,"b"')).toBe('"a,""b"""');
  expect(csvCell("two\nlines")).toBe('"two\nlines"');
  expect(csvCell(null)).toBe(""); expect(csvCell(undefined)).toBe(""); expect(csvCell(0)).toBe("0");
});

test("A8: text a spreadsheet could run as a formula is neutralised", () => {
  for (const bad of ["=1+1", "+cmd", "-2+3", "@SUM(A1)", "\tx", "\rx"]) expect(csvCell(bad).replace(/^"/, "").startsWith("'")).toBe(true);
  expect(csvCell("=HYPERLINK(\"http://x\",\"y\")")).toBe('"\'=HYPERLINK(""http://x"",""y"")"');
});

const members = [{ user_id: "u1", email: "ann@b.co", full_name: "Ann Lee" }];
const events = [
  { id: "e1", event_type: "approval.approved", actor: "u1", execution_id: "x1", created_at: "2026-11-10T08:30:00", details: { tool_id: "notes.task.update", risk: "medium", reason: "ok, fine" } },
  { id: "e2", event_type: "execution.denied", actor: "gone", execution_id: null, created_at: "2026-11-10T08:00:00Z", details: { agent: "=evil" } },
];

test("A8: the CSV has a header, one line per event, UTC times, names and no extra data", () => {
  const csv = buildAuditCsv(events, members);
  expect(csv.startsWith("\uFEFF")).toBe(true);
  const lines = csv.slice(1).split("\r\n");
  expect(lines[0]).toBe(CSV_COLUMNS.join(","));
  expect(lines).toHaveLength(4);                                   // header, 2 events, trailing empty
  expect(lines[1]).toBe('2026-11-10T08:30:00.000Z,Approval granted,approval.approved,Ann Lee,u1,notes.task.update,medium,,"ok, fine",x1,e1');
  expect(lines[2]).toContain("A former team member"); expect(lines[2]).toContain("'=evil");
});

test("A8: a missing team list says 'A team member' instead of guessing, and an empty list gives only the header", () => {
  expect(buildAuditCsv([events[0]], null)).toContain("A team member");
  expect(buildAuditCsv([], members)).toBe(`\uFEFF${CSV_COLUMNS.join(",")}\r\n`);
});

test("A8: the file name carries the company and the date and is safe", () => {
  expect(auditFilename("Acme & Sons / Ltd!", new Date("2026-11-18T10:00:00Z"))).toBe("activity-acme-sons-ltd-2026-11-18.csv");
  expect(auditFilename("", new Date("2026-11-18T10:00:00Z"))).toBe("activity-workspace-2026-11-18.csv");
});

import { auditFilename as fn, rangeBody, rangeError } from "./auditExport";

test("C7: the file name carries the chosen range, ignores anything that is not a date, and falls back to today", () => {
  const now = new Date("2026-11-21T10:00:00Z");
  expect(fn("Acme Co", now, { start: "2026-03-10", end: "2026-03-12" })).toBe("activity-acme-co-2026-03-10_to_2026-03-12.csv");
  expect(fn("Acme Co", now, { start: "2026-03-10" })).toBe("activity-acme-co-2026-03-10_to_now.csv");
  expect(fn("Acme Co", now, { end: "2026-03-12" })).toBe("activity-acme-co-start_to_2026-03-12.csv");
  expect(fn("Acme Co", now, { start: "../../x" })).toBe("activity-acme-co-2026-11-21.csv");
  expect(fn("Acme Co", now)).toBe("activity-acme-co-2026-11-21.csv");
});

test("C7: the range body leaves out empty dates and the checks match the server's", () => {
  expect(rangeBody("", "")).toEqual({}); expect(rangeBody("2026-03-10", "")).toEqual({ start: "2026-03-10" });
  expect(rangeError("", "2026-03-10")).toBe(""); expect(rangeError("2026-03-10", "2026-03-10")).toBe("");
  expect(rangeError("2026-03-12", "2026-03-10")).toMatch(/must not be before/);
  expect(rangeError("2025-01-01", "2026-03-10")).toMatch(/at most one year/);
  expect(rangeError("2026-03-10", "2027-03-11")).toMatch(/at most one year/);          // 366 days apart: refused, same line as the server
  expect(rangeError("2026-03-10", "2027-03-10")).toBe("");                           // 365 days apart: allowed
});
