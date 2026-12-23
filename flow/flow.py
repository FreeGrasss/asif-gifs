#!/usr/bin/env python3
"""The weather over the Arctic as a film, made from the numbers themselves: the last two days and the next five.

Data: ECMWF open data (CC BY 4.0), a quarter of a degree, every three hours; the past from the first hours of the earlier runs. Between two of those moments
the air is worked out in between, and the lines are bits of air that really travel with the wind, at the speed of the clock in the picture. So they flow on
from picture to picture, and are not drawn anew each time as in a series of screenshots.

python3 flow.py [fake] [key ...]    writes site/flow/<key>.mp4 (for the site), <key>.gif (for the forum) and <key>.jpg"""
import ctypes, datetime as dt, json, math, os, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import cairocffi as cairo
import contourpy
import numpy as np
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE.parent)); FAKE = "fake" in sys.argv
OUT = Path("site/flow"); OUT.mkdir(parents=True, exist_ok=True); TMP = Path(tempfile.mkdtemp())
subprocess.run(["gcc", "-O3", "-march=native", "-ffast-math", "-shared", "-fPIC", "-o", str(TMP / "flow.so"), str(HERE / "flow.c"), "-lm"], check=True); C = ctypes.CDLL(str(TMP / "flow.so"))
F, U, I, f = np.ctypeslib.ndpointer(np.float32, flags="C"), np.ctypeslib.ndpointer(np.uint8, flags="C"), ctypes.c_int, ctypes.c_float
C.paint.argtypes = [U, I, I, F, I, I, U, I, f, f]; C.seed.argtypes = [F, I, I, I, f]; C.step.argtypes = [F, I, I, F, I, F, F, I, I, f, f, f, f, f]; C.glow.argtypes = [U, F, I]; C.ice.argtypes = [U, I, U, U, f, U, U, U, I]; C.tint.argtypes = [U, F, I, U, f]; C.floor_leads.argtypes = [U, I, U, U, U, f, f, f, U]
W, H, GW, GH = 1600, 900, 400, 225                       # the picture, and the grid of the numbers behind it
KM, MID = (4.7, (60, -40)) if any(a.startswith("ice_") for a in sys.argv) else (6.9, (150, -330))                                # km per pixel, and the middle of the picture in km from the Pole
FPS, PER = 24, 3                                         # pictures a second, pictures an hour: eight hours a second
BACK, AHEAD, SOURCE = 48, 120, "ECMWF"
R = 6371.0 * (1 + math.sin(math.radians(70)))
hexes = lambda s: [(v, [int(c[i:i + 2], 16) for i in (1, 3, 5)]) for v, c in s]
RAMPS = {"temp": hexes([(-50, "#f2d6f5"), (-42, "#b98ad8"), (-34, "#6d4bb0"), (-27, "#3a3f9e"), (-20, "#2a63b8"), (-13, "#2f8fc9"), (-7, "#57b9cf"), (-2, "#a4dcd6"), (0, "#dff0dc"), (.01, "#f3e8a6"), (4, "#efc45c"), (9, "#e5923b"), (15, "#d1572f"), (22, "#9c2430"), (30, "#5a0f2a")]),
         "wind": hexes([(0, "#0b2036"), (5, "#12456a"), (9, "#1a7a86"), (13, "#4fae6a"), (17, "#e3d24f"), (21, "#ee8a34"), (26, "#d6362f"), (32, "#8f1a78"), (40, "#f0c8f0")])}
FILMS = {"temp_wind": dict(name="Temperature and wind", colour="temp", unit="°C at 2 metres", ticks=[-40, -30, -20, -10, 0, 10, 20]),
         "ice_wind": dict(name="Ice thickness and wind", hycom="thick", pal="gofs", at=[0, .25, .5, .75, 1, 1.25, 1.5, 2, 2.5, 3, 4, 5], ticks=[0, .5, 1, 1.5, 2.5, 4, 5], unit="metres of ice", line=(255, 255, 255)),
         "ice_leads": dict(name="Leads and wind", hycom="open", pal="lead", at=[-10, -5, -2, 0, 2, 5, 10], ticks=[-10, -5, -2, 0, 2, 5, 10], unit="% a day: leads open", line=(120, 205, 255)),
         "ice_floor": dict(name="Leads and the sea floor", hycom="open", pal="lead", at=[-10, -5, -2, 0, 2, 5, 10], ticks=[0, 200, 1000, 2000, 3000, 4000], unit="metres deep · yellow: leads open", line=(255, 255, 255), drift=1, depth=1),
         "wind": dict(name="Wind", colour="wind", unit="metres per second at 10 metres", ticks=[0, 5, 10, 15, 20, 25, 30])}


