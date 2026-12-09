import { integerColumns, type UnderstatResponse, type WikidataResponse, type OpenMeteoResponse, type UnderstatNumeric, type Filter } from "../api/types";
import { applySelection } from "./explore";
import { decodeKickoff } from "./dataset";
import { classCode, passesWeather } from "./kickoff";
import type { Selection } from "../state/selection";
export const understatColumnKeys = [...integerColumns, "home_xg", "away_xg", "home_xpts", "away_xpts", "home_ppda", "away_ppda", "home_deep", "away_deep", "date"] as const;
export const weatherColumnKeys = ["time", "lat", "lon", "w_temp", "w_wind", "w_precip_2h"] as const;
export interface UnderstatDataset {
    n: number;
    dataVersion: number;
    teams: string[];
    columns: Record<UnderstatNumeric | "date" | "kickoff", Float64Array> & { kclass: Uint8Array };
}
export function decodeUnderstat(r: UnderstatResponse): UnderstatDataset {
    const columns = {} as UnderstatDataset["columns"];
    for (const k of understatColumnKeys)
        columns[k] = k === "date" ? Float64Array.from(r.columns.date, v => Date.parse(v + "Z")) : Float64Array.from(r.columns[k], v => v === null ? NaN : v);
    Object.assign(columns, decodeKickoff(r.columns, r.n));
    return { n: r.n, dataVersion: r.data_version, teams: r.teams, columns };
}
export function selectUnderstat(d: UnderstatDataset, f: Filter, s: Selection = { teams: [], months: [] }): Uint32Array {
    const rows = Uint32Array.from(Array.from({ length: d.n }, (_, i) => i).filter(i => f.leagues.includes(d.columns.league[i]) && d.columns.season[i] >= f.seasonFrom && d.columns.season[i] <= f.seasonTo));
    return applySelection(d, rows, s);
}
export function decodeWikidata(r: WikidataResponse) { return r.stadiums.map(s => ({ ...s, lat: s.lat ?? NaN, lon: s.lon ?? NaN, wikidata: s.wikidata ?? undefined })); }
export function decodeOpenMeteo(r: OpenMeteoResponse) {
    const c = r.columns;
    return Array.from({ length: r.n }, (_, i) => ({ time: c.time[i], lat: c.lat[i] ?? NaN, lon: c.lon[i] ?? NaN, w_temp: c.w_temp[i] ?? NaN, w_wind: c.w_wind[i] ?? NaN, w_precip_2h: c.w_precip_2h[i] ?? NaN, league: c.league?.[i] ?? NaN, season: c.season?.[i] ?? NaN, kclass: classCode(c.kickoff_class?.[i]) }));
}
export type WeatherRow = ReturnType<typeof decodeOpenMeteo>[number];
/** Liga, Saison und Wetterbasis wie auf den übrigen Seiten; Geisterspiele spielen für Wetterabfragen keine Rolle. */
export function selectWeather(rows: WeatherRow[], f: Filter): Uint32Array {
    const out: number[] = [];
    rows.forEach((r, i) => {
        if (f.leagues.includes(r.league) && r.season >= f.seasonFrom && r.season <= f.seasonTo && passesWeather(r.kclass, f.weather)) out.push(i);
    });
    return Uint32Array.from(out);
}
