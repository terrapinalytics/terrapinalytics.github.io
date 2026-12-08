"""Build Big Ten play-by-play and conference benchmarks from ESPN parquet files (requires pyarrow)."""
import argparse
import collections
import csv
import io
import gzip
import hashlib
from itertools import groupby
import json
from pathlib import Path
import re
import shutil
import zipfile

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from football_penalties import PENALTY_COLUMNS, append_penalty_game
from power_penalties import power_season
from football_ncaa import NCAA_TAG, RATE_BOWL_BOOK, ncaa_fallback

MARYLAND = 120
YEARS = tuple(range(2004, 2027))
HISTORY_REVISION = 7
NCAA_YEARS = {2014, 2017, 2021, 2025}
TEAMS = {
    356: "Illinois", 84: "Indiana", 2294: "Iowa", 120: "Maryland", 130: "Michigan",
    127: "Michigan State", 135: "Minnesota", 158: "Nebraska", 77: "Northwestern",
    194: "Ohio State", 2483: "Oregon", 213: "Penn State", 2509: "Purdue", 164: "Rutgers",
    26: "UCLA", 30: "USC", 264: "Washington", 275: "Wisconsin",
}
JOINED_2024 = {2483, 26, 30, 264}
JOINED = {**dict.fromkeys(JOINED_2024, 2024), 120: 2014, 164: 2014, 158: 2011}
MATCHED_GAMES = 11
# Conference championships that the source assigns to a regular-season week.
TITLE_GAMES = {313370127, 323360275, 400434615, 333410127, 400609076, 400609096, 400852677, 400852682, 400926942, 400926946,
               400955149, 400955156, 401056702, 401056704, 401132973, 401132983,
               401249434, 401247349, 401331159, 401331447, 401437031, 401437035,
               401539475, 401539480, 401673464, 401777353, 401869534}
PARTIAL_GAMES = {"272862294", "272860127", "273210164", "283132711", "283272509"}
FALLBACK_YEARS = {2014, 2017, 2021, 2022, 2023, 2024}
RELEASE = "https://github.com/sportsdataverse/sportsdataverse-data/releases/download/espn_cfb_pbp"
COLUMNS = """
game_id game_play_number homeTeamId awayTeamId homeTeamName awayTeamName
homeFinalScore awayFinalScore status_type_completed seasonType week id text type.text
homeTeamAbbrev awayTeamAbbrev drive.team.abbreviation
period clock.displayValue down distance start.yardsToEndzone start.pos_score_diff
pos_team_id drive.id drive.team.displayName drive.displayResult drive.offensivePlays
drive.start.period.number drive.start.clock.displayValue drive.start.text statYardage
pass rush sack scrimmage_play kneel_down penalty_negated_play penalty_no_play
penalty_offset penalty_enforcement penalty_in_text penalty_flag isPenalty
penalty_all_declined is_pos_team_turnover int_turnover pos_fumble_lost offense_score_play
""".split() + PENALTY_COLUMNS
CLOCK_PLAYS = re.compile(r"\bkneels?\b|\btakes? a knee\b|\bspik(?:e|es|ed|ing)\b", re.I)
PASS_WORDS = re.compile(r"\bpass(?:es|ed|ing)?\b", re.I)
RUN_WORDS = re.compile(r"\b(?:runs?|rush(?:es|ed)?)\b", re.I)
# The ESPN row has only the return. UCLA's game book identifies the snap as an interception.
UCLA_INTERCEPTION = 401752879104969801
TITLE_2026 = 401869534
TITLE_2026_SUMMARY = ("https://site.api.espn.com/apis/site/v2/sports/football/college-football/summary"
                      f"?event={TITLE_2026}")
TITLE_2026_BOOK = "https://static.iuhoosiers.com/custompages/stats/fb/2026/26-FB-Game13.pdf"


def read_season(path):
    table = pq.read_table(path, columns=COLUMNS)
    members = list(TEAMS)
    big_ten = pc.or_(pc.is_in(table["homeTeamId"], value_set=pa.array(members)),
                     pc.is_in(table["awayTeamId"], value_set=pa.array(members)))
    return table.filter(pc.and_(big_ten, table["status_type_completed"])).to_pylist()


