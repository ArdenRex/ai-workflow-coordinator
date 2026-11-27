import { errorText } from "./api";
import { addableKinds, documentId, sourceText, ttlFromDays, validateDocument, validateNote } from "./knowledge";

test("only admins may add company knowledge", () => {
  expect(addableKinds(true)).toEqual(["knowledge", "operational", "preference"]);
  expect(addableKinds(false)).toEqual(["operational", "preference"]);
});
test("sources are explained in plain words", () => {
  const nameOf = (id) => (id === "u1" ? "you" : "Sam");
  expect(sourceText({ kind: "user", ref: "u1" }, nameOf)).toBe("Added by you");
  expect(sourceText({ kind: "user", ref: "u2" }, nameOf)).toBe("Added by Sam");
  expect(sourceText({ kind: "document", ref: "pricing-1", label: "Price list" })).toBe('From the document "Price list"');
  expect(sourceText({ kind: "connector", ref: "x", label: "Slack" })).toBe("Read from a connected system (Slack)");
  expect(sourceText({ kind: "agent", ref: "a" })).toContain("AI agent");
  expect(sourceText(null)).toBe("Unknown source");
});
test("forget-after days become seconds; bad input is flagged", () => {
  expect(ttlFromDays("")).toBeNull();
  expect(ttlFromDays("2")).toBe(172800);
  expect(ttlFromDays("0")).toBeUndefined();
  expect(ttlFromDays("1.5")).toBeUndefined();
  expect(ttlFromDays("4000")).toBeUndefined();
});
test("a note needs a title and text within the server limits", () => {
  expect(validateNote({ title: "", content: "x", days: "" })).toHaveLength(1);
  expect(validateNote({ title: "t", content: "", days: "" })).toHaveLength(1);
  expect(validateNote({ title: "t".repeat(121), content: "x".repeat(4001), days: "abc" })).toHaveLength(3);
  expect(validateNote({ title: "Opening hours", content: "9 to 5", days: "30" })).toEqual([]);
});
test("document ids always match the server's pattern", () => {
  const re = /^[a-z0-9][a-z0-9_.-]{0,63}$/;
  for (const t of ["Price list 2026!", "  ", "Ünïcode Straße", "---", "a".repeat(200), "ÄÖÜ"]) expect(documentId(t, 0.5)).toMatch(re);
  expect(documentId("Price list", 0)).toBe("price-list-0000");
  expect(documentId("Price list", 0.1)).not.toBe(documentId("Price list", 0.9));
});
test("document checks", () => {
  expect(validateDocument({ title: "", text: "" })).toHaveLength(2);
  expect(validateDocument({ title: "x".repeat(101), text: "ok" })).toHaveLength(1);
  expect(validateDocument({ title: "Policy", text: "x".repeat(200001) })).toHaveLength(1);
  expect(validateDocument({ title: "Policy", text: "Refunds within 14 days." })).toEqual([]);
});
test("fixed server memory errors become plain sentences", () => {
  expect(errorText(422, { detail: "The memory request is not valid (secret_detected)" })).not.toContain("secret_detected");
  expect(errorText(409, { detail: "The memory request could not be completed (limit)" })).toContain("Remove something old");
});
