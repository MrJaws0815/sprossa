/**
 * SPR-015: EINE Liste der App-Ziele für Desktop-Top-Nav und Mobile-Tab-Bar.
 *
 * Vorher stand die Ziel-Liste nur in der TabBar (und war auf `sm:hidden`
 * beschränkt) – auf dem Desktop gab es deshalb keine App-Navigation, dafür
 * auf jeder Seite ein eigener „← Dashboard"-Link.
 */
import { BookOpen, CalendarDays, ShoppingCart, User, UtensilsCrossed } from "lucide-react";

export type AppZiel = {
  href: string;
  label: string;
  Icon: typeof UtensilsCrossed;
};

export const APP_ZIELE: AppZiel[] = [
  { href: "/dashboard", label: "Heute", Icon: UtensilsCrossed },
  { href: "/dashboard/plan", label: "Plan", Icon: CalendarDays },
  { href: "/dashboard/grocery", label: "Einkauf", Icon: ShoppingCart },
  { href: "/dashboard/recipes", label: "Rezepte", Icon: BookOpen },
  { href: "/dashboard/profile", label: "Profil", Icon: User },
];

/** „Heute" ist nur bei exaktem Pfad aktiv, alle anderen über Präfix. */
export function istAktiv(href: string, pfad: string): boolean {
  return href === "/dashboard" ? pfad === href : pfad.startsWith(href);
}
