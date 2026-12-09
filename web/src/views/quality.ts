import { base, fmt } from "../charts/ec";
import type { KickoffClass, QualityResponse } from "../api/types";
import { classInfo, classMatrix, exclusionSummary, KICKOFF_CLASSES, tierInfo } from "../data/kickoff";
import { seasonLabel } from "../ui/format";
import { el, type Ctx } from "../ui/layout";
import { sourceTable } from "../ui/source-table";
import { kpi, renderTable, tile, type TableData } from "../ui/tile";

const DOCS = [
  ["docs/datenstand-v2.md", "Regeln je Klasse, Versatz-Ableitung, Ausschlüsse, Vergleich v1 gegen v2, Grenzen"],
  ["docs/gegenpruefung-football-data.md", "Gegenprüfung von Datum, Toren und Anstoßzeit mit football-data.co.uk"],
  ["docs/datenstand-v2-ausschluesse.csv", "alle ausgeschlossenen Spiele mit Grund und football-data-Datum"],
  ["docs/datenstand-v2-versatz.csv", "Versatz je Liga und Woche mit Belegen"],
  ["docs/datenherkunft.md", "Herkunft und Stand je Datenbereich"],
  ["docs/quellen.md", "Quellen, Lizenzen und frühere Abgleiche"],
];
const FIELD_LABELS: Record<string, string> = { w_temp: "Temperatur", w_wind: "Wind", w_precip_2h: "Niederschlag (2 h)", w_temp_diff_away: "Temperaturdifferenz" };
const pct = (v: number | null, digits = 1) => (v === null ? "—" : `${fmt(v, digits)} %`);

