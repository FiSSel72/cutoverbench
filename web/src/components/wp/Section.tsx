import type { ReactNode } from "react";

/** A schedule on the workpaper: reference, title, one-line purpose, content. */
export function Section({
  id,
  sref,
  title,
  sub,
  className,
  children,
}: {
  id: string;
  sref?: string;
  title: ReactNode;
  sub?: ReactNode;
  /** e.g. "exhibit"; added to wp-section. */
  className?: string;
  children: ReactNode;
}) {
  return (
    <section className={className ? `wp-section ${className}` : "wp-section"} aria-labelledby={id}>
      <h2 className="wp-h" id={id}>
        {sref && <span className="wp-sref">{sref}</span>}
        {sref && " "}
        {title}
      </h2>
      {sub && <p className="wp-sub">{sub}</p>}
      {children}
    </section>
  );
}
