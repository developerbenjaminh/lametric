import datetime as dt, json, os, re, sys, urllib.request
from zoneinfo import ZoneInfo

F1 = "https://api.jolpi.ca/ergast/f1"
LIGA = "https://api.openligadb.de"
F1_ICS = "https://files-f1.motorsportcalendars.com/f1-calendar_sprint_gp.ics"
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

# Kalendertag -> Icon (aus dem Kurzbefehl)
DAY_ICONS = dict(enumerate(
    [11543, *range(11544, 11550), 11572, *range(11550, 11559), 11542, *range(11559, 11572)], 1))
# GP-Name -> Flaggen-Icon
FLAGS = {"Bahrain": 47820, "Saudi Arabian": 15772, "Australian": 18186, "Azerbaijan": 10071,
         "Miami": 411, "Monaco": 33769, "Spanish": 579, "Canadian": 2051, "Austrian": 2954,
         "British": 307, "Hungarian": 4918, "Belgian": 21553, "Dutch": 4813, "Italian": 2985,
         "Singapore": 15723, "Japanese": 442, "Qatar": 18017, "United States": 411,
         "Mexico City": 772, "Brazilian": 6837, "Las Vegas": 411, "Abu Dhabi": 47734,
         "Emilia Romagna": 2985, "Chinese": 1361, "Barcelona-Catalunya": 6832,
         "Portuguese": 9580, "Turkish": 22289}
# abweichende Namen der API
GP_ALIASES = {"São Paulo": "Brazilian", "Madrid": "Spanish", "Portugal": "Portuguese", "Turkey": "Turkish",
              "Barcelona": "Barcelona-Catalunya"}
MONTHS = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()

def get_text(url):
    req = urllib.request.Request(url, headers={"User-Agent": "dashboard-updater"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8-sig")

def ics_time(params, value):
    if len(value) == 8:  # Termin ohne Uhrzeit
        return dt.datetime.strptime(value, "%Y%m%d").replace(hour=23, minute=59, tzinfo=TZ)
    t = dt.datetime.strptime(value.rstrip("Z"), "%Y%m%dT%H%M%S")
    if value.endswith("Z"):
        return t.replace(tzinfo=dt.timezone.utc)
    zone = re.search(r"TZID=([^;:]+)", params)
    return t.replace(tzinfo=ZoneInfo(zone.group(1).strip('"')) if zone else TZ)

def races():
    """Alle Rennen aus dem Kalender als (Start, GP-Name)."""
    text = re.sub(r"\r?\n[ \t]", "", get_text(F1_ICS))  # umgebrochene Zeilen verbinden
    found = []
    for block in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", text, re.S):
        block = re.sub(r"BEGIN:VALARM.*?END:VALARM", "", block, flags=re.S)
        title = re.search(r"^SUMMARY[^:\r\n]*:(.*?)\r?$", block, re.M)
        start = re.search(r"^DTSTART([^:\r\n]*):([0-9TZ]+)", block, re.M)
        if not title or not start or "STATUS:CANCELLED" in block:
            continue
        title = title.group(1).replace("\\", "")
        if not title.startswith("F1: Grand Prix"):
            continue
        gp = re.search(r"\((.*?)\)", title)
        gp = gp.group(1).replace(" Grand Prix", "").strip() if gp else ""
        found.append((ics_time(*start.groups()), gp))
    if not found:
        raise ValueError("Keine Rennen im Kalender gefunden (Format geändert?)")
    return sorted(found)

def next_race():
    now = dt.datetime.now(TZ)
    month, day_icon, name, flag = "TBD", 16131, "TBD", 16131
    upcoming = [x for x in races() if x[0] > now]
    if upcoming:
        start, gp = upcoming[0]
        day = start.astimezone(TZ)
        month, day_icon = MONTHS[day.month - 1], DAY_ICONS[day.day]
        if gp and gp != "TBD":
            gp = GP_ALIASES.get(gp, gp)
            name, flag = f"{gp} GP", FLAGS.get(gp, 16131)
    return [frame("Next Race", 16131), frame(month, day_icon), frame(name, flag)]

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
