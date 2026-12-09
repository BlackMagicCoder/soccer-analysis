"""Datenstand v2 in the database and the API: classes, weather only with an established kickoff."""

import sqlite3

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from soccer_api import main
from soccer_api.db import ROOT, connect, data_dir
from soccer_api.seed import KICKOFF_CLASSES, seed, seed_v2

WITH_KICKOFF = {"bestaetigt", "football-data", "versatz-korrigiert"}


def make_v2(frame):
    frame = frame.copy()
    frame["kickoff_quelle"] = [KICKOFF_CLASSES[i % len(KICKOFF_CLASSES)] for i in range(len(frame))]
    valid = frame.kickoff_quelle.isin(WITH_KICKOFF)
    frame["kickoff_utc"] = pd.to_datetime(frame.date).where(valid)
    frame["kickoff_grund"] = np.where(valid, "Understat und football-data gleich", "Versatz der Woche nicht belegt")
    frame["versatz_stunden"] = pd.array([1 if c == "versatz-korrigiert" else None for c in frame.kickoff_quelle],
                                        dtype="Int64")
    frame["versatz_beleg"] = np.where(frame.kickoff_quelle == "versatz-korrigiert", "eigene Ankerspiele", None)
    frame["wetter_gueltig"] = valid
    frame["wetter_verifiziert"] = frame.kickoff_quelle.isin(["bestaetigt", "football-data"])
    frame["tore_abweichung_football_data"] = frame.game_id == 0
    for col in ("w_temp", "w_wind", "w_precip_2h", "w_temp_diff_away"):
        shift = np.where(frame.kickoff_quelle == "bestaetigt", 0.0, 1.0)
        frame[col + "_v2"] = (frame[col] + shift).where(valid)
    return frame


@pytest.fixture
def v2_file(seed_file, tmp_path):
    path = tmp_path / "v2.parquet"
    make_v2(pd.read_parquet(seed_file)).to_parquet(path)
    return path


@pytest.fixture
def v2_client(seed_file, v2_file):
    seed(seed_file)
    seed_v2(v2_file)
    main.quality_body.cache_clear()
    with TestClient(main.app) as client:
        yield client


def test_seed_v2_adds_columns_only(seed_file, v2_file):
    seed(seed_file)
    with connect() as con:
        before = pd.read_sql_query("SELECT * FROM matches ORDER BY game_id", con)
    assert seed_v2(v2_file) == 2
    backups = list((data_dir() / "backups").glob("soccer-*.db"))
    assert len(backups) == 1
    with sqlite3.connect(backups[0]) as con:
        assert "kickoff_utc" not in [r[1] for r in con.execute("PRAGMA table_info(matches)")]
    with connect() as con:
        after = pd.read_sql_query("SELECT * FROM matches ORDER BY game_id", con)
        meta = dict(con.execute("SELECT key, value FROM meta"))
    pd.testing.assert_frame_equal(before, after[before.columns])
    assert meta["data_version"] == "2" and len(meta["seed_v2_sha256"]) == 64
    excluded = after[after.wetter_gueltig == 0]
    assert len(excluded) and excluded[["kickoff_utc", "w_temp_v2", "w_wind_v2", "w_precip_2h_v2",
                                        "w_temp_diff_away_v2"]].isna().all().all()
    assert seed_v2(v2_file) == 2  # unchanged file: no new version, no new backup
    assert len(list((data_dir() / "backups").glob("soccer-*.db"))) == 1


@pytest.mark.parametrize("damage", ["weather_without_kickoff", "other_goals", "missing_match", "unknown_class"])
def test_seed_v2_rejects_inconsistent_files(seed_file, v2_file, damage):
    seed(seed_file)
    frame = pd.read_parquet(v2_file)
    if damage == "weather_without_kickoff":
        row = frame.index[~frame.wetter_gueltig][0]
        frame.loc[row, "w_temp_v2"] = 12.0
    elif damage == "other_goals":
        frame.loc[3, "home_goals"] += 1
    elif damage == "missing_match":
        frame = frame.iloc[1:]
    else:
        frame.loc[0, "kickoff_quelle"] = "geschaetzt"
    frame.to_parquet(v2_file)
    with pytest.raises(ValueError):
        seed_v2(v2_file)
    with connect() as con:
        assert dict(con.execute("SELECT key, value FROM meta"))["data_version"] == "1"
        assert "kickoff_utc" not in [r[1] for r in con.execute("PRAGMA table_info(matches)")]


def test_seed_v2_requires_file_and_database(tmp_path, monkeypatch, v2_file):
    monkeypatch.setenv("SOCCER_DATA_DIR", str(tmp_path / "leer"))
    with pytest.raises(FileNotFoundError, match="Datenstand v2 fehlt"):
        seed_v2()
    with pytest.raises(ValueError, match="Startbestand"):
        seed_v2(v2_file)


