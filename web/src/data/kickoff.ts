import type { KickoffClass, WeatherMode } from "../api/types";

/**
 * Herkunft der Anstoßzeit (Datenstand v2, docs/datenstand-v2.md).
 * Code 0 = nicht eingeordnet (Datenstand v2 fehlt oder Spiel kam später hinzu).
 */
export const KICKOFF_CLASSES: KickoffClass[] = ["bestaetigt", "football-data", "versatz-korrigiert", "unsicher", "widerspruechlich", "fehlend"];
export type Tier = "belegt" | "abgeleitet" | "ohne" | "offen";
export const classInfo: Record<KickoffClass, { label: string; short: string; tier: Tier; color: string; text: string }> = {
  bestaetigt: { label: "bestätigt", short: "belegt", tier: "belegt", color: "#23704a", text: "Understat und football-data.co.uk nennen dieselbe Uhrzeit (ab 2019/20)." },
  "football-data": { label: "football-data-Zeit", short: "belegt", tier: "belegt", color: "#6fa585", text: "Understat weicht nachweisbar systematisch ab (Zeitzonenfehler); es gilt die Uhrzeit von football-data.co.uk." },
  "versatz-korrigiert": { label: "abgeleitet", short: "abgeleitet", tier: "abgeleitet", color: "#c18a2c", text: "Understat-Zeit minus Versatz der Liga und Woche, bestimmt aus festen Anstoßterminen (2014/15 bis 2018/19). Nicht je Spiel geprüft." },
  unsicher: { label: "unsicher", short: "ohne Uhrzeit", tier: "ohne", color: "#9a9d90", text: "Versatz der Woche nicht belegt oder korrigierte Ortszeit unplausibel." },
  widerspruechlich: { label: "widersprüchlich", short: "ohne Uhrzeit", tier: "ohne", color: "#8a3b33", text: "Understat und football-data.co.uk widersprechen sich, ohne dass ein systematischer Fehler erkennbar ist." },
  fehlend: { label: "fehlend", short: "ohne Uhrzeit", tier: "ohne", color: "#5a6560", text: "Nur der Platzhalter 0:00 Uhr, keine echte Uhrzeit." },
};
export const tierInfo: Record<Tier, { label: string; color: string }> = {
  belegt: { label: "je Spiel belegt", color: "#23704a" },
  abgeleitet: { label: "abgeleitet", color: "#c18a2c" },
  ohne: { label: "ohne belegbare Uhrzeit, daher ohne Wetter", color: "#8a3b33" },
  offen: { label: "nicht eingeordnet (Datenstand v2 fehlt)", color: "#b9c1b2" },
};
export const NO_KICKOFF = "keine belegte Uhrzeit";

export const classCode = (k: KickoffClass | null | undefined) => (k ? KICKOFF_CLASSES.indexOf(k) + 1 : 0);
export const classOf = (code: number): KickoffClass | null => KICKOFF_CLASSES[code - 1] ?? null;
export const tierOf = (code: number): Tier => { const k = classOf(code); return k ? classInfo[k].tier : "offen"; };
/** Kennzeichen für Tabellen: Stufe und Klasse, z. B. „abgeleitet“ oder „ohne Uhrzeit (widersprüchlich)“. */
export function classBadge(code: number) {
  const k = classOf(code);
  if (!k) return tierInfo.offen.label;
  const c = classInfo[k];
  return c.tier === "belegt" ? `belegt (${c.label})` : c.tier === "abgeleitet" ? "abgeleitet" : `ohne Uhrzeit (${c.label})`;
}
/** Wetterbasis-Filter: „verified“ lässt nur je Spiel belegte Anstoßzeiten zu. */
export const passesWeather = (code: number, mode: WeatherMode) => mode === "all" || tierOf(code) === "belegt";

export const kickoffTime = (ts: number) => (Number.isFinite(ts) ? new Date(ts).toISOString().slice(0, 16).replace("T", " ") + " UTC" : NO_KICKOFF);

/** Zählt Klassen je Gruppe (z. B. Saison oder Liga) aus den Aggregaten der API. */
export function classMatrix<R extends { kickoff_class: KickoffClass; n: number }, G extends number>(records: R[], group: (r: R) => G) {
  const out = new Map<G, Record<KickoffClass, number>>();
  for (const r of records) {
    const g = group(r);
    const row = out.get(g) ?? (Object.fromEntries(KICKOFF_CLASSES.map((k) => [k, 0])) as Record<KickoffClass, number>);
    row[r.kickoff_class] += r.n;
    out.set(g, row);
  }
  return new Map([...out].sort((a, b) => a[0] - b[0]));
}
/** Summen je Stufe; „offen“ zählt Spiele ohne Klasse. */
export function tierCounts(codes: Iterable<number>) {
  const out: Record<Tier, number> = { belegt: 0, abgeleitet: 0, ohne: 0, offen: 0 };
  for (const c of codes) out[tierOf(c)]++;
  return out;
}

/** Fasst Einzelgründe zusammen, z. B. „weichen um 120 Minuten ab“ → „weichen in der Uhrzeit ab“ (wie in docs/datenstand-v2.md). */
export const reasonGroup = (reason: string) =>
  reason.replace(/Understat und football-data weichen um -?\d+ Minuten ab/, "Understat und football-data weichen in der Uhrzeit ab");
/** Ausschlüsse je Klasse und Grund, absteigend nach Anzahl innerhalb der Klassenreihenfolge. */
export function exclusionSummary(rows: { kickoff_class: KickoffClass; reason: string }[]) {
  const counts = new Map<string, { kickoff_class: KickoffClass; reason: string; n: number }>();
  for (const r of rows) {
    const reason = reasonGroup(r.reason), key = r.kickoff_class + "|" + reason;
    const hit = counts.get(key) ?? { kickoff_class: r.kickoff_class, reason, n: 0 };
    hit.n++;
    counts.set(key, hit);
  }
  return [...counts.values()].sort((a, b) => KICKOFF_CLASSES.indexOf(a.kickoff_class) - KICKOFF_CLASSES.indexOf(b.kickoff_class) || b.n - a.n);
}
