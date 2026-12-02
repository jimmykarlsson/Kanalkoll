#!/usr/bin/env python3
"""Hämtar kommande matcher och lag från ESPN:s öppna API och sparar fixtures.json och teams.json."""
import json, re, sys, time, urllib.request
from html.parser import HTMLParser
from zoneinfo import ZoneInfo
from datetime import datetime, timedelta, timezone

API = "https://site.api.espn.com/apis/site/v2/sports/"
LEAGUES = [("eng.1","soccer"),("esp.1","soccer"),("ita.1","soccer"),("ger.1","soccer"),("fra.1","soccer"),
  ("uefa.champions","soccer"),("uefa.europa","soccer"),("uefa.europa.conf","soccer"),("eng.fa","soccer"),
  ("eng.league_cup","soccer"),("esp.copa_del_rey","soccer"),("ger.dfb_pokal","soccer"),("swe.1","soccer"),
  ("swe.2","soccer"),("uefa.nations","soccer"),("uefa.euroq","soccer"),("fifa.friendly","soccer"),
  ("nhl","hockey"),("nfl","football")]
DAYS = 15


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Kanalkoll)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def parse(lg, data):
    out = []
    for e in data.get("events", []):
        c = (e.get("competitions") or [{}])[0]
        cs = c.get("competitors") or []
        h = next((x for x in cs if x.get("homeAway") == "home"), cs[0] if cs else {})
        a = next((x for x in cs if x.get("homeAway") == "away"), cs[1] if len(cs) > 1 else {})
        us = []
        for g in c.get("geoBroadcasts") or []:
            if (g.get("region") or "us") == "us":
                n = (g.get("media") or {}).get("shortName")
                if n and n not in us:
                    us.append(n)
        for b in c.get("broadcasts") or []:
            for n in b.get("names") or []:
                if n not in us:
                    us.append(n)
        st = ((e.get("status") or {}).get("type") or {})
        out.append({"id": e.get("id"), "lg": lg, "t": e.get("date"),
                    "home": {"id": (h.get("team") or {}).get("id"), "name": (h.get("team") or {}).get("displayName", "?")},
                    "away": {"id": (a.get("team") or {}).get("id"), "name": (a.get("team") or {}).get("displayName", "?")},
                    "us": us, "state": st.get("state", "pre"), "detail": st.get("shortDetail", "")})
    return out


SWE = {"SHL": "shl", "HockeyAllsvenskan": "hockeyallsvenskan"}


class Rows(HTMLParser):
    def __init__(self):
        super().__init__(); self.rows, self.row, self.cell = [], None, None
    def handle_starttag(self, tag, a):
        if tag == "tr": self.row = []
        elif tag in ("td", "th") and self.row is not None: self.cell = []
    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None and self.row is not None:
            self.row.append(re.sub(r"\s+", " ", "".join(self.cell)).strip()); self.cell = None
        elif tag == "tr" and self.row is not None:
            self.rows.append(self.row); self.row = None
    def handle_data(self, d):
        if self.cell is not None: self.cell.append(d)


def swehockey(days):
    """Svensk hockey (SHL, HockeyAllsvenskan) från stats.swehockey.se, dag för dag."""
    tz, out = ZoneInfo("Europe/Stockholm"), []
    for day in days[:10]:
        iso = f"{day[:4]}-{day[4:6]}-{day[6:]}"
        req = urllib.request.Request(f"https://stats.swehockey.se/GamesByDate/{iso}/ByTime/90", headers={"User-Agent": "Mozilla/5.0 (Kanalkoll)"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                html = r.read().decode("utf-8", "replace")
        except Exception as e:
            print(f"swehockey {iso}: fel ({type(e).__name__})"); continue
        p = Rows(); p.feed(html); lg = None
        for row in p.rows:
            cells = [c for c in row if c]
            if not cells: continue
            if not re.fullmatch(r"\d{1,2}:\d{2}", cells[0]):
                head = cells[0].split(",")[0].strip()
                lg = SWE.get(head) if len(cells) <= 2 else lg
                if len(cells) <= 2: continue
            if not lg or len(cells) < 2 or not re.fullmatch(r"\d{1,2}:\d{2}", cells[0]): continue
            m = re.match(r"(.+?)\s+-\s+(.+)", cells[1])
            if not m: continue
            hh, mm = map(int, cells[0].split(":"))
            t = datetime(int(day[:4]), int(day[4:6]), int(day[6:]), hh, mm, tzinfo=tz).astimezone(timezone.utc)
            h, a = m.group(1).strip(), m.group(2).strip()
            out.append({"id": f"se-{day}-{h}", "lg": lg, "t": t.strftime("%Y-%m-%dT%H:%MZ"), "home": {"id": "se:" + h, "name": h},
                        "away": {"id": "se:" + a, "name": a}, "us": [], "state": "pre", "detail": ""})
        time.sleep(0.5)
    print(f"Svensk hockey: {len(out)} matcher")
    return out


def main():
    now = datetime.now(timezone.utc)
    days = [(now + timedelta(days=i)).strftime("%Y%m%d") for i in range(DAYS)]
    events, teams, ok, seen = [], {}, 0, set()
    for lg, sport in LEAGUES:
        got, err = 0, ""
        for day in days:
            try:
                for e in parse(lg, get(f"{API}{sport}/{lg}/scoreboard?dates={day}")):
                    if e["id"] not in seen:
                        seen.add(e["id"]); events.append(e); got += 1
            except Exception as e:
                err = f"{type(e).__name__} {getattr(e, 'code', '')}"
            time.sleep(0.1)
        ok += 1 if got or not err else 0
        print(f"{lg}: {got} matcher" + (f" (fel: {err})" if err else ""))
        try:
            d = get(f"{API}{sport}/{lg}/teams?limit=500")
            ts = [(x.get("team") or x) for x in (((d.get("sports") or [{}])[0].get("leagues") or [{}])[0].get("teams") or [])]
            teams[lg] = sorted(({"id": t.get("id"), "name": t.get("displayName")} for t in ts if t.get("id")), key=lambda t: t["name"] or "")
        except Exception as e:
            print(f"{lg}: lag misslyckades ({type(e).__name__})")
        time.sleep(0.3)
    try:
        events += swehockey(days)
    except Exception as e:
        print(f"Svensk hockey misslyckades ({type(e).__name__})")
    if not ok:
        sys.exit("Inga matcher kunde hämtas.")
    with open("fixtures.json", "w", encoding="utf-8") as f:
        json.dump({"updated": int(time.time()), "leagues": ok, "events": events}, f, ensure_ascii=False, separators=(",", ":"))
    with open("teams.json", "w", encoding="utf-8") as f:
        json.dump(teams, f, ensure_ascii=False, separators=(",", ":"))
    print(f"Ligor: {ok}/{len(LEAGUES)}  Matcher: {len(events)}  Lag: {sum(map(len, teams.values()))}")


if __name__ == "__main__":
    main()
