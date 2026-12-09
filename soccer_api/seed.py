"""Transactional, checksum-based parquet import."""

import argparse
import hashlib
import sqlite3
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from soccer_api.db import connect, data_dir, quote
from soccer_api.policy import bounded

SIDE_NUMBERS = "goals points xg np_xg np_xg_difference expected_points ppda deep_completions lat lon".split()
NUMBERS = [f"{side}_{c}" for side in ("home", "away") for c in SIDE_NUMBERS]
NUMBERS += "season_id travel_km is_derby w_temp w_wind w_precip_2h w_temp_diff_away".split()
REQUIRED = {"game_id", "league_id", "date", "home_team", "away_team", *NUMBERS}
REQUIRED.update(f"{s}_{c}" for s in ("home", "away") for c in ("City", "Venue"))


def seed(path=None):
    path = Path(data_dir() / "seed/Match_statistics_enriched.parquet" if path is None else path)
    checksum = hashlib.sha256(path.read_bytes()).hexdigest()
    with connect(False) as con:
        con.execute("BEGIN IMMEDIATE")
        con.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        meta = dict(con.execute("SELECT key, value FROM meta"))
        if meta.get("seed_sha256") == checksum:
            print("Keine Änderungen: Der Startbestand ist bereits geladen.")
            return int(meta["data_version"])
        frame = pd.read_parquet(path)
        missing = REQUIRED - set(frame.columns)
        if missing:
            raise ValueError("Fehlende Pflichtspalten: " + ", ".join(sorted(missing)))
        if frame.game_id.isna().any() or frame.game_id.duplicated().any():
            raise ValueError("game_id muss eindeutig und vollständig sein.")
        for col in NUMBERS:
            frame[col] = pd.to_numeric(frame[col], errors="coerce")
        frame = bounded(frame)
        frame["date"] = pd.to_datetime(frame.date, errors="raise").map(lambda d: d.isoformat())
        frame["league_id"] = frame.league_id.astype(str)
        frame["source"] = "seed"
        frame["weather_final"] = 1
        types = {
            c: (
                "INTEGER"
                if pd.api.types.is_integer_dtype(frame[c])
                else "REAL"
                if pd.api.types.is_numeric_dtype(frame[c])
                else "TEXT"
            )
            for c in frame
        }
        schema = ", ".join(
            f"{quote(c)} {t}" + (" PRIMARY KEY" if c == "game_id" else "") for c, t in types.items()
        )
        con.execute("CREATE TABLE IF NOT EXISTS matches (" + schema + ")")
        existing = {r[1] for r in con.execute("PRAGMA table_info(matches)")}
        for c in set(frame) - existing:
            con.execute(f"ALTER TABLE matches ADD COLUMN {quote(c)} {types[c]}")
        cols = ",".join(map(quote, frame.columns))
        updates = ",".join(f"{quote(c)}=excluded.{quote(c)}" for c in frame if c != "game_id")
        sql = f"INSERT INTO matches ({cols}) VALUES ({','.join('?' for _ in frame)}) "
        sql += "ON CONFLICT(game_id) DO UPDATE SET " + updates
        values = frame.astype(object).where(pd.notna(frame), None)
        con.executemany(sql, values.itertuples(index=False, name=None))
        con.execute(
            "CREATE TABLE IF NOT EXISTS stadiums "
            "(team TEXT PRIMARY KEY, venue TEXT, city TEXT, lat REAL, lon REAL, league_id TEXT)"
        )
        con.execute("DELETE FROM stadiums")
        all_matches = bounded(pd.read_sql_query("SELECT * FROM matches ORDER BY date, game_id", con))
        for team, group in all_matches.groupby("home_team", sort=True):
            row = group.iloc[-1]
            appearances = all_matches.loc[(all_matches.home_team == team) | (all_matches.away_team == team)]
            league = appearances.league_id.mode().iloc[0]
            con.execute(
                "INSERT INTO stadiums VALUES (?,?,?,?,?,?)",
                (team, row.home_Venue, row.home_City, row.home_lat, row.home_lon, league),
            )
        version = int(meta.get("data_version", 0)) + 1
        meta.update(
            data_version=str(version),
            seed_sha256=checksum,
            updated_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        )
        con.executemany("INSERT OR REPLACE INTO meta VALUES (?,?)", meta.items())
        teams = len(set(all_matches.home_team) | set(all_matches.away_team))
        stadiums = con.execute(
            "SELECT COUNT(*) FROM (SELECT DISTINCT lat,lon FROM stadiums "
            "WHERE lat IS NOT NULL AND lon IS NOT NULL)"
        ).fetchone()[0]
        print(f"{len(frame)} Spiele eingespielt; {teams} Teams, {stadiums} Stadien; Datenversion {version}.")
        return version




