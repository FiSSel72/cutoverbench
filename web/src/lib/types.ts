export type Tier = "easy" | "medium" | "hard";

export interface Task {
  id: string;
  family: string;
  tier: Tier;
  seed: number;
  counts: {
    legacy_vendors: number;
    partners: number;
    legacy_rows: number;
    items: number;
    exceptions: number;
  };
  currencies: string[];
  defects: string[];
}

export interface Run {
  id: string;
  trial: string;
  job: string;
  task: string;
  agent: string;
  model: string | null;
  reward: number | null;
  checks: Record<string, number | null>;
  metrics: Record<string, number | null>;
  cost_usd: number | null;
  tokens_in: number | null;
  tokens_out: number | null;
  duration_sec: number | null;
  agent_sec: number | null;
  started_at: string | null;
  error: string | null;
}

export interface Defect {
  key: string;
  label: string;
  checks: string[];
}

export interface Results {
  generated_at: string;
  checks: string[];
  defects: Defect[];
  tasks: Task[];
  runs: Run[];
}
