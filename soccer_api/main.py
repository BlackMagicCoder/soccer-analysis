"""Read-only HTTP API with versioned representation caches."""

import csv
import hashlib
import json
import sqlite3
from functools import lru_cache

import pandas as pd
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from starlette.middleware.gzip import GZipMiddleware
from starlette.staticfiles import StaticFiles

from soccer_api.db import ROOT, connect, data_dir
from soccer_api.models import compute
from soccer_api.prepare import LEAGUES, prepared
from soccer_api.policy import ANALYSIS_END, LATEST_SEASON, EARLIEST_SEASON, stadium_frame
from soccer_api.operations import read_status
from soccer_api.seed import KICKOFF_CLASSES, V2_WEATHER

app = FastAPI()
app.add_middleware(GZipMiddleware, minimum_size=1000)
EMPTY = "Noch keine Daten geladen. Bitte zuerst den Startbestand einspielen: uv run python -m soccer_api.seed"
NO_V2 = (
    "Datenstand v2 ist nicht geladen: Herkunft der Anstoßzeiten und v2-Wetter fehlen. "
    "Einspielen mit: uv run python -m soccer_api.seed --v2"
)
WEATHER_PAIRS = [("w_temp", "w_temp_v2", 0.05), ("w_wind", "w_wind_v2", 0.05),
                 ("w_precip_2h", "w_precip_2h_v2", 0.005), ("w_temp_diff_away", "w_temp_diff_away_v2", 0.05)]


def has_v2(df):
    """v2 is loaded once kickoff classes exist; matches added later stay unclassified, never assumed."""
    return "kickoff_quelle" in df.columns and bool(df.kickoff_quelle.notna().any())


def v2_column(df, column):
    return df[column] if column in df.columns else pd.Series(None, index=df.index, dtype=object)


def kickoff_strings(df):
    return [None if pd.isna(v) else str(v)[:16] for v in v2_column(df, "kickoff_utc")]


@app.middleware("http")
async def headers_and_data(request: Request, call_next):
    if request.url.path.startswith("/api/") and request.url.path != "/api/status":
        try:
            with connect() as con:
                con.execute("BEGIN")
                meta = dict(con.execute("SELECT key,value FROM meta"))
                if not con.execute("SELECT COUNT(*) FROM matches").fetchone()[0]:
                    raise sqlite3.OperationalError()
                version = int(meta["data_version"])
                path = (data_dir() / "soccer.db").resolve().as_uri()
                # Load while the version's read transaction is held, avoiding mixed snapshots.
                df = prepared(path, version)
                if df.empty:
                    raise sqlite3.OperationalError()
                stadiums = stadium_frame(df)
            request.state.snapshot = (path, version, meta, df, stadiums)
        except (sqlite3.Error, KeyError, ValueError, OSError):
            return JSONResponse({"detail": EMPTY}, status_code=503, headers={"Cache-Control": "no-cache"})
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-cache"
    return response


def clean(value):
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    if value is None or pd.isna(value):
        return None
    if hasattr(value, "item"):
        return value.item()
    return value


def respond(request, payload, query=(), body=None):
    path, version, *_ = request.state.snapshot
    tag = (
        '"'
        + hashlib.sha256(
            json.dumps([path, version, request.url.path, query], sort_keys=True).encode()
        ).hexdigest()
        + '"'
    )
    headers = {"ETag": tag, "Cache-Control": "no-cache"}
    if tag in [v.strip() for v in request.headers.get("if-none-match", "").split(",")] or (
        request.headers.get("if-none-match") == "*"
    ):
        return Response(status_code=304, headers=headers)
    body = (
        body if body is not None else json.dumps(clean(payload), ensure_ascii=False, allow_nan=False).encode()
    )
    return Response(body, media_type="application/json", headers=headers)


@app.get("/api/meta")
def meta(request: Request):
    _, version, metadata, df, stadiums = request.state.snapshot
    return respond(
        request,
        dict(
            analysis_end=ANALYSIS_END,
            latest_season=LATEST_SEASON,
            data_version=version,
            updated_at=metadata["updated_at"],
            n_matches=len(df),
            n_teams=len(set(df.home_team) | set(df.away_team)),
            n_stadiums=len(stadiums[["lat", "lon"]].dropna().drop_duplicates()),
            date_min=df.date.min().strftime("%Y-%m-%d"),
            date_max=df.date.max().strftime("%Y-%m-%d"),
            seasons=sorted(df.season_id.astype(int).unique()),
            ghost_period=["2020-03-15", "2021-06-30"],
            leagues=[dict(id=k, key=v, name="Premier League" if k == 1 else v) for k, v in LEAGUES.items()],
            datenstand="v2" if has_v2(df) else "v1",
            seed_v2_sha256=metadata.get("seed_v2_sha256"),
            weather_counts=dict(
                all=int(v2_column(df, "wetter_gueltig").fillna(0).astype(int).sum()),
                verified=int(v2_column(df, "wetter_verifiziert").fillna(0).astype(int).sum()),
            ) if has_v2(df) else None,
        ),
    )


