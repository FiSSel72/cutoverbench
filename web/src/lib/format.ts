import type { AllTrialsPass, Cost, Diagnostic } from "./stats";

export function pct(x: number | null | undefined, digits = 0): string {
  if (x === null || x === undefined || Number.isNaN(x)) return "n/a";
  return `${(x * 100).toFixed(digits)}%`;
}

export function secs(x: number | null | undefined): string {
  if (x === null || x === undefined) return "n/a";
  return x < 60 ? `${x.toFixed(1)} s` : `${Math.floor(x / 60)} min ${Math.round(x % 60)} s`;
}

export function usd(x: number | null | undefined): string {
  if (x === null || x === undefined) return "none";
  return `$${x.toFixed(2)}`;
}

/** A run's model cost in words: scripted agents call no model, and a missing price is not $0. */
export function costText(
  cost: number | null,
  agent: { model: string | null; serving: { access: string } | null },
): string {
  if (agent.model === null) return "none (scripted agent)";
  if (agent.serving?.access === "self-hosted") return "self-hosted, not priced";
  return cost === null ? "not priced" : usd(cost);
}

/** The cost column of the results table (architecture §5). */
/** The cost cell: a short main line, and the detail on a quieter second line so the column stays narrow. */
export function costCell(c: Cost): { text: string; note?: string } {
  switch (c.kind) {
    case "scripted":
      return { text: "scripted, no cost" };
    case "self-hosted": {
      const usage = [
        c.tokensIn === null ? null : `${Math.round(c.tokensIn / 1000)}k tokens in`,
        c.agentSec === null ? null : `${secs(c.agentSec)} agent time`,
      ].filter(Boolean);
      return usage.length
        ? { text: "self-hosted, not priced", note: `${usage.join(", ")} a run` }
        : { text: "self-hosted, not priced" };
    }
    case "not-reported":
      return { text: "not reported" };
    case "priced":
      return { text: usd(c.total), note: `${usd(c.perRun)} a run${c.m < c.n ? `, ${c.m} of ${c.n} runs priced` : ""}` };
  }
}

/** A diagnostic mean, and a visible note when it covers fewer runs than the cell (§15 decision 5). */
export function diagnosticCell(d: Diagnostic | undefined, digits = 1): { text: string; note?: string } {
  if (!d || d.mean === null) return { text: "n/a" };
  return { text: pct(d.mean, digits), note: d.m < d.n ? `over ${d.m} of ${d.n} runs` : undefined };
}

/** A 95% interval as whole percentages, e.g. "82–100%". */
export function intervalText(interval: [number, number] | null): string {
  if (!interval) return "n/a";
  return `${Math.round(interval[0] * 100)}–${Math.round(interval[1] * 100)}%`;
}

/** The "all trials pass" cell (architecture §5). */
export function allTrialsText(a: AllTrialsPass): string {
  switch (a.kind) {
    case "value":
      return `${a.passed}/${a.tasks} tasks`;
    case "single":
      return "1 trial per task";
    case "uneven":
      return "uneven trials";
    case "none":
      return "n/a";
  }
}

/** Column header: "All 3 trials pass" when every agent ran the same number of trials, else "All trials pass". */
export function allTrialsHeader(cells: AllTrialsPass[]): string {
  const counts = new Set(cells.flatMap((a) => (a.kind === "value" ? [a.trials] : [])));
  return counts.size === 1 && cells.every((a) => a.kind === "value")
    ? `All ${[...counts][0]} trials pass`
    : "All trials pass";
}

/** A number of whole units with thousands separators, from minor units and the currency's decimals. */
export function amountText(minor: number, decimals: number): string {
  return (minor / 10 ** decimals).toLocaleString("en-US", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}

/** "A", "A and B", "A, B and C". */
export function listText(xs: string[]): string {
  return xs.length <= 2 ? xs.join(" and ") : `${xs.slice(0, -1).join(", ")} and ${xs.at(-1)}`;
}

/** Distinct rewards a self-test strategy scored across tasks and repeats, e.g. "1" or "0, 1". */
export function rewardsText(rewards: number[]): string {
  return [...new Set(rewards)].sort((a, b) => a - b).join(", ");
}

/** A share range as whole percentages, e.g. "89%", or "78–89%" when tasks differ. */
export function shareRange({ min, max }: { min: number; max: number }): string {
  const p = (x: number) => Math.round(x * 100);
  return p(min) === p(max) ? `${p(min)}%` : `${p(min)}–${p(max)}%`;
}
