#!/usr/bin/env python3
"""Hämtar IPTV-leverantörens XMLTV-tablå och sparar sportsändningar som epg.json.

Miljövariabler (sätts som hemligheter i GitHub):
  IPTV_HOST  t.ex. http://your-iptv-url:port
  IPTV_USER  användarnamn
  IPTV_PASS  lösenord
  COUNTRIES  landsprefix att spara, t.ex. "SE,UK,US" (valfri)
  DAYS       antal dagar framåt (valfri, standard 8)
"""
import gzip, json, os, re, sys, tempfile, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

HOST = os.environ.get("IPTV_HOST", "").rstrip("/")
USER = os.environ.get("IPTV_USER", "")
PASS = os.environ.get("IPTV_PASS", "")
COUNTRIES = {c.strip().upper() for c in os.environ.get("COUNTRIES", "SE,UK,US").split(",") if c.strip()}
DAYS = int(os.environ.get("DAYS", "8"))
OUT = sys.argv[2] if len(sys.argv) > 2 else "epg.json"

MATCH = re.compile(r"\S\s+(v|vs\.?|-|–|—|mot)\s+\S", re.I)
SPORTWORD = re.compile(r"fotboll|football|soccer|hockey|nhl|nfl|shl|allsvenskan|superettan|league|liga|cup|pokal|copa|serie a|bundesliga|ligue|premier|uefa|champions|europa|conference|fa cup|carabao|landskamp|kval", re.I)
PREFIX = re.compile(r"^\s*\|?([A-Z]{2,3})\s*[:|]\s*")


def parse_time(s):
    s = s.strip()
    dt = datetime.strptime(s[:14], "%Y%m%d%H%M%S")
    off = s[14:].strip()
    secs = 0
    if re.fullmatch(r"[+-]\d{4}", off):
        secs = (int(off[1:3]) * 3600 + int(off[3:5]) * 60) * (1 if off[0] == "+" else -1)
    return int(dt.replace(tzinfo=timezone.utc).timestamp()) - secs


def download(path):
    if len(sys.argv) > 1 and os.path.exists(sys.argv[1]):
        return sys.argv[1]
    q = urllib.parse.urlencode({"username": USER, "password": PASS})
    url = f"{HOST}/xmltv.php?{q}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Kanalkoll EPG)"})
    with urllib.request.urlopen(req, timeout=300) as r, open(path, "wb") as f:
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            f.write(b)
    return path


def open_xml(path):
    with open(path, "rb") as f:
        head = f.read(2)
    return gzip.open(path, "rb") if head == b"\x1f\x8b" else open(path, "rb")


def main():
    tmp = os.path.join(tempfile.gettempdir(), "xmltv.xml")
    src = download(tmp)
    now = time.time()
    lo, hi = now - 4 * 3600, now + DAYS * 86400
    chans, keep_ch, out, seen = {}, {}, [], set()
    with open_xml(src) as f:
        for ev, el in ET.iterparse(f, events=("end",)):
            if el.tag == "channel":
                name = (el.findtext("display-name") or el.get("id") or "").strip()
                m = PREFIX.match(name)
                cc = m.group(1).upper() if m else ""
                if cc == "GB":
                    cc = "UK"
                if cc in COUNTRIES:
                    keep_ch[el.get("id")] = (cc, name)
                el.clear()
            elif el.tag == "programme":
                ch = keep_ch.get(el.get("channel"))
                if ch:
                    try:
                        s, e = parse_time(el.get("start", "")), parse_time(el.get("stop", "") or el.get("start", ""))
                    except ValueError:
                        s = e = 0
                    if lo <= s <= hi:
                        t = (el.findtext("title") or "").strip()
                        d = (el.findtext("desc") or "").strip()
                        cat = " ".join(x.text or "" for x in el.findall("category"))
                        if MATCH.search(t) or (SPORTWORD.search(t + " " + cat) and MATCH.search(d[:200])):
                            key = (ch[1], s, t)
                            if key not in seen:
                                seen.add(key)
                                out.append({"c": ch[1], "cc": ch[0], "s": s, "e": e, "t": t[:140], "d": d[:160]})
                el.clear()
    out.sort(key=lambda x: (x["s"], x["c"]))
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"updated": int(now), "countries": sorted(COUNTRIES), "items": out}, f, ensure_ascii=False, separators=(",", ":"))
    print(f"Kanaler: {len(keep_ch)}  Sportsändningar: {len(out)}  -> {OUT}")


if __name__ == "__main__":
    main()
