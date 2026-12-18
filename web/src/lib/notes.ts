/** Run verdicts and failed-check notes (architecture §5). Pure; the words are here so they are tested. */
import { isErrored } from "./stats";
import { listText } from "./format";
import type { Results, Run } from "./types";

export type Verdict =
  | { kind: "reconciled"; total: number; text: string }
  | { kind: "errored"; total: number; text: string }
  | { kind: "failed"; total: number; failed: number; text: string };

function familyChecks(results: Results, run: Run): string[] {
  const task = results.tasks.find((t) => t.id === run.task)!;
  return results.catalog.families.find((f) => f.key === task.family)!.checks;
}

export function runVerdict(results: Results, run: Run): Verdict {
  const checks = familyChecks(results, run);
  const total = checks.length;
  if (isErrored(run)) {
    const type = run.error?.type ?? "NoVerifierResult";
    const what = type === "NoVerifierResult" ? "The verifier produced no result." : `The run errored (${type}).`;
    return { kind: "errored", total, text: `${what} It counts as a failure.` };
  }
  if (run.reward === 1) return { kind: "reconciled", total, text: `All ${total} checks passed.` };
  const failed = checks.filter((c) => run.checks[c] !== 1).length;
  return { kind: "failed", total, failed, text: `${failed} of ${total} checks failed.` };
}

function share(x: number): string {
  return `${(x * 100).toFixed(1)}%`;
}

/**
 * For a failed check: the defects in this task that it targets, and one sentence from
 * its metrics. Bespoke wording for known cases, else "Label: value". Nothing else.
 */
export function checkNote(results: Results, run: Run, check: string): { targets: string[]; metric: string | null } | null {
  if (run.checks[check] === 1) return null;
  const task = results.tasks.find((t) => t.id === run.task)!;
  const targets = results.catalog.defects
    .filter((d) => d.checks.includes(check) && task.defects.includes(d.key))
    .map((d) => d.key)
    .sort();
  const spec = results.catalog.checks.find((c) => c.key === check);
  const sentences: string[] = [];
  for (const key of spec?.metrics ?? []) {
    const value = run.metrics[key];
    if (value === null || value === undefined) continue;
    if (key === "dedup_pair_recall" && value === 0) {
      sentences.push("No duplicate pairs merged: every duplicate supplier would be migrated twice.");
      continue;
    }
    const label = results.catalog.metrics.find((m) => m.key === key)?.label ?? key;
    sentences.push(`${label}: ${share(value)}.`);
  }
  return { targets, metric: sentences.length ? sentences.join(" ") : null };
}

/**
 * The run page's lede: which checks passed, failed or never ran, in verifier order.
 * Built from the run's check results only, never from what the agent might have meant.
 */
export function runLede(results: Results, run: Run): string {
  const label = (key: string) => results.catalog.checks.find((c) => c.key === key)?.label ?? key;
  const checks = familyChecks(results, run);
  const groups: [string, string[]][] = [
    ["Passed", checks.filter((c) => run.checks[c] === 1)],
    ["Failed", checks.filter((c) => run.checks[c] === 0)],
    ["Not run", checks.filter((c) => run.checks[c] !== 0 && run.checks[c] !== 1)],
  ];
  return groups
    .filter(([, keys]) => keys.length > 0)
    .map(([head, keys]) => `${head}: ${listText(keys.map(label))}.`)
    .join(" ");
}
