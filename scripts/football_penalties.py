"""Summarize identifiable penalties and enforcement yards from raw ESPN play-by-play."""
from collections import Counter
import re

PENALTY_COLUMNS = """
penalty_detail penalty_text penalty_count penalty_team_id yds_penalty
kickoff_play punt_play field_goal_result
""".split()
DECLINED = re.compile(r"\bdeclined\b", re.I)
OFFSET = re.compile(r"\b(?:offset(?:ting)?|off-setting)\b", re.I)
MIXED_DECLINE = re.compile(r"\bdeclined\s+(?:-?\d+ yards?\b|.{0,100}\benforced\b)", re.I)
ENFORCED = re.compile(r"\benforced\b|\bto the\b|\b\d+ yards?\b", re.I)
KICK_TYPES = re.compile(r"kickoff|\bpunt\b|field goal|extra point", re.I)
KICK_PLAY = re.compile(r"\b(?:punts?\s+\d+|punt attempt|kickoff|field[ -]goal attempt|extra[ -]point|kick attempt)\b", re.I)
KICK_FOULS = {"Kick Catch Interference", "Roughing the Kicker", "Running Into Kicker", "Roughing the Holder",
              "Illegal Contact With Snapper"}
SCRIMMAGE_FOULS = {"Intentional Grounding", "Ineligible Downfield", "Pass Interference", "Roughing the Passer",
                    "Illegal Forward Pass", "Illegal Touch-Pass"}
SCRIMMAGE_ACTION = re.compile(r"\b(?:rush(?:es|ed)?|runs?)\s+(?:up|left|right|middle|for|to)|"
                              r"\b(?:pass(?:es)? (?:complete|incomplete)|sacked|two[ -]point)\b", re.I)
NAME = re.compile(r"[\w.'’\-]+(?:[, ]+[\w.'’\-]+)*$")
PLAYER = re.compile(r"\((?:#\d+\s+)?([^()]+)\)")
TYPES = {
    "Offensive Holding": "Holding", "Defensive Holding": "Holding",
    "Defensive Pass Interference": "Pass Interference", "Offensive Pass Interference": "Pass Interference",
    "Defensive Offside": "Offside", "Offensive Offside": "Offside",
}


