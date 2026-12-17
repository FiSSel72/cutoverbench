import { describe, expect, it } from "vitest";
import { tickKind, tickWords } from "./marks";

describe("tickKind", () => {
  it.each([
    [{ k: 3, n: 3 }, "pass", "all passed"],
    [{ k: 0, n: 6 }, "fail", "none passed"],
    [{ k: 2, n: 5 }, "partial", "passed in 2 of 5"],
    [{ k: 0, n: 0 }, "none", "not run"],
  ] as const)("%o is %s", (cell, kind, words) => {
    expect(tickKind(cell)).toBe(kind);
    expect(tickWords(cell)).toBe(words);
  });
});