def classify(play):
    text = play["text"] or ""
    raw_type = play["type.text"]
    if play["kneel_down"] or CLOCK_PLAYS.search(text):
        return None, "Kneel or spike"
    if not play["scrimmage_play"]:
        return None, "Special teams or administrative"
    if play["penalty_negated_play"] or play["penalty_no_play"] or play["penalty_offset"]:
        return None, "Nullified or offsetting penalty"
    flagged = any(play[field] for field in ("isPenalty", "penalty_in_text", "penalty_flag", "penalty_enforcement"))
    if flagged and not (play["penalty_all_declined"] or play["penalty_enforcement"] == "declined"):
        return None, "Enforced or unresolved penalty"
    if not (play["down"] in (1, 2, 3, 4) and play["distance"]
            and 1 <= (play["start.yardsToEndzone"] or 0) <= 100 and play["period"]
            and play["distance"] > 0):
        return None, "Missing down, distance or field position"
    is_interception = play["int_turnover"] or play["id"] == UCLA_INTERCEPTION
    turnover = bool(play["is_pos_team_turnover"] or is_interception or play["pos_fumble_lost"])
    if play["sack"]:
        category, detail = "Dropback", "Sack"
    elif is_interception:
        category, detail = "Dropback", "Interception"
    elif play["pass"] or PASS_WORDS.search(text):
        category, detail = "Dropback", raw_type
    elif play["rush"] or RUN_WORDS.search(text):
        category, detail = "Rush", raw_type
    else:
        category, detail = "Other", raw_type
    only_return = raw_type == "Fumble Return Touchdown" or play["id"] == UCLA_INTERCEPTION
    yards = None if only_return else play["statYardage"]
    if yards is None and not turnover:
        return None, "Missing scrimmage yards"
    distance = min(play["distance"], play["start.yardsToEndzone"])
    needed = (distance * (5, 7, 10, 10)[play["down"] - 1] + 9) // 10
    success = not turnover and not play["sack"] and (
        bool(play["offense_score_play"]) or yards >= needed
    )
    return [play["period"], play["clock.displayValue"], play["down"], distance, category, detail,
            yards, needed, int(success), int(turnover), play["start.yardsToEndzone"],
            play["start.pos_score_diff"], text, str(play["id"])], None


CFBD_TEAM_TAGS = {"USC": 30, "SJS": 23, "STA": 24, "UCL": 26, "WIS": 275, "WST": 265,
                  "SYR": 183, "PUR": 2509, "RUT": 164, "PSU": 213, "MAR": 120,
                  "CHA": 2429, "WVU": 277, "MSH": 276, "OSU": 194, "IOW": 2294,
                  "NEB": 158, "ILL": 356}
CFBD_FLAG = re.compile(r"^PENALTY on ([A-Z]+)-([^,]+), (.+?), (-?\d+) yards?, (accepted|declined)", re.I)
TEAM_FLAG = re.compile(r"^PENALTY ([A-Z]+) (.+?)(?:\s*\(([^)]+)\))?\s+(\d+) yards?\b", re.I)
CFBD_TYPES = {"Defensive Offside": "Offside", "Offensive Offside": "Offside",
              "Ineligible Downfield Pass": "Ineligible Downfield",
              "Ineligible Man Down-Field": "Ineligible Downfield",
              "Illegal Substitution": "Substitution Infraction"}


def fallback_flag(row):
    text = row["penalty_play_text"] or ""
    declined = row["penalty_declined"]
    tag = player = detail = yards = None
    if len(re.findall(r"\bPENALTY\b", text, re.I)) == 1:
        if match := CFBD_FLAG.match(text):
            tag, player, detail, yards, action = match.groups()
            declined = action.lower() == "declined"
        elif match := TEAM_FLAG.match(text):
            tag, detail, player, yards = match.groups()
    detail = (detail or row["penalty_detail"] or "Missing").split(" / ")[0].strip()
    detail = re.sub(r"^\w{3}:\s+", "", detail).title()
    detail = CFBD_TYPES.get(detail, detail)
    team = CFBD_TEAM_TAGS.get((tag or "").upper())
    if team not in (row["home_team_id"], row["away_team_id"]):
        team = None
    return {"penalty_count": int(bool(text)), "penalty_text": text, "penalty_detail": detail,
            "fallbackPlayer": player if player and player.upper() != (tag or "").upper() else None,
            "penalty_team_id": team, "yds_penalty": yards,
            "penalty_all_declined": declined,
            "penalty_enforcement": "declined" if declined else "play_stands" if team else None}


