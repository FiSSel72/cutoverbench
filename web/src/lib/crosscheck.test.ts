/**
 * Every derived figure, computed here in TypeScript, against scripts/crosscheck.py's
 * independent Python implementation of architecture §5 (ADR-0005), at 1e-9 relative.
 */
import { describe, expect, it } from "vitest";
import real from "../../data/results.json";
import expected from "../../tests/fixtures/expected.json";
import synthetic from "../../tests/fixtures/results.synthetic.json";
import { checkCell, defectCell, taskCell } from "./matrices";
import { footingSum } from "./footing";
import { checkNote, runVerdict } from "./notes";
import { parseResults } from "./schema";
import { leaderboard, leaderboardRows } from "./stats";
import type { Results } from "./types";

function figures(results: Results) {
  const board = leaderboard(results);
  const rows = leaderboardRows(board);
  const scope = new Set(board.taskIds);
  const checks = [...new Set(results.catalog.families.flatMap((f) => f.checks))];
  return {
    footings: Object.fromEntries(
      results.tasks.map((t) => [
        t.id,
        Object.fromEntries(t.footings.map((f) => [f.key, [footingSum(f), f.total.value]])),
      ]),
    ),
    checkNotes: Object.fromEntries(
      results.runs.map((r) => {
        const task = results.tasks.find((t) => t.id === r.task)!;
        const family = results.catalog.families.find((f) => f.key === task.family)!;
        const failed = family.checks.filter((c) => r.checks[c] !== 1);
        return [r.id, Object.fromEntries(failed.map((c) => [c, checkNote(results, r, c)!.targets]))];
      }),
    ),
    leaderboard: {
      scope: board.scope,
      taskIds: board.taskIds,
      order: rows.map((r) => r.agent.key),
      rows: Object.fromEntries(rows.map(({ agent, ...r }) => [agent.key, { ...r }])),
    },
    checkCells: Object.fromEntries(
      rows.map((r) => [
        r.agent.key,
        Object.fromEntries(
          checks.map((c) => {
            const { k, n } = checkCell(results, r.agent.key, c, scope);
            return [c, [k, n]];
          }),
        ),
      ]),
    ),
    defectCells: Object.fromEntries(
      rows.map((r) => [
        r.agent.key,
        Object.fromEntries(
          results.catalog.defects.map((d) => {
            const { k, n } = defectCell(results, r.agent.key, d.key, scope);
            return [d.key, [k, n]];
          }),
        ),
      ]),
    ),
    taskCells: Object.fromEntries(
      results.agents.map((a) => [
        a.key,
        Object.fromEntries(
          results.tasks.map((t) => {
            const c = taskCell(results, a.key, t.id);
            return [t.id, { k: c.k, n: c.n, gates: c.gates.map((g) => g.passed) }];
          }),
        ),
      ]),
    ),
    verdicts: Object.fromEntries(
      results.runs.map((r) => {
        const v: Record<string, unknown> = { ...runVerdict(results, r) };
        delete v.text; // words are tested separately; the cross-check compares numbers
        return [r.id, v];
      }),
    ),
  };
}

/** Deep equality, numbers within 1e-9 relative. Reports the first path that differs. */
function close(a: unknown, b: unknown, path = "$"): string | null {
  if (typeof a === "number" && typeof b === "number") {
    return Math.abs(a - b) <= 1e-9 * Math.max(1, Math.abs(a), Math.abs(b)) ? null : `${path}: ${a} != ${b}`;
  }
  if (Array.isArray(a) && Array.isArray(b)) {
    if (a.length !== b.length) return `${path}: length ${a.length} != ${b.length}`;
    for (let i = 0; i < a.length; i++) {
      const d = close(a[i], b[i], `${path}[${i}]`);
      if (d) return d;
    }
    return null;
  }
  if (a && b && typeof a === "object" && typeof b === "object") {
    const ka = Object.keys(a).sort();
    const kb = Object.keys(b).sort();
    if (ka.join() !== kb.join()) return `${path}: keys ${ka.join()} != ${kb.join()}`;
    for (const k of ka) {
      const d = close((a as Record<string, unknown>)[k], (b as Record<string, unknown>)[k], `${path}.${k}`);
      if (d) return d;
    }
    return null;
  }
  return a === b ? null : `${path}: ${JSON.stringify(a)} != ${JSON.stringify(b)}`;
}

describe("derived figures agree with the independent Python cross-check", () => {
  for (const [name, raw] of [
    ["results", real],
    ["synthetic", synthetic],
  ] as const) {
    it(`for ${name}`, () => {
      const got = JSON.parse(JSON.stringify(figures(parseResults(raw))));
      expect(close(got, (expected as Record<string, unknown>)[name])).toBeNull();
    });
  }

  it("the synthetic fixture covers the awkward cases", () => {
    const board = leaderboard(parseResults(synthetic));
    expect(board.scope).toBe("heldout");
    const kinds = new Set(board.ranked.map((r) => r.cost.kind));
    expect([...kinds].sort()).toEqual(["not-reported", "priced", "self-hosted"]);
    const pass = new Set(board.ranked.map((r) => r.allTrialsPass.kind));
    expect([...pass].sort()).toEqual(["single", "uneven", "value"]);
    expect(board.ranked.some((r) => r.errored > 0)).toBe(true);
    // an errored run the verifier still passed is not reconciled
    const results = parseResults(synthetic);
    const errorPass = results.runs.find((r) => r.reward === 1 && r.error !== null)!;
    expect(runVerdict(results, errorPass).kind).toBe("errored");
    // calibration bands: the floor scores no better than the partial agent
    const [partial, floor] = board.below;
    expect(floor.checksPassed).toBeLessThan(partial.checksPassed);
    // names that differ only in case sort by code point, not by locale
    expect(board.ranked.slice(-2).map((r) => r.agent.display_name)).toEqual([
      "Tool F, Example Twin",
      "tool f, Example Twin",
    ]);
  });
});
