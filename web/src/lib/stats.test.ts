import { describe, expect, it } from "vitest";
import { results } from "./data";
import { costCell, diagnosticCell } from "./format";
import { runVerdict, checkNote } from "./notes";
import { allTrialsPass, isErrored, leaderboard, wilson } from "./stats";
import type { Run } from "./types";

function run(over: Partial<Run>): Run {
  return { ...results.runs[0], id: Math.random().toString(36), ...over };
}

describe("wilson", () => {
  it("matches a textbook value", () => {
    const [lo, hi] = wilson(5, 10)!;
    expect(lo).toBeCloseTo(0.2366, 4);
    expect(hi).toBeCloseTo(0.7634, 4);
  });
  it("stays inside [0, 1] at the edges", () => {
    expect(wilson(0, 3)![0]).toBe(0);
    expect(wilson(3, 3)![1]).toBe(1);
  });
  it("has no interval without runs", () => expect(wilson(0, 0)).toBeNull());
});

describe("errored runs", () => {
  it("a run with an error, or no reward, is errored and counts as a failure", () => {
    expect(isErrored(run({ error: { type: "X", message: null } }))).toBe(true);
    expect(isErrored(run({ reward: null, error: null }))).toBe(true);
    expect(isErrored(run({ reward: 0, error: null }))).toBe(false);
  });
});

describe("all trials pass", () => {
  it("says 1 trial per task rather than a number", () =>
    expect(allTrialsPass([run({ task: "a" }), run({ task: "b" })])).toEqual({ kind: "single" }));
  it("refuses uneven trial counts", () =>
    expect(allTrialsPass([run({ task: "a" }), run({ task: "a" }), run({ task: "b" })])).toEqual({ kind: "uneven" }));
});

describe("the committed results", () => {
  const board = leaderboard(results);
  it("rank no calibration agent and keep the ceiling above the floor", () => {
    expect(board.ranked).toHaveLength(0);
    expect(board.ceiling.map((r) => r.agent.key)).toEqual(["oracle"]);
    expect(board.below.map((r) => r.agent.calibration_role)).toEqual(["partial", "floor"]);
  });
  it("never shows a scripted agent's cost as money", () =>
    expect(costCell(board.ceiling[0].cost)).toEqual({ text: "scripted, no cost" }));
});

describe("copy", () => {
  it("cost cells", () => {
    expect(costCell({ kind: "self-hosted", tokensIn: null, agentSec: null })).toEqual({
      text: "self-hosted, not priced",
    });
    expect(costCell({ kind: "self-hosted", tokensIn: 152_400, agentSec: 141 })).toEqual({
      text: "self-hosted, not priced",
      note: "152k tokens in, 2 min 21 s agent time a run",
    });
    expect(costCell({ kind: "not-reported" })).toEqual({ text: "not reported" });
    expect(costCell({ kind: "priced", total: 1.234, perRun: 0.4113, m: 3, n: 3 })).toEqual({
      text: "$1.23",
      note: "$0.41 a run",
    });
    expect(costCell({ kind: "priced", total: 1.234, perRun: 0.4113, m: 3, n: 4 })).toEqual({
      text: "$1.23",
      note: "$0.41 a run, 3 of 4 runs priced",
    });
  });
  it("diagnostic cells say n/a, and how many runs they cover", () => {
    expect(diagnosticCell({ mean: null, m: 0, n: 3 })).toEqual({ text: "n/a" });
    expect(diagnosticCell({ mean: 0.8444, m: 2, n: 3 })).toEqual({ text: "84.4%", note: "over 2 of 3 runs" });
    expect(diagnosticCell({ mean: 1, m: 3, n: 3 })).toEqual({ text: "100.0%", note: undefined });
  });
  it("verdicts", () => {
    const pass = results.runs.find((r) => r.reward === 1)!;
    const fail = results.runs.find((r) => r.reward === 0)!;
    expect(runVerdict(results, pass).text).toBe("All 9 checks passed.");
    expect(runVerdict(results, fail).text).toMatch(/^\d of 9 checks failed\.$/);
    expect(
      runVerdict(results, { ...fail, reward: null, error: { type: "AgentTimeoutError", message: null } }).text,
    ).toBe("The run errored (AgentTimeoutError). It counts as a failure.");
    expect(
      runVerdict(results, { ...fail, reward: null, error: { type: "NoVerifierResult", message: null } }).text,
    ).toBe("The verifier produced no result. It counts as a failure.");
    expect(runVerdict(results, { ...pass, error: { type: "AgentTimeoutError", message: null } }).kind).toBe("errored");
  });
  it("a failed check names the defects it targets in this task and its metric", () => {
    const fail = results.runs.find((r) => r.reward === 0 && r.checks.dedup_exact === 0)!;
    const note = checkNote(results, { ...fail, metrics: { ...fail.metrics, dedup_pair_recall: 0 } }, "dedup_exact")!;
    expect(note.targets).toContain("fuzzy_duplicates");
    expect(note.metric).toMatch(/^No duplicate pairs merged/);
    expect(
      checkNote(
        results,
        results.runs.find((r) => r.reward === 1)!,
        "dedup_exact",
      ),
    ).toBeNull();
  });
});
