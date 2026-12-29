import datetime as dt, json, os, sys, urllib.request
from zoneinfo import ZoneInfo

F1 = "https://api.jolpi.ca/ergast/f1"
LIGA = "https://api.openligadb.de"
TZ = ZoneInfo("Europe/Berlin")

# Kürzel: Suchwort im Vereinsnamen -> Anzeige
CLUBS = {"Stuttgart": "VfB", "Freiburg": "SCF", "Augsburg": "FCA", "Bayern": "FCB",
         "Dortmund": "BVB", "Leverkusen": "B04", "Leipzig": "RBL", "Frankfurt": "SGE",
         "Hoffenheim": "TSG", "Mainz": "M05", "Werder": "SVW", "Wolfsburg": "WOB",
         "Gladbach": "BMG", "Union Berlin": "FCU", "Köln": "KOE", "Hamburg": "HSV",
         "Heidenheim": "FCH", "St. Pauli": "STP", "Schalke": "S04", "Elversberg": "SVE",
         "Paderborn": "SCP"}
TEAMS = {"RB F1 Team": "Racing Bulls", "Alpine F1 Team": "Alpine",
         "Cadillac F1 Team": "Cadillac"}

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "dashboard-updater"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)

def frame(text, icon, index=None):
    f = {"text": text, "icon": icon}
    if index is not None:
        f["index"] = index
    return f

def standings(kind, key):
    lists = get(f"{F1}/current/{kind}.json?limit=100")["MRData"]["StandingsTable"]["StandingsLists"]
    if not lists or not lists[0][key]:
        return None  # Saison noch ohne Ergebnisse: alte Datei behalten
    return lists[0][key]

def drivers():
    rows = standings("driverstandings", "DriverStandings")
    if rows is None:
        return None
    codes = [r["Driver"].get("code") or r["Driver"]["familyName"][:3].upper() for r in rows]
    frames = [frame("Championship standings", 16131, 0)]
    frames += [frame(c, 44667 + i, i + 1) for i, c in enumerate(codes[:3])]
    rest = "  ".join(f"{i}. {c}" for i, c in enumerate(codes[3:], 4))
    frames.append(frame(rest, None, 4))
    return frames

def teams():
    rows = standings("constructorstandings", "ConstructorStandings")
    if rows is None:
        return None
    icons = [44667, 44668, 44669] + list(range(16883, 16895))
    out = []
    for icon, r in zip(icons, rows):
        name = r["Constructor"]["name"]
        out.append(frame(f"{TEAMS.get(name, name)} {r['points']}", icon))
    return out

def next_race():
    today = dt.datetime.now(TZ).date()
    for season in (today.year, today.year + 1):
        for r in get(f"{F1}/{season}.json?limit=100")["MRData"]["RaceTable"]["Races"]:
            day = dt.date.fromisoformat(r["date"])
            if day >= today:
                if (day - today).days > 45:
                    return None  # lange Pause: "FEB Testing" bleibt stehen
                name = r["raceName"].replace(" Grand Prix", " GP")
                return [frame("Next Race", 16131), frame(day.strftime("%d.%m."), 11564),
                        frame(name, 47820)]
    return None

def short(team):
    for word, code in CLUBS.items():
        if word in team["teamName"]:
            return code
    return team.get("shortName") or team["teamName"][:3].upper()

def is_vfb(team):
    return "VfB Stuttgart" in team["teamName"]

def kickoff(m):
    return dt.datetime.fromisoformat(m["matchDateTimeUTC"].replace("Z", "+00:00")).astimezone(TZ)

def vfb():
    now = dt.datetime.now(TZ)
    season = now.year if now.month >= 7 else now.year - 1
    matches = [m for m in get(f"{LIGA}/getmatchdata/bl1/{season}")
               if is_vfb(m["team1"]) or is_vfb(m["team2"])]
    matches.sort(key=kickoff)
    done = [m for m in matches if m["matchIsFinished"]]
    todo = [m for m in matches if not m["matchIsFinished"] and kickoff(m) > now - dt.timedelta(hours=3)]
    table = get(f"{LIGA}/getbltable/bl1/{season}")
    pos, row = next((i, t) for i, t in enumerate(table, 1) if "VfB Stuttgart" in t["teamName"])
    if not done:
        return None

    last = done[-1]
    res = next((x for x in last["matchResults"] if x["resultTypeID"] == 2), None)
    if res is None:
        raise ValueError("Endergebnis fehlt noch")
    first = f"{short(last['team1'])} {res['pointsTeam1']}:{res['pointsTeam2']} {short(last['team2'])}"
    if todo:
        m = todo[0]
        second = f"{short(m['team1'])} vs. {short(m['team2'])} - {kickoff(m):%d/%m %H:%M}"
    else:
        second = "Saisonpause"
    diff = row["goals"] - row["opponentGoals"]
    return [frame(first, 25824), frame(second, 25824),
            frame(f"Platz {pos} - {row['points']} Pkt", 25824),
            frame(f"{row['won']} / {row['draw']} / {row['lost']}", None),
            frame(f"{row['goals']}:{row['opponentGoals']} {diff:+d}", 44710)]

def main():
    test = os.environ.get("TESTLAUF") == "true"
    os.makedirs("docs", exist_ok=True)
    files = {"F1_championship_standings_drivers.json": drivers,
             "F1_championship_standings_teams.json": teams,
             "F1_championship_nextRace.json": next_race,
             "VFB.json": vfb}
    failed = False
    for name, build in files.items():
        try:
            frames = build()
            if not frames:
                print(f"{name}: keine neuen Daten, bleibt unverändert")
                continue
            content = json.dumps({"frames": frames}, ensure_ascii=False, indent=2)
            if test:
                print(f"--- {name}\n{content}")
            else:
                with open(f"docs/{name}", "w", encoding="utf-8") as f:
                    f.write(content + "\n")
                print(f"{name}: gespeichert")
        except Exception as e:
            failed = True
            print(f"{name}: FEHLER {e!r}")
    sys.exit(1 if failed else 0)

if __name__ == "__main__":
    main()
