import type { Filter, MetaResponse } from "../api/types";
export type { Filter, GhostMode, WeatherMode } from "../api/types";
export const defaults = (m: MetaResponse): Filter => ({
  leagues: m.leagues.map((l) => l.id).sort((a, b) => a - b),
  seasonFrom: Math.min(...m.seasons),
  seasonTo: Math.max(...m.seasons),
  ghost: "include",
  weather: "all",
});
export function parseFilter(search: string, m: MetaResponse): Filter {
  const p = new URLSearchParams(search),
    d = defaults(m);
  const raw = p.get("l");
  const ids = raw?.split(",").map(Number);
  const leagues =
    ids?.length && ids.every((x) => d.leagues.includes(x))
      ? [...new Set(ids)].sort((a, b) => a - b)
      : d.leagues;
  const season = (key: string, fallback: number) => {
    const s = p.get(key);
    return s && /^\d{4}$/.test(s) && m.seasons.includes(Number(s))
      ? Number(s)
      : fallback;
  };
  let seasonFrom = season("von", d.seasonFrom),
    seasonTo = season("bis", d.seasonTo);
  if (seasonFrom > seasonTo) [seasonFrom, seasonTo] = [seasonTo, seasonFrom];
  return {
    leagues,
    seasonFrom,
    seasonTo,
    ghost:
      p.get("geister") === "ohne"
        ? "exclude"
        : p.get("geister") === "nur"
          ? "only"
          : "include",
    weather: p.get("wetter") === "belegt" ? "verified" : "all",
  };
}
export function serializeFilter(f: Filter, m: MetaResponse): string {
  const p = new URLSearchParams(),
    d = defaults(m);
  if ([...f.leagues].sort((a, b) => a - b).join(",") !== d.leagues.join(","))
    p.set("l", [...f.leagues].sort((a, b) => a - b).join(","));
  if (f.seasonFrom !== d.seasonFrom) p.set("von", String(f.seasonFrom));
  if (f.seasonTo !== d.seasonTo) p.set("bis", String(f.seasonTo));
  if (f.ghost !== "include")
    p.set("geister", f.ghost === "only" ? "nur" : "ohne");
  if (f.weather === "verified") p.set("wetter", "belegt");
  return p.size ? "?" + p.toString().replace(/%2C/g, ",") : "";
}
export const filterKey = (f: Filter) =>
  `${[...f.leagues].sort((a, b) => a - b).join(",")}|${f.seasonFrom}|${f.seasonTo}|${f.ghost}|${f.weather}`;
export const toModelsQuery = (f: Filter) =>
  "?" +
  new URLSearchParams({
    leagues: [...f.leagues].sort((a, b) => a - b).join(","),
    season_from: String(f.seasonFrom),
    season_to: String(f.seasonTo),
    ghost: f.ghost,
  }).toString();
let meta: MetaResponse;
let current: Filter;
let useGhost = true;
let useWeather = true;
/** Seiten ohne eigenen Geister- oder Wetterschalter ignorieren den Wert, lassen ihn aber in der URL stehen. */
function neutralize(f: Filter) {
  if (!useGhost) f.ghost = "include";
  if (!useWeather) f.weather = "all";
  return f;
}
function ownKeys() {
  return FILTER_KEYS.filter((k) => (k !== "geister" || useGhost) && (k !== "wetter" || useWeather));
}
function writeFilters() {
  const query = new URLSearchParams(serializeFilter(current, meta));
  for (const k of FILTER_KEYS) if (!ownKeys().includes(k)) query.delete(k);
  writeQuery(query.toString(), ownKeys());
}
const listeners = new Set<(f: Filter) => void>();
const FILTER_KEYS = ["l", "von", "bis", "geister", "wetter"];
/** Writes the filter into the URL while keeping other parameters (e.g. the cross-filter selection). */
export function writeQuery(own: string, ownKeys: string[]) {
  const next = new URLSearchParams(own.replace(/^\?/, ""));
  new URLSearchParams(location.search).forEach((v, k) => {
    if (!ownKeys.includes(k) && !next.has(k)) next.set(k, v);
  });
  const q = next.toString().replace(/%2C/g, ",").replace(/%7C/g, "|");
  history.replaceState(null, "", location.pathname + (q ? "?" + q : "") + location.hash);
}
export function initializeFilters(m: MetaResponse, options: {ghost?: boolean; weather?: boolean} = {}) {
  meta = m;
  useGhost = options.ghost !== false;
  useWeather = options.weather !== false;
  current = neutralize(parseFilter(location.search, m));
  writeFilters();
}
export function getFilter(): Filter {
  return { ...current, leagues: [...current.leagues] };
}
export function setFilter(patch: Partial<Filter>) {
  const next = { ...current, ...patch };
  if (!next.leagues.length) next.leagues = defaults(meta).leagues;
  current = neutralize(parseFilter(serializeFilter(next, meta), meta));
  writeFilters();
  listeners.forEach((l) => l(getFilter()));
}
export function subscribe(listener: (f: Filter) => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}
if (typeof window !== "undefined")
  window.addEventListener("popstate", () => {
    if (meta) {
      current = neutralize(parseFilter(location.search, meta));
      listeners.forEach((l) => l(getFilter()));
    }
  });
