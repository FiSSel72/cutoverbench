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
