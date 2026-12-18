import { describe, expect, it } from "vitest";
import synthetic from "../../tests/fixtures/results.synthetic.json";
import { listText } from "./format";
import { runLede, runVerdict } from "./notes";
import { parseResults } from "./schema";
import { fileRuns, isErrored, leaderboard } from "./stats";
import type { Run } from "./types";

const results = parseResults(synthetic);
const board = leaderboard(results);
const familyChecks = (run: Run) =>
  results.catalog.families.find((f) => f.key === results.tasks.find((t) => t.id === run.task)!.family)!.checks;

describe("listText", () => {
  it("joins with commas and a final 'and'", () => {
    expect(listText([])).toBe("");
    expect(listText(["A"])).toBe("A");
    expect(listText(["A", "B"])).toBe("A and B");
    expect(listText(["A", "B", "C"])).toBe("A, B and C");
  });
});

describe("runLede", () => {
  it("names every check of the run's family exactly once, under what happened to it", () => {
    for (const run of results.runs) {
      const lede = runLede(results, run);
      for (const key of familyChecks(run)) {
        const label = results.catalog.checks.find((c) => c.key === key)!.label;
        expect(lede.split(label).length - 1, `${run.id} ${label}`).toBe(1);
      }
    }
  });

  it("puts passed, failed and unrun checks in that order, and only the groups that occur", () => {
    const passing = results.runs.find((r) => r.reward === 1 && !isErrored(r))!;
    expect(runLede(results, passing)).toMatch(/^Passed: [^.]+\.$/);
    const errored = results.runs.find((r) => r.reward === null)!;
    expect(runLede(results, errored)).toMatch(/^Not run: [^.]+\.$/);
    const mixed = results.runs.find((r) => familyChecks(r).some((c) => r.checks[c] === 1) && familyChecks(r).some((c) => r.checks[c] === 0))!;
    const lede = runLede(results, mixed);
    expect(lede.indexOf("Passed:")).toBe(0);
    expect(lede.indexOf("Failed:")).toBeGreaterThan(0);
  });
});

describe("fileRuns", () => {
  const filed = fileRuns(board, results.runs);
  const ranks = [...board.ranked, ...board.ceiling, ...board.below].map((r) => r.agent.key);

  it("keeps every run once", () => {
    expect(filed).toHaveLength(results.runs.length);
    expect(new Set(filed.map((r) => r.id)).size).toBe(results.runs.length);
  });

  it("files compared agents by rank before the calibration agents, and an agent's runs together by start", () => {
    const seen = [...new Set(filed.map((r) => r.agent_key))];
    const onBoard = seen.filter((k) => ranks.includes(k));
    expect(onBoard).toEqual(ranks.filter((k) => seen.includes(k)));
    // agents outside the board come last
    const off = seen.filter((k) => !ranks.includes(k));
    expect(seen.slice(seen.length - off.length)).toEqual(off);
    for (let i = 1; i < filed.length; i++) {
      const [a, b] = [filed[i - 1], filed[i]];
      if (a.agent_key === b.agent_key) expect((a.started_at ?? "") <= (b.started_at ?? "")).toBe(true);
    }
  });

  it("does not change its input", () => {
    const before = results.runs.map((r) => r.id);
    fileRuns(board, results.runs);
    expect(results.runs.map((r) => r.id)).toEqual(before);
  });
});

describe("runVerdict on the synthetic fixture", () => {
  it("treats an errored run that still scored 1 as errored, not reconciled", () => {
    const errorPass = results.runs.find((r) => r.error !== null && r.reward === 1);
    expect(errorPass).toBeDefined();
    expect(runVerdict(results, errorPass!).kind).toBe("errored");
  });
});
