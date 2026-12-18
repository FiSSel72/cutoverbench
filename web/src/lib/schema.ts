/**
 * Hand-written validator for results.json (ADR-0004). It runs when data.ts is
 * first imported, so a malformed or inconsistent export fails `next build`
 * with the JSON path of the first problem.
 */
import type { Agent, Footing, Results, Sampling, SelfTest, Serving } from "./types";

export const SUPPORTED_SCHEMA = 2;

export class ResultsError extends Error {
  constructor(
    public readonly path: string,
    message: string,
  ) {
    super(`results.json ${path}: ${message}`);
    this.name = "ResultsError";
  }
}

type Obj = Record<string, unknown>;

function fail(path: string, message: string): never {
  throw new ResultsError(path, message);
}

function obj(v: unknown, path: string): Obj {
  if (typeof v !== "object" || v === null || Array.isArray(v)) fail(path, "expected an object");
  return v as Obj;
}

function arr(v: unknown, path: string): unknown[] {
  if (!Array.isArray(v)) fail(path, "expected an array");
  return v;
}

function str(v: unknown, path: string): string {
  if (typeof v !== "string") fail(path, "expected a string");
  return v;
}

function strOrNull(v: unknown, path: string): string | null {
  return v === null ? null : str(v, path);
}

function num(v: unknown, path: string): number {
  if (typeof v !== "number" || !Number.isFinite(v)) fail(path, "expected a number");
  return v;
}

function numOrNull(v: unknown, path: string): number | null {
  return v === null ? null : num(v, path);
}

function binaryOrNull(v: unknown, path: string): 0 | 1 | null {
  if (v !== null && v !== 0 && v !== 1) fail(path, "expected 0, 1 or null");
  return v as 0 | 1 | null;
}

function oneOf<T extends string>(v: unknown, options: readonly T[], path: string): T {
  if (!options.includes(v as T)) fail(path, `expected one of ${options.join(", ")}`);
  return v as T;
}

function strings(v: unknown, path: string): string[] {
  return arr(v, path).map((x, i) => str(x, `${path}[${i}]`));
}

function unique(keys: string[], path: string): Set<string> {
  const seen = new Set<string>();
  keys.forEach((k, i) => {
    if (seen.has(k)) fail(`${path}[${i}]`, `duplicate key "${k}"`);
    seen.add(k);
  });
  return seen;
}

function refs(keys: string[], known: Set<string>, path: string): void {
  keys.forEach((k, i) => {
    if (!known.has(k)) fail(`${path}[${i}]`, `unknown key "${k}"`);
  });
}

function count(v: unknown, path: string): number {
  const x = num(v, path);
  return Number.isInteger(x) && x >= 0 ? x : fail(path, "expected a whole count");
}

function footing(v: unknown, path: string): Footing {
  const f = obj(v, path);
  const lines = arr(f.lines, `${path}.lines`).map((l, i) => {
    const p = `${path}.lines[${i}]`;
    const o = obj(l, p);
    return {
      key: str(o.key, `${p}.key`),
      label: str(o.label, `${p}.label`),
      value: count(o.value, `${p}.value`),
      sign: (o.sign === 1 || o.sign === -1 ? o.sign : fail(`${p}.sign`, "expected 1 or -1")) as 1 | -1,
      source: oneOf(o.source, ["extract", "answer_key"] as const, `${p}.source`),
    };
  });
  const t = obj(f.total, `${path}.total`);
  const total = {
    key: str(t.key, `${path}.total.key`),
    label: str(t.label, `${path}.total.label`),
    value: count(t.value, `${path}.total.value`),
  };
  const sum = lines.reduce((s, l) => s + l.sign * l.value, 0);
  if (sum !== total.value) fail(`${path}.total`, `lines add up to ${sum}, total says ${total.value}`);
  return { key: str(f.key, `${path}.key`), label: str(f.label, `${path}.label`), lines, total };
}

