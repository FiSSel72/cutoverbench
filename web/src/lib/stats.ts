/**
 * Every figure on the results page, as pure functions of the parsed results.
 * Definitions: architecture §5. `scripts/crosscheck.py` recomputes them from that
 * table, not from this file, and Vitest compares the two (ADR-0005).
 */
import type { Agent, Results, Run } from "./types";

/** z for a two-sided 95% interval. */
export const Z95 = 1.959963984540054;

/** A run that errored, or whose verifier gave no result. It counts in n as a failure. */
export function isErrored(run: Run): boolean {
  return run.error !== null || run.reward === null;
}

/** Reconciled: reward 1 and no error. A run that errored is a failure even if the verifier still passed it. */
export function isReconciled(run: Run): boolean {
  return run.reward === 1 && !isErrored(run);
}

/** Code-point order, so ranking does not depend on the build machine's locale. */
export function byName(a: string, b: string): number {
  return a < b ? -1 : a > b ? 1 : 0;
}

/** Wilson score interval for k successes in n trials, clamped to [0, 1]; null when n = 0. */
export function wilson(k: number, n: number, z = Z95): [number, number] | null {
  if (n === 0) return null;
  const p = k / n;
  const z2 = z * z;
  const centre = (p + z2 / (2 * n)) / (1 + z2 / n);
  const half = (z / (1 + z2 / n)) * Math.sqrt((p * (1 - p)) / n + z2 / (4 * n * n));
  return [Math.max(0, centre - half), Math.min(1, centre + half)];
}

/** Mean over the runs where the value is present: m of n runs. */
export interface Diagnostic {
  mean: number | null;
  m: number;
  n: number;
}

function diagnostic(values: (number | null | undefined)[]): Diagnostic {
  const present = values.filter((x): x is number => x !== null && x !== undefined);
  return {
    mean: present.length ? present.reduce((a, b) => a + b, 0) / present.length : null,
    m: present.length,
    n: values.length,
  };
}

/**
 * pass^k: tasks on which every run reconciled, when every task has the same number of
 * trials, at least 2. Otherwise says why it is not shown.
 */
export type AllTrialsPass =
  | { kind: "value"; trials: number; tasks: number; passed: number }
  | { kind: "single" }
  | { kind: "uneven" }
  | { kind: "none" };

export function allTrialsPass(runs: Run[]): AllTrialsPass {
  if (runs.length === 0) return { kind: "none" };
  const byTask = new Map<string, Run[]>();
  for (const r of runs) byTask.set(r.task, [...(byTask.get(r.task) ?? []), r]);
  const counts = new Set([...byTask.values()].map((rs) => rs.length));
  if (counts.size > 1) return { kind: "uneven" };
  const trials = [...counts][0];
  if (trials === 1) return { kind: "single" };
  const passed = [...byTask.values()].filter((rs) => rs.every(isReconciled)).length;
  return { kind: "value", trials, tasks: byTask.size, passed };
}

export type Cost =
  | { kind: "scripted" }
  | { kind: "self-hosted"; tokensIn: number | null; agentSec: number | null }
  | { kind: "not-reported" }
  | { kind: "priced"; total: number; perRun: number; m: number; n: number };

export function cost(agent: Agent, runs: Run[]): Cost {
  if (agent.model === null) return { kind: "scripted" };
  if (agent.serving?.access === "self-hosted") {
    return {
      kind: "self-hosted",
      tokensIn: diagnostic(runs.map((r) => r.tokens_in)).mean,
      agentSec: diagnostic(runs.map((r) => r.agent_sec)).mean,
    };
  }
  const priced = runs.map((r) => r.cost_usd).filter((x): x is number => x !== null);
  if (priced.length === 0) return { kind: "not-reported" };
  const total = priced.reduce((a, b) => a + b, 0);
  return { kind: "priced", total, perRun: total / priced.length, m: priced.length, n: runs.length };
}

export interface AgentSummary {
  agent: Agent;
  /** n: all runs in scope, errored included. */
  runs: number;
  /** k: runs with reward 1. */
  reconciled: number;
  errored: number;
  /** T: distinct tasks of those runs. */
  tasks: number;
  rate: number;
  interval: [number, number] | null;
  allTrialsPass: AllTrialsPass;
  /** Mean share of checks passed; an errored run counts as 0. */
  checksPassed: number;
  /** Accuracy diagnostics by metric key, over runs where the metric is present. */
  metrics: Record<string, Diagnostic>;
  cost: Cost;
}

