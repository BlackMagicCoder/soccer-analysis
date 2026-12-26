import { amber, base, fmt, ink, leagueColors, pitch } from "../charts/ec";
import data from "../content/zeit-auswertung.json";
import { el, type Ctx } from "../ui/layout";
import { renderTable, tile as rawTile, type TileOptions } from "../ui/tile";

// Alle Zahlen stammen aus scripts/zeit_auswertung.py; hier wird nichts gerechnet außer Rundung.
const { blocks, phases, effects, course, lastDay, leagues, totals, significance } = data;
const away = "#3f7fd0";
// Feste Beschriftungsseite je Liga, damit sich die Namen im Blasendiagramm möglichst nicht überdecken.
const LEAGUES = [[1, "Premier League", "top"], [2, "Serie A", "bottom"], [3, "Bundesliga", "top"], [4, "La Liga", "left"], [5, "Ligue 1", "right"]] as const;
const pct = (v: number) => `${fmt(v, 1)} %`;
const signed = (v: number, digits: number) => (v > 0 ? "+" : v < 0 ? "−" : "") + fmt(Math.abs(v), digits);

function tile(o: TileOptions, belief: string, answer: string, summary: string) {
  const t = rawTile(o);
  const text = el("div", "finding");
  text.append(el("p", "muted", `Bauchgefühl: „${belief}“`), el("p", "finding-answer", answer));
  t.body.prepend(text);
  const short = el("p", "finding-summary");
  short.append(el("strong", "", "In einem Satz: "), summary);
  t.body.append(short);
  return t;
}
const blockLabels = blocks.map((b) => b.label.slice(0, 5) + (b.ghost ? "\nohne" : b.label.includes("mit") ? "\nmit" : ""));
// Auf schmalen Bildschirmen passen die Beschriftungen nur schräg.
const narrow = window.matchMedia("(max-width: 640px)").matches;
const xAxis = (labels: string[], name: string) => ({
  type: "category", data: narrow ? labels.map((l) => l.replace("\n", " ")) : labels, name, nameLocation: "middle", nameGap: narrow ? 66 : 36, nameTextStyle: { color: ink, fontSize: 12 },
  axisLabel: { interval: 0, fontSize: narrow ? 10 : 11, rotate: narrow ? 45 : 0, color: ink },
});
const yName = (name: string) => ({ name, nameLocation: "end", nameGap: 12, nameTextStyle: { color: ink, fontSize: 12, align: "left", padding: [0, 0, 0, -40] } });
const chartGrid = { left: 50, right: 16, top: 58, bottom: narrow ? 88 : 58 };

function ghostGames() {
  const t = tile({ title: "Was passiert, wenn man die Fans wegnimmt?", chartHeight: 320, filename: "geisterspiele" },
    "Die Fans sind der zwölfte Mann.",
    `Stimmt. Ohne Fans fiel die Heimsiegquote von ${pct(phases.vor.homeWin)} auf ${pct(phases.ohne.homeWin)}, danach stieg sie wieder auf ${pct(phases.nach.homeWin)}. Der Vorsprung des Heimteams bei den Torchancen (xG) halbierte sich von ${fmt(phases.vor.xgDiff, 2)} auf ${fmt(phases.ohne.xgDiff, 2)}.`,
    "Ohne Fans im Stadion war es deutlich weniger wert, zu Hause zu spielen.");
  const first = blocks.findIndex((b) => b.ghost), last = blocks.map((b) => b.ghost).lastIndexOf(true);
  t.chart!.setOption(base({
    legend: { top: 0, right: 0 },
    grid: chartGrid,
    tooltip: { trigger: "axis", valueFormatter: pct },
    xAxis: xAxis(blockLabels, "Saison (mit / ohne = Fans im Stadion)"),
    yAxis: { type: "value", ...yName("Anteil der Spiele"), min: 20, max: 50, axisLabel: { formatter: "{value} %" } },
    series: [
      { type: "line", name: "Heimsiege", color: pitch, symbol: "circle", symbolSize: 8, lineStyle: { width: 2 }, data: blocks.map((b) => b.homeWin),
        markArea: { silent: true, itemStyle: { color: "rgba(217,154,28,.2)" }, label: { color: ink, fontSize: 11, position: "insideTop" }, data: [[{ name: "ohne Fans", xAxis: first }, { xAxis: last }]] } },
      { type: "line", name: "Auswärtssiege", color: away, symbol: "diamond", symbolSize: 9, lineStyle: { width: 2 }, data: blocks.map((b) => b.awayWin) },
    ],
  }), true);
  t.setTable(() => ({ headers: ["Saison", "Spiele", "Heimsiege %", "Auswärtssiege %", "xG-Differenz Heim − Gast"], rows: blocks.map((b) => [b.label, b.n, b.homeWin, b.awayWin, b.xgDiff]) }));
  const e = effects.homeWin.vor, s = effects.homeWinStrict.vor;
  t.setFooter(`Quelle: Understat · Achse beginnt bei 20 % · Bei gleicher Teamstärke und Liga: ${signed(-e.b, 1)} Prozentpunkte gegenüber vorher (95 %-Bereich ${signed(-e.hi, 1)} bis ${signed(-e.lo, 1)}). Nur Neustart 2020 und Januar bis April 2021 gerechnet: ${signed(-s.b, 1)}.`);
  return t;
}