# Datenstand v2 (docs/datenstand-v2.md): twelve additional columns, the 41 v1 columns stay untouched.
V2_FILE = "seed/Match_statistics_v2.parquet"
V2_COLUMNS = {
    "kickoff_utc": "TEXT",
    "kickoff_quelle": "TEXT",
    "kickoff_grund": "TEXT",
    "versatz_stunden": "INTEGER",
    "versatz_beleg": "TEXT",
    "wetter_gueltig": "INTEGER",
    "wetter_verifiziert": "INTEGER",
    "tore_abweichung_football_data": "INTEGER",
    "w_temp_v2": "REAL",
    "w_wind_v2": "REAL",
    "w_precip_2h_v2": "REAL",
    "w_temp_diff_away_v2": "REAL",
}
V2_WEATHER = ["w_temp_v2", "w_wind_v2", "w_precip_2h_v2", "w_temp_diff_away_v2"]
KICKOFF_CLASSES = ("bestaetigt", "football-data", "versatz-korrigiert", "unsicher", "widerspruechlich", "fehlend")
VERIFIED_CLASSES = ("bestaetigt", "football-data")
WITH_KICKOFF = (*VERIFIED_CLASSES, "versatz-korrigiert")
# v2 must describe the very matches stored in the database; these columns identify a match.
V2_KEYS = ["league_id", "season_id", "home_team", "away_team", "home_goals", "away_goals"]


def v2_frame(path):
    """Read and validate the v2 file; raise instead of importing anything inconsistent."""
    frame = pd.read_parquet(path)
    missing = ({"game_id", *V2_KEYS} | set(V2_COLUMNS)) - set(frame.columns)
    if missing:
        raise ValueError("Fehlende v2-Spalten: " + ", ".join(sorted(missing)))
    if frame.game_id.isna().any() or frame.game_id.duplicated().any():
        raise ValueError("game_id muss eindeutig und vollständig sein.")
    unknown = set(frame.kickoff_quelle.dropna()) - set(KICKOFF_CLASSES)
    if unknown or frame.kickoff_quelle.isna().any():
        raise ValueError("Unbekannte oder fehlende Herkunftsklasse: " + ", ".join(sorted(map(str, unknown))))
    valid = frame.wetter_gueltig.astype(bool)
    if (valid != frame.kickoff_utc.notna()).any() or (valid != frame.kickoff_quelle.isin(WITH_KICKOFF)).any():
        raise ValueError("wetter_gueltig passt nicht zu kickoff_utc und kickoff_quelle.")
    if (frame.wetter_verifiziert.astype(bool) != frame.kickoff_quelle.isin(VERIFIED_CLASSES)).any():
        raise ValueError("wetter_verifiziert passt nicht zu kickoff_quelle.")
    if frame.loc[~valid, V2_WEATHER].notna().any().any():
        raise ValueError("Spiele ohne belegte Anstoßzeit dürfen keine v2-Wetterwerte haben.")
    out = pd.DataFrame({"game_id": frame.game_id.astype(int)})
    out["kickoff_utc"] = pd.to_datetime(frame.kickoff_utc).map(lambda t: None if pd.isna(t) else t.isoformat())
    for col in ("kickoff_quelle", "kickoff_grund", "versatz_beleg"):
        out[col] = frame[col].astype(object).where(frame[col].notna(), None)
    out["versatz_stunden"] = frame.versatz_stunden.astype(object).where(frame.versatz_stunden.notna(), None)
    for col in ("wetter_gueltig", "wetter_verifiziert", "tore_abweichung_football_data"):
        out[col] = frame[col].astype(bool).astype(int)
    for col in V2_WEATHER:
        out[col] = pd.to_numeric(frame[col]).astype(object).where(frame[col].notna(), None)
    return frame, out


