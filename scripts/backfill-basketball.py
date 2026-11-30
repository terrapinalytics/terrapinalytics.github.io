"""Build a historical season with the same audited models as the daily refresh."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import runpy
import subprocess
import sys
from urllib.error import HTTPError
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
model = runpy.run_path(str(ROOT / "scripts/refresh-officiating.py"))
year = int(sys.argv[1])
out = Path(sys.argv[2])
out.mkdir(exist_ok=True, parents=True)
with TemporaryDirectory() as temp:
    work = Path(temp)
    (work / "data").mkdir()
    def download(key, tag, name):
        dest = work / "data" / (key.replace("ncaa_csv", "ncaa") + str(year)[2:])
        try:
            model["fetch"](f'{model["RELEASE"]}/{tag}/{name.format(year=year)}', dest)
        except HTTPError as exc:
            if key != "off" or exc.code != 404:
                raise
            dest.write_text("game_id,official_full_name\n")
    with ThreadPoolExecutor(max_workers=5) as pool:
        tasks = [pool.submit(download, key, tag, name)
                 for key, (tag, name) in model["SOURCES"].items()]
        for task in tasks:
            task.result()
    for script in ("expand_data.py", "build_players.py"):
        subprocess.run([sys.executable, str(ROOT / "scripts/officiating" / script), str(year)], cwd=work, check=True)
    games = model["audited"](work, year)
    by_id = {g["id"]: g for g in games}
    players = model["read_gzip"](work / f"expanded/players-{year}.json.gz")
    assert games and len(games) == len(by_id)
    for g in games:
        assert g["p"] > 0
        if g["clean"]:
            for counts, total in [(g["at"],g["af"]), (g["ht"],g["hf"])]:
                assert total in (sum(counts), sum(counts)-counts[5])
    assert len(players) == len({(r["g"],r["t"],r["id"]) for r in players})
    for r in players:
        g = by_id[r["g"]]
        assert r["p"] > 0 and r["t"] in (g["h"],g["a"]) and sum(r["ct"]) == r["c"] and sum(r["dt"]) == r["d"]
    for label, rows in (("games", games), ("players", players)):
        model["write_gzip"](out / f"{label}-{year}.json.gz", rows)
    info = dict(year=year, label=f"{year-1}–{str(year)[2:]}", games=len(games), clean=sum(g["clean"] for g in games),
                crew=sum(len(g["refs"])==3 for g in games), playerGames=len({r["g"] for r in players}))
    (out / f"{year}.json").write_text(json.dumps(info))
    print(info)