# Play IDs from the ESPN feed. Keep the source links with corrections so later refreshes can be audited.
REVIEWED_CALLS = {
    # Minnesota's fourth-down run, Nebraska face mask.
    # https://s3.us-east-2.amazonaws.com/sidearm.nextgen.sites/gophersports.com/stats/football/2023/pdf/20230831104214-32515.pdf
    "401520148104964003": {"unit": "D"},
    # Fourth-down pass, Maryland face mask.
    # https://msuspartans.com/documents/download/2023/9/23/Michigan_State_vs._Maryland_Game_Book_-_Sept._23_-_updated.pdf
    "401520261102986411": {"unit": "D"},
    # Game book places the false start directly before Purdue's fourth-down punt.
    # https://fightingillini.com/sports/football/stats/2023/purdue/boxscore/24233
    "401520289101999903": {"unit": "S"},
    # The same feed row describes the Michigan State pass that Iowa's flag nullified.
    # https://msuspartans.com/documents/download/2023/9/30/Michigan_State_vs._Iowa_Game_Book_-_Sept._30.pdf
    "401520281102869001": {"unit": "D"},
    # Flag followed Maryland's fourth-down run and was enforced on change of possession.
    # https://ohiostatebuckeyes.com/documents/download/2023/10/7/Ohio_State_Box_Score_vs._Maryland_10-7-23.PDF
    "401520307104916601": {"unit": "O"},
    # Video review overturned the original scrimmage play and confirmed targeting.
    # https://scarletknights.com/documents/download/2023/10/14/RU07.PDF
    "401520324102958001": {"unit": "D"},
    # False start directly precedes a punt in the official sequence.
    # https://msuspartans.com/documents/download/2023/11/4/Michigan_vs._Nebraska_Game_Book_-_Nov_4.pdf
    "401520369102925609": {"unit": "S"},
    # Indiana is in punt formation at its 18. The broadcast clock shows 3:43.
    # https://www.youtube.com/watch?v=XRfawOFpTqs&t=2020s
    # The game book identifies Anthony Brown (#24). ESPN names his teammate Markevious Brown.
    # https://storage.googleapis.com/purduesports-com-prod/2025/05/16/hnfDSIyzUg4EfDN94By731rPaZFagYeagwqt8T6Y.pdf
    "401520438103954106": {"unit": "S", "player": "Anthony Brown"},
    # Maryland punted on the same down after the quarter break.
    # https://scarletknights.com/documents/download/2023/11/25/RU12.PDF
    "401520439103999601": {"unit": "S"},
    # The replay of Busic’s flag shows Indiana in shotgun with an offset back.
    # https://www.youtube.com/watch?v=2PnWyrNGNRE&t=1040s
    "401628476102944001": {"unit": "D"},
    # Illinois' next snap after the fourth-and-goal false start was a field goal.
    # https://plus.philsteele.com/Pdf/BOXSCORES/2024/Week_05/illinois_penn%20st.pdf
    "401628495102986404": {"unit": "S"},
    # ESPN lists Wyatt's recovery as a rush. The game book records a blocked punt.
    # https://static.iuhoosiers.com/custompages/stats/fb/2024/24-FB-Game05.pdf
    "401628496104989202": {"unit": "S"},
    # The fourth-and-one formation is Northwestern’s scrimmage offense.
    # https://www.youtube.com/watch?v=VeQt5daoa1U&t=760s
    "401628503102887301": {"unit": "D"},
    # Game book places the false start directly before Penn State's fourth-down punt.
    # https://uwbadgers.com/sports/football/stats/2024/penn-state/boxscore/15304
    "401628531103924703": {"unit": "S"},
    # The game book charges Michigan for illegal formation. CBS identifies the punt.
    # https://s3.us-east-2.amazonaws.com/sidearm.nextgen.sites/mgoblue.com/documents/2024/11/2/20241102-fbl-oregon.PDF
    # https://www.cbssports.com/college-football/gametracker/expert-picks/NCAAF_20241102_OREG%40MICH/
    "401628536103956604": {"team": 130, "kind": "Illegal Formation", "unit": "S"},
    # Iowa punted on the same down after the flag.
    # https://dispatch-cdn.its.uiowa.edu/athletics.gameday/c/1376351094/iafb24_112324_maryland.pdf
    "401628556102979901": {"unit": "S"},
    # Game book identifies the two Washington fouls and the enforcement distances.
    # https://ohiostatebuckeyes.com/documents/download/2025/9/27/Ohio_State_vs._Washington_Final_Stats_9-27-25.PDF
    "401752852101919905": {"kind": "Sideline Interference", "yards": 11},
    "401752852101938606": {"kind": "Unsportsmanlike Conduct", "yards": 8},
    # UCLA has its offense in shotgun on fourth-and-one.
    # https://www.youtube.com/watch?v=0GqxeKSxcM0&t=2170s
    "401752855104908601": {"unit": "D"},
    # Oregon holding on a rush. The three-yard loss was on an interception return,
    # followed by a distinct unsportsmanlike flag charged to Oregon's defense.
    # https://goducks.com/documents/download/2025/10/19/7_-__8_Oregon_56__Rutgers_10.PDF
    "401752876101936302": {"kind": "Holding"},
    "401752876101995801": {"discard": True, "expected_kind": "Unclassified"},
    "401752876101995802": {"kind": "Unsportsmanlike Conduct"},
    # The game book records the flag separately after the try at the kickoff spot.
    # https://gohuskies.com/documents/download/2025/10/25/ILLWASH_Final_Stats.pdf
    "401752880690": {"unit": "S"},
    # The game book records Slusher's foul once, from the Purdue 17 to the 8.
    # https://storage.googleapis.com/purduesports-com-prod/2025/11/16/OvauP2zFj2r8Kr38qjOcQ3PFlcAkewyJEvAdFZoe.pdf
    "401752902234": {"discard": True, "expected_kind": "Unsportsmanlike Conduct"},
    # The game book and CBS record only the five-yard kicker foul. That row is already counted.
    # https://storage.googleapis.com/huskers-com-prod/2026/10/04/390M5kXgMyCoaWBOdlaUC7ZD1GhYbwUo9lf4GnTY.pdf
    "40185847536": {"discard": True, "expected_kind": "Holding"},
    # The false start occurred on Ohio State's extra-point sequence.
    # https://www.cbssports.com/college-football/gametracker/playbyplay/NCAAF_20261010_MD%40OHIOST/
    "40185848380": {"unit": "S"},
    # Taupaki was part of the third-down tackle and CBS labels the foul as defense.
    # https://www.cbssports.com/college-football/gametracker/playbyplay/NCAAF_20261031_PURDUE%40PSU/
    "40185850629": {"unit": "D"},
    # Washington lineman removed his helmet after the touchdown, enforced on the kickoff.
    # https://sports.yahoo.com/college-football/articles/oregon-ducks-vs-washington-huskies-000001054.html
    "401858541559": {"unit": "O"},
}

