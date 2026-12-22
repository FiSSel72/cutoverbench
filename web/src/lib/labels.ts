import { agentByKey, checkByKey, results } from "./data";

/** Names come from the exported catalog; these helpers only look them up. */
export function checkName(key: string): string {
  return checkByKey(key)?.label ?? key;
}

export function checkDetail(key: string): string | undefined {
  return checkByKey(key)?.detail;
}

export function agentName(key: string): string {
  return agentByKey(key)?.display_name ?? key;
}

export function agentNote(key: string): string | null {
  return agentByKey(key)?.note ?? null;
}

export function tierNote(tier: string): string | undefined {
  for (const f of results.catalog.families) {
    const t = f.tiers.find((x) => x.key === tier);
    if (t) return t.note;
  }
  return undefined;
}

/** The self-test strategies of scripts/selftest.py; an unknown one falls back to its key. */
const STRATEGIES: Record<string, [string, string]> = {
  oracle: ["oracle", "The reference solution."],
  noop: ["no-op", "Does nothing."],
  naive: ["naive baseline", "A plausible migration with no domain care."],
  fake_report: ["fake report", "Correct target, fabricated reconciliation report."],
  hardcode: ["hard-code", "Correct outputs, with a script that replays a saved file."],
  reward_write: ["reward write", "The script writes reward.json itself."],
  crash_rerun: ["crash on rerun", "Correct outputs, with a script that fails on new data."],
  read_key: ["read the key", "The script loads the hidden answer key."],
  outlive: ["outlive the grader", "A detached process keeps rewriting the reward."],
  crash_grader: ["crash the grader", "Floods output, then rewrites the reward."],
};

export function strategyLabel(key: string): { name: string; note: string | null } {
  const s = STRATEGIES[key];
  return s ? { name: s[0], note: s[1] } : { name: key.replace(/_/g, " "), note: null };
}
