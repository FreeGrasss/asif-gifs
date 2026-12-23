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

from PIL import Image, ImageChops, ImageFilter, ImageStat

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
    url = url.replace(",1003", f",{round(ZOOM['scale'] * SHARP)}")
    if ZOOM.get("centre"):          # another part of the world, for example Antarctica
        url = url.replace("orthographic=-45.05,89.62,", "orthographic={:.2f},{:.2f},".format(*ZOOM["centre"]))
    if ZOOM.get("projection"):      # another way to flatten the globe: 'stereographic' shows more land around the ocean, without a black edge
        url = url.replace("orthographic=", ZOOM["projection"] + "=")
    WAITS["n"] = 0
    return _goto(self, url, **kw)


# The generator waits twice for every picture: for the page to load, then for the wind lines to draw.
# gifs.json can lengthen the second wait ('anim_wait') for animations where the lines matter.
WAITS = {"n": 0}
_wait = Page.wait_for_timeout


def wait_for_timeout(self, timeout, **kw):
    WAITS["n"] += 1
    if WAITS["n"] == 2 and ZOOM.get("anim_wait"):
        timeout = max(timeout, ZOOM["anim_wait"])
    return _wait(self, timeout, **kw)


Page.wait_for_timeout = wait_for_timeout


Page.goto = goto

# The browser window is SHARP times larger than the generator asks for ('sharp' in gifs.json), with the map and the labels
# enlarged as much: the same view with more pixels, so the wind lines stay fine and clear when a visitor zooms in on the site.
# The generator itself gets the picture back in the size it expects, for the GIF.
from playwright.sync_api import Browser
cfg = json.loads((HERE / os.environ.get("GIFS_CONFIG", "gifs.json")).read_text())
SHARP = float(cfg.get("sharp", 1))
_new_page = Browser.new_page


def new_page(self, **kw):
    size = kw.get("viewport")
    if size:
        kw["viewport"] = {"width": round(size["width"] * SHARP), "height": round(size["height"] * SHARP)}
    return _new_page(self, **kw)


Browser.new_page = new_page

# When the whole globe fits in the picture (zoom 300 or less) it is moved up and a little to the left.
# Nullschool draws the globe in the middle of the browser window, but the generator keeps only the top
# 640 rows from column 80 to 1120 and writes the labels along the bottom: left alone, the globe hangs
# low and to the right and touches the labels. Only the round globe is moved; the labels stay put.
from PIL import ImageDraw
_shot = Page.screenshot
MOVE = (-40, -64)
CROP = (80, 0, 1120, 640)          # the part of the browser window the generator keeps
WIDE = (31, 0, 1169, 640)          # the part for the video on the site: the shape of a screen (16:9), so nothing stays black in full screen
FRAMES = WORK / "frames"


def screenshot(self, **kw):
    if SHARP != 1:
        self.evaluate(f"() => document.querySelectorAll('body > div').forEach(d => {{ if (d.style.zIndex === '9999') d.style.zoom = {SHARP}; }})")
    out = _shot(self, **kw)
    path, scale = kw.get("path"), ZOOM["scale"]
    if not path:
        return out
    try:
        im = Image.open(path).convert("RGB")
        if scale <= 300:
            r = round(scale * SHARP) + 4
            cx, cy = im.width // 2, im.height // 2
            box = (cx - r, cy - r, cx + r, cy + r)
            mask = Image.new("L", (2 * r, 2 * r), 0)
            ImageDraw.Draw(mask).ellipse((0, 0, 2 * r - 1, 2 * r - 1), fill=255)
            globe = im.crop(box)
            im.paste((0, 0, 0), box, mask)
            im.paste(globe, (box[0] + round(MOVE[0] * SHARP), box[1] + round(MOVE[1] * SHARP)), mask)
            im.save(path)
        # Keep a full-quality copy of every frame for the video on the site. The generator shrinks the frames
        # to 780x480 and 256 colours for the GIF (right for the forum) and then deletes them.
        number = "".join(c for c in Path(path).stem if c.isdigit())
        im.crop([round(c * SHARP) for c in WIDE]).save(FRAMES / f"{int(number):03d}.png")
        if SHARP != 1:
            im.resize((round(im.width / SHARP), round(im.height / SHARP)), Image.LANCZOS).save(path)
    except Exception as e:
        print(f"!! could not keep or move {path}: {e}")
    return out


Page.screenshot = screenshot

