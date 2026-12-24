"""Puts the pictures (pictures.py) and the forecast (forecast.py) together in site/. What failed this time stays as it was."""
import datetime as dt, json, subprocess, sys, urllib.request
from pathlib import Path

site, BASE = Path("site"), "https://freegrasss.github.io/asif-gifs/"; site.mkdir(exist_ok=True)
if not any(site.iterdir()): raise SystemExit("nothing new: the site stays as it is")
for name in ("header.jpg", "weather.jpg", "weather.json"):
    if not (site / name).exists():
        try: (site / name).write_bytes(urllib.request.urlopen(BASE + name, timeout=60).read()); print("kept from last time:", name)
        except Exception as e: print(f"no {name}: {e!r}")
if (site / "weather.jpg").exists():
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pillow"], check=True)
    from PIL import Image
    im = Image.open(site / "weather.jpg").convert("RGB"); im.thumbnail((480, 480)); im.save(site / "weather-small.jpg", quality=82)
(site / "index.html").write_text("<!DOCTYPE html><meta charset='utf-8'><title>ASIF Charts: the forecast</title><p>The weather films are gone. The <a href='https://freegrasss.github.io/asif-charts-demo/weather.html'>weather map of ASIF Charts</a> does all they did, and more. You can make a GIF there of any place and any period.</p>")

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

size = sum(f.stat().st_size for f in site.rglob("*") if f.is_file()) / 1e6
print(f"the whole site: {size:.0f} MB (GitHub allows 1000)")
