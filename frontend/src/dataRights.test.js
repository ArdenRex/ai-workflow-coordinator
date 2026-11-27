import { accountDeleteReady, exportFilename, exportSummary, workspaceDeleteReady } from "./dataRights";

test("B2: export file names are dated and safe", () => {
  const d = new Date("2026-11-19T10:00:00Z");
  expect(exportFilename("account", "ignored", d)).toBe("my-data-2026-11-19.json");
  expect(exportFilename("workspace", "Acme & Sons / Ltd!", d)).toBe("workspace-acme-sons-ltd-2026-11-19.json");
  expect(exportFilename("workspace", "", d)).toBe("workspace-workspace-2026-11-19.json");
});

test("B2: delete buttons stay disabled until the password (and, for a workspace, its exact name) is typed", () => {
  expect(accountDeleteReady("")).toBe(false); expect(accountDeleteReady("x")).toBe(true); expect(accountDeleteReady(null)).toBe(false);
  expect(workspaceDeleteReady("Acme Corp", "Acme Corp", "pw")).toBe(true);
  expect(workspaceDeleteReady("Acme Corp", " Acme Corp ", "pw")).toBe(true);        // stray spaces are forgiven, as on the server
  expect(workspaceDeleteReady("Acme Corp", "acme corp", "pw")).toBe(false);          // case must match
  expect(workspaceDeleteReady("Acme Corp", "Acme Corp", "")).toBe(false);
});

test("B2: the download message names any table that was cut", () => {
  expect(exportSummary({ meta: { truncated: [] } })).toBe("Downloaded.");
  expect(exportSummary({ meta: { truncated: ["system_events", "approvals"] } })).toContain("system_events, approvals");
  expect(exportSummary(null)).toBe("Downloaded.");
});
