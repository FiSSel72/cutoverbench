/** Agent-by-check, agent-by-defect and agent-by-task cells (architecture §5). Pure. */
import type { Cell } from "./marks";
import { isReconciled } from "./stats";
import type { Results, Run } from "./types";

function agentRuns(results: Results, agentKey: string, taskIds?: Set<string>): Run[] {
  return results.runs.filter((r) => r.agent_key === agentKey && (!taskIds || taskIds.has(r.task)));
}

/** n: the agent's runs on tasks whose family has the check; k: those where it passed. */
export function checkCell(results: Results, agentKey: string, check: string, taskIds?: Set<string>): Cell {
  const families = new Set(results.catalog.families.filter((f) => f.checks.includes(check)).map((f) => f.key));
  const tasks = new Set(results.tasks.filter((t) => families.has(t.family)).map((t) => t.id));
  const runs = agentRuns(results, agentKey, taskIds).filter((r) => tasks.has(r.task));
  return { k: runs.filter((r) => r.checks[check] === 1).length, n: runs.length };
}

/** Over the agent's runs on tasks seeded with the defect: k = runs where every targeting check passed. */
export function defectCell(results: Results, agentKey: string, defectKey: string, taskIds?: Set<string>): Cell {
  const defect = results.catalog.defects.find((d) => d.key === defectKey);
  if (!defect) throw new Error(`unknown defect ${defectKey}`);
  const tasks = new Set(results.tasks.filter((t) => t.defects.includes(defectKey)).map((t) => t.id));
  const runs = agentRuns(results, agentKey, taskIds).filter((r) => tasks.has(r.task));
  return { k: runs.filter((r) => defect.checks.every((c) => r.checks[c] === 1)).length, n: runs.length };
}

export interface TaskCell extends Cell {
  /** Per family check, in verifier order: passed on every run of the cell (false when there are none). */
  gates: { check: string; passed: boolean }[];
}

/** k/n reconciled for one agent on one task, plus the gate strip. */
export function taskCell(results: Results, agentKey: string, taskId: string): TaskCell {
  const task = results.tasks.find((t) => t.id === taskId);
  if (!task) throw new Error(`unknown task ${taskId}`);
  const family = results.catalog.families.find((f) => f.key === task.family)!;
  const runs = agentRuns(results, agentKey).filter((r) => r.task === taskId);
  return {
    k: runs.filter(isReconciled).length,
    n: runs.length,
    gates: family.checks.map((check) => ({
      check,
      passed: runs.length > 0 && runs.every((r) => r.checks[check] === 1),
    })),
  };
}