def backup_database():
    """Consistent copy to data/backups before the database is changed (same naming as scripts/backup_db.py)."""
    source = (data_dir() / "soccer.db").resolve()
    folder = data_dir() / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"soccer-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')}.db"
    with target.open("xb"):
        pass
    try:
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as reader:
            with closing(sqlite3.connect(target)) as writer:
                reader.backup(writer)
                if writer.execute("PRAGMA quick_check").fetchone() != ("ok",):
                    raise ValueError("Die Sicherung hat die SQLite-Prüfung nicht bestanden.")
    except Exception:
        target.unlink(missing_ok=True)
        raise
    return target


def seed_v2(path=None):
    """Add the v2 columns to the already seeded matches; never touches v1 columns."""
    path = Path(data_dir() / V2_FILE if path is None else path)
    if not path.is_file():
        raise FileNotFoundError(f"Datenstand v2 fehlt: {path}")
    if not (data_dir() / "soccer.db").is_file():
        raise ValueError("Keine Datenbank vorhanden. Zuerst den Startbestand v1 einspielen.")
    checksum = hashlib.sha256(path.read_bytes()).hexdigest()
    with connect() as con:
        meta = dict(con.execute("SELECT key, value FROM meta"))
        if meta.get("seed_v2_sha256") == checksum:
            print("Keine Änderungen: Datenstand v2 ist bereits geladen.")
            return int(meta["data_version"])
        stored = pd.read_sql_query("SELECT game_id, " + ", ".join(map(quote, V2_KEYS)) + " FROM matches", con)
    frame, values = v2_frame(path)
    if set(frame.game_id) != set(stored.game_id):
        raise ValueError("Die Spiele der v2-Datei stimmen nicht mit der Datenbank überein.")
    joined = stored.merge(frame[["game_id", *V2_KEYS]], on="game_id", suffixes=("", "_v2"))
    for key in V2_KEYS:
        if (joined[key].astype(str) != joined[key + "_v2"].astype(str)).any():
            raise ValueError(f"Spalte {key} der v2-Datei weicht von der Datenbank ab.")
    saved = backup_database()
    print(f"Sicherung vor dem Einspielen: {saved}")
    with connect(False) as con:
        con.execute("BEGIN IMMEDIATE")
        existing = {r[1] for r in con.execute("PRAGMA table_info(matches)")}
        for column, kind in V2_COLUMNS.items():
            if column not in existing:
                con.execute(f"ALTER TABLE matches ADD COLUMN {quote(column)} {kind}")
        columns = list(V2_COLUMNS)
        sql = "UPDATE matches SET " + ", ".join(f"{quote(c)}=?" for c in columns) + " WHERE game_id=?"
        rows = values[columns + ["game_id"]].itertuples(index=False, name=None)
        con.executemany(sql, [tuple(None if pd.isna(v) else v for v in row) for row in rows])
        meta = dict(con.execute("SELECT key, value FROM meta"))
        version = int(meta.get("data_version", 0)) + 1
        meta.update(
            data_version=str(version),
            seed_v2_sha256=checksum,
            updated_at=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        )
        con.executemany("INSERT OR REPLACE INTO meta VALUES (?,?)", meta.items())
    counts = values.wetter_gueltig.sum(), values.wetter_verifiziert.sum()
    print(f"Datenstand v2 eingespielt: {len(values)} Spiele, {counts[0]} mit Anstoßzeit und Wetter, "
          f"davon {counts[1]} je Spiel belegt; Datenversion {version}.")
    return version


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Startbestand (v1) und Datenstand v2 in die Datenbank laden.")
    parser.add_argument("path", nargs="?", help="v1-Datei; ohne Angabe data/seed/Match_statistics_enriched.parquet")
    parser.add_argument("--v2", nargs="?", const="", metavar="PFAD",
                        help="nur Datenstand v2 einspielen (Standard: data/seed/Match_statistics_v2.parquet)")
    args = parser.parse_args()
    try:
        if args.v2 is not None:
            seed_v2(args.v2 or None)
        else:
            seed(args.path)
            if args.path is None:
                try:
                    seed_v2()
                except FileNotFoundError as exc:
                    print(f"ACHTUNG: {exc}. Die Webseite zeigt dann keine Anstoßzeit-Herkunft und kein "
                          "v2-Wetter und weist darauf hin.", file=sys.stderr)
    except (ValueError, OSError, sqlite3.Error) as exc:
        sys.exit(f"Daten konnten nicht geladen werden: {exc}")
