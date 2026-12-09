import type { MatchesResponse } from "../api/types";

export type Field = keyof MatchesResponse["columns"];
export interface FieldInfo { field: Field; type: string; unit: string; description: string; origin: string }
const source = "Spielquelle / Understat";
const derived = "Lokal berechnet";
const weather = "Datenstand v1 / Open-Meteo";
const weatherV2 = "Open-Meteo, Datenstand v2 (Abruf 06.–08.12.2026)";
export const fields: FieldInfo[] = [
  { field: "game_id", type: "integer", unit: "ID", description: "Kennung des Spiels in der Spielquelle.", origin: source },
  { field: "date", type: "string", unit: "YYYY-MM-DDTHH:mm", description: "Datum und Uhrzeit, wie Understat sie liefert. Die Zeitzone wechselt je Saison (britische Ortszeit, +4 h, UTC); deshalb nicht als Anstoßzeit verwenden.", origin: source },
  { field: "kickoff_utc", type: "string | null", unit: "YYYY-MM-DDTHH:mm, UTC", description: "Anstoßzeit in UTC laut Datenstand v2. Leer bei Spielen ohne belegbare Uhrzeit; diese haben auch kein Wetter.", origin: "Datenstand v2: Understat-Zeit, geprüft mit football-data.co.uk oder um den Wochenversatz korrigiert" },
  { field: "kickoff_class", type: "string | null", unit: "Klasse", description: "Herkunft der Anstoßzeit: bestaetigt und football-data (je Spiel belegt), versatz-korrigiert (abgeleitet, nicht je Spiel geprüft), unsicher, widerspruechlich, fehlend (ohne Uhrzeit).", origin: "Datenstand v2 (docs/datenstand-v2.md)" },
  { field: "league", type: "integer", unit: "Liga-ID", description: "Liga-Schlüssel; die Namen stehen in /api/meta.leagues.", origin: source },
  { field: "season", type: "integer", unit: "Startjahr", description: "Beginn der Saison, z. B. 2025 für 2025/26.", origin: source },
  { field: "home_team", type: "integer", unit: "Array-Index", description: "Index des Heimteams im teams-Wörterbuch; keine dauerhafte Team-ID.", origin: source },
  { field: "away_team", type: "integer", unit: "Array-Index", description: "Index des Gastteams im teams-Wörterbuch; keine dauerhafte Team-ID.", origin: source },
  { field: "home_goals", type: "integer", unit: "Tore", description: "Erzielte Tore des Heimteams.", origin: source },
  { field: "away_goals", type: "integer", unit: "Tore", description: "Erzielte Tore des Gastteams.", origin: source },
  { field: "home_points", type: "integer", unit: "Punkte", description: "Ergebnispunkte des Heimteams: 3, 1 oder 0.", origin: source },
  { field: "away_points", type: "integer", unit: "Punkte", description: "Ergebnispunkte des Gastteams: 3, 1 oder 0.", origin: source },
  { field: "home_xg", type: "number | null", unit: "erwartete Tore", description: "Expected Goals des Heimteams laut Spielquelle.", origin: source },
  { field: "away_xg", type: "number | null", unit: "erwartete Tore", description: "Expected Goals des Gastteams laut Spielquelle.", origin: source },
  { field: "home_xpts", type: "number | null", unit: "erwartete Punkte", description: "Expected Points des Heimteams laut Spielquelle.", origin: source },
  { field: "away_xpts", type: "number | null", unit: "erwartete Punkte", description: "Expected Points des Gastteams laut Spielquelle.", origin: source },
  { field: "home_ppda", type: "number | null", unit: "Pässe / Defensivaktion", description: "PPDA des Heimteams: Verhältnis aus zugelassenen Pässen und Defensivaktionen.", origin: "Lokal aus Understat-Zählern berechnet / Startbestand" },
  { field: "away_ppda", type: "number | null", unit: "Pässe / Defensivaktion", description: "PPDA des Gastteams: Verhältnis aus zugelassenen Pässen und Defensivaktionen.", origin: "Lokal aus Understat-Zählern berechnet / Startbestand" },
  { field: "home_deep", type: "integer | null", unit: "Anzahl", description: "Tiefe erfolgreiche Pässe des Heimteams laut Spielquelle (Deep Completions).", origin: source },
  { field: "away_deep", type: "integer | null", unit: "Anzahl", description: "Tiefe erfolgreiche Pässe des Gastteams laut Spielquelle (Deep Completions).", origin: source },
  { field: "travel_km", type: "number | null", unit: "km", description: "Luftlinie zwischen Heimstadion und Heimatstadion des Gastteams; keine tatsächliche Reiseroute.", origin: "Lokal aus Wikidata-Stadionkoordinaten berechnet" },
  { field: "is_derby", type: "0 | 1 | null", unit: "Flag", description: "Distanzbasierte Kennzeichnung: 1 bei weniger als 30 km Luftlinie; keine historische Derby-Einordnung.", origin: derived },
  { field: "ghost", type: "0 | 1", unit: "Flag", description: "1 im pauschalen Zeitraum 15.03.2020–30.06.2021; kein einzeln bestätigter Zuschauerstatus.", origin: derived },
  { field: "strdiff", type: "number | null", unit: "xG-Differenz / Spiel", description: "Mittlere saisonale xG-Bilanz des Heimteams minus jene des Gastteams; aus dem Gesamtbestand vor den UI-Filtern berechnet.", origin: derived },
  { field: "w_temp_v2", type: "number | null", unit: "°C", description: "Temperatur am Heimstadion zur UTC-Stunde des Anstoßes (kickoff_utc). Maßgebliches Wetter; leer ohne belegte Anstoßzeit.", origin: weatherV2 },
  { field: "w_wind_v2", type: "number | null", unit: "km/h", description: "Windgeschwindigkeit in 10 m Höhe am Heimstadion zur UTC-Stunde des Anstoßes.", origin: weatherV2 },
  { field: "w_precip_2h_v2", type: "number | null", unit: "mm / 2 Stunden", description: "Niederschlagssumme aus Anstoßstunde und Folgestunde (UTC).", origin: weatherV2 },
  { field: "w_temp_diff_away_v2", type: "number | null", unit: "°C", description: "Temperatur am Heimstadion minus Temperatur am Heimatstadion des Gastteams zur selben UTC-Stunde (eigene Definition, nicht an v1 angepasst).", origin: weatherV2 },
  { field: "w_temp", type: "number | null", unit: "°C", description: "Temperatur aus v1 zur alten, je Saison unterschiedlich versetzten Uhrzeit. Nur zum Vergleich.", origin: weather },
  { field: "w_wind", type: "number | null", unit: "km/h", description: "Wind aus v1 zur alten Uhrzeit. Nur zum Vergleich.", origin: weather },
  { field: "w_precip_2h", type: "number | null", unit: "mm / 2 Stunden", description: "Niederschlag aus v1 zur alten Uhrzeit. Nur zum Vergleich.", origin: weather },
  { field: "w_temp_diff_away", type: "number | null", unit: "°C", description: "Temperaturdifferenz aus v1; der Rechenweg ließ sich nicht reproduzieren. Nur zum Vergleich.", origin: "Startbestand: Herkunft ungeklärt; 28 Ergänzungen aus Open-Meteo berechnet" },
  { field: "goals_mismatch", type: "0 | 1", unit: "Flag", description: "1, wenn football-data.co.uk ein anderes Ergebnis nennt (2 Spiele, vermutlich nachträglich gewertet; nicht gegen eine Primärquelle geprüft).", origin: "Gegenprüfung mit football-data.co.uk" },
];

