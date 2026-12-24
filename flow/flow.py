#!/usr/bin/env python3
"""The weather animations of ASIF Charts, made from the numbers themselves: the last two days and the next five. They took the place of Freegrass's Nullschool
screenshots on 23 December 2026 (his size, his view and his labels for the GIFs of the forum).

Weather: NOAA GFS (public domain), a quarter of a degree, every three hours, from NOAA's open copy on Amazon; the past from the first hours of the earlier runs.
Ice: the maps of the US Navy's model that the repository asif-hycom makes. Between two moments the air is worked out in between, and the lines are bits of air
that really travel with the wind, at the speed of the clock in the picture: they flow on from picture to picture, and are not drawn anew each time.

  python3 flow.py arctic|north|south|ice|southsky|southice [film ...]     writes site/<name>.mp4 (site), .gif (forum), .jpg (still) and site/part-<view>.json for merge_parts.py
  add "past": the last thirty days, a picture an hour (the repository asif-past runs this once a day); "data": the fields and ice maps of the last run are used again (work_flow/), to try the drawing; "short": two days only"""
import ctypes, datetime as dt, io, json, math, subprocess, sys, tempfile, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import cairocffi as cairo
import contourpy
import numpy as np

HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE.parent)); OUT, WORK, TMP = Path("site"), Path("work_flow"), Path(tempfile.mkdtemp())
OUT.mkdir(exist_ok=True); WORK.mkdir(exist_ok=True)
subprocess.run(["gcc", "-O3", "-march=native", "-ffast-math", "-shared", "-fPIC", "-o", str(TMP / "flow.so"), str(HERE / "flow.c"), "-lm"], check=True); C = ctypes.CDLL(str(TMP / "flow.so"))
F, U, I, f = np.ctypeslib.ndpointer(np.float32, flags="C"), np.ctypeslib.ndpointer(np.uint8, flags="C"), ctypes.c_int, ctypes.c_float
C.paint.argtypes = [U, I, I, F, I, I, U, I, f, f]; C.seed.argtypes = [F, I, I, I, f]; C.step.argtypes = [F, I, I, F, I, F, F, I, I, f, f, f, f, f]
C.ice.argtypes = [U, I, U, U, f, U, U, U, I]; C.tint.argtypes = [U, F, I, U, f]; C.floor_leads.argtypes = [U, I, U, U, U, f, f, f, U]

