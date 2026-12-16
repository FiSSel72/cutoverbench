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

export function shortTask(id: string): string {
  return id.replace("ap-vendor-cutover-", "");
}

export function agentLabel(agent: string, model: string | null): string {
  return model ? `${agent} (${model})` : agent;
}