def cfbd_fallback(path, game_id, scores, postseason):
    """Normalize a game absent from the ESPN drives feed."""
    columns = """
    game_id game_play_number home_team_id away_team_id home_team away_team pos_team pos_score_diff_start
    week period clock_minutes clock_seconds
    play_type play_text drive_id drive_result drive_start_period drive_time_minutes_start drive_time_seconds_start
    drive_start_yards_to_goal rush pass sack int down distance yards_to_goal yards_gained offense_score_play
    penalty_flag penalty_declined penalty_offset penalty_no_play turnover_vec
    penalty_play_text penalty_detail kickoff_play punt_play
    """.split()
    table = pq.read_table(path, columns=columns, filters=[("game_id", "=", game_id)])
    results = []
    for row_index, row in enumerate(table.to_pylist(), 1):
        home, away = row["home_team"], row["away_team"]
        home_id, away_id = row["home_team_id"], row["away_team_id"]
        if game_id == TITLE_2026:
            home_id, away_id = int(home_id), int(away_id)
        names = {home: home_id, away: away_id}
        yard = row["drive_start_yards_to_goal"]
        field = f"{int(yard)} yd to goal" if yard is not None else ""
        results.append({
            "game_id": row["game_id"], "game_play_number": row["game_play_number"],
            "homeTeamId": home_id, "awayTeamId": away_id, "homeTeamName": home, "awayTeamName": away,
            "homeFinalScore": scores[0], "awayFinalScore": scores[1], "seasonType": 3 if postseason else 2, "week": row["week"],
            "id": f"cfbd:{game_id}:{row_index}", "text": row["play_text"], "type.text": row["play_type"],
            "period": row["period"], "clock.displayValue": format_clock(row["clock_minutes"], row["clock_seconds"]),
            "down": int(row["down"] or 0), "distance": int(row["distance"] or 0),
            "start.yardsToEndzone": int(row["yards_to_goal"] or 0),
            "start.pos_score_diff": int(row["pos_score_diff_start"] or 0), "pos_team_id": names.get(row["pos_team"]),
            "homeTeamAbbrev": home, "awayTeamAbbrev": away, "drive.team.abbreviation": None,
            "drive.id": row["drive_id"], "drive.offensivePlays": None, "drive.displayResult": row["drive_result"],
            "drive.start.period.number": row["drive_start_period"], "drive.start.text": field,
            "drive.start.clock.displayValue": format_clock(row["drive_time_minutes_start"], row["drive_time_seconds_start"]),
            "statYardage": int(row["yards_gained"]) if row["yards_gained"] is not None else None,
            "pass": row["pass"], "rush": row["rush"], "sack": row["sack"],
            "scrimmage_play": any(row[key] for key in ("pass", "rush", "sack", "int")),
            "kneel_down": False, "penalty_negated_play": False, "penalty_no_play": row["penalty_no_play"],
            "penalty_offset": row["penalty_offset"], "penalty_enforcement": None, "penalty_in_text": False,
            "penalty_flag": row["penalty_flag"], "isPenalty": row["penalty_flag"],
            "penalty_all_declined": row["penalty_declined"], "is_pos_team_turnover": row["turnover_vec"],
            "int_turnover": row["int"], "pos_fumble_lost": False, "offense_score_play": row["offense_score_play"],
            "kickoff_play": row["kickoff_play"], "punt_play": row["punt_play"], "field_goal_result": None,
            **fallback_flag(row)
        })
    return results



# Official Indiana game book, PDF pages 8, 11, 14 and 16. Clocks without an official
# value stay blank; all individual names are withheld for this team-only fallback.
TITLE_2026_PENALTIES = {
    "40186953456": (1, "10:37", 26, "False Start", 5, "O"),
    "401869534122": (1, "05:10", 84, "Delay of Game", 5, "S"),
    "401869534224": (2, "12:53", 84, "False Start", 5, "O"),
    "401869534239": (2, "10:56", 26, "Pass Interference", 7, "D"),
    "401869534248": (2, "10:26", 26, "Substitution Infraction", 5, "D"),
    "401869534321": (2, "05:41", 26, "Unnecessary Roughness", 15, "D"),
    "401869534374": (2, None, 26, "Delay of Game", 5, "S"),
    "401869534446": (3, "10:40", 26, "Face Mask", 15, "D"),
    "401869534471": (3, "07:35", 26, "Face Mask", 7, "D"),
    "401869534581": (4, "12:44", 26, "Holding", 10, "O"),
    "401869534615": (4, None, 84, "Delay of Game", 5, "S"),
    "401869534618": (4, "09:14", 26, "Holding", 10, "S"),
    "401869534683": (4, None, 26, "False Start", 5, "O"),
    "401869534705": (4, "05:04", 26, "Pass Interference", 15, "D"),
    "401869534729": (4, "02:57", 26, "Personal Foul", 12, "S"),
}