W, H, VH, GW, GH = 1600, 984, 900, 400, 246              # the picture in the shape of the GIF; the video is cut out of the middle, VH high; and the grid of the numbers
GIF, FPS, PER = (780, 480), 24, 3                        # pictures a second, pictures an hour: eight hours a second. The GIF has one picture every two hours, ten a second
BACK, AHEAD = 48, 24 if "short" in sys.argv else 120
# "past": the last thirty days instead of the forecast (Freegrass, 24 December 2026), a picture an hour. The lines then move at a third of the clock, as many pixels
# a picture as in the forecast: three times as fast nobody can follow them
PAST = "past" in sys.argv; LINE = PER
if PAST: BACK, AHEAD, PER, FPS = 720, 0, 1, 20
# "days=10": fewer days back, and then a GIF with a picture every three hours instead of twelve: with twelve it jumps (Freegrass, 25 December 2026: "terrible")
DAYS = next((int(a[5:]) for a in sys.argv if a.startswith("days=")), 0)
if PAST and DAYS: BACK = 24 * DAYS
R = 6371.0 * (1 + math.sin(math.radians(70)))
VIEWS = {"arctic": (1, 6.9, (150, -330)), "north": (1, 15.4, (0, 0)), "south": (-1, 9.4, (0, 0)), "ice": (1, 4.7, (60, -40)), "southsky": (-1, 15.4, (0, 0)), "southice": (-1, 6.5, (0, 0))}      # pole, km per pixel, middle of the picture in km from the Pole
VIEW = next(a for a in sys.argv[1:] if a in VIEWS); POLE, KM, MID = VIEWS[VIEW]; SKY = VIEW in ("north", "southsky")
hexes = lambda s: [(v, [int(c[i:i + 2], 16) for i in (1, 3, 5)]) for v, c in s]
TEMP = [(-50, "#f2d6f5"), (-42, "#b98ad8"), (-34, "#6d4bb0"), (-27, "#3a3f9e"), (-20, "#2a63b8"), (-13, "#2f8fc9"), (-7, "#57b9cf"), (-2, "#a4dcd6"), (0, "#dff0dc"), (.01, "#f3e8a6"), (4, "#efc45c"), (9, "#e5923b"), (15, "#d1572f"), (22, "#9c2430"), (30, "#5a0f2a")]
WIND = ["#0b2036", "#12456a", "#1a7a86", "#4fae6a", "#e3d24f", "#ee8a34", "#d6362f", "#8f1a78", "#f0c8f0"]
wet = lambda v: math.log1p(v / .1)                       # snow below zero, rain above it, on a scale that shows a little as well as a lot
RAIN = [(-wet(8), "#ffffff"), (-wet(3), "#dbe6ff"), (-wet(1.2), "#9fb8f2"), (-wet(.4), "#6485c8"), (-wet(.1), "#3a5a86"), (0, "#1d3444"), (wet(.1), "#2a5f55"), (wet(.4), "#2f9160"), (wet(1.2), "#7cc653"), (wet(3), "#f2dc4e"), (wet(8), "#ea5b2a")]
over = lambda c, v: list(zip(v, c)); S = "surface wind"
#       name on the site; label in the picture; the field (see FIELDS), its colours, ticks on the scale and unit; which wind; pressure lines and letters
ALL = {"arctic": {
    "temp_wind": dict(name="Temperature and wind", label="Wind + Temperature @ Surface", of="t", ramp=TEMP, ticks=[-40, -30, -20, -10, 0, 10, 20], unit="°C", press=1),
    "wind": dict(name="Wind", label="Wind @ Surface", of="speed", ramp=over(WIND, [0, 5, 9, 13, 17, 21, 26, 32, 40]), ticks=[0, 5, 10, 15, 20, 25, 30], unit="m/s", press=1),
    "pressure": dict(name="Sea level pressure", label="Wind @ Surface + Sea Level Pressure", of="p", ramp=[(950, "#3b0f4f"), (965, "#7a1f6a"), (978, "#b8456b"), (990, "#e08a6d"), (1002, "#f0d6b0"), (1013, "#f3f1e6"), (1022, "#b5d6dc"), (1032, "#5f9fc6"), (1044, "#2c5a9c"), (1060, "#14295c")], ticks=[960, 980, 1000, 1020, 1040], unit="hPa", press=1, line=(40, 60, 90)),
    "precip": dict(name="Snow and rain", label="Wind @ Surface + Snow and Rain", of="wet", ramp=RAIN, marks=[(-wet(3), "3"), (-wet(1), "1"), (-wet(.3), "0.3"), (0, "0"), (wet(.3), "0.3"), (wet(1), "1"), (wet(3), "3")], unit="mm an hour: snow | rain", press=1),
    "moist": dict(name="Water vapour", label="Wind @ Surface + Water Vapour", of="pwat", ramp=[(0, "#4a3420"), (2, "#7d5b35"), (4, "#b08d5b"), (7, "#d9c79c"), (10, "#a9d3bd"), (15, "#4fa9ae"), (22, "#2a6da8"), (32, "#3b3a9a"), (45, "#8a2a94"), (60, "#e2477f")], ticks=[0, 5, 10, 20, 30, 40, 50], unit="mm of water in the air", press=1),
    "t850": dict(name="Temperature at 1.5 km (850 hPa)", label="Wind + Temperature @ 850hPa", of="t850", ramp=TEMP, ticks=[-40, -30, -20, -10, 0, 10, 20], unit="°C", wind="850", group="Higher up")}, "north": {
    "jet": dict(name="Jet stream (250 hPa, about 10 km)", label="Wind @ 250hPa", of="speed", ramp=over(WIND, [0, 12, 22, 32, 42, 52, 64, 78, 95]), ticks=[0, 20, 40, 60, 80], unit="m/s", wind="250", group="Higher up"),
    "z500": dict(name="Wind at 5.5 km (500 hPa)", label="Wind + Height @ 500hPa", of="z500", ramp=[(474, "#3b0a57"), (490, "#6a2aa8"), (504, "#3b4fc4"), (518, "#2b86d6"), (530, "#36b6c4"), (542, "#7fd09a"), (552, "#dfe58a"), (564, "#f3b04a"), (576, "#dd5a33"), (590, "#8f1430")], ticks=[480, 500, 520, 540, 560, 580], unit="height, decametres", wind="500", lines=("z500", range(468, 601, 6)), group="Higher up"),
    "w70": dict(name="Lower vortex, wind at 70 hPa (about 18 km)", label="Wind @ 70hPa", of="speed", ramp=over(WIND, [0, 7, 14, 21, 28, 35, 43, 52, 65]), ticks=[0, 10, 20, 30, 40, 50], unit="m/s", wind="70", group="Polar vortex"),
    "w10": dict(name="Polar vortex, wind at 10 hPa (about 30 km)", label="Wind @ 10hPa", of="speed", ramp=over(WIND, [0, 15, 30, 45, 60, 75, 90, 110, 135]), ticks=[0, 25, 50, 75, 100, 125], unit="m/s", wind="10", group="Polar vortex"),
    "t10": dict(name="Polar vortex, temperature at 10 hPa", label="Wind + Temperature @ 10hPa", of="t10", ramp=[(-90, "#f0e2ff"), (-82, "#a48ae0"), (-74, "#5546b4"), (-66, "#2b5fb8"), (-58, "#2f94c4"), (-50, "#66bfb9"), (-42, "#cfe3a8"), (-32, "#f0bd58"), (-20, "#dc6a34"), (-5, "#8f1f33")], ticks=[-80, -65, -50, -35, -20], unit="°C", wind="10", group="Polar vortex")}, "south": {
    "temp_wind": dict(name="Antarctica: temperature and wind", label="Wind + Temperature @ Surface", of="t", ramp=TEMP, ticks=[-40, -30, -20, -10, 0, 10, 20], unit="°C", press=1, group="Antarctica"),
    "wind": dict(name="Antarctica: wind", label="Wind @ Surface", of="speed", ramp=over(WIND, [0, 5, 9, 13, 17, 21, 26, 32, 40]), ticks=[0, 5, 10, 15, 20, 25, 30], unit="m/s", press=1, group="Antarctica"),
    "pressure": dict(name="Antarctica: sea level pressure", label="Wind @ Surface + Sea Level Pressure", of="p", ramp=[(930, "#2a0a3c"), (950, "#5c1a66"), (965, "#a03a6e"), (978, "#d8776a"), (990, "#efc79b"), (1002, "#f5eedb"), (1012, "#cfe2e0"), (1022, "#74aecb"), (1035, "#2c5a9c")], ticks=[940, 960, 980, 1000, 1020], unit="hPa", press=1, group="Antarctica", line=(40, 60, 90))}, "ice": {
    "ice_wind": dict(name="Ice thickness and wind", label="Wind + Ice Thickness", hycom="thick", pal="gofs", at=[0, .25, .5, .75, 1, 1.25, 1.5, 2, 2.5, 3, 4, 5], ticks=[0, .5, 1, 1.5, 2.5, 4], unit="metres of ice", press=1, group="Ice and weather")}}
