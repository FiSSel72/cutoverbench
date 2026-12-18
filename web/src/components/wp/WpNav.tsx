"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const LINKS = [
  { href: "/", label: "Results" },
  { href: "/tasks/", label: "Tasks" },
  { href: "/defects/", label: "Defects" },
  { href: "/grading/", label: "How grading works" },
];

/** "page" on the section's own page, "true" inside it (a task or run page belongs to Tasks). */
function current(path: string, href: string): "page" | "true" | undefined {
  const here = path.endsWith("/") ? path : `${path}/`;
  if (here === href) return "page";
  if (href === "/tasks/" && (here.startsWith("/tasks/") || here.startsWith("/runs/"))) return "true";
  if (href !== "/" && here.startsWith(href)) return "true";
  return undefined;
}

/** The only client code on most pages: marks the current section for assistive tech and the underline. */
export function WpNav() {
  const path = usePathname() ?? "/";
  return (
    <nav className="wp-nav" aria-label="Main">
      <Link className="brand" href="/">
        CutoverBench
      </Link>
      {LINKS.map(({ href, label }) => (
        <Link key={href} href={href} aria-current={current(path, href)}>
          {label}
        </Link>
      ))}
    </nav>
  );
}