def named_player(text):
    for match in PLAYER.finditer(re.split(r"\b(?:enforced|declined)\b", text, maxsplit=1, flags=re.I)[0]):
        name = match[1].strip()
        if not NAME.fullmatch(name) or not name[0].isalpha() or not re.search(r"[., ]", name) or re.search(
            r"\b(?:yards?|play|down|team|penalty|replay|half|goal)\b|\d", name, re.I
        ):
            continue
        if "," in name:
            last, first = name.split(",", 1)
            name = f"{first.strip()} {last.strip()}"
        return name
    on_player = re.search(r"\bon ([A-Z][A-Z'’.-]+), ([\w'’.-]+(?: [IV]+)?)\s+enforced\b", text)
    if on_player:
        return f"{on_player[2]} {on_player[1].title()}"
    return None


DEAD_BALL_TYPES = {"False Start", "Delay of Game", "Illegal Snap", "Encroachment", "Disconcerting Signals"}
NO_PLAY = re.compile(r"\bno play\b", re.I)

TYPE_ALIASES = {
    "Ineligible Downfield": ("ineligiblereceiverdownfield", "ineligibledownfield"),
    "Illegal Use of Hands": ("illegaluseofthehands", "illegaluseofhands"),
    "Assisting the Runner": ("assistingtherunner", "helpingtherunner"),
    "Illegal Block": ("illegalblockinback",),
    "False Start": ("falsestart",),
    "Roughing the Passer": ("roughingthepasser",),
    "Delay of Game": ("delayofgame",),
    "Unsportsmanlike Conduct": ("unsportsmanlikeconduct",),
    "Face Mask": ("facemask",),
    "Illegal Contact With Snapper": ("illegalcontactwithsnapper",),
    "Illegal Contact": ("illegalcontact",),
    "Equipment Violation": ("equipmentviolation",),
    "Return From Out of Bounds": ("returnfromoutofbounds",),
}


def penalty_type(detail, clause):
    if detail and detail not in {"Missing", "Declined"}:
        return TYPES.get(detail, detail)
    # Read only the foul clause, allowing for ESPN's run-together labels.
    description = re.split(r"[(]|\bon\s|\benforced\b|\bdeclined\b|\s-?\d+\s+yards?\b", clause, maxsplit=1, flags=re.I)[0]
    compact = re.sub(r"[^a-z]", "", description.lower())
    return next((label for label, aliases in TYPE_ALIASES.items() if compact.endswith(aliases)), "Unclassified")


def play_context(play):
    description = play["text"] or ""
    # A merged scoring row can describe a try after the flag. Read the action before it.
    action = re.split(r"\bpenalty\b", description, maxsplit=1, flags=re.I)[0]
    if (play["kickoff_play"] or play["punt_play"] or KICK_TYPES.search(play["type.text"] or "")
            or (not play["scrimmage_play"] and (play["field_goal_result"] or KICK_PLAY.search(action)))):
        return "S"
    if play["scrimmage_play"] or SCRIMMAGE_ACTION.search(action):
        return "scrimmage"
    return None


