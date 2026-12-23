# ADR-0014: Every rule of the instruction is enforced, on every seed

Status: accepted, 2026-12-22

## Context

Breaking one rule at a time in the oracle showed that eight broken scripts still scored reward 1 on all six public tasks. Two causes:

- **The verifier did not look.** It read rows into dicts, so an item loaded twice into a table without its primary key looked correct. It compared names and cities after normalising them, so the golden-record rule was never checked.
- **The data did not ask.** Duplicates sharing a VAT number always shared name and city too; no name had an `&`; LAND1 never disagreed with the VAT prefix; no orphan had an empty date. For yen and dinar, "WRBTR × 100" is always the right number of minor units, so TCURX could be ignored.

Random seeds could also lack a defect their tier promises (Greek VAT was missing in 23 of 1,000 hard seeds).

## Decision

- The verifier counts repeated rows in each table and fails that table's check. Names and cities must equal the golden record's cleaned text exactly.
- The generator adds renamed vendors (other name and city, same VAT number), VAT numbers from another country, `&` names, golden records with stray spaces, an orphan with an empty date, and vendors whose country only the VAT prefix gives.
- Medium and hard add the Hungarian forint. SAP keeps it with 0 decimals in TCURX while ISO 4217 gives it 2, so the shortcut is wrong by a factor of 100. The instruction names the ISO decimals.
- Special cases are assigned to fixed vendors, not drawn by chance.
- `tests/test_rules_are_enforced.py` breaks each rule in the oracle and requires the task to fail on eight seeds, through a check and not only a crash. A new rule needs a case there.

## Consequences

- Every task's data and digest changed; earlier runs cannot be exported next to new ones. Calibration was rerun.
- The easy tier does not exercise the matching and currency rules, by design. Skipping them there still passes.

## Update, 2026-12-23

The first version tested rules, not every clause of a rule. A sweep with one slip per clause found scripts that still passed: always when the VAT number was read from the golden record only, when matches were not followed transitively, when a comma was kept or when the last record's country won; on some seeds when ISO-3 codes, country names or lowercase keys were not understood, when dots or hyphens were kept, or when spaces inside a city survived.

- Medium and hard now give fixed vendors these cases (`edge_cases` in `TierConfig`): a golden record without its VAT number; one vendor spelled in each way the normalisation allows, on records without a VAT number; a vendor that moved abroad under a new name, linked by a record that matches only the last of its three; three foreign VAT numbers whose country is an ISO-3 code, a name, or a lowercase key on a later record; and one amount above a million.
- Those vendors get no random extra duplicates, which could match every record and hide the case.
- The easy tier's data is unchanged. Medium and hard digests changed and calibration was rerun.
