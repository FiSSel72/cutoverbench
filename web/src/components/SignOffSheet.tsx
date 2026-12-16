import type { CSSProperties } from "react";
import type { AgentRow } from "@/lib/stats";
import { checkName } from "@/lib/labels";
import { agentLabel } from "@/lib/format";
import { SignOffMark } from "./Marks";

/** Agents down the side, the nine verifier checks across the top: a cutover sign-off sheet. */
export function SignOffSheet({ rows, checks }: { rows: AgentRow[]; checks: string[] }) {
  return (
    <div className="-mx-5 overflow-x-auto px-5 sm:mx-0 sm:px-0">
      <table className="border-collapse">
        <caption className="sr-only">
          Share of runs in which each agent passed each verifier check
        </caption>
        <thead>
          <tr>
            <th scope="col" className="w-44 min-w-36 pb-3 pr-3 text-left align-bottom text-sm font-semibold text-muted">
              Agent
            </th>
            {checks.map((c) => (
              <th
                key={c}
                scope="col"
                className="w-[4.9rem] min-w-[4.9rem] px-1 pb-3 text-left align-bottom text-[0.8125rem] font-semibold leading-tight text-muted"
              >
                {checkName(c)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, r) => (
            <tr key={row.key} className="border-t border-rule">
              <th scope="row" className="py-3 pr-4 text-left align-middle font-semibold">
                {agentLabel(row.agent, row.model)}
                <span className="figure block text-sm font-normal text-muted">
                  {row.solved} of {row.runs} runs reconciled
                </span>
              </th>
              {checks.map((c, i) => {
                const rate = row.checkRates[c];
                const passed = Math.round(rate * row.runs);
                return (
                  <td key={c} className="px-1 py-3 align-middle">
                    <SignOffMark
                      rate={rate}
                      animate
                      label={`${agentLabel(row.agent, row.model)}, ${checkName(c)}: passed in ${passed} of ${row.runs} runs`}
                      style={{ "--col": i, "--row": r } as CSSProperties}
                    />
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
