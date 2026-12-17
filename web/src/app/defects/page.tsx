import type { Metadata } from "next";
import { results } from "@/lib/data";
import { CHECKS } from "@/lib/data";
import { pct } from "@/lib/format";
import { agentName, checkName } from "@/lib/labels";
import { defectCatch, leaderboard } from "@/lib/stats";

export const metadata: Metadata = { title: "Defects" };

export default function DefectsPage() {
  const agents = leaderboard(results.runs, CHECKS);
  return (
    <>
      <h1 className="text-3xl font-bold">Defects</h1>
      <p className="mt-3 max-w-[40rem] text-muted">
        The {results.catalog.defects.length} kinds of dirty data seeded into the extracts, and how often each agent handled them. A
        defect counts as handled in a run when every check that targets it passed.
      </p>
      <div className="-mx-5 mt-8 overflow-x-auto px-5 sm:mx-0 sm:px-0">
        <table className="ledger min-w-[48rem]">
          <thead>
            <tr>
              <th scope="col">Defect</th>
              <th scope="col">Caught by</th>
              {agents.map((a) => (
                <th key={a.key} scope="col" className="num">
                  {agentName(a.key)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {results.catalog.defects.map((d) => (
              <tr key={d.key} id={d.key} className="scroll-mt-6">
                <td>
                  <span className="font-semibold">{d.label}</span>
                  <span className="block max-w-[24rem] text-sm text-muted">{d.looks_like}</span>
                </td>
                <td className="text-sm">{d.checks.map(checkName).join(", ")}</td>
                {agents.map((a) => {
                  const { caught, total } = defectCatch(
                    d,
                    results.tasks,
                    results.runs.filter((r) => r.agent_key === a.key),
                  );
                  return (
                    <td key={a.key} className={`num figure ${total && caught === 0 ? "text-fail" : ""}`}>
                      {total ? pct(caught / total) : "n/a"}
                      <span className="block text-sm text-muted">
                        {caught}/{total}
                      </span>
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