# Antarctica has the same films as the Arctic (Freegrass, 24 December 2026). The new ones have a GIF with a picture every three hours, for the room on GitHub Pages
SOUTH = lambda view, *keys: {k: {**ALL[view][k], "name": "Antarctica: " + ALL[view][k]["name"][0].lower() + ALL[view][k]["name"][1:], "gif": 3} for k in keys}
ALL["south"].update(SOUTH("arctic", "precip", "moist", "t850")); ALL["southsky"] = SOUTH("north", *ALL["north"]); ALL["southice"] = SOUTH("ice", "ice_wind"); ALL["southice"]["ice_wind"]["hycom"] = "S_thick"
for o in ALL["south"].values(): o["group"] = "Higher up" if "850" in o.get("wind", "") else "At the surface"
FILMS = ALL[VIEW]
# what is read of GFS: our name: (name, level)
NEED = {"t": ("TMP", "2 m above ground"), "u": ("UGRD", "10 m above ground"), "w": ("VGRD", "10 m above ground"), "p": ("PRMSL", "mean sea level"), "ice": ("ICEC", "surface")}
MORE = {"arctic": {"wet": ("PRATE", "surface"), "pwat": ("PWAT", "entire atmosphere (considered as a single layer)"), "t850": ("TMP", "850 mb"), "u850": ("UGRD", "850 mb"), "w850": ("VGRD", "850 mb")},
        "north": {"z500": ("HGT", "500 mb"), "t10": ("TMP", "10 mb"), **{f"{a}{l}": (n, f"{l} mb") for l in (250, 500, 70, 10) for a, n in (("u", "UGRD"), ("w", "VGRD"))}}}.get({"south": "arctic", "southsky": "north"}.get(VIEW, VIEW), {})
NEED = {k: v for k, v in NEED.items() if not SKY or k == "ice"} | MORE; UA = {"User-Agent": "ASIF Charts (forum.arctic-sea-ice.net companion site)"}


def place(lat, lon):
    r, a = R * np.tan(np.radians((90 - POLE * np.asarray(lat, float)) / 2)), np.radians(np.asarray(lon, float) + (45 if POLE > 0 else 0))
    return (r * np.sin(a) - MID[0]) / KM + W / 2, (POLE * r * np.cos(a) + MID[1]) / KM + H / 2


gx, gy = np.meshgrid((np.arange(GW) + .5) * W / GW, (np.arange(GH) + .5) * H / GH); X, Y = (gx - W / 2) * KM + MID[0], (gy - H / 2) * KM - MID[1]
LAT, ANG = POLE * (90 - 2 * np.degrees(np.arctan(np.hypot(X, Y) / R))), np.arctan2(X, POLE * Y); LON = np.degrees(ANG) - (45 if POLE > 0 else 0); SCALE = (1 + math.sin(math.radians(70))) / (1 + np.abs(np.sin(np.radians(LAT))) * np.sign(POLE * LAT))


def on_map(v):
    d = 180. / (v.shape[0] - 1); fi, fj = np.clip((90 - LAT) / d, 0, v.shape[0] - 1.001), (LON / d) % v.shape[1]; i, j = fi.astype(int), fj.astype(int); a, b = fi - i, fj - j; k = (j + 1) % v.shape[1]; j %= v.shape[1]
    return ((v[i, j] * (1 - b) + v[i, k] * b) * (1 - a) + (v[i + 1, j] * (1 - b) + v[i + 1, k] * b) * a).astype(np.float32)


def turned(u, w):
    """East and north wind turned into right and down on the map."""
    c, s = np.cos(ANG), np.sin(ANG)
    return ((u * c - w * s, -u * s - w * c) if POLE > 0 else (u * c + w * s, u * s - w * c))