def test_without_v2_the_api_says_so(client):
    assert client.get("/api/meta").json()["datenstand"] == "v1"
    assert client.get("/api/meta").json()["weather_counts"] is None
    response = client.get("/api/quality")
    assert response.status_code == 503 and "nicht geladen" in response.json()["detail"]


def test_quality_endpoint(v2_client, v2_file):
    frame = pd.read_parquet(v2_file)
    payload = v2_client.get("/api/quality").json()
    expected = frame.kickoff_quelle.value_counts()
    assert [c["key"] for c in payload["classes"]] == list(KICKOFF_CLASSES)
    assert all(c["n"] == expected[c["key"]] for c in payload["classes"])
    tiers = payload["tiers"]
    assert tiers["belegt"] == frame.wetter_verifiziert.sum()
    assert tiers["abgeleitet"] == (frame.kickoff_quelle == "versatz-korrigiert").sum()
    assert tiers["ohne"] == (~frame.wetter_gueltig).sum() == len(payload["excluded"])
    assert sum(tiers.values()) == payload["n_matches"] == 800
    assert payload["weather_without_kickoff"] == 0 and payload["unclassified"] == 0
    assert {r["kickoff_class"] for r in payload["excluded"]} == set(KICKOFF_CLASSES) - WITH_KICKOFF
    assert all(r["reason"] for r in payload["excluded"])
    assert sum(r["n"] for r in payload["by_season_league"]) == 800
    assert [g["game_id"] for g in payload["goal_mismatches"]] == [0]
    rows = {(r["field"], r["group"]): r for r in payload["weather_comparison"]}
    assert rows[("w_temp", "bestaetigt")]["share_equal"] == 100
    assert rows[("w_temp", "football-data")]["equal"] == 0
    assert rows[("w_temp", "alle mit Wetter")]["n"] == frame.wetter_gueltig.sum()
    assert v2_client.get("/api/meta").json()["weather_counts"] == {"all": tiers["belegt"] + tiers["abgeleitet"],
                                                                   "verified": tiers["belegt"]}


def test_excluded_matches_have_no_weather(v2_client):
    cols = v2_client.get("/api/matches").json()["columns"]
    for i, kind in enumerate(cols["kickoff_class"]):
        weather = [cols[k][i] for k in ("w_temp_v2", "w_wind_v2", "w_precip_2h_v2", "w_temp_diff_away_v2")]
        if kind in WITH_KICKOFF:
            assert cols["kickoff_utc"][i] is not None and weather[0] is not None
        else:
            assert cols["kickoff_utc"][i] is None and weather == [None] * 4
    weather = v2_client.get("/api/source/open-meteo").json()
    assert weather["datenstand"] == "v2"
    assert set(weather["columns"]["kickoff_class"]) <= WITH_KICKOFF
    assert weather["n"] + weather["n_without_kickoff"] == 800
    assert v2_client.get("/api/status").json()["weather_v2"]["without"] == weather["n_without_kickoff"]


REAL_V1 = ROOT / "data/seed/Match_statistics_enriched.parquet"
REAL_V2 = ROOT / "data/seed/Match_statistics_v2.parquet"


@pytest.mark.skipif(not (REAL_V1.exists() and REAL_V2.exists()), reason="Reale Datendateien fehlen.")
def test_real_v2_matches_documentation(tmp_path, monkeypatch):
    monkeypatch.setenv("SOCCER_DATA_DIR", str(tmp_path))
    seed(REAL_V1)
    seed_v2(REAL_V2)
    main.quality_body.cache_clear()
    with TestClient(main.app) as client:
        payload = client.get("/api/quality").json()
    assert payload["tiers"] == {"belegt": 12278, "abgeleitet": 8626, "ohne": 685}
    assert {c["key"]: c["n"] for c in payload["classes"]} == {
        "bestaetigt": 11855, "football-data": 423, "versatz-korrigiert": 8626,
        "unsicher": 452, "widerspruechlich": 190, "fehlend": 43}
    assert payload["weather_without_kickoff"] == 0
    documented = pd.read_csv(ROOT / "docs/datenstand-v2-ausschluesse.csv")
    served = pd.DataFrame(payload["excluded"]).set_index("game_id").loc[documented.game_id]
    assert (served.reason.values == documented.grund.values).all()
    assert (served.kickoff_class.values == documented.kickoff_quelle.values).all()
    assert {g["game_id"]: g["goals_football_data"] for g in payload["goal_mismatches"]} == {945: "0:3", 27866: "0:2"}
    la_liga = {r["evidence"]: r["n"] for r in payload["offset_evidence"] if r["league"] == 4}
    assert la_liga == {"andere Ligen derselben Woche": 1745}
