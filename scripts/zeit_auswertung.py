"""Time-based questions Z1, Z2, Z4 and Z7: numbers for the page "Auswertung Zeit".

Reads data/seed/Match_statistics_v2.parquet and the cached football-data.co.uk files (shots, fouls, cards; the
goals serve as a second source). Writes only aggregates to web/src/content/zeit-auswertung.json.

Run: .venv\\Scripts\\python.exe scripts\\zeit_auswertung.py
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
PARQUET = ROOT / "data" / "seed" / "Match_statistics_v2.parquet"
CSV_DIR = ROOT / "data" / "extern" / "football-data"
NAME_TABLE = ROOT / "docs" / "teamnamen-football-data.csv"
TARGET = ROOT / "web" / "src" / "content" / "zeit-auswertung.json"

LEAGUES = {1: "Premier League", 2: "Serie A", 3: "Bundesliga", 4: "La Liga", 5: "Ligue 1"}
DIVISIONS = {"E0": "Premier League", "SP1": "La Liga", "I1": "Serie A", "D1": "Bundesliga", "F1": "Ligue 1"}
# Same window as the notebook: matches from 15.03.2020 to 30.06.2021 count as played without fans.
GHOST_START, GHOST_END = pd.Timestamp("2020-03-15"), pd.Timestamp("2021-07-01")
FD_COLUMNS = ["FTHG", "FTAG", "HS", "AS", "HF", "AF", "HY", "AY"]


def load():
    d = pd.read_parquet(PARQUET)
    d = d.astype({c: float for c in d.columns if str(d[c].dtype) == "Float64" or c.endswith(("_goals", "_points"))})
    d["season"] = d.season_id.astype(int)
    d["lid"] = d.league_id.astype(int)
    d["league"] = d.lid.map(LEAGUES)
    names = pd.read_csv(NAME_TABLE)
    # Understat -> football-data, not the reverse: Parma has two Understat names.
    fd_name = {(r.liga, r.understat_name): r.football_data_name for r in names.itertuples()}
    d["fh"] = [fd_name[k] for k in zip(d.league, d.home_team)]
    d["fa"] = [fd_name[k] for k in zip(d.league, d.away_team)]
    parts = []
    for path in sorted(CSV_DIR.glob("*/*.csv")):
        x = pd.read_csv(path, encoding="latin1", on_bad_lines="skip").dropna(subset=["HomeTeam"])
        parts.append(x[["HomeTeam", "AwayTeam", *FD_COLUMNS]].assign(
            league=DIVISIONS[path.stem], season=2000 + int(path.parent.name[:2])))
    fd = pd.concat(parts).rename(columns={"HomeTeam": "fh", "AwayTeam": "fa"})
    m = d.merge(fd, on=["league", "season", "fh", "fa"], how="left", validate="1:1", indicator=True)
    assert len(m) == len(d) and (m._merge == "both").all(), "Nicht alle Spiele zugeordnet"

    m["phase"] = np.select([m.date < GHOST_START, m.date < GHOST_END], ["vor", "ohne"], "nach")
    m["home_win"] = (m.home_goals > m.away_goals) * 100.0
    m["away_win"] = (m.home_goals < m.away_goals) * 100.0
    m["points_diff"] = m.home_points - m.away_points
    m["xg_diff"] = m.home_xg - m.away_xg
    m["goals"] = m.home_goals + m.away_goals
    m["xg"] = m.home_xg + m.away_xg
    m["shots"] = m.HS + m.AS
    m["fouls"] = m.HF + m.AF
    m["yellow_diff"] = m.AY - m.HY
    m["shot_diff"] = m.HS - m.AS
    m["foul_diff"] = m.AF - m.HF
    # Team strength: mean xG difference of the season (control variable, as in the notebook)
    long = pd.concat([
        m[["season", "home_team", "xg_diff"]].set_axis(["s", "t", "x"], axis=1),
        m[["season", "away_team", "xg_diff"]].set_axis(["s", "t", "x"], axis=1).assign(x=lambda q: -q.x)])
    strength = long.groupby(["s", "t"]).x.mean().to_dict()
    m["strength"] = [strength[s, h] - strength[s, a] for s, h, a in zip(m.season, m.home_team, m.away_team)]
    m["cluster"] = (m.home_team + m.season.astype(str)).astype("category").cat.codes

    # Matchday per team; a match is on the last matchday if one of its teams has no match left.
    order = m.sort_values("date")
    t = pd.concat([order[["season", c]].set_axis(["s", "t"], axis=1).assign(i=order.index, k=order.date)
                   for c in ("home_team", "away_team")]).sort_values("k", kind="stable")
    t["day"] = t.groupby(["s", "t"]).cumcount() + 1
    m["matchday"] = t.groupby("i").day.max()
    m["last_day"] = m.matchday == m.groupby(["lid", "season"]).home_team.transform("nunique") * 2 - 2
    return m


def label(season):
    return f"{season % 100:02d}/{(season + 1) % 100:02d}"


def effect(m, y, reference="ohne", extra=""):
    """Phase effects against `reference`, controlled for strength and league; errors clustered by team-season."""
    d = m.dropna(subset=[y])
    r = smf.ols(f"{y} ~ {extra}strength + C(league) + C(phase, Treatment('{reference}'))", d).fit(
        cov_type="cluster", cov_kwds={"groups": d.cluster})
    out = {}
    for name in r.params.index:
        if "[T." in name and "phase" in name:
            lo, hi = r.conf_int().loc[name]
            out[name.split("[T.")[1][:-1]] = {"b": r.params[name], "lo": lo, "hi": hi, "p": r.pvalues[name]}
    return out


def ghost_test(m, y, draws=4000):
    """Matches without fans against all others: weekly bootstrap, season as unit, and a placebo check."""
    d = m.dropna(subset=[y]).sort_values(["date", "game_id"])
    ghost = d.phase == "ohne"
    diff = d[ghost][y].mean() - d[~ghost][y].mean()
    # Resample whole weeks, because matches of one week are not independent.
    rng = np.random.default_rng(1)
    means = []
    for q in (d[ghost], d[~ghost]):
        w = q.groupby(q.date.dt.to_period("W"))[y].agg(["sum", "size"]).to_numpy(dtype=float)
        total = w[rng.integers(0, len(w), (draws, len(w)))].sum(axis=1)
        means.append(total[:, 0] / total[:, 1])
    lo, hi = np.percentile(means[0] - means[1], [2.5, 97.5])
    # Strict: 2020/21 is one value against the seasons with fans (2019/20 only up to the interruption).
    seasons = d[~ghost].groupby("season")[y].mean()
    t = (d[d.season == 2020][y].mean() - seasons.mean()) / (seasons.std(ddof=1) * (1 + 1 / len(seasons)) ** 0.5)
    # Placebo: every run of equally many consecutive matches with fans against the remaining matches with fans.
    v, k = d[~ghost][y].to_numpy(dtype=float), int(ghost.sum())
    c = np.r_[0, v.cumsum()]
    window = c[k:] - c[:-k]
    placebo = window / k - (c[-1] - window) / (len(v) - k)
    return {"with": d[~ghost][y].mean(), "without": d[ghost][y].mean(), "b": diff, "lo": lo, "hi": hi,
            "p": 2 * stats.t.sf(abs(t), len(seasons) - 1), "placeboMin": placebo.min(), "placeboMax": placebo.max()}


def trend(values):
    r = stats.linregress(range(len(values)), values)
    h = stats.t.ppf(0.975, len(values) - 2) * r.stderr
    return {"b": r.slope, "lo": r.slope - h, "hi": r.slope + h, "p": r.pvalue}


def rounded(o):
    if isinstance(o, dict):
        return {k: rounded(v) for k, v in o.items()}
    if isinstance(o, list):
        return [rounded(v) for v in o]
    return o if isinstance(o, (str, bool, int)) else float(f"{float(o):.4g}")


def main():
    m = load()
    blocks = []
    for (s, ghost), q in m.groupby(["season", m.phase == "ohne"]):
        split = s == 2019
        name = label(s) + ((" ohne Fans" if ghost else " mit Fans") if split else "")
        y = q.yellow_diff.dropna()
        blocks.append({
            "label": name, "ghost": bool(ghost), "n": len(q), "homeWin": q.home_win.mean(), "awayWin": q.away_win.mean(),
            "xgDiff": q.xg_diff.mean(), "yellowHome": q.HY.mean(), "yellowAway": q.AY.mean(),
            "yellowDiff": y.mean(), "yellowCi": 1.96 * y.std() / len(y) ** 0.5})
    phases = {p: {"n": len(q), **{k: q[c].mean() for k, c in {
        "homeWin": "home_win", "awayWin": "away_win", "pointsDiff": "points_diff", "xgDiff": "xg_diff",
        "yellowHome": "HY", "yellowAway": "AY", "yellowDiff": "yellow_diff"}.items()}} for p, q in m.groupby("phase")}
    # Stricter window: restart 2020 and January to April 2021, when stadiums were essentially empty.
    strict = ((m.season == 2019) & (m.phase == "ohne")) | m.date.between("2021-01-01", "2021-05-01")
    ms = m[(m.phase != "ohne") | strict]

    teams = pd.concat([m[["season", "lid", c]].set_axis(["s", "l", "p"], axis=1) for c in ("home_ppda", "away_ppda")])
    ppda = teams.groupby(["s", "l"]).p.median()
    leagues = [{"season": label(s), "league": int(lid), "ppda": ppda[s, lid], "xg": q.xg.mean(), "goals": q.goals.mean(),
                "shots": q.shots.mean(), "fouls": q.fouls.mean()} for (s, lid), q in m.groupby(["season", "lid"])]
    totals = [{"season": label(s), "ppda": teams[teams.s == s].p.median(), "xg": q.xg.mean(), "goals": q.goals.mean(),
               "shots": q.shots.mean(), "fouls": q.fouls.mean()} for s, q in m.groupby("season")]

    # Season course without the Covid seasons' distortions: no 2019/20 (moved to summer), no matches without fans.
    c = m[(m.phase != "ohne") & (m.season != 2019)]
    month = c.date.dt.month
    names = {8: "Aug", 9: "Sep", 10: "Okt", 11: "Nov", 12: "Dez", 1: "Jan", 2: "Feb", 3: "Mär", 4: "Apr", 5: "Mai"}
    groups = [(n if k != 5 else "Mai (Rest)", c[(month.isin([5, 6]) if k == 5 else month == k) & ~c.last_day])
              for k, n in names.items()] + [("Letzter Spieltag", c[c.last_day])]
    course = [{"label": n, "n": len(q), "goals": q.goals.mean(), "ci": 1.96 * q.goals.std() / len(q) ** 0.5,
               "xg": q.xg.mean(), "homeWin": q.home_win.mean()} for n, q in groups]
    assert sum(g["n"] for g in course) == len(c)
    per = [{"season": label(s), "last": q[q.last_day].goals.mean(), "rest": q[~q.last_day].goals.mean()}
           for s, q in m.groupby("season")]
    per_league = [{"league": int(k), "last": q[q.last_day].goals.mean(), "rest": q[~q.last_day].goals.mean(),
                   "n": int(q.last_day.sum())} for k, q in c.groupby("lid")]
    x = c.assign(last=c.last_day * 1.0, ls=c.league + c.season.astype(str))
    r = smf.ols("goals ~ last + C(ls)", x).fit(cov_type="HC1")

    by_season = c.groupby(["season", "last_day"]).goals.mean().unstack()
    gap = by_season[True] - by_season[False]
    paired = stats.ttest_1samp(gap, 0)
    interval = paired.confidence_interval()
    restart = m[(m.season == 2019) & (m.phase == "ohne")].home_win
    significance = {
        "ghost": {k: ghost_test(m, y) for k, y in
                  {"homeWin": "home_win", "xgDiff": "xg_diff", "yellowDiff": "yellow_diff"}.items()},
        "lastDay": {"b": gap.mean(), "lo": interval.low, "hi": interval.high, "p": paired.pvalue},
        "trends": {k: trend([t[k] for t in totals]) for k in ("ppda", "xg", "goals", "shots")},
        "restart": {"n": len(restart), "homeWin": restart.mean(), "ci": 1.96 * restart.std() / len(restart) ** 0.5},
        "leagues": [{"league": int(k), **{name: stats.ttest_ind(
            q[q.phase == "ohne"][y].dropna(), q[q.phase != "ohne"][y].dropna(), equal_var=False).pvalue
            for name, y in (("homeWin", "home_win"), ("yellowDiff", "yellow_diff"))}} for k, q in m.groupby("lid")]}

    result = rounded({
        "n": len(m), "blocks": blocks, "phases": phases,
        "effects": {"homeWin": effect(m, "home_win"), "yellowDiff": effect(m, "yellow_diff"),
                    "xgDiff": effect(m, "xg_diff"), "homeWinAfterVsBefore": effect(m, "home_win", "vor")["nach"],
                    "homeWinStrict": effect(ms, "home_win"), "yellowDiffStrict": effect(ms, "yellow_diff"),
                    "yellowDiffControlled": effect(m, "yellow_diff", extra="shot_diff + xg_diff + foul_diff + ")},
        "strict": {"n": int(strict.sum()), "homeWin": m[strict].home_win.mean(), "yellowDiff": m[strict].yellow_diff.mean()},
        "leagues": leagues, "totals": totals, "course": course, "significance": significance,
        "lastDay": {"n": int(c.last_day.sum()), "goals": c[c.last_day].goals.mean(), "rest": c[~c.last_day].goals.mean(),
                    "xg": c[c.last_day].xg.mean(), "xgRest": c[~c.last_day].xg.mean(), "b": r.params["last"],
                    "lo": r.conf_int().loc["last", 0], "hi": r.conf_int().loc["last", 1], "p": r.pvalues["last"],
                    "perSeason": per, "perLeague": per_league}})
    TARGET.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    fd_home = (m.FTHG > m.FTAG).groupby(m.phase).mean() * 100
    print("Heimsieg % laut football-data:", fd_home.round(2).to_dict())
    print(json.dumps({k: result[k] for k in ("phases", "effects", "strict", "significance", "course", "lastDay", "totals")}, ensure_ascii=False))
    print(json.dumps([[b["label"], b["n"], b["homeWin"], b["awayWin"], b["yellowDiff"], b["yellowCi"]] for b in blocks], ensure_ascii=False))


if __name__ == "__main__":
    main()
