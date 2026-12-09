import type { Ctx } from "./layout";
import { fmt } from "../charts/ec";
import { seasonLabel } from "./format";
import { wikidata } from "../views/common";
import { understatColumnKeys } from "../data/sources";
import { classBadge, kickoffTime } from "../data/kickoff";
export const understatTableKeys = understatColumnKeys;
/** Anstoßzeit in UTC und ihre Herkunft (Datenstand v2) gehören zu jeder Spieltabelle mit Uhrzeit. */
export const kickoffKeys = ["kickoff", "kickoff_class"] as const;
export interface Column {
    key: string;
    label: string;
    value(i: number): number | string;
    show(i: number): string;
    numeric?: boolean;
    initial?: boolean;
}
export function matchColumns(ctx: Ctx, pure = false): Column[] {
    const d = ctx.dataset;
    const c = d.columns;
    const num = (a: Float64Array | Int32Array, digits = 2) => ({
        value: (i: number) => a[i],
        show: (i: number) => (Number.isFinite(a[i]) ? fmt(a[i], digits) : "—"),
        numeric: true,
    });
    const flag = (a: Uint8Array) => ({ value: (i: number) => (a[i] === 255 ? NaN : a[i]), show: (i: number) => (a[i] === 255 ? "—" : a[i] ? "ja" : "nein") });
    const understatTime = (i: number) => new Date(c.date[i]).toISOString().slice(0, 16).replace("T", " ");
    // Ohne Einordnung (Datenstand v2 fehlt) nichts als „keine belegte Uhrzeit“ ausgeben.
    const kickoff = (i: number) => (c.kclass[i] ? kickoffTime(c.kickoff[i]) : "nicht eingeordnet");
    let columns: Column[] = [
        { key: "kickoff", label: "Anstoß (UTC)", value: (i) => c.kickoff[i], show: kickoff, initial: true },
        { key: "kickoff_class", label: "Herkunft Anstoß", value: (i) => c.kclass[i] || 99, show: (i) => classBadge(c.kclass[i]), initial: true },
        { key: "date", label: "Datum/Zeit laut Understat", value: (i) => c.date[i], show: understatTime },
        { key: "league", label: "Liga", value: (i) => ctx.leagueName(c.league[i]), show: (i) => ctx.leagueName(c.league[i]), initial: true },
        { key: "season", label: "Saison", value: (i) => c.season[i], show: (i) => seasonLabel(c.season[i]) },
        { key: "home_team", label: "Heim", value: (i) => (d.teams[c.home_team[i]] ?? "—"), show: (i) => (d.teams[c.home_team[i]] ?? "—"), initial: true },
        { key: "away_team", label: "Gast", value: (i) => (d.teams[c.away_team[i]] ?? "—"), show: (i) => (d.teams[c.away_team[i]] ?? "—"), initial: true },
        { key: "score", label: "Ergebnis", value: (i) => c.home_goals[i] - c.away_goals[i], show: (i) => `${c.home_goals[i]} : ${c.away_goals[i]}`, initial: true },
        { key: "home_xg", label: "xG Heim", ...num(c.home_xg), initial: true },
        { key: "away_xg", label: "xG Gast", ...num(c.away_xg), initial: true },
        { key: "home_xpts", label: "xPTS Heim", ...num(c.home_xpts) },
        { key: "away_xpts", label: "xPTS Gast", ...num(c.away_xpts) },
        { key: "home_ppda", label: "PPDA Heim", ...num(c.home_ppda) },
        { key: "away_ppda", label: "PPDA Gast", ...num(c.away_ppda) },
        { key: "home_deep", label: "Deep Heim", ...num(c.home_deep, 0) },
        { key: "away_deep", label: "Deep Gast", ...num(c.away_deep, 0) },
    ];
    if (!pure) columns.push(
        { key: "travel_km", label: "Distanz km", ...num(c.travel_km, 0), initial: true },
        { key: "is_derby", label: "Derby", ...flag(c.is_derby) },
        { key: "w_temp_v2", label: "Temp. °C", ...num(c.w_temp_v2, 1), initial: true },
        { key: "w_wind_v2", label: "Wind km/h", ...num(c.w_wind_v2, 1), initial: true },
        { key: "w_precip_2h_v2", label: "Regen mm", ...num(c.w_precip_2h_v2, 1), initial: true },
        { key: "w_temp_diff_away_v2", label: "Temp.-Diff. °C", ...num(c.w_temp_diff_away_v2, 1) },
        { key: "w_temp", label: "Temp. v1 °C (Vergleich)", ...num(c.w_temp, 1) },
        { key: "w_wind", label: "Wind v1 km/h (Vergleich)", ...num(c.w_wind, 1) },
        { key: "w_precip_2h", label: "Regen v1 mm (Vergleich)", ...num(c.w_precip_2h, 1) },
        { key: "w_temp_diff_away", label: "Temp.-Diff. v1 °C (Vergleich)", ...num(c.w_temp_diff_away, 1) },
        { key: "ghost", label: "Geisterspiel", ...flag(c.ghost) },
    );
    columns.push({ key: "game_id", label: "Spiel-ID", value: (i) => c.game_id[i], show: (i) => String(c.game_id[i]), numeric: true });
    for (const key of ["home_goals", "away_goals", "home_points", "away_points"] as const)
        columns.push({ key, label: ({ home_goals: "Tore Heim", away_goals: "Tore Gast", home_points: "Punkte Heim", away_points: "Punkte Gast" } as const)[key], ...num(c[key], 0) });
    if (!pure) {
        columns.push({ key: "strdiff", label: "Teamstärke-Diff.", ...num(c.strdiff, 2) });
        for (const key of ["venue", "city", "lat", "lon", "wikidata"] as const) {
            const value = (i: number): string | number => { const team = (d.teams[c.home_team[i]] ?? "—"), s = ctx.stadiums.find(s => s.team === team); return key === "wikidata" ? wikidata.get(team) ?? "" : s?.[key] ?? ""; };
            columns.push({ key, label: ({ venue: "Heimstadion", city: "Ort", lat: "Breite", lon: "Länge", wikidata: "Wikidata-ID" } as const)[key], value, show: i => String(value(i)) });
        }
    }
    const allowed = [...understatTableKeys, ...kickoffKeys] as readonly string[];
    return pure ? columns.filter(c => allowed.includes(c.key)) : columns;
}