/** Quelle, Inhalt, Weg zur Webseite – Stand des Herkunftsabgleichs vom 13.11.2026. */
export const sources: [string, string, string][] = [
    ["Understat · Spielstatistiken", "Datum, Teams, Tore, xG, PPDA und weitere Spielwerte", "Im Notebook als zwölf Saison-Parquet-Dateien beschrieben. Der ursprüngliche API-Endpunkt oder Downloadweg ist nicht angegeben."],
    ["Wikidata · Stadion-Stammdaten", "Team, Stadionname, Stadt, Breiten- und Längengrad", "Im Notebook ohne Anbieter beschrieben. Abgleich vom 13.11.2026: Die Koordinaten aller 168 Teams stimmen exakt mit Wikidata (Eigenschaft P625) überein, die Namen sind deutsche Wikidata-Bezeichnungen. Reisedistanz und Derby-Flag werden daraus lokal berechnet."],
    ["Open-Meteo · Historische Wetterdaten", "Stündliches Wetter am Stadion und am Heimatort des Gastteams", "Datenstand v2: für alle Spiele mit Anstoßzeit in UTC am 06.–08.12.2026 neu abgerufen (Standardmodell, Anstoßstunde in UTC). Die v1-Methode ist bei allen je Spiel bestätigten Spielen exakt reproduziert; die v1-Temperaturdifferenz nicht."],
    ["football-data.co.uk · Gegenprüfung", "Datum, Teams, Tore; ab 2019/20 Anstoßzeit (britische Ortszeit)", "Einmaliger Abruf am 06.12.2026 nur zur Gegenprüfung; Rohdateien werden nicht ausgeliefert. Ergebnis in docs/gegenpruefung-football-data.md und docs/datenstand-v2.md."],
  ];
export const sourceLinks: [string, string][] = [["Understat", "https://understat.com/"], ["football-data.co.uk", "https://www.football-data.co.uk/"], ["Wikidata · Koordinaten (P625)", "https://www.wikidata.org/wiki/Property:P625"], ["Open-Meteo · Historical Weather API", "https://open-meteo.com/en/docs/historical-weather-api"]];
