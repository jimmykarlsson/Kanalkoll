#!/usr/bin/env python3
"""Hämtar IPTV-leverantörens XMLTV-tablå och sparar sportsändningar som epg.json.

Miljövariabler (sätts som hemligheter i GitHub):
  IPTV_HOST, IPTV_USER, IPTV_PASS      första IPTV:n
  IPTV2_HOST, IPTV2_USER, IPTV2_PASS   andra IPTV:n (valfri)
  IPTV_NAME, IPTV2_NAME                etiketter i appen (valfri, standard IPTV 1 / IPTV 2)
  COUNTRIES  landsprefix att spara, t.ex. "SE,UK,US" (valfri)
  DAYS       antal dagar framåt (valfri, standard 8)
"""
import gzip, json, os, re, sys, tempfile, time, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

SOURCES = []
for i, pre in ((1, "IPTV"), (2, "IPTV2")):
    h = os.environ.get(pre + "_HOST", "").strip().rstrip("/")
    if h:
        SOURCES.append({"host": h, "user": os.environ.get(pre + "_USER", ""), "pass": os.environ.get(pre + "_PASS", ""),
                        "name": os.environ.get(pre + "_NAME", "").strip() or f"IPTV {i}"})
COUNTRIES = {c.strip().upper() for c in os.environ.get("COUNTRIES", "SE,UK,US").split(",") if c.strip()}
DAYS = int(os.environ.get("DAYS", "8"))
OUT = sys.argv[2] if len(sys.argv) > 2 else "epg.json"

MATCH = re.compile(r"\S\s+(v|vs\.?|-|–|—|mot)\s+\S", re.I)
SPORTWORD = re.compile(r"fotboll|football|soccer|hockey|nhl|nfl|shl|allsvenskan|superettan|league|liga|cup|pokal|copa|serie a|bundesliga|ligue|premier|uefa|champions|europa|conference|fa cup|carabao|landskamp|kval", re.I)
SPORTCHAN = re.compile(r"sport|fotboll|hockey|football|viaplay|tnt|espn|dazn|bein|eurosport|premier|max sport|tv4 (fotboll|hockey|live)|disney|peacock|paramount|fox|nbc|cbs|usa net|nfl|nhl|ppv|event", re.I)
PREFIX = re.compile(r"^\s*\|?([A-Z]{2,3})\s*[:|]\s*")


def parse_time(s):
    s = s.strip()
    dt = datetime.strptime(s[:14], "%Y%m%d%H%M%S")
    off = s[14:].strip()
    secs = 0
    if re.fullmatch(r"[+-]\d{4}", off):
        secs = (int(off[1:3]) * 3600 + int(off[3:5]) * 60) * (1 if off[0] == "+" else -1)
    return int(dt.replace(tzinfo=timezone.utc).timestamp()) - secs


def download(src, path):
    q = urllib.parse.urlencode({"username": src["user"], "password": src["pass"]})
    url = f"{src['host']}/xmltv.php?{q}"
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
    now = time.time()
    out, names, chans = [], [], []
    if len(sys.argv) > 1 and os.path.exists(sys.argv[1]):
        o, c = collect(sys.argv[1], "IPTV 1", now); out += o; chans += c
        names.append("IPTV 1")
    for i, src in enumerate(SOURCES, 1):
        tmp = os.path.join(tempfile.gettempdir(), f"xmltv{i}.xml")
        try:
            o, c = collect(download(src, tmp), src["name"], now); out += o; chans += c
            names.append(src["name"])
        except Exception as e:
            print(f"{src['name']}: kunde inte hämtas ({type(e).__name__})")
    for spec in [x for x in (os.environ.get("EXTRA_EPG") or DEFAULT_EXTRA).split(";") if "=" in x]:
        cc, url = spec.split("=", 1)
        try:
            o = collect_extra(url.strip(), cc.strip().upper(), now, chans)
            out += o
            print(f"Extra tablå {cc}: {len(o)} sportsändningar")
        except Exception as e:
            print(f"Extra tablå {cc}: kunde inte hämtas ({type(e).__name__})")
    if not names:
        sys.exit("Ingen tablå kunde hämtas.")
    seen = set(); uniq = []
    for x in out:
        k = (x["c"], x["s"], x["t"])
        if k not in seen:
            seen.add(k); uniq.append(x)
    out = uniq
    out.sort(key=lambda x: (x["s"], x["p"], x["c"]))
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"updated": int(now), "countries": sorted(COUNTRIES), "providers": names, "items": out}, f, ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(os.path.dirname(OUT) or ".", "channels.json"), "w", encoding="utf-8") as f:
        json.dump(chans, f, ensure_ascii=False, separators=(",", ":"))
    print(f"Källor: {', '.join(names)}  Sportsändningar: {len(out)}  -> {OUT}")