export function summarize(agent: Agent, runs: Run[], metricKeys: string[]): AgentSummary {
  const reconciled = runs.filter(isReconciled).length;
  return {
    agent,
    runs: runs.length,
    reconciled,
    errored: runs.filter(isErrored).length,
    tasks: new Set(runs.map((r) => r.task)).size,
    rate: runs.length ? reconciled / runs.length : 0,
    interval: wilson(reconciled, runs.length),
    allTrialsPass: allTrialsPass(runs),
    checksPassed: runs.length
      ? runs.reduce((a, r) => a + (isErrored(r) ? 0 : (r.metrics.checks_passed ?? 0)), 0) / runs.length
      : 0,
    metrics: Object.fromEntries(
      metricKeys.filter((m) => m !== "checks_passed").map((m) => [m, diagnostic(runs.map((r) => r.metrics[m]))]),
    ),
    cost: cost(agent, runs),
  };
}

export interface Leaderboard {
  /** "heldout" once any held-out task exists: compared agents are ranked only there. */
  scope: "heldout" | "all";
  taskIds: string[];
  ceiling: AgentSummary[];
  /** Compared agents in rank order: rate, then Wilson lower bound, then name. */
  ranked: AgentSummary[];
  /** Calibration bands below the ranking: partial, then floor. */
  below: AgentSummary[];
}

export function leaderboard(results: Results): Leaderboard {
  const heldout = results.tasks.filter((t) => t.split === "heldout");
  const scope = heldout.length ? "heldout" : "all";
  const taskIds = (heldout.length ? heldout : results.tasks).map((t) => t.id);
  const inScope = new Set(taskIds);
  const metricKeys = results.catalog.metrics.map((m) => m.key);
  const rows = results.agents
    .map((a) =>
      summarize(
        a,
        results.runs.filter((r) => r.agent_key === a.key && inScope.has(r.task)),
        metricKeys,
      ),
    )
    .filter((s) => s.runs > 0);
  const band = (role: Agent["calibration_role"]) =>
    rows
      .filter((s) => s.agent.calibration_role === role)
      .sort((a, b) => byName(a.agent.display_name, b.agent.display_name));
  const ranked = rows
    .filter((s) => s.agent.role === "compared")
    .sort(
      (a, b) =>
        b.rate - a.rate ||
        (b.interval?.[0] ?? 0) - (a.interval?.[0] ?? 0) ||
        byName(a.agent.display_name, b.agent.display_name),
    );
  return { scope, taskIds, ceiling: band("ceiling"), ranked, below: [...band("partial"), ...band("floor")] };
}

/** Rows in display order: ceiling band, ranked compared agents, then the lower bands. */
export function leaderboardRows(board: Leaderboard): AgentSummary[] {
  return [...board.ceiling, ...board.ranked, ...board.below];
}

/**
 * Past `limit` compared agents, the table shows the top `top` and puts the rest behind
 * "Show all"; calibration rows always stay visible (design spec §3).
 */
export function splitRanked<T>(ranked: T[], limit = 20, top = 10): { visible: T[]; more: T[] } {
  return ranked.length > limit
    ? { visible: ranked.slice(0, top), more: ranked.slice(top) }
    : { visible: ranked, more: [] };
}

/**
 * Runs in the order the site files them: compared agents by rank, then the calibration
 * agents (ceiling, partial effort, floor), then any agent outside the board by name;
 * within an agent, by start time, then id.
 */
export function fileRuns(board: Leaderboard, runs: Run[]): Run[] {
  const order = [...board.ranked, ...board.ceiling, ...board.below].map((r) => r.agent.key);
  const rank = (key: string) => {
    const i = order.indexOf(key);
    return i === -1 ? order.length : i;
  };
  return [...runs].sort(
    (a, b) =>
      rank(a.agent_key) - rank(b.agent_key) ||
      byName(a.agent_key, b.agent_key) ||
      byName(a.started_at ?? "", b.started_at ?? "") ||
      byName(a.id, b.id),
  );
}

/** Keys of agents whose display names collide when case is ignored: they need their key shown too. */
export function collidingNames(agents: Pick<Agent, "key" | "display_name">[]): Set<string> {
  const count = new Map<string, number>();
  for (const a of agents) count.set(a.display_name.toLowerCase(), (count.get(a.display_name.toLowerCase()) ?? 0) + 1);
  return new Set(agents.filter((a) => count.get(a.display_name.toLowerCase())! > 1).map((a) => a.key));
}
