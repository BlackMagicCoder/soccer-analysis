import math
from datetime import date, datetime

from scripts.datenstand_v2 import (
    CLASS_CONFIRMED,
    CLASS_CONFLICT,
    CLASS_CORRECTED,
    CLASS_FD,
    CLASS_MISSING,
    CLASS_UNCERTAIN,
    anchor_utc,
    classify_early,
    classify_late,
    decide_offset,
    dst_changes,
    dst_lag_sign,
    fill_from_neighbours,
    implied_offset_hours,
    kickoff_hours,
    match_weather,
    plan_windows,
    precipitation_2h,
    request_weight,
    resolve_conflicts,
    systematic_runs,
)


def test_anchor_and_implied_offset():
    # Bundesliga Saturday 15:30 Berlin = 13:30 UTC in summer, 14:30 UTC in winter.
    assert anchor_utc(datetime(2015, 9, 12), 15, 30, "Europe/Berlin") == datetime(2015, 9, 12, 13, 30)
    assert anchor_utc(datetime(2015, 12, 5), 15, 30, "Europe/Berlin") == datetime(2015, 12, 5, 14, 30)
    assert implied_offset_hours(datetime(2015, 9, 12, 17, 30), datetime(2015, 9, 12, 13, 30)) == 4
    assert implied_offset_hours(datetime(2015, 9, 12, 16, 0), datetime(2015, 9, 12, 13, 30)) is None


def test_decide_offset_needs_votes_and_margin():
    assert decide_offset([4, 4, 4, 4, 7]) == 4
    assert decide_offset([4, 4]) is None  # too few votes
    assert decide_offset([4, 4, 4, 1, 1]) is None  # runner-up too close
    assert decide_offset([]) is None


def test_resolve_conflicts_keeps_strict_majority_only():
    assert resolve_conflicts({"D1": 1, "E0": 1, "F1": 2}) == ({"D1": 1, "E0": 1}, {"F1"})
    assert resolve_conflicts({"E0": 4, "F1": 5}) == ({}, {"E0", "F1"})
    assert resolve_conflicts({"D1": 0}) == ({"D1": 0}, set())


def test_fill_from_neighbours_does_not_cross_clock_change():
    segs = [(2016, 1, False), (2016, 2, False), (2016, 3, False), (2016, 13, True), (2016, 14, True)]
    own = {(2016, 1, False): 4, (2016, 3, False): 4, (2016, 14, True): 4}
    filled = fill_from_neighbours(segs, own)
    assert filled == {(2016, 2, False): 4}  # week 13 lies after the clock change: not filled


def test_classify_early_placeholder_offset_and_conflicts():
    # 0:00 on the football-data day is a placeholder, never corrected.
    assert classify_early(datetime(2017, 10, 1, 0, 0), date(2017, 10, 1), 1, "Europe/Madrid")[0] == CLASS_MISSING
    # 00:45 next day with +4 h offset -> 20:45 UTC on the football-data day.
    klass, kickoff, _ = classify_early(datetime(2015, 11, 8, 0, 45), date(2015, 11, 7), 4, "Europe/Madrid")
    assert klass == CLASS_CORRECTED and kickoff == datetime(2015, 11, 7, 20, 45)
    # A real 00:00 rollover (date +1) is corrected, not treated as placeholder.
    klass, kickoff, _ = classify_early(datetime(2015, 11, 8, 0, 0), date(2015, 11, 7), 4, "Europe/Madrid")
    assert klass == CLASS_CORRECTED and kickoff == datetime(2015, 11, 7, 20, 0)
    assert classify_early(datetime(2016, 1, 9, 18, 0), date(2016, 1, 9), None, "Europe/Rome")[0] == CLASS_UNCERTAIN
    # Corrected date disagrees with football-data -> conflict, no time.
    result = classify_early(datetime(2017, 11, 5, 3, 45), date(2017, 11, 4), 0, "Europe/Madrid")
    assert result[0] == CLASS_CONFLICT and result[1] is None


def test_classify_late_rules():
    fd = datetime(2019, 8, 17, 14, 0)
    assert classify_late(fd, date(2019, 8, 17), fd, 1, 0, False, None)[:2] == (CLASS_CONFIRMED, fd)
    late = datetime(2019, 8, 17, 15, 0)
    assert classify_late(late, date(2019, 8, 17), fd, 1, 0, False, None)[:2] == (CLASS_FD, fd)
    assert classify_late(late, date(2019, 8, 17), fd, 0, 1, False, None)[0] == CLASS_FD
    assert classify_late(late, date(2019, 8, 17), fd, 0, 0, True, None)[0] == CLASS_FD
    assert classify_late(late, date(2019, 8, 17), fd, 0, 0, False, None)[:2] == (CLASS_CONFLICT, None)
    # Different calendar date: never pick a date.
    assert classify_late(late, date(2019, 8, 16), fd, 0, 0, False, None)[0] == CLASS_CONFLICT


def test_dst_lag_window():
    changes = dst_changes([2025])
    assert dst_lag_sign(datetime(2025, 3, 30, 12), changes) == 1
    assert dst_lag_sign(datetime(2025, 10, 29, 19), changes) == -1
    assert dst_lag_sign(datetime(2025, 11, 15, 19), changes) == 0


def test_systematic_runs():
    diffs = [0, 60, 60, 60, 60, 60, 0, 60, -60, -60]
    assert systematic_runs(diffs, 5) == {1, 2, 3, 4, 5}
    assert systematic_runs([30] * 6, 5) == set()


def test_hour_assignment_and_precipitation_window():
    assert kickoff_hours(datetime(2020, 1, 4, 14, 45)) == (datetime(2020, 1, 4, 14), datetime(2020, 1, 4, 15))
    assert kickoff_hours(datetime(2020, 1, 4, 23, 30))[1] == datetime(2020, 1, 5, 0)
    assert precipitation_2h(0.2, 0.3) == 0.5
    assert math.isnan(precipitation_2h(0.2, None))


def test_match_weather_uses_kickoff_hour_and_missing_kickoff_gives_nan():
    lookup = {
        ("H", "2020-01-04T14:00"): (5.0, 12.0, 0.4),
        ("H", "2020-01-04T15:00"): (6.0, 14.0, 0.1),
        ("A", "2020-01-04T14:00"): (2.5, 9.0, 0.0),
    }
    assert match_weather(lookup, datetime(2020, 1, 4, 14, 30), "H", "A") == (5.0, 12.0, 0.5, 2.5)
    assert all(math.isnan(v) for v in match_weather(lookup, None, "H", "A"))
    # Null from Open-Meteo stays NaN.
    lookup[("H", "2020-01-04T15:00")] = (6.0, 14.0, None)
    assert math.isnan(match_weather(lookup, datetime(2020, 1, 4, 14, 30), "H", "A")[2])


def test_request_planning():
    assert request_weight(date(2020, 1, 1), date(2020, 1, 2)) == 1.0
    assert request_weight(date(2020, 1, 1), date(2020, 1, 28)) == 2.0
    windows = plan_windows([date(2020, 3, 8), date(2020, 3, 1), date(2020, 6, 20)])
    assert windows == [(date(2020, 3, 1), date(2020, 3, 8)), (date(2020, 6, 20), date(2020, 6, 20))]
