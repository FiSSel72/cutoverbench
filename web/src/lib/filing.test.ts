import { describe, expect, it } from "vitest";
import synthetic from "../../tests/fixtures/results.synthetic.json";
import { checksCopy } from "./data";
import { listText } from "./format";
import { checkNote, metricGap, runLede, runVerdict, shownMetric, taskLede } from "./notes";
import { parseResults } from "./schema";
import { collidingNames, fileRuns, isErrored, leaderboard } from "./stats";
import type { Run, Task } from "./types";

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
      if (lede.startsWith("No check produced a result")) continue; // covered below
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
    const n = familyChecks(errored).length;
    expect(runLede(results, errored)).toBe(
      `No check produced a result because the run errored; all ${n} count as failed.`,
    );
    const mixed = results.runs.find(
      (r) => familyChecks(r).some((c) => r.checks[c] === 1) && familyChecks(r).some((c) => r.checks[c] === 0),
    )!;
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

describe("honest metrics", () => {
  const base = results.runs.find((r) => r.metrics.dedup_pair_recall !== undefined)!;
  const withMetrics = (m: Record<string, number | null>): Run => ({ ...base, metrics: { ...base.metrics, ...m } });

  it("hides precision when nothing was merged, and says why", () => {
    const none = withMetrics({ dedup_pair_precision: 1, dedup_pair_recall: 0 });
    expect(shownMetric(none, "dedup_pair_precision")).toBeNull();
    expect(metricGap(none, "dedup_pair_precision")).toMatch(/No pairs were merged/);
    expect(shownMetric(none, "dedup_pair_recall")).toBe(0);
  });

  it("keeps precision when pairs were merged, even if it is 1", () => {
    const some = withMetrics({ dedup_pair_precision: 1, dedup_pair_recall: 0.5 });
    expect(shownMetric(some, "dedup_pair_precision")).toBe(1);
    expect(metricGap(some, "dedup_pair_precision")).toBeNull();
    expect(shownMetric(withMetrics({ item_accuracy: null }), "item_accuracy")).toBeNull();
  });

  it("words a no-merge run from the metric alone, never claiming how many copies a supplier has", () => {
    const run = {
      ...withMetrics({ dedup_pair_precision: 1, dedup_pair_recall: 0 }),
      checks: { ...base.checks, dedup_exact: 0 as const },
    };
    const note = checkNote(results, run, "dedup_exact");
    expect(note?.metric).toBe("No duplicate pairs merged: pair recall 0.0%.");
    expect(note?.metric).not.toMatch(/twice|100\.0%/);
  });

  it("lists a check's targets in register order", () => {
    const order = results.catalog.defects.map((d) => d.key);
    for (const run of results.runs)
      for (const check of familyChecks(run)) {
        const t = checkNote(results, run, check)?.targets ?? [];
        expect([...t].sort((a, b) => order.indexOf(a) - order.indexOf(b))).toEqual(t);
      }
  });
});

describe("taskLede", () => {
  it("states only the task's own sizes, currencies and defect count", () => {
    const task = results.tasks[0];
    const lede = taskLede(results, task);
    for (const c of task.currencies) expect(lede).toContain(c);
    expect(lede).toMatch(
      new RegExp(
        `(${task.defects.length} of the ${results.catalog.defects.length}|All ${task.defects.length}) defect types`,
      ),
    );
    expect(lede).not.toContain("tier");
  });
});

describe("collidingNames", () => {
  it("flags names that differ only by case, and nothing else", () => {
    const agents = [
      { key: "a", display_name: "Tool F, Twin" },
      { key: "b", display_name: "tool f, twin" },
      { key: "c", display_name: "Tool G" },
    ];
    expect(collidingNames(agents)).toEqual(new Set(["a", "b"]));
    expect(collidingNames(parseResults(synthetic).agents).size).toBeGreaterThan(0);
  });
});