def title_penalty_clause(text):
    parts = re.split(r"\bPENALTY\b", text or "", flags=re.I)
    return " ".join(parts[1].lower().split()) if len(parts) == 2 else ""


def title_2026_fallback(records, summary, game):
    """Apply audited team-level flags and correct two strip sacks in the alternate feed."""
    score = game["scores"] if game["home"] == game["team"] else game["scores"][::-1]
    competition = summary["header"]["competitions"][0]
    espn_scores = {int(c["id"]): int(c["score"]) for c in competition["competitors"]}
    if (str(competition["id"]) != str(TITLE_2026) or not competition["status"]["type"]["completed"]
            or not competition["neutralSite"] or game["home"] != "84" or score != [31, 21]
            or espn_scores != {84: score[0], 26: score[1]}):
        raise ValueError("2026 title-game source does not agree with the final schedule")
    direct_plays = {p["id"]: p for d in summary["drives"]["previous"] for p in d["plays"]}
    if len(direct_plays) != len(records) or len({r["drive.id"] for r in records}) != len(summary["drives"]["previous"]):
        raise ValueError("2026 title-game alternate feed does not cover the direct ESPN play sequence")
    scraped_flags = {p["id"] for p in direct_plays.values() if p.get("isPenalty") or title_penalty_clause(p["text"])}
    if scraped_flags != TITLE_2026_PENALTIES.keys():
        raise ValueError("2026 title-game direct source has changed penalty coverage")
    by_clause = {}
    for play_id, details in TITLE_2026_PENALTIES.items():
        quarter, _, team, _, yards, _ = details
        p = direct_plays[play_id]
        clause = title_penalty_clause(p["text"])
        match = re.match(r"(iu|ucl)\s+.+?\b(\d+) yards?\b", clause)
        if (not match or p["period"]["number"] != quarter or int(match[2]) != yards
                or {"iu": 84, "ucl": 26}[match[1]] != team or clause in by_clause):
            raise ValueError(f"2026 title-game flag disagrees with the official fixture: {play_id}")
        by_clause[clause] = (play_id, details)
    matched = set()
    for row in records:
        if not row["penalty_count"]:
            continue
        play_id, details = by_clause[title_penalty_clause(row["penalty_text"])]
        quarter, clock, team, kind, yards, unit = details
        if play_id in matched or quarter != row["period"] or row["penalty_all_declined"] or row["penalty_offset"]:
            raise ValueError(f"Unexpected 2026 title-game flag: {play_id}")
        matched.add(play_id)
        row.update(id=play_id, penalty_team_id=team, penalty_detail=kind, yds_penalty=yards,
                   fallbackPlayer=None, fallbackUnit=unit,
                   penalty_enforcement="no_play" if row["penalty_no_play"] else "play_stands")
        row["clock.displayValue"] = clock
    if matched != TITLE_2026_PENALTIES.keys():
        raise ValueError("Incomplete 2026 title-game penalty fixture")
    for play_id, text, team, yards in (
        ("40186953480", "J.Hoover sacked for loss of 20 yards", 84, -20),
        ("401869534292", "T.Dieffenbach sacked for loss of 1 yard", 26, -1),
    ):
        candidates = [r for r in records if text in r["text"] and "fumble" in r["text"]]
        if (len(candidates) != 1 or candidates[0]["pos_team_id"] != team
                or int(direct_plays[play_id]["start"]["team"]["id"]) != team
                or text not in direct_plays[play_id]["text"]):
            raise ValueError(f"Could not verify the original offense on 2026 title-game strip sack {play_id}")
        candidates[0].update(id=play_id, sack=True, scrimmage_play=True, statYardage=yards,
                             is_pos_team_turnover=True, pos_fumble_lost=True, offense_score_play=False)
        candidates[0]["type.text"] = "Sack"
    box = {}
    for t in summary["boxscore"]["teams"]:
        team = int(t["team"]["id"])
        stats, = [s["displayValue"] for s in t["statistics"] if s["name"] == "totalPenaltiesYards"]
        box[team] = [int(v) for v in stats.split("-")]
    expected = {team: [sum(f[2] == team for f in TITLE_2026_PENALTIES.values()),
                       sum(f[4] for f in TITLE_2026_PENALTIES.values() if f[2] == team)]
                for team in (84, 26)}
    if box != expected:
        raise ValueError("2026 title-game penalty totals do not match the official fixture")
    return box


