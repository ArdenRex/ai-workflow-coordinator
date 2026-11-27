import { assignableRoles, canManage, inSentence, memberErrorText, memberName, whoLabel } from "./team";

test("A2: people may give roles up to their own and never above", () => {
  expect(assignableRoles("owner")).toEqual(["owner", "admin", "member", "viewer"]);
  expect(assignableRoles("admin")).toEqual(["admin", "member", "viewer"]);
  expect(assignableRoles("member")).toEqual(["member", "viewer"]);
  expect(assignableRoles("viewer")).toEqual(["viewer"]);
  expect(assignableRoles("nonsense")).toEqual([]);
});
test("A2: someone can change people at or below their own role, never themselves", () => {
  expect(canManage("admin", "member", false)).toBe(true);
  expect(canManage("admin", "admin", false)).toBe(true);
  expect(canManage("admin", "owner", false)).toBe(false);
  expect(canManage("owner", "owner", true)).toBe(false);
  expect(canManage("owner", "admin", true)).toBe(false);
  expect(canManage("member", "viewer", false)).toBe(true);
  expect(canManage(undefined, "viewer", false)).toBe(false);
  expect(canManage("owner", "mystery", false)).toBe(false);
});
test("A2: a member is shown by name, then email", () => {
  expect(memberName({ full_name: "Ann Lee", email: "a@b.co" })).toBe("Ann Lee");
  expect(memberName({ full_name: null, email: "a@b.co" })).toBe("a@b.co");
  expect(memberName(null)).toBe("Unknown");
});
test("A2: activity names are real names, with fixed phrases when a name is not known", () => {
  const members = [{ user_id: "u1", full_name: "Ann", email: "a@b.co" }, { user_id: "u2", full_name: null, email: "bob@b.co" }];
  expect(whoLabel("u1", members, "u1")).toBe("You");
  expect(whoLabel("u1", members, "u1", "you")).toBe("you");
  expect(whoLabel("u2", members, "u1")).toBe("bob@b.co");
  expect(whoLabel("gone", members, "u1")).toBe("A former team member");
  expect(whoLabel("u2", null, "u1")).toBe("A team member");          // the team list could not be loaded: never guess
  expect(whoLabel("system", members, "u1")).toBe("The system");
  expect(whoLabel(null, members, "u1")).toBe("—");
  expect(inSentence("A team member")).toBe("a team member");
  expect(inSentence("Ann")).toBe("Ann");
});
test("A2: member errors say what to do next", () => {
  expect(memberErrorText({ status: 404, message: "User not found" }, "add")).toMatch(/create an account/);
  expect(memberErrorText({ status: 409, message: "x" }, "add")).toMatch(/already on the team/);
  expect(memberErrorText({ status: 404, message: "Member not found" }, "remove")).toMatch(/no longer on the team/);
  expect(memberErrorText({ status: 409, message: "A workspace must keep at least one owner" }, "change")).toBe("A workspace must keep at least one owner");
  expect(memberErrorText(null, "change")).toMatch(/try again/);
});
