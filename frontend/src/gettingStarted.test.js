import { buildChecklist, isComplete, nextStep, hiddenKey } from "./gettingStarted";

test("a new admin is pointed at connecting a system first, then a goal", () => {
  const s = buildChecklist({ canConnect: true, canRun: true, hasSystem: false, hasGoal: false });
  expect(s.map((x) => x.id)).toEqual(["workspace", "system", "goal"]);
  expect(nextStep(s).id).toBe("system");
  expect(nextStep(buildChecklist({ canConnect: true, canRun: true, hasSystem: true, hasGoal: false })).id).toBe("goal");
});

test("complete when everything is done; roles that cannot do a step are not sent to it", () => {
  expect(isComplete(buildChecklist({ canConnect: true, canRun: true, hasSystem: true, hasGoal: true }))).toBe(true);
  const member = buildChecklist({ canConnect: false, canRun: true, hasSystem: false, hasGoal: false });
  expect(member.find((x) => x.id === "system").cta).toBe("");
  expect(member.find((x) => x.id === "system").detail).toMatch(/admin/);
  expect(buildChecklist({ canConnect: false, canRun: false, hasSystem: true, hasGoal: false }).map((x) => x.id)).toEqual(["workspace", "system"]);
});

test("the hide flag is per workspace", () => {
  expect(hiddenKey("a")).not.toBe(hiddenKey("b"));
});

test("C6: admins get four real steps in order: system, rule, goal, teammate", () => {
  const all = { canConnect: true, canRun: true, canRule: true, canInvite: true };
  const s = buildChecklist({ ...all, hasSystem: false, hasRule: false, hasGoal: false, hasTeammate: false });
  expect(s.map((x) => x.id)).toEqual(["workspace", "system", "rule", "goal", "teammate"]);
  expect(s.map((x) => x.page).filter(Boolean)).toEqual(["connections", "policy", "goals", "team"]);
  expect(nextStep(buildChecklist({ ...all, hasSystem: true, hasRule: false, hasGoal: true, hasTeammate: false })).id).toBe("rule");
  expect(nextStep(buildChecklist({ ...all, hasSystem: true, hasRule: true, hasGoal: true, hasTeammate: false })).id).toBe("teammate");
  expect(isComplete(buildChecklist({ ...all, hasSystem: true, hasRule: true, hasGoal: true, hasTeammate: true }))).toBe(true);
});

test("C6: a role that cannot set rules or invite is never sent to those steps", () => {
  const member = buildChecklist({ canConnect: false, canRun: true, canRule: false, canInvite: false, hasSystem: true, hasGoal: false });
  expect(member.map((x) => x.id)).toEqual(["workspace", "system", "goal"]);
});
