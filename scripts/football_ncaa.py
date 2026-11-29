"""Normalize the NCAA rows for games missing from the ESPN and CFBD feeds."""
import re

import pyarrow.parquet as pq

NCAA_TAG = "ncaa_mfb_pbp"
NCAA_TEAMS = {
    "Maryland": (120, "UMD"), "Indiana": (84, "IND"), "Arizona St.": (9, "ASU"),
    "Stanford": (24, "STAN"), "UCLA": (26, "UCLA"), "Ohio": (195, "OHIO"), "Purdue": (2509, "PUR"),
    "Minnesota": (135, "MIN"), "New Mexico": (167, "UNM"),
}
START_PERIOD = re.compile(r"start of (\d)(?:st|nd|rd|th) quarter", re.I)
CLOCK = re.compile(r"(?:clock |drive start at )(\d{1,2}:\d{2})", re.I)
FLAG = re.compile(r"\bPENALTY (\w+) +(.+)", re.I)
TD_SPOT = re.compile(r"\bto the ([A-Z]+)0{1,2}\b", re.I)

# The NCAA release ends this game at regulation. Overtime is transcribed from
# the official Minnesota game book, which also reports the final score.
RATE_BOWL_BOOK = "https://dxbhsrqyrr690.cloudfront.net/sidearm.nextgen.sites/gophersports.com/stats/football/2025/pdf/20260112105234-44349.pdf"
RATE_BOWL_OT = [
    ("New Mexico", 20, 1, 10, "MIN25", "pass", 5, "Pass completion for 5 yards"),
    ("New Mexico", 20, 2, 5, "MIN20", "rush", 1, "Rush for 1 yard"),
    ("New Mexico", 20, 3, 4, "MIN19", "rush", 0, "Rush for no gain"),
    ("New Mexico", 20, 4, 4, "MIN19", "field_goal", None, "Field goal good"),
    ("Minnesota", 21, 1, 10, "UNM25", "pass", 6, "Pass completion for 6 yards"),
    ("Minnesota", 21, 2, 4, "UNM19", "penalty", None, "PENALTY UNM Offside (James-Newby,Keyshawn) 5 yards. NO PLAY."),
    ("Minnesota", 21, 1, 10, "UNM14", "sack", -4, "Sack for a loss of 4 yards"),
    ("Minnesota", 21, 2, 14, "UNM18", "rush", 6, "Rush for 6 yards"),
    ("Minnesota", 21, 3, 8, "UNM12", "pass", 12, "Pass completion for 12 yards to the UNM00 TOUCHDOWN"),
]


def bowl_overtime():
    for offense, drive, down, distance, field, kind, yards, text in RATE_BOWL_OT:
        flag = kind == "penalty"
        yield dict(offense=offense, drive_number=drive, down=down, distance=distance,
                   yard_line=field, yard_line_side=field[:3], yard_line_number=int(field[3:]),
                   play_type=kind, yards_gained=yards, play_text=text, period=5, clock=None,
                   pass_complete=kind == "pass", is_turnover=False,
                   penalty_team="UNM" if flag else None, penalty_player="James-Newby,Keyshawn" if flag else None,
                   penalty_type="Offside" if flag else None, penalty_yards=5 if flag else None,
                   no_play=flag, fg_made=kind == "field_goal",
                   drive_result="Field Goal" if offense == "New Mexico" else "Touchdown")


