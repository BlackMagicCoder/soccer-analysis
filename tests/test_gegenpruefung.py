from datetime import date, datetime

import pytest

from scripts.gegenpruefung_football_data import (
    DATE_EQUAL,
    DATE_OFFSET,
    DATE_TIMEZONE,
    DATE_UNEXPLAINED,
    classify_date,
    decode_bytes,
    parse_fd_date,
    season_code,
    suspected_offset_hours,
    uk_local_to_utc,
)


def test_parse_fd_date_both_formats():
    assert parse_fd_date("16/08/14") == date(2014, 8, 16)
    assert parse_fd_date("08/08/2015") == date(2015, 8, 8)
    assert parse_fd_date(" 1/2/2020 ") == date(2020, 2, 1)
    with pytest.raises(ValueError):
        parse_fd_date("2020-02-01")


def test_uk_local_to_utc_across_dst_change():
    # British summer time ends 27.10.2019 at 02:00 local.
    assert uk_local_to_utc(date(2019, 10, 26), "15:00") == datetime(2019, 10, 26, 14, 0)
    assert uk_local_to_utc(date(2019, 10, 27), "15:00") == datetime(2019, 10, 27, 15, 0)
    # British summer time starts 29.03.2020 at 01:00 local.
    assert uk_local_to_utc(date(2020, 3, 28), "12:30") == datetime(2020, 3, 28, 12, 30)
    assert uk_local_to_utc(date(2020, 3, 29), "12:30") == datetime(2020, 3, 29, 11, 30)


def test_suspected_offset_periods():
    assert suspected_offset_hours(datetime(2014, 8, 16, 15)) == 1  # 2014/15 summer: British time
    assert suspected_offset_hours(datetime(2014, 12, 6, 15)) == 0  # 2014/15 winter
    assert suspected_offset_hours(datetime(2015, 9, 12, 18)) == 4
    assert suspected_offset_hours(datetime(2016, 12, 31, 18)) == 4
    assert suspected_offset_hours(datetime(2017, 1, 21, 17)) == 3
    assert suspected_offset_hours(datetime(2017, 2, 4, 14)) == 0
    assert suspected_offset_hours(datetime(2017, 9, 9, 14)) == 1
    assert suspected_offset_hours(datetime(2018, 3, 31, 14)) == 1
    assert suspected_offset_hours(datetime(2018, 4, 7, 13)) == 0


def test_classify_date():
    # Same calendar date.
    assert classify_date(datetime(2019, 9, 1, 13, 30), date(2019, 9, 1)) == DATE_EQUAL
    # 20:45 UTC kickoff shifted by +4 h rolls over midnight (2015/16).
    assert classify_date(datetime(2015, 11, 8, 0, 45), date(2015, 11, 7)) == DATE_OFFSET
    # Rollover larger than the suspected offset stays unexplained.
    assert classify_date(datetime(2017, 11, 5, 3, 45), date(2017, 11, 4)) == DATE_UNEXPLAINED
    # No offset after March 2018: a one-day difference is unexplained (e.g. moved match).
    assert classify_date(datetime(2022, 2, 2, 21, 0), date(2022, 2, 1)) == DATE_UNEXPLAINED
    # 23:30 UTC is 00:30 British summer time on the next day: same moment, different date label.
    assert classify_date(
        datetime(2020, 6, 30, 23, 30), date(2020, 7, 1), datetime(2020, 6, 30, 23, 30)
    ) == DATE_TIMEZONE


def test_decode_bytes_falls_back_to_cp1252():
    assert decode_bytes("Köln".encode("utf-8")) == ("Köln", "utf-8")
    assert decode_bytes("﻿Div".encode("utf-8")) == ("Div", "utf-8")
    assert decode_bytes("Köln".encode("cp1252")) == ("Köln", "cp1252")


def test_season_code():
    assert season_code(2014) == "1415"
    assert season_code(2025) == "2526"
