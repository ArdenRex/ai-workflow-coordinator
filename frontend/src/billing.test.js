import { BILLING_ERRORS, dateText, planState, safePaymentUrl } from "./billing";
import { errorText } from "./api";

test("B4: only an https polar.sh link may take the browser away", () => {
  expect(safePaymentUrl("https://polar.sh/checkout/abc")).toBe("https://polar.sh/checkout/abc");
  expect(safePaymentUrl("https://sandbox.polar.sh/checkout/abc")).toBeTruthy();
  for (const bad of ["http://polar.sh/x", "https://polar.sh.evil.example/x", "https://evilpolar.sh/x", "javascript:alert(1)", "//polar.sh/x", "", null, undefined, "not a url"]) expect(safePaymentUrl(bad)).toBeNull();
});

test("B4: plan wording follows the server and never guesses", () => {
  const base = { enabled: true, status: "active", current_period_end: "2026-12-19T10:00:00Z", cancel_at_period_end: false, payment_problem: false };
  expect(planState({ ...base, plan: "paid" })).toMatchObject({ label: "Paid plan", paid: true });
  expect(planState({ ...base, plan: "paid" }).detail).toBe("Renews on December 19, 2026.");
  expect(planState({ ...base, plan: "paid", cancel_at_period_end: true })).toMatchObject({ tone: "warn", label: "Paid plan: ending" });
  expect(planState({ ...base, plan: "paid", status: "past_due", payment_problem: true })).toMatchObject({ tone: "warn", label: "Paid plan: payment problem" });
  expect(planState({ ...base, plan: "free", status: null })).toMatchObject({ label: "Free plan", paid: false });
  expect(planState({ ...base, enabled: false, plan: "free" })).toMatchObject({ label: "Billing is off" });
  expect(planState({ ...base, plan: "platinum" })).toBeNull();
  expect(planState(null)).toBeNull();
  expect(dateText("garbage")).toBe("");
});

test("B4: the billing error codes read as plain sentences", () => {
  expect(errorText(409, { detail: { code: "already_subscribed", message: "x" } })).toBe(BILLING_ERRORS.already_subscribed);
  expect(errorText(502, { detail: { code: "billing_provider_error", message: "x" } })).toBe(BILLING_ERRORS.billing_provider_error);
});
