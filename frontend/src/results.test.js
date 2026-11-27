import { genericLines, hasAnyOutput, noOutputText, reportOf, stepHeading } from "./results";

const sources = [{ source: "email", status: "ok" }, { source: "crm", status: "unavailable" }, { source: "calendar", status: "not_permitted" }];

test("A3: the attention report lists items with severity and says what could not be read", () => {
  const r = reportOf("attention", { generated_at: "2026-01-01T00:00:00Z", partial: true, counts: {}, sources,
    items: [{ source: "calendar", kind: "calendar_conflict", severity: "high", title: "Two meetings overlap", reason: "Both start at 10:00", when: "2026-01-02T10:00:00Z", external_text: true },
            { source: "email", kind: "unread_email", severity: "low", title: "Invoice", reason: "Unread for 3 days", external_text: false }] });
  expect(r.summary).toBe("2 items need your attention.");
  expect(r.items[0]).toMatchObject({ tag: "High", tone: "bad", title: "Two meetings overlap", external: true });
  expect(r.items[0].lines[0]).toBe("Both start at 10:00"); expect(r.items[0].lines[1]).toContain("Calendar");
  expect(r.items[1]).toMatchObject({ tag: "Low", external: false });
  expect(r.notes).toEqual(["CRM: not connected.", "Calendar: your role cannot see this."]);
});
test("A3: an empty attention report says so plainly, and a partial one without details still warns", () => {
  expect(reportOf("attention", { items: [], sources: [{ source: "email", status: "ok" }], partial: false }).summary).toBe("Nothing needs your attention right now.");
  expect(reportOf("attention", { items: [], sources: [], partial: true }).notes[0]).toMatch(/incomplete/);
});
test("A3: changes, qualified leads and meetings each get a readable layout", () => {
  const ch = reportOf("changes", { window_start: "2026-01-01T00:00:00Z", window_end: "2026-01-08T00:00:00Z", sources: [], partial: false,
    items: [{ source: "crm", kind: "lead_created", title: "New lead", reason: "Added this week", when: "2026-01-03T00:00:00Z" }] });
  expect(ch.summary).toMatch(/^1 change from /); expect(ch.items[0]).toMatchObject({ tag: "CRM", title: "New lead" });
  const op = reportOf("opportunities", { status: "ok", qualified_total: 5, truncated: true, items: [{ rank: 1, tier: "sales_qualified", name: "Sam", company: "Acme", fresh: true, reason: "Asked for a quote", external_text: true }] });
  expect(op.summary).toBe("5 qualified leads."); expect(op.notes).toEqual(["Only the top results are shown."]);
  expect(op.items[0]).toMatchObject({ tag: "Sales qualified", title: "1. Sam · Acme", external: true }); expect(op.items[0].lines).toContain("Recent activity");
  const mt = reportOf("meetings", { day: "2026-01-02", sources: [], partial: false, meetings: [
    { title: "Kickoff", start: "2026-01-02T09:00:00Z", end: "2026-01-02T10:00:00Z", all_day: false, location: "Room 2", attendee_count: 1, conflicts_with: ["x"], related_leads: [{ name: "Sam", company: "Acme", reason: "Attendee" }] },
    { title: "Holiday", start: "2026-01-02", end: "2026-01-03", all_day: true, conflicts_with: [], related_leads: [] }] });
  expect(mt.items[0].lines).toEqual(["Where: Room 2", "1 attendee", "Overlaps with another meeting (1).", "Related lead: Sam · Acme — Attendee"]);
  expect(mt.items[0].tone).toBe("warn"); expect(mt.items[1].tag).toBe("All day");
});
test("A3: unknown report kinds and bad output are not laid out", () => {
  expect(reportOf(null, { a: 1 })).toBeNull(); expect(reportOf("attention", null)).toBeNull(); expect(reportOf("attention", "text")).toBeNull();
  expect(reportOf("attention", {}).summary).toBe("Nothing needs your attention right now.");        // missing arrays never crash
});
test("A3: other outputs are shown as labelled fields, shortened when long", () => {
  const lines = genericLines({ to_address: "a@b.co", nested: { a: 1 }, long: "x".repeat(500) });
  expect(lines.map((l) => l.label)).toEqual(["To address", "Nested", "Long"]);
  expect(lines[1].value).toBe('{"a":1}'); expect(lines[2].value.length).toBe(401);
  expect(genericLines(null)).toEqual([]);
});
test("A3: a step without output explains why in words", () => {
  expect(noOutputText({ status: "succeeded", outcome: "no_action" })).toMatch(/nothing to do/);
  expect(noOutputText({ status: "succeeded", outcome: "executed" })).toMatch(/Done/);
  expect(noOutputText({ status: "succeeded", truncated: true })).toMatch(/too large/);
  expect(noOutputText({ status: "failed" })).toMatch(/did not finish/);
  expect(noOutputText({ status: "skipped" })).toMatch(/skipped/);
  expect(noOutputText({ status: "waiting_approval" })).toMatch(/not finished/);
  expect(stepHeading({ tool_id: "insight.attention.read", step: "a" })).toBe("Review what needs your attention");
  expect(stepHeading({ tool_id: null, step: "b" })).toBe("Step b");
  expect(hasAnyOutput([{ output: null }, { output: { a: 1 } }])).toBe(true); expect(hasAnyOutput([{ output: null }])).toBe(false);
});
