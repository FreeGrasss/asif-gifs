#!/usr/bin/env python3
"""The numbers for the globe (globe.html in asif-charts-demo), the whole world on a grid of one degree, as pictures without loss.
  globe.py weather   NOAA GFS, every 3 hours, two days back and five ahead: <time>.webp (red temperature, green and blue the wind),
                     <time>j.webp (the wind at 250 hPa, and moisture), <time>p.webp (pressure in two bytes), <time>r.webp (rain and snow falling, snow on the ground)
  globe.py ecmwf | gdps | ukmo   the same maps from ECMWF (open data, the copy at Google), Canada's GDPS and the UK Met Office, in a folder of that name
  globe.py sea       waves from NOAA's GFS-Wave every 3 hours (sea/<time>w.webp, half a degree), currents and water temperature from NOAA's RTOFS, a map a day (sea/<time>c.webp, a quarter of a degree)
  globe.py air       NASA GEOS-CF, once a day, five days ahead: methane, CO2, carbon monoxide, ozone, NO2, SO2, smoke and dust, a picture each
Row 0 is the most northern row, column 0 begins at Greenwich. The folder h beside the weather maps holds the same in half a degree, for who zooms in. What a byte means is in weather.json and air.json ("r": range, "p": power). Highs and lows are followed from map to map here."""
import datetime as dt, json, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from PIL import Image
sys.path.insert(0, str(Path(__file__).resolve().parent.parent)); import forecast as fc
OUT = Path("site/globe"); OUT.mkdir(parents=True, exist_ok=True); SITE = "https://freegrasss.github.io/asif-gifs/globe/"; BACK, AHEAD, STEP = 48, 120, 3
now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None, minute=0, second=0, microsecond=0)
byte = lambda a, lo, hi, p=1: np.clip(np.round(np.clip((a - lo) / (hi - lo), 0, 1) ** (1 / p) * 255), 0, 255).astype(np.uint8)
save = lambda name, *c: Image.fromarray(np.dstack(c) if len(c) > 1 else c[0]).save(OUT / name, lossless=True, quality=90, method=6)

# ---------------------------------------------------------------- weather
GFS = {("TMP", "2 m above ground"): "t", ("UGRD", "10 m above ground"): "u", ("VGRD", "10 m above ground"): "v", ("ICEC", "surface"): "ice", ("UGRD", "250 mb"): "ju", ("VGRD", "250 mb"): "jv",
       ("PWAT", "entire atmosphere (considered as a single layer)"): "w", ("PRMSL", "mean sea level"): "p", ("PRATE", "surface"): "r", ("SNOD", "surface"): "s", ("HGT", "surface"): "z"}
R = {"t": (-70, 50, 1), "u": (-50, 50, 1), "j": (-120, 120, 1), "w": (0, 75, 1), "r": (0, 20, 2), "s": (0, 3, 2), "p": (850, 1106, 1), "wave": (0, 16, 2), "dir": (-20, 20, 1), "cur": (-3, 3, 2), "sst": (-2, 34, 1)}
ORDER = [("temp", "t"), ("wind", "u"), ("jet", "ju"), ("rain", "r"), ("water", "w"), ("press", "p"), ("snow", "s")]
CUT = {}
def share(lo, step, n, a, b, m, turn=False):
    """how much of every cell of the source (centres lo + k * step) lies in each of m equal cells from a to b"""
    key = (round(lo, 5), round(step, 5), n, a, b, m, turn)
    if key not in CUT:
        d = (b - a) / m; e = a + d * np.arange(m); f, g = np.minimum(e, e + d)[:, None], np.maximum(e, e + d)[:, None]; c = lo + step * np.arange(n); h = abs(step) / 2; w = np.zeros((m, n))
        for q in ((-720, -360, 0, 360, 720) if turn else (0,)): w += np.clip(np.minimum(g, c + q + h) - np.maximum(f, c + q - h), 0, None)
        CUT[key] = w.astype(np.float32)
    return CUT[key]
