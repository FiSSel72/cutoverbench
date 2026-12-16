import type { Defect, Run, Task } from "./types";

export interface AgentRow {
  key: string;
  agent: string;
  model: string | null;
  runs: number;
  tasks: number;
  solved: number;
  errors: number;
  solveRate: number;
  meanChecks: number;
  itemAccuracy: number | null;
  hiddenAccuracy: number | null;
  checkRates: Record<string, number>;
  costUsd: number | null;
}

export function agentKey(r: Pick<Run, "agent" | "model">): string {
  return r.model ? `${r.agent}/${r.model}` : r.agent;
}

function mean(xs: number[]): number | null {
  return xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null;
}

function defined(xs: (number | null | undefined)[]): number[] {
  return xs.filter((x): x is number => x !== null && x !== undefined);
}

/** One row per agent (and model). Errored runs count as failed, never skipped. */
export function leaderboard(runs: Run[], checks: string[]): AgentRow[] {
  const groups = new Map<string, Run[]>();
  for (const r of runs) {
    const k = agentKey(r);
    const g = groups.get(k);
    if (g) g.push(r);
    else groups.set(k, [r]);
  }
  const rows: AgentRow[] = [...groups.entries()].map(([key, rs]) => {
    const solved = rs.filter((r) => r.reward === 1).length;
    const costs = defined(rs.map((r) => r.cost_usd));
    return {
      key,
      agent: rs[0].agent,
      model: rs[0].model,
      runs: rs.length,
      tasks: new Set(rs.map((r) => r.task)).size,
      solved,
      errors: rs.filter((r) => r.error || r.reward === null).length,
      solveRate: solved / rs.length,
      meanChecks: mean(rs.map((r) => r.metrics.checks_passed ?? 0)) ?? 0,
      itemAccuracy: mean(defined(rs.map((r) => r.metrics.item_accuracy))),
      hiddenAccuracy: mean(defined(rs.map((r) => r.metrics["hidden.item_accuracy"]))),
      checkRates: Object.fromEntries(checks.map((c) => [c, mean(rs.map((r) => r.checks[c] ?? 0)) ?? 0])),
      costUsd: costs.length ? costs.reduce((a, b) => a + b, 0) : null,
    };
  });
  return rows.sort(
    (a, b) => b.solveRate - a.solveRate || b.meanChecks - a.meanChecks || a.key.localeCompare(b.key),
  );
}

/** A defect counts as caught in a run when every check that targets it passed. */
export function defectCatch(defect: Defect, tasks: Task[], runs: Run[]): { caught: number; total: number } {
  const withDefect = new Set(tasks.filter((t) => t.defects.includes(defect.key)).map((t) => t.id));
  const relevant = runs.filter((r) => withDefect.has(r.task));
  const caught = relevant.filter((r) => defect.checks.every((c) => r.checks[c] === 1)).length;
  return { caught, total: relevant.length };
}

export function passedChecks(run: Run, checks: string[]): number {
  return checks.filter((c) => run.checks[c] === 1).length;
}
