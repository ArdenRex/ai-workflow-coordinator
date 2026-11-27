import { inviteErrorText, readLinkToken } from "./emailLinks";

const T = "abcdefghijklmnopqrstuvwxyz0123456789_-ABCDE";

test("only a complete token in the fragment is read", () => {
  expect(readLinkToken(`#token=${T}`)).toBe(T);
  expect(readLinkToken(`token=${T}`)).toBe(T);
  expect(readLinkToken("#token=short")).toBe("");
  expect(readLinkToken(`#token=${T}&x=1`)).toBe("");
  expect(readLinkToken(`#token=${T}<script>`)).toBe("");
  expect(readLinkToken("")).toBe("");
  expect(readLinkToken(undefined)).toBe("");
});

test("invitation errors become plain sentences", () => {
  expect(inviteErrorText({ status: 503 })).toMatch(/not available right now/);
  expect(inviteErrorText({ status: 403 })).toMatch(/above your own role/);
  expect(inviteErrorText({ status: 429, message: "Wait a minute." })).toBe("Wait a minute.");
  expect(inviteErrorText({ status: 500 })).toMatch(/try again/);
  expect(inviteErrorText(null)).toMatch(/try again/);
});
