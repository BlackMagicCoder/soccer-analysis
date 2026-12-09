import { el } from "./layout";
import { renderTable, tile } from "./tile";

/** Die Datei, aus der alle Spielwerte stammen (dieselbe, die das Jupyter-Notebook lädt). */
export const SEED_FILE = "Match_statistics_enriched.parquet";
/** Datenstand v2: dieselben 41 Spalten plus Anstoßzeit mit Herkunft und neu abgerufenes Wetter. */
export const V2_FILE = "Match_statistics_v2.parquet";
/** Datum der letzten Prüfung, ob Understat selbst Spieldaten liefert. */
export const UNDERSTAT_CHECKED = "16.11.2026";

type Source = "understat" | "wikidata" | "open-meteo";

const origin: Record<Source, { title: string; file: string; fetched: string; open: string; fetchedLabel?: string }> = {
  understat: {
    title: "Woher die Spieldaten kommen",
    file: `Alle Spielwerte auf dieser Seite stammen aus der Datei ${SEED_FILE}. Sie fasst zwölf Saisondateien zusammen („Football stats 2014_2015.parquet“ bis „Football stats 2025_2026.parquet“), deren Inhalt von Understat stammt. Datenstand v2 (${V2_FILE}) übernimmt diese Werte unverändert und ergänzt die Anstoßzeit in UTC mit ihrer Herkunft.`,
    fetchedLabel: "Selbst abgerufen und geprüft",
    fetched: `Von Understat nichts: understat.com liefert statt der Spieldaten eine Fehlerseite (zuletzt geprüft am ${UNDERSTAT_CHECKED}). Zur Gegenprüfung wurden am 06.12.2026 einmalig die Ergebnisdateien von football-data.co.uk geladen: Jedes Spiel hat dort genau ein Gegenstück, die Tore stimmen bis auf zwei Spiele überein, ab 2019/20 auch die Anstoßzeiten weitgehend (Einzelheiten unter Datenqualität).`,
    open: "xG, xPTS, PPDA und Deep Completions lassen sich nicht gegenprüfen: Understat ist nicht erreichbar, und eine zweite Quelle für diese Werte gibt es hier nicht. Die Uhrzeit von Understat hat je Saison eine andere Zeitzone; angezeigt wird deshalb die Anstoßzeit in UTC laut Datenstand v2, mit Kennzeichen ihrer Herkunft.",
  },
  wikidata: {
    title: "Woher die Stadiondaten kommen",
    file: `Stadion, Ort und Koordinaten je Team stammen aus der Datei ${SEED_FILE}.`,
    fetched: "Nur zum Abgleich: Am 13.11.2026 wurden alle 168 Teams bei Wikidata abgefragt. Breite und Länge stimmen bei jedem Stadion exakt mit Wikidata überein (Eigenschaft P625). Kein Wert der Datei wurde geändert; neu ist allein die Wikidata-ID je Team.",
    open: "Die Datei selbst nennt keinen Anbieter. Die Ortsangabe passt nur bei 125 von 168 Teams zum heutigen Wikidata-Stand.",
  },
  "open-meteo": {
    title: "Woher die Wetterdaten kommen",
    file: `Die Wetterwerte aus ${SEED_FILE} (v1) gehören zu einer Uhrzeit, deren Zeitzone je Saison wechselte. Sie bleiben nur zum Vergleich erhalten und sind auf dieser Seite nicht zu sehen.`,
    fetchedLabel: "Selbst abgerufen (Datenstand v2)",
    fetched: "Alle Werte auf dieser Seite: Temperatur, Wind und Niederschlag wurden vom 06. bis 08.12.2026 für alle Spiele mit Anstoßzeit in UTC neu bei Open-Meteo abgerufen (Standardmodell, 1.410 Abruffenster). Dieselbe Methode ergibt bei allen Spielen, deren v1-Uhrzeit schon stimmte, genau die v1-Werte. Wo sich die Uhrzeit geändert hat, ändert sich auch das Wetter (Vergleich unter Datenqualität).",
    open: "Open-Meteo liefert Reanalysedaten auf einem Gitter, keine Messungen im Stadion. Das Wetter ist nur so gut wie die Anstoßzeit: Abgeleitete Anstoßzeiten (2014/15 bis 2018/19) sind nicht je Spiel geprüft, und Spiele ohne belegbare Uhrzeit haben kein Wetter.",
  },
};

