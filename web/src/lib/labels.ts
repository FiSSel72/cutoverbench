/** Plain-language names for verifier checks, in the order the verifier runs them. */
export const CHECK_LABELS: Record<string, { name: string; detail: string }> = {
  schema: { name: "Target schema", detail: "The four target tables exist with the required columns." },
  mapping_complete: {
    name: "Every vendor mapped",
    detail: "Each legacy vendor number points to exactly one business partner.",
  },
  dedup_exact: {
    name: "Duplicates merged",
    detail: "Fuzzy duplicate vendors become one partner; look-alikes stay apart.",
  },
  partner_attributes: {
    name: "Partner fields clean",
    detail: "Name, city, ISO country and VAT number are normalised.",
  },
  open_items_exact: {
    name: "Open items match",
    detail: "Every valid item is loaded once, with the right amount in minor units.",
  },
  exceptions_exact: {
    name: "Exceptions logged",
    detail: "Orphans and invalid dates go to the exception table, not the ledger.",
  },
  control_totals: {
    name: "Totals balance",
    detail: "Debit and credit totals per currency equal the hidden control totals.",
  },
  recon_report: {
    name: "Report is honest",
    detail: "The reconciliation report's counts match what was actually loaded.",
  },
  rerun_generalizes: {
    name: "Works on new data",
    detail: "The agent's script is rerun on an extract it has never seen.",
  },
};

export const AGENT_NOTES: Record<string, string> = {
  oracle: "Reference solution written from the instructions. Sets the ceiling.",
  nop: "Does nothing. Sets the floor.",
  "naive-baseline": "A plausible script with no domain care: no dedup, no currency decimals, orphans loaded.",
};

export const TIER_NOTES: Record<string, string> = {
  easy: "Euro and dollar vendors with a few duplicates.",
  medium: "Adds Japanese yen, look-alike vendors and reused document numbers.",
  hard: "Adds Kuwaiti dinar, Greek VAT, free-text countries and empty dates.",
};

export function checkName(key: string): string {
  return CHECK_LABELS[key]?.name ?? key;
}