def place(lat, lon):
    r, a = R * np.tan(np.radians((90 - np.asarray(lat, float)) / 2)), np.radians(np.asarray(lon, float) + 45)
    return (r * np.sin(a) - MID[0]) / KM + W / 2, (r * np.cos(a) + MID[1]) / KM + H / 2


gx, gy = np.meshgrid((np.arange(GW) + .5) * W / GW, (np.arange(GH) + .5) * H / GH); X, Y = (gx - W / 2) * KM + MID[0], (gy - H / 2) * KM - MID[1]
LAT, LON = 90 - 2 * np.degrees(np.arctan(np.hypot(X, Y) / R)), np.degrees(np.arctan2(X, Y)) - 45; SCALE = (1 + math.sin(math.radians(70))) / (1 + np.sin(np.radians(LAT)))


def on_map(v, la0=90.0, d=.25, lo0=0.0):
    fi, fj = np.clip((la0 - LAT) / d, 0, v.shape[0] - 1.001), ((LON - lo0) / d) % v.shape[1]; i, j = fi.astype(int), fj.astype(int); a, b, k = fi - i, fj - j, (j + 1) % v.shape[1]; j %= v.shape[1]
    return ((v[i, j] * (1 - b) + v[i, k] * b) * (1 - a) + (v[i + 1, j] * (1 - b) + v[i + 1, k] * b) * a).astype(np.float32)


