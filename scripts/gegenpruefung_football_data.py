"""Independent check of the match data (Datenstand v1) against football-data.co.uk.

Compares date, home/away team and goals of every match in data/seed/Match_statistics_enriched.parquet
with the result files of football-data.co.uk, and kickoff times where football-data has a `Time` column.

Run:
    .venv\\Scripts\\python.exe scripts\\gegenpruefung_football_data.py                      # check
    .venv\\Scripts\\python.exe scripts\\gegenpruefung_football_data.py --teamnamen-vorschlag  # rebuild name table

Downloads are cached unchanged under data/extern/football-data/{SS}/{DIV}.csv (download log in
downloads.json); re-runs never download a cached file again. The comparison uses only the saved team name
table docs/teamnamen-football-data.csv, never fuzzy matching. The parquet file is only read.
"""

import argparse
import csv
import difflib
import hashlib
import io
import json
import re
import sys
import time
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PARQUET = ROOT / "data" / "seed" / "Match_statistics_enriched.parquet"
CACHE_DIR = ROOT / "data" / "extern" / "football-data"
DOWNLOAD_LOG = CACHE_DIR / "downloads.json"
RESULT_PARQUET = CACHE_DIR / "abgleich_spiele.parquet"
NAME_TABLE = ROOT / "docs" / "teamnamen-football-data.csv"
DEVIATIONS_CSV = ROOT / "docs" / "gegenpruefung-abweichungen.csv"

BASE_URL = "https://www.football-data.co.uk/mmz4281/{code}/{division}.csv"
DIVISIONS = {"E0": "Premier League", "SP1": "La Liga", "I1": "Serie A", "D1": "Bundesliga", "F1": "Ligue 1"}
SEASONS = tuple(range(2014, 2026))
USER_AGENT = "Mozilla/5.0 (compatible; data-check-script)"
PAUSE_SECONDS = 2.0
LONDON = ZoneInfo("Europe/London")

# Proposal mode only: pairs that normalisation and similarity cannot resolve (or would resolve wrongly).
# Every entry is checked structurally like all other rows of the table.
NAME_OVERRIDES = {
    "Premier League": {
        "Manchester City": "Man City",
        "Manchester United": "Man United",
        "Nottingham Forest": "Nott'm Forest",
        "Queens Park Rangers": "QPR",
        "West Bromwich Albion": "West Brom",
        "Wolverhampton Wanderers": "Wolves",
    },
    "La Liga": {
        "Athletic Club": "Ath Bilbao",
        "Atletico Madrid": "Ath Madrid",
        "Deportivo La Coruna": "La Coruna",
        "Espanyol": "Espanol",
        "Rayo Vallecano": "Vallecano",
        "Real Betis": "Betis",
        "Real Sociedad": "Sociedad",
        "Sporting Gijon": "Sp Gijon",
    },
    "Serie A": {"AC Milan": "Milan", "Parma Calcio 1913": "Parma", "SPAL 2013": "Spal"},
    "Bundesliga": {
        "Bayer Leverkusen": "Leverkusen",
        "Borussia M.Gladbach": "M'gladbach",
        "Eintracht Frankfurt": "Ein Frankfurt",
        "FC Cologne": "FC Koln",
        "Hertha Berlin": "Hertha",
        "RasenBallsport Leipzig": "RB Leipzig",
    },
    # AC Ajaccio and GFC Ajaccio are two different clubs.
    "Ligue 1": {"Ajaccio": "Ajaccio", "GFC Ajaccio": "Ajaccio GFCO", "Paris Saint Germain": "Paris SG"},
}

# Suspected kickoff-time offsets of the parquet file (docs/datenherkunft.md, table of 28.11.2026).
# None means "British local time" (+1 h during British summer time, 0 otherwise).
OFFSET_PERIODS = (
    (datetime(2015, 7, 1), None),  # 2014/15: British local time
    (datetime(2017, 1, 1), 4),  # 2015/16 to December 2016
    (datetime(2017, 2, 1), 3),  # January 2017
    (datetime(2018, 4, 1), None),  # February 2017 to March 2018: British local time
)

DATE_EQUAL = "gleich"
DATE_OFFSET = "erklärbar durch vermuteten Versatz"
DATE_TIMEZONE = "nur Zeitzone (UTC gegen britische Ortszeit)"
DATE_UNEXPLAINED = "ungeklärt"


# ---------------------------------------------------------------- pure helpers (tested offline)


def season_code(season_id):
    """2014 -> '1415' (football-data.co.uk folder name)."""
    return f"{season_id % 100:02d}{(season_id + 1) % 100:02d}"


def season_label(season_id):
    return f"{season_id}/{(season_id + 1) % 100:02d}"


