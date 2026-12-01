"""Build conference penalty summaries from the same ESPN feed as Big Ten football."""
import csv
from collections import defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo
import pyarrow.parquet as pq
from football_penalties import PENALTY_COLUMNS, summarize

CONFERENCES = {
    "ACC": {103:"Boston College",25:"California",228:"Clemson",150:"Duke",52:"Florida State",59:"Georgia Tech",
            97:"Louisville",2390:"Miami",153:"North Carolina",152:"NC State",221:"Pittsburgh",2567:"SMU",
            24:"Stanford",183:"Syracuse",258:"Virginia",259:"Virginia Tech",154:"Wake Forest"},
    "SEC": {333:"Alabama",8:"Arkansas",2:"Auburn",57:"Florida",61:"Georgia",96:"Kentucky",99:"LSU",
            145:"Ole Miss",344:"Mississippi State",142:"Missouri",201:"Oklahoma",2579:"South Carolina",
            2633:"Tennessee",251:"Texas",245:"Texas A&M",238:"Vanderbilt"},
    "Big12": {12:"Arizona",9:"Arizona State",252:"BYU",239:"Baylor",2116:"UCF",2132:"Cincinnati",
               38:"Colorado",248:"Houston",66:"Iowa State",2305:"Kansas",2306:"Kansas State",197:"Oklahoma State",
               2628:"TCU",2641:"Texas Tech",254:"Utah",277:"West Virginia"},
}
JOINS = {25:2024,24:2024,2567:2024,201:2024,251:2024,12:2024,9:2024,38:2024,254:2024,
         252:2023,2116:2023,2132:2023,248:2023}


def penalty_coverage_dates(schedule, results):
    eastern = ZoneInfo("America/New_York")

    def game_date(game):
        return datetime.fromisoformat(schedule[game[1]]["game_date"]).astimezone(eastern).date().isoformat()

    return {
        conference: {
            "box": max(map(game_date, payload["games"]), default=None),
            "playByPlay": max((game_date(game) for game in payload["games"] if game[7]), default=None),
        }
        for conference, payload in results.items()
    }


def power_season(source, year, big_ten, boxes):
    with (source / f"schedule-{year}.csv").open() as f:
        schedule = {r["game_id"]: r for r in csv.DictReader(f) if r["status"] == "STATUS_FINAL"}
    summaries = {r[1]: (r[4], r[5], r[8]) for r in big_ten}
    covered = set().union(*CONFERENCES.values())
    wanted = [int(g) for g, s in schedule.items() if g not in summaries
              and covered.intersection((int(s["home_id"]), int(s["away_id"])))]
    columns = list(dict.fromkeys(PENALTY_COLUMNS + """game_id id game_play_number homeTeamId awayTeamId homeTeamName awayTeamName clock.displayValue
      penalty_offset penalty_all_declined penalty_enforcement text type.text down drive.id period pos_team_id
      scrimmage_play penalty_no_play""".split()))
    table = pq.read_table(source / f"{year}.parquet", columns=columns, filters=[("game_id", "in", wanted)])
    grouped = defaultdict(dict)
    for batch in table.to_batches(max_chunksize=10000):
        for row in batch.to_pylist():
            grouped[str(row["game_id"])][row["id"]] = row
    for gid, records in grouped.items():
        plays = list(records.values())
        head = plays[0]
        matchup = [[head[side + "TeamId"], head.get(side + "TeamName")] for side in ("away", "home")]
        summaries[gid] = (*summarize(plays, individual=True), matchup)

    results = {}
    for conference, members in CONFERENCES.items():
        historical = {t for t in members if year >= JOINS.get(t, 2014)}
        if conference == "Big12":
            if year < 2024:
                historical.update((201, 251))
        if conference == "ACC" and year == 2020:
            historical.add(87)  # Notre Dame played an ACC schedule in 2020.
        games, missing_box, missing_plays = [], [], []
        for gid, row in schedule.items():
            sides = [int(row["home_id"]), int(row["away_id"])]
            cohort = [t for t in sides if t in members]
            if not cohort:
                continue
            if set(boxes.get(gid, {})) != set(sides):
                missing_box.append(gid)
                continue
            available = gid in summaries
            if not available:
                missing_plays.append(gid)
            flags, skipped, matchup = summaries.get(gid, ([], 0, []))
            league = set(sides) <= historical and row["conference_competition"] == "true" and row["season_type"] == "2"
            games.append([year, gid, cohort, league, flags, skipped, [[t, *boxes[gid][t]] for t in sides], available, matchup])
        results[conference] = dict(
            teams=[[str(t), name] for t, name in sorted(members.items(), key=lambda pair: pair[1])],
            games=games, missingBox=missing_box, missingPlays=missing_plays)
    return results, penalty_coverage_dates(schedule, results)
