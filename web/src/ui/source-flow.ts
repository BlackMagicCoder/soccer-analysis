import { el } from "./layout";
export function sourceFlow() {
    const flow = el("div", "source-flow");
    const sources = el("div", "flow-sources");
    for (const name of ["Understat: Spielstatistiken", "Wikidata: Stadion-Stammdaten", "Open-Meteo: Wetterabfragen", "football-data.co.uk: nur Gegenprüfung von Datum, Toren und Anstoßzeit"])
        sources.append(el("div", "flow-box", name));
    const join = el("div", "flow-box");
    join.append(el("strong", "", "Verknüpfung"), el("p", "", "Teamname → Stadion"), el("p", "", "Understat-Uhrzeit, geprüft oder korrigiert → Anstoßzeit in UTC"), el("p", "", "Stadionkoordinaten + Anstoßzeit in UTC → Wetterabfrage"));
    flow.append(sources, el("span", "flow-arrow", "→"), join, el("span", "flow-arrow", "→"), el("div", "flow-box", "Verknüpfte Spieltabelle"), el("span", "flow-arrow", "→"), el("div", "flow-box", "Auswertung (folgt)"));
    return flow;
}