function cards() {
  const t = tile({ title: "Pfeifen Schiedsrichter ohne Fans anders?", chartHeight: 320, filename: "gelbe-karten" },
    "Der Schiri lässt sich vom Publikum nicht beeinflussen.",
    `Die Daten sprechen dagegen. Mit Fans sieht das Gastteam pro Spiel rund ${fmt(phases.vor.yellowDiff, 2)} Gelbe Karten mehr als das Heimteam. Ohne Fans war der Unterschied praktisch weg (${fmt(phases.ohne.yellowDiff, 2)}), mit den Fans kam er vollständig zurück (${fmt(phases.nach.yellowDiff, 2)}).`,
    "Mit Fans sehen die Gäste öfter Gelb als das Heimteam, ohne Fans war das ausgeglichen.");
  t.chart!.setOption(base({
    grid: chartGrid,
    legend: { top: 0, right: 0 },
    tooltip: { trigger: "axis", formatter: (ps: { dataIndex: number }[]) => {
      const b = blocks[ps[0].dataIndex];
      return `<b>${b.label}</b> · ${fmt(b.n)} Spiele<br>Gelb Gast ${fmt(b.yellowAway, 2)}, Heim ${fmt(b.yellowHome, 2)}<br>Unterschied ${signed(b.yellowDiff, 2)} (±${fmt(b.yellowCi, 2)})`;
    } },
    xAxis: { ...xAxis(blockLabels, "Saison (mit / ohne = Fans im Stadion)"), axisLine: { onZero: false } },
    yAxis: { type: "value", ...yName(narrow ? "Mehr Gelb für den Gast" : "Mehr Gelbe Karten für den Gast, pro Spiel"), axisLabel: { formatter: (v: number) => signed(v, 1) } },
    series: [false, true].map((ghost) => ({
      type: "bar", stack: "s", name: ghost ? "ohne Fans" : "mit Fans", color: ghost ? amber : pitch, barMaxWidth: 26,
      label: { show: ghost, position: "top", color: ink, fontSize: 11, formatter: (p: { value: number }) => signed(p.value, 2) },
      data: blocks.map((b) => (b.ghost === ghost ? b.yellowDiff : null)),
    })),
  }), true);
  t.setTable(() => ({ headers: ["Saison", "Spiele", "Gelb Heim", "Gelb Gast", "Gast − Heim", "95 % ±"], rows: blocks.map((b) => [b.label, b.n, b.yellowHome, b.yellowAway, b.yellowDiff, b.yellowCi]) }));
  const raw = effects.yellowDiff.vor.b, left = effects.yellowDiffControlled.vor.b;
  t.setFooter(`Quelle: football-data.co.uk · Gelbe Karten Gast minus Heim je Spiel · Ein Teil kommt vom Spiel selbst: Heimteams waren ohne Fans auch weniger überlegen. Rechnet man Schüsse, Chancen und Fouls heraus, bleiben ${fmt(left, 2)} von ${fmt(raw, 2)} Karten Unterschied zu vorher.`);
  return t;
}

