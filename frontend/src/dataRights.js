// B2: helpers for exporting and deleting data. Pure functions plus one download function (kept separate so tests can replace it).
export const slug = (s) => String(s || "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 40) || "workspace";
export const exportFilename = (kind, name, now = new Date()) => `${kind === "workspace" ? `workspace-${slug(name)}` : "my-data"}-${now.toISOString().slice(0, 10)}.json`;

// Delete buttons stay disabled until the person has typed what the server will require. The server checks everything again.
export const accountDeleteReady = (password) => typeof password === "string" && password.length > 0;
export const workspaceDeleteReady = (workspaceName, typed, password) => accountDeleteReady(password) && String(typed || "").trim() === workspaceName;

export const exportSummary = (data) => {
  const cut = (data && data.meta && data.meta.truncated) || [];
  return cut.length ? `Downloaded. Some long lists were cut to the most recent rows: ${cut.join(", ")}.` : "Downloaded.";
};

export function downloadJson(data, filename) {
  const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
  const a = document.createElement("a");
  a.href = url; a.download = filename; a.style.display = "none";
  document.body.appendChild(a); a.click(); document.body.removeChild(a);
  setTimeout(() => URL.revokeObjectURL(url), 0);
}
