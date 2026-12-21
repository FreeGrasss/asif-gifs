"""Probe: what do the last pictures of the published animations look like? Nothing is fetched from Nullschool."""
import subprocess, sys, pathlib, json
from PIL import Image, ImageFilter
import numpy as np
BASE = "https://freegrasss.github.io/asif-gifs/"
keep = pathlib.Path("/tmp/keep"); keep.mkdir(exist_ok=True)
index = json.loads(subprocess.run(["curl", "-sL", BASE + "index.json"], capture_output=True).stdout)
def measures(p):
    im = Image.open(p).convert("RGB")
    mid = im.crop((im.width // 4, im.height // 5, 3 * im.width // 4, 4 * im.height // 5))
    a = np.asarray(mid).astype(float)
    grey = a.mean(axis=2)
    sat = (a.max(axis=2) - a.min(axis=2)).mean()
    g = mid.convert("L")
    detail = np.abs(np.asarray(g).astype(float) - np.asarray(g.filter(ImageFilter.GaussianBlur(2))).astype(float)).mean()
    return grey.mean(), sat, detail, grey.std()
for item in index["items"]:
    name = item["video"]
    work = pathlib.Path("/tmp/fr"); subprocess.run(["rm", "-rf", str(work)]); work.mkdir()
    subprocess.run(["curl", "-sL", "-o", "/tmp/v.mp4", BASE + name])
    subprocess.run(["ffmpeg", "-loglevel", "error", "-i", "/tmp/v.mp4", str(work / "%04d.png")])
    frames = sorted(work.glob("*.png"))
    if not frames:
        print(name, "no frames"); continue
    ms = [measures(f) for f in frames]
    med = np.median(np.array(ms), axis=0)
    diffs = []
    for k in range(len(frames) - 4, len(frames)):
        a = np.asarray(Image.open(frames[k]).convert("L").resize((260, 160))).astype(float)
        b = np.asarray(Image.open(frames[k - 1]).convert("L").resize((260, 160))).astype(float)
        diffs.append(round(float(np.abs(a - b).mean()), 2))
    print(f"{name[:34]:34s} n={len(frames):3d} usual bright {med[0]:5.1f} sat {med[1]:5.1f} detail {med[2]:4.1f} std {med[3]:5.1f} | last four: "
          + " ; ".join(f"b{m[0]:.0f} s{m[1]:.1f} d{m[2]:.1f} sd{m[3]:.0f}" for m in ms[-4:]) + f" | change from the picture before: {diffs}")
    stem = name.replace(".mp4", "")
    if stem in ("Temperature", "Temperature_and_wind", "Antarctica_sea_level_pressure", "Cloud_water_TCW", "Precipitation_3_hours"):
        for tag, f in (("mid", frames[len(frames) // 2]), ("last3", frames[-3]), ("last1", frames[-1])):
            Image.open(f).convert("RGB").resize((780, 480)).save(keep / f"{stem}_{tag}.jpg", quality=80)
