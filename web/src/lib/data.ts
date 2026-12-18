import raw from "../../data/results.json";
import { parseResults } from "./schema";
import type { Agent, Check, Defect, Family, Run, Task } from "./types";

/**
 * Produced by `cutoverbench export` from Harbor job folders, and validated here
 * at import time so a bad file fails the build. Holds no row-level answer-key values.
 */
export const results = parseResults(raw);

export const REPO_URL = "https://github.com/FiSSel72/cutoverbench";

const index = <T, K>(xs: T[], key: (x: T) => K) => new Map(xs.map((x) => [key(x), x]));

const tasks = index(results.tasks, (t) => t.id);
const runs = index(results.runs, (r) => r.id);
const agents = index(results.agents, (a) => a.key);
const checks = index(results.catalog.checks, (c) => c.key);
const defects = index(results.catalog.defects, (d) => d.key);
const families = index(results.catalog.families, (f) => f.key);

export const taskById = (id: string): Task | undefined => tasks.get(id);
export const runById = (id: string): Run | undefined => runs.get(id);
export const agentByKey = (key: string): Agent | undefined => agents.get(key);
export const checkByKey = (key: string): Check | undefined => checks.get(key);
export const defectByKey = (key: string): Defect | undefined => defects.get(key);
export const familyOf = (task: Pick<Task, "family">): Family => families.get(task.family)!;

export function runsOf({ task, agent }: { task?: string; agent?: string }): Run[] {
  return results.runs.filter((r) => (!task || r.task === task) && (!agent || r.agent_key === agent));
}

/** Every check key, in verifier order, family by family, each once. */
export const ALL_CHECKS: string[] = [...new Set(results.catalog.families.flatMap((f) => f.checks))];

/**
 * Site copy for the reward rule, true however many task families there are. With one check count:
 * "9 checks", "all 9 checks", "all 9 checks pass"; otherwise wording that names no number.
 */
export function checksCopy(families: { checks: string[] }[]) {
  const sizes = new Set(families.map((f) => f.checks.length));
  const n = families[0]?.checks.length ?? 0;
  return sizes.size === 1
    ? { checks: `${n} checks`, every: `all ${n} checks`, pass: `all ${n} checks pass` }
    : {
        checks: "a fixed set of checks for each task",
        every: "every check for its task",
        pass: "every check for its task passes",
      };
}

const COPY = checksCopy(results.catalog.families);
/** "9 checks" */
export const CHECKS_TEXT: string = COPY.checks;
/** "all 9 checks": reads after "means … passed". */
export const EVERY_CHECK_TEXT: string = COPY.every;
/** A whole clause with its verb, so singular and plural agree: "all 9 checks pass". */
export const CHECKS_PASS_TEXT: string = COPY.pass;

export function footingValue(task: Pick<Task, "footings">, key: string): number | undefined {
  for (const f of task.footings) {
    if (f.total.key === key) return f.total.value;
    const line = f.lines.find((l) => l.key === key);
    if (line) return line.value;
  }
  return undefined;
}