def replay_context(play, kind, following):
    if (play["down"] not in (0, 4) or not play["drive.id"] or play["penalty_all_declined"]
            or DECLINED.search(play["penalty_text"] or "")
            or not (play["penalty_no_play"] or kind in DEAD_BALL_TYPES or NO_PLAY.search(play["text"] or ""))):
        return None
    for next_play in following:
        if (next_play["period"] != play["period"] or next_play["drive.id"] != play["drive.id"]
                or next_play["pos_team_id"] != play["pos_team_id"]):
            break
        raw_type = next_play["type.text"]
        if raw_type == "Timeout":
            continue
        if next_play["down"] != play["down"]:
            break
        context = play_context(next_play)
        if context or raw_type != "Penalty" or next_play["penalty_all_declined"]:
            return context
    return None


def penalty_unit(play, team, sides, kind, following=()):
    context = play_context(play)
    if context == "S" or kind in KICK_FOULS:
        return "S"
    possession = play["pos_team_id"]
    if possession not in sides:
        return "U"
    if context == "scrimmage" or kind in SCRIMMAGE_FOULS or play["down"] in (1, 2, 3):
        return "O" if team == possession else "D"
    replay = replay_context(play, kind, following)
    if replay == "S":
        return "S"
    if replay == "scrimmage":
        return "O" if team == possession else "D"
    return "U"


def summarize(records, *, individual=False):
    sides = {records[0]["homeTeamId"], records[0]["awayTeamId"]}
    individual_calls = []
    counts = Counter()
    yards = Counter()
    unknown_yards = Counter()
    unresolved = 0
    plays = sorted(records, key=lambda play: play["game_play_number"])
    for index, play in enumerate(plays):
        if not play.get("penalty_count"):
            continue
        text = play["penalty_text"] or ""
        # The upstream count can include incidental mentions such as "nullified by penalty".
        clauses = re.split(r"\bPENALTY\b\s*(?!,)", text, flags=re.I)
        if play["penalty_offset"] or OFFSET.search(text):
            continue
        declined = bool(play["penalty_all_declined"] or play["penalty_enforcement"] == "declined" or DECLINED.search(text))
        review = REVIEWED_CALLS.get(str(play["id"]), {})
        team = review.get("team", play["penalty_team_id"])
        if team not in sides or MIXED_DECLINE.search(text) or sum(bool(p.strip()) for p in clauses[1:]) > 1 or (
            len(clauses) > 1 and (ENFORCED.search(clauses[0]) or re.search(r"\bpenalty,", text, re.I))
        ):
            unresolved += 1
            continue
        if not (declined or ENFORCED.search(text) or play["yds_penalty"] or
                play["penalty_enforcement"] in {"no_play", "negating_foul", "play_stands"}):
            unresolved += 1
            continue
        clause = clauses[-1]
        kind = review.get("kind") or penalty_type(play["penalty_detail"], clause)
        if review.get("discard") and kind == review["expected_kind"]:
            continue
        name = review.get("player") or (play["fallbackPlayer"] if "fallbackPlayer" in play else named_player(clause))
        unit = review.get("unit") or play.get("fallbackUnit") or penalty_unit(
            play, team, sides, kind, plays[index + 1:index + 5])
        key = (team, kind, name, declined, unit)
        distance, missing = 0, 0
        if not declined:
            try:
                distance = abs(int(review.get("yards", play["yds_penalty"])))
            except (TypeError, ValueError):
                missing = 1
        if individual:
            individual_calls.append([*key, 1, distance, missing, play["period"],
                                play.get("clock.displayValue"), play.get("text") or text])
        else:
            counts[key] += 1
            yards[key] += distance
            unknown_yards[key] += missing
    return [[*key, count, yards[key], unknown_yards[key]] for key, count in counts.items()] + individual_calls, unresolved


def append_penalty_game(output, year, records, members, league_game):
    head = records[0]
    teams = [team for team in (head["homeTeamId"], head["awayTeamId"]) if team in members]
    if not teams:
        return
    counts, unresolved = summarize(records, individual=True)
    matchup = [[head[side + "TeamId"], head.get(side + "TeamName")] for side in ("away", "home")]
    output.append([year, str(head["game_id"]), teams, league_game, counts, unresolved, [], True, matchup])
