/** Which tickmark a k-of-n result gets. Shape, colour and text always travel together. */
export type TickKind = "pass" | "fail" | "partial" | "error" | "none";

export interface Cell {
  k: number;
  n: number;
}

export function tickKind({ k, n }: Cell): TickKind {
  if (n === 0) return "none";
  if (k === n) return "pass";
  if (k === 0) return "fail";
  return "partial";
}

/** Words for screen readers, so a mark is never colour or shape alone. */
export function tickWords({ k, n }: Cell): string {
  const kind = tickKind({ k, n });
  if (kind === "none") return "not run";
  if (kind === "pass") return "all passed";
  if (kind === "fail") return "none passed";
  return `passed in ${k} of ${n}`;
}