@app.get("/api/status")
def status():
    payload = dict(analysis_end=ANALYSIS_END, latest_season=LATEST_SEASON,
                   available=False, n_matches=0, missing_weather=0, missing_coordinates=0,
                   refresh=read_status())
    try:
        with connect() as con:
            metadata = dict(con.execute("SELECT key,value FROM meta"))
            version = int(metadata.get("data_version", 0))
            path = (data_dir() / "soccer.db").resolve().as_uri()
            frame = prepared(path, version)
            payload.update(available=not frame.empty, n_matches=len(frame), data_version=version,
                           missing_weather=int(frame[["w_temp", "w_wind", "w_precip_2h", "w_temp_diff_away"]].isna().any(axis=1).sum()),
                           missing_coordinates=int(frame[["home_lat", "home_lon", "away_lat", "away_lon"]].isna().any(axis=1).sum()),
                           updated_at=metadata.get("updated_at"), datenstand="v2" if has_v2(frame) else "v1")
            if has_v2(frame):
                valid = frame.wetter_gueltig.fillna(0).astype(int)
                payload["weather_v2"] = dict(valid=int(valid.sum()), verified=int(frame.wetter_verifiziert.fillna(0).astype(int).sum()),
                                             without=int((valid == 0).sum()))
    except (sqlite3.Error, OSError, KeyError, ValueError):
        pass
    files = list((data_dir() / "source-cache").glob("*.txt"))
    payload["cache"] = dict(files=len(files), bytes=sum(f.stat().st_size for f in files if f.exists()),
                            league_ttl_hours=20, weather_model="Open-Meteo Standardmodell (best_match)", weather_delay_days=5)
    return JSONResponse(clean(payload), headers={"Cache-Control": "no-cache"})


def understat_columns(df):
    """Shared source columns, preserving the matches representation's order."""
    teams = sorted(set(df.home_team) | set(df.away_team))
    indices = {t: i for i, t in enumerate(teams)}
    cols = dict(
        game_id=df.game_id.tolist(),
        date=df.date.dt.strftime("%Y-%m-%dT%H:%M").tolist(),
        league=pd.to_numeric(df.league_id).astype(int).tolist(),
        season=df.season_id.astype(int).tolist(),
        kickoff_utc=kickoff_strings(df),
        kickoff_class=[None if pd.isna(v) else v for v in v2_column(df, "kickoff_quelle")],
    )
    for side in ("home", "away"):
        cols[f"{side}_team"] = df[f"{side}_team"].map(indices).tolist()
        for short, original in [
            ("goals", "goals"),
            ("points", "points"),
            ("xg", "xg"),
            ("xpts", "expected_points"),
            ("ppda", "ppda"),
            ("deep", "deep_completions"),
        ]:
            vals = df[f"{side}_{original}"]
            cols[f"{side}_{short}"] = (
                [None if pd.isna(v) else int(v) for v in vals]
                if short in ("goals", "points", "deep")
                else vals.round(4).tolist()
            )
    return teams, cols


@lru_cache(maxsize=4)
def match_body(path, version):
    df = prepared(path, version).sort_values(["date", "game_id"])
    teams, cols = understat_columns(df)
    for col in [
        "travel_km",
        "is_derby",
        "ghost",
        "strdiff",
        "w_temp",
        "w_wind",
        "w_precip_2h",
        "w_temp_diff_away",
    ]:
        cols[col] = df[col].round(4 if col == "strdiff" else 2).tolist()
    for col in ("is_derby", "ghost"):
        cols[col] = [None if pd.isna(v) else int(v) for v in cols[col]]
    for col in V2_WEATHER:
        cols[col] = pd.to_numeric(v2_column(df, col)).round(2).tolist()
    cols["goals_mismatch"] = [None if pd.isna(v) else int(v) for v in v2_column(df, "tore_abweichung_football_data")]
    return json.dumps(
        clean(dict(data_version=version, datenstand="v2" if has_v2(df) else "v1", n=len(df), teams=teams,
                   columns=cols)),
        ensure_ascii=False,
        allow_nan=False,
    ).encode()


