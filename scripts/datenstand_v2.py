"""Datenstand v2: kickoff times with documented provenance, weather and temperature difference regenerated.

Reads v1 (data/seed/Match_statistics_enriched.parquet, never modified) and the football-data comparison
(data/extern/football-data/abgleich_spiele.parquet from scripts/gegenpruefung_football_data.py).
Writes data/seed/Match_statistics_v2.parquet once all required weather is cached, plus
docs/datenstand-v2-ausschluesse.csv.

Principle: nothing is imputed. A match gets a kickoff time only from football-data (per-match verified) or
from the Understat time minus an offset that is established for its league and week by anchor matches
(derived correction). Everything else stays without kickoff time and without weather.

Weather: Open-Meteo Historical Weather API, default model, timezone=GMT, one request per stadium and season
window. Raw responses are cached unchanged under data/extern/open-meteo/; re-runs use the cache. The download
respects the free-tier limits with a rolling budget and stops (resumable) when a limit is reached.

Run:
    .venv\\Scripts\\python.exe scripts\\datenstand_v2.py            # download what is allowed, then build v2
    .venv\\Scripts\\python.exe scripts\\datenstand_v2.py --offline  # cache only, no network
"""

import argparse
import hashlib
import json
import math
import sys
import time
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
V1 = ROOT / "data" / "seed" / "Match_statistics_enriched.parquet"
V2 = ROOT / "data" / "seed" / "Match_statistics_v2.parquet"
COMPARISON = ROOT / "data" / "extern" / "football-data" / "abgleich_spiele.parquet"
WEATHER_DIR = ROOT / "data" / "extern" / "open-meteo"
WEATHER_LOG = WEATHER_DIR / "downloads.jsonl"
EXCLUSIONS_CSV = ROOT / "docs" / "datenstand-v2-ausschluesse.csv"
OFFSETS_CSV = ROOT / "docs" / "datenstand-v2-versatz.csv"

LONDON = ZoneInfo("Europe/London")
LEAGUE_ZONES = {"E0": "Europe/London", "SP1": "Europe/Madrid", "I1": "Europe/Rome",
                "D1": "Europe/Berlin", "F1": "Europe/Paris"}
LEAGUE_NAMES = {"E0": "Premier League", "SP1": "La Liga", "I1": "Serie A", "D1": "Bundesliga", "F1": "Ligue 1"}
FIRST_TIMED_SEASON = 2019  # football-data has `Time` from 2019/20 on

# Anchor slots: the dominant fixed local kickoff slot of a league (weekday 0=Monday, local time),
# valid for the given seasons. Checked against the data: share of matches on the slot per period.
ANCHORS = {
    "D1": (5, 15, 30, range(2014, 2026)),  # Saturday 15:30
    "E0": (5, 15, 0, range(2014, 2026)),  # Saturday 15:00
    "I1": (6, 15, 0, range(2014, 2026)),  # Sunday 15:00
    "F1": (5, 20, 0, range(2014, 2020)),  # Saturday 20:00 (until 2019/20)
}
MIN_VOTES = 3  # anchor matches needed to establish the offset of a league-week
MIN_RATIO = 2  # the winning offset needs at least this many times the votes of the runner-up
MIN_TRANSFER_LEAGUES = 2  # other leagues with own evidence needed to transfer an offset
PLAUSIBLE_LOCAL = (11 * 60, 23 * 60 + 30)  # corrected local kickoff must lie in [11:00, 23:30]
DST_LAG_DAYS = 7  # days after a clock change in which the "old offset" error is accepted as systematic
SLOT_COMMON, SLOT_RARE = 0.03, 0.01  # slot test for groups of deviating matches (2019/20+)
MIN_GROUP = 3
MIN_RUN = 5  # consecutive matches of a league with the identical +-60 min difference = systematic

CLASS_CONFIRMED = "bestaetigt"
CLASS_FD = "football-data"
CLASS_CORRECTED = "versatz-korrigiert"
CLASS_CONFLICT = "widerspruechlich"
CLASS_MISSING = "fehlend"
CLASS_UNCERTAIN = "unsicher"
CLASSES = (CLASS_CONFIRMED, CLASS_FD, CLASS_CORRECTED, CLASS_CONFLICT, CLASS_MISSING, CLASS_UNCERTAIN)

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
HOURLY = "temperature_2m,wind_speed_10m,precipitation"
USER_AGENT = "Mozilla/5.0 (compatible; weather-archive-script)"
LIMIT_MINUTE, LIMIT_HOUR, LIMIT_DAY = 500, 4500, 9500  # below the free tier (600 / 5000 / 10000)
PAUSE_SECONDS = 1.5
WINDOW_GAP_DAYS = 28  # split a stadium-season window at gaps longer than this (e.g. 2020 interruption)


# ---------------------------------------------------------------- pure helpers: kickoff


def anchor_utc(day, hour, minute, zone):
    """UTC (naive) of a local anchor time on a calendar day."""
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=ZoneInfo(zone)).astimezone(
        timezone.utc).replace(tzinfo=None)