def cells(f, per):
    """f = (numbers, first latitude, step, first longitude, step) to cells of 1/per degree, every cell the mean of what lies in it; what is missing (nan) stays out of the mean"""
    a, la, dla, lo, dlo = f; A, B = share(la, dla, a.shape[0], 90, -90, 180 * per), share(lo, dlo, a.shape[1], 0, 360, 360 * per, True); ok = np.isfinite(a); a = np.where(ok, a, 0).astype(np.float32)
    if ok.all(): q = A @ a @ B.T; return q / (A.sum(1)[:, None] * B.sum(1)[None])
    n = A @ ok.astype(np.float32) @ B.T; full = A.sum(1)[:, None] * B.sum(1)[None]
    with np.errstate(all="ignore"): return np.where(n > .3 * full, (A @ a @ B.T) / n, np.nan)
def grib(data):
    import eccodes as e
    g = e.codes_new_from_message(data); K = lambda k: e.codes_get(g, k); v = e.codes_get_values(g).reshape(K("Nj"), K("Ni")); v = np.where(v == K("missingValue"), np.nan, v); s = 1 if K("jScansPositively") else -1
    f = v, K("latitudeOfFirstGridPointInDegrees"), s * K("jDirectionIncrementInDegrees"), K("longitudeOfFirstGridPointInDegrees"), K("iDirectionIncrementInDegrees"); e.codes_release(g); return f
def two(p, fine):                                                       # pressure in two bytes; the fine maps in steps of 1/32 hPa, a lot smaller
    w = np.clip(np.round((p - 850) * 256), 0, 65535).astype(np.uint16); w = (w + 4) & 0xfff8 if fine else w; return (w >> 8).astype(np.uint8), (w & 255).astype(np.uint8)
def write(folder, n, raw):
    """raw: name -> field, in the units of R. Writes the maps of one degree and of half a degree, gives back those of one degree"""
    out = {}
    for per, sub in ((1, folder), (2, folder + "h/")):
        (OUT / sub).mkdir(parents=True, exist_ok=True); g = {k: np.nan_to_num(cells(f, per)) for k, f in raw.items()}; o = np.zeros((180 * per, 360 * per), np.uint8); out = out or g; b = lambda k, r: byte(g[k], *R[r]) if k in g else o
        save(sub + n + ".webp", b("t", "t"), b("u", "u"), b("v", "u"))
        if "ju" in g or "w" in g: save(sub + n + "j.webp", b("ju", "j"), b("jv", "j"), b("w", "w"))
        save(sub + n + "p.webp", *two(g["p"], per > 1), o)
        if "r" in g: save(sub + n + "r.webp", b("r", "r"), b("s", "s"), o)
    return out
def far(a, b): p, q = np.radians(a[:2]), np.radians(b[:2]); return 6371 * np.arccos(np.clip(np.sin(p[1]) * np.sin(q[1]) + np.cos(p[1]) * np.cos(q[1]) * np.cos(p[0] - q[0]), -1, 1))
def centres(p, land):
    """highs and lows: the lowest or highest spot within 1000 km, clearly deeper or higher than around it, not over high land (there the pressure at sea level is only a sum on paper)"""
    big = np.vstack([np.roll(p, 180, 1)[:12][::-1], p, np.roll(p, 180, 1)[-12:][::-1]]); big = np.hstack([big[:, -60:], big, big[:, :60]]); from math import cos, radians; out = []
    k = np.array([1, 2, 1]) / 4
    for _ in range(3): big[1:-1] = k[0] * big[:-2] + k[1] * big[1:-1] + k[2] * big[2:]; big[:, 1:-1] = k[0] * big[:, :-2] + k[1] * big[:, 1:-1] + k[2] * big[:, 2:]
    for y in range(8, 172):
        la = 89.5 - y; h = 7; w = min(58, int(h / max(.12, cos(radians(la))))); Y = y + 12
        for sign, kind in ((1, "L"), (-1, "H")):
            row = sign * big[Y, 60:420]; near = row <= np.minimum(np.minimum(sign * big[Y - 1, 60:420], sign * big[Y + 1, 60:420]), np.minimum(sign * big[Y, 59:419], sign * big[Y, 61:421]))
            for x in np.where(near)[0]:
                box = sign * big[Y - h:Y + h + 1, 60 + x - w:61 + x + w]; v = sign * big[Y, 60 + x]
                if v > box.min() + 1e-9: continue
                edge = np.concatenate([box[0], box[-1], box[:, 0], box[:, -1]]).min() - v
                if edge < (4 if kind == "L" else 2.5) or land[y, x] > 1300 or (kind == "H" and p[y, x] < 1020) or (kind == "L" and p[y, x] > 1008): continue
                out.append([kind, x + .5, la, float(p[y, x])])
    return out
