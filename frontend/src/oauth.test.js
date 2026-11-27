import { connectBanner } from "./oauth";

test("coming back from a provider shows one plain sentence", () => {
  expect(connectBanner("?connected=gmail")).toEqual({ tone: "ok", text: expect.stringContaining("Gmail is connected") });
  expect(connectBanner("?connect_error=cancelled").tone).toBe("warn");
  expect(connectBanner("?connect_error=too_much_access").text).toMatch(/more access than the AI is allowed/);
  expect(connectBanner("?connect_error=weird").text).toMatch(/did not finish/);
  expect(connectBanner("")).toBeNull();
  expect(connectBanner("?foo=1")).toBeNull();
});

test("banner text never contains anything from the URL except a known word", () => {
  expect(connectBanner("?connected=<script>").text).not.toMatch(/script/);
});

test("HubSpot and Asana have friendly names, and the Asana workspace case explains what to do", () => {
  expect(connectBanner("?connected=hubspot").text).toContain("HubSpot is connected");
  expect(connectBanner("?connected=asana").text).toContain("Asana is connected");
  expect(connectBanner("?connect_error=choose_workspace").text).toMatch(/key form/);
});
