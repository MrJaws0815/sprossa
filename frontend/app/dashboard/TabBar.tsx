"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { BookOpen, CalendarDays, ShoppingCart, User, UtensilsCrossed } from "lucide-react";

/**
 * D-01/D-06: Untere Navigation für die App.
 *
 * Auf dem Handy lagen die Navigationsziele bisher nur im Header, den man beim
 * Scrollen verliert. Eine feste Leiste am unteren Rand ist mit dem Daumen
 * erreichbar und gibt jedem Ziel eine Fläche über 44 px.
 */
const ZIELE = [
  { href: "/dashboard", label: "Heute", Icon: UtensilsCrossed },
  { href: "/dashboard/plan", label: "Plan", Icon: CalendarDays },
  { href: "/dashboard/grocery", label: "Einkauf", Icon: ShoppingCart },
  { href: "/dashboard/recipes", label: "Rezepte", Icon: BookOpen },
  { href: "/dashboard/profile", label: "Profil", Icon: User },
];

export default function TabBar() {
  const pfad = usePathname() || "";

  return (
    <nav
      // env(safe-area-inset-bottom): sonst liegt die Leiste auf dem iPhone
      // unter dem Home-Indikator.
      className="fixed inset-x-0 bottom-0 z-30 border-t border-sprossa-ink/10 bg-white/95 pb-[env(safe-area-inset-bottom)] backdrop-blur sm:hidden"
      aria-label="Hauptnavigation"
    >
      <ul className="mx-auto flex max-w-lg items-stretch">
        {ZIELE.map(({ href, label, Icon }) => {
          const aktiv = href === "/dashboard" ? pfad === href : pfad.startsWith(href);
          return (
            <li key={href} className="flex-1">
              <Link
                href={href}
                aria-current={aktiv ? "page" : undefined}
                className={`flex min-h-[56px] flex-col items-center justify-center gap-1 px-1 py-2 text-[11px] font-semibold transition-colors ${
                  aktiv ? "text-sprossa-green" : "text-sprossa-muted"
                }`}
              >
                <Icon className="size-5" aria-hidden="true" />
                {label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}