def decode_bytes(raw):
    """Decode a football-data file: UTF-8 (with or without BOM), else Windows-1252."""
    try:
        return raw.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        return raw.decode("cp1252"), "cp1252"


def parse_fd_date(text):
    """Parse football-data dates 'dd/mm/yy' (older files) and 'dd/mm/yyyy' (newer files)."""
    text = text.strip()
    match = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{2}|\d{4})", text)
    if not match:
        raise ValueError(f"unknown date format: {text!r}")
    day, month, year = (int(part) for part in match.groups())
    if len(match.group(3)) == 2:
        year += 2000
    return date(year, month, day)


def uk_local_to_utc(day, hhmm):
    """British local kickoff (date, 'HH:MM') -> naive UTC datetime, honouring summer time."""
    hour, minute = (int(part) for part in hhmm.strip().split(":"))
    local = datetime(day.year, day.month, day.day, hour, minute, tzinfo=LONDON)
    return local.astimezone(timezone.utc).replace(tzinfo=None)


def british_offset_hours(moment):
    """UTC offset of British local time at a naive datetime (0 or 1)."""
    return int(moment.replace(tzinfo=LONDON).utcoffset().total_seconds() // 3600)


def suspected_offset_hours(moment):
    """Offset (hours) the parquet kickoff time is suspected to be ahead of UTC at this datetime."""
    for end, offset in OFFSET_PERIODS:
        if moment < end:
            return british_offset_hours(moment) if offset is None else offset
    return 0


def classify_date(parquet_moment, fd_day, fd_kickoff_utc=None):
    """Classify the calendar date of the parquet kickoff against the football-data date."""
    if parquet_moment.date() == fd_day:
        return DATE_EQUAL
    if fd_kickoff_utc is not None and parquet_moment == fd_kickoff_utc:
        return DATE_TIMEZONE
    offset = suspected_offset_hours(parquet_moment)
    if offset and (parquet_moment - timedelta(hours=offset)).date() == fd_day:
        return DATE_OFFSET
    return DATE_UNEXPLAINED


def normalise_name(name):
    text = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    drop = {"fc", "ac", "sc", "sv", "cf", "afc", "1913", "2013", "05", "04", "96"}
    return " ".join(token for token in text.split() if token not in drop)


def markdown_table(frame):
    columns = [str(column) for column in frame.columns]
    lines = ["| " + " | ".join(columns) + " |", "| " + " | ".join("---" for _ in columns) + " |"]
    for row in frame.itertuples(index=False):
        lines.append("| " + " | ".join("" if pd.isna(value) else str(value) for value in row) + " |")
    return "\n".join(lines)


def percent(part, whole):
    return f"{100 * part / whole:.2f} %".replace(".", ",") if whole else "–"


# ---------------------------------------------------------------- download and reading


def download_all():
    """Download missing files into the cache; return {(season, division): path}, failures and log."""
    log = json.loads(DOWNLOAD_LOG.read_text(encoding="utf-8")) if DOWNLOAD_LOG.exists() else {}
    files, failures, fetched = {}, [], False
    for season in SEASONS:
        for division in DIVISIONS:
            code = season_code(season)
            target = CACHE_DIR / code / f"{division}.csv"
            if not target.exists():
                url = BASE_URL.format(code=code, division=division)
                if fetched:
                    time.sleep(PAUSE_SECONDS)
                fetched = True
                try:
                    with urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=60) as response:
                        body = response.read()
                except (HTTPError, URLError, TimeoutError) as error:
                    failures.append((season, division, url, str(error)))
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(body)
                log[f"{code}/{division}.csv"] = {
                    "url": url,
                    "abgerufen_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "bytes": len(body),
                    "sha256": hashlib.sha256(body).hexdigest(),
                }
                DOWNLOAD_LOG.write_text(json.dumps(log, indent=2, sort_keys=True), encoding="utf-8")
            files[(season, division)] = target
    return files, failures, log


