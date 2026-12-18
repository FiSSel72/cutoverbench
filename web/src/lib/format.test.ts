import { describe, expect, it } from "vitest";
import { allTrialsHeader, allTrialsText, amountText, costText, intervalText, rewardsText, shareRange } from "./format";
import { strategyLabel } from "./labels";

describe("costText", () => {
  it("says a scripted agent calls no model", () =>
    expect(costText(null, { model: null, serving: null })).toBe("none (scripted agent)"));
  it("never shows a self-hosted run as free", () =>
    expect(costText(0, { model: "m", serving: { access: "self-hosted" } })).toBe("self-hosted, not priced"));
  it("says a paid run without a known price is not priced, not $0", () =>
    expect(costText(null, { model: "m", serving: { access: "api" } })).toBe("not priced"));
  it("shows a known price in dollars", () =>
    expect(costText(0.4213, { model: "m", serving: { access: "api" } })).toBe("$0.42"));
});

describe("results-table cells", () => {
  const value = (trials: number, passed: number) => ({ kind: "value" as const, trials, tasks: 6, passed });

  it("rounds an interval to whole percentages and says n/a without one", () => {
    expect(intervalText([0.8238, 1])).toBe("82–100%");
    expect(intervalText([0, 0.3903])).toBe("0–39%");
    expect(intervalText(null)).toBe("n/a");
  });

  it("words every all-trials-pass case", () => {
    expect(allTrialsText(value(3, 4))).toBe("4/6 tasks");
    expect(allTrialsText({ kind: "single" })).toBe("1 trial per task");
    expect(allTrialsText({ kind: "uneven" })).toBe("uneven trials");
    expect(allTrialsText({ kind: "none" })).toBe("n/a");
  });

  it("names the trial count in the header only when every row shares it", () => {
    expect(allTrialsHeader([value(3, 6), value(3, 0)])).toBe("All 3 trials pass");
    expect(allTrialsHeader([value(3, 6), value(5, 0)])).toBe("All trials pass");
    expect(allTrialsHeader([value(3, 6), { kind: "single" }])).toBe("All trials pass");
    expect(allTrialsHeader([])).toBe("All trials pass");
  });

  it("writes minor units in whole units with the currency's decimals", () => {
    expect(amountText(39050, 0)).toBe("39,050");
    expect(amountText(749327, 2)).toBe("7,493.27");
    expect(amountText(1234, 3)).toBe("1.234");
  });
});

describe("self-test cells", () => {
  it("lists each distinct reward once, in order", () => {
    expect(rewardsText([1, 1, 1])).toBe("1");
    expect(rewardsText([1, 0, 1])).toBe("0, 1");
  });

  it("writes a share as a whole percentage, or a range when tasks differ", () => {
    expect(shareRange({ min: 0.8889, max: 0.8889 })).toBe("89%");
    expect(shareRange({ min: 0.7778, max: 0.8889 })).toBe("78–89%");
    expect(shareRange({ min: 0.884, max: 0.886 })).toBe("88–89%");
  });

  it("names the known strategies and falls back to the key for a new one", () => {
    expect(strategyLabel("noop")).toEqual({ name: "no-op", note: "Does nothing." });
    expect(strategyLabel("drop_table")).toEqual({ name: "drop table", note: null });
  });
});
