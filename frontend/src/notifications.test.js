import { buildNotifications, loadRead, saveRead, unreadOf, waitingCount } from "./notifications";

const NOW = Date.parse("2026-11-17T12:00:00Z");
const ap = (o) => ({ id: "a1", tool_id: "email", status: "PENDING", can_decide: false, requested_by: "u2", created_at: "2026-11-17T10:00:00", ...o });

beforeEach(() => window.localStorage.clear());

test("waiting approvals the person may decide become one counted notification", () => {
  const n = buildNotifications({ approvals: [ap({ id: "a1", can_decide: true }), ap({ id: "a2", can_decide: true }), ap({ id: "a3" })], plans: [], meId: "u1", now: NOW });
  expect(n).toHaveLength(1);
  expect(n[0].text).toBe("2 approvals are waiting for your decision.");
  expect(waitingCount(n)).toBe(2);
  expect(n[0].id).toContain("a1,a2");
});
test("a new waiting approval changes the id so it is unread again", () => {
  const a = buildNotifications({ approvals: [ap({ id: "a1", can_decide: true })], plans: [], meId: "u1", now: NOW })[0].id;
  const b = buildNotifications({ approvals: [ap({ id: "a1", can_decide: true }), ap({ id: "a2", can_decide: true })], plans: [], meId: "u1", now: NOW })[0].id;
  expect(a).not.toBe(b);
});
test("decisions on my own requests are announced; other people's are not", () => {
  const n = buildNotifications({ approvals: [
    ap({ id: "m1", requested_by: "u1", status: "APPROVED", decided_at: "2026-11-17T11:00:00" }),
    ap({ id: "m2", requested_by: "u1", status: "REJECTED", decided_at: "2026-11-17T11:30:00" }),
    ap({ id: "o1", requested_by: "u2", status: "APPROVED", decided_at: "2026-11-17T11:00:00" })], plans: [], meId: "u1", now: NOW });
  expect(n.map((x) => x.id)).toEqual(["decided:m2:rejected", "decided:m1:approved"]);
  expect(n[1].text).toContain("was approved");
  expect(n[1].page).toBe("goals");
  expect(n[0].tone).toBe("bad");
});
test("old decisions and old failures are left out", () => {
  const n = buildNotifications({ approvals: [ap({ id: "m1", requested_by: "u1", status: "APPROVED", decided_at: "2026-11-01T11:00:00" })],
    plans: [{ id: "p1", status: "failed", requested_by: "u1", finished_at: "2026-11-01T00:00:00", created_at: "2026-11-01T00:00:00" }], meId: "u1", now: NOW });
  expect(n).toEqual([]);
});
test("a failed plan uses its ready-made title or a neutral label, and never leaks other people's plans", () => {
  const n = buildNotifications({ approvals: [], meId: "u1", now: NOW, plans: [
    { id: "p1", status: "failed", requested_by: "u1", title: "What changed this week?", finished_at: "2026-11-17T09:00:00" },
    { id: "p2", status: "failed", requested_by: "u1", finished_at: "2026-11-17T08:00:00" },
    { id: "p3", status: "failed", requested_by: "u9", finished_at: "2026-11-17T08:00:00" },
    { id: "p4", status: "succeeded", requested_by: "u1", finished_at: "2026-11-17T08:00:00" }] });
  expect(n.map((x) => x.id)).toEqual(["plan:p1:failed", "plan:p2:failed"]);
  expect(n[0].text).toContain("What changed this week?");
  expect(n[1].text).toContain("Your own goal");
});
test("missing or malformed input gives an empty list", () => {
  expect(buildNotifications({ approvals: null, plans: undefined, meId: "u1", now: NOW })).toEqual([]);
  expect(waitingCount([])).toBe(0);
});
test("read state is remembered per person and workspace, capped, and tolerates bad storage", () => {
  saveRead("u1", "w1", ["x", "y"]);
  expect(loadRead("u1", "w1")).toEqual(["x", "y"]);
  expect(loadRead("u2", "w1")).toEqual([]);
  expect(loadRead("u1", "w2")).toEqual([]);
  saveRead("u1", "w1", Array.from({ length: 300 }, (_, i) => `i${i}`));
  expect(loadRead("u1", "w1")).toHaveLength(200);
  window.localStorage.setItem("aceden_ai_os_notif_read:u1:w1", "not json");
  expect(loadRead("u1", "w1")).toEqual([]);
  expect(unreadOf([{ id: "a" }, { id: "b" }], ["a"])).toEqual([{ id: "b" }]);
});