def load():
    """[(hour from now, {t, u, v, p})], the moment of hour 0, the edge of the ice, and the run."""
    if FAKE:
        out = []
        for h in range(-BACK, AHEAD + 1, 3):
            q = np.radians(LON + h * .9); w = np.sin(3 * q) * np.cos(np.radians(LAT) * 5); gyv, gxv = np.gradient(1000 + 18 * w); out.append((h, dict(t=(-26 + (90 - LAT) * .9 + 9 * w).astype(np.float32), u=(gyv * 14).astype(np.float32), v=(-gxv * 14).astype(np.float32), p=(1006 + 22 * w).astype(np.float32))))
        return out, dt.datetime(2026, 12, 23, 12), np.where(LAT > 74, 1., 0.), dt.datetime(2026, 12, 23, 12)
    import eccodes
    import forecast as fc
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None, minute=0, second=0, microsecond=0); keep = Path("flow_cache"); keep.mkdir(exist_ok=True)
    stem = lambda run, s, base=fc.ECMWF_BASES[0]: f"{base}/{run:%Y%m%d}/{run:%H}z/ifs/0p25/oper/{run:%Y%m%d%H}0000-{s}h-oper-fc"
    run = now.replace(hour=now.hour // 12 * 12)
    for _ in range(5):
        try: fc.fetch(stem(run, 144) + ".index", tries=1, t=30); break
        except Exception: run -= dt.timedelta(hours=12)
    zero = now.replace(hour=now.hour // 3 * 3); need = {}
    for h in range(-BACK, AHEAD + 1, 3):
        t = zero + dt.timedelta(hours=h); r = run if t >= run else t.replace(hour=t.hour // 12 * 12); need[h] = (r, int((t - r).total_seconds() // 3600))

    def one(h):
        r, s = need[h]; name = keep / f"{r:%Y%m%d%H}_{s}_{W}_{KM}_{MID[0]}_{MID[1]}.npz"          # what an earlier run fetched is not fetched again
        if name.exists(): z = np.load(name); return h, {q: z[q].astype(np.float32) for q in z.files}
        for n in range(10):                                  # two servers, in turns: the copy on Amazon refuses when it is busy
            try: got = fields(r, s, fc.ECMWF_BASES[(n + h // 3) % 2]); np.savez_compressed(name, **{q: v.astype(np.float32 if q == "p" else np.float16) for q, v in got.items()}); return h, got
            except Exception as e: err = e; time.sleep(4 * (n + 1))
        raise err

    def fields(r, s, base):
        rows = [json.loads(l) for l in fc.fetch(stem(r, s, base) + ".index", tries=1, t=40).decode().splitlines() if l.startswith("{")]; got = {}
        for q in rows:
            if q.get("levtype") == "sfc" and q["param"] in ("2t", "10u", "10v", "msl", "sithick"):
                gid = eccodes.codes_new_from_message(fc.fetch(stem(r, s, base) + ".grib2", int(q["_offset"]), int(q["_length"]), tries=2, t=60)); v = eccodes.codes_get_values(gid).reshape(eccodes.codes_get(gid, "Nj"), -1); lo = eccodes.codes_get(gid, "longitudeOfFirstGridPointInDegrees")
                if q["param"] == "sithick": v = np.where((v > 0) & (v < 50), v, 0)
                got[q["param"]] = on_map(v, 90., 180. / (v.shape[0] - 1), lo); eccodes.codes_release(gid)
        a = np.radians(LON + 45); u, w = got["10u"], got["10v"]                 # east and north wind, turned into right and down on the map
        return dict(t=got["2t"] - 273.15, u=(u * np.cos(a) - w * np.sin(a)).astype(np.float32), v=(-(u * np.sin(a)) - w * np.cos(a)).astype(np.float32), p=got["msl"] / 100, **({"ice": got["sithick"]} if "sithick" in got else {}))
    with ThreadPoolExecutor(3) as pool: out = sorted(pool.map(one, need), key=lambda q: q[0])
    ice = next((q[1]["ice"] for q in out if q[0] >= 0 and q[1].get("ice") is not None), None); print("run", run, "zero", zero, len(out), "moments", flush=True)
    return out, zero, ice, run


def load_gfs():
    """The same from NOAA's GFS (public domain), from NOAA's open copy on Amazon, which does not refuse: a quarter of a degree, every three hours."""
    import eccodes
    import forecast as fc
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None, minute=0, second=0, microsecond=0); url = lambda r, s: f"https://noaa-gfs-bdp-pds.s3.amazonaws.com/gfs.{r:%Y%m%d}/{r:%H}/atmos/gfs.t{r:%H}z.pgrb2.0p25.f{s:03d}"
    run = now.replace(hour=now.hour // 6 * 6)
    for _ in range(6):
        try: fc.fetch(url(run, 132) + ".idx", tries=1, t=30); break
        except Exception: run -= dt.timedelta(hours=6)
    zero = now.replace(hour=now.hour // 3 * 3); want = {("TMP", "2 m above ground"): "t", ("UGRD", "10 m above ground"): "u", ("VGRD", "10 m above ground"): "w", ("PRMSL", "mean sea level"): "p", ("ICEC", "surface"): "ice"}

    def one(h):
        t = zero + dt.timedelta(hours=h); r = run if t >= run else t.replace(hour=t.hour // 6 * 6); s = int((t - r).total_seconds() // 3600); rows = [l.split(":") for l in fc.fetch(url(r, s) + ".idx").decode().splitlines()]; got = {}
        for i, q in enumerate(rows):
            k = want.get((q[3], q[4]))
            if not k or k in got or (k == "ice" and h): continue
            a, b = int(q[1]), int(rows[i + 1][1]); gid = eccodes.codes_new_from_message(fc.fetch(url(r, s), a, b - a)); v = eccodes.codes_get_values(gid).reshape(721, 1440); miss = eccodes.codes_get(gid, "missingValue"); got[k] = on_map(np.where(v == miss, 0, v)); eccodes.codes_release(gid)
        a = np.radians(LON + 45); u, w = got["u"], got["w"]
        return h, dict(t=got["t"] - 273.15, u=(u * np.cos(a) - w * np.sin(a)).astype(np.float32), v=(-(u * np.sin(a)) - w * np.cos(a)).astype(np.float32), p=got["p"] / 100, ice=got.get("ice"))
    with ThreadPoolExecutor(6) as pool: out = sorted(pool.map(one, range(-BACK, AHEAD + 1, 3)), key=lambda q: q[0])
    print("GFS run", run, "zero", zero, len(out), "moments", flush=True); return out, zero, np.where(next(q[1]["ice"] for q in out if q[0] == 0) > .15, 1., 0.), run


def mask():
    m = cairo.ImageSurface(cairo.FORMAT_A8, W, H); d = cairo.Context(m); d.set_fill_rule(1); shape(d, True); d.fill(); m.flush(); return np.frombuffer(m.get_data(), np.uint8).reshape(H, -1)[:, :W] > 127


def hycom(kind, zero):
    """The days of a map of the US Navy's model, as bytes on the picture: [day], array. Made by asif-hycom, on a map of its own: 45 W at the bottom too, 3600 km to every side."""
    import io, urllib.request
    from PIL import Image
    LAND_ = mask(); home = "https://freegrasss.github.io/asif-hycom/"; keep = Path("hycom_days"); keep.mkdir(exist_ok=True); have = keep / "hycom.json"
    if "data" not in sys.argv: have.write_bytes(urllib.request.urlopen(home + "hycom.json", timeout=60).read())
    days = [d for d in json.loads(have.read_text())["fields"][kind]["days"] if (zero - dt.timedelta(hours=BACK + 24)).strftime("%Y-%m-%d") <= d <= (zero + dt.timedelta(hours=AHEAD + 24)).strftime("%Y-%m-%d")]
    px, py = np.meshgrid(np.arange(W) + .5, np.arange(H) + .5); X, Y = (px - W / 2) * KM + MID[0], (py - H / 2) * KM - MID[1]; c = 2 * np.arctan(np.hypot(X, Y) / R); r = 2 * 6371.0 * np.tan(c / 2); a = np.arctan2(X, Y)
    j, i = ((r * np.sin(a) + 3600) / 3.6).astype(int), ((r * np.cos(a) + 3600) / 3.6).astype(int); out = (j < 0) | (i < 0) | (j > 1999) | (i > 1999); j, i = np.clip(j, 0, 1999), np.clip(i, 0, 1999); got = []
    for d in days:
        f = keep / f"{d}_{kind}.webp"
        if not f.exists(): f.write_bytes(urllib.request.urlopen(f"{home}{d}/{kind}.webp", timeout=90).read())
        q = np.asarray(Image.open(f).convert("RGB"))[i, j]; q = q.copy(); q[out] = 1; q[out & LAND_] = 0; got.append(np.ascontiguousarray(q if kind == "drift" else q[..., 0]))
    return [dt.datetime.fromisoformat(d) + dt.timedelta(hours=12) for d in days], got


def text(c, x, y, s, size, colour=(1, 1, 1), bold=True, halo=None, middle=False):
    c.select_font_face("DejaVu Sans", 0, 1 if bold else 0); c.set_font_size(size)
    if middle: e = c.text_extents(s); x -= e[2] / 2 + e[0]; y -= e[3] / 2 + e[1]
    c.move_to(x, y); c.text_path(s)
    if halo: c.set_source_rgba(*halo); c.set_line_width(size * .22); c.set_line_join(1); c.stroke_preserve()
    c.set_source_rgb(*colour); c.fill()


def shape(c, whole=False):
    """The land, as a path; whole: to fill, with the cut at 180 degrees left in."""
    for r in json.loads((HERE / "land.json").read_text()):
        q = np.array(r, float).reshape(-1, 2); x, y = place(np.maximum(q[:, 1], 5), q[:, 0]); cut = np.abs(q[:, 0]) > 179.9
        if x.max() < -300 or x.min() > W + 300 or y.max() < -300 or y.min() > H + 300: continue
        if whole and np.abs(np.diff(q, axis=0)).max() > 3:                  # a long straight edge bends on this map
            q = np.concatenate([q[:1]] + [a + (b - a) * np.linspace(0, 1, int(max(abs(b - a)) // 2) + 2)[1:, None] for a, b in zip(q[:-1], q[1:])]); x, y = place(np.maximum(q[:, 1], 5), q[:, 0])
        for i in range(len(x)): (c.move_to if i == 0 or (not whole and cut[i] and cut[i - 1]) else c.line_to)(x[i], y[i])


def soft(a, n):
    k = np.ones(2 * n + 1) / (2 * n + 1)
    for ax in (0, 1): a = np.apply_along_axis(lambda q: np.convolve(np.pad(q, n, "edge"), k, "valid"), ax, a)
    return a.astype(np.float32)


def fixed(ice):
    """Coasts, circles of latitude and the edge of the ice: drawn once."""
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H); c = cairo.Context(s); c.set_line_join(1)
    shape(c)
    c.set_source_rgba(0, 0, 0, .55); c.set_line_width(2.6); c.stroke_preserve(); c.set_source_rgba(1, 1, 1, .92); c.set_line_width(1.1); c.stroke()
    for la in (60, 70, 80):
        x, y = place(np.full(361, la), np.arange(361.)); c.move_to(x[0], y[0]); [c.line_to(a, b) for a, b in zip(x, y)]; c.set_dash([2, 9]); c.set_source_rgba(1, 1, 1, .4); c.set_line_width(1.3); c.stroke()
    c.set_dash([])
    if ice is not None:
        m = cairo.ImageSurface(cairo.FORMAT_A8, W, H); d = cairo.Context(m); d.set_fill_rule(1); shape(d, True); d.fill(); m.flush(); land = np.frombuffer(m.get_data(), np.uint8).reshape(H, -1)[:, :W] > 127
        near = land.copy()
        for _ in range(4): near |= np.roll(near, 1, 0) | np.roll(near, -1, 0) | np.roll(near, 1, 1) | np.roll(near, -1, 1)
        ok = ~land[H // GH // 2::H // GH, W // GW // 2::W // GW]; q = np.where(ok, (ice > .03).astype(np.float32), 0); w = ok.astype(np.float32)          # over land the ice of the sea beside it goes on, so that no line runs along the coast
        for _ in range(30):
            a, b = soft(q * w, 1), soft(w, 1); new = (w == 0) & (b > 0); q[new] = a[new] / b[new]; w[new] = 1
        q = soft(q, 2)
        for l in contourpy.contour_generator(gx, gy, q).lines(.5):
            if len(l) < 25: continue
            up = True
            for x, y in l:
                if near[int(min(y, H - 1)), int(min(x, W - 1))]: up = True; continue
                (c.move_to if up else c.line_to)(x, y); up = False
        c.set_source_rgba(0, 0, 0, .35); c.set_line_width(4.5); c.stroke_preserve(); c.set_source_rgba(1, .25, .78, 1); c.set_line_width(2.4); c.stroke()
    return s


def centres(data, hours):
    """The highs and lows, followed through the week: one line of life for each, so that a letter glides along with its storm and stays long enough to read.
    [(letter, first hour, x, y, pressure)], a value for every hour. A centre that is away for less than nine hours keeps its letter; one that lives shorter than twelve gets none."""
    live, done = [], []
    for h in range(-BACK, AHEAD + 1):
        i = min((h + BACK) // 3, len(data) - 2); a = (h - hours[i]) / 3; q = soft(data[i][1]["p"] * (1 - a) + data[i + 1][1]["p"] * a, 3)[1::3, 1::3]; win = np.lib.stride_tricks.sliding_window_view(np.pad(q, 9, mode="edge"), (19, 19)); spots = []
        for hit, word in (((q == win.min((2, 3))) & (q < 1002), "L"), ((q == win.max((2, 3))) & (q > 1024), "H")):
            for y, x in np.argwhere(hit):
                la, lo = LAT[y * 3 + 1, x * 3 + 1], LON[y * 3 + 1, x * 3 + 1]
                if 61 < la < 82.5 and -58 < lo < -24: continue             # on the ice sheet of Greenland, three kilometres high, the pressure at sea level is only a sum
                if 0 < y < q.shape[0] - 1 and 0 < x < q.shape[1] - 1: spots.append((word, gx[y * 3 + 1, x * 3 + 1], gy[y * 3 + 1, x * 3 + 1], q[y, x]))
        for tr in sorted(live, key=lambda v: -len(v["at"])):
            gap = h - tr["at"][-1][0]; near = [(math.hypot(s[1] - tr["at"][-1][1], s[2] - tr["at"][-1][2]), n) for n, s in enumerate(spots) if s and s[0] == tr["w"] and abs(s[3] - tr["at"][-1][3]) < 2.5 + 1.2 * gap]          # another pressure is another storm
            if near and min(near)[0] * KM < 130 + 50 * gap: n = min(near)[1]; tr["at"].append((h, *spots[n][1:])); spots[n] = None
        live += [dict(w=s[0], at=[(h, *s[1:])]) for s in spots if s]; done += [v for v in live if h - v["at"][-1][0] >= 9]; live = [v for v in live if h - v["at"][-1][0] < 9]
    out = []
    for v in done + live:
        at = np.array(v["at"]); hs = np.arange(at[0, 0], at[-1, 0] + 1)
        if len(hs) < 12: continue
        x, y, p = [np.interp(hs, at[:, 0], at[:, k]) for k in (1, 2, 3)]; k = np.ones(7) / 7; x, y = [np.convolve(np.pad(z, 3, "edge"), k, "valid") for z in (x, y)]; out.append((v["w"], hs[0], x, y, p))
    return out


def film(key, data, zero, ice, run):
    o = FILMS[key]; hours = [q[0] for q in data]; ocean = "hycom" in o; ramp = RAMPS["wind" if ocean else o["colour"]]; vals = np.linspace(ramp[0][0], ramp[-1][0], 256); lut = np.ascontiguousarray(np.stack([np.interp(vals, [r[0] for r in ramp], [r[1][k] for r in ramp]) for k in range(3)], 1).round().astype(np.uint8)); base = fixed(None if ocean else ice)
    if ocean:
        P_ = json.loads((HERE / "ice.json").read_text()); days, maps = hycom(o["hycom"], zero); lo_, hi_ = {"thick": (0, 6), "open": (-20, 20)}[o["hycom"]]; cols = np.array([[int(q[i:i + 2], 16) for i in (1, 3, 5)] for q in P_["pal"][o["pal"]]], float); value = lo_ + (np.arange(256) - 2) / 253 * (hi_ - lo_)
        spot = np.interp(value, o["at"], np.linspace(0, len(cols) - 1, len(o["at"]))); lut2 = np.ascontiguousarray(np.stack([np.interp(spot, np.arange(len(cols)), cols[:, k]) for k in range(3)], 1).round().astype(np.uint8)); none = int(round((0 - lo_) / (hi_ - lo_) * 253)) + 2
        LAND, SEA_ = np.array([58, 62, 68], np.uint8), np.array([10, 26, 44], np.uint8); where = lambda t: float(np.clip(np.interp((t - days[0]).total_seconds(), [(q - days[0]).total_seconds() for q in days], range(len(days))), 0, len(days) - 1.0001))
        if o.get("drift"):
            _, dr = hycom("drift", zero); small_ = [q[H // GH // 2::H // GH, W // GW // 2::W // GW].astype(np.float32) for q in dr]; dr = [(np.where(q[..., 2] == 255, (q[..., 0] - 2) / 253 * 180 - 90, 0).astype(np.float32), np.where(q[..., 2] == 255, (q[..., 1] - 2) / 253 * 180 - 90, 0).astype(np.float32)) for q in small_]
        if o.get("depth"):
            sf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H); dc = cairo.Context(sf); dc.set_fill_rule(1); DEEP_ = ["#cfe6ee", "#8fc3da", "#5a9cc4", "#3475a8", "#1c5088", "#0f3364"]; paint_ = lambda q: dc.set_source_rgb(*[int(q[i:i + 2], 16) / 255 for i in (1, 3, 5)]); paint_(DEEP_[0]); dc.paint()
            for m, L in enumerate(P_["depth"].values()):
                for l in L:
                    q = np.array(l).reshape(-1, 2); x, y = place(q[:, 1], q[:, 0]); dc.move_to(x[0], y[0]); [dc.line_to(*z) for z in zip(x[1:], y[1:])]; dc.close_path()
                paint_(DEEP_[m + 1]); dc.fill()
            shape(dc, True); dc.set_source_rgb(.23, .245, .265); dc.fill(); sf.flush(); deep = np.ascontiguousarray(np.frombuffer(sf.get_data(), np.uint8).reshape(H, W, 4)[..., 2::-1])
    marks = centres(data, hours); n = (AHEAD + BACK) * PER + 1; warm = 40; trail = np.zeros((H, W), np.float32); P = np.zeros((8000, 4), np.float32); life = 16. * PER; C.seed(P, len(P), W, H, life); buf = np.zeros((H, W, 4), np.uint8); mp4 = OUT / f"{key}.mp4"; small = TMP / "g"; small.mkdir(exist_ok=True)
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "23", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(mp4)], stdin=subprocess.PIPE)
    move = 3.6 / PER / KM; push = 10 / 24 / PER / KM if o.get("drift") else move; run_lines = None
    for k in range(-warm, n):
        h = -BACK + max(k, 0) / PER; i = min(int((h + BACK) // 3), len(data) - 2); a = (h - hours[i]) / 3; A, B = data[i][1], data[i + 1][1]; mix = lambda q: (A[q] * (1 - a) + B[q] * a).astype(np.float32); u, v = mix("u"), mix("v"); now = zero + dt.timedelta(hours=h)
        if ocean:
            g_ = where(now); i_ = int(g_); a_ = g_ - i_
        if o.get("drift"): u, v = [(dr[i_][q] * (1 - a_) + dr[i_ + 1][q] * a_).astype(np.float32) * s_ for q, s_ in ((0, 1.), (1, -1.))]          # km a day; ten times as fast as the clock, otherwise nothing seems to move
        C.step(trail, W, H, P, len(P), np.ascontiguousarray((u * SCALE * push).astype(np.float32)), np.ascontiguousarray((v * SCALE * push).astype(np.float32)), GW, GH, .5 ** (1 / (2.6 * PER)), life, .95, *((3 * push, 30 * push) if o.get("drift") else (2 * move, 15 * move)))
        if k < 0: continue
        if o.get("depth"): C.floor_leads(buf, W * H, deep, maps[i_], maps[i_ + 1], a_, 129 + 12.65 * 1.2, 129 + 12.65 * 7, np.array([255, 214, 40], np.uint8))
        elif ocean: C.ice(buf, W * H, maps[i_], maps[i_ + 1], a_, lut2, LAND, SEA_, none)
        field = None if ocean else mix("t") if o["colour"] == "temp" else np.hypot(u, v); ocean or C.paint(buf, W, H, np.ascontiguousarray(field), GW, GH, lut, 256, ramp[0][0], ramp[-1][0])
        s = cairo.ImageSurface.create_for_data(memoryview(buf.reshape(-1)), cairo.FORMAT_RGB24, W, H, W * 4); c = cairo.Context(s); p = mix("p")
        C.tint(buf, trail, W * H, np.array(o["line"], np.uint8), .8) if ocean else C.glow(buf, trail, W * H)
        if k % 3 == 0 or run_lines is None: p = soft(p, 3); g = contourpy.contour_generator(gx, gy, p); run_lines = [(lv, g.lines(lv)) for lv in range(940, 1061, 8)]
        c.set_line_join(1)
        for lv, ls in ([] if o.get("depth") else run_lines):
            for l in ls:
                if len(l) > 12: c.move_to(*l[0]); [c.line_to(*q) for q in l[1::2]]
        c.set_source_rgba(*((.75, .85, .95, .38) if o.get("pal") == "lead" else (.02, .07, .13, .5))); c.set_line_width(1.5); c.stroke()
        c.set_source_surface(base, 0, 0); c.paint()
        for w_, h0, xs, ys, ps in [] if o.get("depth") else marks:
            z = h - h0; n_ = len(xs) - 1; end = h0 + n_ >= AHEAD; fade = min(1, (z + 3) / 3 if h0 > -BACK else 1, 1 if end else (n_ + 6 - z) / 5)          # it comes up in three hours and goes in five, after the centre itself is gone
            if fade <= 0: continue
            z = float(np.clip(z, 0, n_)); X0, Y0 = np.interp(z, range(n_ + 1), xs), np.interp(z, range(n_ + 1), ys); v_ = ps.min() if w_ == "L" else ps.max()          # one number for its whole life: the deepest a low gets, the highest a high gets (Freegrass)
            if 40 < X0 < W - 40 and 112 < Y0 < H - 110:
                col = (.95, .16, .12) if w_ == "L" else (.1, .33, .8); c.push_group(); text(c, X0, Y0, w_, 36, col, halo=(1, 1, 1, .9), middle=True); text(c, X0, Y0 + 30, f"{v_:.0f}", 20, col, halo=(1, 1, 1, .9), middle=True); c.pop_group_to_source(); c.paint_with_alpha(fade)
        # the words: what, when, and where we are in the week
        t = zero + dt.timedelta(hours=h); c.set_source_rgba(.03, .09, .16, .78); c.rectangle(0, 0, W, 74); c.fill(); c.rectangle(0, H - 58, W, 58); c.fill()
        text(c, 26, 48, o["name"], 30); when = f"{t:%A} {t.day} {t:%B}"; text(c, W / 2 - 200, 47, when, 28); text(c, W / 2 + 330, 47, f"{t.hour:02d}:00 UTC", 28); text(c, W - 190, 44, "forecast" if h > 0 else "now" if h == 0 else "past", 26, (1, .76, .3) if h > 0 else (.62, .86, 1))
        if not o.get("depth"): text(c, W - 262, 66, "L and H: the lowest and highest they get", 11.5, (.8, .87, .93), bold=False)
        x0, x1 = 26, W / 2 - 60; f1 = x0 + (x1 - x0) * BACK / (BACK + AHEAD); y = H - 24; c.set_source_rgba(.62, .86, 1, .5); c.rectangle(x0, y, f1 - x0, 6); c.fill(); c.set_source_rgba(1, .76, .3, .5); c.rectangle(f1, y, x1 - f1, 6); c.fill(); c.set_source_rgb(1, 1, 1); c.arc(x0 + (x1 - x0) * k / (n - 1), y + 3, 8, 0, 7); c.fill()
        for q in range(-BACK, AHEAD + 1):
            m = zero + dt.timedelta(hours=q)
            if m.hour == 12 and q > -BACK + 5: text(c, x0 + (x1 - x0) * (q + BACK) / (BACK + AHEAD), H - 38, f"{m:%a} {m.day}", 15, bold=False, middle=True)
        b0, b1 = W / 2 + 10, W - 250; lo, hi = o["ticks"][0], o["ticks"][-1]; bar = cairo.LinearGradient(b0, 0, b1, 0); ocean or [bar.add_color_stop_rgb((v - lo) / (hi - lo), *[z / 255 for z in lut[int(np.clip((v - vals[0]) / (vals[-1] - vals[0]) * 255, 0, 255))]]) for v in np.linspace(lo, hi, 40)]; ocean and [bar.add_color_stop_rgb(q, *[z / 255 for z in lut2[int(np.clip((np.interp(q, np.linspace(0, 1, len(o["at"])), o["at"]) - lo_) / (hi_ - lo_) * 253 + 2, 2, 255))]]) for q in np.linspace(0, 1, 60)]; c.rectangle(b0, H - 20, b1 - b0, 9); c.set_source(bar); c.fill()
        if o.get("depth"):
            for m, q in enumerate(DEEP_): paint_c = [int(q[i:i + 2], 16) / 255 for i in (1, 3, 5)]; c.set_source_rgb(*paint_c); c.rectangle(b0 + (b1 - b0) * m / 6, H - 20, (b1 - b0) / 6 + .5, 9); c.fill()
        for m, v_ in enumerate(o["ticks"]) if o.get("depth") else []: text(c, b0 + (b1 - b0) * m / 6 + 12, H - 34, f"{v_:,}", 14, bold=False, middle=True)
        for v_ in [] if o.get("depth") else o["ticks"]: text(c, b0 + (b1 - b0) * (float(np.interp(v_, o["at"], np.linspace(0, 1, len(o["at"])))) if ocean else (v_ - lo) / (hi - lo)), H - 34, f"{v_:g}".replace("-", "−"), 14, bold=False, middle=True)
        text(c, b1 + 16, H - 34, o["unit"].split(" at ")[0].replace("metres per second", "m/s") + ("" if ocean else ", pink: ice edge"), 13.5, bold=False); text(c, b1 + 16, H - 13, ("US Navy HYCOM" + ("" if o.get("drift") else " + " + SOURCE) if ocean else SOURCE + " · ASIF Charts"), 13.5, bold=False)
        s.flush(); ff.stdin.write(buf.tobytes())
        if k % (2 * PER) == 0: s.write_to_png(str(small / f"{k // (2 * PER):03d}.png"))
        if k == BACK * PER: s.write_to_png(str(TMP / "now.png"))
    ff.stdin.close(); ff.wait(); subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(TMP / "now.png"), "-q:v", "3", str(OUT / f"{key}.jpg")], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "10", "-i", str(small / "%03d.png"), "-filter_complex", "scale=900:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=160:stats_mode=full[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle", "-loop", "0", str(OUT / f"{key}.gif")], check=True)
    print(key, n, "pictures", round(mp4.stat().st_size / 1e6, 1), "MB video", round((OUT / f"{key}.gif").stat().st_size / 1e6, 1), "MB gif", flush=True)


if __name__ == "__main__":
    if "data" in sys.argv:                               # fields kept from an earlier run, to try the drawing
        z = np.load("data.npz"); got = ([(int(h), {q: z[q][i].astype(np.float32) for q in "tuvp"}) for i, h in enumerate(z["h"])], dt.datetime.fromisoformat(str(z["zero"])), z["ice"], None)
    else:
        SOURCE = "NOAA GFS" if "gfs" in sys.argv else "ECMWF"; got = load_gfs() if "gfs" in sys.argv else load(); np.savez_compressed("data.npz", h=[q[0] for q in got[0]], zero=got[1].isoformat(), ice=got[2], **{q: np.stack([x[1][q] for x in got[0]]).astype(np.float16) for q in "tuv"}, p=np.stack([x[1]["p"] for x in got[0]]).astype(np.float32))
    for key in [a for a in sys.argv[1:] if a in FILMS] or FILMS: film(key, *got)
