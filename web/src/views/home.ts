import { fmt } from "../charts/ec";
import { el, type Ctx } from "../ui/layout";
import { tile } from "../ui/tile";
import { sourceFlow } from "../ui/source-flow";
import { originOverview } from "../ui/origin";
import { understatColumnKeys, weatherColumnKeys, decodeOpenMeteo } from "../data/sources";
export default function home(ctx: Ctx) {
    const u = ctx.understat!, w = ctx.wikidataSource!, o = ctx.openmeteo!;
    const complete = decodeOpenMeteo(o).filter(r => [r.w_temp, r.w_wind, r.w_precip_2h].every(Number.isFinite)).length;
    const q = ctx.quality;
    ctx.grid.append(originOverview(fmt(u.n), q ? { belegt: fmt(q.tiers.belegt), abgeleitet: fmt(q.tiers.abgeleitet), ohne: fmt(q.tiers.ohne) } : undefined));
    for (const [source, counts, keys, page, label] of [
        [u.source, `${fmt(u.n)} Spiele · ${fmt(u.teams.length)} Teams`, understatColumnKeys.join(", "), "spieldaten", "Spieldaten"],
        [w.source, `${w.n_teams} Teams · ${w.n_venues} Stadien · ${w.stadiums.filter(s => s.wikidata).length} mit Wikidata-ID`, "team, venue, city, lat, lon, wikidata", "stadien", "Stadien"],
        [o.source, `${fmt(o.n)} Abfragen · ${fmt(complete)} vollständig` + (o.n_without_kickoff != null ? ` · ${fmt(o.n_without_kickoff)} Spiele ohne belegbare Uhrzeit und daher ohne Wetter` : ""), weatherColumnKeys.join(", "), "wetter", "Wetter"],
        ...(q ? [[q.source, `${fmt(q.n_matches - q.goal_mismatches.length)} von ${fmt(q.n_matches)} Ergebnissen gleich · ${fmt(q.tiers.belegt)} Anstoßzeiten je Spiel belegt`, "Datum, Teams, Tore, ab 2019/20 Anstoßzeit (nur Abgleich, nicht ausgeliefert)", "datenqualitaet", "Datenqualität"] as const] : []),
    ] as const) {
        const t = tile({ title: source.name === "football-data.co.uk" ? "football-data.co.uk (Gegenprüfung)" : source.name, span: q ? "half" : "third" });
        const dl = el("dl");
        for (const [k, v] of [["Inhalt", source.content], ["Datensätze", counts], ["Felder", keys], ["Abrufweg", source.retrieval], ["Lizenz", source.license]])
            dl.append(el("dt", "", k), el("dd", "", v));
        const a = el("a", "", `Zur Seite ${label}`);
        a.href = `${page}.html`;
        const b = el("a", "", "Zur Quelle");
        b.href = source.url;
        b.target = "_blank";
        b.rel = "noopener";
        const links = el("p", "links");
        links.append(a, b);
        t.body.append(dl, links);
        ctx.grid.append(t.el);
    }
    const flow = tile({ title: "Vom Rohzustand zur Auswertung", span: "full" });
    flow.body.append(sourceFlow());
    const note = tile({ title: "So sind die Seiten aufgebaut", span: "full" });
    note.body.append(el("p", "", "Die Seiten Spieldaten, Stadien und Wetter zeigen jeweils genau eine Quelle; die Seite Datenqualität zeigt, was womit geprüft wurde und wo die Grenzen liegen. Fußzeilen nennen Quelle, Feld und Darstellung. Die Auswertung der verknüpften Daten folgt."));
    ctx.grid.append(flow.el, note.el);
}