DEFAULT_EXTRA = "UK=https://epgshare01.online/epgshare01/epg_ripper_UK1.xml.gz;US=https://epgshare01.online/epgshare01/epg_ripper_US_SPORTS1.xml.gz;ES=https://epgshare01.online/epgshare01/epg_ripper_ES1.xml.gz"
QUAL = re.compile(r"\b(uhd|fhd|hd|sd|4k|vip|hevc|h265|h264|raw|backup|1080p?|720p?|50fps|p50)\b", re.I)


def cnorm(n):
    n = PREFIX.sub("", n or "").lower()
    n = re.sub(r"\[[^\]]*\]|\([^)]*\)|\*[^*]*\*", " ", n)
    n = QUAL.sub(" ", n)
    n = re.sub(r"[^a-z0-9]", "", n.encode("ascii", "ignore").decode())
    return n.replace("sports", "sport")


def collect_extra(url, cc, now, chans):
    """Gratis XMLTV (t.ex. epgshare01) med bättre titlar; kopplas till dina IPTV-kanaler via namnet."""
    tmp = os.path.join(tempfile.gettempdir(), "extra_" + cc + ".xml")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Kanalkoll EPG)"})
    with urllib.request.urlopen(req, timeout=300) as r, open(tmp, "wb") as f:
        f.write(r.read())
    mine = {}
    for c in chans:
        if c["cc"] == cc:
            mine.setdefault(cnorm(c["c"]), []).append(c)
    lo, hi = now - 4 * 3600, now + DAYS * 86400
    ids, out = {}, []
    with open_xml(tmp) as f:
        for ev, el in ET.iterparse(f, events=("end",)):
            if el.tag == "channel":
                name = (el.findtext("display-name") or "").strip()
                if SPORTCHAN.search(name) and not re.match(r"(NFL|NBA|NHL|MLB|MLS|NCAA[A-Z]*)\s*[-:]\s", name):
                    ids[el.get("id")] = name
                el.clear()
            elif el.tag == "programme":
                name = ids.get(el.get("channel"))
                if name:
                    try:
                        s, e = parse_time(el.get("start", "")), parse_time(el.get("stop", "") or el.get("start", ""))
                    except ValueError:
                        s = e = 0
                    if lo <= s <= hi:
                        t = (el.findtext("title") or "").strip()
                        d = re.sub(r"<[^>]*>?", " ", el.findtext("desc") or "").strip()
                        if re.match(r"next game|no game|off ?air", t, re.I):
                            el.clear(); continue
                        targets = mine.get(cnorm(name)) or [{"c": f"{cc}: {name}", "p": "Tablå"}]
                        for m in targets:
                            out.append({"c": m["c"], "cc": cc, "p": m["p"], "o": re.sub(r"\s+(HD|UHD|FHD|4K)$", "", name), "s": s, "e": e, "t": t[:140], "d": d[:200]})
                el.clear()
    return out


def collect(src, pname, now):
    lo, hi = now - 4 * 3600, now + DAYS * 86400
    keep_ch, out, seen = {}, [], set()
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
                        d = re.sub(r"<[^>]*>?", " ", el.findtext("desc") or "").strip()
                        cat = " ".join(x.text or "" for x in el.findall("category"))
                        sporty = SPORTWORD.search(" ".join((t, cat, d[:200])))
                        if SPORTCHAN.search(ch[1]) or (sporty and (MATCH.search(t) or MATCH.search(d[:200]))):
                            key = (ch[1], s, t)
                            if key not in seen:
                                seen.add(key)
                                out.append({"c": ch[1], "cc": ch[0], "p": pname, "s": s, "e": e, "t": t[:140], "d": d[:160]})
                el.clear()
    print(f"{pname}: {len(keep_ch)} kanaler, {len(out)} sportsändningar")
    return out, [{"c": n, "cc": cc, "p": pname} for cc, n in keep_ch.values()]


if __name__ == "__main__":
    main()
