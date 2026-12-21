import RecipeDetail from "./RecipeDetail";

/**
 * SPR-050: echtes 404 fuer unbekannte Rezepte.
 *
 * Der Test, ob ein Rezept existiert, sitzt in `middleware.ts`, nicht hier:
 * Eine Server-Komponente darf `notFound()` nur aufrufen, bevor sie streamt.
 * Weil diese Seite erst die API fragt (await), hatte Next den Status schon
 * mit 200 gesendet - die 404-UI erschien, der HTTP-Status blieb 200.
 * Geprueft am 21.12. mit einer Debug-Route: synchrones `notFound()` liefert
 * sauber 404, asynchron nach einem await nicht.
 *
 * Die Middleware antwortet fuer unbekannte IDs mit Status 404, bevor React
 * rendert; hier bleibt der Client-Teil unveraendert.
 */
export default function Page() {
  return <RecipeDetail />;
}