def format_clock(minutes, seconds):
    return f"{int(minutes)}:{int(seconds):02d}" if minutes is not None and seconds is not None else None


def empty_dataset():
    return {"games": [], "drives": [], "plays": [], "excluded": collections.Counter(), "withheldClocks": 0}


def prepare_drives(records):
    """Use the possession on the rated snap, even when a feed drive label is wrong."""
    feed_drives = collections.defaultdict(list)
    for record in sorted(records, key=lambda row: row["game_play_number"]):
        feed_drives[record["drive.id"]].append(record)
    drives, excluded = [], collections.Counter()
    withheld = 0
    head = records[0]
    team_ids = {head["homeTeamId"], head["awayTeamId"]}
    abbrevs = {head["homeTeamAbbrev"]: head["homeTeamId"], head["awayTeamAbbrev"]: head["awayTeamId"]}
    for rows in feed_drives.values():
        first = rows[0]
        # Retain the pilot's drive indices when possession agrees with the feed.
        runs = []
        for record in rows:
            play, reason = classify(record)
            if play is None:
                excluded[reason] += 1
                continue
            owner = record["pos_team_id"]
            if owner not in team_ids:
                excluded["Unresolved possession"] += 1
                continue
            if not runs or runs[-1][0] != owner:
                runs.append((owner, []))
            runs[-1][1].append(play)
        if not runs and first["drive.id"] and first["drive.offensivePlays"]:
            owner = abbrevs.get(first["drive.team.abbreviation"])
            if owner in team_ids:
                runs.append((owner, []))
        for owner, plays in runs:
            for _, stretch in groupby(plays, key=lambda play: tuple(play[:2])):
                stretch = list(stretch)
                if len(stretch) >= 3 and stretch[0][1]:
                    for play in stretch:
                        play[1] = None
                        withheld += 1
            if len(runs) > 1 or not first["drive.id"]:
                if not plays:
                    continue
                period, clock, field, result = plays[0][0], plays[0][1], "", "Unreported"
            else:
                period, clock, field, result = (first["drive.start.period.number"],
                    first["drive.start.clock.displayValue"], first["drive.start.text"],
                    first["drive.displayResult"] or "Unreported")
                if not period and plays:
                    period = plays[0][0]
            drives.append((owner, period, clock, field, result, plays))
    return drives, excluded, withheld


def distance_group(yards):
    return 0 if yards <= 3 else 1 if yards <= 6 else 2


def append_game(data, head, year, team, drives, excluded, withheld, benchmark, league_game, number_in_season):
    home = head["homeTeamId"] == team
    post = head["seasonType"] == 3
    week = head["week"]
    week_key = f"{head['seasonType']}:{week}"
    opponent = head["awayTeamName"] if home else head["homeTeamName"]
    scores = [head["homeFinalScore"], head["awayFinalScore"]]
    game_index = len(data["games"])
    venue = "Neutral" if head.get("neutral") or head["game_id"] == 401551770 else "Home" if home else "Away"
    data["games"].append([str(head["game_id"]), year, "Postseason" if post else f"Week {week}",
        opponent, venue, *(scores if home else reversed(scores)), week_key, league_game, number_in_season])
    data["excluded"].update(excluded)
    data["withheldClocks"] += withheld
    for number, (owner, period, start, field, result, plays) in enumerate(drives, 1):
        offense = int(team == owner)
        drive_index = len(data["drives"])
        data["drives"].append([game_index, number, offense, period, start, field, result, len(plays)])
        for play in plays:
            data["plays"].append([drive_index, *play])
            if year < JOINED.get(team, 2004):
                continue
            margin = play[11] if offense else -(play[11] or 0)
            situation = (margin > 0) - (margin < 0) if margin is not None else 0
            matched_window = number_in_season is not None and number_in_season <= MATCHED_GAMES
            key = (year, week_key, offense, play[0], play[2], play[4], distance_group(play[3]), situation,
                   league_game, matched_window, team)
            cell = benchmark[key]
            cell[0] += play[8] if offense else 1 - play[8]
            cell[1] += 1