def ncaa_fallback(path, game_id, schedule, week):
    rows = pq.read_table(path, filters=[("espn_game_id", "=", game_id)]).to_pylist()
    if not rows:
        return []
    schools = {school: NCAA_TEAMS[school] for school in {row["offense"] for row in rows}}
    home = int(schedule["home"])
    away, = set(team for team, _ in schools.values()) - {home}
    school_names = {team: (school, tag) for school, (team, tag) in schools.items()}
    side_tags = {tag: team for team, (_, tag) in school_names.items()}
    home_score, away_score = schedule["scores"] if schedule["team"] == schedule["home"] else schedule["scores"][::-1]
    if game_id == "401778314":
        rows.extend(bowl_overtime())
    score = {home: 0, away: 0}
    results = []
    period = 1
    drive_starts = {}
    last_td = None
    for number, row in enumerate(rows, 1):
        text = row["play_text"] or ""
        if marker := START_PERIOD.search(text):
            period = int(marker[1])
        period = row.get("period", period)
        possession = schools[row["offense"]][0]
        opponent = away if possession == home else home
        kind = row["play_type"]
        if kind == "drive_start" and (start := CLOCK.search(text)):
            drive_starts.setdefault(row["drive_number"], (period, start[1], row["yard_line"]))
        start_period, start_clock, start_field = drive_starts.get(row["drive_number"], (period, None, ""))
        spot = row["yard_line_number"]
        yards_to_goal = None if spot is None else 100 - spot if side_tags.get(row["yard_line_side"]) == possession else spot
        distance = row["distance"]
        # All ten zero-distance UCLA scrimmage rows in this game are goal-to-go.
        if game_id == "401309858" and possession == 26 and distance == 0 and kind in ("rush", "pass", "sack"):
            distance = yards_to_goal
        action = text.split("(Original Play:", 1)[0]
        flags = list(FLAG.finditer(action))
        declined = "declined" in action.lower()
        flag = flags[0] if len(flags) == 1 and action.upper().count("PENALTY") == 1 else None
        charged = side_tags.get(row["penalty_team"] or (flag[1] if flag else None))
        detail = row["penalty_type"] or (flag[2].split(" declined")[0] if flag and declined else None)
        no_play = row["no_play"] or "no play" in action.lower()
        scoring = not no_play and (not flags or declined or "nullified" not in action.lower())
        td = scoring and bool(re.search(r"\bTOUCHDOWN\b", action)) and kind != "period_marker"
        conversion = kind in ("extra_point", "two_point")
        touchdown_spot = TD_SPOT.findall(action)
        scoring_team = ({home: away, away: home}.get(side_tags.get(touchdown_spot[-1]), possession)
                        if td and touchdown_spot else possession)
        raw_type = {"pass": "Pass Reception" if row["pass_complete"] else "Pass Incompletion",
                    "rush": "Rush", "sack": "Sack", "field_goal": "Field Goal",
                    "extra_point": "Extra Point", "kickoff": "Kickoff", "punt": "Punt",
                    "timeout": "Timeout", "penalty": "Penalty"}.get(kind, kind)
        player = row["penalty_player"]
        if player and "," in player:
            last, first = player.split(",", 1)
            player = f"{first.strip()} {last.strip()}"
        turnover = row["is_turnover"] and "turnover on downs" not in action.lower()
        results.append({
            "game_id": int(game_id), "id": f"ncaa:{game_id}:{number}", "game_play_number": number,
            "homeTeamId": home, "awayTeamId": away, "homeTeamName": school_names[home][0], "awayTeamName": school_names[away][0],
            "homeFinalScore": home_score, "awayFinalScore": away_score,
            "homeTeamAbbrev": school_names[home][1], "awayTeamAbbrev": school_names[away][1],
            "seasonType": 3 if schedule["postseason"] else 2, "week": week,
            "period": period, "clock.displayValue": row["clock"], "text": text, "type.text": raw_type,
            "down": row["down"], "distance": distance, "statYardage": row["yards_gained"],
            "start.yardsToEndzone": yards_to_goal, "start.pos_score_diff": score[possession] - score[opponent],
            "pos_team_id": possession, "drive.id": row["drive_number"],
            "drive.team.abbreviation": school_names[possession][1], "drive.offensivePlays": None,
            "drive.displayResult": row["drive_result"], "drive.start.period.number": start_period,
            "drive.start.clock.displayValue": start_clock, "drive.start.text": start_field,
            "pass": kind == "pass", "rush": kind == "rush", "sack": kind == "sack",
            "scrimmage_play": kind in ("pass", "rush", "sack"), "kneel_down": False,
            "penalty_negated_play": no_play, "penalty_no_play": no_play, "penalty_offset": "offsetting" in action.lower(),
            "penalty_enforcement": "declined" if declined else "play_stands" if flag else None,
            "penalty_in_text": bool(flags), "penalty_flag": bool(flags), "isPenalty": bool(flags),
            "penalty_all_declined": declined, "penalty_count": len(flags), "penalty_team_id": charged if flag else None,
            "penalty_detail": detail.title() if detail else "Missing",
            "penalty_text": flag[0] if flag else "",
            "fallbackPlayer": player, "yds_penalty": row["penalty_yards"],
            "is_pos_team_turnover": bool(turnover), "int_turnover": "pass intercepted" in action.lower(),
            "pos_fumble_lost": False, "offense_score_play": td and scoring_team == possession,
            "kickoff_play": kind == "kickoff", "punt_play": kind == "punt",
            "field_goal_result": row["fg_made"],
        })
        if td:
            score[scoring_team] += 6
            last_td = scoring_team
        elif kind == "field_goal" and (row["fg_made"] or " good" in action.lower()) and scoring:
            score[possession] += 3
        elif conversion and scoring and re.search(r"\b(good|successful)\b", action, re.I):
            # The Rate Bowl's New Mexico try is printed just ahead of its kickoff-return touchdown.
            team = 167 if game_id == "401778314" and kind == "two_point" else last_td or possession
            score[team] += 2 if kind == "two_point" else 1
        elif row.get("is_safety") and scoring:
            score[opponent] += 2
    if score != {home: home_score, away: away_score}:
        raise ValueError(f"NCAA game {game_id} scoring mismatch: {score} vs {home_score}–{away_score}")
    return results