def follow(maps):
    """the same centre in the next map: the nearest of its kind within 550 km (3 hours); one map may be missed"""
    tracks = []
    for i, m in enumerate(maps):
        free = list(m); live = sorted((far(c[1:3], t["at"][-1][1:3]), a, b) for a, t in enumerate(tracks) if i - t["at"][-1][0] <= 2 for b, c in enumerate(m) if c[0] == t["k"]); A, B = set(), set()
        for d, a, b in live:
            if d > 550 or a in A or b in B: continue
            tracks[a]["at"].append([i, m[b][1], m[b][2], m[b][3]]); A.add(a); B.add(b)
        tracks += [{"k": c[0], "at": [[i, *c[1:]]]} for b, c in enumerate(m) if b not in B]
    keep = [t for t in tracks if t["at"][-1][0] - t["at"][0][0] >= 5]
    for t in keep:                                                      # a calm path: the mean of five maps, on the ball
        a = np.array(t["at"]); lo, la = np.radians(a[:, 1]), np.radians(a[:, 2]); v = np.c_[np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)]; s = np.array([v[max(0, j - 2):j + 3].mean(0) for j in range(len(v))]); s /= np.linalg.norm(s, axis=1)[:, None]
        t["at"] = [[int(q[0]), round(float(np.degrees(np.arctan2(c[1], c[0]))) % 360, 1), round(float(np.degrees(np.arcsin(c[2]))), 1), round(q[3])] for q, c in zip(a, s)]
    return keep
