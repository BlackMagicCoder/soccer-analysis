import { describe, it, expect } from "vitest";
import {
  integerColumns,
  flagColumns,
  numericColumns,
  type MatchesResponse,
} from "../api/types";
import { decodeMatches, selectRows, summarize } from "./dataset";
const columns = {
  date: [
    "2014-08-01T15:00",
    "2015-08-01T15:00",
    "2016-08-01T15:00",
    "2016-09-01T15:00",
  ],
} as MatchesResponse["columns"];
for (const k of [...integerColumns, ...flagColumns, ...numericColumns])
  columns[k] = [0, 0, 0, 0];
Object.assign(columns, {
  league: [1, 3, 1, 3],
  season: [2014, 2015, 2016, 2016],
  ghost: [0, 1, 1, 0],
  home_goals: [2, 1, 0, 3],
  away_goals: [0, 1, 1, 2],
  w_temp: [null, 10, 20, 30],
  kickoff_utc: ["2014-08-01T14:00", null, "2016-08-01T13:00", "2016-09-01T13:00"],
  kickoff_class: ["versatz-korrigiert", "fehlend", "bestaetigt", "football-data"],
});
const response: MatchesResponse = {
  data_version: 1,
  datenstand: "v2",
  n: 4,
  teams: ["A", "B"],
  columns,
};
const f = {
  leagues: [1, 3],
  seasonFrom: 2014,
  seasonTo: 2016,
  ghost: "include" as const,
  weather: "all" as const,
};
describe("dataset", () => {
  it("decodes kickoff in UTC and its class without inventing missing times", () => {
    const d = decodeMatches(response);
    expect(d.datenstand).toBe("v2");
    expect(d.columns.kickoff[0]).toBe(Date.UTC(2014, 7, 1, 14));
    expect(d.columns.kickoff[1]).toBeNaN();
    expect([...d.columns.kclass]).toEqual([3, 6, 1, 2]);
  });
  it("selects the weather basis: all or only kickoffs established per match", () => {
    const d = decodeMatches(response);
    expect([...selectRows(d, f)]).toEqual([0, 1, 2, 3]);
    expect([...selectRows(d, { ...f, weather: "verified" })]).toEqual([2, 3]);
  });
  it("treats a v1 response as unclassified, not as missing kickoff", () => {
    const { kickoff_utc: _a, kickoff_class: _b, ...v1 } = columns;
    const d = decodeMatches({ ...response, datenstand: "v1", columns: v1 as MatchesResponse["columns"] });
    expect(d.datenstand).toBe("v1");
    expect([...d.columns.kclass]).toEqual([0, 0, 0, 0]);
    expect([...selectRows(d, { ...f, weather: "verified" })]).toEqual([]);
  });
  it("decodes types, nulls and dates", () => {
    const d = decodeMatches(response);
    expect(d.columns.w_temp).toBeInstanceOf(Float64Array);
    expect(d.columns.league).toBeInstanceOf(Int32Array);
    expect(d.columns.ghost).toBeInstanceOf(Uint8Array);
    expect(d.columns.w_temp[0]).toBeNaN();
    expect(d.columns.date[0]).toBe(Date.UTC(2014, 7, 1, 15));
  });
  it("selects leagues and seasons", () => {
    const d = decodeMatches(response);
    expect([...selectRows(d, { ...f, leagues: [1] })]).toEqual([0, 2]);
    expect([
      ...selectRows(d, { ...f, seasonFrom: 2015, seasonTo: 2015 }),
    ]).toEqual([1]);
  });
  it("selects each ghost mode", () => {
    const d = decodeMatches(response);
    expect([...selectRows(d, f)]).toEqual([0, 1, 2, 3]);
    expect([...selectRows(d, { ...f, ghost: "exclude" })]).toEqual([0, 3]);
    expect([...selectRows(d, { ...f, ghost: "only" })]).toEqual([1, 2]);
  });
  it("preserves unknown flags and excludes them from explicit true/false selections", () => {
    const d = decodeMatches({ ...response, columns: { ...columns, ghost: [null, 1, 1, 0], is_derby: [null, 0, 1, 0] } });
    expect(d.columns.is_derby[0]).toBe(255);
    expect([...selectRows(d, { ...f, ghost: "exclude" })]).toEqual([3]);
    expect([...selectRows(d, f)]).toEqual([0, 1, 2, 3]);
  });
  it("includes the cutoff day and excludes later matches", () => {
    const d = decodeMatches({ ...response, columns: { ...columns, date: ["2026-05-31T23:59", "2026-06-01T00:00", "2026-11-01T15:00", "2026-05-30T15:00"] } });
    expect([...selectRows(d, f)]).toEqual([0, 3]);
  });
  it("memoises by dataset, version and stable filter", () => {
    const d = decodeMatches(response);
    const rows = selectRows(d, f);
    expect(selectRows(d, { ...f, leagues: [3, 1] })).toBe(rows);
    expect(selectRows(decodeMatches(response), f)).not.toBe(rows);
    d.dataVersion++;
    expect(selectRows(d, f)).not.toBe(rows);
  });
  it("summarizes a known fixture and empty rows", () => {
    const d = decodeMatches(response);
    expect(summarize(d, selectRows(d, f))).toEqual({
      n: 4,
      homeWinPct: 50,
      drawPct: 25,
      awayWinPct: 25,
      goalsPerMatch: 2.5,
    });
    expect(summarize(d, new Uint32Array())).toEqual({
      n: 0,
      homeWinPct: 0,
      drawPct: 0,
      awayWinPct: 0,
      goalsPerMatch: 0,
    });
  });
});