def read_division_file(path, season, division):
    """Read one football-data CSV; tolerate trailing empty rows/columns and ragged lines."""
    text, encoding = decode_bytes(path.read_bytes())
    rows = list(csv.reader(io.StringIO(text)))
    header = [cell.strip() for cell in rows[0]]
    while header and not header[-1]:
        header.pop()
    records, empty_rows = [], 0
    for row in rows[1:]:
        row = (row + [""] * len(header))[: len(header)]
        if not any(cell.strip() for cell in row):
            empty_rows += 1
            continue
        records.append(dict(zip(header, (cell.strip() for cell in row))))
    has_time = "Time" in header
    frame = pd.DataFrame(records)
    if (frame["Div"] != division).any():
        raise ValueError(f"{path}: Div column does not match {division}")
    result = pd.DataFrame(
        {
            "season_id": season,
            "division": division,
            "fd_home_team": frame["HomeTeam"],
            "fd_away_team": frame["AwayTeam"],
            "fd_date": [parse_fd_date(value) for value in frame["Date"]],
            "fd_time_uk": frame["Time"] if has_time else None,
            "fd_home_goals": pd.to_numeric(frame["FTHG"].replace("", None), errors="raise").astype("Int64"),
            "fd_away_goals": pd.to_numeric(frame["FTAG"].replace("", None), errors="raise").astype("Int64"),
        }
    )
    result["fd_kickoff_utc"] = [
        uk_local_to_utc(day, hhmm) if isinstance(hhmm, str) and hhmm else pd.NaT
        for day, hhmm in zip(result["fd_date"], result["fd_time_uk"])
    ]
    year_digits = {len(value.strip().rsplit("/", 1)[-1]) for value in frame["Date"]}
    info = {"encoding": encoding, "columns": len(header), "rows": len(records), "has_time": has_time,
            "empty_rows": empty_rows, "bom": path.read_bytes().startswith(b"\xef\xbb\xbf"),
            "date_format": "/".join("dd/mm/yyyy" if digits == 4 else "dd/mm/yy" for digits in sorted(year_digits)),
            "has_xg": "HxG" in header}
    return result, info


def load_football_data(files):
    frames, infos = [], {}
    for (season, division), path in sorted(files.items()):
        frame, info = read_division_file(path, season, division)
        frames.append(frame)
        infos[(season, division)] = info
    return pd.concat(frames, ignore_index=True), infos


def load_parquet():
    frame = pd.read_parquet(
        PARQUET,
        columns=["league_id", "season_id", "game_id", "date", "home_team", "away_team",
                 "home_goals", "away_goals", "home_points", "away_points"],
    )
    frame["season_id"] = frame["season_id"].astype(int)
    return frame


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


# ---------------------------------------------------------------- league and team mapping


def map_leagues(parquet, football):
    """league_id -> division by exact team-name overlap; must be one-to-one with a clear winner."""
    overlap = {}
    for league_id, group in parquet.groupby("league_id"):
        names = set(group["home_team"])
        for division, fd_group in football.groupby("division"):
            overlap[(league_id, division)] = len(names & set(fd_group["fd_home_team"]))
    table = pd.Series(overlap).unstack()
    mapping = {league_id: table.loc[league_id].idxmax() for league_id in table.index}
    for league_id, division in mapping.items():
        runner_up = table.loc[league_id].drop(division).max()
        if table.loc[league_id, division] <= 2 * runner_up:
            raise SystemExit(f"Liga {league_id}: Zuordnung zu {division} nicht eindeutig.\n{table}")
    if len(set(mapping.values())) != len(mapping):
        raise SystemExit(f"Ligazuordnung nicht eineindeutig: {mapping}")
    return mapping, table


def propose_names(parquet, football, league_map):
    """Proposal for the name table: exact name, override, normalised name, then string similarity."""
    rows = []
    for league_id, division in sorted(league_map.items()):
        league = DIVISIONS[division]
        overrides = NAME_OVERRIDES.get(league, {})
        fd_names = sorted(set(football.loc[football["division"] == division, "fd_home_team"]))
        normalised = {normalise_name(name): name for name in fd_names}
        for name in sorted(set(parquet.loc[parquet["league_id"] == league_id, "home_team"])):
            if name in overrides:
                target, how = overrides[name], "Ausnahme im Skript"
            elif name in fd_names:
                target, how = name, "gleicher Name"
            elif normalise_name(name) in normalised:
                target, how = normalised[normalise_name(name)], "normalisiert gleich"
            else:
                scored = sorted(
                    (difflib.SequenceMatcher(None, normalise_name(name), normalise_name(fd)).ratio(), fd)
                    for fd in fd_names
                )
                score, target = scored[-1]
                how = f"Ähnlichkeit {score:.2f}"
            rows.append({"liga": league, "understat_name": name, "football_data_name": target, "_how": how})
    return pd.DataFrame(rows)


