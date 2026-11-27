import { applyTheme, loadMode, resolveTheme, saveMode, THEME_COLORS, THEME_KEY } from "./appearance";

beforeEach(() => { window.localStorage.clear(); document.documentElement.removeAttribute("data-theme"); document.head.innerHTML = '<meta name="theme-color" content="#060504">'; });

test("A9: dark stays the default, and a bad stored value falls back to it", () => {
  expect(loadMode()).toBe("dark");
  window.localStorage.setItem(THEME_KEY, "purple"); expect(loadMode()).toBe("dark");
  saveMode("light"); expect(loadMode()).toBe("light");
  saveMode("nonsense"); expect(loadMode()).toBe("light");
});

test("A9: auto follows the device, fixed choices ignore it", () => {
  expect(resolveTheme("auto", true)).toBe("dark"); expect(resolveTheme("auto", false)).toBe("light");
  expect(resolveTheme("light", true)).toBe("light"); expect(resolveTheme("dark", false)).toBe("dark");
});

test("A9: applying a theme sets data-theme and the browser bar colour", () => {
  applyTheme("light");
  expect(document.documentElement.getAttribute("data-theme")).toBe("light");
  expect(document.querySelector('meta[name="theme-color"]').getAttribute("content")).toBe(THEME_COLORS.light);
  applyTheme("dark");
  expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
  expect(document.querySelector('meta[name="theme-color"]').getAttribute("content")).toBe(THEME_COLORS.dark);
});

test("A9: auto reacts when the device switches and stops listening when another mode is chosen", () => {
  let listener = null; const removed = [];
  window.matchMedia = jest.fn(() => ({ matches: true, addEventListener: (_, f) => { listener = f; }, removeEventListener: (_, f) => removed.push(f) }));
  applyTheme("auto");
  expect(document.documentElement.getAttribute("data-theme")).toBe("light");     // the device matches the "light" query
  window.matchMedia = jest.fn(() => ({ matches: false, addEventListener: () => {}, removeEventListener: () => {} }));
  listener(); expect(document.documentElement.getAttribute("data-theme")).toBe("dark");
  applyTheme("light"); expect(removed).toContain(listener);
  delete window.matchMedia;
});
