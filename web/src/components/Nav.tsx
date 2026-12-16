"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const LINKS = [
  { href: "/", label: "Leaderboard" },
  { href: "/tasks/", label: "Tasks" },
  { href: "/defects/", label: "Defects" },
  { href: "/about/", label: "How grading works" },
];

export function Nav() {
  const path = usePathname() ?? "/";
  return (
    <nav aria-label="Main">
      <ul className="flex flex-wrap gap-x-5 gap-y-1 text-[0.9375rem]">
        {LINKS.map(({ href, label }) => {
          const active = href === "/" ? path === "/" : path.startsWith(href.replace(/\/$/, ""));
          return (
            <li key={href}>
              <Link
                href={href}
                aria-current={active ? "page" : undefined}
                className={
                  active
                    ? "font-semibold underline decoration-2"
                    : "text-muted no-underline hover:text-ink hover:underline"
                }
              >
                {label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