# GIFS_CONFIG points the test workflow (try-gifs.yml) at test/gifs.json; the daily run uses gifs.json
# Several copies of this script run side by side on GitHub: each takes every PARTS-th animation.
PART, PARTS = int(os.environ.get("PART", "0")), int(os.environ.get("PARTS", "1"))


def colour(path):
    """How much colour the middle of a picture has: 0 for a grey picture, 25 to 100 for a map with its colour layer."""
    r, g, b = Image.open(path).convert("RGB").resize((1040, 640)).crop((260, 128, 780, 512)).split()
    most = ImageChops.lighter(ImageChops.lighter(r, g), b)
    least = ImageChops.darker(ImageChops.darker(r, g), b)
    return ImageStat.Stat(ImageChops.subtract(most, least)).mean[0]


def black_tail(frames):
    """How many pictures at the end are empty. The animations run to the last hour Nullschool is expected to have,
    and when the newest forecast has not arrived yet it has nothing for the last hours: the map is then drawn
    without its colour layer, grey, with 'not available for this date' (every run on 21 Dec 2026: one picture with
    two-hour steps, two or three with one-hour steps). Measured that day: empty pictures have a colour value of
    0.0 to 1.5, real ones 26 to 98. Never more than half of the animation."""
    values = [colour(p) for p in frames]
    usual = sorted(values)[len(values) // 2]
    print(f"colour in the middle of the picture: usual {usual:.1f}, least {min(values):.1f}, last four {' '.join(f'{v:.1f}' for v in values[-4:])}")
    cut = 0
    for v in reversed(values):
        if v < 4 and v < 0.2 * usual:
            cut += 1
        else:
            break
    return cut if cut <= len(values) // 2 else 0


def trim_gif(path, keep):
    """Write the GIF again with only its first 'keep' pictures; the last one keeps the generator's pause at the end."""
    src = Image.open(path)
    pause = None
    pictures, times = [], []
    for k in range(src.n_frames):
        src.seek(k)
        pause = src.info.get("duration", 100)
        if k < keep:
            pictures.append(src.copy())
            times.append(pause)
    times[-1] = max(times[-1], pause or 0)
    pictures[0].save(path, save_all=True, append_images=pictures[1:], duration=times, loop=0)


def thin_gif(path, every):
    """Write the GIF again with only every 'every'-th picture, for the forum: half the pictures, half the size.
    The video on the site keeps them all. The last picture keeps its pause."""
    src = Image.open(path)
    pictures, times, pause = [], [], 100
    for k in range(src.n_frames):
        src.seek(k)
        pause = src.info.get("duration", 100)
        if k % every == 0:
            pictures.append(src.copy())
            times.append(100)
    times[-1] = max(times[-1], pause)
    pictures[0].save(path, save_all=True, append_images=pictures[1:], duration=times, loop=0)
    return len(pictures)


def warm_up():
    """Open Nullschool once and let it settle before the first animation. Without this, the first animation made
    on a fresh GitHub machine comes out washed-out and without wind lines (seen 21 Dec 2026); later ones are fine."""
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=False)
            page = browser.new_page(viewport={"width": 1280, "height": 720})
            _goto(page, "https://earth.nullschool.net/#current/wind/surface/level/overlay=temp/orthographic=-45.05,89.62,900")
            _wait(page, 25000)
            browser.close()
        print("warm-up done")
    except Exception as e:
        print(f"!! warm-up failed: {e}")


if os.environ.get("WARM_UP", "1") == "1":
    warm_up()
