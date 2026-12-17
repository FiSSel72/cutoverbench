import type { ReactNode } from "react";

/** Workpaper header: a reference block (A, B-1, …) and up to four labelled fields. */
export function WpHead({ code, sub, fields }: { code: string; sub: string; fields: [string, ReactNode][] }) {
  return (
    <header className="wp-head">
      <div className="wp-ref">
        {code}
        <small>{sub}</small>
      </div>
      <dl className="wp-fields">
        {fields.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </header>
  );
}
