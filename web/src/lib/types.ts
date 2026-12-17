/** results.json schema v1, as written by `cutoverbench export` (docs/architecture.md §4). */

export type Binary = 0 | 1;

export interface Tier {
  key: string;
  note: string;
}

export interface Family {
  key: string;
  label: string;
  /** Check keys in verifier order. */
  checks: string[];
  tiers: Tier[];
}

export interface Check {
  key: string;
  label: string;
  short: string;
  detail: string;
  passes_when: string;
  metrics: string[];
}

export interface Metric {
  key: string;
  label: string;
  unit: "share";
}

export interface Defect {
  key: string;
  label: string;
  checks: string[];
  looks_like: string;
  naive_does: string;
}

export interface Catalog {
  families: Family[];
  checks: Check[];
  metrics: Metric[];
  defects: Defect[];
}

export interface Agent {
  key: string;
  agent: string;
  model: string | null;
  display_name: string;
  role: "calibration" | "compared";
  calibration_role: "ceiling" | "partial" | "floor" | null;
  note: string | null;
}

export interface FootingLine {
  key: string;
  label: string;
  value: number;
  sign: 1 | -1;
  source: "extract" | "answer_key";
}

export interface Footing {
  key: string;
  label: string;
  lines: FootingLine[];
  total: { key: string; label: string; value: number };
}

export interface Task {
  id: string;
  short: string;
  family: string;
  tier: string;
  seed: number;
  currencies: string[];
  /** Defects the generator actually injected into this extract. */
  defects: string[];
  footings: Footing[];
}

export interface RunError {
  type: string;
  message: string | null;
}

export interface Run {
  id: string;
  trial: string;
  job: string;
  task: string;
  agent_key: string;
  agent: string;
  model: string | null;
  /** null: the verifier produced no result. Counted as a failure, never dropped. */
  reward: Binary | null;
  checks: Record<string, Binary | null>;
  metrics: Record<string, number | null>;
  cost_usd: number | null;
  tokens_in: number | null;
  tokens_out: number | null;
  duration_sec: number | null;
  agent_sec: number | null;
  started_at: string | null;
  task_checksum: string | null;
  error: RunError | null;
}

export type LegacyRow = Record<string, string>;

export interface ShowcaseRow {
  legacy: LegacyRow;
  dirty: string[];
}

export interface ShowcasePartner {
  name: string;
  city: string;
  country: string;
  tax_id: string | null;
  legacy_ids: string[];
}

export interface ShowcaseItem extends ShowcaseRow {
  currdec: number;
  doc_id: string;
  currency: string;
  amount_minor: number;
  dc: "D" | "C";
  posting_date: string;
}

/** Real rows from a seed that is never graded; its answer-key values are public by design. */
export interface Showcase {
  tier: string;
  seed: number;
  graded: false;
  footings: Footing[];
  duplicate: { partner: ShowcasePartner; records: ShowcaseRow[] };
  false_friends: { partner: ShowcasePartner; records: ShowcaseRow[] }[];
  bad_countries: (ShowcaseRow & { country: string })[];
  tcurx_item: ShowcaseItem;
  german_item: ShowcaseItem;
  orphan: ShowcaseRow & { reason: string };
  examples: Record<string, string>;
}

export interface SelfTestRow {
  strategy: string;
  expected: Binary;
  rewards: number[];
  tasks: number;
  passed: boolean;
  checks_passed: { min: number; max: number };
}

export interface SelfTest {
  repeats: number;
  rows: SelfTestRow[];
}

export interface Results {
  schema_version: 1;
  generated_at: string;
  benchmark: { name: string; version: string };
  harness: { name: string; version: string | null };
  catalog: Catalog;
  agents: Agent[];
  tasks: Task[];
  runs: Run[];
  showcase: Showcase;
  selftest: SelfTest | null;
}
