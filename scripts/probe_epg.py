import gzip, io, re, sys, urllib.request, xml.etree.ElementTree as ET
for url in sys.argv[1:]:
    print("==", url)
    try:
        raw = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=120).read()
    except Exception as e:
        print("FEL", e); continue
    if raw[:2] == b"\x1f\x8b": raw = gzip.decompress(raw)
    print("bytes", len(raw))
    names = {}
    for ev, el in ET.iterparse(io.BytesIO(raw), events=("end",)):
        if el.tag == "channel":
            names[el.get("id")] = el.findtext("display-name") or ""
        elif el.tag == "programme":
            n = names.get(el.get("channel"), el.get("channel"))
            if re.search(r"tnt|sky sports? (main|premier|football|mix)", n, re.I) and el.get("start", "").startswith("20261208") or (re.search(r"tnt", n, re.I) and el.get("start","")[:8] in ("20261209",)):
                print(el.get("start")[:12], n, "|", (el.findtext("title") or "")[:70], "|", (el.findtext("desc") or "")[:90])
            el.clear()