index = []
for number, item in enumerate(cfg["gifs"]):
    if number % PARTS != PART:
        continue
    # The generator's own view (zoom 1003) unless gifs.json gives another.
    ZOOM["scale"] = int(item.get("zoom", 1003))
    ZOOM["centre"] = item.get("centre")
    ZOOM["anim_wait"] = item.get("anim_wait", cfg.get("anim_wait"))
    ZOOM["projection"] = item.get("projection")
    keys = [str(k) for k in item["keys"]]
    wind_lines = not (len(keys) >= 6 and keys[1] == "6" and keys[5] == "2")     # custom setting with the lines switched off
    os.chdir(WORK)
    failed = False
    for attempt in (1, 2):
        answers = iter(keys)

        def instant(prompt, valid, answers=answers):
            choice = next(answers)
            print(prompt + choice)
            return choice

        def enter(prompt, max_choice, answers=answers):
            choice = int(next(answers))
            print(prompt + str(choice))
            return choice

        gen.get_menu_choice_instant, gen.get_menu_choice_enter = instant, enter
        shutil.rmtree(FRAMES, ignore_errors=True)
        FRAMES.mkdir()
        before = set(WORK.glob("*.gif"))
        try:
            gen.main()
        except Exception as e:
            print(f"!! {item['name']} failed: {e}")
            failed = True
            break
        # Did Nullschool draw properly? A good picture with wind lines is full of fine detail; the washed-out
        # kind (see warm_up) is smooth. Measured 21 Dec 2026: good 7.9 or more, washed-out 3.5 or less.
        kept = sorted(FRAMES.glob("*.png"))
        if attempt == 1 and wind_lines and kept:
            probe = Image.open(kept[min(len(kept) - 1, int(item.get("now", 24)))]).convert("L").resize((780, 480)).crop((40, 20, 740, 400))
            detail = sum(abs(p - q) for p, q in zip(probe.getdata(), probe.filter(ImageFilter.GaussianBlur(2)).getdata())) / (700 * 380)
            print(f"detail in the picture: {detail:.1f}")
            if detail < 4:                                      # with the larger pictures the lines are finer: good is 6 and more (23 Dec 2026)
                print(f"!! {item['name']} came out washed-out, making it once more")
                for g in set(WORK.glob("*.gif")) - before:
                    g.unlink()
                warm_up()
                continue
        break
    if failed:
        continue
    for g in sorted(set(WORK.glob("*.gif")) - before):
        safe = item["name"].replace(",", "").replace(".", "").replace(":", "").replace(" ", "_")
        out = SITE / f"{safe}.gif"
        shutil.move(str(g), out)
        im = Image.open(out)
        frames = getattr(im, "n_frames", 1)
        now = min(frames - 1, int(item.get("now", 24)))        # the frame that shows the present moment
        fps = float(item.get("video_fps") or round(1000 / max(20, im.info.get("duration", 100)), 2))
        kept = sorted(FRAMES.glob("*.png"))
        sharp = len(kept) == frames                            # every frame was kept in full quality
        if sharp:
            cut = black_tail(kept)
            if cut:
                print(f"!! {item['name']}: the last {cut} pictures are empty (Nullschool has no data there yet), leaving them off")
                trim_gif(out, frames - cut)
                for p in kept[frames - cut:]:
                    p.unlink()
                kept, frames = kept[:frames - cut], frames - cut
                im = Image.open(out)
                now = min(frames - 1, now)
        if sharp:
            still = Image.open(kept[now]).convert("RGB")
        else:
            im.seek(now)
            still = im.convert("RGB")
        still.save(SITE / f"{safe}.jpg", "JPEG", quality=88)
        # A video for the site: it can be paused, stepped and scrubbed. Made from the full-quality frames
        # (1138x640 times SHARP, all colours); from the GIF only if those are missing. The GIF stays for the forum.
        video = ""
        source = ["-framerate", str(fps), "-i", str(FRAMES / "%03d.png")] if sharp else ["-i", str(out)]
        try:
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *source, "-movflags", "+faststart", "-pix_fmt", "yuv420p",
                            "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264", "-preset", "slow", "-crf", str(cfg.get("crf", 21)),
                            str(SITE / f"{safe}.mp4")], check=True)
            video = f"{safe}.mp4"
        except Exception as e:
            print(f"!! no video for {out.name}: {e}")
        # One-hour steps make the video smoother; the forum GIF keeps two-hour steps so it stays small enough to post.
        gif_frames = frames
        every = int(item.get("gif_every", 1))
        if every > 1 and frames > every:
            gif_frames = thin_gif(out, every)
            im = Image.open(out)
        index.append({"order": number, "group": item.get("group", ""), "name": item["name"], "period": g.stem.split(" - ")[0],
                      "file": out.name, "video": video, "still": f"{safe}.jpg", "title": f"{item['name']}: {g.stem.split(' - ')[0]}",
                      "mb": round(out.stat().st_size / 1e6, 1), "frames": frames, "gif_frames": gif_frames, "width": im.width, "height": im.height, "video_width": still.width, "video_height": still.height,
                      "fps": fps if sharp and video else None, "video_mb": round((SITE / video).stat().st_size / 1e6, 1) if video else None,
                      "updated": dt.datetime.utcnow().isoformat(timespec="minutes")})
        print(f"OK {out.name}: {index[-1]['mb']} MB, {frames} frames; video {'from full-quality frames' if sharp else 'from the GIF'}, {index[-1]['video_mb']} MB")

(SITE / f"part-{PART}.json").write_text(json.dumps(index, indent=1))
print(f"{len(index)} animations made in part {PART + 1} of {PARTS}")
sys.exit(0 if index else 1)