function parseServing(v: unknown, role: Agent["role"], model: string | null, p: string): Serving | null {
  if (v === null) return null;
  if (role === "calibration") fail(p, "calibration agents are scripted and have no serving");
  const o = obj(v, p);
  const access = oneOf(o.access, ["api", "self-hosted"] as const, `${p}.access`);
  const model_id = str(o.model_id, `${p}.model_id`);
  if (model_id !== model) fail(`${p}.model_id`, "differs from the agent's model");
  const so = obj(o.sampling, `${p}.sampling`);
  const sampling: Sampling = {
    temperature: numOrNull(so.temperature, `${p}.sampling.temperature`),
    top_p: numOrNull(so.top_p, `${p}.sampling.top_p`),
    top_k: numOrNull(so.top_k, `${p}.sampling.top_k`),
    max_tokens: numOrNull(so.max_tokens, `${p}.sampling.max_tokens`),
    reasoning:
      so.reasoning === null || typeof so.reasoning === "boolean"
        ? (so.reasoning as boolean | null)
        : fail(`${p}.sampling.reasoning`, "expected true, false or null"),
  };
  const ho = o.hardware === null ? null : obj(o.hardware, `${p}.hardware`);
  const serving: Serving = {
    access,
    provider: str(o.provider, `${p}.provider`),
    model_id,
    revision: strOrNull(o.revision, `${p}.revision`),
    engine: strOrNull(o.engine, `${p}.engine`),
    engine_version: strOrNull(o.engine_version, `${p}.engine_version`),
    quantization: strOrNull(o.quantization, `${p}.quantization`),
    max_model_len: numOrNull(o.max_model_len, `${p}.max_model_len`),
    hardware: ho && {
      gpu: str(ho.gpu, `${p}.hardware.gpu`),
      count: num(ho.count, `${p}.hardware.count`),
      vram_gb: num(ho.vram_gb, `${p}.hardware.vram_gb`),
    },
    sampling,
    manifest: str(o.manifest, `${p}.manifest`),
    manifest_sha256: str(o.manifest_sha256, `${p}.manifest_sha256`),
  };
  if (!/^runs\/[a-z0-9-]+\.toml$/.test(serving.manifest)) fail(`${p}.manifest`, "expected runs/<key>.toml");
  if (access === "self-hosted") {
    for (const k of ["revision", "engine_version", "quantization", "hardware"] as const) {
      if (serving[k] === null) fail(`${p}.${k}`, "a self-hosted model must say how it was served");
    }
  }
  return serving;
}

function parseSelfTest(v: unknown): SelfTest {
  const st = obj(v, "$.selftest");
  const repeats = num(st.repeats, "$.selftest.repeats");
  const rows = arr(st.rows, "$.selftest.rows").map((r, i) => {
    const p = `$.selftest.rows[${i}]`;
    const o = obj(r, p);
    const expected = binaryOrNull(o.expected, `${p}.expected`) ?? fail(`${p}.expected`, "expected 0 or 1");
    const rewards = arr(o.rewards, `${p}.rewards`).map(
      (x, j) => binaryOrNull(x, `${p}.rewards[${j}]`) ?? fail(`${p}.rewards[${j}]`, "expected 0 or 1"),
    );
    const cp = obj(o.checks_passed, `${p}.checks_passed`);
    const min = num(cp.min, `${p}.checks_passed.min`);
    const max = num(cp.max, `${p}.checks_passed.max`);
    if (min < 0 || max > 1 || min > max) fail(`${p}.checks_passed`, "expected 0 ≤ min ≤ max ≤ 1");
    if (typeof o.passed !== "boolean") fail(`${p}.passed`, "expected true or false");
    if (o.passed !== rewards.every((x) => x === expected)) fail(`${p}.passed`, "disagrees with rewards and expected");
    return {
      strategy: str(o.strategy, `${p}.strategy`),
      expected,
      rewards,
      tasks: num(o.tasks, `${p}.tasks`),
      passed: o.passed,
      checks_passed: { min, max },
    };
  });
  return { repeats, rows };
}

