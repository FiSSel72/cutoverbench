import type { Metadata } from "next";
import { results } from "@/lib/data";
import { agentLabel, pct } from "@/lib/format";
import { checkName } from "@/lib/labels";
import { agentKey, defectCatch, leaderboard } from "@/lib/stats";

export const metadata: Metadata = { title: "Defects" };

const WHY: Record<string, string> = {
  fuzzy_duplicates: "The same supplier entered twice as “Nordwind GmbH” and “NORDWIND G.m.b.H.”, splitting its balance.",
  false_friends: "Two different companies share a name in different cities. Merging them pays the wrong one.",
  country_mess: "Country left blank or typed as “Germany” or “DEU” instead of the ISO code DE.",
  greek_vat: "Greece uses the VAT prefix EL, not its ISO code GR.",
  tcurx_shift: "SAP stores every amount with two decimals; yen has none and dinar has three.",
  german_numbers: "Amounts exported as 1.234,56 instead of 1234.56.",
  extract_duplicates: "The same row appears twice in the extract and must be loaded once.",
  belnr_collisions: "Document numbers repeat across company codes and need a compound key.",
  orphans: "Invoices for vendors missing from the master data belong in exceptions.",
  initial_dates: "SAP's empty date 00000000 is not a date and cannot be posted.",
};

export default function DefectsPage() {
  const agents = leaderboard(results.runs, results.checks);
  return (
    <>
      <h1 className="text-3xl font-bold">Defects</h1>
      <p className="mt-3 max-w-[40rem] text-muted">
        The ten kinds of dirty data seeded into the extracts, and how often each agent handled them. A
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
                  {agentLabel(a.agent, a.model)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {results.defects.map((d) => (
              <tr key={d.key} id={d.key} className="scroll-mt-6">
                <td>
                  <span className="font-semibold">{d.label}</span>
                  <span className="block max-w-[24rem] text-sm text-muted">{WHY[d.key]}</span>
                </td>
                <td className="text-sm">{d.checks.map(checkName).join(", ")}</td>
                {agents.map((a) => {
                  const { caught, total } = defectCatch(
                    d,
                    results.tasks,
                    results.runs.filter((r) => agentKey(r) === a.key),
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
