import { contactLine, DOCS, privacySections, termsSections } from "./legal/content";
import { LEGAL, legalProblems } from "./legal/config";

const L = { company: "Acme Ltd", product: "ACEDEN AI OS", email: "help@acme.test", website: "https://acme.test", law: "Pakistan", updated: "1 January 2027", billing: false };
const flat = (sections) => sections.map((s) => [s.title, ...s.body.map((b) => (typeof b === "string" ? b : b.list.join(" ")))].join(" ")).join(" ");

test("B1: the policy and the terms are built from the settings, with no unfilled placeholders", () => {
  for (const make of [privacySections, termsSections]) {
    const text = flat(make(L));
    expect(text).toContain("Acme Ltd"); expect(text).toContain("help@acme.test");
    expect(text).not.toMatch(/undefined|\[object|\{[a-z]|\$\{/i);
    for (const s of make(L)) expect(s.body.length).toBeGreaterThan(0);
  }
  expect(flat(termsSections(L))).toContain("laws of Pakistan");
});

test("B1: the privacy policy covers what the product really does and what Google requires", () => {
  const text = flat(privacySections(L));
  for (const must of ["one-way hash", "encrypted", "Limited Use", "Google API Services User Data Policy", "AI model provider", "IP", "under 18", "do not sell", "not saved by us after the plan is prepared", "delete your account yourself", "Account page"]) expect(text).toContain(must);
  expect(text).toContain("We do not use advertising or tracking cookies");
});

test("B1: payment wording appears only when billing is switched on, and section numbers stay in order", () => {
  expect(flat(privacySections(L))).not.toContain("payment provider");
  expect(flat(termsSections(L))).not.toContain("Subscriptions and payments");
  const withPay = { ...L, billing: true };
  expect(flat(privacySections(withPay))).toContain("payment provider");
  expect(flat(termsSections(withPay))).toContain("Subscriptions and payments");
  for (const l of [L, withPay]) for (const make of [privacySections, termsSections]) {
    const nums = make(l).map((s) => parseInt(s.title, 10));
    expect(nums).toEqual(nums.map((_, i) => i + 1));
  }
});

test("B1: the contact line works with and without an email, and a missing email is flagged", () => {
  expect(contactLine(L)).toBe("Email help@acme.test or visit https://acme.test.");
  expect(contactLine({ ...L, email: "", website: "" })).toBe("Use the support contact shown on our website.");
  expect(legalProblems({ ...L, email: "" })).toHaveLength(1); expect(legalProblems(L)).toEqual([]);
  expect(DOCS.privacy.title).toBe("Privacy Policy"); expect(LEGAL.company.length).toBeGreaterThan(0);
});