@app.get("/api/matches")
def matches(request: Request):
    path, version, *_ = request.state.snapshot
    return respond(request, None, body=match_body(path, version))


SOURCES = {
    "understat": dict(name="Understat", url="https://understat.com/",
                      content="Spielstatistiken der Top-5-Ligen",
                      retrieval="Alle Spielwerte aus der Datei Match_statistics_enriched.parquet (zwölf Saisondateien), unverändert in Datenstand v2 übernommen; Datum und Tore mit football-data.co.uk gegengeprüft, xG und PPDA nicht gegenprüfbar; eigener Abruf bei Understat liefert derzeit nur eine Fehlerseite",
                      license="keine dokumentierte API oder Lizenz"),
    "wikidata": dict(name="Wikidata", url="https://www.wikidata.org/wiki/Property:P625",
                     content="Heimstadion, Ort und Koordinaten je Team",
                     retrieval="Alle Werte aus der Datei Match_statistics_enriched.parquet; Herkunft per SPARQL-Abgleich vom 13.11.2026 belegt (docs/stadien-wikidata.csv)",
                     license="CC0"),
    "open-meteo": dict(name="Open-Meteo", url="https://open-meteo.com/en/docs/historical-weather-api",
                       content="Stündliches Wetter am Heimspielort",
                       retrieval="Datenstand v2: für alle Spiele mit Anstoßzeit in UTC vom 06. bis 08.12.2026 neu abgerufen (1.410 Abruffenster); 685 Spiele ohne belegbare Uhrzeit haben kein Wetter",
                       license="CC BY 4.0"),
    "football-data": dict(name="football-data.co.uk", url="https://www.football-data.co.uk/",
                          content="Ergebnisse, Datum und ab 2019/20 Anstoßzeit (britische Ortszeit) der Top-5-Ligen",
                          retrieval="Nur zur Gegenprüfung: 60 Ergebnisdateien einmalig am 06.12.2026 abgerufen; "
                                    "Rohdateien werden nicht ausgeliefert und liegen nicht im Repository",
                          license="kostenlos für private Nutzung, nicht kommerziell (laut Website); "
                                  "Nutzung im nicht kommerziellen Hochschulprojekt von der Gruppe entschieden"),
}


@lru_cache(maxsize=1)
def wikidata_ids():
    try:
        with (ROOT / "docs" / "stadien-wikidata.csv").open(encoding="utf-8", newline="") as stream:
            return {row["team"]: row.get("wikidata") or None for row in csv.DictReader(stream)}
    except FileNotFoundError:
        return {}


def weather_example():
    for file in sorted((data_dir() / "source-cache").glob("*.txt")):
        try:
            raw = json.loads(file.read_text(encoding="utf-8"))
            if not isinstance(raw, dict) or not isinstance(raw.get("hourly"), dict):
                continue
            return dict(latitude=raw.get("latitude"), longitude=raw.get("longitude"),
                        timezone=raw.get("timezone"), hourly_units=raw.get("hourly_units"),
                        hourly={key: value[:6] if isinstance(value, list) else value
                                for key, value in raw["hourly"].items()}, truncated=True)
        except (OSError, ValueError, UnicodeError):
            continue
    return None


