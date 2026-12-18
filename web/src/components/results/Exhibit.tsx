import { LetterMark } from "@/components/wp/Marks";
import { ScrollRegion } from "@/components/wp/ScrollRegion";
import { amountText } from "@/lib/format";
import type { Showcase, ShowcaseItem, ShowcaseRow } from "@/lib/types";

/**
 * Extract slices from the showcase seed (never a graded task). Dirty values are underlined
 * in red pencil; extra spaces show as dots and an empty field says "empty".
 */
function RawValue({ value, dirty, wrap }: { value: string; dirty: boolean; wrap?: boolean }) {
  if (value === "") {
    return (
      <td className={[dirty && "dirty", wrap && "wrap"].filter(Boolean).join(" ") || undefined}>
        <span className="ws">empty</span>
      </td>
    );
  }
  // a run of spaces, or a space at either end, is the defect: draw each such space as a dot
  const parts = value.split(/( +)/).filter((p) => p !== "");
  const visible = (p: string, i: number) => p.startsWith(" ") && (p.length > 1 || i === 0 || i === parts.length - 1);
  return (
    <td className={[dirty && "dirty", wrap && "wrap"].filter(Boolean).join(" ") || undefined}>
      {parts.map((p, i) =>
        visible(p, i) ? (
          <span key={i} className="sp" aria-hidden="true">
            {"·".repeat(p.length)}
          </span>
        ) : (
          <span key={i}>{p}</span>
        ),
      )}
      {parts.some(visible) && <span className="sr-only"> (with extra spaces)</span>}
    </td>
  );
}

function RawRow({ row, fields }: { row: ShowcaseRow; fields: string[] }) {
  return (
    <tr>
      {fields.map((f) => (
        <RawValue key={f} value={row.legacy[f] ?? ""} dirty={row.dirty.includes(f)} />
      ))}
    </tr>
  );
}

/** A-1: one partner hidden behind several legacy vendor records. */
export function DuplicateSlice({ showcase }: { showcase: Showcase }) {
  const { partner, records } = showcase.duplicate;
  const fields = ["LIFNR", "NAME1", "ORT01", "STCD1"];
  const [a, b] = showcase.false_friends;
  return (
    <div className="slice">
      <h3>One vendor, {records.length === 3 ? "three" : records.length} spellings</h3>
      <ScrollRegion label="Legacy vendor records of one partner">
        <table className="raw">
          <thead>
            <tr>
              <th scope="col">LIFNR</th>
              <th scope="col">NAME1</th>
              <th scope="col">ORT01</th>
              <th scope="col">STCD1 (VAT)</th>
            </tr>
          </thead>
          <tbody>
            {records.map((r) => (
              <RawRow key={r.legacy.LIFNR} row={r} fields={fields} />
            ))}
          </tbody>
        </table>
      </ScrollRegion>
      <dl className="becomes">
        <dt>Answer key</dt>
        <dd>
          One business partner
          <LetterMark letter="R" />
        </dd>
        <dt>Name</dt>
        <dd>
          {partner.name}, {partner.city}, {partner.country}
        </dd>
        <dt>VAT</dt>
        <dd>{partner.tax_id ?? "none"}</dd>
        <dt>Keeps</dt>
        <dd>all {partner.legacy_ids.length} legacy vendor numbers</dd>
      </dl>
      {a && b && (
        <p className="wp-note">
          Two vendors both called {a.partner.name}, in {a.partner.city} and {b.partner.city}, have different VAT
          numbers. They must stay apart.
        </p>
      )}
    </div>
  );
}

function ItemTable({ item, rows }: { item: ShowcaseRow; rows: [string, string?][] }) {
  return (
    <table className="raw">
      <tbody>
        {rows.map(([field, suffix]) => (
          <tr key={field}>
            <th scope="row">{field}</th>
            <RawValue value={`${item.legacy[field] ?? ""}${suffix ?? ""}`} dirty={item.dirty.includes(field)} />
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function shiftWords(currdec: number): string {
  if (currdec === 1) return "ten times too little";
  if (currdec === 0) return "one hundredth of the amount";
  return `${10 ** (currdec - 2)} times too much`;
}

/** A-2: an amount whose currency has other than two decimals, and the German number format. */
export function CurrencySlice({ item, german }: { item: ShowcaseItem; german: ShowcaseItem }) {
  const raw = item.legacy.WRBTR;
  const naive = raw.replace(/\./g, "").replace(",", ".");
  return (
    <div className="slice">
      <h3>
        {item.currency} stored with two decimals
      </h3>
      <ItemTable item={item} rows={[["BELNR"], ["WAERS"], ["WRBTR"], ["SHKZG"]]} />
      <dl className="becomes">
        <dt>Answer key</dt>
        <dd>
          {amountText(item.amount_minor, item.currdec)} {item.currency}
          <LetterMark letter="R" />
        </dd>
      </dl>
      <p className="wp-note">
        TCURX gives {item.currency} {item.currdec} decimal{item.currdec === 1 ? "" : "s"}, so {raw} is{" "}
        {amountText(item.amount_minor, item.currdec)} {item.currency}. A parse that assumes two decimals loads {naive},{" "}
        {shiftWords(item.currdec)}. Euro rows use the German format too: {german.legacy.WRBTR} is{" "}
        {amountText(german.amount_minor, german.currdec)} {german.currency}.
      </p>
    </div>
  );
}

/** A-2: an open item whose vendor is not in the vendor master. */
export function OrphanSlice({ orphan }: { orphan: Showcase["orphan"] }) {
  return (
    <div className="slice">
      <h3>An item with no vendor</h3>
      <ItemTable item={orphan} rows={[["BELNR"], ["LIFNR"], ["WRBTR", ` ${orphan.legacy.WAERS}`]]} />
      <dl className="becomes">
        <dt>Answer key</dt>
        <dd>
          Not loaded: exceptions table, reason {orphan.reason}
          <LetterMark letter="R" />
        </dd>
      </dl>
      <p className="wp-note">
        Vendor {orphan.legacy.LIFNR} is not in LFA1. Loading the item would create a payable with no partner.
      </p>
    </div>
  );
}

/** A-2: country fields as free text, blank, or the wrong code type. */
export function CountrySlice({ rows }: { rows: Showcase["bad_countries"] }) {
  return (
    <div className="slice">
      <h3>Countries as free text</h3>
      <ScrollRegion label="Vendor records with a bad country">
        <table className="raw">
          <thead>
            <tr>
              <th scope="col">NAME1</th>
              <th scope="col">LAND1</th>
              <th scope="col">STCD1</th>
              <th scope="col">Answer key</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.legacy.LIFNR}>
                <RawValue value={r.legacy.NAME1 ?? ""} dirty={false} wrap />
                <RawValue value={r.legacy.LAND1 ?? ""} dirty={r.dirty.includes("LAND1")} />
                <RawValue value={r.legacy.STCD1 ?? ""} dirty={false} />
                <td>
                  <b>{r.country}</b>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </ScrollRegion>
      <p className="wp-note">
        Codes, names and three-letter codes are looked up in T005. A blank country is taken from the VAT prefix.
      </p>
    </div>
  );
}