function lastMatchday() {
  const higher = lastDay.perSeason.filter((s) => s.last > s.rest).length;
  const t = tile({ title: "Ändert sich der Fußball im Lauf einer Saison?", chartHeight: 320, filename: "saisonverlauf" },
    "Zum Saisonende geht es um alles, da wird vorsichtig gespielt.",
    `Im Gegenteil. Von August bis April bleibt die Torzahl fast gleich, am letzten Spieltag springt sie auf ${fmt(lastDay.goals, 2)} Tore pro Spiel (sonst ${fmt(lastDay.rest, 2)}). Das gilt in allen fünf Ligen und in ${higher} von ${lastDay.perSeason.length} Saisons.`,
    "Am letzten Spieltag fallen deutlich mehr Tore als im Rest der Saison.");
  t.chart!.setOption(base({
    grid: { ...chartGrid, top: 40 },
    tooltip: { trigger: "axis", formatter: (ps: { dataIndex: number }[]) => {
      const c = course[ps[0].dataIndex];
      return `<b>${c.label}</b> · ${fmt(c.n)} Spiele<br>Tore ${fmt(c.goals, 2)} (±${fmt(c.ci, 2)})<br>xG ${fmt(c.xg, 2)}`;
    } },
    xAxis: xAxis(course.map((c) => c.label.replace(" ", "\n")), "Monat im Saisonverlauf"),
    yAxis: { type: "value", ...yName("Tore pro Spiel"), min: 0 },
    series: [{ type: "bar", name: "Tore pro Spiel", barMaxWidth: 34,
      label: { show: true, position: "top", color: ink, fontSize: 11, formatter: (p: { value: number }) => fmt(p.value, 2) },
      data: course.map((c, i) => ({ value: c.goals, itemStyle: { color: i === course.length - 1 ? pitch : "#a9bfae" } })) }],
  }), true);
  t.setTable(() => ({ headers: ["Abschnitt", "Spiele", "Tore pro Spiel", "95 % ±", "xG pro Spiel", "Heimsiege %"], rows: course.map((c) => [c.label, c.n, c.goals, c.ci, c.xg, c.homeWin]) }));
  t.setFooter(`Quelle: Understat · Tore pro Spiel, ohne Saison 2019/20 und ohne Geisterspiele · Letzter Spieltag: ${fmt(lastDay.n)} Spiele, ${signed(lastDay.b, 2)} Tore (95 %-Bereich ${signed(lastDay.lo, 2)} bis ${signed(lastDay.hi, 2)}). Warum das so ist, zeigen die Daten nicht.`);
  return t;
}

