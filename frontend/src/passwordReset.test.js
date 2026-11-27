import { FORGOT_NOTICE, readResetToken, resetProblem } from "./passwordReset";

const TOKEN = "abcdefghijklmnopqrstuvwxyz0123456789_-ABCDE";

test("reads the token from the fragment only in the exact expected shape", () => {
  expect(readResetToken(`#token=${TOKEN}`)).toBe(TOKEN);
  expect(readResetToken(`token=${TOKEN}`)).toBe(TOKEN);
  for (const bad of ["", "#", "#token=", "#token=short", `#token=${TOKEN}&x=1`, `#other=${TOKEN}`, `#token=${TOKEN}<script>`, null, undefined]) {
    expect(readResetToken(bad)).toBe("");
  }
});

test("password problems are explained in plain words", () => {
  expect(resetProblem("short", "short")).toMatch(/at least 10/);
  expect(resetProblem("x".repeat(129), "x".repeat(129))).toMatch(/at most 128/);
  expect(resetProblem(" ".repeat(12), " ".repeat(12))).toMatch(/blank/);
  expect(resetProblem("a-good-password-1", "a-good-password-2")).toMatch(/do not match/);
  expect(resetProblem("a-good-password-1", "a-good-password-1")).toBe("");
});

test("the forgot notice never says whether the account exists", () => {
  expect(FORGOT_NOTICE).toMatch(/^If that email has an account/);
});
