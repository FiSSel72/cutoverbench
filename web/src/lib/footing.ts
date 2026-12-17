/** A footing ties when the signed lines add up to the total; no line is ever derived as a remainder. */
import type { Footing } from "./types";

export function footingSum(f: Footing): number {
  return f.lines.reduce((a, l) => a + l.sign * l.value, 0);
}

export function footingTies(f: Footing): boolean {
  return footingSum(f) === f.total.value;
}
