"""Puts the animations of all parallel jobs together into one site/ folder with one index.json."""
import datetime as dt
import json
from pathlib import Path

site = Path("site")
items = []
for part in sorted(site.glob("part-*.json")):
    items += json.loads(part.read_text())
    part.unlink()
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
                                 "<p>Daily animations by Freegrass for <a href='https://freegrasss.github.io/asif-charts-demo/weather.html'>ASIF Charts</a>.</p>"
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

# The same for the HYCOM maps: without a new set the old one is carried over, for three days at most.
if not (site / "hycom" / "hycom.json").exists():
    import urllib.request
    base = "https://freegrasss.github.io/asif-gifs/hycom/"
    try:
        old = json.loads(urllib.request.urlopen(base + "hycom.json", timeout=60).read())
        made = dt.datetime.strptime(old["updated"], "%Y-%m-%d %H:%M UTC").replace(tzinfo=dt.timezone.utc)
        if dt.datetime.now(dt.timezone.utc) - made < dt.timedelta(days=3):
            names = {f"{d}/{k}.webp" for k, f in old["fields"].items() for d in f["days"] + f.get("year", [])} | {f"{old['now']}/{k}_s.webp" for k in old["fields"]}
            for name in sorted(names):
                (site / "hycom" / name).parent.mkdir(parents=True, exist_ok=True)
                (site / "hycom" / name).write_bytes(urllib.request.urlopen(base + name, timeout=120).read())
            (site / "hycom" / "hycom.json").write_text(json.dumps(old, indent=1))
            print(f"HYCOM maps of {old['updated']} carried over ({len(names)} files)")
    except Exception as e:
        print(f"no HYCOM maps this time: {e!r}")
size = sum(f.stat().st_size for f in site.rglob("*") if f.is_file()) / 1e6
# A safety catch: GitHub refuses a site above 1000 MB. Above 940 the oldest weeks of the HYCOM year are left out here (they stay in the cache).
hy = site / "hycom" / "hycom.json"
if size > 940 and hy.exists():
    d = json.loads(hy.read_text())
    for k in ("conc", "thick"):
        f = d["fields"].get(k, {})
        for day in [x for x in sorted(f.get("year", [])) if x not in f["days"]]:
            if size <= 940:
                break
            m = site / "hycom" / day / f"{k}.webp"
            if m.exists():
                size -= m.stat().st_size / 1e6
                m.unlink()
            f["year"].remove(day)
    hy.write_text(json.dumps(d, indent=1))
    print("HYCOM: the oldest weeks left out, the site was too large")
print(f"the whole site: {size:.0f} MB (GitHub allows 1000)")
