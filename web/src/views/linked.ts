import { el, type Ctx } from "../ui/layout";
import { tile, renderTable } from "../ui/tile";
import { sourceFlow } from "../ui/source-flow";
import charts from "./linked-charts";
import explorer from "../ui/match-explorer";
export default function linked(ctx: Ctx) {
    const model = tile({ title: "Datenmodell", span: "full", source: "verknuepft", describe: { field: "Teamname, Koordinaten, Anstoßstunde", view: "Ablaufbild" } });
    model.body.append(el("p", "", "Der Teamname ordnet Spiele den Stadion-Stammdaten zu. Stadionkoordinaten und die Anstoßzeit in UTC (Datenstand v2) bestimmen die Wetterabfrage. Wo keine Uhrzeit belegbar ist, gibt es kein Wetter. Datum, Tore und ab 2019/20 die Anstoßzeit sind mit football-data.co.uk gegengeprüft; xG, PPDA und die übrigen Understat-Werte lassen sich nicht gegenprüfen."), sourceFlow());
    const t = tile({ title: "Berechnete Felder", span: "two-thirds", source: "verknuepft", describe: { field: "travel_km, is_derby, kickoff_utc, w_temp_diff_away_v2, w_temp_diff_away, ghost, strdiff", view: "Tabelle" } });
    const data = { headers: ["Feld", "Berechnung", "Grundlage", "Hinweis"], rows: [
            ["travel_km", "Haversine-Luftlinie, Erdradius 6371 km", "Wikidata-Koordinaten von Heim- und Gastteam", "Keine tatsächliche Reiseroute"],
            ["is_derby", "travel_km < 30 km", "Stadionkoordinaten", "Distanzregel, keine historische Einordnung"],
            ["kickoff_utc", "Understat-Zeit, je Spiel mit football-data.co.uk belegt oder um den Versatz je Liga und Woche korrigiert", "Understat, football-data.co.uk", "Abgeleitete Zeiten (2014/15–2018/19) sind nicht je Spiel geprüft; Spiele ohne belegbare Uhrzeit bleiben leer. Details unter Datenqualität"],
            ["w_temp_diff_away_v2", "Temperatur Heimstadion minus Heimatstadion des Gastes zur selben UTC-Stunde", "Open-Meteo, Datenstand v2", "Eigene Definition, nicht an v1 angepasst; leer ohne belegte Anstoßzeit"],
            ["w_temp_diff_away", "Temperaturdifferenz aus v1 (nur Vergleich)", "Datei / Open-Meteo", "21.561 Werte aus der Datei, Rechenweg ungeklärt; 28 dort fehlende Werte nachträglich aus Open-Meteo berechnet"],
            ["ghost", "15.03.2020–30.06.2021", "Spieldatum", "Pauschale Regel, kein bestätigter Zuschauerstatus"],
            ["strdiff", "Mittlere saisonale xG-Differenz Heim minus Gast", "Understat, gesamte Saison", "Vor den UI-Filtern berechnet"]
        ] };
    t.body.append(renderTable(data));
    t.setTable(() => data);
    ctx.grid.append(model.el, t.el);
    charts(ctx);
    explorer(ctx);
}