def verify_names(names, parquet, football, league_map):
    """Structural check of the name table; returns a list of problems (empty = passed)."""
    problems = []
    if names.duplicated(["liga", "understat_name"]).any():
        problems.append("Doppelte Understat-Namen je Liga in der Tabelle.")
    for league_id, division in sorted(league_map.items()):
        league = DIVISIONS[division]
        lookup = dict(names.loc[names["liga"] == league, ["understat_name", "football_data_name"]].values)
        for season in SEASONS:
            ours = parquet[(parquet["league_id"] == league_id) & (parquet["season_id"] == season)]
            theirs = football[(football["division"] == division) & (football["season_id"] == season)]
            where = f"{league} {season_label(season)}"
            teams = set(ours["home_team"]) | set(ours["away_team"])
            missing = sorted(teams - set(lookup))
            if missing:
                problems.append(f"{where}: kein Eintrag für {missing}")
                continue
            mapped = {team: lookup[team] for team in teams}
            if len(set(mapped.values())) != len(mapped):
                problems.append(f"{where}: zwei Understat-Teams auf denselben Namen abgebildet")
            fd_teams = set(theirs["fd_home_team"]) | set(theirs["fd_away_team"])
            if set(mapped.values()) != fd_teams:
                problems.append(
                    f"{where}: Teammengen verschieden, nur Understat {sorted(set(mapped.values()) - fd_teams)}, "
                    f"nur football-data {sorted(fd_teams - set(mapped.values()))}"
                )
                continue
            for side in ("home", "away"):
                ours_count = ours[f"{side}_team"].map(mapped).value_counts()
                theirs_count = theirs[f"fd_{side}_team"].value_counts()
                differing = ours_count.sub(theirs_count, fill_value=0)
                for team in differing[differing != 0].index:
                    problems.append(
                        f"{where}: {team} hat {ours_count.get(team, 0)} {side}-Spiele (Understat) gegen "
                        f"{theirs_count.get(team, 0)} (football-data)"
                    )
    return problems


# ---------------------------------------------------------------- comparison