/** Datenqualität: was geprüft wurde, womit, Ergebnis und Grenze – alle Zahlen aus /api/quality. */
export default function quality(ctx: Ctx) {
  const q = ctx.quality!;
  const n = (k: KickoffClass) => q.classes.find((c) => c.key === k)?.n ?? 0;
  const bySeason = classMatrix(q.by_season_league, (r: { season: number }) => r.season);
  const byLeague = classMatrix(q.by_season_league, (r: { league: number }) => r.league);
  const since2019 = (k: KickoffClass) => [...bySeason].filter(([s]) => s >= 2019).reduce((a, [, row]) => a + row[k], 0);
  const before2019 = (k: KickoffClass) => [...bySeason].filter(([s]) => s < 2019).reduce((a, [, row]) => a + row[k], 0);
  const cmp = (field: string, group: string) => q.weather_comparison.find((r) => r.field === field && r.group === group);
  const laLiga = q.offset_evidence.filter((r) => r.league === 4);

  // ---------- Kennzahlen ----------
  const band = el("div", "kpis span-full");
  for (const [label, value, sub] of [
    ["Spiele gesamt", fmt(q.n_matches), q.unclassified ? `${fmt(q.unclassified)} nicht eingeordnet` : "alle eingeordnet"],
    ["je Spiel belegt", fmt(q.tiers.belegt), "Anstoßzeit durch football-data.co.uk"],
    ["abgeleitet", fmt(q.tiers.abgeleitet), "Versatz je Liga und Woche"],
    ["ohne belegbare Uhrzeit", fmt(q.tiers.ohne), "daher ohne Wetter"],
    ["Tor-Abweichungen", fmt(q.goal_mismatches.length), "zu football-data.co.uk"],
    ["Wetter trotz fehlender Uhrzeit", fmt(q.weather_without_kickoff), "muss 0 sein"],
  ] as const) {
    const k = kpi(label);
    k.set(value, sub);
    band.append(k.el);
  }
  ctx.grid.append(band);

  // ---------- Kurzfassung ----------
  const intro = tile({ title: "Geprüft – mit diesen Ergebnissen und diesen Grenzen", span: "full", filename: "datenqualitaet-kurz" });
  intro.el.classList.add("origin-box");
  intro.body.append(
    el("p", "", `Nicht alle Daten sind verifiziert. Datum und Tore aller Spiele sind mit football-data.co.uk abgeglichen. Die Anstoßzeit ist bei ${fmt(q.tiers.belegt)} Spielen je Spiel belegt, bei ${fmt(q.tiers.abgeleitet)} Spielen nur abgeleitet und bei ${fmt(q.tiers.ohne)} Spielen nicht belegbar – diese Spiele haben deshalb kein Wetter. xG, xPTS, PPDA und Deep Completions lassen sich nicht gegenprüfen.`),
    el("p", "muted", "Alle Zahlen dieser Seite berechnet die API aus der Datenbank (Datenstand v2). Ausnahmen sind ausdrücklich als Angabe aus den Prüfdokumenten gekennzeichnet."),
  );
  ctx.grid.append(intro.el);

  // ---------- Prüfungen je Bereich ----------
  const checks: TableData = {
    headers: ["Bereich", "Was geprüft wurde", "Womit", "Ergebnis", "Grenze"],
    rows: [
      ["Spiele, Datum, Tore", "Paarung, Kalenderdatum und Tore jedes Spiels", "football-data.co.uk, 60 Ergebnisdateien (einmalig abgerufen am 06.12.2026)",
        `Jedes Spiel hat dort genau ein Gegenstück (laut docs/gegenpruefung-football-data.md). Tore gleich bei ${fmt(q.n_matches - q.goal_mismatches.length)} von ${fmt(q.n_matches)} Spielen; ${fmt(q.goal_mismatches.length)} Abweichungen, siehe unten.`,
        "football-data.co.uk ist selbst keine Primärquelle. Die Tor-Abweichungen sind vermutlich nachträglich gewertete Spiele; das ist nicht gegen eine Primärquelle geprüft."],
      ["Anstoßzeit ab 2019/20", "Uhrzeit jedes Spiels", "football-data.co.uk (britische Ortszeit, nach UTC umgerechnet)",
        `${fmt(n("bestaetigt"))} minutengenau gleich. ${fmt(n("football-data"))} mit nachweisbar systematischem Zeitzonenfehler bei Understat; dort gilt die football-data-Zeit. ${fmt(since2019("widerspruechlich"))} widersprüchlich, daher ohne Uhrzeit.`,
        "Die Regeln für „systematisch“ (Wochenversatz, Zeitumstellung, Folgen, Gruppen) haben gesetzte Schwellen, nicht aus den Daten optimiert."],
      ["Anstoßzeit 2014/15 bis 2018/19", "Versatz der Understat-Uhrzeit je Liga und Woche", "feste Anstoßtermine (Ankerspiele) in den Understat-Daten, Datum laut football-data.co.uk",
        `${fmt(before2019("versatz-korrigiert"))} abgeleitet. Ohne Uhrzeit: ${fmt(before2019("unsicher"))} unsicher, ${fmt(before2019("widerspruechlich"))} widersprüchlich, ${fmt(before2019("fehlend"))} nur mit 0:00-Platzhalter. Die Methode ergibt an den Saisons ab 2019/20 in 98,42 % der Fälle genau die football-data-Zeit (8.927 von 9.070; Angabe aus docs/datenstand-v2.md).`,
        `Nicht je Spiel geprüft. La Liga hat keinen eigenen Anker (${fmt(laLiga.reduce((a, r) => a + r.n, 0))} Spiele, Versatz nur aus anderen Ligen derselben Woche).`],
      ["Wetter", "Temperatur, Wind, Niederschlag zur Anstoßzeit in UTC", "Open-Meteo-Archiv, Standardmodell; neu abgerufen 06.–08.12.2026",
        `Gleiche Methode wie v1: bei den je Spiel bestätigten Spielen sind v1 und v2 in ${pct(cmp("w_temp", "bestaetigt")?.share_equal ?? null)} (Temperatur), ${pct(cmp("w_wind", "bestaetigt")?.share_equal ?? null)} (Wind) und ${pct(cmp("w_precip_2h", "bestaetigt")?.share_equal ?? null)} (Niederschlag) gleich. Spiele ohne belegbare Uhrzeit mit Wetterwert: ${fmt(q.weather_without_kickoff)}.`,
        "Reanalysedaten auf einem Gitter, keine Messung im Stadion. Bei abgeleiteten Uhrzeiten ist auch das Wetter nur so gut wie die Ableitung."],
      ["Temperaturdifferenz zum Gastort", "Rechenweg der v1-Werte", "Open-Meteo, gleiche UTC-Stunde an beiden Stadien",
        `v1 nicht reproduzierbar: auch bei bestätigten Spielen nur ${pct(cmp("w_temp_diff_away", "bestaetigt")?.share_equal ?? null)} gleich. v2 verwendet eine eigene, offengelegte Definition (Heim minus Gast).`,
        "v1 und v2 sind bei dieser Größe nicht vergleichbar."],
      ["Stadien und Koordinaten", "Breite und Länge je Team", "Wikidata, Eigenschaft P625 (Abgleich 13.11.2026)", "Alle 168 Teams exakt gleich (laut docs/quellen.md).", "Ein Stadion je Team, ohne Umzüge."],
      ["xG, xPTS, PPDA, Deep Completions", "nicht prüfbar", "–", "Werte unverändert aus der Datei.", "Understat liefert nur eine Fehlerseite, und es gibt hier keine zweite Quelle für diese Werte."],
    ],
  };
  const checkTile = tile({ title: "Was geprüft wurde", span: "full", filename: "pruefungen" });
  checkTile.body.append(renderTable(checks));
  checkTile.setTable(() => checks);
  ctx.grid.append(checkTile.el);

  // ---------- Herkunftsklassen ----------
  const tiersTile = tile({ title: "Drei Stufen der Anstoßzeit", span: "third", filename: "stufen" });
  const dl = el("dl");
  for (const k of KICKOFF_CLASSES) {
    const c = classInfo[k];
    const dt = el("dt");
    const dot = el("span", "dot");
    dot.style.background = c.color;
    dot.style.marginRight = "6px";
    dt.append(dot, `${tierInfo[c.tier].label}: ${c.label} (${fmt(n(k))})`);
    dl.append(dt, el("dd", "", c.text));
  }
  tiersTile.el.classList.add("derived-box");
  tiersTile.body.append(dl);
  const tierData = { headers: ["Stufe", "Klasse", "Spiele"], rows: KICKOFF_CLASSES.map((k) => [tierInfo[classInfo[k].tier].label, classInfo[k].label, n(k)] as (string | number)[]) };
  tiersTile.setTable(() => tierData);

  const seasonChart = tile({ title: "Herkunft der Anstoßzeit je Saison", span: "two-thirds", chartHeight: 300, filename: "herkunft-je-saison" });
  const seasons = [...bySeason.keys()];
  const stacked = (labels: string[], groups: Record<KickoffClass, number>[], horizontal = false) => base({
    legend: { top: 0, right: 0 },
    grid: horizontal ? { left: 104, right: 16, top: 52, bottom: 24 } : { left: 52, right: 12, top: 52, bottom: 30 },
    tooltip: { trigger: "axis" },
    [horizontal ? "yAxis" : "xAxis"]: { type: "category", data: labels },
    [horizontal ? "xAxis" : "yAxis"]: { type: "value" },
    series: KICKOFF_CLASSES.map((k) => ({ type: "bar", stack: "k", name: classInfo[k].label, color: classInfo[k].color, data: groups.map((g) => g[k]) })),
  });
  seasonChart.chart!.setOption(stacked(seasons.map(seasonLabel), seasons.map((s) => bySeason.get(s)!)), true);
  seasonChart.setTable(() => ({ headers: ["Saison", ...KICKOFF_CLASSES.map((k) => classInfo[k].label)], rows: seasons.map((s) => [seasonLabel(s), ...KICKOFF_CLASSES.map((k) => bySeason.get(s)![k])]) }));
  seasonChart.setFooter("Bis 2018/19 nennt football-data.co.uk keine Uhrzeit; dort gibt es nur abgeleitete Zeiten.");
  const leagues = [...byLeague.keys()].reverse();
  const leagueChart = tile({ title: "Herkunft der Anstoßzeit je Liga", span: "two-thirds", chartHeight: 260, filename: "herkunft-je-liga" });
  leagueChart.chart!.setOption(stacked(leagues.map(ctx.leagueName), leagues.map((l) => byLeague.get(l)!), true), true);
  leagueChart.setTable(() => ({ headers: ["Liga", ...KICKOFF_CLASSES.map((k) => classInfo[k].label)], rows: [...leagues].reverse().map((l) => [ctx.leagueName(l), ...KICKOFF_CLASSES.map((k) => byLeague.get(l)![k])]) }));
  ctx.grid.append(seasonChart.el, tiersTile.el, leagueChart.el);

  // ---------- Ableitung ----------
  const method = tile({ title: "So funktioniert die Ableitung (2014/15 bis 2018/19)", span: "third", filename: "ableitung" });
  method.el.classList.add("derived-box");
  const steps = el("dl");
  for (const [k, v] of [
    ["Problem", "Understat speichert die Uhrzeit je Saison in einer anderen Zeitzone (britische Ortszeit, vier Stunden versetzt oder UTC). football-data.co.uk nennt vor 2019/20 keine Uhrzeit."],
    ["Beispiel", "Bundesliga-Spiele am Samstag beginnen fast immer um 15:30 Uhr Ortszeit, im Winter also um 14:30 UTC. Zeigen die Samstagsspiele einer Woche bei Understat 18:30, ist die Uhrzeit dort 4 Stunden versetzt. Diese 4 Stunden werden von allen Bundesliga-Spielen derselben Woche abgezogen, auch vom Freitag- oder Sonntagsspiel."],
    ["Anker der übrigen Ligen", "Premier League Samstag 15:00, Serie A Sonntag 15:00, Ligue 1 Samstag 20:00 (jeweils Ortszeit). Ein Versatz gilt als belegt ab 3 übereinstimmenden Spielen, die mindestens doppelt so häufig sind wie der nächste Wert."],
    ["Lücken", "Hat eine Woche keinen eigenen Beleg, übernimmt sie den Versatz der Nachbarwochen (gleicher Wert davor und danach) oder von mindestens zwei anderen Ligen derselben Woche."],
    ["Schwäche", "Die Ableitung setzt voraus, dass alle Spiele einer Liga in einer Woche denselben Versatz haben. Ein einzelnes verlegtes Spiel mit anderem Versatz wird falsch korrigiert, ohne dass es auffällt. La Liga hat keinen festen Termin und bekommt ihren Versatz nur von den anderen Ligen."],
  ]) steps.append(el("dt", "", k), el("dd", "", v));
  method.body.append(steps, el("p", "muted", "Regeln und Schwellen: docs/datenstand-v2.md, Abschnitt „Wie der Versatz je Liga und Woche bestimmt wird“."));
  ctx.grid.append(method.el);

  const evidence = tile({ title: "Woher der Versatz der abgeleiteten Spiele stammt", span: "half", filename: "versatz-belege" });
  const kinds = [...new Set(q.offset_evidence.map((r) => r.evidence))].sort();
  const evidenceData = {
    headers: ["Liga", ...kinds],
    rows: [...byLeague.keys()].map((l) => [ctx.leagueName(l), ...kinds.map((k) => q.offset_evidence.find((r) => r.league === l && r.evidence === k)?.n ?? 0)] as (string | number)[]),
  };
  evidence.body.append(renderTable(evidenceData));
  evidence.setTable(() => evidenceData);
  evidence.setFooter("Nur Spiele der Klasse „abgeleitet“ (versatz-korrigiert)");

  // ---------- Wetter v1 gegen v2 ----------
  const groups = ["alle mit Wetter", ...KICKOFF_CLASSES.filter((k) => q.weather_comparison.some((r) => r.group === k))];
  const groupLabel = (g: string) => (g in classInfo ? classInfo[g as KickoffClass].label : g);
  const weatherChart = tile({ title: "Wetter v1 gegen v2: Anteil gleicher Werte", span: "half", chartHeight: 260, filename: "wetter-v1-v2" });
  const fields = Object.keys(FIELD_LABELS);
  weatherChart.chart!.setOption(base({
    legend: { top: 0, right: 0 },
    grid: { left: 44, right: 12, top: 52, bottom: 30 },
    tooltip: { trigger: "axis", valueFormatter: (v: number) => `${fmt(v, 1)} %` },
    xAxis: { type: "category", data: groups.map(groupLabel) },
    yAxis: { type: "value", max: 100, axisLabel: { formatter: "{value} %" } },
    series: fields.map((f, i) => ({ type: "bar", name: FIELD_LABELS[f], color: ["#23704a", "#3d5f95", "#6fa585", "#8a8f6a"][i], data: groups.map((g) => cmp(f, g)?.share_equal ?? null) })),
  }), true);
  const weatherData = {
    headers: ["Größe", "Gruppe", "Spiele", "gleich", "Anteil gleich %", "Median Abw.", "90 % Abw.", "max. Abw."],
    rows: q.weather_comparison.map((r) => [FIELD_LABELS[r.field] ?? r.field, groupLabel(r.group), r.n, r.equal, r.share_equal === null ? null : Number(r.share_equal.toFixed(2)), r.median, r.p90, r.max]),
  };
  weatherChart.setTable(() => weatherData);
  weatherChart.setFooter("Gleich: Abweichung unter 0,05 (Temperatur, Wind, Differenz) bzw. 0,005 mm");
  const weatherTable = tile({ title: "Wetter v1 gegen v2 je Klasse", span: "full", filename: "wetter-v1-v2-tabelle" });
  weatherTable.body.append(
    el("p", "muted", "Bei „bestätigt“ war die v1-Uhrzeit schon richtig; dort müssen v1 und v2 gleich sein. Bei „football-data-Zeit“ und „abgeleitet“ hat sich die Uhrzeit geändert und damit das Wetter. Maßgeblich ist v2; v1 dient nur dem Vergleich. Spiele ohne belegbare Uhrzeit fehlen, weil sie kein v2-Wetter haben."),
    renderTable(weatherData),
    el("p", "muted", "v1 sind die Werte der Datenbank, also einschließlich der 28 am 13.11.2026 nachberechneten Temperaturdifferenzen. Die Zeilen zur Temperaturdifferenz können daher leicht von der Tabelle in docs/datenstand-v2.md abweichen, die mit der Datei rechnet."),
  );
  weatherTable.setTable(() => weatherData);
  ctx.grid.append(evidence.el, weatherChart.el, weatherTable.el);

  // ---------- Ausgeschlossene Spiele ----------
  const summary = exclusionSummary(q.excluded);
  const summaryData = { headers: ["Klasse", "Grund", "Spiele"], rows: summary.map((r) => [classInfo[r.kickoff_class].label, r.reason, r.n] as (string | number)[]) };
  const reasons = tile({ title: "Warum Spiele keine Uhrzeit und kein Wetter haben", span: "third", filename: "ausschluss-gruende" });
  reasons.body.append(renderTable(summaryData));
  reasons.setTable(() => summaryData);
  reasons.setFooter(`${fmt(q.excluded.length)} Spiele`);

  let only: KickoffClass | "" = "";
  const excluded = sourceTable({ title: `Ausgeschlossene Spiele (${fmt(q.excluded.length)})`, span: "two-thirds", filename: "ausgeschlossene-spiele" },
    ["Spiel-ID", "Datum/Zeit laut Understat", "Liga", "Saison", "Heim", "Gast", "Klasse", "Grund"],
    () => q.excluded.filter((r) => !only || r.kickoff_class === only).map((r) => [r.game_id, r.date.replace("T", " "), ctx.leagueName(r.league), seasonLabel(r.season), r.home_team, r.away_team, classInfo[r.kickoff_class].label, r.reason]));
  const pick = el("select");
  pick.setAttribute("aria-label", "Nach Klasse filtern");
  pick.append(new Option("alle Klassen", ""));
  for (const k of KICKOFF_CLASSES.filter((k) => q.excluded.some((r) => r.kickoff_class === k))) pick.append(new Option(`${classInfo[k].label} (${fmt(n(k))})`, k));
  pick.addEventListener("change", () => { only = pick.value as KickoffClass | ""; excluded.refresh(); });
  const pickLabel = el("label", "", "Klasse ");
  pickLabel.append(pick);
  excluded.body.prepend(pickLabel, el("p", "muted", "Diese Spiele bleiben in der Analyse der Spieldaten, haben aber weder Anstoßzeit in UTC noch Wetter. Die Uhrzeit laut Understat ist nur zur Orientierung angegeben und nicht belegt. Die Liste mit dem football-data-Datum steht in docs/datenstand-v2-ausschluesse.csv."));
  ctx.grid.append(reasons.el, excluded.el);

  // ---------- Tor-Abweichungen ----------
  const goals = tile({ title: "Tor-Abweichungen zu football-data.co.uk", span: "two-thirds", filename: "tor-abweichungen" });
  const goalData = {
    headers: ["Spiel-ID", "Datum", "Liga", "Saison", "Heim", "Gast", "Tore (Datei)", "Punkte (Datei)", "Tore (football-data)"],
    rows: q.goal_mismatches.map((g) => [g.game_id, g.date, ctx.leagueName(g.league), seasonLabel(g.season), g.home_team, g.away_team, g.goals, g.points, g.goals_football_data ?? "nicht verfügbar"] as (string | number)[]),
  };
  goals.body.append(
    renderTable(goalData),
    el("p", "muted", "In beiden Fällen passen die Punkte in der Datei zu den Toren in der Datei; die Datei ist in sich stimmig. Vermutlich wurden die Spiele nachträglich gewertet: Die Datei enthält das Ergebnis auf dem Platz, football-data.co.uk das gewertete. Das ist nicht gegen eine Primärquelle geprüft. Die Tore bleiben unverändert; die Spiele sind in der Spieltabelle markiert."),
  );
  goals.setTable(() => goalData);

  const docs = tile({ title: "Prüfdokumente im Repository", span: "third", filename: "dokumente" });
  const docData = { headers: ["Datei", "Inhalt"], rows: DOCS.map(([f, t]) => [f, t]) };
  docs.body.append(renderTable(docData), el("p", "muted", `Gegenprüfung: ${q.source.name}. ${q.source.retrieval}. Bedingungen: ${q.source.license}.`));
  docs.setTable(() => docData);
  ctx.grid.append(goals.el, docs.el);
}