/** Herkunftskasten am Anfang einer Quellenseite. */
export function originTile(source: Source) {
  const o = origin[source];
  const t = tile({ title: o.title, span: "full", source, describe: { field: "alle Felder dieser Seite", view: "Herkunftshinweis" } });
  t.el.classList.add("derived-box", "origin-box");
  const dl = el("dl");
  dl.append(
    el("dt", "", "Aus der Datei"), el("dd", "", o.file),
    el("dt", "", o.fetchedLabel ?? "Von uns selbst abgerufen"), el("dd", "", o.fetched),
    el("dt", "", "Nicht geklärt / Grenzen"), el("dd", "", o.open),
  );
  t.body.append(dl);
  return t.el;
}

/** Gesamtübersicht für die Startseite: was aus der Datei kommt, was selbst abgerufen und was geprüft ist. */
export function originOverview(matches: string, tiers?: { belegt: string; abgeleitet: string; ohne: string }) {
  const t = tile({ title: "Woher die Daten kommen", span: "full", filename: "datenherkunft" });
  t.el.classList.add("origin-box");
  const data = {
    headers: ["Daten", "Ursprüngliche Quelle", "Aus der Datei", "Selbst abgerufen oder geprüft"],
    rows: [
      ["Spieldaten (Tore, xG, xPTS, PPDA, Deep Completions)", "Understat", "alle Werte", `von Understat nichts (Fehlerseite, geprüft am ${UNDERSTAT_CHECKED}); Datum, Teams und Tore mit football-data.co.uk gegengeprüft, xG und PPDA nicht gegenprüfbar`],
      ["Anstoßzeit in UTC", "Understat, geprüft mit football-data.co.uk", "Understat-Uhrzeit ohne einheitliche Zeitzone", tiers ? `${tiers.belegt} je Spiel belegt, ${tiers.abgeleitet} abgeleitet (nicht je Spiel geprüft), ${tiers.ohne} ohne belegbare Uhrzeit` : "Datenstand v2 nicht geladen"],
      ["Stadion, Ort, Koordinaten", "Wikidata (per Abgleich belegt)", "alle Werte", "nur die Wikidata-ID je Team als Nachweis"],
      ["Temperatur, Wind, Niederschlag", "Open-Meteo", "v1-Werte, nur noch zum Vergleich", "Datenstand v2: neu abgerufen zur Anstoßzeit in UTC; ohne belegbare Uhrzeit kein Wetter"],
      ["Reisedistanz, Derby", "berechnet aus den Koordinaten", "alle Werte, exakt nachrechenbar", "nichts"],
      ["Temperaturdifferenz zum Gastort", "berechnet", "21.561 Werte, Rechenweg ungeklärt (nur Vergleich)", "Datenstand v2: eigene Definition, Heimstadion minus Heimatstadion des Gastes zur selben UTC-Stunde"],
    ],
  };
  const link = el("a", "", "Seite Datenqualität");
  link.href = "datenqualitaet.html";
  const more = el("p", "muted", "Was genau geprüft wurde, womit und mit welchem Ergebnis, steht auf der ");
  more.append(link, document.createTextNode(". Geprüft heißt dort: mit diesen Ergebnissen und diesen Grenzen, nicht „alles verifiziert“."));
  t.body.append(
    el("p", "", `Alle Spielwerte stammen aus einer Datei: ${SEED_FILE} (${matches} Spiele, 41 Spalten), derselben, die das Jupyter-Notebook lädt. Datenstand v2 (${V2_FILE}) übernimmt diese 41 Spalten unverändert und ergänzt zwölf: die Anstoßzeit in UTC mit ihrer Herkunft und das dazu neu abgerufene Wetter. football-data.co.uk diente nur der Gegenprüfung; davon wird nichts ausgeliefert.`),
    renderTable(data),
    more,
  );
  t.setTable(() => data);
  return t.el;
}
