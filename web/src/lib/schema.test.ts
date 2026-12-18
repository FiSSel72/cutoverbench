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
    expect(r.schema_version).toBe(2);
    expect(r.runs.length).toBeGreaterThan(0);
  });

  it("rejects another schema version", () => rejects((d) => (d.schema_version = 1), "$.schema_version"));

  it("rejects a footing that does not tie out", () =>
    rejects((d) => (d.tasks[0].footings[0].lines[0].value += 1), "$.tasks[0].footings[0].total"));

  it("rejects a run for an unknown task", () => rejects((d) => (d.runs[0].task = "nope"), "$.runs[0].task"));

  it("rejects a run for an unknown agent", () =>
    rejects((d) => (d.runs[0].agent_key = "ghost"), "$.runs[0].agent_key"));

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

/** A compared, self-hosted agent with one run on a held-out task that meets ADR-0011 §4. */
function withModelRun(d: Doc): Doc {
  const task = {
    ...structuredClone(d.tasks[0]),
    id: "ap-vendor-cutover-hard-h1",
    short: "hard-h1",
    split: "heldout",
    seed: null,
    seed_sha256: "a".repeat(64),
  };
  d.tasks.push(task);
  d.agents.push({
    key: "mini-swe-agent--qwen3-8b-awq--vllm-rtx5080",
    agent: "mini-swe-agent",
    model: "Qwen/Qwen3-8B-AWQ",
    display_name: "mini-swe-agent, Qwen3-8B (AWQ 4-bit, self-hosted)",
    role: "compared",
    calibration_role: null,
    note: null,
    serving: {
      access: "self-hosted",
      provider: "vllm",
      model_id: "Qwen/Qwen3-8B-AWQ",
      revision: "4".repeat(40),
      engine: "vllm",
      engine_version: "0.35.0",
      quantization: "awq-4bit",
      max_model_len: 32768,
      hardware: { gpu: "RTX 5080", count: 1, vram_gb: 16 },
      sampling: { temperature: 0.6, top_p: 0.95, top_k: 20, max_tokens: 8192, reasoning: false },
      manifest: "runs/mini-swe-agent--qwen3-8b-awq--vllm-rtx5080.toml",
      manifest_sha256: "b".repeat(64),
    },
  });
  d.runs.push({
    ...structuredClone(d.runs[0]),
    id: "model-run-1",
    task: task.id,
    agent_key: "mini-swe-agent--qwen3-8b-awq--vllm-rtx5080",
    agent: "mini-swe-agent",
    agent_version: "2.4.6",
    model: "Qwen/Qwen3-8B-AWQ",
    cost_usd: null,
    conditions: { agent_egress: "model-only", verifier_network: "no-network" },
  });
  return d;
}

function rejectsModel(mutate: (d: Doc) => void, path: string) {
  rejects((d) => mutate(withModelRun(d)), path);
}

describe("parseResults, schema v2", () => {
  it("accepts a compared run that meets the publication conditions", () => {
    const r = parseResults(withModelRun(fresh()));
    expect(r.agents.at(-1)?.serving?.quantization).toBe("awq-4bit");
    expect(r.tasks.at(-1)?.seed).toBeNull();
  });

  it("rejects a held-out task that publishes its seed", () =>
    rejectsModel((d) => (d.tasks.at(-1).seed = 123), `$.tasks[${fresh().tasks.length}].seed`));

  it("rejects a public task without a seed", () => rejects((d) => (d.tasks[0].seed = null), "$.tasks[0].seed"));

  it("rejects a compared run on a public task", () =>
    rejectsModel((d) => (d.runs.at(-1).task = d.tasks[0].id), `$.runs[${fresh().runs.length}].task`));

  it("rejects a compared run whose verifier was not isolated", () =>
    rejectsModel(
      (d) => (d.runs.at(-1).conditions.verifier_network = "public"),
      `$.runs[${fresh().runs.length}].conditions.verifier_network`,
    ));

  it("rejects a compared run whose agent could reach more than the model", () =>
    rejectsModel(
      (d) => (d.runs.at(-1).conditions.agent_egress = "open"),
      `$.runs[${fresh().runs.length}].conditions.agent_egress`,
    ));

  it("rejects a compared agent with no run manifest", () =>
    rejectsModel((d) => (d.agents.at(-1).serving = null), `$.runs[${fresh().runs.length}].agent_key`));

  it("rejects a self-hosted model that does not say how it was served", () =>
    rejectsModel(
      (d) => (d.agents.at(-1).serving.quantization = null),
      `$.agents[${fresh().agents.length}].serving.quantization`,
    ));

  it("rejects a price on a self-hosted run", () =>
    rejectsModel((d) => (d.runs.at(-1).cost_usd = 0), `$.runs[${fresh().runs.length}].cost_usd`));

  it("rejects serving on a scripted calibration agent", () =>
    rejects((d) => (d.agents[0].serving = withModelRun(fresh()).agents.at(-1).serving), "$.agents[0].serving"));
});

