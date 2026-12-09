import {
  integerColumns,
  flagColumns,
  numericColumns,
  type MatchesResponse,
  type IntegerColumn,
  type FlagColumn,
  type NumericColumn,
  type Filter,
} from "../api/types";
import { filterKey } from "../state/filters";
import { classCode, passesWeather } from "./kickoff";
export interface Dataset {
  n: number;
  dataVersion: number;
  /** "v1": Datenstand v2 fehlt, kickoff/kclass sind dann leer und dürfen nicht als „ohne Uhrzeit“ gelesen werden. */
  datenstand: "v1" | "v2";
  teams: string[];
  columns: Record<IntegerColumn, Int32Array> &
    Record<FlagColumn, Uint8Array> &
    Record<NumericColumn, Float64Array> & { date: Float64Array; kickoff: Float64Array; kclass: Uint8Array };
}
/** Anstoßzeit in UTC (NaN = keine belegte Uhrzeit) und Herkunftsklasse als Code (0 = nicht eingeordnet). */
export function decodeKickoff(r: { kickoff_utc?: (string | null)[]; kickoff_class?: (MatchesResponse["columns"]["kickoff_class"][number])[] }, n: number) {
  return {
    kickoff: Float64Array.from({ length: n }, (_, i) => { const v = r.kickoff_utc?.[i]; return v ? Date.parse(v + "Z") : NaN; }),
    kclass: Uint8Array.from({ length: n }, (_, i) => classCode(r.kickoff_class?.[i])),
  };
}
export function decodeMatches(r: MatchesResponse): Dataset {
  const columns = {} as Dataset["columns"];
  for (const k of integerColumns) columns[k] = Int32Array.from(r.columns[k]);
  // 255 marks unknown flags, preserving the difference between unknown and false.
  for (const k of flagColumns) columns[k] = Uint8Array.from(r.columns[k] ?? { length: r.n }, v => v === null || v === undefined ? 255 : v);
  for (const k of numericColumns)
    columns[k] = Float64Array.from(r.columns[k] ?? { length: r.n }, (v) => (v === null || v === undefined ? NaN : v));
  columns.date = Float64Array.from(r.columns.date, (d) => Date.parse(d + "Z"));
  Object.assign(columns, decodeKickoff(r.columns, r.n));
  return { n: r.n, dataVersion: r.data_version, datenstand: r.datenstand === "v2" ? "v2" : "v1", teams: r.teams, columns };
}
const caches = new WeakMap<Dataset, Map<string, Uint32Array>>();
export function selectRows(d: Dataset, f: Filter): Uint32Array {
  let cache = caches.get(d);
  if (!cache) {
    cache = new Map();
    caches.set(d, cache);
  }
  const key = d.dataVersion + "|" + filterKey(f);
  const hit = cache.get(key);
  if (hit) {
    cache.delete(key);
    cache.set(key, hit);
    return hit;
  }
  const rows: number[] = [];
  for (let i = 0; i < d.n; i++) {
    const c = d.columns;
    if (
      f.leagues.includes(c.league[i]) &&
      c.date[i] < Date.UTC(2026, 5, 1) &&
      c.season[i] >= f.seasonFrom &&
      c.season[i] <= f.seasonTo &&
      (f.ghost === "include" || c.ghost[i] === (f.ghost === "only" ? 1 : 0)) &&
      passesWeather(c.kclass[i], f.weather)
    )
      rows.push(i);
  }
  const result = Uint32Array.from(rows);
  cache.set(key, result);
  if (cache.size > 16) cache.delete(cache.keys().next().value!);
  return result;
}
export function summarize(d: Dataset, rows: Uint32Array) {
  let home = 0,
    draw = 0,
    away = 0,
    goals = 0;
  for (const i of rows) {
    const h = d.columns.home_goals[i],
      a = d.columns.away_goals[i];
    home += Number(h > a);
    draw += Number(h === a);
    away += Number(h < a);
    goals += h + a;
  }
  const n = rows.length;
  return {
    n,
    homeWinPct: n ? (home / n) * 100 : 0,
    drawPct: n ? (draw / n) * 100 : 0,
    awayWinPct: n ? (away / n) * 100 : 0,
    goalsPerMatch: n ? goals / n : 0,
  };
}
