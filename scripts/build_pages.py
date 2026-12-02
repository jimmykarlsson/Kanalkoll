#!/usr/bin/env python3
"""Bygger profilsidor (t.ex. /pappa/) från index.html och profiles/<namn>.json."""
import json, os, glob, html

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
src = open(os.path.join(root, "index.html"), encoding="utf-8").read()
for path in glob.glob(os.path.join(root, "profiles", "*.json")):
    name = os.path.splitext(os.path.basename(path))[0]
    preset = json.load(open(path, encoding="utf-8"))
    nums = {}
    for k, v in (preset.get("numbers") or {}).items():
        nums["".join(ch for ch in k.lower() if ch.isalnum())] = v
    preset["numbers"] = nums
    inject = '<base href="../">\n<script>window.PROFILE=%s;window.PRESET=%s;</script>\n' % (
        json.dumps(name), json.dumps(preset, ensure_ascii=False).replace("</", "<\\/"))
    page = src.replace("<head>", "<head>\n" + inject, 1)
    title = html.escape(preset.get("title", name))
    page = page.replace("<title>Kanalkoll – matcher och kanaler</title>", f"<title>{title}</title>", 1)
    os.makedirs(os.path.join(root, name), exist_ok=True)
    open(os.path.join(root, name, "index.html"), "w", encoding="utf-8").write(page)
    print("Byggde", name + "/index.html")