def compare(parquet, football, names, league_map):
    lookup = {(row.liga, row.understat_name): row.football_data_name for row in names.itertuples()}
    ours = parquet.copy()
    ours["division"] = ours["league_id"].map(league_map)
    ours["liga"] = ours["division"].map(DIVISIONS)
    ours["fd_home_team"] = [lookup[(lg, team)] for lg, team in zip(ours["liga"], ours["home_team"])]
    ours["fd_away_team"] = [lookup[(lg, team)] for lg, team in zip(ours["liga"], ours["away_team"])]
    key = ["division", "season_id", "fd_home_team", "fd_away_team"]
    for label, frame in (("Parquet", ours), ("football-data", football)):
        duplicated = frame[frame.duplicated(key, keep=False)]
        if len(duplicated):
            raise SystemExit(f"{label}: Paarung je Saison nicht eindeutig:\n{duplicated[key]}")
    merged = ours.merge(football, on=key, how="outer", indicator=True)
    merged["matched"] = merged["_merge"] == "both"
    merged["source"] = merged["_merge"].map(
        {"both": "beide", "left_only": "nur Parquet", "right_only": "nur football-data"}
    ).astype(str)
    merged = merged.drop(columns="_merge")
    both = merged["matched"]
    merged["goals_match"] = pd.Series(pd.NA, index=merged.index, dtype="boolean")
    merged.loc[both, "goals_match"] = (
        (merged.loc[both, "home_goals"] == merged.loc[both, "fd_home_goals"])
        & (merged.loc[both, "away_goals"] == merged.loc[both, "fd_away_goals"])
    ).astype("boolean")
    merged["date_diff_days"] = pd.Series(pd.NA, index=merged.index, dtype="Int64")
    merged["date_class"] = pd.Series(pd.NA, index=merged.index, dtype="string")
    merged["kickoff_diff_minutes"] = pd.Series(pd.NA, index=merged.index, dtype="Int64")
    merged["suspected_offset_hours"] = pd.Series(pd.NA, index=merged.index, dtype="Int64")
    for index in merged.index[both]:
        moment = merged.at[index, "date"].to_pydatetime()
        fd_day = merged.at[index, "fd_date"]
        utc = merged.at[index, "fd_kickoff_utc"]
        utc = None if pd.isna(utc) else utc.to_pydatetime()
        merged.at[index, "date_diff_days"] = (moment.date() - fd_day).days
        merged.at[index, "date_class"] = classify_date(moment, fd_day, utc)
        merged.at[index, "suspected_offset_hours"] = suspected_offset_hours(moment)
        if utc is not None:
            merged.at[index, "kickoff_diff_minutes"] = int((moment - utc).total_seconds() // 60)
    merged["date_match"] = (merged["date_diff_days"] == 0).astype("boolean")
    merged.loc[~both, "date_match"] = pd.NA
    merged["fd_date"] = pd.to_datetime(merged["fd_date"])
    merged["liga"] = merged["division"].map(DIVISIONS)
    return merged


def points_fit_goals(row):
    """Do the parquet points columns agree with the parquet goals (3/1/0)?"""
    if pd.isna(row["home_points"]) or pd.isna(row["home_goals"]):
        return pd.NA
    diff = row["home_goals"] - row["away_goals"]
    expected = (3, 0) if diff > 0 else (1, 1) if diff == 0 else (0, 3)
    return (row["home_points"], row["away_points"]) == expected


def deviation_rows(merged):
    def base(row, kind, note=""):
        return {
            "art": kind,
            "liga": row["liga"],
            "saison": season_label(int(row["season_id"])),
            "game_id": row["game_id"],
            "heim_understat": row["home_team"],
            "gast_understat": row["away_team"],
            "heim_football_data": row["fd_home_team"],
            "gast_football_data": row["fd_away_team"],
            "datum_parquet": "" if pd.isna(row["date"]) else row["date"].strftime("%Y-%m-%d %H:%M"),
            "datum_football_data": "" if pd.isna(row["fd_date"]) else row["fd_date"].strftime("%Y-%m-%d"),
            "uhrzeit_football_data_uk": "" if pd.isna(row["fd_time_uk"]) else row["fd_time_uk"],
            "anstoss_utc_football_data": "" if pd.isna(row["fd_kickoff_utc"])
            else row["fd_kickoff_utc"].strftime("%Y-%m-%d %H:%M"),
            "tore_parquet": "" if pd.isna(row["home_goals"]) else f"{row['home_goals']}:{row['away_goals']}",
            "tore_football_data": "" if pd.isna(row["fd_home_goals"])
            else f"{row['fd_home_goals']}:{row['fd_away_goals']}",
            "abweichung_tage": row["date_diff_days"],
            "abweichung_minuten": row["kickoff_diff_minutes"],
            "einordnung": note,
        }

    rows = []
    for _, row in merged.iterrows():
        if row["source"] == "nur Parquet":
            rows.append(base(row, "ohne Gegenstück in football-data"))
            continue
        if row["source"] == "nur football-data":
            rows.append(base(row, "nur in football-data"))
            continue
        if not row["goals_match"]:
            fit = points_fit_goals(row)
            note = "Punkte im Parquet passen zu den Parquet-Toren" if fit else (
                "Punkte im Parquet passen nicht zu den Parquet-Toren")
            rows.append(base(row, "Tore", note))
        if not row["date_match"]:
            rows.append(base(row, "Datum", row["date_class"]))
        if pd.notna(row["kickoff_diff_minutes"]) and row["kickoff_diff_minutes"] != 0:
            rows.append(base(row, "Anstoßzeit"))
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- report


def report(merged, league_map, overlap, infos, failures, log, parquet_sha):
    out = print
    out("# Gegenprüfung gegen football-data.co.uk\n")
    out(f"Parquet: {PARQUET.relative_to(ROOT)}  sha256 {parquet_sha}")
    dates = sorted(entry["abgerufen_utc"][:10] for entry in log.values())
    if dates:
        out(f"Download-Datum laut Protokoll: {dates[0]} bis {dates[-1]} ({len(log)} Dateien protokolliert)")
    out(f"Fehlende/fehlgeschlagene Dateien: {len(failures)}")
    for season, division, url, error in failures:
        out(f"  - {season_label(season)} {division}: {url} ({error})")

    out("\n## Dateien\n")
    rows = []
    for (season, division), info in sorted(infos.items()):
        rows.append({"Saison": season_label(season), "Div": division, "Zeilen": info["rows"],
                     "Spalten": info["columns"], "Kodierung": info["encoding"],
                     "Time": "ja" if info["has_time"] else "nein", "Datum": info["date_format"],
                     "leere Zeilen": info["empty_rows"], "BOM": info["bom"], "xG": info["has_xg"]})
    files = pd.DataFrame(rows)
    out("Spalte Time vorhanden:\n")
    out(markdown_table(files.pivot(index="Saison", columns="Div", values="Time").reset_index()))
    out("\nDatumsformat:\n")
    out(markdown_table(files.pivot(index="Saison", columns="Div", values="Datum").reset_index()))
    out("\nKodierungen: " + ", ".join(f"{k}: {v}" for k, v in files["Kodierung"].value_counts().items()))
    out(f"Dateien mit leeren Zeilen: {int((files['leere Zeilen'] > 0).sum())} "
        f"({', '.join(files.loc[files['leere Zeilen'] > 0, 'Saison'] + ' ' + files.loc[files['leere Zeilen'] > 0, 'Div'])}); "
        f"mit Byte-Order-Mark: {int(files['BOM'].sum())}; mit Spalte HxG: {int(files['xG'].sum())}")

    out("\n## Ligazuordnung (gemeinsame exakte Teamnamen)\n")
    shown = overlap.copy()
    shown.index = [f"league_id {i}" for i in shown.index]
    out(markdown_table(shown.reset_index().rename(columns={"index": ""})))
    out("\n" + ", ".join(f"{lid} -> {div} ({DIVISIONS[div]})" for lid, div in sorted(league_map.items())))

    both = merged[merged["matched"]]
    n_parquet = int((merged["source"] != "nur football-data").sum())
    n_fd = int((merged["source"] != "nur Parquet").sum())
    out("\n## Zuordnung der Spiele\n")
    out(f"Spiele im Parquet: {n_parquet}; Spiele in football-data: {n_fd}; zugeordnet: {len(both)}")
    out(f"Nur im Parquet: {int((merged['source'] == 'nur Parquet').sum())}; "
        f"nur in football-data: {int((merged['source'] == 'nur football-data').sum())}")

    out("\n## Übereinstimmung je Liga\n")
    rows = []
    for liga, group in both.groupby("liga", sort=False):
        rows.append(summary_row(liga, group))
    rows.append(summary_row("Gesamt", both))
    out(markdown_table(pd.DataFrame(rows)))

    out("\n## Übereinstimmung je Saison (alle Ligen)\n")
    rows = [summary_row(season_label(season), group) for season, group in both.groupby("season_id")]
    out(markdown_table(pd.DataFrame(rows)))

    out("\n## Torabweichungen\n")
    goals = both[~both["goals_match"].astype(bool)]
    if len(goals):
        table = goals.assign(
            Saison=goals["season_id"].map(season_label),
            Datum=goals["date"].dt.strftime("%Y-%m-%d"),
            Parquet=goals["home_goals"].astype(str) + ":" + goals["away_goals"].astype(str),
            football_data=goals["fd_home_goals"].astype(str) + ":" + goals["fd_away_goals"].astype(str),
            Punkte_Parquet=goals["home_points"].astype(str) + ":" + goals["away_points"].astype(str),
        )[["liga", "Saison", "game_id", "Datum", "home_team", "away_team", "Parquet", "football_data",
           "Punkte_Parquet"]]
        out(markdown_table(table))
    else:
        out("keine")

    out("\n## Datumsabweichungen nach Einordnung\n")
    dated = both[~both["date_match"].astype(bool)]
    out(markdown_table(dated.groupby(["date_class", "date_diff_days"]).size().reset_index(name="Spiele")))
    out("\nJe Liga und Saison:\n")
    out(markdown_table(
        dated.assign(Saison=dated["season_id"].map(season_label))
        .groupby(["liga", "Saison", "date_class"]).size().reset_index(name="Spiele")
    ))
    out("\nUngeklärte Datumsabweichungen:\n")
    unexplained = dated[dated["date_class"] == DATE_UNEXPLAINED]
    out(markdown_table(unexplained.assign(
        Saison=unexplained["season_id"].map(season_label),
        Parquet=unexplained["date"].dt.strftime("%Y-%m-%d %H:%M"),
        football_data=unexplained["fd_date"].dt.strftime("%Y-%m-%d"),
        UK=unexplained["fd_time_uk"],
    )[["liga", "Saison", "game_id", "home_team", "away_team", "Parquet", "football_data", "UK",
       "date_diff_days"]]))

    out("\n## Anstoßzeiten (nur Saisons mit Time)\n")
    timed = both[both["kickoff_diff_minutes"].notna()]
    first = timed.groupby("liga")["season_id"].min().map(season_label)
    out("Erste Saison mit Time je Liga: " + ", ".join(f"{k}: {v}" for k, v in first.items()))
    out(f"Spiele mit Time: {len(timed)}; Differenz Parquet minus UTC(football-data) = 0: "
        f"{int((timed['kickoff_diff_minutes'] == 0).sum())} ({percent((timed['kickoff_diff_minutes'] == 0).sum(), len(timed))})")
    differs = timed[timed["kickoff_diff_minutes"] != 0]
    other_day = ~differs["date_match"].astype(bool)
    exact_hour = differs["kickoff_diff_minutes"].abs() == 60
    out(f"Abweichende Anstoßzeiten: {len(differs)}; davon anderes Datum: {int(other_day.sum())}, "
        f"gleiches Datum und genau +60 Minuten: {int((~other_day & (differs['kickoff_diff_minutes'] == 60)).sum())}, "
        f"genau -60 Minuten: {int((~other_day & (differs['kickoff_diff_minutes'] == -60)).sum())}, "
        f"sonstige: {int((~other_day & ~exact_hour).sum())}")
    out("\nVerteilung der Differenz in Minuten (alle Ligen):\n")
    out(markdown_table(timed["kickoff_diff_minutes"].value_counts().sort_index().reset_index()
                       .rename(columns={"kickoff_diff_minutes": "Minuten", "count": "Spiele"})))
    out("\nJe Liga und Saison:\n")
    rows = []
    for (liga, season), group in timed.groupby(["liga", "season_id"], sort=False):
        diffs = group["kickoff_diff_minutes"]
        others = diffs[diffs != 0].value_counts().sort_index()
        rows.append({"Liga": liga, "Saison": season_label(season), "Spiele": len(group),
                     "Differenz 0": int((diffs == 0).sum()),
                     "andere (Minuten: Spiele)": ", ".join(f"{int(k):+d}: {v}" for k, v in others.items())})
    out(markdown_table(pd.DataFrame(rows)))

    out("\nMonate mit mindestens 5 Abweichungen (alle Ligen):\n")
    month = timed["date"].dt.strftime("%Y-%m")
    diffs = timed["kickoff_diff_minutes"]
    by_month = pd.DataFrame({
        "Spiele": diffs.groupby(month).size(),
        "0": (diffs == 0).groupby(month).sum(),
        "+60": (diffs == 60).groupby(month).sum(),
        "-60": (diffs == -60).groupby(month).sum(),
        "andere": (~diffs.isin([0, 60, -60])).groupby(month).sum(),
    })
    by_month = by_month[by_month["Spiele"] - by_month["0"] >= 5]
    out(markdown_table(by_month.reset_index().rename(columns={"date": "Monat"})))

    out("\nTage mit mindestens 3 Spielen mit genau ±60 Minuten:\n")
    hour = timed[diffs.abs() == 60]
    rows = []
    for (day, minutes), group in hour.groupby([hour["date"].dt.strftime("%Y-%m-%d"), "kickoff_diff_minutes"]):
        if len(group) >= 3:
            leagues = group["liga"].value_counts()
            rows.append({"Tag": day, "Minuten": int(minutes), "Spiele": len(group),
                         "Ligen": ", ".join(f"{k} {v}" for k, v in leagues.items())})
    out(markdown_table(pd.DataFrame(rows)))
    out("\n+60/-60 je Kalendermonat und Liga, nur Monate mit mindestens 10 solchen Spielen:\n")
    per_month = hour.groupby([hour["date"].dt.strftime("%Y-%m"), "kickoff_diff_minutes", "liga"]).size()
    totals = per_month.groupby(level=[0, 1]).transform("sum")
    out(markdown_table(per_month[totals >= 10].reset_index(name="Spiele")
                       .rename(columns={"date": "Monat", "kickoff_diff_minutes": "Minuten"})))

    out("\n## Bezugspunkt Bundesliga-Samstag (15:30 Uhr deutscher Zeit = 14:30 britischer Zeit)\n")
    out("Häufigste Samstagsuhrzeit je Monat, April 2018 bis Juli 2020. Erwartet in UTC: 13:30 in der "
        "Sommerzeit, 14:30 in der Winterzeit. Vor 2019/20 nur Parquet, ohne football-data-Uhrzeit.\n")
    saturday = merged[(merged["division"] == "D1") & (merged["date"].dt.day_of_week == 5)
                      & (merged["date"] >= "2018-04-01") & (merged["date"] < "2020-08-01")]
    rows = []
    for label, group in saturday.groupby(saturday["date"].dt.strftime("%Y-%m")):
        clock = group["date"].dt.strftime("%H:%M").value_counts()
        expected = (datetime(int(label[:4]), int(label[5:]), 15, 14, 30, tzinfo=LONDON)
                    .astimezone(timezone.utc).strftime("%H:%M"))
        fd_clock = group["fd_time_uk"].dropna().value_counts()
        rows.append({"Monat": label, "Samstagsspiele": len(group), "erwartet UTC (Monatsmitte)": expected,
                     "Parquet häufigste": f"{clock.index[0]} ({clock.iloc[0]})",
                     "Parquet zweithäufigste": f"{clock.index[1]} ({clock.iloc[1]})" if len(clock) > 1 else "",
                     "football-data Time häufigste": f"{fd_clock.index[0]} ({fd_clock.iloc[0]})"
                     if len(fd_clock) else "–"})
    out(markdown_table(pd.DataFrame(rows)))

    out("\n## Anstoßzeiten 0:00–1:59 im Parquet\n")
    night = merged[merged["date"].notna() & (merged["date"].dt.hour < 2)]
    out(f"Spiele: {len(night)}; davon in Saisons mit Time: {int(night['kickoff_diff_minutes'].notna().sum())}")
    out("Je Liga: " + ", ".join(f"{k} {v}" for k, v in night["liga"].value_counts().items()))
    same_day = night[night["date_class"] == DATE_EQUAL]
    out(f"Davon am selben Kalendertag wie football-data: {len(same_day)}; je Liga: "
        + ", ".join(f"{k} {v}" for k, v in same_day["liga"].value_counts().items())
        + "; je Saison: "
        + ", ".join(f"{season_label(k)} {v}" for k, v in same_day["season_id"].value_counts().sort_index().items()))
    out(markdown_table(night.assign(Saison=night["season_id"].map(season_label))
                       .groupby(["liga", "Saison"]).size().reset_index(name="Spiele")))
    night_timed = night[night["kickoff_diff_minutes"].notna()]
    if len(night_timed):
        out("\nMit Time verglichen:\n")
        out(markdown_table(night_timed.assign(
            Saison=night_timed["season_id"].map(season_label),
            Parquet=night_timed["date"].dt.strftime("%Y-%m-%d %H:%M"),
            UTC_fd=night_timed["fd_kickoff_utc"].dt.strftime("%Y-%m-%d %H:%M"),
        )[["liga", "Saison", "game_id", "home_team", "away_team", "Parquet", "fd_time_uk", "UTC_fd",
           "kickoff_diff_minutes"]]))
    night_untimed = night[night["kickoff_diff_minutes"].isna() & night["matched"]]
    out("\nOhne Time: Datum Parquet gegen football-data:\n")
    out(markdown_table(night_untimed.assign(Uhrzeit=night_untimed["date"].dt.strftime("%H:%M"))
                       .groupby(["date_class", "date_diff_days", "Uhrzeit"]).size().reset_index(name="Spiele")))
    out("\nJe Liga und Saison:\n")
    out(markdown_table(night_untimed.assign(Saison=night_untimed["season_id"].map(season_label))
                       .groupby(["liga", "Saison", "date_class"]).size().reset_index(name="Spiele")))


def summary_row(label, group):
    n = len(group)
    goals = int(group["goals_match"].astype(bool).sum())
    dates = int(group["date_match"].astype(bool).sum())
    return {"": label, "Spiele": n, "Tore gleich": goals, "Tore %": percent(goals, n),
            "Datum gleich": dates, "Datum %": percent(dates, n),
            "Datum durch Versatz erklärbar": int((group["date_class"] == DATE_OFFSET).sum()),
            "Datum ungeklärt": int((group["date_class"] == DATE_UNEXPLAINED).sum())}


# ---------------------------------------------------------------- main


def main(argv=None):
    parser = argparse.ArgumentParser(description="Gegenprüfung der Spieldaten gegen football-data.co.uk")
    parser.add_argument("--teamnamen-vorschlag", action="store_true",
                        help="Zuordnungstabelle neu vorschlagen und speichern (überschreibt die Tabelle)")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")

    files, failures, log = download_all()
    football, infos = load_football_data(files)
    parquet_sha = sha256_file(PARQUET)
    parquet = load_parquet()
    league_map, overlap = map_leagues(parquet, football)

    if args.teamnamen_vorschlag:
        proposal = propose_names(parquet, football, league_map)
        print(markdown_table(proposal))
        proposal.drop(columns="_how").to_csv(NAME_TABLE, index=False, encoding="utf-8", lineterminator="\n")
        print(f"\nVorschlag gespeichert: {NAME_TABLE.relative_to(ROOT)}")
    if not NAME_TABLE.exists():
        raise SystemExit(f"{NAME_TABLE.relative_to(ROOT)} fehlt; zuerst mit --teamnamen-vorschlag erzeugen.")

    names = pd.read_csv(NAME_TABLE, dtype=str, keep_default_na=False)
    problems = verify_names(names, parquet, football, league_map)
    print(f"Strukturprüfung der Namenstabelle ({len(names)} Einträge): "
          f"{'bestanden' if not problems else f'{len(problems)} Probleme'}")
    for problem in problems:
        print("  -", problem)
    if problems:
        return 1

    merged = compare(parquet, football, names, league_map)
    deviations = deviation_rows(merged)
    report(merged, league_map, overlap, infos, failures, log, parquet_sha)

    result = merged[merged["source"] != "nur football-data"].drop(columns="source")
    result = result.sort_values(["league_id", "season_id", "date", "game_id"]).reset_index(drop=True)
    result["fd_date"] = result["fd_date"].dt.date
    result.to_parquet(RESULT_PARQUET, index=False)
    deviations.to_csv(DEVIATIONS_CSV, index=False, encoding="utf-8", lineterminator="\n")
    print(f"\nGeschrieben: {RESULT_PARQUET.relative_to(ROOT)} ({len(result)} Zeilen), "
          f"{DEVIATIONS_CSV.relative_to(ROOT)} ({len(deviations)} Zeilen)")
    print("Abweichungsliste je Art: " + ", ".join(f"{k}: {v}" for k, v in deviations["art"].value_counts().items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