function leagueMotion() {
  const seasons = totals.map((s) => s.season), a = totals[0], z = totals[totals.length - 1];
  const t = tile({ title: "Wie haben sich die fünf Ligen seit 2014 bewegt?", chartHeight: 360, filename: "ligen-im-zeitraffer" },
    "Fußball ist heute schneller und offensiver.",
    `Nur halb. Alle Ligen pressen weniger hoch (PPDA ${fmt(a.ppda, 1)} → ${fmt(z.ppda, 1)}). Die erwarteten Tore steigen um ${fmt((z.xg / a.xg - 1) * 100)} %, die echten Tore aber nur um ${fmt((z.goals / a.goals - 1) * 100)} %, und geschossen wird so oft wie früher (${fmt(a.shots, 1)} → ${fmt(z.shots, 1)} Schüsse).`,
    "Die Teams greifen den Gegner heute später an, und es fallen nur wenig mehr Tore als 2014.");
  let step = seasons.length - 1, measure: "xg" | "goals" = "xg", timer: ReturnType<typeof setInterval> | undefined;

  const controls = el("div", "motion-controls");
  const play = el("button", "", "▶ Abspielen");
  play.type = "button";
  const range = el("input");
  range.type = "range"; range.min = "0"; range.max = String(step); range.value = String(step);
  range.setAttribute("aria-label", "Saison");
  const now = el("strong", "motion-season");
  const buttons = ([["xg", "Erwartete Tore (xG)"], ["goals", "Echte Tore"]] as const).map(([key, label]) => {
    const b = el("button", "", label);
    b.type = "button";
    b.addEventListener("click", () => { measure = key; draw(); });
    return [key, b] as const;
  });
  controls.append(play, range, now, ...buttons.map(([, b]) => b));
  t.body.insertBefore(controls, t.body.children[1]);

  const draw = () => {
    range.value = String(step);
    range.setAttribute("aria-valuetext", seasons[step]);
    now.textContent = seasons[step];
    for (const [key, b] of buttons) b.setAttribute("aria-pressed", String(key === measure));
    t.chart!.setOption(base({
      animationDurationUpdate: 700,
      grid: { left: 50, right: 24, top: 40, bottom: 52 },
      tooltip: { trigger: "item", formatter: (p: { seriesName: string; data: { row?: (typeof leagues)[number] } }) => {
        const r = p.data.row;
        return r ? `<b>${p.seriesName}</b> ${r.season}<br>PPDA ${fmt(r.ppda, 1)}<br>xG ${fmt(r.xg, 2)} · Tore ${fmt(r.goals, 2)}<br>Schüsse ${fmt(r.shots, 1)} · Fouls ${fmt(r.fouls, 1)}` : "";
      } },
      xAxis: { type: "value", min: 7, max: 14, name: narrow ? "← viel Pressing · PPDA · wenig →" : "← viel Pressing     PPDA (Gegnerpässe je Abwehraktion)     wenig Pressing →", nameLocation: "middle", nameGap: 30, nameTextStyle: { color: ink, fontSize: 12 } },
      yAxis: { type: "value", min: 2.1, max: 3.6, interval: 0.3, ...yName(measure === "xg" ? "Erwartete Tore (xG) pro Spiel" : "Tore pro Spiel") },
      series: LEAGUES.flatMap(([id, name, side]) => {
        const rows = leagues.filter((r) => r.league === id).slice(0, step + 1), r = rows[rows.length - 1], color = leagueColors[id];
        return [
          { id: `spur-${id}`, type: "line", silent: true, symbol: "none", animation: false, color, lineStyle: { width: 1.5, opacity: 0.35 }, data: rows.map((x) => [x.ppda, x[measure]]) },
          { id: `liga-${id}`, type: "scatter", name, color, symbolSize: 20, z: 5, itemStyle: { borderColor: "#fcfcf8", borderWidth: 2 },
            label: { show: true, position: side, formatter: name, color: ink, fontSize: 11 },
            data: [{ value: [r.ppda, r[measure]], row: r }] },
        ];
      }),
    }));
  };
  const stop = () => { clearInterval(timer); timer = undefined; play.textContent = "▶ Abspielen"; };
  play.addEventListener("click", () => {
    if (timer) return stop();
    if (step === seasons.length - 1) step = 0;
    play.textContent = "❚❚ Pause";
    draw();
    timer = setInterval(() => { step++; draw(); if (step === seasons.length - 1) stop(); }, 1000);
  });
  range.addEventListener("input", () => { stop(); step = Number(range.value); draw(); });
  draw();
  t.setTable(() => ({ headers: ["Saison", "Liga", "PPDA (Median)", "xG pro Spiel", "Tore pro Spiel", "Schüsse", "Fouls"], rows: leagues.map((r) => [r.season, LEAGUES.find(([id]) => id === r.league)![1], r.ppda, r.xg, r.goals, r.shots, r.fouls]) }));
  t.setFooter(`Quellen: Understat (PPDA, xG, Tore), football-data.co.uk (Schüsse, Fouls) · Vorsicht beim Deuten: Understat kann sein xG-Modell geändert haben. PPDA zählt Fouls mit, und die gehen zurück (${fmt(a.fouls, 1)} → ${fmt(z.fouls, 1)} pro Spiel).`);
  return t;
}

