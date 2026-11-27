import { dayBars, formatUnits, MAX_CAP, MIN_CAP, monthLabel, parseCap, usageState } from "./usage";

test("B3: token counts are short and safe to show", () => {
  expect(formatUnits(0)).toBe("0");
  expect(formatUnits(9999)).toBe("9,999");
  expect(formatUnits(12500)).toBe("12.5K");
  expect(formatUnits(2500000)).toBe("2.5M");
  expect(formatUnits(-1)).toBe("—");
  expect(formatUnits(undefined)).toBe("—");
});

test("B3: month and unknown values never throw", () => {
  expect(monthLabel("2026-11")).toBe("November 2026");
  expect(monthLabel("nonsense")).toBe("This month");
  expect(monthLabel("2026-13")).toBe("This month");
});

test("B3: the limit box accepts plain numbers and k/m suffixes, empty clears, and everything else is refused", () => {
  expect(parseCap("50000")).toEqual({ value: 50000 });
  expect(parseCap(" 50,000 ")).toEqual({ value: 50000 });
  expect(parseCap("50k")).toEqual({ value: 50000 });
  expect(parseCap("2.5M")).toEqual({ value: 2500000 });
  expect(parseCap("")).toEqual({ value: null });
  expect(parseCap(null)).toEqual({ value: null });
  for (const bad of ["abc", "-5", "1e6", "12k5", String(MIN_CAP - 1), String(MAX_CAP + 1), "0"]) expect(parseCap(bad).error).toBeTruthy();
  expect(parseCap(String(MIN_CAP)).value).toBe(MIN_CAP);
  expect(parseCap(String(MAX_CAP)).value).toBe(MAX_CAP);
});

test("B3: the status wording follows the server's status and says who set the limit", () => {
  const base = { resets_on: "2026-12-01", percent: 100 };
  expect(usageState({ ...base, status: "blocked", blocked_by: "workspace" })).toMatchObject({ tone: "bad", label: "Limit reached" });
  expect(usageState({ ...base, status: "blocked", blocked_by: "workspace" }).detail).toMatch(/your admins set/);
  expect(usageState({ ...base, status: "blocked", blocked_by: "platform" }).detail).toMatch(/plan's monthly allowance/);
  expect(usageState({ ...base, status: "warning", percent: 85 })).toMatchObject({ tone: "warn" });
  expect(usageState({ ...base, status: "ok", percent: null })).toMatchObject({ tone: "ok", label: "No limit in force" });
  expect(usageState({ ...base, status: "weird" })).toBeNull();        // no guessing from an unknown answer
  expect(usageState(null)).toBeNull();
});

test("B3: day bars are relative to the busiest day and an empty day stays empty", () => {
  const bars = dayBars([{ day: "2026-11-01", units: 100, calls: 1 }, { day: "2026-11-02", units: 50, calls: 1 }, { day: "2026-11-03", units: 0, calls: 0 }, { day: "2026-11-04", units: 1, calls: 1 }]);
  expect(bars.map((b) => b.width)).toEqual([100, 50, 0, 2]);
  expect(dayBars(undefined)).toEqual([]);
});