describe("edge cases the committed data does not reach", () => {
  it("says a check-less run produced nothing without blaming an error it did not have", () => {
    const base = results.runs.find((r) => r.reward === 1 && !isErrored(r))!;
    const blank: Run = {
      ...base,
      checks: Object.fromEntries(familyChecks(base).map((c) => [c, null])) as Run["checks"],
    };
    expect(runLede(results, blank)).toBe(
      `No check produced a result; all ${familyChecks(base).length} count as failed.`,
    );
  });

  it("names a task's currencies even when it publishes no sizes, and counts every defect when all are seeded", () => {
    const task = { ...results.tasks[0], footings: [], defects: results.catalog.defects.map((d) => d.key) };
    expect(taskLede(results, task)).toBe(
      `Amounts in ${listText(task.currencies)}. All ${results.catalog.defects.length} defect types are seeded.`,
    );
  });

  it("files runs of the same agent with no start time by id, and an unknown agent last", () => {
    const [a, b] = results.runs.filter((r) => r.agent_key === results.runs[0].agent_key);
    const ghost = { ...a, id: "zz-ghost", agent_key: "not-on-the-board" };
    const runs = [ghost, { ...b, id: "b", started_at: null }, { ...a, id: "a", started_at: null }];
    expect(fileRuns(board, runs).map((r) => r.id)).toEqual(["a", "b", "zz-ghost"]);
  });
});

describe("checksCopy", () => {
  it("uses the number when every family has the same checks, and no number when they differ", () => {
    expect(checksCopy([{ checks: ["a", "b"] }, { checks: ["c", "d"] }])).toEqual({
      checks: "2 checks",
      every: "all 2 checks",
      pass: "all 2 checks pass",
    });
    const mixed = checksCopy([{ checks: ["a"] }, { checks: ["b", "c"] }]);
    expect(Object.values(mixed).join(" ")).not.toMatch(/\d/);
    expect(mixed.pass).toBe("every check for its task passes");
  });
});

describe("note wording no other test pins", () => {
  const fail = results.runs.find((r) => r.reward === 0 && r.checks.open_items_exact === 0)!;

  it("words a metric as 'Label: share.' with one decimal", () => {
    const run: Run = { ...fail, metrics: { ...fail.metrics, item_accuracy: 0.8444 } };
    expect(checkNote(results, run, "open_items_exact")!.metric).toBe("Open items correct: 84.4%.");
  });

  it("gives the no-merge sentence only for recall 0; precision 0 is shown as a share", () => {
    const run: Run = {
      ...fail,
      checks: { ...fail.checks, dedup_exact: 0 },
      metrics: { ...fail.metrics, dedup_pair_precision: 0, dedup_pair_recall: 0.5 },
    };
    expect(checkNote(results, run, "dedup_exact")!.metric).toBe(
      "Real duplicate pairs that were merged: 50.0%. Merged pairs that are real duplicates: 0.0%.",
    );
    expect(metricGap(run, "dedup_pair_precision")).toBeNull();
  });

  it("says an errored run with no error record produced no verifier result", () => {
    expect(runVerdict(results, { ...fail, reward: null, error: null }).text).toBe(
      "The verifier produced no result. It counts as a failure.",
    );
  });

  it("lists checks with no result last, as counted failed", () => {
    const run: Run = { ...fail, checks: { ...fail.checks, recon_report: null } };
    const label = results.catalog.checks.find((c) => c.key === "recon_report")!.label;
    expect(runLede(results, run).endsWith(`No result, counted as failed: ${label}.`)).toBe(true);
  });

  it("states the task's own vendor and row counts from its footings", () => {
    const task = {
      ...results.tasks[0],
      currencies: ["EUR", "JPY"],
      defects: ["orphans"],
      footings: [
        {
          key: "open_items",
          total: { key: "legacy_rows", label: "", value: 12 },
          lines: [{ key: "loaded", label: "", sign: 1, value: 12 }],
        },
        {
          key: "vendors",
          total: { key: "business_partners", label: "", value: 5 },
          lines: [
            { key: "legacy_records", label: "", sign: 1, value: 7 },
            { key: "merged", label: "", sign: -1, value: 2 },
          ],
        },
      ],
    } as Task;
    expect(taskLede(results, task)).toBe(
      `7 vendor records and 12 open-item rows in EUR and JPY. 1 of the ${results.catalog.defects.length} defect types are seeded.`,
    );
  });
});
