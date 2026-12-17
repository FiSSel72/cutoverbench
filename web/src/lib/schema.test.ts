import { describe, expect, it } from "vitest";
import raw from "../../data/results.json";
import { parseResults, ResultsError } from "./schema";

/* eslint-disable @typescript-eslint/no-explicit-any -- tests mutate untyped JSON on purpose */
type Doc = Record<string, any>;
const fresh = () => structuredClone(raw) as unknown as Doc;

function rejects(mutate: (d: Doc) => void, path: string) {
  const d = fresh();
  mutate(d);
  try {
    parseResults(d);
  } catch (e) {
    expect(e).toBeInstanceOf(ResultsError);
    expect((e as ResultsError).path).toBe(path);
    return;
  }
  throw new Error(`expected a ResultsError at ${path}`);
}

describe("parseResults", () => {
  it("accepts the committed export", () => {
    const r = parseResults(fresh());
    expect(r.schema_version).toBe(1);
    expect(r.runs.length).toBeGreaterThan(0);
  });

  it("rejects another schema version", () => rejects((d) => (d.schema_version = 2), "$.schema_version"));

  it("rejects a footing that does not tie out", () =>
    rejects((d) => (d.tasks[0].footings[0].lines[0].value += 1), "$.tasks[0].footings[0].total"));

  it("rejects a run for an unknown task", () => rejects((d) => (d.runs[0].task = "nope"), "$.runs[0].task"));

  it("rejects a run for an unknown agent", () => rejects((d) => (d.runs[0].agent_key = "ghost"), "$.runs[0].agent_key"));

  it("rejects a reward of 1 with a failed check", () =>
    rejects((d) => {
      const r = d.runs.find((x: any) => x.reward === 1);
      r.checks.schema = 0;
      d.runs = [r];
    }, "$.runs[0].reward"));

  it("rejects a run missing one of the family's checks", () =>
    rejects((d) => delete d.runs[0].checks.recon_report, "$.runs[0].checks"));

  it("rejects a share outside 0..1", () =>
    rejects((d) => (d.runs[0].metrics.item_accuracy = 1.5), "$.runs[0].metrics.item_accuracy"));

  it("rejects a task defect missing from the catalog", () =>
    rejects((d) => d.tasks[0].defects.push("made_up"), `$.tasks[0].defects[${raw.tasks[0].defects.length}]`));

  it("rejects a showcase that shares a seed with a graded task", () =>
    rejects((d) => (d.showcase.seed = d.tasks[0].seed), "$.showcase.seed"));

  it("rejects a graded showcase", () => rejects((d) => (d.showcase.graded = true), "$.showcase.graded"));

  it("needs a ceiling calibration agent", () =>
    rejects((d) => (d.agents = d.agents.filter((a: any) => a.calibration_role !== "ceiling")), "$.agents"));
});

describe("parseResults, stricter checks", () => {
  it("rejects a footing sign given as a string", () =>
    rejects((d) => (d.tasks[0].footings[0].lines[0].sign = "1"), "$.tasks[0].footings[0].lines[0].sign"));

  it("rejects a run whose model differs from its agent record", () =>
    rejects((d) => (d.runs[0].model = "some-model"), "$.runs[0].agent"));

  it("rejects a self-test row whose verdict disagrees with its rewards", () =>
    rejects((d) => (d.selftest.rows[0].passed = !d.selftest.rows[0].passed), "$.selftest.rows[0].passed"));

  it("rejects a self-test range outside 0..1", () =>
    rejects((d) => (d.selftest.rows[0].checks_passed.max = 2), "$.selftest.rows[0].checks_passed"));
});