export function parseResults(raw: unknown): Results {
  const root = obj(raw, "$");
  if (root.schema_version !== SUPPORTED_SCHEMA) {
    fail("$.schema_version", `this dashboard reads schema ${SUPPORTED_SCHEMA}, got ${String(root.schema_version)}`);
  }
  const generated_at = str(root.generated_at, "$.generated_at");
  if (Number.isNaN(Date.parse(generated_at))) fail("$.generated_at", "expected an ISO 8601 time");
  const bench = obj(root.benchmark, "$.benchmark");
  const harness = obj(root.harness, "$.harness");

  // catalog
  const cat = obj(root.catalog, "$.catalog");
  const metrics = arr(cat.metrics, "$.catalog.metrics").map((m, i) => {
    const p = `$.catalog.metrics[${i}]`;
    const o = obj(m, p);
    return {
      key: str(o.key, `${p}.key`),
      label: str(o.label, `${p}.label`),
      unit: oneOf(o.unit, ["share"] as const, `${p}.unit`),
    };
  });
  const metricKeys = unique(
    metrics.map((m) => m.key),
    "$.catalog.metrics",
  );
  const checks = arr(cat.checks, "$.catalog.checks").map((c, i) => {
    const p = `$.catalog.checks[${i}]`;
    const o = obj(c, p);
    const ms = strings(o.metrics, `${p}.metrics`);
    refs(ms, metricKeys, `${p}.metrics`);
    return {
      key: str(o.key, `${p}.key`),
      label: str(o.label, `${p}.label`),
      short: str(o.short, `${p}.short`),
      detail: str(o.detail, `${p}.detail`),
      passes_when: str(o.passes_when, `${p}.passes_when`),
      metrics: ms,
    };
  });
  const checkKeys = unique(
    checks.map((c) => c.key),
    "$.catalog.checks",
  );
  const families = arr(cat.families, "$.catalog.families").map((f, i) => {
    const p = `$.catalog.families[${i}]`;
    const o = obj(f, p);
    const cs = strings(o.checks, `${p}.checks`);
    refs(cs, checkKeys, `${p}.checks`);
    unique(cs, `${p}.checks`);
    const tiers = arr(o.tiers, `${p}.tiers`).map((t, j) => {
      const tp = `${p}.tiers[${j}]`;
      const to = obj(t, tp);
      return { key: str(to.key, `${tp}.key`), note: str(to.note, `${tp}.note`) };
    });
    return { key: str(o.key, `${p}.key`), label: str(o.label, `${p}.label`), checks: cs, tiers };
  });
  const familyByKey = new Map(families.map((f) => [f.key, f]));
  unique(
    families.map((f) => f.key),
    "$.catalog.families",
  );
  const defects = arr(cat.defects, "$.catalog.defects").map((d, i) => {
    const p = `$.catalog.defects[${i}]`;
    const o = obj(d, p);
    const cs = strings(o.checks, `${p}.checks`);
    refs(cs, checkKeys, `${p}.checks`);
    return {
      key: str(o.key, `${p}.key`),
      label: str(o.label, `${p}.label`),
      checks: cs,
      looks_like: str(o.looks_like, `${p}.looks_like`),
      naive_does: str(o.naive_does, `${p}.naive_does`),
    };
  });
  const defectKeys = unique(
    defects.map((d) => d.key),
    "$.catalog.defects",
  );

  // agents
  const agents: Agent[] = arr(root.agents, "$.agents").map((a, i) => {
    const p = `$.agents[${i}]`;
    const o = obj(a, p);
    const key = str(o.key, `${p}.key`);
    if (!/^[a-z0-9][a-z0-9-]*$/.test(key)) fail(`${p}.key`, "expected a URL-safe key");
    const role = oneOf(o.role, ["calibration", "compared"] as const, `${p}.role`);
    const calibration_role =
      o.calibration_role === null
        ? null
        : oneOf(o.calibration_role, ["ceiling", "partial", "floor"] as const, `${p}.calibration_role`);
    if ((role === "calibration") !== (calibration_role !== null)) {
      fail(`${p}.calibration_role`, "set exactly when role is calibration");
    }
    return {
      key,
      agent: str(o.agent, `${p}.agent`),
      model: strOrNull(o.model, `${p}.model`),
      display_name: str(o.display_name, `${p}.display_name`),
      role,
      calibration_role,
      note: strOrNull(o.note, `${p}.note`),
      serving: parseServing(o.serving, role, strOrNull(o.model, `${p}.model`), `${p}.serving`),
    };
  });
  unique(
    agents.map((a) => a.key),
    "$.agents",
  );
  const agentByKey = new Map(agents.map((a) => [a.key, a]));
  if (!agents.some((a) => a.calibration_role === "ceiling"))
    fail("$.agents", "needs a calibration agent with role ceiling");

  // tasks
  const tasks = arr(root.tasks, "$.tasks").map((t, i) => {
    const p = `$.tasks[${i}]`;
    const o = obj(t, p);
    const family = str(o.family, `${p}.family`);
    if (!familyByKey.has(family)) fail(`${p}.family`, `unknown family "${family}"`);
    const ds = strings(o.defects, `${p}.defects`);
    refs(ds, defectKeys, `${p}.defects`);
    // every counted run must be able to pass a defect's checks (architecture §5, defect cell)
    const famChecks = familyByKey.get(family)!.checks;
    ds.forEach((k, j) => {
      const missing = defects.find((d) => d.key === k)!.checks.filter((c) => !famChecks.includes(c));
      if (missing.length) fail(`${p}.defects[${j}]`, `the family has no check ${missing.join(", ")}`);
    });
    const split = oneOf(o.split, ["public", "heldout"] as const, `${p}.split`);
    const seed =
      split === "public"
        ? num(o.seed, `${p}.seed`)
        : o.seed === null
          ? null
          : fail(`${p}.seed`, "a held-out seed is never published");
    const seed_sha256 =
      split === "heldout"
        ? /^[0-9a-f]{64}$/.test(String(o.seed_sha256))
          ? (o.seed_sha256 as string)
          : fail(`${p}.seed_sha256`, "expected a sha256 hex digest")
        : o.seed_sha256 === null
          ? null
          : fail(`${p}.seed_sha256`, "only held-out tasks carry a seed hash");
    return {
      id: str(o.id, `${p}.id`),
      short: str(o.short, `${p}.short`),
      family,
      tier: str(o.tier, `${p}.tier`),
      split,
      seed,
      seed_sha256,
      currencies: strings(o.currencies, `${p}.currencies`),
      defects: ds,
      footings: arr(o.footings, `${p}.footings`).map((f, j) => footing(f, `${p}.footings[${j}]`)),
    };
  });
  const taskById = new Map(tasks.map((t) => [t.id, t]));
  unique(
    tasks.map((t) => t.id),
    "$.tasks",
  );

  // runs
  const runs = arr(root.runs, "$.runs").map((r, i) => {
    const p = `$.runs[${i}]`;
    const o = obj(r, p);
    const task = taskById.get(str(o.task, `${p}.task`)) ?? fail(`${p}.task`, `unknown task "${String(o.task)}"`);
    const agent_key = str(o.agent_key, `${p}.agent_key`);
    const agentRecord = agentByKey.get(agent_key) ?? fail(`${p}.agent_key`, `unknown agent "${agent_key}"`);
    if (o.agent !== agentRecord.agent || o.model !== agentRecord.model) {
      fail(`${p}.agent`, `agent and model differ from agent "${agent_key}"`);
    }
    const familyChecks = familyByKey.get(task.family)!.checks;
    const co = obj(o.checks, `${p}.checks`);
    const got = Object.keys(co).sort().join(",");
    if (got !== [...familyChecks].sort().join(",")) fail(`${p}.checks`, "must have exactly the family's checks");
    const runChecks = Object.fromEntries(familyChecks.map((c) => [c, binaryOrNull(co[c], `${p}.checks.${c}`)]));
    const reward = binaryOrNull(o.reward, `${p}.reward`);
    if (reward === 1 && familyChecks.some((c) => runChecks[c] !== 1))
      fail(`${p}.reward`, "reward 1 needs every check passed");
    if (reward === 0 && familyChecks.every((c) => runChecks[c] === 1))
      fail(`${p}.reward`, "reward 0 with every check passed");
    const mo = obj(o.metrics, `${p}.metrics`);
    const runMetrics = Object.fromEntries(
      Object.entries(mo).map(([k, v]) => {
        if (!metricKeys.has(k)) fail(`${p}.metrics.${k}`, "unknown metric");
        const x = numOrNull(v, `${p}.metrics.${k}`);
        if (x !== null && (x < 0 || x > 1)) fail(`${p}.metrics.${k}`, "a share must be between 0 and 1");
        return [k, x];
      }),
    );
    const eo = o.error === null ? null : obj(o.error, `${p}.error`);
    const cd = obj(o.conditions, `${p}.conditions`);
    const conditions = {
      agent_egress:
        cd.agent_egress === null
          ? null
          : oneOf(cd.agent_egress, ["model-only", "open"] as const, `${p}.conditions.agent_egress`),
      verifier_network:
        cd.verifier_network === null
          ? null
          : oneOf(cd.verifier_network, ["no-network", "public"] as const, `${p}.conditions.verifier_network`),
    };
    if (agentRecord.role === "compared") {
      // ADR-0011 §4: a compared agent's run is published only under these conditions
      if (task.split !== "heldout") fail(`${p}.task`, "a compared agent's run must be on a held-out task");
      if (conditions.verifier_network !== "no-network") fail(`${p}.conditions.verifier_network`, "must be no-network");
      if (conditions.agent_egress !== "model-only") fail(`${p}.conditions.agent_egress`, "must be model-only");
      if (agentRecord.serving === null) fail(`${p}.agent_key`, "a compared agent needs a run manifest");
    }
    const cost_usd = numOrNull(o.cost_usd, `${p}.cost_usd`);
    if (agentRecord.serving?.access === "self-hosted" && cost_usd !== null)
      fail(`${p}.cost_usd`, "self-hosted runs are not priced");
    return {
      id: str(o.id, `${p}.id`),
      trial: str(o.trial, `${p}.trial`),
      job: str(o.job, `${p}.job`),
      task: task.id,
      agent_key,
      agent: str(o.agent, `${p}.agent`),
      agent_version: strOrNull(o.agent_version, `${p}.agent_version`),
      model: strOrNull(o.model, `${p}.model`),
      reward,
      checks: runChecks,
      metrics: runMetrics,
      cost_usd,
      tokens_in: numOrNull(o.tokens_in, `${p}.tokens_in`),
      tokens_out: numOrNull(o.tokens_out, `${p}.tokens_out`),
      tokens_cached: numOrNull(o.tokens_cached, `${p}.tokens_cached`),
      duration_sec: numOrNull(o.duration_sec, `${p}.duration_sec`),
      agent_sec: numOrNull(o.agent_sec, `${p}.agent_sec`),
      started_at: strOrNull(o.started_at, `${p}.started_at`),
      task_checksum: strOrNull(o.task_checksum, `${p}.task_checksum`),
      error: eo && { type: str(eo.type, `${p}.error.type`), message: strOrNull(eo.message, `${p}.error.message`) },
      conditions,
    };
  });
  unique(
    runs.map((r) => r.id),
    "$.runs",
  );

  // showcase: shape is checked where it matters for honesty; rows are passed through
  const sc = obj(root.showcase, "$.showcase");
  if (sc.graded !== false) fail("$.showcase.graded", "the showcase must never be a graded task");
  const scSeed = num(sc.seed, "$.showcase.seed");
  if (tasks.some((t) => t.seed === scSeed)) fail("$.showcase.seed", `seed ${scSeed} is also a graded task's seed`);
  arr(sc.footings, "$.showcase.footings").forEach((f, j) => footing(f, `$.showcase.footings[${j}]`));
  for (const k of ["duplicate", "tcurx_item", "german_item", "orphan", "examples"]) obj(sc[k], `$.showcase.${k}`);
  for (const k of ["false_friends", "bad_countries"]) arr(sc[k], `$.showcase.${k}`);

  const selftest = root.selftest === null ? null : parseSelfTest(root.selftest);

  return {
    schema_version: 2,
    generated_at,
    benchmark: { name: str(bench.name, "$.benchmark.name"), version: str(bench.version, "$.benchmark.version") },
    harness: { name: str(harness.name, "$.harness.name"), version: strOrNull(harness.version, "$.harness.version") },
    catalog: { families, checks, metrics, defects },
    agents,
    tasks,
    runs,
    showcase: root.showcase as Results["showcase"],
    selftest,
  };
}
