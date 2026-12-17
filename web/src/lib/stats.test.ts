import { describe, expect, it } from "vitest";
import { CHECKS as FAMILY_CHECKS, results } from "./data";
import { defectCatch, leaderboard, passedChecks } from "./stats";
import type { Defect, Run, Task } from "./types";

const CHECKS = ["a", "b", "c"];

function run(over: Partial<Run>): Run {
  return {
    id: Math.random().toString(36),
    trial: "t",
    job: "j",
    task: "t1",
    agent_key: "x",
    agent: "x",
    agent_version: null,
    model: null,
    reward: 0,
    checks: { a: 0, b: 0, c: 0 },
    metrics: { checks_passed: 0 },
    cost_usd: null,
    tokens_in: null,
    tokens_out: null,
    tokens_cached: null,
    duration_sec: 1,
    agent_sec: 1,
    started_at: null,
    task_checksum: null,
    error: null,
    conditions: { agent_egress: null, verifier_network: null },
    ...over,
  };
}

describe("leaderboard", () => {
  it("ranks by solve rate, then by checks passed", () => {
    const rows = leaderboard(
      [
        run({ agent_key: "low", metrics: { checks_passed: 1 / 3 } }),
        run({ agent_key: "mid", metrics: { checks_passed: 2 / 3 } }),
        run({ agent_key: "top", reward: 1, checks: { a: 1, b: 1, c: 1 }, metrics: { checks_passed: 1 } }),
      ],
      CHECKS,
    );
    expect(rows.map((r) => r.key)).toEqual(["top", "mid", "low"]);
  });

  it("counts errored runs as failures, not as missing", () => {
    const [row] = leaderboard(
      [run({ reward: 1, checks: { a: 1, b: 1, c: 1 } }), run({ reward: null, error: { type: "AgentTimeoutError", message: null } })],
      CHECKS,
    );
    expect(row.runs).toBe(2);
    expect(row.solveRate).toBe(0.5);
    expect(row.errors).toBe(1);
    expect(row.checkRates.a).toBe(0.5);
  });

  it("keeps the same agent with different models apart and sums cost", () => {
    const rows = leaderboard(
      [
        run({ agent_key: "claude-code--m1", model: "m1", cost_usd: 0.5 }),
        run({ agent_key: "claude-code--m1", model: "m1", cost_usd: 0.25 }),
        run({ agent_key: "claude-code--m2", model: "m2" }),
      ],
      CHECKS,
    );
    expect(rows).toHaveLength(2);
    expect(rows.find((r) => r.model === "m1")?.costUsd).toBe(0.75);
    expect(rows.find((r) => r.model === "m2")?.costUsd).toBeNull();
  });
});

describe("defectCatch", () => {
  const tasks = [{ id: "t1", defects: ["d"] }, { id: "t2", defects: [] }] as unknown as Task[];
  const defect: Defect = { key: "d", label: "D", checks: ["a", "b"], looks_like: "", naive_does: "" };

  it("only counts runs on tasks that contain the defect, and needs every targeting check", () => {
    const runs = [
      run({ task: "t1", checks: { a: 1, b: 1, c: 0 } }),
      run({ task: "t1", checks: { a: 1, b: 0, c: 1 } }),
      run({ task: "t2", checks: { a: 1, b: 1, c: 1 } }),
    ];
    expect(defectCatch(defect, tasks, runs)).toEqual({ caught: 1, total: 2 });
  });
});

describe("exported results", () => {
  it("are internally consistent", () => {
    const taskIds = new Set(results.tasks.map((t) => t.id));
    const defectKeys = new Set(results.catalog.defects.map((d) => d.key));
    expect(FAMILY_CHECKS).toHaveLength(9);
    for (const t of results.tasks) for (const d of t.defects) expect(defectKeys.has(d)).toBe(true);
    for (const r of results.runs) {
      expect(taskIds.has(r.task)).toBe(true);
      if (r.reward === 1) expect(passedChecks(r, FAMILY_CHECKS)).toBe(9);
    }
  });

  it("calibrate the grader: oracle always reconciles, nop never does", () => {
    const rows = leaderboard(results.runs, FAMILY_CHECKS);
    const oracle = rows.find((r) => r.key === "oracle");
    const nop = rows.find((r) => r.key === "nop");
    if (oracle) expect(oracle.solveRate).toBe(1);
    if (nop) expect(nop.solveRate).toBe(0);
  });
});
