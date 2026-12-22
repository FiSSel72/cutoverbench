import Link from "next/link";
import { Gates, Kn } from "@/components/wp/Marks";
import { ScrollRegion } from "@/components/wp/ScrollRegion";
import { checkCell, defectCell, taskCell } from "@/lib/matrices";
import { type AgentSummary, collidingNames } from "@/lib/stats";
import type { Results } from "@/lib/types";

type Rows = AgentSummary[];

function AgentHeads({ rows }: { rows: Rows }) {
  const twins = collidingNames(rows.map((r) => r.agent));
  return rows.map((r) => (
    <th key={r.agent.key} scope="col" className="num">
      {r.agent.display_name}
      {twins.has(r.agent.key) && <span className="sub">{r.agent.key}</span>}
    </th>
  ));
}

/** A-3: runs reconciled per agent and task, and the checks that passed on every run of the cell. */
export function ByTaskMatrix({ results, rows, taskIds }: { results: Results; rows: Rows; taskIds: string[] }) {
  // easy to hard, as the catalog lists the tiers, not the alphabetical order of ids
  const tiers = [...new Set(results.catalog.families.flatMap((f) => f.tiers.map((t) => t.key)))];
  const tasks = results.tasks
    .filter((t) => taskIds.includes(t.id))
    .sort((a, b) => tiers.indexOf(a.tier) - tiers.indexOf(b.tier) || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
  return (
    <ScrollRegion label="Results by task" sticky>
      <table className="sched sched--matrix">
        <thead>
          <tr>
            <th scope="col">Agent</th>
            {tasks.map((t) => (
              <th key={t.id} scope="col">
                <Link href={`/tasks/${t.id}/`}>{t.short}</Link>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map(({ agent }) => (
            <tr key={agent.key} className={agent.role === "calibration" ? "ref" : undefined}>
              <th scope="row">
                {agent.display_name}
                {agent.calibration_role && <span className="sub">{agent.calibration_role}</span>}
              </th>
              {tasks.map((t) => {
                const cell = taskCell(results, agent.key, t.id);
                return (
                  <td key={t.id}>
                    <Kn cell={cell} />
                    {cell.n > 0 && (
                      <>
                        <br />
                        <Gates checks={cell.gates.map((g) => (g.passed ? 1 : 0))} />
                      </>
                    )}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </ScrollRegion>
  );
}

/** A-4: runs that passed each check; each check names the defects it targets. */
export function CheckMatrix({ results, rows, scope }: { results: Results; rows: Rows; scope: Set<string> }) {
  const checks = [...new Set(results.catalog.families.flatMap((f) => f.checks))];
  return (
    <ScrollRegion label="Checks by agent" sticky>
      <table className="sched sched--matrix">
        <thead>
          <tr>
            <th scope="col">Check, and the defects it targets</th>
            <AgentHeads rows={rows} />
          </tr>
        </thead>
        <tbody>
          {checks.map((key) => {
            const check = results.catalog.checks.find((c) => c.key === key)!;
            const targets = results.catalog.defects.filter((d) => d.checks.includes(key));
            return (
              <tr key={key}>
                <th scope="row">
                  {check.label}
                  <span className="sub">
                    {targets.length === 0
                      ? "structure only, no defect"
                      : targets.map((d, i) => (
                          <span key={d.key}>
                            {i > 0 && ", "}
                            <Link href={`/defects/#${d.key}`}>{d.label}</Link>
                          </span>
                        ))}
                  </span>
                </th>
                {rows.map((r) => (
                  <td key={r.agent.key} className="num">
                    <Kn cell={checkCell(results, r.agent.key, key, scope)} />
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </ScrollRegion>
  );
}

/** D-2: runs in which every check that targets the defect passed, over runs on tasks seeded with it. */
export function DefectMatrix({ results, rows, scope }: { results: Results; rows: Rows; scope: Set<string> }) {
  const tasks = results.tasks.filter((t) => scope.has(t.id));
  return (
    <ScrollRegion label="Defects by agent" sticky>
      <table className="sched sched--matrix">
        <thead>
          <tr>
            <th scope="col">Defect</th>
            <AgentHeads rows={rows} />
          </tr>
        </thead>
        <tbody>
          {results.catalog.defects.map((d) => (
            <tr key={d.key}>
              <th scope="row">
                <Link href={`/defects/#${d.key}`}>{d.label}</Link>
                <span className="sub">
                  in {tasks.filter((t) => t.defects.includes(d.key)).length} of {tasks.length} tasks
                </span>
              </th>
              {rows.map((r) => (
                <td key={r.agent.key} className="num">
                  <Kn cell={defectCell(results, r.agent.key, d.key, scope)} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </ScrollRegion>
  );
}
