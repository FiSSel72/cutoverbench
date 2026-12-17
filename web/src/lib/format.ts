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
export function costText(cost: number | null, agent: { model: string | null; serving: { access: string } | null }): string {
  if (agent.model === null) return "none (scripted agent)";
  if (agent.serving?.access === "self-hosted") return "self-hosted, not priced";
  return cost === null ? "not priced" : usd(cost);
}
