import raw from "../../data/results.json";
import type { Results, Run, Task } from "./types";

/** Produced by `cutoverbench export` from Harbor job folders. Never contains the answer key. */
export const results = raw as unknown as Results;

export const REPO_URL = "https://github.com/FiSSel72/cutoverbench";

export function getTask(id: string): Task | undefined {
  return results.tasks.find((t) => t.id === id);
}

export function getRun(id: string): Run | undefined {
  return results.runs.find((r) => r.id === id);
}

export function runsForTask(id: string): Run[] {
  return results.runs.filter((r) => r.task === id);
}