@lru_cache(maxsize=12)
def source_body(path, version, source):
    df = prepared(path, version)
    payload = dict(data_version=version)
    if source == "understat":
        teams, columns = understat_columns(df.sort_values(["date", "game_id"]))
        payload.update(n=len(df), source=SOURCES[source], teams=teams, columns=columns)
    elif source == "wikidata":
        frame = stadium_frame(df).drop(columns="league_id")
        frame["wikidata"] = frame.team.map(wikidata_ids())
        payload.update(n_teams=len(frame),
                       n_venues=len(frame[["venue", "lat", "lon"]].drop_duplicates()),
                       source=SOURCES[source], stadiums=frame.to_dict("records"))
    else:
        v2 = has_v2(df)
        frame = df.dropna(subset=["home_lat", "home_lon"]).copy()
        if v2:
            # Weather exists only where the kickoff is established in UTC (wetter_gueltig).
            excluded = int((frame.wetter_gueltig.fillna(0).astype(int) == 0).sum())
            frame = frame[frame.wetter_gueltig.fillna(0).astype(int) == 1].copy()
            frame["time"] = pd.to_datetime(frame.kickoff_utc).dt.floor("h").dt.strftime("%Y-%m-%dT%H:00")
            for key in ("w_temp", "w_wind", "w_precip_2h"):
                frame[key] = frame[key + "_v2"]
        else:
            excluded = None
            frame["time"] = frame.date.dt.floor("h").dt.strftime("%Y-%m-%dT%H:00")
        frame["lat"] = frame.home_lat.round(5)
        frame["lon"] = frame.home_lon.round(5)
        frame = frame.sort_values(["time", "lat", "lon"])
        columns = {key: frame[key].tolist() for key in ("time", "lat", "lon")}
        columns.update({key: frame[key].round(1).tolist()
                        for key in ("w_temp", "w_wind", "w_precip_2h")})
        columns.update(league=pd.to_numeric(frame.league_id).astype(int).tolist(),
                       season=frame.season_id.astype(int).tolist(),
                       kickoff_class=[None if pd.isna(v) else v for v in v2_column(frame, "kickoff_quelle")])
        payload.update(n=len(frame), source=SOURCES[source], columns=columns, datenstand="v2" if v2 else "v1",
                       n_without_kickoff=excluded,
                       query=dict(endpoint="https://archive-api.open-meteo.com/v1/archive",
                                  model="Standardmodell (best_match, kein models-Parameter)",
                                  variables={"w_temp": "temperature_2m, °C, Stunde des Anstoßes",
                                             "w_wind": "wind_speed_10m, km/h, Stunde des Anstoßes",
                                             "w_precip_2h": "precipitation, mm, Summe aus Anstoßstunde und Folgestunde"},
                                  timezone="UTC", delay_days=5),
                       example=weather_example())
    return json.dumps(clean(payload), ensure_ascii=False, allow_nan=False).encode()


@app.get("/api/source/understat")
def source_understat(request: Request):
    path, version, *_ = request.state.snapshot
    return respond(request, None, body=source_body(path, version, "understat"))


@app.get("/api/source/wikidata")
def source_wikidata(request: Request):
    path, version, *_ = request.state.snapshot
    return respond(request, None, body=source_body(path, version, "wikidata"))


@app.get("/api/source/open-meteo")
def source_open_meteo(request: Request):
    path, version, *_ = request.state.snapshot
    return respond(request, None, body=source_body(path, version, "open-meteo"))


def football_data_goals():
    """football-data scores of the goal deviations, from the documented cross-check (docs/)."""
    try:
        with (ROOT / "docs" / "gegenpruefung-abweichungen.csv").open(encoding="utf-8-sig", newline="") as stream:
            return {int(row["game_id"]): row["tore_football_data"] or None
                    for row in csv.DictReader(stream) if row.get("art") == "Tore"}
    except (FileNotFoundError, KeyError, ValueError):
        return {}


def weather_comparison(df):
    """v1 against v2 weather per kickoff class, same tolerances as docs/datenstand-v2.md."""
    valid = df[df.wetter_gueltig.fillna(0).astype(int) == 1]
    groups = [("alle mit Wetter", valid)] + [
        (key, valid[valid.kickoff_quelle == key]) for key in KICKOFF_CLASSES if (valid.kickoff_quelle == key).any()
    ]
    rows = []
    for v1, v2, tolerance in WEATHER_PAIRS:
        for name, group in groups:
            both = group[[v1, v2]].apply(pd.to_numeric).dropna()
            diff = (both[v1] - both[v2]).abs()
            equal = int((diff < tolerance).sum())
            rows.append(dict(field=v1, group=name, n=len(both), equal=equal,
                             share_equal=equal / len(both) * 100 if len(both) else None,
                             median=float(diff.median()) if len(both) else None,
                             p90=float(diff.quantile(0.9)) if len(both) else None,
                             max=float(diff.max()) if len(both) else None))
    return rows


