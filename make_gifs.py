"""Runs Freegrass's Nullschool GIF generator without anyone at the keyboard.

The generator itself (nullschool_gif_generator.py) is Freegrass's script, unchanged.
This wrapper answers its menus with the choices in gifs.json (and zooms out where asked), collects the GIFs,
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

# Zoom: the generator always asks Nullschool for the same close view of the Arctic Ocean (scale 1003).
# gifs.json can give a 'zoom' (for the levels high in the atmosphere) and a 'centre' (for Antarctica);
# the address is changed on its way to the browser.
from playwright.sync_api import Page
ZOOM = {"scale": 1003}
_goto = Page.goto


def goto(self, url, **kw):
    url = url.replace(",1003", f",{ZOOM['scale']}")
    if ZOOM.get("centre"):          # another part of the world, for example Antarctica
        url = url.replace("orthographic=-45.05,89.62,", "orthographic={:.2f},{:.2f},".format(*ZOOM["centre"]))
    return _goto(self, url, **kw)


Page.goto = goto

# When the whole globe fits in the picture (zoom 300 or less) it is moved up and a little to the left.
# Nullschool draws the globe in the middle of the browser window, but the generator keeps only the top
# 640 rows from column 80 to 1120 and writes the labels along the bottom: left alone, the globe hangs
# low and to the right and touches the labels. Only the round globe is moved; the labels stay put.
from PIL import ImageDraw
_shot = Page.screenshot
MOVE = (-40, -64)


def screenshot(self, **kw):
    out = _shot(self, **kw)
    path, scale = kw.get("path"), ZOOM["scale"]
    if path and scale <= 300:
        try:
            im = Image.open(path).convert("RGB")
            r = scale + 4
            cx, cy = im.width // 2, im.height // 2
            box = (cx - r, cy - r, cx + r, cy + r)
            mask = Image.new("L", (2 * r, 2 * r), 0)
            ImageDraw.Draw(mask).ellipse((0, 0, 2 * r - 1, 2 * r - 1), fill=255)
            globe = im.crop(box)
            im.paste((0, 0, 0), box, mask)
            im.paste(globe, (box[0] + MOVE[0], box[1] + MOVE[1]), mask)
            im.save(path)
        except Exception as e:
            print(f"!! could not move the globe in {path}: {e}")
    return out


Page.screenshot = screenshot

cfg = json.loads((HERE / "gifs.json").read_text())
# Several copies of this script run side by side on GitHub: each takes every PARTS-th animation.
PART, PARTS = int(os.environ.get("PART", "0")), int(os.environ.get("PARTS", "1"))
index = []
for number, item in enumerate(cfg["gifs"]):
    if number % PARTS != PART:
        continue
    answers = iter(str(k) for k in item["keys"])
    ZOOM["scale"] = int(item.get("zoom", 1003))
    ZOOM["centre"] = item.get("centre")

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
        safe = item["name"].replace(",", "").replace(".", "").replace(":", "").replace(" ", "_")
        out = SITE / f"{safe}.gif"
        shutil.move(str(g), out)
        im = Image.open(out)
        frames = getattr(im, "n_frames", 1)
        im.seek(min(frames - 1, int(item.get("now", 24))))     # the frame that shows the present moment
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
        index.append({"order": number, "group": item.get("group", ""), "name": item["name"], "period": g.stem.split(" - ")[0],
                      "file": out.name, "video": video, "still": f"{safe}.jpg", "title": f"{item['name']}: {g.stem.split(' - ')[0]}",
                      "mb": round(out.stat().st_size / 1e6, 1), "frames": frames, "width": im.width, "height": im.height,
                      "updated": dt.datetime.utcnow().isoformat(timespec="minutes")})
        print(f"OK {out.name}: {index[-1]['mb']} MB, {frames} frames")

(SITE / f"part-{PART}.json").write_text(json.dumps(index, indent=1))
print(f"{len(index)} animations made in part {PART + 1} of {PARTS}")
sys.exit(0 if index else 1)
