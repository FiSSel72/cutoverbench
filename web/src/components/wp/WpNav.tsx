"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const LINKS = [
  { href: "/", label: "Results" },
  { href: "/tasks/", label: "Tasks" },
  { href: "/defects/", label: "Defects" },
  { href: "/grading/", label: "How grading works" },
];

function isCurrent(path: string, href: string): boolean {
  return href === "/" ? path === "/" : path.startsWith(href.replace(/\/$/, ""));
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
        <Link key={href} href={href} aria-current={isCurrent(path, href) ? "page" : undefined}>
          {label}
        </Link>
      ))}
    </nav>
  );
}
