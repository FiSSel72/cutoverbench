import { describe, expect, it } from "vitest";
import { costText } from "./format";

describe("costText", () => {
  it("says a scripted agent calls no model", () => expect(costText(null, { model: null, serving: null })).toBe("none (scripted agent)"));
  it("never shows a self-hosted run as free", () =>
    expect(costText(0, { model: "m", serving: { access: "self-hosted" } })).toBe("self-hosted, not priced"));
  it("says a paid run without a known price is not priced, not $0", () =>
    expect(costText(null, { model: "m", serving: { access: "api" } })).toBe("not priced"));
  it("shows a known price in dollars", () => expect(costText(0.4213, { model: "m", serving: { access: "api" } })).toBe("$0.42"));
});
