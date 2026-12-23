#!/usr/bin/env python3
"""The numbers for the globe (globe.html in asif-charts-demo), the whole world on a grid of one degree, as pictures without loss.
  globe.py weather   NOAA GFS, every 3 hours, two days back and five ahead: <time>.webp (red temperature, green and blue the wind),
                     <time>j.webp (the wind at 250 hPa, and moisture), <time>p.webp (pressure in two bytes), <time>r.webp (rain and snow falling, snow on the ground)
  globe.py air       NASA GEOS-CF, once a day, five days ahead: methane, CO2, carbon monoxide, ozone, NO2, SO2, smoke and dust, a picture each
Row 0 is 89.5 N, column 0 is 0.5 E. What a byte means is in weather.json and air.json ("r": range, "p": power). Highs and lows are followed from map to map here."""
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
WANT = {("TMP", "2 m above ground"): "t", ("UGRD", "10 m above ground"): "u", ("VGRD", "10 m above ground"): "v", ("ICEC", "surface"): "ice", ("UGRD", "250 mb"): "ju", ("VGRD", "250 mb"): "jv",
        ("PWAT", "entire atmosphere (considered as a single layer)"): "w", ("PRMSL", "mean sea level"): "p", ("PRATE", "surface"): "r", ("SNOD", "surface"): "s", ("HGT", "surface"): "z"}
R = {"t": (-70, 50, 1), "u": (-50, 50, 1), "j": (-120, 120, 1), "w": (0, 75, 1), "r": (0, 20, 2), "s": (0, 3, 2), "p": (850, 1106, 1)}
coarse = lambda a: a[:720].reshape(180, 4, 360, 4).mean((1, 3))         # mean of 4 by 4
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
def weather():
    import eccodes
    url = lambda r, s: f"https://noaa-gfs-bdp-pds.s3.amazonaws.com/gfs.{r:%Y%m%d}/{r:%H}/atmos/gfs.t{r:%H}z.pgrb2.0p25.f{s:03d}"; run = now.replace(hour=now.hour // 6 * 6)
    for _ in range(6):
        try: fc.fetch(url(run, AHEAD + 12) + ".idx", tries=1, t=30); break
        except Exception: run -= dt.timedelta(hours=6)
    zero = now.replace(hour=now.hour // 3 * 3)
    def one(h):
        t = zero + dt.timedelta(hours=h); r = run if t > run else t - dt.timedelta(hours=3); r = r.replace(hour=r.hour // 6 * 6); s = int((t - r).total_seconds() // 3600); rows = [l.split(":") for l in fc.fetch(url(r, s) + ".idx").decode().splitlines()]; got = {}
        for i, q in enumerate(rows):
            k = WANT.get((q[3], q[4]))
            if not k or k in got or " ave " in q[5]: continue
            a = int(q[1]); b = int(rows[i + 1][1]); g = eccodes.codes_new_from_message(fc.fetch(url(r, s), a, b - a)); v = eccodes.codes_get_values(g).reshape(721, 1440); miss = eccodes.codes_get(g, "missingValue"); got[k] = coarse(np.where(v == miss, 0, v)); eccodes.codes_release(g)
        n = f"{t:%Y%m%d%H}"; p = got["p"] / 100; w = np.clip(np.round((p - 850) * 256), 0, 65535).astype(np.uint16); zero8 = np.zeros((180, 360), np.uint8)
        save(n + ".webp", byte(got["t"] - 273.15, *R["t"]), byte(got["u"], *R["u"]), byte(got["v"], *R["u"])); save(n + "j.webp", byte(got["ju"], *R["j"]), byte(got["jv"], *R["j"]), byte(got["w"], *R["w"]))
        save(n + "p.webp", (w >> 8).astype(np.uint8), (w & 255).astype(np.uint8), zero8); save(n + "r.webp", byte(got["r"] * 3600, *R["r"]), byte(got["s"], *R["s"]), zero8)
        if h == 0: save("ice.webp", byte(got["ice"], 0, 1))
        return f"{t:%Y-%m-%dT%H}:00Z", n, centres(p.copy(), got["z"])
    with ThreadPoolExecutor(6) as pool: rows = list(pool.map(one, range(-BACK, AHEAD + 1, STEP)))
    hl = follow([r[2] for r in rows]); (OUT / "weather.json").write_text(json.dumps({"now": f"{zero:%Y-%m-%dT%H}:00Z", "run": f"{run:%Y-%m-%dT%H}:00Z", "r": R, "frames": [r[:2] for r in rows], "hl": hl}, separators=(",", ":")))
    print(len(rows), "maps", len(hl), "centres", {k: round(sum(f.stat().st_size for f in OUT.glob("*" + k + ".webp")) / 1e6, 1) for k in ("0", "j", "p", "r")})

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
        for g in old["gas"]:
            for _, n in old["frames"]: (OUT / f"{g}{n}.webp").write_bytes(tries(lambda: web(f"{g}{n}.webp")))
        (OUT / "air.json").write_text(json.dumps(old, separators=(",", ":"))); print("kept the run of", old["run"])
    try: old = json.loads(web("air.json"))
    except Exception: old = None
    try:
        d = {k: tries(lambda k=k: nc.Dataset(NASA + k + ".latest")) for k in (GHG, COL)}; T = {k: [dt.datetime(*x.timetuple()[:5]) for x in nc.num2date(v["time"][:], v["time"].units)] for k, v in d.items()}; run = f"{T[GHG][0]:%Y-%m-%dT%H}:00Z"
        if old and old["run"] == run: return keep(old)                  # nothing new: don't ask NASA for it again
        times = T[GHG]; gas = {}
        for g, (src, names, k, r, _) in GAS.items():
            t0 = time.time(); at = [int(np.argmin([abs((x - t).total_seconds()) for x in T[src]])) for t in times]; step = at[1] - at[0]; maps = []
            for i in range(0, len(times), 5):
                part = at[i:i + 5]
                def ask(): return sum(np.ma.filled(d[src][n][part[0]:part[-1] + 1:step, ::2, ::2].astype(float), np.nan) for n in names)
                a = tries(ask) * k; a = a[:, :360][:, ::-1]; a = np.roll(a, -360, 2)              # north up, from Greenwich
                maps += list(np.nanmean(a.reshape(len(a), 180, 2, 360, 2), (2, 4)))
            m = np.array(maps); q = np.nanpercentile(m, [0, .5, 5, 50, 95, 99.5, 100])
            if r is None: s = 10 if g == "ch4" else 1; r = (float(np.floor(q[2 if g == "ch4" else 1] / s) * s), float(np.ceil(q[5] / s) * s), .55 if g == "ch4" else 1)   # methane: more colours for the north, where the numbers lie close together
            for t, a in zip(times, m): save(f"{g}{t:%Y%m%d%H}.webp", byte(np.nan_to_num(a, nan=r[0]), *r))
            gas[g] = r; print(g, "range", r, "seen", q.round(2), round(time.time() - t0), "s", round(sum(f.stat().st_size for f in OUT.glob(g + "2*.webp")) / 1e6, 2), "MB", flush=True)
        (OUT / "air.json").write_text(json.dumps({"run": run, "gas": gas, "frames": [[f"{t:%Y-%m-%dT%H}:00Z", f"{t:%Y%m%d%H}"] for t in times]}, separators=(",", ":")))
    except Exception as e:
        print("NASA did not answer:", repr(e)[:200])
        if old and (now - dt.datetime.fromisoformat(old["run"][:16])).days < 4: keep(old)
if __name__ == "__main__": {"weather": weather, "air": air}[sys.argv[1]]()