const pValue = (p: number) => (p < 0.001 ? "unter 0,001" : fmt(p, 3));
function significanceTable() {
  const g = significance.ghost, tr = significance.trends;
  const row = (what: string, compare: string, e: { b: number; lo: number; hi: number; p: number }, digits: number, unit: string) => [
    what, compare, `${signed(e.b, digits)}${unit}`, `${signed(e.lo, digits)} bis ${signed(e.hi, digits)}`, pValue(e.p),
    e.p >= 0.05 ? "nein, kann Zufall sein" : e.p >= 0.01 ? "ja, aber knapper" : "ja, deutlich"];
  const table = {
    headers: ["Kennzahl", "Vergleich", "Unterschied", "95 %-Bereich", "p-Wert", "Aussagekräftig?"],
    // Nur Kennzahlen, die oben auch als Diagramm zu sehen sind.
    rows: [
      row("Heimsiege", "ohne gegen mit Fans", g.homeWin, 1, " Prozentpunkte"),
      row("Mehr Gelbe Karten für den Gast", "ohne gegen mit Fans", g.yellowDiff, 2, " pro Spiel"),
      row("Tore", "letzter Spieltag gegen Rest", significance.lastDay, 2, " pro Spiel"),
      row("Pressing (PPDA)", "Trend seit 2014/15", tr.ppda, 2, " pro Saison"),
      row("Erwartete Tore (xG)", "Trend seit 2014/15", tr.xg, 3, " pro Saison"),
      row("Tore", "Trend seit 2014/15", tr.goals, 3, " pro Saison"),
    ],
  };
  const t = rawTile({ title: "Wie sicher sind die Ergebnisse?", span: "full", filename: "signifikanz" });
  const names = (key: "homeWin" | "yellowDiff") => significance.leagues.filter((l) => l[key] >= 0.05).map((l) => LEAGUES.find(([id]) => id === l.league)![1]);
  const text = el("div", "finding");
  text.append(
    el("p", "finding-answer", `Die Phase ohne Fans war kurz, umfasst aber ${fmt(phases.ohne.n)} Spiele. Das reicht für Aussagen über alle fünf Ligen zusammen. In keinem gleich langen Zeitraum mit Fans fielen Heimsiege und Karten-Unterschied so stark. Bei den Heimsiegen gab es aber auch mit Fans schon einen ähnlich großen Ausschlag nach oben (${signed(g.homeWin.placeboMax, 1)} Prozentpunkte), sie schwanken von sich aus stark.`),
    el("p", "muted", "Der p-Wert sagt, wie wahrscheinlich ein mindestens so großer Unterschied durch reinen Zufall wäre. Unter 0,05 gilt ein Ergebnis als signifikant. Im 95 %-Bereich liegt der wahre Unterschied vermutlich; enthält er die 0, ist das Ergebnis unsicher."),
  );
  const r = significance.restart, weak = names("homeWin"), weakCards = names("yellowDiff");
  const limits = el("p", "finding-summary");
  limits.append(el("strong", "", "Wo die Daten nicht reichen: "),
    `Der Neustart 2020 allein hat nur ${fmt(r.n)} Spiele (Heimsiege ${pct(r.homeWin)} ± ${fmt(r.ci, 1)}). Einzeln betrachtet ist der Rückgang der Heimsiege nicht signifikant in: ${weak.join(", ")}. ${weakCards.length ? `Bei den Gelben Karten gilt das für: ${weakCards.join(", ")}.` : "Bei den Gelben Karten ist er in allen fünf Ligen signifikant."} Und: Signifikant heißt nicht, dass die Fans die Ursache waren. Gleichzeitig gab es enge Spielpläne und fünf Wechsel.`);
  t.body.append(text, renderTable(table), limits);
  t.setTable(() => table);
  t.setFooter("p-Werte streng gerechnet: Jede Saison zählt als ein Wert (ohne Fans: 2020/21 gegen die elf übrigen Saisons, nur Spiele mit Fans). 95 %-Bereich bei „ohne gegen mit Fans“ aus Spielwochen (Bootstrap), sonst aus Saisonwerten.");
  return t;
}

export default function auswertung(ctx: Ctx) {

  ctx.grid.append(ghostGames().el, cards().el, lastMatchday().el, leagueMotion().el, significanceTable().el);
  const note = el("p", "finding-note", `Grundlage: ${fmt(data.n)} Spiele, Top-5-Ligen, 2014/15 bis 2025/26. „Ohne Fans“ heißt hier 15.03.2020 bis 30.06.2021 (${fmt(phases.ohne.n)} Spiele); im Herbst 2020 waren teils wieder wenige Fans erlaubt. Zuschauerzahlen liegen nicht vor.`);
  ctx.grid.append(note);
}