def implied_offset_hours(moment, anchor_moment):
    """Whole-hour difference between a recorded time and the anchor's UTC time, else None."""
    seconds = (moment - anchor_moment).total_seconds()
    return int(seconds // 3600) if seconds % 3600 == 0 else None


def london_dst(moment):
    return bool(moment.replace(tzinfo=LONDON).dst())


def segment_key(moment):
    """Week segment: ISO week, split at the British clock change."""
    year, week, _ = moment.isocalendar()
    return (year, week, london_dst(moment))


def decide_offset(votes):
    """Offset with at least MIN_VOTES votes and MIN_RATIO times the runner-up, else None."""
    if not votes:
        return None
    ranked = Counter(votes).most_common()
    best, count = ranked[0]
    runner_up = ranked[1][1] if len(ranked) > 1 else 0
    return best if count >= MIN_VOTES and count >= MIN_RATIO * runner_up else None


def fill_from_neighbours(segments, own):
    """Offsets for segments without own evidence when both neighbouring established segments agree.

    segments: chronologically sorted keys of one league-season; own: {key: offset}. Filling never crosses a
    clock change (all three segments must share the DST state)."""
    filled = {}
    established = [key for key in segments if key in own]
    for key in segments:
        if key in own:
            continue
        before = [k for k in established if k < key]
        after = [k for k in established if k > key]
        if not before or not after:
            continue
        prev, nxt = before[-1], after[0]
        if own[prev] == own[nxt] and prev[2] == nxt[2] == key[2]:
            filled[key] = own[prev]
    return filled


def resolve_conflicts(own_by_league):
    """{league: offset} of one week segment -> (kept, discarded leagues).

    If the leagues' own offsets differ, only the strict majority value (held by at least two leagues and
    by more leagues than any other value) is kept; leagues with another value are discarded. Without such a
    majority all are discarded."""
    values = Counter(own_by_league.values())
    if len(values) <= 1:
        return dict(own_by_league), set()
    ranked = values.most_common()
    best, count = ranked[0]
    if count >= 2 and count > ranked[1][1]:
        kept = {league: value for league, value in own_by_league.items() if value == best}
    else:
        kept = {}
    return kept, set(own_by_league) - set(kept)


def systematic_runs(diffs, min_run):
    """Indices (positions) of matches in runs of at least min_run consecutive identical +-60 differences."""
    marked, start = set(), 0
    for position in range(1, len(diffs) + 1):
        if position == len(diffs) or diffs[position] != diffs[start]:
            if diffs[start] in (60, -60) and position - start >= min_run:
                marked.update(range(start, position))
            start = position
    return marked


def transfer_offset(other_offsets):
    """Offset transferred from other leagues' own evidence in the same segment: all must agree."""
    values = set(other_offsets)
    if len(other_offsets) >= MIN_TRANSFER_LEAGUES and len(values) == 1:
        return values.pop()
    return None


def is_placeholder(moment, fd_day):
    """0:00 on the very day football-data names: no real kickoff time recorded."""
    return moment.hour == 0 and moment.minute == 0 and moment.date() == fd_day


def local_minutes(moment_utc, zone):
    local = moment_utc.replace(tzinfo=timezone.utc).astimezone(ZoneInfo(zone))
    return local.hour * 60 + local.minute


def uk_date(moment_utc):
    return moment_utc.replace(tzinfo=timezone.utc).astimezone(LONDON).date()


def classify_early(moment, fd_day, offset, zone):
    """Season before 2019/20: (class, kickoff_utc or None, reason)."""
    if is_placeholder(moment, fd_day):
        return CLASS_MISSING, None, "Uhrzeit 0:00 am Spieltag laut football-data (Platzhalter, keine Anstoßzeit)"
    if offset is None:
        return CLASS_UNCERTAIN, None, "Versatz der Woche nicht belegt"
    corrected = moment - timedelta(hours=offset)
    if uk_date(corrected) != fd_day:
        return CLASS_CONFLICT, None, "korrigiertes Datum weicht vom football-data-Datum ab"
    minutes = local_minutes(corrected, zone)
    if not PLAUSIBLE_LOCAL[0] <= minutes <= PLAUSIBLE_LOCAL[1]:
        return CLASS_UNCERTAIN, None, "korrigierte Ortszeit außerhalb 11:00–23:30"
    return CLASS_CORRECTED, corrected, f"Understat-Zeit minus {offset} h"


def dst_changes(years):
    """European clock changes (last Sunday of March and October, 01:00 UTC)."""
    changes = []
    for year in years:
        for month, sign in ((3, 1), (10, -1)):
            day = date(year, month, 31)
            while day.weekday() != 6:
                day -= timedelta(days=1)
            changes.append((datetime(year, month, day.day, 1, 0), sign))
    return changes


def dst_lag_sign(moment, changes):
    """+1 / -1 if the moment lies within DST_LAG_DAYS after a spring / autumn change, else 0."""
    for change, sign in changes:
        if change <= moment < change + timedelta(days=DST_LAG_DAYS):
            return sign
    return 0


def classify_late(moment, fd_day, fd_utc, week_offset, lag_sign, in_run, group_verdict):
    """Season 2019/20 or later: (class, kickoff_utc or None, reason)."""
    if moment.date() != fd_day:
        return CLASS_CONFLICT, None, "Datum weicht vom football-data-Datum ab"
    diff = int((moment - fd_utc).total_seconds() // 60)
    if diff == 0:
        return CLASS_CONFIRMED, fd_utc, "Understat und football-data gleich"
    if week_offset and diff == 60 * week_offset:
        return CLASS_FD, fd_utc, f"Understat um {week_offset} h versetzt wie die Ankerspiele der Woche"
    if lag_sign and diff == 60 * lag_sign:
        return CLASS_FD, fd_utc, "Understat mit dem Versatz vor der Zeitumstellung"
    if in_run:
        return CLASS_FD, fd_utc, f"Folge von mindestens {MIN_RUN} Spielen der Liga mit genau {diff:+d} Minuten"
    if group_verdict == CLASS_FD:
        return CLASS_FD, fd_utc, "Gruppe: football-data-Zeit auf üblichem Termin, Understat-Zeit nicht"
    if group_verdict == "spricht für Understat":
        return CLASS_CONFLICT, None, "Gruppe: Understat-Zeit auf üblichem Termin, football-data-Zeit nicht"
    return CLASS_CONFLICT, None, f"Understat und football-data weichen um {diff} Minuten ab"


# ---------------------------------------------------------------- pure helpers: weather


def kickoff_hours(kickoff):
    """Hour containing the kickoff and the following hour (v1 definition)."""
    start = kickoff.replace(minute=0, second=0, microsecond=0)
    return start, start + timedelta(hours=1)


def precipitation_2h(first, second):
    """Sum of two hourly values; missing if either is missing."""
    if first is None or second is None or _isnan(first) or _isnan(second):
        return math.nan
    return round(first + second, 2)


def _isnan(value):
    return isinstance(value, float) and math.isnan(value)


def match_weather(lookup, kickoff, home, away):
    """Weather of one match from {(location, 'YYYY-MM-DDTHH:00'): (temp, wind, precip)}.

    Returns (temp, wind, precip_2h, temp_diff); all NaN without kickoff."""
    if kickoff is None or pd.isna(kickoff):
        return (math.nan,) * 4
    first, second = kickoff_hours(kickoff)
    key1, key2 = first.strftime("%Y-%m-%dT%H:%M"), second.strftime("%Y-%m-%dT%H:%M")
    nan3 = (math.nan, math.nan, math.nan)
    home1, home2 = lookup.get((home, key1), nan3), lookup.get((home, key2), nan3)
    away1 = lookup.get((away, key1), nan3)
    temp, wind = _value(home1[0]), _value(home1[1])
    away_temp = _value(away1[0])
    diff = round(temp - away_temp, 1) if not (math.isnan(temp) or math.isnan(away_temp)) else math.nan
    return temp, wind, precipitation_2h(_value(home1[2]), _value(home2[2])), diff


def _value(value):
    return math.nan if value is None else float(value)


def request_weight(start, end):
    """Open-Meteo weighting: one call per started 14 days of one location (3 variables < 10)."""
    days = (end - start).days + 1
    return max(1.0, days / 14)


def plan_windows(dates, gap_days=WINDOW_GAP_DAYS):
    """Split sorted dates into [start, end] windows at gaps longer than gap_days."""
    windows = []
    for day in sorted(set(dates)):
        if windows and (day - windows[-1][1]).days <= gap_days:
            windows[-1][1] = day
        else:
            windows.append([day, day])
    return [tuple(window) for window in windows]


# ---------------------------------------------------------------- data: kickoff classification


def load_inputs():
    v1 = pd.read_parquet(V1)
    comparison = pd.read_parquet(COMPARISON, columns=[
        "game_id", "division", "fd_date", "fd_time_uk", "fd_kickoff_utc", "kickoff_diff_minutes",
        "goals_match", "fd_home_goals", "fd_away_goals"])
    if len(comparison) != len(v1) or not comparison["game_id"].is_unique:
        raise SystemExit("Abgleichsdatei passt nicht zu v1.")
    merged = v1[["game_id", "league_id", "season_id", "date", "home_team", "away_team"]].merge(
        comparison, on="game_id", how="left", validate="one_to_one")
    if merged["division"].isna().any():
        raise SystemExit("Nicht jedes Spiel hat einen football-data-Abgleich.")
    merged["season_id"] = merged["season_id"].astype(int)
    return v1, merged


def anchor_votes(frame):
    """{(division, segment): [(offset, kickoff)]} from anchor matches."""
    votes = {}
    for division, (weekday, hour, minute, seasons) in ANCHORS.items():
        part = frame[(frame["division"] == division) & frame["season_id"].isin(list(seasons))
                     & (frame["date"].dt.day_of_week == weekday)]
        for moment in part["date"]:
            moment = moment.to_pydatetime()
            offset = implied_offset_hours(moment, anchor_utc(moment, hour, minute, LEAGUE_ZONES[division]))
            if offset is not None:
                votes.setdefault((division, segment_key(moment)), []).append((offset, moment))
    return votes


def week_offsets(frame):
    """Per (division, segment): offset and evidence; returns dict and an evidence table."""
    frame = frame.assign(segment=[segment_key(t.to_pydatetime()) for t in frame["date"]])
    votes = anchor_votes(frame)
    decided_own, single_time = {}, set()
    for key, values in votes.items():
        decided = decide_offset([offset for offset, _ in values])
        if decided is not None:
            decided_own[key] = decided
            if len({moment for offset, moment in values if offset == decided}) == 1:
                single_time.add(key)
    own, discarded = {}, set()
    for seg in {seg for _, seg in decided_own}:
        by_league = {d: decided_own[(d, s)] for d, s in decided_own if s == seg}
        kept, dropped = resolve_conflicts(by_league)
        if len(kept) == 1 and (next(iter(kept)), seg) in single_time:
            # one league alone, all its votes from one kickoff time: not established on its own
            # (only the neighbour rule below can still give this week an offset)
            kept = {}
        own.update({(d, seg): v for d, v in kept.items()})
        discarded.update((d, seg) for d in dropped)
    result, rows = {}, []
    for (division, season), group in frame.groupby(["division", "season_id"]):
        segments = sorted(set(group["segment"]))
        own_league = {seg: own[(division, seg)] for seg in segments if (division, seg) in own}
        filled = fill_from_neighbours(segments, own_league)
        for seg in segments:
            values = [offset for offset, _ in votes.get((division, seg), [])]
            counts = Counter(values).most_common(2)
            others = [own[(d, seg)] for d in LEAGUE_ZONES if d != division and (d, seg) in own]
            if seg in own_league:
                offset, evidence = own_league[seg], "eigene Ankerspiele"
            elif (division, seg) in discarded:
                offset, evidence = None, "eigene Ankerspiele verworfen (Widerspruch zu anderen Ligen derselben Woche)"
            elif seg in filled:
                offset, evidence = filled[seg], "Nachbarwochen derselben Liga"
            else:
                offset = transfer_offset(others)
                evidence = "andere Ligen derselben Woche" if offset is not None else "nicht belegt"
            result[(division, seg)] = (offset, evidence)
            rows.append({"division": division, "season_id": season, "segment": seg, "offset": offset,
                         "evidence": evidence, "anchor_matches": len(values),
                         "votes_best": counts[0][1] if counts else 0,
                         "votes_second": counts[1][1] if len(counts) > 1 else 0,
                         "other_leagues": len(others), "matches": int((group["segment"] == seg).sum())})
    return result, pd.DataFrame(rows)


def slot_frequencies(frame):
    """{(division, season): {(weekday, minutes): share}} from confirmed matches (2019/20+)."""
    result = {}
    confirmed = frame[(frame["season_id"] >= FIRST_TIMED_SEASON) & (frame["kickoff_diff_minutes"] == 0)]
    for (division, season), group in confirmed.groupby(["division", "season_id"]):
        zone = LEAGUE_ZONES[division]
        slots = Counter(_slot(t.to_pydatetime(), zone) for t in group["date"])
        result[(division, season)] = {slot: count / len(group) for slot, count in slots.items()}
    return result


def _slot(moment_utc, zone):
    local = moment_utc.replace(tzinfo=timezone.utc).astimezone(ZoneInfo(zone))
    return local.weekday(), local.hour * 60 + local.minute


def run_members(frame):
    """game_ids in runs of >= MIN_RUN consecutive matches (per league-season) with identical +-60 min."""
    members = set()
    late = frame[frame["season_id"] >= FIRST_TIMED_SEASON].sort_values(["division", "season_id", "date", "game_id"])
    for _, group in late.groupby(["division", "season_id"]):
        diffs = [int(d) for d in group["kickoff_diff_minutes"]]
        ids = list(group["game_id"])
        members.update(ids[i] for i in systematic_runs(diffs, MIN_RUN))
    return members


def group_verdicts(frame, offsets, changes, slots, runs):
    """Groups (division, season, difference) of 2019/20+ deviations not covered by the systematic rules."""
    verdicts, rows = {}, []
    late = frame[(frame["season_id"] >= FIRST_TIMED_SEASON) & (frame["kickoff_diff_minutes"] != 0)
                 & (frame["date"].dt.date == frame["fd_date"])]
    candidates = []
    for row in late.itertuples():
        moment = row.date.to_pydatetime()
        offset = offsets[(row.division, segment_key(moment))][0]
        diff = int(row.kickoff_diff_minutes)
        if (offset and diff == 60 * offset) or (dst_lag_sign(moment, changes) * 60 == diff and diff) \
                or row.game_id in runs:
            continue
        candidates.append(row)
    by_group = {}
    for row in candidates:
        by_group.setdefault((row.division, row.season_id, int(row.kickoff_diff_minutes)), []).append(row)
    for key, members in by_group.items():
        division, season, diff = key
        freq = slots.get((division, season), {})
        zone = LEAGUE_ZONES[division]
        fd_common = sum(freq.get(_slot(r.fd_kickoff_utc.to_pydatetime(), zone), 0) >= SLOT_COMMON for r in members)
        pq_rare = sum(freq.get(_slot(r.date.to_pydatetime(), zone), 0) < SLOT_RARE for r in members)
        pq_common = sum(freq.get(_slot(r.date.to_pydatetime(), zone), 0) >= SLOT_COMMON for r in members)
        fd_rare = sum(freq.get(_slot(r.fd_kickoff_utc.to_pydatetime(), zone), 0) < SLOT_RARE for r in members)
        if len(members) < MIN_GROUP:
            verdict = "Einzelfall"
        elif fd_common == len(members) and pq_rare == len(members):
            verdict = CLASS_FD
        elif pq_common == len(members) and fd_rare == len(members):
            verdict = "spricht für Understat"
        else:
            verdict = "nicht eindeutig"
        for row in members:
            verdicts[row.game_id] = verdict
        rows.append({"Liga": LEAGUE_NAMES[division], "Saison": _season(season), "Differenz (min)": diff,
                     "Spiele": len(members), "fd-Zeit üblich": fd_common, "Understat-Zeit selten": pq_rare,
                     "Understat-Zeit üblich": pq_common, "fd-Zeit selten": fd_rare, "Urteil": verdict})
    return verdicts, pd.DataFrame(rows)


def classify(frame):
    offsets, evidence = week_offsets(frame)
    changes = dst_changes(range(2014, 2027))
    slots = slot_frequencies(frame)
    runs = run_members(frame)
    verdicts, groups = group_verdicts(frame, offsets, changes, slots, runs)
    classes, kickoffs, reasons, offset_col, evidence_col = [], [], [], [], []
    for row in frame.itertuples():
        moment = row.date.to_pydatetime()
        offset, source = offsets[(row.division, segment_key(moment))]
        fd_day = row.fd_date
        if row.season_id >= FIRST_TIMED_SEASON:
            fd_utc = row.fd_kickoff_utc.to_pydatetime()
            result = classify_late(moment, fd_day, fd_utc, offset, dst_lag_sign(moment, changes),
                                   row.game_id in runs, verdicts.get(row.game_id))
        else:
            result = classify_early(moment, fd_day, offset, LEAGUE_ZONES[row.division])
        classes.append(result[0])
        kickoffs.append(result[1])
        reasons.append(result[2])
        offset_col.append(offset if row.season_id < FIRST_TIMED_SEASON else None)
        evidence_col.append(source if row.season_id < FIRST_TIMED_SEASON else None)
    out = frame[["game_id"]].copy()
    out["kickoff_utc"] = pd.to_datetime(pd.Series(kickoffs, index=frame.index, dtype="object"))
    out["kickoff_quelle"] = pd.Series(classes, index=frame.index, dtype="string")
    out["kickoff_grund"] = pd.Series(reasons, index=frame.index, dtype="string")
    out["versatz_stunden"] = pd.Series(offset_col, index=frame.index, dtype="Int64")
    out["versatz_beleg"] = pd.Series(evidence_col, index=frame.index, dtype="string")
    out["wetter_gueltig"] = out["kickoff_utc"].notna()
    out["wetter_verifiziert"] = out["kickoff_quelle"].isin([CLASS_CONFIRMED, CLASS_FD])
    out["tore_abweichung_football_data"] = ~frame["goals_match"].astype(bool)
    return out, evidence, groups, offsets


def method_check(frame, offsets):
    """Validation on 2019/20+: does 'Understat minus week offset' reproduce football-data UTC?"""
    late = frame[frame["season_id"] >= FIRST_TIMED_SEASON]
    total = established = equal = 0
    for row in late.itertuples():
        total += 1
        offset, _ = offsets[(row.division, segment_key(row.date.to_pydatetime()))]
        if offset is None:
            continue
        established += 1
        equal += row.date.to_pydatetime() - timedelta(hours=offset) == row.fd_kickoff_utc.to_pydatetime()
    return total, established, equal


# ---------------------------------------------------------------- weather download


def location_key(lat, lon):
    return f"{lat:.6f},{lon:.6f}"


def needed_windows(v1, kickoff):
    """{(location, start, end): (lat, lon)} for all matches with a kickoff time."""
    frame = v1[["game_id", "season_id", "home_lat", "home_lon", "away_lat", "away_lon"]].assign(
        kickoff=kickoff.values)
    frame = frame[frame["kickoff"].notna()]
    dates = {}
    for row in frame.itertuples():
        first, second = kickoff_hours(row.kickoff.to_pydatetime())
        for lat, lon in ((row.home_lat, row.home_lon), (row.away_lat, row.away_lon)):
            key = (location_key(lat, lon), int(row.season_id))
            dates.setdefault(key, (lat, lon, set()))[2].update({first.date(), second.date()})
    windows = {}
    for (location, _season), (lat, lon, days) in sorted(dates.items()):
        for start, end in plan_windows(days):
            windows[(location, start, end)] = (lat, lon)
    return windows


def cache_path(location, start, end):
    return WEATHER_DIR / location.replace(",", "_") / f"{start.isoformat()}_{end.isoformat()}.json"


def weather_url(lat, lon, start, end):
    return ARCHIVE_URL + "?" + urlencode(dict(
        latitude=lat, longitude=lon, start_date=start.isoformat(), end_date=end.isoformat(),
        hourly=HOURLY, wind_speed_unit="kmh", timezone="GMT"))


def read_log():
    if not WEATHER_LOG.exists():
        return []
    return [json.loads(line) for line in WEATHER_LOG.read_text(encoding="utf-8").splitlines() if line.strip()]


def used_weight(log, now, seconds):
    border = now - timedelta(seconds=seconds)
    return sum(entry["gewicht"] for entry in log
               if entry.get("status") == 200 and datetime.fromisoformat(entry["zeit_utc"]) > border)


class LimitReached(Exception):
    pass


def download(windows, budget):
    """Fetch missing windows within the rolling limits; returns (fetched, weight, failures, stop_reason)."""
    log = read_log()
    missing = [(key, coords) for key, coords in windows.items() if not cache_path(*key).exists()]
    fetched, weight_sum, failures, stop = 0, 0.0, [], None
    for (location, start, end), (lat, lon) in missing:
        weight = request_weight(start, end)
        if weight_sum + weight > budget:
            stop = f"Budget dieses Laufs erreicht ({budget:.0f} gewichtete Aufrufe)"
            break
        while True:
            now = datetime.now(timezone.utc)
            if used_weight(log, now, 86400) + weight > LIMIT_DAY:
                stop = "Tageslimit erreicht (rollierend 24 h)"
                break
            if used_weight(log, now, 3600) + weight > LIMIT_HOUR or used_weight(log, now, 60) + weight > LIMIT_MINUTE:
                time.sleep(30)
                continue
            break
        if stop:
            break
        url = weather_url(lat, lon, start, end)
        try:
            body = fetch(url)
        except LimitReached as error:
            stop = str(error)
            break
        except (HTTPError, URLError, TimeoutError, ValueError) as error:
            failures.append((location, start, end, str(error)))
            log_entry(log, url, None, weight, getattr(error, "code", "Fehler"))
            continue
        path = cache_path(location, start, end)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        log_entry(log, url, body, weight, 200)
        fetched += 1
        weight_sum += weight
        time.sleep(PAUSE_SECONDS)
    return fetched, weight_sum, failures, stop


def fetch(url, attempts=3):
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    for attempt in range(attempts):
        try:
            with urlopen(request, timeout=120) as response:
                body = response.read()
            payload = json.loads(body)
            if payload.get("error") or "hourly" not in payload:
                raise ValueError(f"Open-Meteo-Antwort ohne Stundenwerte: {payload.get('reason')}")
            return body
        except HTTPError as error:
            if error.code != 429:
                raise
            reason = error.read().decode("utf-8", "replace")[:200]
            retry = error.headers.get("Retry-After")
            wait = float(retry) if retry and retry.isdigit() else 60 * (attempt + 1)
            if "daily" in reason.lower() or "hourly" in reason.lower() or wait > 120 or attempt == attempts - 1:
                raise LimitReached(f"HTTP 429 von Open-Meteo: {reason}") from error
            time.sleep(wait)
    raise LimitReached("HTTP 429 wiederholt")


def log_entry(log, url, body, weight, status):
    entry = {"zeit_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "url": url,
             "status": status, "gewicht": round(weight, 3)}
    if body is not None:
        entry.update(bytes=len(body), sha256=hashlib.sha256(body).hexdigest())
    log.append(entry)
    WEATHER_DIR.mkdir(parents=True, exist_ok=True)
    with WEATHER_LOG.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(entry) + "\n")


def load_lookup(windows):
    """{(location, hour): (temp, wind, precip)} from cached windows; counts null values."""
    lookup, nulls = {}, Counter()
    for (location, start, end) in windows:
        path = cache_path(location, start, end)
        if not path.exists():
            continue
        hourly = json.loads(path.read_text(encoding="utf-8"))["hourly"]
        for index, stamp in enumerate(hourly["time"]):
            values = (hourly["temperature_2m"][index], hourly["wind_speed_10m"][index],
                      hourly["precipitation"][index])
            lookup[(location, stamp)] = values
            for name, value in zip(("temperature_2m", "wind_speed_10m", "precipitation"), values):
                nulls[name] += value is None
    return lookup, nulls


# ---------------------------------------------------------------- report helpers


def _season(season):
    return f"{season}/{(season + 1) % 100:02d}"


def markdown_table(frame):
    columns = [str(column) for column in frame.columns]
    lines = ["| " + " | ".join(columns) + " |", "| " + " | ".join("---" for _ in columns) + " |"]
    for row in frame.itertuples(index=False):
        lines.append("| " + " | ".join("" if pd.isna(value) else str(value) for value in row) + " |")
    return "\n".join(lines)


def percent(part, whole):
    return f"{100 * part / whole:.2f} %".replace(".", ",") if whole else "–"


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


# ---------------------------------------------------------------- report: kickoff


def report_kickoff(frame, result, evidence, groups, offsets):
    out = print
    data = frame.join(result.drop(columns="game_id"))
    data["Liga"] = data["division"].map(LEAGUE_NAMES)
    data["Saison"] = data["season_id"].map(_season)
    out("## Anstoßzeit: Klassen\n")
    counts = data["kickoff_quelle"].value_counts().reindex(CLASSES, fill_value=0)
    out(markdown_table(pd.DataFrame({"Klasse": counts.index, "Spiele": counts.values,
                                     "Anteil": [percent(v, len(data)) for v in counts.values]})))
    out(f"\nwetter_gueltig: {int(result['wetter_gueltig'].sum())}; wetter_verifiziert: "
        f"{int(result['wetter_verifiziert'].sum())}; Spiele gesamt: {len(data)}")
    out("\nJe Liga:\n")
    out(markdown_table(pd.crosstab(data["Liga"], data["kickoff_quelle"]).reindex(columns=CLASSES, fill_value=0)
                       .reset_index()))
    out("\nJe Saison:\n")
    out(markdown_table(pd.crosstab(data["Saison"], data["kickoff_quelle"]).reindex(columns=CLASSES, fill_value=0)
                       .reset_index()))
    out("\nGründe:\n")
    out(markdown_table(data.groupby(["kickoff_quelle", "kickoff_grund"]).size().reset_index(name="Spiele")))
    early = data[data["season_id"] < FIRST_TIMED_SEASON]
    out("\nVersatzbeleg (Saisons vor 2019/20, nur versatz-korrigiert):\n")
    corrected = early[early["kickoff_quelle"] == CLASS_CORRECTED]
    out(markdown_table(pd.crosstab(corrected["Liga"], corrected["versatz_beleg"]).reset_index()))

    out("\n## Versatz je Liga und Zeitraum (Saisons vor 2019/20)\n")
    table = evidence[evidence["season_id"] < FIRST_TIMED_SEASON].copy()
    table["start"] = [_segment_start(seg) for seg in table["segment"]]
    table = table.sort_values(["division", "start"])
    periods = []
    for division, group in table.groupby("division", sort=False):
        current = None
        for row in group.itertuples():
            label = "nicht belegt" if pd.isna(row.offset) else f"{int(row.offset):+d} h"
            if current and current["Versatz"] == label and current["_season"] == row.season_id:
                current["bis"] = row.start + timedelta(days=6)
                current["Spiele"] += row.matches
                current["Ankerspiele"] += row.anchor_matches
                current["Stimmen"] += row.votes_best
                current["Belege"].update([row.evidence])
            else:
                current = {"Liga": LEAGUE_NAMES[division], "_season": row.season_id, "von": row.start,
                           "bis": row.start + timedelta(days=6), "Versatz": label, "Spiele": row.matches,
                           "Ankerspiele": row.anchor_matches, "Stimmen": row.votes_best,
                           "Belege": Counter([row.evidence])}
                periods.append(current)
    frame_periods = pd.DataFrame(periods)
    frame_periods["Belege"] = frame_periods["Belege"].map(lambda c: ", ".join(f"{k} {v}" for k, v in c.items()))
    frame_periods["von"] = frame_periods["von"].map(lambda d: d.strftime("%d.%m.%Y"))
    frame_periods["bis"] = frame_periods["bis"].map(lambda d: d.strftime("%d.%m.%Y"))
    frame_periods = frame_periods.drop(columns="_season")
    out(markdown_table(frame_periods))
    frame_periods.to_csv(OFFSETS_CSV, index=False, encoding="utf-8", lineterminator="\n")

    out("\nVerdichtet: Monate mit gleichen verwendeten Versätzen (alle Ligen, nur versatz-korrigiert):\n")
    month = corrected["date"].dt.strftime("%Y-%m")
    per_month = corrected.groupby(month)["versatz_stunden"].agg(lambda s: tuple(sorted(set(int(v) for v in s))))
    counts = corrected.groupby(month).size()
    unsure = early[early["kickoff_quelle"] == CLASS_UNCERTAIN].groupby(
        early["date"].dt.strftime("%Y-%m")).size()
    own = evidence[(evidence["season_id"] < FIRST_TIMED_SEASON) & (evidence["evidence"] == "eigene Ankerspiele")]
    own_month = own.assign(m=[_segment_start(s).strftime("%Y-%m") for s in own["segment"]]).groupby("m")["votes_best"].sum()
    merged_rows = []
    for label in per_month.index:
        signature = per_month[label]
        if merged_rows and merged_rows[-1]["_sig"] == signature:
            row = merged_rows[-1]
            row["bis"] = label
        else:
            row = {"_sig": signature, "von": label, "bis": label, "korrigiert": 0, "unsicher": 0, "Ankerstimmen": 0}
            merged_rows.append(row)
        row["korrigiert"] += int(counts[label])
        row["unsicher"] += int(unsure.get(label, 0))
        row["Ankerstimmen"] += int(own_month.get(label, 0))
    compact = pd.DataFrame(merged_rows)
    compact.insert(3, "Versatz (h)", compact["_sig"].map(lambda sig: " / ".join(f"{v:+d}" for v in sig)))
    out(markdown_table(compact.drop(columns="_sig")))

    out("\nÜbereinstimmung der Ligen mit eigenen Belegen je Woche (alle Saisons):\n")
    own = evidence[evidence["evidence"] == "eigene Ankerspiele"]
    per_seg = own.groupby("segment")["offset"].agg(["nunique", "size"])
    multi = per_seg[per_seg["size"] >= 2]
    out(f"Wochenabschnitte mit mindestens zwei Ligen mit eigenen Belegen: {len(multi)}; "
        f"davon alle gleich: {int((multi['nunique'] == 1).sum())}; verschieden: {int((multi['nunique'] > 1).sum())}")
    differing = own[own["segment"].isin(multi[multi["nunique"] > 1].index)]
    if len(differing):
        out(markdown_table(differing.assign(Woche=differing["segment"].map(_segment_label),
                                            Liga=differing["division"].map(LEAGUE_NAMES))
                           [["Woche", "Liga", "offset", "votes_best", "votes_second"]]))

    total, established, equal = method_check(frame, offsets)
    out(f"\nPrüfung der Methode an 2019/20+: {total} Spiele, Versatz der Woche belegt bei {established}, "
        f"davon ergibt 'Understat minus Versatz' genau die football-data-Zeit: {equal} ({percent(equal, established)})")

    out("\n## 2019/20+: Entscheidung der Abweichungen\n")
    late = data[(data["season_id"] >= FIRST_TIMED_SEASON) & (data["kickoff_diff_minutes"] != 0)]
    late = late.assign(Art=late["kickoff_diff_minutes"].map(
        lambda d: "+60" if d == 60 else "-60" if d == -60 else "andere"))
    out(markdown_table(late.groupby(["Art", "kickoff_quelle", "kickoff_grund"]).size().reset_index(name="Spiele")))
    out("\nGruppen (Liga, Saison, Differenz) außerhalb der systematischen Regeln:\n")
    if len(groups):
        out(markdown_table(groups.sort_values(["Urteil", "Liga", "Saison"])))
    dst = data[data["kickoff_grund"] == "Understat mit dem Versatz vor der Zeitumstellung"]
    out("\nZeitumstellungsregel je Tag:\n")
    out(markdown_table(dst.groupby([dst["date"].dt.strftime("%Y-%m-%d"), "Liga"]).size()
                       .reset_index(name="Spiele").rename(columns={"date": "Tag"})))
    week = data[data["kickoff_grund"].str.startswith("Understat um", na=False)]
    out("\nWochenversatzregel je Monat:\n")
    out(markdown_table(week.groupby([week["date"].dt.strftime("%Y-%m"), "Liga"]).size()
                       .reset_index(name="Spiele").rename(columns={"date": "Monat"})))
    run = data[data["kickoff_grund"].str.startswith("Folge von", na=False)]
    out("\nFolgenregel je Monat:\n")
    out(markdown_table(run.groupby([run["date"].dt.strftime("%Y-%m"), "Liga", "kickoff_diff_minutes"]).size()
                       .reset_index(name="Spiele").rename(columns={"date": "Monat", "kickoff_diff_minutes": "Minuten"})))


def build_weather(v1, frame, result, args, v1_sha):
    out = print
    windows = needed_windows(v1, result["kickoff_utc"])
    total_weight = sum(request_weight(start, end) for _, start, end in windows)
    ordered = dict(sorted(windows.items(), key=lambda item: item[0][1], reverse=True))  # newest first
    out("\n## Wetter: Abruf\n")
    out(f"Benötigte Fenster (Stadion × Saisonabschnitt): {len(windows)}; gewichtete Aufrufe gesamt: {total_weight:.1f}")
    fetched = weight = 0
    failures, stop = [], None
    if not args.offline:
        fetched, weight, failures, stop = download(ordered, args.budget)
    cached = [key for key in windows if cache_path(*key).exists()]
    cached_weight = sum(request_weight(start, end) for _, start, end in cached)
    log = read_log()
    out(f"In diesem Lauf abgerufen: {fetched} Fenster ({weight:.1f} gewichtete Aufrufe); "
        f"im Cache: {len(cached)} von {len(windows)} ({cached_weight:.1f} von {total_weight:.1f} gewichtet)")
    out(f"Protokoll: {sum(e['status'] == 200 for e in log)} erfolgreiche Anfragen, "
        f"{sum(e['status'] != 200 for e in log)} fehlgeschlagene; erste {log[0]['zeit_utc'] if log else '–'}, "
        f"letzte {log[-1]['zeit_utc'] if log else '–'}")
    if stop:
        out(f"Abruf angehalten: {stop}")
    for failure in failures:
        out(f"  Fehler: {failure}")
    lookup, nulls = load_lookup(windows)
    out("Null-Werte in den geladenen Stundenreihen: " + ", ".join(f"{k} {v}" for k, v in nulls.items()))
    weather = compute_weather(v1, result, lookup)
    write_exclusions(frame, result)
    report_definitions(v1, frame, result, lookup)
    complete = len(cached) == len(windows)
    if not complete:
        out(f"\nNoch nicht vollständig: {len(windows) - len(cached)} Fenster fehlen. "
            f"{V2.relative_to(ROOT)} wird erst geschrieben, wenn alle Fenster im Cache sind; "
            "erneuter Aufruf setzt den Abruf fort.")
        report_comparison(assemble(v1, result, weather), partial=True)
        return 3
    v2 = assemble(v1, result, weather)
    report_comparison(v2)
    v2.to_parquet(V2, index=False)
    out(f"\nGeschrieben: {V2.relative_to(ROOT)} ({len(v2)} Zeilen, {len(v2.columns)} Spalten), "
        f"sha256 {sha256_file(V2)}")
    out(f"v1 unverändert: sha256 {sha256_file(V1)} (vorher {v1_sha})")
    return 0


def compute_weather(v1, result, lookup):
    rows = []
    for (hlat, hlon, alat, alon), kickoff in zip(
            v1[["home_lat", "home_lon", "away_lat", "away_lon"]].itertuples(index=False, name=None),
            result["kickoff_utc"]):
        kick = None if pd.isna(kickoff) else kickoff.to_pydatetime()
        rows.append(match_weather(lookup, kick, location_key(hlat, hlon), location_key(alat, alon)))
    return pd.DataFrame(rows, columns=["w_temp_v2", "w_wind_v2", "w_precip_2h_v2", "w_temp_diff_away_v2"],
                        index=v1.index)


def assemble(v1, result, weather):
    extra = result.drop(columns="game_id").join(weather)
    v2 = pd.concat([v1, extra.set_index(v1.index)], axis=1)
    assert len(v2) == len(v1) == 21589, "Zeilenzahl"
    assert v2["game_id"].is_unique, "game_id nicht eindeutig"
    assert (v2["game_id"].values == result["game_id"].values).all(), "Reihenfolge"
    for column in v1.columns:
        assert v2[column].dtype == v1[column].dtype and v2[column].equals(v1[column]), f"v1-Spalte {column} verändert"
    invalid = ~v2["wetter_gueltig"]
    assert v2.loc[invalid, ["w_temp_v2", "w_wind_v2", "w_precip_2h_v2", "w_temp_diff_away_v2"]].isna().all().all()
    return v2


def write_exclusions(frame, result):
    data = frame.join(result.drop(columns="game_id"))
    excluded = data[~data["wetter_gueltig"]]
    table = pd.DataFrame({
        "game_id": excluded["game_id"],
        "liga": excluded["division"].map(LEAGUE_NAMES),
        "saison": excluded["season_id"].map(_season),
        "heim": excluded["home_team"],
        "gast": excluded["away_team"],
        "datum_v1": excluded["date"].dt.strftime("%Y-%m-%d %H:%M"),
        "datum_football_data": pd.to_datetime(excluded["fd_date"]).dt.strftime("%Y-%m-%d"),
        "uhrzeit_football_data_uk": excluded["fd_time_uk"].fillna(""),
        "kickoff_quelle": excluded["kickoff_quelle"],
        "grund": excluded["kickoff_grund"],
    }).sort_values(["liga", "saison", "datum_v1", "game_id"])
    table.to_csv(EXCLUSIONS_CSV, index=False, encoding="utf-8", lineterminator="\n")
    print(f"\nAusschlussliste: {EXCLUSIONS_CSV.relative_to(ROOT)} ({len(table)} Spiele)")
    print(markdown_table(table.groupby(["kickoff_quelle", "grund"]).size().reset_index(name="Spiele")))
    collapsed = table["grund"].str.replace(r"weichen um -?\d+ Minuten ab", "weichen in der Uhrzeit ab", regex=True)
    print("\nAusschlussgründe zusammengefasst:\n")
    print(markdown_table(table.assign(grund=collapsed).groupby(["kickoff_quelle", "grund"]).size()
                         .reset_index(name="Spiele")))
    print("\nAusgeschlossen je Liga und Saison:\n")
    print(markdown_table(pd.crosstab(table["saison"], table["liga"]).reset_index()))


def candidate_values(lookup, location, kickoff, hours, column):
    """Sum of a column over hour offsets relative to the hour containing the kickoff (None if missing)."""
    start = kickoff.replace(minute=0, second=0, microsecond=0)
    total = 0.0
    for offset in hours:
        values = lookup.get((location, (start + timedelta(hours=offset)).strftime("%Y-%m-%dT%H:%M")))
        if values is None or values[column] is None:
            return None
        total += values[column]
    return total


def report_definitions(v1, frame, result, lookup):
    """Which definition reproduces v1? Only on matches with confirmed kickoff (v1 used that time)."""
    out = print
    data = v1.join(result.drop(columns="game_id"))
    confirmed = data[data["kickoff_quelle"] == CLASS_CONFIRMED]
    out("\n## Wetter: Welche Definition reproduziert v1? (nur bestaetigt, v1-Uhrzeit = UTC)\n")
    candidates = [
        ("w_temp", 0, [0], "Stunde mit dem Anstoß"), ("w_temp", 0, [1], "Folgestunde"),
        ("w_temp", 0, [-1], "Vorstunde"),
        ("w_wind", 1, [0], "Stunde mit dem Anstoß"), ("w_wind", 1, [1], "Folgestunde"),
        ("w_precip_2h", 2, [0, 1], "Anstoßstunde + Folgestunde"), ("w_precip_2h", 2, [1, 2], "Folgestunde + übernächste"),
        ("w_precip_2h", 2, [0], "nur Anstoßstunde"), ("w_precip_2h", 2, [-1, 0], "Vorstunde + Anstoßstunde"),
    ]
    rows = []
    for column, index, hours, label in candidates:
        tolerance = 0.005 if column == "w_precip_2h" else 0.05
        compared = equal = 0
        for row in confirmed.itertuples():
            value = candidate_values(lookup, location_key(row.home_lat, row.home_lon),
                                     row.kickoff_utc.to_pydatetime(), hours, index)
            if value is None or pd.isna(getattr(row, column)):
                continue
            compared += 1
            equal += abs(value - getattr(row, column)) < tolerance
        rows.append({"v1-Spalte": column, "Kandidat": label, "verglichen": compared, "gleich": equal,
                     "Anteil": percent(equal, compared)})
    for sign, label in ((1, "Heim minus Gast, gleiche UTC-Stunde"), (-1, "Gast minus Heim, gleiche UTC-Stunde")):
        compared = equal = 0
        for row in confirmed.itertuples():
            kick = row.kickoff_utc.to_pydatetime()
            home = candidate_values(lookup, location_key(row.home_lat, row.home_lon), kick, [0], 0)
            away = candidate_values(lookup, location_key(row.away_lat, row.away_lon), kick, [0], 0)
            if home is None or away is None or pd.isna(row.w_temp_diff_away):
                continue
            compared += 1
            equal += abs(sign * (home - away) - row.w_temp_diff_away) < 0.05
        rows.append({"v1-Spalte": "w_temp_diff_away", "Kandidat": label, "verglichen": compared, "gleich": equal,
                     "Anteil": percent(equal, compared)})
    out(markdown_table(pd.DataFrame(rows)))


def report_comparison(v2, partial=False):
    out = print
    out("\n## v1 gegen v2" + (" (TEILSTAND: nur Spiele, deren Wetter schon geladen ist)" if partial else "") + "\n")
    pairs = [("w_temp", "w_temp_v2", 0.05), ("w_wind", "w_wind_v2", 0.05), ("w_precip_2h", "w_precip_2h_v2", 0.005),
             ("w_temp_diff_away", "w_temp_diff_away_v2", 0.05)]
    rows = []
    for old, new, tolerance in pairs:
        for klass, group in [("alle mit Wetter", v2[v2["wetter_gueltig"]])] + [
                (k, g) for k, g in v2[v2["wetter_gueltig"]].groupby("kickoff_quelle")]:
            both = group[group[old].notna() & group[new].notna()]
            diff = (both[new] - both[old]).abs()
            rows.append({"Größe": old, "Klasse": klass, "Spiele": len(both),
                         "gleich": int((diff < tolerance).sum()), "Anteil gleich": percent((diff < tolerance).sum(), len(both)),
                         "Median |Diff|": round(diff.median(), 2) if len(diff) else None,
                         "90 % |Diff|": round(diff.quantile(0.9), 2) if len(diff) else None,
                         "max |Diff|": round(diff.max(), 2) if len(diff) else None})
    out(markdown_table(pd.DataFrame(rows)))
    valid = v2[v2["wetter_gueltig"]]
    label = "noch ohne v2-Wert (nicht geladen oder Null)" if partial else "Fehlende v2-Werte trotz Anstoßzeit"
    out(f"\n{label}: " + ", ".join(
        f"{c} {int(valid[c].isna().sum())}" for c in ("w_temp_v2", "w_wind_v2", "w_precip_2h_v2", "w_temp_diff_away_v2")))


def _segment_start(segment):
    year, week, _ = segment
    return date.fromisocalendar(year, week, 1)


def _segment_label(segment):
    year, week, dst = segment
    return f"{year}-W{week:02d} {'Sommerzeit' if dst else 'Winterzeit'}"


def main(argv=None):
    parser = argparse.ArgumentParser(description="Datenstand v2 erzeugen")
    parser.add_argument("--offline", action="store_true", help="kein Netzabruf, nur Cache")
    parser.add_argument("--nur-anstoss", action="store_true", help="nur Anstoßzeiten auswerten")
    parser.add_argument("--budget", type=float, default=LIMIT_DAY,
                        help="höchstens so viele gewichtete Open-Meteo-Aufrufe in diesem Lauf")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    v1_sha = sha256_file(V1)
    v1, frame = load_inputs()
    result, evidence, groups, offsets = classify(frame)
    print(f"# Datenstand v2\n\nv1: {V1.relative_to(ROOT)} sha256 {v1_sha}\n")
    report_kickoff(frame, result, evidence, groups, offsets)
    if args.nur_anstoss:
        return 0
    return build_weather(v1, frame, result, args, v1_sha)


if __name__ == "__main__":
    sys.exit(main())
