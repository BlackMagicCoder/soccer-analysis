import { understatColumnKeys } from "../src/data/sources";
import type { Plugin } from "vite";
import {
  integerColumns,
  flagColumns,
  numericColumns,
  type KickoffClass,
  type MatchesResponse,
  type MetaResponse,
  type QualityResponse,
  type ModelsResponse,
  type StadiumsResponse,
} from "../src/api/types";
import { parseFilter } from "../src/state/filters";
import { decodeMatches, selectRows } from "../src/data/dataset";
export function generateMock() {
  let seed = 20261112;
  const random = () => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 4294967296;
  };
  const leagues = [
    { id: 1, key: "EPL", name: "Premier League" },
    { id: 2, key: "Serie A", name: "Serie A" },
    { id: 3, key: "Bundesliga", name: "Bundesliga" },
    { id: 4, key: "La Liga", name: "La Liga" },
    { id: 5, key: "Ligue 1", name: "Ligue 1" },
  ];
  const teams = leagues.flatMap((l) =>
    Array.from({ length: 10 }, (_, i) => `${l.name} Team ${i + 1}`),
  );
  const columns = { date: [] } as unknown as MatchesResponse["columns"];
  for (const k of [...integerColumns, ...flagColumns, ...numericColumns])
    columns[k] = [];
  columns.kickoff_utc = [];
  columns.kickoff_class = [];
  for (let season = 2014; season <= 2025; season++)
    for (let round = 0; round < 25; round++)
      for (let league = 1; league <= 5; league++) {
        const i = columns.date.length;
        const date = new Date(
          Date.UTC(season, 7 + Math.floor(round / 3), 1 + (round % 3) * 8, 15),
        );
        const ghost = Number(
          date.toISOString().slice(0, 10) >= "2020-03-15" &&
            date.toISOString().slice(0, 10) <= "2021-06-30",
        );
        const home = (league - 1) * 10 + (round % 10),
          away =
            (league - 1) * 10 + ((round + 1 + Math.floor(random() * 8)) % 10);
        const hg = Math.floor(random() * 5),
          ag = Math.floor(random() * 4);
        const row: Record<string, number | null> = {
          game_id: i + 1,
          league,
          season,
          home_team: home,
          away_team: away,
          home_goals: hg,
          away_goals: ag,
          home_points: hg > ag ? 3 : hg === ag ? 1 : 0,
          away_points: ag > hg ? 3 : hg === ag ? 1 : 0,
          is_derby: Number(i % 13 === 0),
          ghost,
          home_xg: random() * 4,
          away_xg: random() * 3,
          home_xpts: random() * 3,
          away_xpts: random() * 3,
          home_ppda: i % 19 === 0 ? null : 5 + random() * 15,
          away_ppda: i % 23 === 0 ? null : 5 + random() * 15,
          home_deep: Math.floor(random() * 20),
          away_deep: Math.floor(random() * 20),
          travel_km: i % 31 === 0 ? null : 20 + random() * 1000,
          strdiff: i % 37 === 0 ? null : random() * 2 - 1,
          w_temp: i % 29 === 0 ? null : -5 + random() * 40,
          w_wind: i % 29 === 0 ? null : random() * 35,
          w_precip_2h: i % 29 === 0 ? null : random() * 5,
          w_temp_diff_away: i % 29 === 0 ? null : random() * 20 - 10,
          goals_mismatch: Number(i === 7),
        };
        // Synthetische Herkunftsklassen: ab 2019 meist belegt, davor abgeleitet, einzelne ohne Uhrzeit.
        const kclass: KickoffClass = i % 41 === 0 ? "widerspruechlich" : i % 43 === 0 ? (season < 2019 ? "unsicher" : "widerspruechlich") : season >= 2019 ? (i % 11 === 0 ? "football-data" : "bestaetigt") : i === 3 ? "fehlend" : "versatz-korrigiert";
        const timed = ["bestaetigt", "football-data", "versatz-korrigiert"].includes(kclass);
        for (const k of ["w_temp", "w_wind", "w_precip_2h", "w_temp_diff_away"]) row[k + "_v2"] = timed && row[k] !== null ? row[k]! + (kclass === "bestaetigt" ? 0 : 0.7) : null;
        columns.kickoff_utc.push(timed ? new Date(date.getTime() - (season < 2019 ? 3600e3 : 0)).toISOString().slice(0, 16) : null);
        columns.kickoff_class.push(kclass);
        columns.date.push(date.toISOString().slice(0, 16));
        for (const k of integerColumns) columns[k].push(row[k]!);
        for (const k of flagColumns) columns[k].push(row[k]!);
        for (const k of numericColumns) columns[k].push(row[k]);
      }
  const matches: MatchesResponse = {
    data_version: 1,
    datenstand: "v2",
    n: columns.date.length,
    teams,
    columns,
  };
  const meta: MetaResponse = {
    data_version: 1,
    updated_at: "2026-11-12T10:00:00Z",
    n_matches: matches.n,
    n_teams: teams.length,
    n_stadiums: teams.length,
    date_min: columns.date[0].slice(0, 10),
    date_max: columns.date.at(-1)!.slice(0, 10),
    seasons: Array.from({ length: 12 }, (_, i) => 2014 + i),
    leagues,
    ghost_period: ["2020-03-15", "2021-06-30"],
    datenstand: "v2",
    weather_counts: {
      all: columns.kickoff_utc.filter((v) => v !== null).length,
      verified: columns.kickoff_class.filter((k) => k === "bestaetigt" || k === "football-data").length,
    },
  };
  const stadiums: StadiumsResponse = {
    data_version: 1,
    stadiums: teams.map((team, i) => ({
      team,
      league: Math.floor(i / 10) + 1,
      venue: `Stadion ${i + 1}`,
      city: `Stadt ${i + 1}`,
      lat: 40 + i * 0.2,
      lon: -3 + i * 0.3,
    })),
  };
  return { meta, matches, stadiums, quality: mockQuality(matches) };
}
/** Qualitätskennzahlen aus den synthetischen Spielen; die Texte der Seite bleiben dieselben. */
function mockQuality(m: MatchesResponse): QualityResponse {
  const c = m.columns, keys: KickoffClass[] = ["bestaetigt", "football-data", "versatz-korrigiert", "unsicher", "widerspruechlich", "fehlend"];
  const count = (pred: (i: number) => boolean) => c.date.filter((_, i) => pred(i)).length;
  const groups = new Map<string, number>();
  c.kickoff_class.forEach((k, i) => { const key = `${c.season[i]}|${c.league[i]}|${k}`; groups.set(key, (groups.get(key) ?? 0) + 1); });
  const timed = (i: number) => c.kickoff_utc[i] !== null;
  const verified = (i: number) => c.kickoff_class[i] === "bestaetigt" || c.kickoff_class[i] === "football-data";
  return {
    data_version: 1, datenstand: "v2", n_matches: m.n, unclassified: 0, weather_without_kickoff: 0,
    classes: keys.map((key) => ({ key, n: count((i) => c.kickoff_class[i] === key) })),
    tiers: { belegt: count(verified), abgeleitet: count((i) => timed(i) && !verified(i)), ohne: count((i) => !timed(i)) },
    by_season_league: [...groups].map(([key, n]) => { const [s, l, k] = key.split("|"); return { season: Number(s), league: Number(l), kickoff_class: k as KickoffClass, n }; }),
    offset_evidence: [1, 2, 3, 5].map((league) => ({ league, evidence: "eigene Ankerspiele", n: count((i) => c.league[i] === league && c.kickoff_class[i] === "versatz-korrigiert") })).concat([{ league: 4, evidence: "andere Ligen derselben Woche", n: count((i) => c.league[i] === 4 && c.kickoff_class[i] === "versatz-korrigiert") }]),
    weather_comparison: ["w_temp", "w_wind", "w_precip_2h", "w_temp_diff_away"].flatMap((field) => ["alle mit Wetter", "bestaetigt", "football-data", "versatz-korrigiert"].map((group) => {
      const n = count((i) => timed(i) && (group === "alle mit Wetter" || c.kickoff_class[i] === group));
      const equal = group === "bestaetigt" ? n : group === "alle mit Wetter" ? count((i) => c.kickoff_class[i] === "bestaetigt") : 0;
      return { field, group, n, equal, share_equal: n ? (equal / n) * 100 : null, median: 0.7, p90: 0.7, max: 0.7 };
    })),
    excluded: c.date.flatMap((d, i) => timed(i) ? [] : [{ game_id: c.game_id[i], league: c.league[i], season: c.season[i], home_team: m.teams[c.home_team[i]], away_team: m.teams[c.away_team[i]], date: d, kickoff_class: c.kickoff_class[i]!, reason: c.kickoff_class[i] === "unsicher" ? "Versatz der Woche nicht belegt" : c.kickoff_class[i] === "fehlend" ? "Uhrzeit 0:00 am Spieltag laut football-data (Platzhalter, keine Anstoßzeit)" : "Understat und football-data weichen um 120 Minuten ab" }]),
    goal_mismatches: [{ game_id: 8, league: c.league[7], season: c.season[7], home_team: m.teams[c.home_team[7]], away_team: m.teams[c.away_team[7]], date: c.date[7].slice(0, 10), goals: `${c.home_goals[7]}:${c.away_goals[7]}`, points: `${c.home_points[7]}:${c.away_points[7]}`, goals_football_data: "0:3", kickoff_class: c.kickoff_class[7]! }],
    source: { name: "football-data.co.uk", url: "https://www.football-data.co.uk/", content: "Ergebnisse", retrieval: "Mockdaten", license: "Nur synthetische Entwicklungsdaten" },
  };
}
export function mockApi(): Plugin {
  const { meta, matches, stadiums, quality } = generateMock();
  const dataset = decodeMatches(matches);
  return {
    name: "development-mock-api",
    apply: "serve",
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        const url = new URL(req.url ?? "/", "http://localhost");
        if (!url.pathname.startsWith("/api/")) return next();
        let body: unknown;
        if (url.pathname === "/api/meta") body = meta;
        else if (url.pathname === "/api/source/understat") body = {data_version:1,n:matches.n,teams:matches.teams,source:{name:"Understat",url:"https://understat.com/",content:"Spielstatistiken",retrieval:"Mockdaten aus dem lokalen Spielbestand",license:"Nur synthetische Entwicklungsdaten"},columns:{...Object.fromEntries(understatColumnKeys.map(k=>[k,matches.columns[k]])),kickoff_utc:matches.columns.kickoff_utc,kickoff_class:matches.columns.kickoff_class}};
        else if (url.pathname === "/api/source/wikidata") body = {data_version:1,n_teams:stadiums.stadiums.length,n_venues:stadiums.stadiums.length,source:{name:"Wikidata",url:"https://www.wikidata.org/",content:"Stadion-Stammdaten",retrieval:"Mockdaten aus dem lokalen Stadionbestand",license:"CC0 (Quelle); Mockdaten synthetisch"},stadiums:stadiums.stadiums.map(({league,...s},i)=>({...s,wikidata:`Q${1000+i}`}))};
        else if (url.pathname === "/api/quality") body = quality;
        else if (url.pathname === "/api/source/open-meteo") body = {data_version:1,n:matches.n,datenstand:"v2",n_without_kickoff:quality.tiers.ohne,source:{name:"Open-Meteo",url:"https://open-meteo.com/",content:"Wetterabfragen",retrieval:"Mockdaten aus vorhandenen Wetterwerten",license:"CC BY 4.0 (Quelle); Mockdaten synthetisch"},query:{endpoint:"https://archive-api.open-meteo.com/v1/archive",model:"best_match",variables:{w_temp:"temperature_2m",w_wind:"wind_speed_10m",w_precip_2h:"precipitation: Summe aus zwei Stunden"},timezone:"UTC",delay_days:5},columns:{time:matches.columns.date.map(d=>d.slice(0,13)+":00"),lat:matches.columns.home_team.map(i=>stadiums.stadiums[i].lat),lon:matches.columns.home_team.map(i=>stadiums.stadiums[i].lon),w_temp:matches.columns.w_temp_v2,w_wind:matches.columns.w_wind_v2,w_precip_2h:matches.columns.w_precip_2h_v2,league:matches.columns.league,season:matches.columns.season,kickoff_class:matches.columns.kickoff_class},example:{latitude:52.5,longitude:13.4,timezone:"GMT",hourly_units:{time:"iso8601",temperature_2m:"?C"},hourly:{time:["2026-01-01T15:00"],temperature_2m:[4.2]},truncated:true}};
        else if (url.pathname === "/api/matches") body = matches;
        else if (url.pathname === "/api/stadiums") body = stadiums;
        else if (url.pathname === "/api/models") {
          const filter = parseFilter(
            "?" +
              new URLSearchParams({
                l: url.searchParams.get("leagues") ?? "",
                von: url.searchParams.get("season_from") ?? "",
                bis: url.searchParams.get("season_to") ?? "",
                geister:
                  url.searchParams.get("ghost") === "only"
                    ? "nur"
                    : url.searchParams.get("ghost") === "exclude"
                      ? "ohne"
                      : "mit",
              }),
            meta,
          );
          const n = selectRows(dataset, filter).length;
          body = {
            data_version: 1,
            filter: {
              leagues: filter.leagues,
              season_from: filter.seasonFrom,
              season_to: filter.seasonTo,
              ghost: filter.ghost,
            },
            n,
            models: {
              f1_cold_hot: {
                kind: "poisson",
                outcome: "goals",
                n,
                controls: ["strdiff", "league", "ghost"],
                terms: [
                  { name: "cold", coef: -0.0764, p: 0.0003, effect_pct: -7.35 },
                ],
              },
            },
            errors: {},
          } satisfies ModelsResponse;
        } else {
          res.statusCode = 404;
          body = { detail: "API-Endpunkt nicht gefunden." };
        }
        res.setHeader("Content-Type", "application/json; charset=utf-8");
        res.end(JSON.stringify(body));
      });
    },
  };
}
