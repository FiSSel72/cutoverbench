import { describe, expect, it } from "vitest";
import { ALL_CHECKS, agentByKey, CHECKS_TEXT, familyOf, footingValue, results, runsOf, taskById } from "./data";
import { footingSum, footingTies } from "./footing";
import { pct, secs, usd } from "./format";
import { agentName, agentNote, checkDetail, checkName, tierNote } from "./labels";
import { checkCell, defectCell, taskCell } from "./matrices";

const task = results.tasks[0];

describe("lookups", () => {
  it("find tasks, agents and runs, and say so when they do not exist", () => {
    expect(taskById(task.id)).toBe(task);
    expect(taskById("nope")).toBeUndefined();
    expect(agentByKey("oracle")?.calibration_role).toBe("ceiling");
    expect(
      runsOf({ task: task.id, agent: "oracle" }).every((r) => r.task === task.id && r.agent_key === "oracle"),
    ).toBe(true);
    expect(runsOf({}).length).toBe(results.runs.length);
  });
  it("list each check once, in verifier order, and word the reward rule", () => {
    expect(ALL_CHECKS).toEqual(familyOf(task).checks);
    expect(CHECKS_TEXT).toBe("9 checks");
  });
  it("read a footing line or total by key", () => {
    expect(footingValue(task, "legacy_rows")).toBeGreaterThan(0);
    expect(footingValue(task, "loaded")).toBeGreaterThan(0);
    expect(footingValue(task, "nope")).toBeUndefined();
  });
});

describe("footings", () => {
  it("every committed footing ties, and a changed line does not", () => {
    for (const t of results.tasks) for (const f of t.footings) expect(footingTies(f)).toBe(true);
    const f = structuredClone(task.footings[0]);
    f.lines[0].value += 1;
    expect(footingTies(f)).toBe(false);
    expect(footingSum(f)).toBe(f.total.value + f.lines[0].sign);
  });
});

describe("labels", () => {
  it("come from the catalog, with the key as a fallback", () => {
    expect(checkName("dedup_exact")).toBe(results.catalog.checks.find((c) => c.key === "dedup_exact")!.label);
    expect(checkName("nope")).toBe("nope");
    expect(checkDetail("nope")).toBeUndefined();
    expect(agentName("oracle")).toBe(agentByKey("oracle")!.display_name);
    expect(agentName("ghost")).toBe("ghost");
    expect(agentNote("ghost")).toBeNull();
    expect(tierNote("hard")).toBeTruthy();
    expect(tierNote("nope")).toBeUndefined();
  });
});

describe("format", () => {
  it("says n/a or none instead of a made-up number", () => {
    expect(pct(null)).toBe("n/a");
    expect(pct(Number.NaN)).toBe("n/a");
    expect(secs(null)).toBe("n/a");
    expect(secs(42.25)).toBe("42.3 s");
    expect(secs(125)).toBe("2 min 5 s");
    expect(usd(null)).toBe("none");
  });
});

describe("matrices", () => {
  it("refuse unknown defects and tasks", () => {
    expect(() => defectCell(results, "oracle", "nope")).toThrow("unknown defect");
    expect(() => taskCell(results, "oracle", "nope")).toThrow("unknown task");
  });
  it("count nothing for an agent with no runs", () => {
    expect(checkCell(results, "ghost", "schema")).toEqual({ k: 0, n: 0 });
    expect(taskCell(results, "ghost", task.id).gates.every((g) => !g.passed)).toBe(true);
  });
});