def build_season(source, schedule, year):
    output = {team: empty_dataset() for team in TEAMS}
    bench = collections.defaultdict(lambda: [0, 0])
    penalties = []
    members = {t for t in TEAMS if year >= JOINED.get(t, 2004)}
    ordinals = {}
    aliases = collections.defaultdict(dict)
    for game in sorted(schedule, key=lambda game: (game["date"], game.get("week", 0), game["id"])):
        if game["postseason"] or int(game["id"]) in TITLE_GAMES:
            continue
        team = game["team"]
        key = (game["date"], game["opponent"], tuple(game["scores"]))
        team_games = aliases[team]
        if key not in team_games:
            team_games[key] = len(team_games) + 1
        ordinals[(game["id"], team)] = team_games[key]
    path = source / f"{year}.parquet"
    sources = [{"season": year, "url": f"{RELEASE}/play_by_play_{year}.parquet",
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}]
    box_path = source / f"box-{year}.parquet"
    box_url = RELEASE.replace("espn_cfb_pbp", "espn_cfb_team_box") + f"/team_box_{year}.parquet"
    sources.append({"season": year, "url": box_url, "sha256": hashlib.sha256(box_path.read_bytes()).hexdigest()})
    box = collections.defaultdict(dict)
    for row in pq.read_table(box_path, columns=["game_id", "team_id", "totalPenaltiesYards"]).to_pylist():
        value = re.fullmatch(r"(\d+)\s*-\s*(\d+)", str(row["totalPenaltiesYards"]).strip())
        if value:
            box[str(row["game_id"])][int(row["team_id"])] = [int(value[1]), int(value[2])]
    if year == 2016:
        fallback_box = {"349": [5, 40], "150": [6, 39]}
        for team, totals in fallback_box.items():
            box["400868914"].setdefault(int(team), totals)
        sources.append({"season": year, "game_ids": ["400868914"],
                        "url": "https://static.goduke.com/custompages/stats/2016-17/football/final_book_1000816_army.pdf"})
    scheduled = {row["id"]: row for row in schedule}
    by_game = collections.defaultdict(dict)
    for play in read_season(path):
        by_game[str(play["game_id"])][play["id"]] = play

    fallback_path = source / f"cfbd-{year}.parquet"
    fallback_games = []
    if fallback_path.exists():
        for game_id in sorted(scheduled.keys() - by_game.keys()):
            game = scheduled[game_id]
            # The alternate CFBD sequence repeats several UCLA–Stanford snaps.
            if game_id == "401309858" or (year == 2026 and game_id != str(TITLE_2026)):
                continue
            scores = game["scores"] if game["home"] == game["team"] else game["scores"][::-1]
            title_game = game_id == str(TITLE_2026)
            records = cfbd_fallback(fallback_path, int(game_id), scores, game["postseason"] or title_game)
            if title_game:
                summary_path = source / f"title-{game_id}.json"
                summary_bytes = summary_path.read_bytes()
                verified_box = title_2026_fallback(records, json.loads(summary_bytes), game)
                for team, totals in verified_box.items():
                    if box[game_id].setdefault(team, totals) != totals:
                        raise ValueError("2026 title-game boxes disagree with the official fixture")
                sources.extend([
                    {"season": year, "game_ids": [game_id], "url": TITLE_2026_SUMMARY,
                     "sha256": hashlib.sha256(summary_bytes).hexdigest()},
                    {"season": year, "game_ids": [game_id], "url": TITLE_2026_BOOK},
                ])
            if records:
                by_game[game_id] = {row["id"]: row for row in records}
                fallback_games.append(game_id)
        if fallback_games:
            sources.append({"season": year, "game_ids": fallback_games,
                            "url": RELEASE.replace("espn_cfb_pbp", "cfbfastR_cfb_pbp") + f"/play_by_play_{year}.parquet",
                            "sha256": hashlib.sha256(fallback_path.read_bytes()).hexdigest()})

    ncaa_path = source / f"ncaa-{year}.parquet"
    if ncaa_path.exists():
        ncaa_games = []
        for game_id in sorted(scheduled.keys() - by_game.keys()):
            game = scheduled[game_id]
            records = ncaa_fallback(ncaa_path, game_id, game, game.get("week") or {"400547919": 5, "400548269": 5, "400935239": 2, "401309858": 4, "401778314": 1}.get(game_id))
            if records:
                by_game[game_id] = {row["id"]: row for row in records}
                ncaa_games.append(game_id)
        if ncaa_games:
            sources.append({"season": year, "game_ids": ncaa_games,
                            "url": f"https://github.com/sportsdataverse/sportsdataverse-data/releases/download/{NCAA_TAG}/{NCAA_TAG}_{year}.parquet",
                            "sha256": hashlib.sha256(ncaa_path.read_bytes()).hexdigest()})
            if "401778314" in ncaa_games:
                sources.append({"season": year, "game_ids": ["401778314"], "url": RATE_BOWL_BOOK})
            fallback_games.extend(ncaa_games)

    def order(rows):
        head = rows[0]
        played = scheduled.get(str(head["game_id"]), {})
        return played.get("date", "9999"), head["seasonType"], head["week"], head["game_id"]

    omitted = set()
    for records in sorted((list(plays.values()) for plays in by_game.values()), key=order):
        head = records[0]
        game_id = str(head["game_id"])
        if game_id in PARTIAL_GAMES:
            omitted.add(game_id)
            continue
        scheduled_game = scheduled.get(game_id, {})
        head["neutral"] = scheduled_game.get("neutral", False)
        if game_id == str(TITLE_2026):
            head["seasonType"] = 3
            # Never add this game to individual leaderboards, including from future primary releases.
            for record in records:
                record["fallbackPlayer"] = None
        teams = (head["homeTeamId"], head["awayTeamId"])
        regular = head["seasonType"] == 2 and head["game_id"] not in TITLE_GAMES
        if year < 2014:
            game_id = str(head["game_id"])
            final = [head["homeFinalScore"], head["awayFinalScore"]]
            if scheduled_game.get("team") == str(teams[1]):
                final.reverse()
            if final != scheduled_game.get("scores"):
                omitted.add(game_id)
                continue
        league_game = regular and all(team in members for team in teams)
        game_box = box[str(head["game_id"])]
        if year >= 2014 and set(game_box) != set(teams):
            raise ValueError(f"Incomplete penalty box score for game {head['game_id']}")
        append_penalty_game(penalties, year, records, TEAMS, league_game)
        penalties[-1][6] = [[team, *game_box[team]] for team in teams if team in game_box]
        if game_id == str(TITLE_2026):
            expected_calls = collections.Counter((f[2], f[3], f[4]) for f in TITLE_2026_PENALTIES.values())
            calls, unresolved = penalties[-1][4:6]
            actual_calls = collections.Counter((c[0], c[1], c[6]) for c in calls if not c[3] and not c[7])
            if (unresolved or actual_calls != expected_calls or any(c[2] for c in calls)
                    or game_box != {84: [3, 15], 26: [12, 111]}):
                raise ValueError("2026 title-game penalty output does not reconcile to the official fixture")
            # The raw description may name a disputed player even when the player
            # field is empty. Show only audited team-level facts in calls.
            for call in calls:
                call[10] = f"{TEAMS[call[0]]}: {call[1]}, {call[6]} yards enforced."
        drives, excluded, withheld = prepare_drives(records)
        if game_id == str(TITLE_2026):
            rated = collections.Counter(owner for owner, *_, plays in drives for _ in plays)
            if rated != {84: 61, 26: 64}:
                raise ValueError(f"2026 title-game rated plays do not reconcile: {rated}")
        if year < 2014 and not any(d[-1] for d in drives):
            omitted.add(str(head["game_id"]))
            penalties.pop()
            continue
        for team in teams:
            if team not in output:
                continue
            number_in_season = ordinals.get((game_id, str(team))) if regular else None
            append_game(output[team], head, year, team, drives, excluded, withheld, bench, league_game, number_in_season)

    actual = {(game[0], str(team)): tuple(game[5:7])
              for team, data in output.items() for game in data["games"]}
    expected = {(row["id"], row["team"]): tuple(row["scores"]) for row in schedule}
    # ESPN lists the 2012 Big Ten title game under two IDs. Its plays use 323360275.
    duplicate_schedule = {"400434615"} if "323360275" in by_game else set()
    missing = sorted(set(scheduled) - (by_game.keys() - omitted) - duplicate_schedule)
    score_errors = [key for key in actual.keys() & expected.keys() if actual[key] != expected[key]]
    if score_errors or (year == YEARS[-1] and actual != expected):
        raise ValueError(f"{year} schedule mismatch. Missing/extra coverage: "
                         f"{sorted(actual.keys() ^ expected.keys())}; scores: {score_errors}")
    coverage = {"season": year, "games": len(by_game.keys() - omitted), "penaltyGames": len(penalties),
                "missingGames": missing, "partialGames": sorted(PARTIAL_GAMES & omitted), "fallbackGames": fallback_games, "sources": sources}
    conferences = {}
    if year >= 2014:
        conferences, coverage["powerPenaltiesThrough"] = power_season(source, year, penalties, box)
    return output, [list(key) + totals for key, totals in bench.items()], coverage, penalties, conferences