GFS_URL = "https://noaa-gfs-bdp-pds.s3.amazonaws.com/gfs.{r:%Y%m%d}/{r:%H}/{w}".format; zero = now.replace(hour=now.hour // 3 * 3)
def newest(url, every=6, back=6):
    """the newest run that is there; url(run) is something that only a complete run has"""
    run = now.replace(hour=now.hour // every * every)
    for _ in range(back):
        try: fc.fetch(url(run), tries=2, t=60); return run
        except Exception as e: print("not there:", url(run)[-90:], repr(e)[-120:], flush=True); run -= dt.timedelta(hours=every)
    raise RuntimeError("no run found")
def step_of(t, run, every=6, spin=3):                                   # what has been comes from the first hours of older runs
    r = run if t > run else t - dt.timedelta(hours=spin); r = r.replace(hour=r.hour // every * every); return r, int((t - r).total_seconds() // 3600)
def pieces(url, want):                                                  # only the wanted fields of a GRIB file at NOAA
    rows = [l.split(":") for l in fc.fetch(url + ".idx").decode().splitlines()]; got = {}
    for i, q in enumerate(rows):
        k = want.get((q[3], q[4]))
        if k and k not in got and " ave " not in q[5]: a = int(q[1]); got[k] = grib(fc.fetch(url, a, int(rows[i + 1][1]) - a))
    return got
gfs = lambda r, s: GFS_URL(r=r, w=f"atmos/gfs.t{r:%H}z.pgrb2.0p25.f{s:03d}")
scale = lambda f, k, plus=0: (f[0] * k + plus, *f[1:])
def high():                                                             # how high the land is, for the highs and lows
    r = newest(lambda r: gfs(r, 0) + ".idx"); return np.nan_to_num(cells(pieces(gfs(r, 0), {("HGT", "surface"): "z"})["z"], 1))
def make(folder, run, read, src, workers=6):
    """every 3 hours, two days back and five ahead; a map that can't be read is left out"""
    land = high()
    def one(h):
        t = zero + dt.timedelta(hours=h); n = f"{t:%Y%m%d%H}"
        try: raw = read(t); g = write(folder, n, raw)
        except Exception as e: print("left out", t, repr(e)[:160], flush=True); return None
        return f"{t:%Y-%m-%dT%H}:00Z", n, centres(g["p"].astype(float).copy(), land), [k for k, q in ORDER if q in raw], {k: (round(float(np.nanmin(a)), 2), round(float(np.nanmax(a)), 2)) for k, a in g.items()}
    with ThreadPoolExecutor(workers) as pool: rows = list(pool.map(one, range(-BACK, AHEAD + 1, STEP)))
    hl = follow([r[2] if r else [] for r in rows]); at = {i: j for j, i in enumerate(i for i, r in enumerate(rows) if r)}; good = [r for r in rows if r]
    if len(good) < 45: raise SystemExit(f"{src}: only {len(good)} maps, not used")
    for q in hl: q["at"] = [[at[c[0]], *c[1:]] for c in q["at"] if c[0] in at]
    (OUT / folder / "weather.json").write_text(json.dumps({"now": f"{zero:%Y-%m-%dT%H}:00Z", "run": f"{run:%Y-%m-%dT%H}:00Z", "src": src, "r": R, "fine": 1, "layers": [k for k, _ in ORDER if all(k in r[3] for r in good)], "frames": [r[:2] for r in good], "hl": [q for q in hl if len(q["at"]) > 1]}, separators=(",", ":")))
    print(src, run, len(good), "maps", len(hl), "centres; last map:", good[-1][4]); [print("  ", sub, round(sum(f.stat().st_size for f in (OUT / sub).glob("2*.webp")) / 1e6, 1), "MB") for sub in (folder or ".", folder + "h")]
def weather():
    run = newest(lambda r: gfs(r, AHEAD + 12) + ".idx")
    def read(t):
        r, s = step_of(t, run); g = pieces(gfs(r, s), GFS); g.pop("z"); ice = g.pop("ice"); g["t"], g["p"], g["r"] = scale(g["t"], 1, -273.15), scale(g["p"], .01), scale(g["r"], 3600)
        if t == zero: save("ice.webp", byte(np.nan_to_num(cells(ice, 1)), 0, 1))
        return g
    make("", run, read, "NOAA GFS")

# ---------------------------------------------------------------- other models
EC = lambda r, s: f"https://storage.googleapis.com/ecmwf-open-data/{r:%Y%m%d}/{r:%H}z/ifs/0p25/oper/{r:%Y%m%d%H}0000-{s}h-oper-fc"
def ec(r, s, want):                                                     # want: (name, level) -> our name
    out = {}
    for l in fc.fetch(EC(r, s) + ".index").decode().splitlines():
        q = json.loads(l); k = want.get((q["param"], q.get("levelist", "")))
        if k: out[k] = grib(fc.fetch(EC(r, s) + ".grib2", q["_offset"], q["_length"]))
    return out
def ecmwf():
    run = newest(lambda r: EC(r, AHEAD + 12) + ".index")
    def read(t):
        g = ec(*step_of(t, run), {("2t", ""): "t", ("10u", ""): "u", ("10v", ""): "v", ("u", "250"): "ju", ("v", "250"): "jv", ("tcwv", ""): "w", ("msl", ""): "p", ("tprate", ""): "r", ("sd", ""): "s", ("rsn", ""): "d"})
        g["t"], g["p"], g["r"] = scale(g["t"], 1, -273.15), scale(g["p"], .01), scale(g["r"], 3600); d = g.pop("d")[0]; g["s"] = (g["s"][0] * 1000 / np.clip(np.nan_to_num(d, nan=300), 50, 900), *g["s"][1:]); return g      # snow as deep as it lies, not as water
    make("ecmwf/", run, read, "ECMWF")
def gdps():
    def url(r, s, w): return f"https://dd.weather.gc.ca/{r:%Y%m%d}/WXO-DD/model_gdps/15km/{r:%H}/{s:03d}/{r:%Y%m%dT%H}Z_MSC_GDPS_{w}_LatLon0.15_PT{s:03d}H.grib2"
    run = newest(lambda r: url(r, AHEAD + 12, "Pressure_MSL"), 12, 4); names = {"t": "AirTemp_AGL-2m", "u": "WindU_AGL-10m", "v": "WindV_AGL-10m", "ju": "WindU_IsbL-0250", "jv": "WindV_IsbL-0250", "p": "Pressure_MSL", "r": "PrecipRate_Sfc", "s": "SnowDepth_Sfc"}
    def read(t):
        r, s = step_of(t, run, 12); g = {k: grib(fc.fetch(url(r, s, w))) for k, w in names.items()}; g["t"], g["p"], g["r"] = scale(g["t"], 1, -273.15), scale(g["p"], .01), scale(g["r"], 3600); return g
    make("gdps/", run, read, "Canada GDPS", 4)
def ukmo():
    import netCDF4 as nc
    def url(r, s, w): t = r + dt.timedelta(hours=s); return f"https://met-office-atmospheric-model-data.s3.amazonaws.com/global-deterministic-10km/{r:%Y%m%dT%H}00Z/{t:%Y%m%dT%H}00Z-PT{s:04d}H00M-{w}.nc"
    run = newest(lambda r: url(r, AHEAD + 12, "pressure_at_mean_sea_level"), 12, 4)
    def field(r, s, w):
        d = nc.Dataset("x", memory=fc.fetch(url(r, s, w))); v = next(x for x in d.variables.values() if x.ndim == 2 and x.shape[1] > 999); la, lo = d["latitude"][:], d["longitude"][:]; f = np.ma.filled(v[:].astype(np.float32), np.nan), float(la[0]), float(la[-1] - la[0]) / (len(la) - 1), float(lo[0]), float(lo[-1] - lo[0]) / (len(lo) - 1); d.close(); return f
    lock = __import__("threading").Lock()                               # the netCDF library can do only one file at a time
    def read(t):
        r, s = step_of(t, run); data = {}
        with lock: g = {k: field(r, s, w) for k, w in {"t": "temperature_at_screen_level", "p": "pressure_at_mean_sea_level", "r": "precipitation_rate", "f": "wind_speed_at_10m", "d": "wind_direction_at_10m"}.items()}
        f, d = g.pop("f"), np.radians(g.pop("d")[0]); g["u"], g["v"] = (-f[0] * np.sin(d), *f[1:]), (-f[0] * np.cos(d), *f[1:]); g["t"], g["p"], g["r"] = scale(g["t"], 1, -273.15), scale(g["p"], .01), scale(g["r"], 3.6e6); return g
    make("ukmo/", run, read, "UK Met Office", 2)

# ---------------------------------------------------------------- the sea
signed = lambda a, m, p: np.clip(np.round(128 + 127 * np.sign(a) * np.clip(np.abs(a) / m, 0, 1) ** (1 / p)), 1, 255)
def spread(a, n=6):                                                     # give the land beside the sea the value of the sea, so that a smooth picture has no false edge there
    a = a.copy()
    for _ in range(n):
        q = np.pad(a, 1, constant_values=np.nan); q[1:-1, 0], q[1:-1, -1] = a[:, -1], a[:, 0]; near = np.stack([q[:-2, 1:-1], q[2:, 1:-1], q[1:-1, :-2], q[1:-1, 2:]]); ok = np.isfinite(near); k = ok.sum(0); hole = ~np.isfinite(a) & (k > 0); a[hole] = (np.where(ok, near, 0).sum(0) / np.maximum(k, 1))[hole]
    return a
def sea():
    (OUT / "sea").mkdir(exist_ok=True); url = lambda r, s: GFS_URL(r=r, w=f"wave/gridded/gfswave.t{r:%H}z.global.0p25.f{s:03d}.grib2"); run = newest(lambda r: url(r, AHEAD + 12) + ".idx")
    def wave(h):
        t = zero + dt.timedelta(hours=h); n = f"{t:%Y%m%d%H}"
        try: g = pieces(url(*step_of(t, run)), {("HTSGW", "surface"): "h", ("PERPW", "surface"): "T", ("DIRPW", "surface"): "d"})
        except Exception as e: print("left out", t, repr(e)[:160]); return None
        d = np.radians(g["d"][0]); c = 9.81 * g["T"][0] / (4 * np.pi); U, V = [cells((q, *g["d"][1:]), 2) for q in (-c * np.sin(d), -c * np.cos(d))]     # waves in deep water travel as a group at half the speed of a single one; DIRPW is where they come from
        H = cells(g["h"], 2); save(f"sea/{n}w.webp", byte(np.nan_to_num(spread(H, 3)), *R["wave"]), *(np.where(np.isfinite(q), signed(q, 20, 1), 128).astype(np.uint8) for q in (U, V))); return f"{t:%Y-%m-%dT%H}:00Z", n, round(float(np.nanmax(H)), 1), round(float(np.nanmax(np.hypot(U, V))), 1)
    with ThreadPoolExecutor(6) as pool: waves = [r for r in pool.map(wave, range(-BACK, AHEAD + 1, STEP)) if r]
    print("waves", len(waves), "highest", max(r[2] for r in waves), "fastest", max(r[3] for r in waves), round(sum(f.stat().st_size for f in OUT.glob("sea/*w.webp")) / 1e6, 1), "MB", flush=True)
    # currents and water temperature: NOAA's ocean model RTOFS, one run a day, a twelfth of a degree, brought back to a quarter. (ECMWF has currents too, but none under the ice.)
    import netCDF4 as nc; from scipy.spatial import cKDTree
    rt = lambda r, s: f"https://nomads.ncep.noaa.gov/pub/data/nccf/com/rtofs/prod/rtofs.{r:%Y%m%d}/rtofs_glo_2ds_f{s:03d}_prog.nc"; day = now.replace(hour=0); cr = None
    for _ in range(4):
        try: fc.fetch(rt(day, 156), 0, 8, t=60, tries=2); cr = day; break
        except Exception as e: print("not there:", day, repr(e)[-120:]); day -= dt.timedelta(days=1)
    noon = zero.replace(hour=12); land = None; days = []; near = None; ball = lambda la, lo: np.stack([np.cos(np.radians(la)) * np.cos(np.radians(lo)), np.cos(np.radians(la)) * np.sin(np.radians(lo)), np.sin(np.radians(la))], -1)
    for k in range(-3, 7) if cr else ():
        t = noon + dt.timedelta(days=k)
        if not (-BACK - 24 < (t - zero).total_seconds() / 3600 < AHEAD + 24): continue
        r = min(cr, t.replace(hour=0)); s = int((t - r).total_seconds() // 3600)
        try: d = nc.Dataset("x", memory=fc.fetch(rt(r, s), t=300, tries=3))
        except Exception as e: print("left out", t, repr(e)[:160], flush=True); continue
        if near is None:                                                # which points of the model lie in which cell; close to the Pole, where the cells are tiny, the nearest four
            la, lo = np.ma.filled(d["Latitude"][:], np.nan).astype(float).ravel(), np.ma.filled(d["Longitude"][:], np.nan).astype(float).ravel() % 360; cell = np.clip(((90 - la) * 4).astype(int), 0, 719) * 1440 + np.clip((lo * 4).astype(int), 0, 1439); top = 48
            far_n = np.flatnonzero(la > 77); y, x = np.mgrid[0:top, 0:1440]; dist, idx = cKDTree(ball(la[far_n], lo[far_n])).query(ball(90 - (y.ravel() + .5) / 4, (x.ravel() + .5) / 4), 4); near = far_n[idx]
        def bring(name):
            q = np.ma.filled(np.squeeze(d[name][:]).astype(float), np.nan).ravel(); q[np.abs(q) > 100] = np.nan; ok = np.isfinite(q); n = np.bincount(cell, ok, 720 * 1440); out = np.bincount(cell, np.where(ok, q, 0), 720 * 1440); whole = np.bincount(cell, minlength=720 * 1440)
            with np.errstate(all="ignore"): out = np.where(n >= .5 * np.maximum(whole, 1), out / n, np.nan).reshape(720, 1440); p = q[near]; m = np.isfinite(p).sum(1); out[:top] = np.where(m > 1, np.nansum(p, 1) / np.maximum(m, 1), np.nan).reshape(top, 1440)
            return out
        U, V, S = bring("u_velocity"), bring("v_velocity"), bring("sst"); d.close(); ok = np.isfinite(U) & np.isfinite(V)
        n = f"{t:%Y%m%d%H}"; save(f"sea/{n}c.webp", *(np.where(ok, signed(q, 3, 2), 0).astype(np.uint8) for q in (np.nan_to_num(U), np.nan_to_num(V))), byte(np.nan_to_num(spread(S, 6), nan=-2), *R["sst"])); days.append([f"{t:%Y-%m-%dT%H}:00Z", n]); print("currents", n, "run", f"{r:%d}", s, "fastest", round(float(np.nanmax(np.hypot(U, V))), 2), "sea", round(float(ok.mean()), 3), "water", round(float(np.nanmin(S)), 1), round(float(np.nanmax(S)), 1), flush=True)
        if land is None: land = ok; save("sea/land.webp", (~ok * 255).astype(np.uint8))
    print("currents", round(sum(f.stat().st_size for f in OUT.glob("sea/*c.webp")) / 1e6, 1), "MB"); cr = cr or run
    (OUT / "sea" / "sea.json").write_text(json.dumps({"run": f"{run:%Y-%m-%dT%H}:00Z", "crun": f"{cr:%Y-%m-%dT%H}:00Z", "r": {k: R[k] for k in ("wave", "dir", "cur", "sst")}, "waves": [r[:2] for r in waves], "currents": days}, separators=(",", ":")))

# ---------------------------------------------------------------- gases, smoke and dust
NASA = "https://opendap.nccs.nasa.gov/dods/gmao/geos-cf/v2/fcst/"; GHG, COL = "ghg_inst_3hr_glo_L1440x721_v72", "xgc_tavg_1hr_glo_L1440x721_slv"
GAS = {"ch4": (GHG, ("xch4",), 1e9, None, 1), "co2": (GHG, ("xco2",), 1e6, None, 1), "co": (COL, ("totcol_co",), 1e-3, (.4, 5, 1.5), 0), "o3": (COL, ("totcol_o3",), 1, (100, 500, 1), 0),
       "no2": (COL, ("totcol_no2",), 1, (0, 30, 2), 0), "so2": (COL, ("totcol_so2",), 1, (0, 60, 2.5), 0), "smoke": (COL, ("aod550_bc", "aod550_oc"), 1, (0, 1.5, 2), 0), "dust": (COL, ("aod550_dust",), 1, (0, 2, 2), 0)}
def air():
    import netCDF4 as nc
    def tries(f, n=4):
        for k in range(n):
            try: return f()
            except Exception as e:
                if k == n - 1: raise
                print("  again:", repr(e)[:120]); time.sleep(20 * (k + 1))
    web = lambda n: urllib.request.urlopen(urllib.request.Request(SITE + n, headers={"User-Agent": "ASIF Charts"}), timeout=60).read()
    def keep(old):
        whole = []
        for f in old["frames"]:                                         # an hour that is not there for every gas is left out
            try: got = {g: tries(lambda g=g: web(f"{g}{f[1]}.webp"), 2) for g in old["gas"]}
            except Exception as e: print("left out", f, repr(e)[:90]); continue
            for g, b in got.items(): (OUT / f"{g}{f[1]}.webp").write_bytes(b)
            whole.append(f)
        old["frames"] = whole
        if len(whole) < 10: raise SystemExit("the old gases are not complete")
        (OUT / "air.json").write_text(json.dumps(old, separators=(",", ":"))); print("kept the run of", old["run"])
    try: old = json.loads(web("air.json"))
    except Exception: old = None
    try:
        d = {k: tries(lambda k=k: nc.Dataset(NASA + k + ".latest")) for k in (GHG, COL)}; T = {k: [dt.datetime(*x.timetuple()[:5]) for x in nc.num2date(v["time"][:], v["time"].units)] for k, v in d.items()}; run = f"{T[GHG][0]:%Y-%m-%dT%H}:00Z"
        if old and old["run"] == run: return keep(old)                  # nothing new: don't ask NASA for it again
        times = T[GHG]; gas = {}; places = {}
        for k in (GHG, COL):                                            # where each of these hours lies in the file: always the same number of steps apart (the second file is a mean per hour, at half past)
            q = [int(np.argmin([abs((x - t).total_seconds()) for x in T[k]])) for t in times]; step = int(np.median(np.diff(q))); mid = len(q) // 2; places[k] = [q[mid] + (i - mid) * step for i in range(len(q))]
        use = [i for i in range(len(times)) if all(0 <= places[k][i] < len(T[k]) for k in places)]; times = [times[i] for i in use]; places = {k: [v[i] for i in use] for k, v in places.items()}; print("hours", len(times), "of", len(T[GHG]), {k[:3]: (str(v[0]), str(v[-1]), len(v)) for k, v in T.items()}, flush=True)
        for g, (src, names, k, r, _) in GAS.items():
            t0 = time.time(); at = places[src]; step = at[1] - at[0]; maps = []
            for i in range(0, len(times), 5):
                part = at[i:i + 5]
                def ask(): return sum(np.ma.filled(d[src][n][part[0]:part[-1] + 1:max(1, step), ::2, ::2].astype(float), np.nan) for n in names)
                a = tries(ask) * k; a = a[:len(part)]; assert len(a) == len(part), "an hour is missing"; a = a[:, :360][:, ::-1]; a = np.roll(a, -360, 2)              # north up, from Greenwich
                maps += list(np.nanmean(a.reshape(len(a), 180, 2, 360, 2), (2, 4)))
            m = np.array(maps); q = np.nanpercentile(m, [0, .5, 5, 50, 95, 99.5, 100])
            if r is None: s = 10 if g == "ch4" else 1; r = (float(np.floor(q[2 if g == "ch4" else 1] / s) * s), float(np.ceil(q[5] / s) * s), .55 if g == "ch4" else 1)   # methane: more colours for the north, where the numbers lie close together
            for t, a in zip(times, m): save(f"{g}{t:%Y%m%d%H}.webp", byte(np.nan_to_num(a, nan=r[0]), *r))
            gas[g] = r; print(g, "range", r, "seen", q.round(2), round(time.time() - t0), "s", round(sum(f.stat().st_size for f in OUT.glob(g + "2*.webp")) / 1e6, 2), "MB", flush=True)
        (OUT / "air.json").write_text(json.dumps({"run": run, "gas": gas, "frames": [[f"{t:%Y-%m-%dT%H}:00Z", f"{t:%Y%m%d%H}"] for t in times]}, separators=(",", ":")))
    except Exception as e:
        print("NASA did not answer:", repr(e)[:200])
        if old and (now - dt.datetime.fromisoformat(old["run"][:16])).days < 4: keep(old)
if __name__ == "__main__": {"weather": weather, "air": air, "sea": sea, "ecmwf": ecmwf, "gdps": gdps, "ukmo": ukmo}[sys.argv[1]]()
