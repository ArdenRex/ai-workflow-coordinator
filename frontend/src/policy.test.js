import { errorText } from "./api";
import { formToBody, keptSettings, policyToForm, validate, withLevel } from "./policy";

const view = (o = {}) => ({ version: 3, is_default: false, autonomy_level: 3, disabled_tools: ["a.b"], approval_required_tools: ["c.d"], risk_overrides: { "e.f": "high" },
  execution_limit: null, escalation: null, approval_routing: {}, auto_execute_tools: [], ...o });

test("the form mirrors the stored policy", () => {
  const f = policyToForm(view({ execution_limit: { max_executions: 50, window_seconds: 3600 }, approval_routing: { high: "owner" } }));
  expect(f).toMatchObject({ level: 3, capOn: true, capMax: "50", capWindow: 3600, escOn: false, routeHigh: true, routeMedium: false });
});
test("level 4 switches on the cap; level 5 also the failure rule and owner routing", () => {
  const base = policyToForm(view());
  expect(withLevel(base, 4)).toMatchObject({ level: 4, capOn: true, escOn: false });
  expect(withLevel(base, 5)).toMatchObject({ level: 5, capOn: true, escOn: true, routeHigh: true });
  expect(validate(withLevel(base, 5))).toEqual([]);
  expect(validate({ ...withLevel(base, 5), escOn: false })).toHaveLength(1);
  expect(validate({ ...base, level: 4 })).toHaveLength(1);
});
test("numbers must be whole and in range", () => {
  const f = { ...policyToForm(view()), capOn: true, escOn: true };
  expect(validate({ ...f, capMax: "0" })).toHaveLength(1);
  expect(validate({ ...f, capMax: "1.5" })).toHaveLength(1);
  expect(validate({ ...f, capMax: "100001" })).toHaveLength(1);
  expect(validate({ ...f, escThreshold: "1001" })).toHaveLength(1);
  expect(validate({ ...f, capMax: "100000", escThreshold: "1000" })).toEqual([]);
});
test("saving sends back every setting the screen does not edit, with the loaded version", () => {
  const v = view({ autonomy_level: 4, auto_execute_tools: ["x.y"], execution_limit: { max_executions: 5, window_seconds: 60 } });
  const body = formToBody(policyToForm(v), v);
  expect(body).toMatchObject({ expected_version: 3, autonomy_level: 4, disabled_tools: ["a.b"], approval_required_tools: ["c.d"], risk_overrides: { "e.f": "high" },
    auto_execute_tools: ["x.y"], execution_limit: { max_executions: 5, window_seconds: 60 }, escalation: null, approval_routing: {} });
});
test("going below level 4 clears the pre-approved list; switching a safeguard off sends null", () => {
  const v = view({ autonomy_level: 4, auto_execute_tools: ["x.y"], execution_limit: { max_executions: 5, window_seconds: 60 } });
  const body = formToBody({ ...policyToForm(v), level: 3, capOn: false }, v);
  expect(body.auto_execute_tools).toEqual([]);
  expect(body.execution_limit).toBeNull();
});
test("routing flags become owner-only entries", () => {
  const f = { ...policyToForm(view()), routeMedium: true, routeHigh: true };
  expect(formToBody(f, view()).approval_routing).toEqual({ medium: "owner", high: "owner" });
  expect(formToBody({ ...f, routeMedium: false, routeHigh: false }, view()).approval_routing).toEqual({});
});
test("kept per-action settings are counted in plain words", () => {
  expect(keptSettings(view())).toEqual(["1 switched off", "1 always ask first", "1 treated as riskier"]);
  expect(keptSettings(view({ disabled_tools: [], approval_required_tools: [], risk_overrides: {} }))).toEqual([]);
});
test("fixed server error codes become plain sentences", () => {
  expect(errorText(409, { detail: { code: "version_conflict", message: "x" } })).toContain("Someone else changed");
  expect(errorText(422, { detail: { code: "invalid_policy", message: "x" } })).toContain("Levels 4 and 5");
  expect(errorText(422, { detail: { code: "weird", message: "x" } })).toBe("That did not work. Please try again.");
});