CSV_COLUMNS = ["season", "week", "game_id", "team", "opponent", "venue", "team_score", "opponent_score", "unit",
               "drive", "drive_result", "period", "clock", "down", "distance", "play_type", "feed_type", "yards_gained",
               "yards_needed", "possession_team_success", "team_success", "turnover", "yards_to_goal",
               "team_score_margin_before_play", "description", "play_id", "big_ten_league_game", "regular_season_game_number"]


def write_export(archive, year, output):
    with archive.open(f"big_ten_football_plays_{year}.csv", "w") as stream:
        with io.TextIOWrapper(stream, encoding="utf-8", newline="") as text_file:
            writer = csv.writer(text_file)
            writer.writerow(CSV_COLUMNS)
            for team, data in output.items():
                for drive_index, period, clock, down, to_go, category, detail, gain, needed, good, turnover, field, score, text, play_id in data["plays"]:
                    game_index, number, offense, _, _, _, result, _ = data["drives"][drive_index]
                    game_id, season, week, opponent, venue, own, opp, _, league, ordinal = data["games"][game_index]
                    if text and text[0] in "=+@-\t\r":
                        text = "'" + text
                    writer.writerow([season, week, game_id, TEAMS[team], opponent, venue, own, opp,
                        "Offense" if offense else "Defense", number, result, period, clock, down, to_go,
                        category, detail, gain, needed, good, good if offense else 1 - good, turnover, field,
                        score if offense or score is None else -score, text, play_id, int(league), ordinal])


