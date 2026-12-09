import { fmt } from "../charts/ec";
import { el, type Ctx } from "../ui/layout";
import { kpi, tile } from "../ui/tile";
import { sourceTable } from "../ui/source-table";
import { originTile } from "../ui/origin";
import { weatherColumnKeys } from "../data/sources";
import { bins } from "../data/explore";
import { base } from "../charts/ec";
import { classBadge, tierCounts } from "../data/kickoff";
export const weatherTableKeys = weatherColumnKeys;
export default function openmeteo(ctx: Ctx) {
    const r = ctx.openmeteo!, all = ctx.weatherRows!;
    const v2 = r.datenstand === "v2";
    const band = el("div", "kpis span-full");
    const k = { n: kpi("Abfragen in der Auswahl"), belegt: kpi("je Spiel belegte Uhrzeit"), abgeleitet: kpi("abgeleitete Uhrzeit"), ohne: kpi("Spiele ohne Wetter"), span: kpi("Zeitraum") };
    band.append(...Object.values(k).map((x) => x.el));
    ctx.grid.append(originTile("open-meteo"), band);
    const t = tile({ title: "So entstehen die Werte", span: "two-thirds", source: "open-meteo", describe: { field: "query", view: "Abfrageparameter" } });
    const dl = el("dl");
    for (const [key, v] of [["Endpunkt", r.query.endpoint], ["Modell", r.query.model], ["Variablen", Object.entries(r.query.variables).map(([k, v]) => `${k}: ${v}`).join("; ")], ["Zeitzone", r.query.timezone], ["Verzögerung", `${r.query.delay_days} Tage`]])
        dl.append(el("dt", "", key), el("dd", "", v));
    t.body.append(dl, el("p", "", v2
        ? "Jede Abfrage nutzt Ort (Koordinaten des Heimstadions) und Zeitpunkt (Anstoßzeit in UTC laut Datenstand v2, volle Stunde). Spiele ohne belegbare Anstoßzeit bekommen kein Wetter und fehlen hier. Teams und Ergebnisse sind nicht enthalten."
        : "Jede Abfrage nutzt Ort (Koordinaten des Heimstadions) und Zeitpunkt (Uhrzeit laut Understat, ohne geprüfte Zeitzone). Teams und Ergebnisse sind nicht enthalten."));
    const links = el("p", "links");
    const a = el("a", "", "Datenqualität: Herkunft der Anstoßzeiten und Vergleich v1 gegen v2");
    a.href = "datenqualitaet.html";
    links.append(a);
    t.body.append(links);
    const example = tile({ title: "Beispiel einer Rohantwort", span: "third", source: "open-meteo", describe: { field: "example", view: "JSON" } });
    example.body.append(el("pre", "raw-response", r.example ? JSON.stringify(r.example, null, 2) : "Keine Rohantwort im lokalen Zwischenspeicher. Die Rohantworten des v2-Abrufs liegen unter data/extern/open-meteo/ und werden nicht ausgeliefert."));
    ctx.grid.append(t.el, example.el);
    const hists = [{ key: "w_temp", title: "Temperatur (°C)", from: -10, to: 40, width: 2 }, { key: "w_wind", title: "Wind (km/h)", from: 0, to: 60, width: 3 }, { key: "w_precip_2h", title: "Niederschlag in zwei Stunden (mm)", from: 0, to: 10, width: .5 }] as const;
    const charts = hists.map((spec) => {
        const h = tile({ title: spec.title, span: "third", chartHeight: 260, source: "open-meteo", describe: { field: spec.key, view: "Histogramm" } });
        ctx.grid.append(h.el);
        return { spec, h };
    });
    const headers = ["Zeit (UTC)", "Breite", "Länge", "Temperatur (°C)", "Wind (km/h)", "Niederschlag (mm)", "Herkunft Anstoß"];
    let selected: Uint32Array = new Uint32Array();
    const table = sourceTable({ title: "Wetterabfragen", span: "full", source: "open-meteo", describe: { field: [...weatherTableKeys, "kickoff_class"].join(", "), view: "Tabelle" } }, headers,
        () => Array.from(selected, (i) => { const x = all[i]; return [...weatherTableKeys.map(k => typeof x[k] === "number" && !Number.isFinite(x[k]) ? null : x[k]), classBadge(x.kclass)]; }));
    ctx.grid.append(table.el);
    ctx.onUpdate((rows) => {
        selected = rows;
        const picked = Array.from(rows, (i) => all[i]);
        const tiers = tierCounts(picked.map((x) => x.kclass));
        const times = picked.map(x => x.time).sort();
        k.n.set(fmt(rows.length), ctx.filter().weather === "verified" ? "nur je Spiel belegte Uhrzeit" : "alle Spiele mit Wetter");
        k.belegt.set(v2 ? fmt(tiers.belegt) : "—", "football-data.co.uk, je Spiel");
        k.abgeleitet.set(v2 ? fmt(tiers.abgeleitet) : "—", "Versatz je Liga und Woche");
        k.ohne.set(v2 && r.n_without_kickoff != null ? fmt(r.n_without_kickoff) : "—", "gesamt, ohne belegbare Uhrzeit");
        k.span.set(times.length ? `${times[0].slice(0, 4)}–${times.at(-1)!.slice(0, 4)}` : "—", times.length ? `${times[0].slice(0, 10)} bis ${times.at(-1)!.slice(0, 10)} (UTC)` : "");
        for (const { spec, h } of charts) {
            const bn = bins(picked.map(x => x[spec.key]), spec.from, spec.to, spec.width);
            const labels = bn.bins.map((v, i) => i === 0 ? `< ${v.to}` : i === bn.bins.length - 1 ? `≥ ${v.from}` : `${v.from}–${v.to}`);
            h.chart!.setOption(base({ grid: { bottom: 65 }, tooltip: { trigger: "axis" }, dataZoom: [{ type: "inside" }, { type: "slider", height: 16, bottom: 5 }], xAxis: { type: "category", data: labels }, yAxis: { type: "value" }, series: [{ type: "bar", name: "Abfragen", data: bn.bins.map(v => v.n) }] }), true);
            h.setTable(() => ({ headers: ["Klasse", "Abfragen"], rows: bn.bins.map((v, i) => [labels[i], v.n]) }));
            h.setFooter(`Offene Randklassen · ${fmt(bn.missing)} Abfragen ohne Wert`);
        }
        table.refresh();
    });
}
