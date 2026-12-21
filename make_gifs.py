"""Runs Freegrass's Nullschool GIF generator without anyone at the keyboard.

The generator itself (nullschool_gif_generator.py) is Freegrass's script, unchanged.
This wrapper answers its menus with the choices in gifs.json, collects the GIFs,
makes a still image of each and writes index.json. Everything ends up in site/,
which the workflow publishes; nothing is kept in git history.
"""
import datetime as dt
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
SITE, WORK = HERE / "site", HERE / "work"
for d in (SITE, WORK):
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir()

spec = importlib.util.spec_from_file_location("generator", HERE / "nullschool_gif_generator.py")
gen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gen)

cfg = json.loads((HERE / "gifs.json").read_text())
index = []
for item in cfg["gifs"]:
    answers = iter(str(k) for k in item["keys"])

    def instant(prompt, valid, answers=answers):
        choice = next(answers)
        print(prompt + choice)
        return choice

    def enter(prompt, max_choice, answers=answers):
        choice = int(next(answers))
        print(prompt + str(choice))
        return choice

    gen.get_menu_choice_instant, gen.get_menu_choice_enter = instant, enter
    os.chdir(WORK)
    before = set(WORK.glob("*.gif"))
    try:
        gen.main()
    except Exception as e:
        print(f"!! {item['name']} failed: {e}")
        continue
    for g in sorted(set(WORK.glob("*.gif")) - before):
        safe = item["name"].replace(",", "").replace(" ", "_")
        out = SITE / f"{safe}.gif"
        shutil.move(str(g), out)
        im = Image.open(out)
        frames = getattr(im, "n_frames", 1)
        im.seek(min(frames - 1, 24))          # around "now" in a 'last 2 days + next 5' run with 2-hour steps
        still = im.convert("RGB")
        still.save(SITE / f"{safe}.jpg", "JPEG", quality=88)
        # A video copy for the site: same frames, but it can be paused, stepped and scrubbed. The GIF stays for the forum.
        video = ""
        try:
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(out), "-movflags", "+faststart", "-pix_fmt", "yuv420p",
                            "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264", "-preset", "slow", "-crf", "17",
                            str(SITE / f"{safe}.mp4")], check=True)
            video = f"{safe}.mp4"
        except Exception as e:
            print(f"!! no video for {out.name}: {e}")
        index.append({"file": out.name, "video": video, "still": f"{safe}.jpg", "title": f"{item['name']}: {g.stem.split(' - ')[0]}",
                      "mb": round(out.stat().st_size / 1e6, 1), "frames": frames, "width": im.width, "height": im.height,
                      "updated": dt.datetime.utcnow().isoformat(timespec="minutes")})
        print(f"OK {out.name}: {index[-1]['mb']} MB, {frames} frames")

(SITE / "index.json").write_text(json.dumps({"updated": dt.datetime.utcnow().isoformat(timespec="minutes") + " UTC",
                                             "items": index}, indent=1))
(SITE / "index.html").write_text("<!DOCTYPE html><meta charset='utf-8'><title>ASIF animations</title>"
                                 "<p>Daily animations by Freegrass for <a href='https://freegrasss.github.io/asif-charts-demo/videos.html'>ASIF Charts</a>.</p>"
                                 + "".join(f"<p><a href='{i['file']}'>{i['title']}</a> ({i['mb']} MB)</p>" for i in index))
print(f"{len(index)} animations made")
sys.exit(0 if index else 1)
