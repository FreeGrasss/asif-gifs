"""Puts the animations of all parallel jobs together into one site/ folder with one index.json."""
import datetime as dt
import json
from pathlib import Path

site = Path("site")
items = []
for part in sorted(site.glob("part-*.json")):
    items += json.loads(part.read_text())
    part.unlink()
# a view that failed this time keeps its last films, unless they are more than a day and a half old
import urllib.parse, urllib.request
BASE = "https://freegrasss.github.io/asif-gifs/"
if items:
    try:
        have = {i["order"] for i in items}
        for i in json.loads(urllib.request.urlopen(BASE + "index.json", timeout=60).read())["items"]:
            made = dt.datetime.fromisoformat(i["updated"]).replace(tzinfo=dt.timezone.utc)
            if i.get("video_height") == 900 and not i["name"].startswith("Leads") and i["order"] not in have and dt.datetime.now(dt.timezone.utc) - made < dt.timedelta(hours=36):
                for k in ("file", "video", "still"): (site / i[k]).write_bytes(urllib.request.urlopen(BASE + urllib.parse.quote(i[k]), timeout=180).read())
                items.append(i); print("carried over:", i["name"])
    except Exception as e:
        print(f"nothing carried over: {e!r}")
    try:                                                     # the picture behind the title of the site
        if not (site / "header.jpg").exists(): (site / "header.jpg").write_bytes(urllib.request.urlopen(BASE + "header.jpg", timeout=60).read())
    except Exception as e:
        print(f"no header picture: {e!r}")
if not items:
    raise SystemExit("No animations were made: keeping the site as it is.")
items.sort(key=lambda i: i["order"])
# small previews for the front page of ASIF Charts (about 15 KB instead of 200 KB)
try:
    import subprocess, sys
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pillow"], check=True)
    from PIL import Image
    (site / "thumbs").mkdir(exist_ok=True)
    for i in items:
        if i.get("still") and (site / i["still"]).exists():
            im = Image.open(site / i["still"]).convert("RGB"); im.thumbnail((320, 320)); im.save(site / "thumbs" / i["still"], quality=80)
            i["thumb"] = "thumbs/" + i["still"]
except Exception as e:
    print(f"no previews this time: {e!r}")
(site / "index.json").write_text(json.dumps({"updated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
                                             "items": items}, indent=1))
(site / "index.html").write_text("<!DOCTYPE html><meta charset='utf-8'><title>ASIF animations</title>"
                                 "<p>Daily animations of <a href='https://freegrasss.github.io/asif-charts-demo/weather.html'>ASIF Charts</a>.</p>"
                                 + "".join(f"<p><a href='{i['file']}'>{i['title']}</a> ({i['mb']} MB)</p>" for i in items))
print(f"{len(items)} animations, {sum(i['mb'] for i in items):.0f} MB of GIFs")

# The forecast maps come from their own job (forecast.py). If it failed this time, the last maps are carried over
# from the published site, unless they are more than a day and a half old: an old forecast is worse than none.
if not (site / "forecast.json").exists():
    import urllib.request
    base = "https://freegrasss.github.io/asif-gifs/"
    try:
        old = json.loads(urllib.request.urlopen(base + "forecast.json", timeout=60).read())
        made = dt.datetime.strptime(old["updated"], "%Y-%m-%d %H:%M UTC").replace(tzinfo=dt.timezone.utc)
        if dt.datetime.now(dt.timezone.utc) - made < dt.timedelta(hours=36):
            (site / "forecast").mkdir(exist_ok=True)
            names = [i[k] for i in old["items"] for k in ("video", "still")] + [f["file"] for f in old["stills"]]
            for name in names:
                (site / name).write_bytes(urllib.request.urlopen(base + name, timeout=120).read())
            try:                                             # the same temperatures as numbers, for the charts in the pages
                (site / "forecast" / "places.json").write_bytes(urllib.request.urlopen(base + "forecast/places.json", timeout=60).read())
            except Exception:
                pass
            (site / "forecast.json").write_text(json.dumps(old, indent=1))
            print(f"forecast maps of {old['updated']} carried over ({len(names)} files)")
        else:
            print("no new forecast maps, and the old ones are too old to keep")
    except Exception as e:
        print(f"no forecast maps this time: {e!r}")

# The globe: a part that failed keeps its last pictures, for a day and a half (the gases four days: flow/globe.py looks after those itself too).
for part, sets, hours in (("weather", ("", "j", "p", "r"), 36), ("air", None, 96)):
    if (site / "globe" / f"{part}.json").exists(): continue
    try:
        old = json.loads(urllib.request.urlopen(BASE + f"globe/{part}.json", timeout=60).read()); made = dt.datetime.fromisoformat(old["run"].replace("Z", "+00:00"))
        if dt.datetime.now(dt.timezone.utc) - made > dt.timedelta(hours=hours): continue
        (site / "globe").mkdir(exist_ok=True)
        for _, n in old["frames"]:
            for name in ([n + k for k in sets] if sets else [g + n for g in old["gas"]]): (site / "globe" / (name + ".webp")).write_bytes(urllib.request.urlopen(BASE + f"globe/{name}.webp", timeout=60).read())
        if part == "weather": (site / "globe" / "ice.webp").write_bytes(urllib.request.urlopen(BASE + "globe/ice.webp", timeout=60).read())
        (site / "globe" / f"{part}.json").write_text(json.dumps(old)); print("the globe: carried over", part)
    except Exception as e:
        print(f"the globe: no {part} this time: {e!r}")

size = sum(f.stat().st_size for f in site.rglob("*") if f.is_file()) / 1e6
print(f"the whole site: {size:.0f} MB (GitHub allows 1000)")
