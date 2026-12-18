/** Run verdicts and failed-check notes (architecture §5). Pure; the words are here so they are tested. */
import { isErrored } from "./stats";
import { listText } from "./format";
import type { Results, Run, Task } from "./types";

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

/** Why a metric is hidden though the run reported it, or null when it is shown. */
export function metricGap(run: Run, key: string): string | null {
  // the verifier scores precision 1.0 when nothing was merged: no pair was predicted, so it says nothing
  if (key === "dedup_pair_precision" && run.metrics.dedup_pair_precision === 1 && run.metrics.dedup_pair_recall === 0)
    return "No pairs were merged, so precision is not defined.";
  return null;
}

/** A run's metric as the site shows it: null when missing or when it would mislead (see metricGap). */
export function shownMetric(run: Run, key: string): number | null {
  const value = run.metrics[key];
  if (value === null || value === undefined || metricGap(run, key)) return null;
  return value;
}

/**
 * For a failed check: the defects in this task that it targets, and one sentence from
 * its metrics. Bespoke wording for known cases, else "Label: value". Nothing else.
 */
export function checkNote(
  results: Results,
  run: Run,
  check: string,
): { targets: string[]; metric: string | null } | null {
  if (run.checks[check] === 1) return null;
  const task = results.tasks.find((t) => t.id === run.task)!;
  // register order, the same order as the defects page
  const targets = results.catalog.defects
    .filter((d) => d.checks.includes(check) && task.defects.includes(d.key))
    .map((d) => d.key);
  const spec = results.catalog.checks.find((c) => c.key === check);
  const sentences: string[] = [];
  for (const key of spec?.metrics ?? []) {
    const value = shownMetric(run, key);
    if (value === null) continue;
    if (key === "dedup_pair_recall" && value === 0) {
      sentences.push("No duplicate pairs merged: pair recall 0.0%.");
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
    ["No result, counted as failed", checks.filter((c) => run.checks[c] !== 0 && run.checks[c] !== 1)],
  ];
  if (groups[2][1].length === checks.length)
    return `No check produced a result${isErrored(run) ? " because the run errored" : ""}; all ${checks.length} count as failed.`;
  return groups
    .filter(([, keys]) => keys.length > 0)
    .map(([head, keys]) => `${head}: ${listText(keys.map(label))}.`)
    .join(" ");
}

/** A task page's lede, from the task's own footing, currencies and defects: never from its tier's note. */
export function taskLede(results: Results, task: Task): string {
  const count = (key: string) => {
    for (const f of task.footings) {
      if (f.total.key === key) return f.total.value;
      const line = f.lines.find((l) => l.key === key);
      if (line) return line.value;
    }
    return null;
  };
  const vendors = count("legacy_records");
  const rows = count("legacy_rows");
  const sizes = [
    vendors === null ? null : `${vendors} vendor records`,
    rows === null ? null : `${rows} open-item rows`,
  ].filter((x): x is string => x !== null);
  const total = results.catalog.defects.length;
  const n = task.defects.length;
  return [
    sizes.length ? `${listText(sizes)} in ${listText(task.currencies)}.` : `Amounts in ${listText(task.currencies)}.`,
    n === total ? `All ${total} defect types are seeded.` : `${n} of the ${total} defect types are seeded.`,
  ].join(" ");
}