@lru_cache(maxsize=4)
def quality_body(path, version):
    df = prepared(path, version)
    league = pd.to_numeric(df.league_id).astype(int)
    counts = df.kickoff_quelle.value_counts()
    classes = [dict(key=key, n=int(counts.get(key, 0))) for key in KICKOFF_CLASSES]
    valid = df.wetter_gueltig.fillna(0).astype(int) == 1
    verified = df.wetter_verifiziert.fillna(0).astype(int) == 1
    grouped = df.assign(league=league).groupby(["season_id", "league", "kickoff_quelle"]).size()
    corrected = df[df.kickoff_quelle == "versatz-korrigiert"].assign(league=league)
    beleg = corrected.groupby(["league", "versatz_beleg"]).size()
    out = df[~valid].assign(league=league).sort_values(["date", "game_id"])
    goals = football_data_goals()
    mismatch = df[v2_column(df, "tore_abweichung_football_data").fillna(0).astype(int) == 1]
    mismatch = mismatch.assign(league=league).sort_values("date")
    payload = dict(
        data_version=version,
        datenstand="v2",
        n_matches=len(df),
        classes=classes,
        unclassified=int(df.kickoff_quelle.isna().sum()),
        tiers=dict(belegt=int(verified.sum()), abgeleitet=int((valid & ~verified).sum()), ohne=int((~valid).sum())),
        weather_without_kickoff=int(df.loc[~valid, V2_WEATHER + ["kickoff_utc"]].notna().any(axis=1).sum()),
        by_season_league=[dict(season=int(s), league=int(lg), kickoff_class=k, n=int(n))
                          for (s, lg, k), n in grouped.items()],
        offset_evidence=[dict(league=int(lg), evidence=b, n=int(n)) for (lg, b), n in beleg.items()],
        weather_comparison=weather_comparison(df),
        excluded=[dict(game_id=int(r.game_id), league=int(r.league), season=int(r.season_id),
                       home_team=r.home_team, away_team=r.away_team, date=r.date.strftime("%Y-%m-%dT%H:%M"),
                       kickoff_class=r.kickoff_quelle, reason=r.kickoff_grund)
                  for r in out.itertuples()],
        goal_mismatches=[dict(game_id=int(r.game_id), league=int(r.league), season=int(r.season_id),
                              home_team=r.home_team, away_team=r.away_team, date=r.date.strftime("%Y-%m-%d"),
                              goals=f"{int(r.home_goals)}:{int(r.away_goals)}",
                              points=f"{int(r.home_points)}:{int(r.away_points)}",
                              goals_football_data=goals.get(int(r.game_id)), kickoff_class=r.kickoff_quelle)
                         for r in mismatch.itertuples()],
        source=SOURCES["football-data"],
    )
    return json.dumps(clean(payload), ensure_ascii=False, allow_nan=False).encode()


@app.get("/api/quality")
def quality(request: Request):
    path, version, _, df, _ = request.state.snapshot
    if not has_v2(df):
        return JSONResponse({"detail": NO_V2}, status_code=503, headers={"Cache-Control": "no-cache"})
    return respond(request, None, body=quality_body(path, version))


@app.get("/api/stadiums")
def stadiums(request: Request):
    _, version, _, _, frame = request.state.snapshot
    frame = frame.rename(columns={"league_id": "league"})
    frame["league"] = pd.to_numeric(frame.league).astype(int)
    return respond(request, dict(data_version=version, stadiums=frame.to_dict("records")))


@lru_cache(maxsize=64)
def model_response(path, version, leagues, start, end, ghost):
    df = prepared(path, version)
    d = df[pd.to_numeric(df.league_id).isin(leagues) & df.season_id.between(start, end)]
    if ghost != "include":
        d = d[d.ghost == (1 if ghost == "only" else 0)]
    models, errors = compute(d)
    return dict(
        data_version=version,
        filter=dict(leagues=list(leagues), season_from=start, season_to=end, ghost=ghost),
        n=len(d),
        models=models,
        errors=errors,
    )


@app.get("/api/models")
def models(
    request: Request,
    leagues: str | None = None,
    season_from: str | None = None,
    season_to: str | None = None,
    ghost: str = "include",
):
    path, version, _, df, _ = request.state.snapshot
    try:
        ids = tuple(sorted({int(x) for x in leagues.split(",")})) if leagues is not None else tuple(LEAGUES)
        start = int(season_from) if season_from is not None else int(df.season_id.min())
        end = int(season_to) if season_to is not None else int(df.season_id.max())
        if (
            not ids
            or not set(ids) <= set(LEAGUES)
            or start > end
            or start < EARLIEST_SEASON
            or end > LATEST_SEASON
            or ghost not in ("include", "exclude", "only")
        ):
            raise ValueError()
    except ValueError:
        return JSONResponse(
            {
                "detail": "Ungültiger Filter: Ligen 1–5, Saisonstartjahre 2014–2025 in aufsteigender "
                "Reihenfolge und ghost=include, exclude oder only verwenden."
            },
            status_code=422,
        )
    return respond(request, model_response(path, version, ids, start, end, ghost), (ids, start, end, ghost))


if (ROOT / "web/dist").is_dir():
    app.mount("/", StaticFiles(directory=ROOT / "web/dist", html=True), name="frontend")
else:

    @app.get("/")
    def root():
        return {"detail": "Die API ist bereit. Die Dokumentation finden Sie unter /docs."}
