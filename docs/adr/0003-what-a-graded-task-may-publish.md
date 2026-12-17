# ADR-0003: What a graded task may publish, and how a leak is caught

Status: accepted · 2026-12-17 (graded-task counts confirmed by the user)

## Context

CLAUDE.md: "Nothing in `web/data/` … may contain `truth.json` content. `cutoverbench export` writes metrics and metadata only." The approved task page (B-1, "Counts the answer key expects") shows per graded task: open items loaded, exceptions, rows dropped, legacy vendor records, merged and business partners. Those come from `truth.json`'s `report`. The open-item counts can be reproduced from the extract by the instruction's mechanical rules (exact duplicates, missing vendor, `00000000` date). The partner count is the outcome of deduplication, the hardest judgement in the task, and gives an agent with web access a target.

## Decision

- Per graded task the export may publish **only**: id, family, tier, seed, currencies, injected defect keys, and the footing values `loaded`, `exceptions`, `duplicates_dropped`, `legacy_rows`, `legacy_records`, `merged`, `business_partners`, as approved in the design. Nothing else from `truth.json`: no partners, no items, no amounts, no control totals, no tax ids, no doc ids, no hidden-extract data.
- This allowlist is enforced by `scripts/check_export.py` in CI. It builds the tasks, loads every graded and hidden truth, and fails if any tax id, doc id (`BUKRS-GJAHR-BELNR`), partner name-and-city pair, or `amount_minor` ≥ 1,000 appears anywhere in `results.json` outside `showcase`. It also rejects absolute paths, `file://` URIs and token-like strings.
- The CLAUDE.md wording should be amended to name the allowlist; this ADR does not change the rule itself.

## Alternatives

- **Withhold `merged` and `business_partners` for graded tasks**; show the vendor footing for the showcase only. Strictest reading of the rule; changes approved B-1 (one of its two schedules). Recommended if the user wants zero answer-key-derived judgement values on the site.
- **Compute the open-item counts from `legacy.db` instead of `truth.json`.** Same numbers; would duplicate the oracle's logic in the exporter. Not worth it.
- **Rely on review alone.** A one-line export change could leak control totals unnoticed.

## Consequences

- A leak becomes a red CI run, not a judgement call.
- The scan matches high-entropy values only; vendor names alone are not scanned, because the generator reuses name parts across seeds and the showcase legitimately shows names.
- Whatever B-1 shows, the bigger exposure is that graded answer keys can be rebuilt from the public repository (open question 2); this ADR does not address that.