describe("parseResults, review fixes", () => {
  it("rejects a defect the task's family cannot catch", () =>
    rejects((d) => {
      d.catalog.families.push({ ...d.catalog.families[0], key: "lite", checks: ["schema"] });
      d.tasks[0].family = "lite";
      d.runs = d.runs.filter((r: any) => r.task !== d.tasks[0].id);
    }, "$.tasks[0].defects[0]"));

  it("rejects reward 0 with every check passed", () =>
    rejects(
      (d) => {
        const i = d.runs.findIndex((x: any) => x.reward === 1);
        d.runs[i].reward = 0;
      },
      `$.runs[${fresh().runs.findIndex((x: any) => x.reward === 1)}].reward`,
    ));

  it("rejects a footing count that is not a whole number", () =>
    rejects((d) => (d.tasks[0].footings[0].lines[0].value = 1.5), "$.tasks[0].footings[0].lines[0].value"));
});

describe("parseResults, one rejection per rule", () => {
  const model = () => fresh().agents.length; // index of the compared agent withModelRun appends
  const cases: [string, (d: Doc) => void, string][] = [
    ["a run that is not an object", (d) => (d.runs[0] = "run"), "$.runs[0]"],
    ["runs that are not a list", (d) => (d.runs = {}), "$.runs"],
    ["a run id that is not a string", (d) => (d.runs[0].id = 7), "$.runs[0].id"],
    ["a check value other than 0, 1 or null", (d) => (d.runs[0].checks.schema = 0.5), "$.runs[0].checks.schema"],
    ["an unknown agent role", (d) => (d.agents[0].role = "judge"), "$.agents[0].role"],
    ["two agents with one key", (d) => (d.agents[1].key = d.agents[0].key), "$.agents[1]"],
    ["an agent key that is not URL-safe", (d) => (d.agents[0].key = "Not Safe"), "$.agents[0].key"],
    [
      "a calibration agent without its role",
      (d) => (d.agents[0].calibration_role = null),
      "$.agents[0].calibration_role",
    ],
    ["a task of an unknown family", (d) => (d.tasks[0].family = "payroll"), "$.tasks[0].family"],
    ["an unknown metric", (d) => (d.runs[0].metrics.vibes = 0.5), "$.runs[0].metrics.vibes"],
    ["a generated_at that is not a time", (d) => (d.generated_at = "yesterday"), "$.generated_at"],
    [
      "a self-test verdict that is not a boolean",
      (d) => (d.selftest.rows[0].passed = "yes"),
      "$.selftest.rows[0].passed",
    ],
  ];
  for (const [what, mutate, path] of cases) it(`rejects ${what}`, () => rejects(mutate, path));

  it("rejects a serving model id that differs from the agent's model", () =>
    rejectsModel((d) => (d.agents.at(-1).serving.model_id = "other/model"), `$.agents[${model()}].serving.model_id`));

  it("rejects a serving manifest outside runs/", () =>
    rejectsModel(
      (d) => (d.agents.at(-1).serving.manifest = "../secret.toml"),
      `$.agents[${model()}].serving.manifest`,
    ));
});

describe("parseResults, the other direction of each rule", () => {
  const cases: [string, (d: Doc) => void, string][] = [
    [
      "a self-test row that says passed while its rewards disagree",
      (d) => (d.selftest.rows[0].rewards = [0, 1]),
      "$.selftest.rows[0].passed",
    ],
    ["a negative share", (d) => (d.runs[0].metrics.item_accuracy = -0.1), "$.runs[0].metrics.item_accuracy"],
    [
      "a run whose agent name differs from its agent record",
      (d) => (d.runs[0].agent = "someone-else"),
      "$.runs[0].agent",
    ],
    ["a seed hash on a public task", (d) => (d.tasks[0].seed_sha256 = "a".repeat(64)), "$.tasks[0].seed_sha256"],
  ];
  for (const [what, mutate, path] of cases) it(`rejects ${what}`, () => rejects(mutate, path));

  it("rejects a negative count, even in a footing that still ties out", () =>
    rejects((d) => {
      const f = d.tasks[0].footings[0];
      f.total.value -= f.lines[0].value + 1;
      f.lines[0].value = -1;
    }, "$.tasks[0].footings[0].lines[0].value"));
});
