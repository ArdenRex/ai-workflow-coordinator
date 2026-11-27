// A9: colour theme. "dark" is the default (the look before A9), "light" is new, "auto" follows the device.
// Only the choice (one word) is stored, in this browser. Pure helpers plus a small apply function.
export const THEME_KEY = "aceden_ai_os_theme";
export const MODES = [{ id: "dark", label: "Dark" }, { id: "light", label: "Light" }, { id: "auto", label: "Match my device" }];
export const THEME_COLORS = { dark: "#060504", light: "#faf7f4" };
const VALID = MODES.map((m) => m.id);

export function loadMode() {
  try { const m = window.localStorage.getItem(THEME_KEY); return VALID.includes(m) ? m : "dark"; } catch (_) { return "dark"; }
}
export function saveMode(mode) {
  if (!VALID.includes(mode)) return;
  try { window.localStorage.setItem(THEME_KEY, mode); } catch (_) { /* private mode: the choice just lasts until reload */ }
}
export const prefersDark = () => !(window.matchMedia && window.matchMedia("(prefers-color-scheme: light)").matches);
export const resolveTheme = (mode, deviceDark = prefersDark()) => (mode === "light" ? "light" : mode === "auto" ? (deviceDark ? "dark" : "light") : "dark");

let stopWatching = null;
// Sets data-theme on <html> and the browser's address-bar colour. In "auto" it follows later device changes.
export function applyTheme(mode = loadMode()) {
  const set = () => {
    const t = resolveTheme(mode);
    document.documentElement.setAttribute("data-theme", t);
    const meta = document.querySelector('meta[name="theme-color"]'); if (meta) meta.setAttribute("content", THEME_COLORS[t]);
  };
  if (stopWatching) { stopWatching(); stopWatching = null; }
  set();
  if (mode === "auto" && window.matchMedia) {
    const mq = window.matchMedia("(prefers-color-scheme: light)");
    if (mq.addEventListener) { mq.addEventListener("change", set); stopWatching = () => mq.removeEventListener("change", set); }
  }
}