def load():
    """[(hour from now, {field: array})], the moment of hour 0."""
    keep = WORK / f"{VIEW}.npz"
    if "data" in sys.argv:
        z = np.load(keep); return [(int(h), {q: z[q][i].astype(np.float32) for q in z.files if q not in ("h", "zero")}) for i, h in enumerate(z["h"]) if h <= AHEAD], dt.datetime.fromisoformat(str(z["zero"]))
    import eccodes
    import forecast as fc
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None, minute=0, second=0, microsecond=0); url = lambda r, s: f"https://noaa-gfs-bdp-pds.s3.amazonaws.com/gfs.{r:%Y%m%d}/{r:%H}/atmos/gfs.t{r:%H}z.pgrb2.0p25.f{s:03d}"
    run = now.replace(hour=now.hour // 6 * 6)
    for _ in range(6):
        try: fc.fetch(url(run, 132) + ".idx", tries=1, t=30); break
        except Exception: run -= dt.timedelta(hours=6)
    zero = now.replace(hour=now.hour // 3 * 3); want = {v: k for k, v in NEED.items()}

    def one(h):
        t = zero + dt.timedelta(hours=h); r = run if t > run else (t - dt.timedelta(hours=3)); r = r.replace(hour=r.hour // 6 * 6); s = int((t - r).total_seconds() // 3600)          # never hour 0 of a run: it has no snow and rain
        rows = [l.split(":") for l in fc.fetch(url(r, s) + ".idx").decode().splitlines()]; got = {}
        for i, q in enumerate(rows):
            k = want.get((q[3], q[4]))
            if not k or k in got or " ave " in q[5] or "acc" in q[5]: continue
            a = int(q[1]); b = int(rows[i + 1][1]) if i + 1 < len(rows) else a + 4000000; gid = eccodes.codes_new_from_message(fc.fetch(url(r, s), a, b - a)); v = eccodes.codes_get_values(gid).reshape(721, 1440); miss = eccodes.codes_get(gid, "missingValue"); got[k] = on_map(np.where(v == miss, 0, v)); eccodes.codes_release(gid)
        o = {"ice": got["ice"]}
        for l in ("", "850", "250", "500", "70", "10"):
            if "u" + l in got: a, b = turned(got["u" + l], got["w" + l]); o["u" + l], o["v" + l] = a.astype(np.float32), b.astype(np.float32)
        for k in ("t", "t850", "t10"):
            if k in got: o[k] = got[k] - 273.15
        if "p" in got: o["p"] = got["p"] / 100
        if "z500" in got: o["z500"] = got["z500"] / 10
        if "pwat" in got: o["pwat"] = got["pwat"]
        if "wet" in got: o["wet"] = (np.log1p(got["wet"] * 3600 / .1) * np.where(o["t"] < .7, -1, 1)).astype(np.float32)
        return h, o
    with ThreadPoolExecutor(6) as pool: out = sorted(pool.map(one, range(-BACK, AHEAD + 1, 3)), key=lambda q: q[0])
    np.savez(keep, h=[q[0] for q in out], zero=zero.isoformat(), **{q: np.stack([x[1][q] for x in out]) for q in out[0][1]}); print("GFS run", run, "zero", zero, len(out), "moments", flush=True); return out, zero


def shape(c, whole=False):
    """The land, as a path; whole: to fill, with the cut at 180 degrees left in."""
    for r in LAND:
        q = r; cut = np.abs(q[:, 0]) > 179.9
        if whole and np.abs(np.diff(q, axis=0)).max() > 3: q = np.concatenate([q[:1]] + [a + (b - a) * np.linspace(0, 1, int(max(abs(b - a)) // 2) + 2)[1:, None] for a, b in zip(q[:-1], q[1:])])
        x, y = place(np.maximum(POLE * q[:, 1], 2 if whole else -20) * POLE, q[:, 0])
        if x.max() < -300 or x.min() > W + 300 or y.max() < -300 or y.min() > H + 300: continue
        for i in range(len(x)): (c.move_to if i == 0 or (not whole and cut[i] and cut[i - 1]) else c.line_to)(x[i], y[i])


LAND = [q for q in (np.array(r, float).reshape(-1, 2) for r in json.loads((HERE / "land.json").read_text())) if (POLE * q[:, 1]).max() > 5]


def mask():
    m = cairo.ImageSurface(cairo.FORMAT_A8, W, H); d = cairo.Context(m); d.set_fill_rule(1); shape(d, True); d.fill(); m.flush(); return np.frombuffer(m.get_data(), np.uint8).reshape(H, -1)[:, :W] > 127


def soft(a, n):
    k = np.ones(2 * n + 1) / (2 * n + 1)
    for ax in (0, 1):
        s = np.cumsum(np.pad(a.astype(np.float64), [(n + 1, n) if i == ax else (0, 0) for i in (0, 1)], "edge"), ax); a = (np.take(s, range(2 * n + 1, s.shape[ax]), ax) - np.take(s, range(0, s.shape[ax] - 2 * n - 1), ax)) / (2 * n + 1)
    return a.astype(np.float32)


def fixed(ice):
    """Coasts, circles of latitude and the edge of the ice: drawn once."""
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H); c = cairo.Context(s); c.set_line_join(1); thin = .8 if SKY else 1
    shape(c); c.set_source_rgba(0, 0, 0, .55); c.set_line_width(2.6 * thin); c.stroke_preserve(); c.set_source_rgba(1, 1, 1, .92); c.set_line_width(1.15 * thin); c.stroke()
    for la in (40, 50, 60, 70, 80):
        x, y = place(np.full(361, POLE * la), np.arange(361.)); c.move_to(x[0], y[0]); [c.line_to(a, b) for a, b in zip(x, y)]; c.set_dash([2, 9]); c.set_source_rgba(1, 1, 1, .35); c.set_line_width(1.2); c.stroke()
    c.set_dash([])
    if ice is not None:
        land = mask(); near = land.copy()
        for _ in range(4): near |= np.roll(near, 1, 0) | np.roll(near, -1, 0) | np.roll(near, 1, 1) | np.roll(near, -1, 1)
        ok = ~land[2::4, 2::4]; q = np.where(ok, ice, 0); w = ok.astype(np.float32)          # over land the ice of the sea beside it goes on, so that no line runs along the coast
        for _ in range(30):
            a, b = soft(q * w, 1), soft(w, 1); new = (w == 0) & (b > 1e-6); q[new] = a[new] / b[new]; w[new] = 1
        for l in contourpy.contour_generator(gx, gy, soft(q, 2)).lines(.15 if ice.max() > 1.5 else .5):
            if len(l) < 25: continue
            up = True
            for x, y in l:
                if near[int(min(max(y, 0), H - 1)), int(min(max(x, 0), W - 1))]: up = True; continue
                (c.move_to if up else c.line_to)(x, y); up = False
        c.set_source_rgba(0, 0, 0, .35); c.set_line_width(4.5); c.stroke_preserve(); c.set_source_rgba(1, .25, .78, 1); c.set_line_width(2.4); c.stroke()
    return s


def text(c, x, y, s, size, colour=(1, 1, 1), halo=None, at=0, shadow=False):
    """at: 0 from the left, .5 in the middle (both ways), 1 up to the right"""
    c.select_font_face("Arial", 0, 1); c.set_font_size(size); e = c.text_extents(s)
    if at: x -= (e[2] + e[0] * 2) * at
    if at == .5: y -= e[3] / 2 + e[1]
    if shadow:                                           # as in the old animations: a black edge with a soft shadow to the lower right
        for d, a in ((size * .16, .25), (size * .11, .35), (size * .06, .6)): c.move_to(x + d, y + d); c.text_path(s); c.set_source_rgba(0, 0, 0, a); c.set_line_width(size * .2); c.set_line_join(1); c.stroke()
        halo = (0, 0, 0, 1)
    c.move_to(x, y); c.text_path(s)
    if halo: c.set_source_rgba(*halo); c.set_line_width(size * (.17 if shadow else .2)); c.set_line_join(1); c.stroke_preserve()
    c.set_source_rgb(*colour); c.fill()


def centres(data, hours):
    """The highs and lows, followed through the week: {letter, first hour, x, y (a place for every hour), top: the hour of its lowest or highest pressure, value}.
    Over mountains the pressure at sea level is worked out and noisy: there, and for all highs, the smoothed field counts.
    A centre that is away for less than nine hours keeps its letter; one that lives shorter than twelve gets none; another pressure is another storm."""
    live, done, hill = [], [], mask()[2::4, 2::4]
    for h in range(-BACK, AHEAD + 1):
        i = min((h + BACK) // 3, len(data) - 2); a = (h - hours[i]) / 3; raw = data[i][1]["p"] * (1 - a) + data[i + 1][1]["p"] * a; calm = soft(raw, 3); q = calm[1::3, 1::3]; raw = np.where(hill, calm, raw); win = np.lib.stride_tricks.sliding_window_view(np.pad(q, 9, mode="edge"), (19, 19)); spots = []
        for hit, word in (((q == win.min((2, 3))) & (q < (1002 if POLE > 0 else 985)), "L"), ((q == win.max((2, 3))) & (q > 1024), "H")):
            for y, x in np.argwhere(hit):
                gy_, gx_ = y * 3 + 1, x * 3 + 1; la, lo = LAT[gy_, gx_], LON[gy_, gx_]
                if (61 < la < 82.5 and -58 < lo < -24) or la < -74: continue                    # on an ice sheet, three kilometres high, the pressure at sea level is only a sum
                if 0 < y < q.shape[0] - 1 and 0 < x < q.shape[1] - 1:
                    box = (calm if word == "H" else raw)[max(0, gy_ - 5):gy_ + 6, max(0, gx_ - 5):gx_ + 6]; spots.append((word, gx[gy_, gx_], gy[gy_, gx_], float(box.min() if word == "L" else box.max())))
        for tr in sorted(live, key=lambda v: -len(v["at"])):
            gap = h - tr["at"][-1][0]; near = [(math.hypot(s[1] - tr["at"][-1][1], s[2] - tr["at"][-1][2]), n) for n, s in enumerate(spots) if s and s[0] == tr["w"] and abs(s[3] - tr["at"][-1][3]) < 3 + 1.2 * gap]
            if near and min(near)[0] * KM < 130 + 50 * gap: n = min(near)[1]; tr["at"].append((h, *spots[n][1:])); spots[n] = None
        live += [dict(w=s[0], at=[(h, *s[1:])]) for s in spots if s]; done += [v for v in live if h - v["at"][-1][0] >= 9]; live = [v for v in live if h - v["at"][-1][0] < 9]
    out = []
    for v in done + live:
        at = np.array(v["at"]); hs = np.arange(at[0, 0], at[-1, 0] + 1)
        if len(hs) < 12: continue
        x, y, p = [np.interp(hs, at[:, 0], at[:, k]) for k in (1, 2, 3)]; k = np.ones(7) / 7; x, y = [np.convolve(np.pad(z, 3, "edge"), k, "valid") for z in (x, y)]; e = int(p.argmin() if v["w"] == "L" else p.argmax())
        out.append(dict(w=v["w"], h0=int(hs[0]), x=x, y=y, top=int(hs[0]) + e if -BACK + 2 < hs[0] + e < AHEAD - 2 else None, value=f"{p[e]:.0f}"))          # at the very begin or end of the film we do not see whether it was the lowest
    return out


STAY, BACKTO, HOLD, AWAY = 8, 8, 20, 14                 # hours: the letter waits at its lowest or highest, catches up with the storm; the number stays, and fades away
if PAST: STAY, BACKTO, HOLD, AWAY = 14, 10, 40, 14        # a second and a half to read it


def letters(c, marks, h, y0, y1, s):
    """Freegrass's idea: the letter glides with its storm. At its lowest (or highest) it stops, the number pops out, and slowly fades while the storm goes on."""
    clear = lambda x, y: y0 + 30 * s < y < y1 - 105 * s and 40 * s < x < W - 40 * s and not (x < 370 * s and y < y0 + 90 * s)          # not over the words
    used = []; room = lambda x, y, own, near=44: min([1.] + [min(1, max(0, (max(abs(x - q[0]) / 1.25, abs(y - q[1]) * 1.25) - near * s) / (16 * s))) for q in used if q[2] is not own])          # where two would lie over each other, the one that lives shorter fades out
    numbers = []
    for m in sorted(marks, key=lambda q: -len(q["x"])):
        n = len(m["x"]) - 1; z = h - m["h0"]; end = m["h0"] + n >= AHEAD; fade = min(1, 1 if m["h0"] <= -BACK else (z + 3) / 3, 1 if end else (n + 6 - z) / 6); at = lambda k: (float(np.interp(k, range(n + 1), m["x"])), float(np.interp(k, range(n + 1), m["y"]))); col = (.95, .16, .12) if m["w"] == "L" else (.1, .33, .8)
        px, py = at(min(max(z, 0), n)); since = None if m["top"] is None else h - m["top"]
        if since is not None and since >= 0:
            qx, qy = at(m["top"] - m["h0"]); k = min(1, max(0, (since - STAY) / BACKTO)); k = k * k * (3 - 2 * k); px, py = qx + (px - qx) * k, qy + (py - qy) * k; a = 1 if since < HOLD else 1 - (since - HOLD) / AWAY
            if since < STAY + 1: fade = max(fade, 1)
            if a > .02 and clear(qx, qy): numbers.append((m, qx, qy + 34 * s, a, k, since, col))
        fade *= room(px, py, m)
        if fade > .02 and clear(px, py): c.push_group(); text(c, px, py, m["w"], 36 * s, col, halo=(1, 1, 1, .95), at=.5); c.pop_group_to_source(); c.paint_with_alpha(min(1, fade)); used.append((px, py, m))
    for m, x, y, a, k, since, col in numbers:            # after all letters: a letter that comes over a number wins, also its own once it moves again
        a *= room(x, y, m) * (1 - k * (1 - room(x, y, None, 26)))
        if a > .02: size = 1 + .75 * math.exp(-since / .9) * math.cos(since * 1.6) if since > .05 else .4; c.push_group(); text(c, x, y, m["value"], 27 * s * max(.2, size), col, halo=(1, 1, 1, .95), at=.5); c.pop_group_to_source(); c.paint_with_alpha(a); used.append((x, y, m))


def signs(c, o, w, h, s, t, scale):
    """The words, in the places of the old animations: what in the lower left corner, when in the lower right, the source below it; and a small scale above."""
    text(c, 44 * s, h - 34 * s, o["label"], 31 * s, shadow=True); text(c, w - 44 * s, h - 44 * s, f"{t:%d-%m-%Y %H}:00 UTC", 31 * s, at=1, shadow=True); text(c, w - 44 * s, h - 16 * s, o["credit"], 17 * s, at=1, shadow=True)
    bw, x, y = 300 * s, 22 * s, 18 * s; c.set_source_rgba(.02, .06, .11, .62); c.rectangle(x - 10 * s, y - 8 * s, bw + 34 * s, 58 * s); c.fill(); bar = cairo.LinearGradient(x, 0, x + bw, 0); [bar.add_color_stop_rgb(p, *[v / 255 for v in q]) for p, q in scale[0]]; c.rectangle(x, y, bw, 11 * s); c.set_source(bar); c.fill()
    for p, word in scale[1]: text(c, x + bw * p + 7 * s, y + 21 * s, word, 13 * s, at=.5)
    text(c, x, y + 44 * s, o["unit"], 13.5 * s)


def hycom(kind, zero):
    """The days of a map of the US Navy's model, as bytes on the picture. Made by asif-hycom, on a map of its own: 45 W at the bottom too, 3600 km to every side."""
    from PIL import Image
    land, home, have = mask(), "https://freegrasss.github.io/asif-hycom/", WORK / "hycom.json"; get = lambda u: urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=90).read()
    if "data" not in sys.argv: have.write_bytes(get(home + "hycom.json"))
    days = [d for d in json.loads(have.read_text())["fields"][kind]["days"] if (zero - dt.timedelta(hours=BACK + 24)).strftime("%Y-%m-%d") <= d <= (zero + dt.timedelta(hours=AHEAD + 24)).strftime("%Y-%m-%d")]
    px, py = np.meshgrid(np.arange(W) + .5, np.arange(H) + .5); X, Y = (px - W / 2) * KM + MID[0], (py - H / 2) * KM - MID[1]; c = 2 * np.arctan(np.hypot(X, Y) / R); r = 2 * 6371.0 * np.tan(c / 2); a = np.arctan2(X, Y)
    j, i = ((r * np.sin(a) + 3600) / 3.6).astype(int), ((r * np.cos(a) + 3600) / 3.6).astype(int); out = (j < 0) | (i < 0) | (j > 1999) | (i > 1999); j, i = np.clip(j, 0, 1999), np.clip(i, 0, 1999); got = []
    for d in days:
        g = WORK / f"{d}_{kind}.webp"
        if not g.exists(): g.write_bytes(get(f"{home}{d}/{kind}.webp"))
        q = np.asarray(Image.open(g).convert("RGB")); q = q[500:2500, 250:2250] if len(q) == 2500 else q; q = q[i, j].copy();      # the larger map of 24 December 2026: the old one is a part of it
        q[out] = 1; q[out & land] = 0; got.append(np.ascontiguousarray(q if kind == "drift" else q[..., 0]))
    if len(days) < 6: raise RuntimeError(f"only {len(days)} days of {kind}")
    return [dt.datetime.fromisoformat(d) + dt.timedelta(hours=12) for d in days], got


def film(order, key, data, zero, marks):
    o = dict(FILMS[key]); hours = [q[0] for q in data]; ocean = "hycom" in o; o["credit"] = ("US Navy HYCOM" + ("" if o.get("drift") else " + NOAA GFS") if ocean else "NOAA GFS") + " | ASIF Charts by FreeGrass"; ice = next(q[1]["ice"] for q in data if q[0] == 0); base = fixed(None if ocean or SKY else ice)
    if ocean:
        P_ = json.loads((HERE / "ice.json").read_text()); days, maps = hycom(o["hycom"], zero); lo_, hi_ = {"thick": (0, 6), "open": (-20, 20)}[o["hycom"].removeprefix("S_")]; rgb = lambda q: [int(q[i:i + 2], 16) for i in (1, 3, 5)]; cols = np.array([rgb(q) for q in P_["pal"][o["pal"]]], float); value = lo_ + (np.arange(256) - 2) / 253 * (hi_ - lo_)
        paint = lambda v: np.stack([np.interp(np.interp(v, o["at"], np.linspace(0, len(cols) - 1, len(o["at"]))), np.arange(len(cols)), cols[:, k]) for k in range(3)], -1); lut = np.ascontiguousarray(paint(value).round().astype(np.uint8)); none = int(round((0 - lo_) / (hi_ - lo_) * 253)) + 2
        dark, sea = np.array([58, 62, 68], np.uint8), np.array([10, 26, 44], np.uint8); where = lambda t: float(np.clip(np.interp((t - days[0]).total_seconds(), [(q - days[0]).total_seconds() for q in days], range(len(days))), 0, len(days) - 1.0001)); n_ = len(o["at"])
        scale = ([(p, paint(np.interp(p, np.linspace(0, 1, n_), o["at"]))) for p in np.linspace(0, 1, 60)], [(float(np.interp(v, o["at"], np.linspace(0, 1, n_))), f"{v:g}".replace("-", "−")) for v in o["ticks"]])
        if o.get("drift"): dr = [(np.where(q[..., 2] == 255, (q[..., 0] - 2) / 253 * 180 - 90, 0).astype(np.float32), np.where(q[..., 2] == 255, (q[..., 1] - 2) / 253 * 180 - 90, 0).astype(np.float32)) for q in (z[2::4, 2::4].astype(np.float32) for z in hycom("drift", zero)[1])]
        if o.get("depth"):
            sf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H); dc = cairo.Context(sf); dc.set_fill_rule(1); DEEP = ["#cfe6ee", "#8fc3da", "#5a9cc4", "#3475a8", "#1c5088", "#0f3364"]; dc.set_source_rgb(*[v / 255 for v in rgb(DEEP[0])]); dc.paint()
            for m, L in enumerate(P_["depth"].values()):
                for l in L: q = np.array(l).reshape(-1, 2); x, y = place(q[:, 1], q[:, 0]); dc.move_to(x[0], y[0]); [dc.line_to(*z) for z in zip(x[1:], y[1:])]; dc.close_path()
                dc.set_source_rgb(*[v / 255 for v in rgb(DEEP[m + 1])]); dc.fill()
            shape(dc, True); dc.set_source_rgb(.23, .245, .265); dc.fill(); sf.flush(); deep = np.ascontiguousarray(np.frombuffer(sf.get_data(), np.uint8).reshape(H, W, 4)[..., 2::-1]); scale = ([(min(1, (m + e) / 6), rgb(q)) for m, q in enumerate(DEEP) for e in (0, .999)], [(m / 6, f"{v:,}") for m, v in enumerate(o["ticks"])])
    else:
        ramp = hexes(o["ramp"]); vals = np.linspace(ramp[0][0], ramp[-1][0], 512); lut = np.ascontiguousarray(np.stack([np.interp(vals, [r[0] for r in ramp], [r[1][k] for r in ramp]) for k in range(3)], 1).round().astype(np.uint8)); tick = o.get("marks") or [(v, f"{v:g}".replace("-", "−")) for v in o["ticks"]]; a, b = tick[0][0], tick[-1][0]
        scale = ([(p, lut[int(np.clip((a + (b - a) * p - vals[0]) / (vals[-1] - vals[0]) * 511, 0, 511))]) for p in np.linspace(0, 1, 60)], [((v - a) / (b - a), q) for v, q in tick])
    wind = o.get("wind", ""); fast = {"": 15, "850": 22, "500": 35, "250": 60, "70": 40, "10": 90}[wind]; move = 3.6 / LINE / KM; push = 10 / 24 / LINE / KM if o.get("drift") else move          # the drift of the ice: ten times as fast as the clock, otherwise nothing seems to move
    # the month has a GIF of the four most used films only, for the room
    every = 3 if DAYS else (12 if key in ("temp_wind", "wind", "pressure", "ice_wind") else 10 ** 6) if PAST else o.get("gif", 2); n, trail, P, life, buf = (AHEAD + BACK) * PER + 1, np.zeros((H, W), np.float32), np.zeros((8500, 4), np.float32), 16. * LINE, np.zeros((H, W, 4), np.uint8); C.seed(P, len(P), W, H, life); cut = (H - VH) // 2; stem = o["name"].replace(": ", "_").replace(" (", "_").replace(")", "").replace(", ", "_").replace(" ", "_").replace(".", "_"); mp4, gif, jpg = [OUT / f"{stem}.{e}" for e in ("mp4", "gif", "jpg")]
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{VH}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "28", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(mp4)], stdin=subprocess.PIPE); small = TMP / key; small.mkdir(); lines = []
    for k in range(-40, n):
        h = -BACK + max(k, 0) / PER; i = min(int((h + BACK) // 3), len(data) - 2); a = (h - hours[i]) / 3; A, B = data[i][1], data[i + 1][1]; mix = lambda q: (A[q] * (1 - a) + B[q] * a).astype(np.float32); now = zero + dt.timedelta(hours=h)
        if ocean: g_ = where(now); i_ = int(g_); a_ = g_ - i_
        if o.get("drift"): u, v = [(dr[i_][q] * (1 - a_) + dr[i_ + 1][q] * a_).astype(np.float32) * z for q, z in ((0, 1.), (1, -1.))]
        else: u, v = mix("u" + wind), mix("v" + wind)
        C.step(trail, W, H, P, len(P), np.ascontiguousarray((u * SCALE * push).astype(np.float32)), np.ascontiguousarray((v * SCALE * push).astype(np.float32)), GW, GH, .5 ** (1 / (2.8 * LINE)), life, .95, *((3 * push, 30 * push) if o.get("drift") else (.12 * fast * move, fast * move)))
        if k < 0: continue
        if PAST and not ocean and not SKY and k % 24 == 0: base = fixed(data[min((h + BACK) // 3, len(data) - 1).__int__()][1]["ice"])          # the edge of the ice moves in a month
        if o.get("depth"): C.floor_leads(buf, W * H, deep, maps[i_], maps[i_ + 1], a_, 129 + 12.65 * 1.2, 129 + 12.65 * 7, np.array([255, 214, 40], np.uint8))
        elif ocean: C.ice(buf, W * H, maps[i_], maps[i_ + 1], a_, lut, dark, sea, none)
        else: C.paint(buf, W, H, np.ascontiguousarray(np.hypot(u, v) if o["of"] == "speed" else mix(o["of"])), GW, GH, lut, 512, vals[0], vals[-1])
        C.tint(buf, trail, W * H, np.array(o.get("line", (255, 255, 255)), np.uint8), .82)
        if key == "wind" and VIEW == "arctic" and k == BACK * PER:          # header.jpg: the wind of now without letters and words, the picture behind the title on every page of the site
            bare = buf.copy(); q = cairo.ImageSurface.create_for_data(memoryview(bare.reshape(-1)), cairo.FORMAT_RGB24, W, H, W * 4); c = cairo.Context(q); c.set_source_surface(base, 0, 0); c.paint_with_alpha(.6); q.flush(); q.write_to_png(str(TMP / "header.png")); subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(TMP / "header.png"), "-q:v", "4", str(OUT / "header.jpg")], check=True)
        s = cairo.ImageSurface.create_for_data(memoryview(buf.reshape(-1)), cairo.FORMAT_RGB24, W, H, W * 4); c = cairo.Context(s); c.set_line_join(1); own = o.get("lines") or (("p", range(920, 1070, 8)) if o.get("press") else None)
        if own:
            if k % PER == 0 or not lines: g = contourpy.contour_generator(gx, gy, soft(mix(own[0]), 3)); lines = [l for lv in own[1] for l in g.lines(lv) if len(l) > 12]
            for l in lines: c.move_to(*l[0]); [c.line_to(*q) for q in l[1::2]]
            c.set_source_rgba(*((.75, .85, .95, .38) if o.get("pal") == "lead" else (.02, .07, .13, .5))); c.set_line_width(1.5); c.stroke()
        c.set_source_surface(base, 0, 0); c.paint(); s.flush(); keep = buf.copy() if k % (every * PER) == 0 else None
        v_ = np.ascontiguousarray(buf[cut:cut + VH]); q = cairo.ImageSurface.create_for_data(memoryview(v_.reshape(-1)), cairo.FORMAT_RGB24, W, VH, W * 4); c = cairo.Context(q)
        if o.get("press"): c.save(); c.translate(0, -cut); letters(c, marks, h, cut, cut + VH, 1.); c.restore()
        signs(c, o, W, VH, 1., now, scale); q.flush(); ff.stdin.write(v_.tobytes())
        if k == min(BACK * PER, n - 1): q.write_to_png(str(TMP / "now.png"))
        if keep is not None:
            q = cairo.ImageSurface.create_for_data(memoryview(keep.reshape(-1)), cairo.FORMAT_RGB24, W, H, W * 4); c = cairo.Context(q)
            if o.get("press"): letters(c, marks, h, 0, H, 1.45)
            signs(c, o, W, H, 1.45, now, scale); q.flush(); q.write_to_png(str(small / f"{k // (every * PER):03d}.png"))
    ff.stdin.close(); ff.wait(); run = lambda *a: subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *a], check=True); run("-i", str(TMP / "now.png"), "-q:v", "3", str(jpg)); count = len(list(small.glob("*.png")))
    if every < 10 ** 6: run("-framerate", "10" if every in (2, 3) else "7", "-i", str(small / "%03d.png"), "-filter_complex", f"scale={GIF[0]}:{GIF[1]}:flags=lanczos,split[a][b];[a]palettegen=max_colors=200:stats_mode=full[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle", "-loop", "0", "-final_delay", "120", str(gif))
    mb = lambda q: round(q.stat().st_size / 1e6, 1) if q.exists() else 0; t0, t1 = zero - dt.timedelta(hours=BACK), zero + dt.timedelta(hours=AHEAD); print(key, n, "pictures", mb(mp4), "MB video", mb(gif), "MB gif", flush=True); period = f"{t0:%Y-%m-%d} to {t1:%Y-%m-%d}"
    return {"order": order, "region": "Arctic" if POLE > 0 else "Antarctic", "hours": [-BACK, AHEAD], "zero": f"{zero:%Y-%m-%dT%H:%M}", "group": o.get("group", "At the surface"), "name": o["name"], "period": period, "file": gif.name if gif.exists() else "", "video": mp4.name, "still": jpg.name, "title": f"{o['name']}: {period}", "mb": mb(gif), "frames": n, "gif_frames": count, "width": GIF[0], "height": GIF[1], "video_width": W, "video_height": VH, "fps": FPS, "video_mb": mb(mp4), "updated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M")}


if __name__ == "__main__":
    data, zero = load(); marks = centres(data, [q[0] for q in data]) if "p" in data[0][1] else []; items = []; first = {"arctic": 0, "ice": 10, "north": 20, "south": 30, "southice": 36, "southsky": 40}[VIEW]
    for n, key in enumerate(FILMS):
        if len(set(sys.argv) & set(FILMS)) and key not in sys.argv: continue
        try: items.append(film(first + n, key, data, zero, marks))
        except Exception as e:
            import traceback; traceback.print_exc(); print(f"::warning::{VIEW} {key}: {e!r}", flush=True)
    (OUT / f"part-{VIEW}.json").write_text(json.dumps(items))
