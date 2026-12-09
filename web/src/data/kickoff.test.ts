import { describe, expect, it } from "vitest";
import { classBadge, classCode, classMatrix, classOf, exclusionSummary, kickoffTime, passesWeather, reasonGroup, tierCounts, tierOf } from "./kickoff";

describe("kickoff classes", () => {
  it("round trips codes and maps tiers", () => {
    expect(classOf(classCode("versatz-korrigiert"))).toBe("versatz-korrigiert");
    expect(classCode(null)).toBe(0);
    expect(tierOf(classCode("bestaetigt"))).toBe("belegt");
    expect(tierOf(classCode("football-data"))).toBe("belegt");
    expect(tierOf(classCode("versatz-korrigiert"))).toBe("abgeleitet");
    for (const k of ["unsicher", "widerspruechlich", "fehlend"] as const) expect(tierOf(classCode(k))).toBe("ohne");
    expect(tierOf(0)).toBe("offen");
  });
  it("filters the weather basis", () => {
    expect(passesWeather(classCode("bestaetigt"), "verified")).toBe(true);
    expect(passesWeather(classCode("versatz-korrigiert"), "verified")).toBe(false);
    expect(passesWeather(classCode("fehlend"), "verified")).toBe(false);
    expect(passesWeather(0, "verified")).toBe(false);
    expect(passesWeather(classCode("fehlend"), "all")).toBe(true);
  });
  it("labels missing kickoffs instead of inventing one", () => {
    expect(kickoffTime(NaN)).toBe("keine belegte Uhrzeit");
    expect(kickoffTime(Date.UTC(2015, 7, 10, 19))).toBe("2015-08-10 19:00 UTC");
    expect(classBadge(classCode("widerspruechlich"))).toBe("ohne Uhrzeit (widersprüchlich)");
    expect(classBadge(classCode("football-data"))).toBe("belegt (football-data-Zeit)");
  });
  it("aggregates classes per group and tiers", () => {
    const m = classMatrix([
      { season: 2015, kickoff_class: "versatz-korrigiert" as const, n: 5 },
      { season: 2014, kickoff_class: "unsicher" as const, n: 2 },
      { season: 2015, kickoff_class: "unsicher" as const, n: 1 },
    ], (r) => r.season);
    expect([...m.keys()]).toEqual([2014, 2015]);
    expect(m.get(2015)).toMatchObject({ "versatz-korrigiert": 5, unsicher: 1, bestaetigt: 0 });
    expect(tierCounts([1, 2, 3, 4, 0, 6])).toEqual({ belegt: 2, abgeleitet: 1, ohne: 2, offen: 1 });
  });
});

describe("exclusion reasons", () => {
  it("groups minute differences like the documentation", () => {
    expect(reasonGroup("Understat und football-data weichen um -120 Minuten ab")).toBe("Understat und football-data weichen in der Uhrzeit ab");
    expect(reasonGroup("Versatz der Woche nicht belegt")).toBe("Versatz der Woche nicht belegt");
    expect(exclusionSummary([
      { kickoff_class: "widerspruechlich", reason: "Understat und football-data weichen um 60 Minuten ab" },
      { kickoff_class: "fehlend", reason: "Platzhalter" },
      { kickoff_class: "widerspruechlich", reason: "Understat und football-data weichen um 15 Minuten ab" },
      { kickoff_class: "unsicher", reason: "Versatz der Woche nicht belegt" },
    ])).toEqual([
      { kickoff_class: "unsicher", reason: "Versatz der Woche nicht belegt", n: 1 },
      { kickoff_class: "widerspruechlich", reason: "Understat und football-data weichen in der Uhrzeit ab", n: 2 },
      { kickoff_class: "fehlend", reason: "Platzhalter", n: 1 },
    ]);
  });
});