def write_snapshot(source, schedule, output, years, previous=None):
    year_rows = collections.defaultdict(list)
    for row in schedule:
        year_rows[row["season"]].append(row)
    as_of = max(row["date"] for row in year_rows[YEARS[-1]])
    index = json.loads((previous / "coverage.json").read_text()) if previous else {}
    index.update(teams=[[str(team), name] for team, name in TEAMS.items()], asOf=as_of,
                 matchedGames=MATCHED_GAMES, joinedIn2024=sorted(JOINED_2024), joined=JOINED, seasons=list(YEARS),
                 historyRevision=HISTORY_REVISION)
    coverage = {row["season"]: row for row in index.get("bySeason", [])}
    output.mkdir(parents=True, exist_ok=True)
    zip_name = "big-ten-football-plays.zip"
    with zipfile.ZipFile(output / zip_name, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("README.txt", (
            f"Current Big Ten programs, {YEARS[0]}–{YEARS[-1]} through {as_of}.\n"
            "One row per rated snap per current Big Ten team perspective. Games involving two covered teams "
            "appear in both perspectives. For unique snaps, use game_id and play_id together.\n"
            "Thresholds are 50%, 70%, or 100% of yards to go on first, second, or third/fourth down.\n"
            "Source: SportsDataverse ESPN parquet files with CollegeFootballData and NCAA fallbacks. "
            "Coverage gaps and sources are listed in coverage.json.\n"
        ))
        if previous:
            with zipfile.ZipFile(previous / zip_name) as old:
                for year in YEARS:
                    if year in years:
                        continue
                    name = f"big_ten_football_plays_{year}.csv"
                    with old.open(name) as incoming, archive.open(name, "w") as outgoing:
                        shutil.copyfileobj(incoming, outgoing)
        for year in years:
            if not year_rows[year]:
                raise ValueError(f"Missing schedule for {year}")
            data, bench, coverage[year], penalties, conferences = build_season(source, year_rows[year], year)
            folder = output / "seasons" / str(year)
            (folder / "teams").mkdir(parents=True, exist_ok=True)
            for team, team_data in data.items():
                write_json(folder / "teams" / f"{team}.json", team_data)
            write_json(folder / "penalties.json", penalties)
            for conference, payload in conferences.items():
                write_json(folder / f"penalties-{conference}.json", payload)
            bench_bytes = json.dumps(bench, separators=(",", ":")).encode()
            (folder / "benchmark.json.gz").write_bytes(gzip.compress(bench_bytes, mtime=0))
            write_export(archive, year, data)
            print(f"{year}: {coverage[year]['games']} games, {len(penalties)} with penalties coverage, "
                  f"{len(coverage[year]['missingGames'])} missing play-by-play games.", flush=True)
    index["bySeason"] = [coverage[year] for year in YEARS]
    index.pop("sources", None)
    write_json(output / "coverage.json", index)


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parquet_directory", type=Path)
    parser.add_argument("--schedule", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--previous", type=Path, help="Keep published historical seasons and rebuild the latest season.")
    args = parser.parse_args()
    write_snapshot(args.parquet_directory, json.loads(args.schedule.read_text()), args.output,
                   YEARS[-1:] if args.previous else YEARS, args.previous)
