#!/usr/bin/env python3
"""
Forecast maps for the weather page of ASIF Charts: the next ten days over the Arctic, its regions and the Antarctic.

Two models, both free to use:
- ECMWF IFS, the European model (open data, CC BY 4.0), a quarter of a degree, from ECMWF's open-data files (the copy on Amazon first).
- GFS, the American model (NOAA, public domain), half a degree, through NOAA's own subsetting service (NOMADS).

For every map an animation (one picture every six hours, ten days) and a still picture of the start.
Everything is written to site/forecast/, with site/forecast.json telling the page what there is.
Never fails the run: what cannot be made is left out and said so in the log.

  python forecast.py            everything
  python forecast.py quick      a short test: three steps, Arctic only
  python forecast.py fake       made-up fields, no downloads (to test the drawing)
"""
import datetime as dt
import json
import math
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import words
from matplotlib.colors import BoundaryNorm, LinearSegmentedColormap, ListedColormap

MODE = sys.argv[1] if len(sys.argv) > 1 else "all"
SITE = Path("site")
OUT = SITE / "forecast"
WORK = Path("work_forecast")
STEPS = list(range(0, 241, 6)) if MODE not in ("quick", "fake") else [0, 6, 12, 18, 24]
FPS = 4
NAVY, RED = "#13293d", "#e10600"
C = 6371.0 * (1 + math.sin(math.radians(70)))        # polar stereographic, true at 70 degrees, as on the ice maps
AGENT = "ASIF Charts (forum.arctic-sea-ice.net companion site)"

# Views. North: Greenland at the bottom, as on the ice maps (45 W points down). South: the Atlantic at the top.
# 'centre' is in km on the flat map (x to the right, y up), 'half' is half the width in km, 'res' the size of a cell.
VIEWS = {
    "nhem":      dict(name="Northern hemisphere", pole=1, centre=(0, 0), half=7400, res=25),
    "arctic":    dict(name="Arctic", pole=1, centre=(0, 0), half=4000, res=20),
    "atlantic":  dict(name="Greenland Sea, Fram Strait and Barents Sea", pole=1, centre=(1250, -1050), half=1650, res=10),
    "siberia":   dict(name="Kara, Laptev and East Siberian Sea", pole=1, centre=(450, 1500), half=1700, res=10),
    "pacific":   dict(name="Beaufort, Chukchi and Bering Sea", pole=1, centre=(-1900, 1000), half=1700, res=10),
    "canada":    dict(name="Canadian Archipelago, Baffin Bay and Greenland", pole=1, centre=(-800, -1800), half=1700, res=10),
    # The world's mountain glaciers, on plain latitude-longitude maps: 'at' is the middle (latitude, longitude),
    # 'span' half the height in degrees of latitude. 'labels' are glaciers and ice caps to find your way by.
    "alps":      dict(name="The Alps", group="glaciers", pole=1, at=(46.3, 10.0), span=4.0,
                      labels=[("Mont Blanc", 45.83, 6.86), ("Aletsch", 46.5, 8.03), ("Pasterze", 47.08, 12.7)]),
    "highasia":  dict(name="High Asia: Himalaya, Karakoram, Pamir and Tibet", group="glaciers", pole=1, at=(33.5, 84.0), span=10.5,
                      labels=[("Baltoro (K2)", 35.75, 76.5), ("Khumbu (Everest)", 27.98, 86.92), ("Fedchenko", 38.8, 72.3), ("Lhasa", 29.65, 91.1)]),
    "alaska":    dict(name="Alaska and the coast ranges", group="glaciers", pole=1, at=(60.0, -144.0), span=6.0,
                      labels=[("Columbia", 61.1, -147.1), ("Malaspina", 59.9, -140.5), ("Juneau Icefield", 58.6, -134.4), ("Denali", 63.07, -151.0)]),
    "atlantic_ice": dict(name="Iceland and Norway", group="glaciers", pole=1, at=(65.0, -4.5), span=8.0,
                      labels=[("Vatnajökull", 64.4, -16.8), ("Jostedalsbreen", 61.7, 7.0), ("Svartisen", 66.65, 14.0)]),
    "patagonia": dict(name="Patagonia", group="glaciers", pole=-1, at=(-49.0, -73.5), span=6.5,
                      labels=[("Northern Icefield", -47.0, -73.5), ("Perito Moreno", -50.5, -73.05), ("Cordillera Darwin", -54.6, -69.5)]),
    "antarctic": dict(name="Antarctic", pole=-1, centre=(0, 0), half=4500, res=22.5),
}
PLACES = [("North Pole", 90, 0), ("Longyearbyen, Svalbard", 78.25, 15.47), ("Alert, Ellesmere Island", 82.5, -62.33),
          ("Station Nord, Greenland", 81.6, -16.65), ("Utqiagvik (Barrow), Alaska", 71.29, -156.77), ("Tiksi, Laptev Sea", 71.7, 128.9),
          ("Wrangel Island", 70.98, -178.65), ("Summit, Greenland ice sheet", 72.58, -38.45), ("Ostrov Vize, Kara Sea", 79.48, 76.98),
          ("Amundsen-Scott, South Pole", -90, 0), ("McMurdo, Ross Sea", -77.85, 166.67), ("Rothera, Antarctic Peninsula", -67.57, -68.12)]
STATIONS_URL = "https://freegrasss.github.io/asif-charts-demo/charts/stations/stations.json"
STATIONS = []                                               # filled at the start of a run, see stations()


def log(*a):
    print("[forecast]", *a, flush=True)


# ---------------------------------------------------------------- the flat maps
LL_CELLS = 360


def view_grid(v):
    if "at" in v:                                           # a plain latitude-longitude box, square on the screen
        dlat = 2 * v["span"] / LL_CELLS
        dlon = dlat / math.cos(math.radians(v["at"][0]))
        v.update(dlat=dlat, dlon=dlon, res=dlat * 111.2)
        off = (np.arange(LL_CELLS) + 0.5) - LL_CELLS / 2
        lon, lat = np.meshgrid(v["at"][1] + off * dlon, v["at"][0] - off * dlat)
        return lat, lon % 360
    n = int(round(2 * v["half"] / v["res"]))
    off = (np.arange(n) + 0.5) * v["res"] - v["half"]
    x, y = np.meshgrid(v["centre"][0] + off, v["centre"][1] - off)      # row 0 is the top
    r = np.hypot(x, y)
    if v["pole"] > 0:
        lat = 90 - 2 * np.degrees(np.arctan(r / C))
        lon = np.degrees(np.arctan2(x, -y)) - 45
    else:
        lat = -(90 - 2 * np.degrees(np.arctan(r / C)))
        lon = np.degrees(np.arctan2(x, y))
    return lat, lon % 360


def to_xy(v, lat, lon):
    lat, lon = np.asarray(lat, float), np.asarray(lon, float)
    if v["pole"] > 0:
        r = C * np.tan(np.radians((90 - lat) / 2))
        a = np.radians(lon + 45)
        return r * np.sin(a), -r * np.cos(a)
    r = C * np.tan(np.radians((90 + lat) / 2))
    a = np.radians(lon)
    return r * np.sin(a), r * np.cos(a)


def wind_on_map(v, lon, u, w):
    """East and north wind turned into right and up on the map."""
    if "at" in v:
        return u, w
    if v["pole"] > 0:
        a = np.radians(lon + 45)
        return u * np.cos(a) - w * np.sin(a), u * np.sin(a) + w * np.cos(a)
    a = np.radians(lon)
    return u * np.cos(a) + w * np.sin(a), -u * np.sin(a) + w * np.cos(a)


class Cap:
    """A field on a regular latitude-longitude grid, north row first, first column at 0 degrees east."""
    def __init__(self, values, lat_top, dlat, dlon):
        self.v, self.lat_top, self.dlat, self.dlon = values, lat_top, dlat, dlon

    def key(self):
        return (self.v.shape, self.lat_top, self.dlat, self.dlon)


_weights = {}


def sample(cap, view_key):
    """The field on the cells of a view, by linear interpolation."""
    k = (view_key, cap.key())
    if k not in _weights:
        lat, lon = GRIDS[view_key]
        fi = np.clip((cap.lat_top - lat) / cap.dlat, 0, cap.v.shape[0] - 1.001)
        fj = (lon / cap.dlon) % cap.v.shape[1]
        i0, j0 = np.floor(fi).astype(np.int32), np.floor(fj).astype(np.int32)
        _weights[k] = (i0, j0, (j0 + 1) % cap.v.shape[1], (fi - i0).astype(np.float32), (fj - j0).astype(np.float32))
    i0, j0, j1, wi, wj = _weights[k]
    a = cap.v
    top = a[i0, j0] * (1 - wj) + a[i0, j1] * wj
    bottom = a[i0 + 1, j0] * (1 - wj) + a[i0 + 1, j1] * wj
    return top * (1 - wi) + bottom * wi


GRIDS = {k: view_grid(v) for k, v in VIEWS.items()}


# ---------------------------------------------------------------- reading the model files
def read_grib(path, wanted):
    """{(name, level): {step: {'n': Cap, 's': Cap}}} for the (name, level) pairs in 'wanted'. Only the two polar caps are kept."""
    import eccodes
    out = {}
    with open(path, "rb") as f:
        while True:
            gid = eccodes.codes_grib_new_from_file(f)
            if gid is None:
                break
            try:
                name = eccodes.codes_get(gid, "shortName")
                level = int(eccodes.codes_get(gid, "level"))
                if name == "t" and eccodes.codes_get(gid, "typeOfLevel") == "surface":
                    continue
                if (name, level) not in wanted:
                    continue
                rng = str(eccodes.codes_get(gid, "stepRange"))
                step = int(rng.split("-")[-1])
                if "-" in rng and name == "tp" and not rng.startswith("0-"):
                    continue                                # GFS also gives six-hour buckets; the total from the start is used
                ni, nj = eccodes.codes_get(gid, "Ni"), eccodes.codes_get(gid, "Nj")
                la0 = eccodes.codes_get(gid, "latitudeOfFirstGridPointInDegrees")
                la1 = eccodes.codes_get(gid, "latitudeOfLastGridPointInDegrees")
                lo0 = eccodes.codes_get(gid, "longitudeOfFirstGridPointInDegrees")
                v = eccodes.codes_get_values(gid).reshape(nj, ni).astype(np.float32)
                if la0 < la1:
                    v, la0, la1 = v[::-1], la1, la0
                dlat, dlon = (la0 - la1) / (nj - 1), 360.0 / ni
                shift = int(round(((0 - lo0) % 360) / dlon))
                if shift:
                    v = np.roll(v, -shift, axis=1)
                caps = {}
                if la0 > 39:                                # down to the equator, so the corners of the hemisphere map are filled
                    rows = min(nj, int(round(la0 / dlat)) + 1)
                    caps["n"] = Cap(np.ascontiguousarray(v[:rows]), la0, dlat, dlon)
                if la1 < -30:
                    first = max(0, int(round((la0 + 30) / dlat)))
                    caps["s"] = Cap(np.ascontiguousarray(v[first:]), la0 - first * dlat, dlat, dlon)
                out.setdefault((name, level), {})[step] = caps
            finally:
                eccodes.codes_release(gid)
    return out


def fake_fields(wanted, steps):
    rng = np.random.default_rng(1)
    lat = np.arange(90, -90.01, -0.5)[:, None]
    lon = np.arange(0, 360, 0.5)[None, :]
    out = {}
    for name, level in wanted:
        for s in steps:
            wave = np.sin(np.radians(3 * lon + 8 * s)) * np.cos(np.radians(2 * lat))
            base = {"2t": 273 - 0.9 * (np.abs(lat) - 50) + 8 * wave, "t": 265 - 0.8 * (np.abs(lat) - 50) + 8 * wave,
                    "msl": 101300 + 2500 * wave, "prmsl": 101300 + 2500 * wave, "gh": 5400 - 6 * (np.abs(lat) - 50) + 120 * wave,
                    "10u": 9 * wave + 0 * lat, "10v": 6 * np.cos(np.radians(2 * lon + 5 * s)) + 0 * lat,
                    "tp": 0.0004 * s * (1 + wave), "sf": 0.0002 * s * (1 + wave),
                    "lsm": (((np.abs(lat - 72) < 9) & (np.abs(lon - 320) < 18)) | (lat < -70) | ((lat < 75) & (lat > 55) & (lon > 60) & (lon < 150))) * 1.0 + 0 * lon,
                    "tcwv": 45 * np.cos(np.radians(lat)) ** 2 + 6 * wave, "u": 30 + 35 * wave, "v": 25 * np.cos(np.radians(3 * lon + 8 * s)) + 0 * lat,
                    "sithick": (lat > 72) * 1.5 + 0 * lon}[name].astype(np.float32)
            out.setdefault((name, level), {})[s] = {"n": Cap(base[:181], 90, 0.5, 0.5), "s": Cap(base[240:], -30, 0.5, 0.5)}
    return out


# ---------------------------------------------------------------- downloads
ECMWF_BASES = ["https://ecmwf-forecasts.s3.eu-central-1.amazonaws.com", "https://data.ecmwf.int/forecasts"]


def fetch(url, start=None, length=None, t=120, tries=4):
    import urllib.request
    last = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": AGENT})
            if start is not None:
                req.add_header("Range", f"bytes={start}-{start + length - 1}")
            with urllib.request.urlopen(req, timeout=t) as r:
                data = r.read()
            if start is None or len(data) == length:
                return data
            last = RuntimeError("short answer")
        except Exception as e:
            last = e
        time.sleep(3 * (i + 1))
    raise RuntimeError(f"{url}: {last!r}")


def ecmwf_download():
    """ECMWF's open data: every forecast step is one file with an index that says where each field sits in it,
    so only the fields that are needed are fetched (a few hundred small pieces, four at a time).
    Returns (run time, {'sfc': path, 'pl': path, 'fix': path})."""
    from concurrent.futures import ThreadPoolExecutor
    want_sfc = {"msl", "2t", "10u", "10v", "tp", "sf", "tcwv"}
    want_pl = {("t", "850"), ("gh", "500"), ("gh", "250"), ("u", "250"), ("v", "250"), ("u", "850"), ("v", "850")}
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    last = None
    for base in ECMWF_BASES:
        for back in range(0, 4):                            # the 00 and 12 UTC runs go ten days ahead
            run = (now - dt.timedelta(hours=12 * back)).replace(minute=0, second=0, microsecond=0)
            run = run.replace(hour=run.hour // 12 * 12)
            stem = f"{base}/{run:%Y%m%d}/{run:%H}z/ifs/0p25/oper/{run:%Y%m%d%H}0000-"
            try:
                fetch(f"{stem}{STEPS[-1]}h-oper-fc.index", tries=1, t=30)
            except Exception as e:
                last = e
                continue                                    # this run is not complete yet: take the one before
            try:
                jobs = []                                   # (group, step, order, url, offset, length)
                for step in STEPS:
                    rows = [json.loads(l) for l in fetch(f"{stem}{step}h-oper-fc.index").decode().splitlines() if l.strip().startswith("{")]
                    for r in rows:
                        lev, par = r.get("levtype"), r.get("param")
                        group = None
                        if lev == "sfc" and par in want_sfc:
                            group = "sfc"
                        elif lev == "pl" and (par, str(r.get("levelist"))) in want_pl:
                            group = "pl"
                        elif step == 0 and lev == "sfc" and par in ("lsm", "sithick"):
                            group = "fix"
                        if group:
                            jobs.append((group, step, par, f"{stem}{step}h-oper-fc.grib2", int(r["_offset"]), int(r["_length"])))
                with ThreadPoolExecutor(4) as pool:
                    parts = list(pool.map(lambda j: fetch(j[3], j[4], j[5]), jobs))
                files = {}
                for group in ("sfc", "pl", "fix"):
                    files[group] = WORK / f"ecmwf_{group}.grib2"
                    with open(files[group], "wb") as f:
                        for j, data in zip(jobs, parts):
                            if j[0] == group:
                                f.write(data)
                log(f"ECMWF run of {run:%Y-%m-%d %H} UTC: {len(jobs)} fields, {sum(len(p) for p in parts) / 1e6:.0f} MB from {base.split('/')[2]}")
                return run, files
            except Exception as e:
                last = e
                log(f"ECMWF from {base.split('/')[2]}: {e!r}"[:300])
                break
    raise RuntimeError(f"ECMWF open data not reached: {last!r}")


def curl(url, out, t=180):
    r = subprocess.run(["curl", "-s", "-L", "-m", str(t), "-A", AGENT, "-w", "%{http_code}", "-o", str(out), url], capture_output=True, text=True)
    return r.stdout.strip()


def gfs_download():
    """GFS through NOAA's subsetting service: only the fields and the part of the globe that are needed. One file per step."""
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    for back in range(1, 6):
        run = (now - dt.timedelta(hours=6 * back))
        run = run.replace(hour=run.hour // 6 * 6, minute=0, second=0, microsecond=0)
        d, h = run.strftime("%Y%m%d"), run.strftime("%H")

        def url(step):
            return (f"https://nomads.ncep.noaa.gov/cgi-bin/filter_gfs_0p50.pl?dir=%2Fgfs.{d}%2F{h}%2Fatmos&file=gfs.t{h}z.pgrb2full.0p50.f{step:03d}"
                    "&var_PRMSL=on&var_TMP=on&var_HGT=on&var_LAND=on&lev_mean_sea_level=on&lev_2_m_above_ground=on&lev_surface=on"
                    "&lev_850_mb=on&lev_500_mb=on&subregion=&toplat=90&leftlon=0&rightlon=360&bottomlat=0")
        probe = WORK / "gfs_probe.grib2"
        if curl(url(STEPS[-1]), probe) != "200" or probe.stat().st_size < 100000:
            continue                                        # this run is not complete yet: take the one before
        files = []
        for step in STEPS:
            target = WORK / f"gfs_{step:03d}.grib2"
            for attempt in range(3):
                if curl(url(step), target) == "200" and target.stat().st_size > 100000:
                    files.append(target)
                    break
                time.sleep(10)
            time.sleep(0.6)                                 # NOAA asks for a calm pace
        if len(files) >= len(STEPS) - 2:
            log(f"GFS: {len(files)} steps of the {d} {h} UTC run, {sum(f.stat().st_size for f in files) / 1e6:.0f} MB")
            return run, files
    raise RuntimeError("no complete GFS run found")


# ---------------------------------------------------------------- colours
def ramp(stops):
    lo, hi = stops[0][0], stops[-1][0]
    return LinearSegmentedColormap.from_list("r", [((v - lo) / (hi - lo), c) for v, c in stops])


TEMP_LEVELS = np.arange(-50, 31, 2)
TEMP_CMAP = ramp([(-50, "#f3d3ee"), (-42, "#c98bd6"), (-34, "#8a5cc7"), (-26, "#4a63cf"), (-18, "#3f93dc"), (-10, "#86cbec"), (-3, "#d9f0f9"), (0, "#f4fbfd"),
                  (0.01, "#fff8c9"), (6, "#fbd25a"), (14, "#f08a2b"), (22, "#d53a1e"), (30, "#7d0b0b")])
WIND_LEVELS = np.arange(0, 33, 2)
WIND_CMAP = ramp([(0, "#f7fbfd"), (4, "#cfe6f3"), (8, "#8fd0a8"), (12, "#f2e05c"), (16, "#f4a13a"), (20, "#e0452a"), (26, "#a3128a"), (32, "#3d0a5c")])
PREC_LEVELS = [0.2, 0.5, 1, 2, 4, 6, 10, 15, 25, 40]
SNOW_COLOURS = ["#dbe9f7", "#b9d3ee", "#93b9e3", "#6a99d6", "#4a77c4", "#3a55ac", "#4a3a9c", "#6a2a8c", "#8a1a7c"]
RAIN_COLOURS = ["#e2f4d8", "#c2e8b0", "#9bd88a", "#6fc46a", "#44aa50", "#2a8a45", "#1a6a40", "#c9a227", "#d9601a"]
HEIGHT_LEVELS = np.arange(474, 601, 3)
HEIGHT_CMAP = ramp([(474, "#3b0a57"), (486, "#7a1fa2"), (498, "#3f2bb8"), (510, "#1f6fe0"), (522, "#22b4e6"), (534, "#25c9a0"), (546, "#5fcf3a"), (558, "#e8e337"),
                    (570, "#f7a11f"), (582, "#e4361f"), (591, "#a10f2b"), (600, "#5c0a2e")])
JET_LEVELS = np.arange(20, 101, 5)
JET_CMAP = ramp([(20, "#ffffff"), (30, "#bfe3f5"), (40, "#5fb4e8"), (50, "#3b6fd4"), (60, "#7b3fc4"), (70, "#c7309c"), (80, "#ee4a3c"), (90, "#f9a01f"), (100, "#ffe94a")])
MOIST_LEVELS = [0, 1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 18, 21, 25, 30, 35, 40, 50, 60]
MOIST_COLOURS = ["#6b4a2b", "#8a6540", "#a98359", "#c5a47a", "#dcc4a0", "#efe2cb", "#e6f2e4", "#bfe3c8", "#8fd0b4", "#5bb8ad", "#3498b0", "#2874ad", "#2c52a3",
                 "#46379a", "#6a2a94", "#93238a", "#bf2a78", "#e2475f"]
TOTAL_LEVELS = [1, 2, 5, 10, 15, 20, 30, 40, 60, 80, 120]


# ---------------------------------------------------------------- drawing
def extremes(field, cell_km, window_km=700):
    """Places where the pressure is lowest or highest within a wide surrounding: the lows and the highs."""
    from numpy.lib.stride_tricks import sliding_window_view
    block = max(1, int(round(100 / cell_km)))
    n = field.shape[0] // block
    small = field[:n * block, :n * block].reshape(n, block, n, block).mean(axis=(1, 3))
    w = max(1, int(round(window_km / 100)))
    pad = np.pad(small, w, mode="edge")
    win = sliding_window_view(pad, (2 * w + 1, 2 * w + 1))
    lows = np.argwhere((small == win.min(axis=(2, 3))) & (small < 1005))
    highs = np.argwhere((small == win.max(axis=(2, 3))) & (small > 1022))
    edge = 2
    keep = lambda pts: [((j + 0.5) * block, (i + 0.5) * block, small[i, j]) for i, j in pts if edge <= i < n - edge and edge <= j < n - edge]
    return keep(lows), keep(highs)


def smooth(a, k):
    """Running mean over (2k+1) x (2k+1) cells."""
    pad = np.pad(a, k, mode="edge")
    c = np.cumsum(np.cumsum(pad, axis=0, dtype=np.float64), axis=1)      # with short numbers the sum loses its last digits and the lines get jagged
    c = np.pad(c, ((1, 0), (1, 0)))
    n = 2 * k + 1
    return (c[n:, n:] - c[:-n, n:] - c[n:, :-n] + c[:-n, :-n]) / (n * n)


class Map:
    """One picture that is filled again for every step: only what changes is drawn anew."""
    def __init__(self, view_key, levels, cmap, label, extend="both", second=None):
        self.key, self.v = view_key, VIEWS[view_key]
        self.lat, self.lon = GRIDS[view_key]
        self.n = self.lat.shape[0]
        self.fig = plt.figure(figsize=(8, 9.4), dpi=100 if "at" in self.v else 125)
        self.ax = self.fig.add_axes([0.01, 0.105, 0.98, 0.98 * 8 / 9.4])
        self.ax.set_axis_off()
        self.norm = BoundaryNorm(levels, cmap.N, extend=extend) if not isinstance(cmap, ListedColormap) else BoundaryNorm(levels, cmap.N)
        self.im = self.ax.imshow(np.zeros((self.n, self.n)), cmap=cmap, norm=self.norm, interpolation="bilinear", extent=(0, self.n, self.n, 0))
        self.im2 = None
        cax = self.fig.add_axes([0.06, 0.062, 0.88 if second is None else 0.41, 0.014])
        cb = self.fig.colorbar(self.im, cax=cax, orientation="horizontal", extend=extend if not isinstance(cmap, ListedColormap) else "max")
        cb.ax.tick_params(labelsize=7.5, length=2)
        self.fig.text(0.06, 0.081, label, fontsize=8, color=NAVY, ha="left", va="bottom")
        if isinstance(cmap, ListedColormap):
            cb.set_ticks(levels[:-1]); cb.set_ticklabels([f"{l:g}" for l in levels[:-1]])
        if second is not None:
            levels2, cmap2, label2 = second
            self.im2 = self.ax.imshow(np.zeros((self.n, self.n)), cmap=cmap2, norm=BoundaryNorm(levels2, cmap2.N), interpolation="bilinear", extent=(0, self.n, self.n, 0))
            cax2 = self.fig.add_axes([0.53, 0.062, 0.41, 0.014])
            cb2 = self.fig.colorbar(self.im2, cax=cax2, orientation="horizontal", extend="max")
            cb2.ax.tick_params(labelsize=7.5, length=2)
            self.fig.text(0.53, 0.081, label2, fontsize=8, color=NAVY, ha="left", va="bottom")
            cb2.set_ticks(levels2[:-1]); cb2.set_ticklabels([f"{l:g}" for l in levels2[:-1]])
        self.title = self.fig.text(0.012, 0.994, "", ha="left", va="top", fontsize=12.5, fontweight="bold", color=NAVY)
        self.sub = self.fig.text(0.012, 0.967, "", ha="left", va="top", fontsize=10.5, color=NAVY)
        self.credit = self.fig.text(0.988, 0.006, "", ha="right", va="bottom", fontsize=7, style="italic", color="#4a5b6a")
        self.temp = []
        self.graticule()
        self.ax.set_xlim(0, self.n); self.ax.set_ylim(self.n, 0)

    def px(self, lat, lon):
        if "at" in self.v:
            v = self.v
            return ((np.asarray(lon, float) - v["at"][1] + 180) % 360 - 180) / v["dlon"] + self.n / 2, (v["at"][0] - np.asarray(lat, float)) / v["dlat"] + self.n / 2
        x, y = to_xy(self.v, lat, lon)
        return (x - self.v["centre"][0] + self.v["half"]) / self.v["res"], (self.v["centre"][1] + self.v["half"] - y) / self.v["res"]

    def graticule(self):
        if "at" in self.v:
            v = self.v
            step = 5 if v["span"] > 5 else 2
            lat0, lat1 = v["at"][0] - v["span"], v["at"][0] + v["span"]
            half_lon = v["dlon"] * self.n / 2
            for lat in range(int(math.floor(lat0 / step)) * step, int(lat1) + 1, step):
                self.ax.plot([0, self.n], [self.px(lat, v["at"][1])[1]] * 2, color="#33475b", lw=0.4, alpha=0.45, zorder=3)
                self.ax.text(3, self.px(lat, v["at"][1])[1] - 2, f"{abs(lat)}°{'N' if lat >= 0 else 'S'}", fontsize=6, color="#33475b", zorder=3)
            lstep = step * (2 if abs(v["at"][0]) > 55 else 1)
            for lon in range(int(math.floor((v["at"][1] - half_lon) / lstep)) * lstep, int(v["at"][1] + half_lon) + 1, lstep):
                x = (lon - v["at"][1]) / v["dlon"] + self.n / 2
                self.ax.plot([x, x], [0, self.n], color="#33475b", lw=0.4, alpha=0.45, zorder=3)
            return
        sign = self.v["pole"]
        for lat in ((20, 30, 40, 50, 60, 70, 80) if self.key == "nhem" else (50, 60, 70, 80)):
            x, y = self.px(np.full(361, sign * lat), np.arange(361))
            self.ax.plot(x, y, color="#33475b", lw=0.4, alpha=0.45, zorder=3)
        for lon in range(0, 360, 30):
            x, y = self.px(sign * np.linspace(10 if self.key == "nhem" else 40, 88, 60), np.full(60, lon))
            self.ax.plot(x, y, color="#33475b", lw=0.4, alpha=0.45, zorder=3)

    def coast(self, land, ice=None, tint=False):
        if tint:                                            # land in a soft grey, where the colours leave the map white
            self.ax.imshow(np.ma.masked_less(land, 0.5), cmap=ListedColormap(["#ece8df"]), interpolation="nearest", extent=(0, self.n, self.n, 0), zorder=-1)   # under the snow and rain, which are see-through where nothing falls
        self.ax.contour(land, [0.5], colors="#16222e", linewidths=1.0, zorder=4)
        if ice is not None:                                 # the ice edge only where it runs through open sea, not along the coast
            at_sea = np.ma.masked_where(smooth(land, 2) > 0.02, ice)
            self.ax.contour(at_sea, [0.5], colors="white", linewidths=2.2, zorder=4)
            self.ax.contour(at_sea, [0.5], colors="#0b3c5d", linewidths=0.9, linestyles="dashed", zorder=4)
        for name, lat, lon in self.v.get("labels", PLACES):
            if lat * self.v["pole"] < 0 or self.key in ("arctic", "antarctic", "nhem") and abs(lat) != 90:
                continue
            x, y = self.px(lat, lon)
            if 8 < x < self.n - 8 and 8 < y < self.n - 8:
                self.ax.plot(x, y, "o", ms=3, color="black", mec="white", mew=0.6, zorder=8)
                self.ax.annotate(name.split(",")[0].split(" (")[0], (x, y), xytext=(4, 3), textcoords="offset points", fontsize=7, color="black", zorder=8,
                                 bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.6))

    def clear(self):
        for a in self.temp:
            try:
                a.remove()
            except Exception:
                pass
        self.temp = []

    def isobars(self, p_hpa, step=4, labels=True):
        raw, k = p_hpa, {"nhem": 4, "arctic": 2, "antarctic": 2}.get(self.key, 0)
        p_hpa = smooth(raw, k) if k else raw                # high mountains make a tangle of lines: pressure at sea level is only a calculation there
        cs = self.ax.contour(p_hpa, np.arange(900, 1081, step), colors="#1b1b1b", linewidths=0.6, zorder=5)
        self.temp.append(cs)
        thick = self.ax.contour(p_hpa, np.arange(900, 1081, 20), colors="#1b1b1b", linewidths=1.2, zorder=5)
        self.temp.append(thick)
        self.temp += self.ax.clabel(thick, fmt="%d", fontsize=6.5, inline=True, inline_spacing=2)
        if labels:
            lows, highs = extremes(raw, self.v["res"], 1100 if self.key == "nhem" else 700)
            for pts, letter, colour in ((lows, "L", "#b3261e"), (highs, "H", "#1d4f91")):
                for x, y, val in pts:
                    self.temp.append(self.ax.text(x, y, letter, ha="center", va="center", fontsize=13, fontweight="bold", color=colour, zorder=7,
                                                  path_effects=WHITE_EDGE))
                    self.temp.append(self.ax.text(x, y + self.n * 0.022, f"{val:.0f}", ha="center", va="center", fontsize=7, color=colour, zorder=7,
                                                  path_effects=WHITE_EDGE))

    def lines(self, field, levels, colour="#1b1b1b", fmt="%d", lw=0.8, style="solid"):
        cs = self.ax.contour(field, levels, colors=colour, linewidths=lw, linestyles=style, zorder=5)
        self.temp.append(cs)
        if fmt:
            self.temp += self.ax.clabel(cs, fmt=fmt, fontsize=6.5, inline=True, inline_spacing=2)

    def arrows(self, u, w, every_km=260):
        k = max(1, int(round(every_km / self.v["res"])))
        sl = (slice(k // 2, None, k), slice(k // 2, None, k))
        um, wm = wind_on_map(self.v, self.lon[sl], u[sl], w[sl])
        jj, ii = np.meshgrid(np.arange(self.n)[sl[1]] + 0.5, np.arange(self.n)[sl[0]] + 0.5)
        # the rows of the picture run downwards, so 'up on the map' is minus here (until 21 Dec 2026 the arrows were upside down)
        self.temp.append(self.ax.quiver(jj, ii, um, -wm, angles="xy", scale_units="xy", scale=1.15 / (k / 22), width=0.0022, color="#1b1b1b",
                                        alpha=0.75, zorder=6, pivot="mid"))

    def frame(self):
        self.fig.canvas.draw()
        return np.asarray(self.fig.canvas.buffer_rgba())


import matplotlib.patheffects as pe
WHITE_EDGE = [pe.withStroke(linewidth=2.2, foreground="white")]


class Video:
    def __init__(self, path, size):
        self.path = path
        self.p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{size[0]}x{size[1]}", "-r", str(FPS),
                                   "-i", "-", "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264", "-preset", "slow", "-crf", "24", "-g", "8",   # a full picture every eight, so the slider answers at once
                                  
                                   "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path)], stdin=subprocess.PIPE)

    def add(self, rgba):
        self.p.stdin.write(rgba.tobytes())

    def close(self):
        self.p.stdin.close()
        return self.p.wait() == 0


def when(run, step):
    t = run + dt.timedelta(hours=step)
    return f"{t:%a %-d %b, %H:%M} UTC" + (f"  (+{step} h)" if step else "  (start of the forecast)")


# ---------------------------------------------------------------- the products
def animate(kind, view_key, model, run, data, fixed, items):
    """Makes one animation. 'data' is what read_grib gave; 'fixed' holds the land (and ice) of this model on this view."""
    v = VIEWS[view_key]
    side = "n" if v["pole"] > 0 else "s"
    msl_name = "msl" if ("msl", 0) in data else "prmsl"
    steps = sorted(s for s in data[(msl_name, 0)] if side in data[(msl_name, 0)][s])
    get = lambda name, level, s: sample(data[(name, level)][s][side], view_key)
    credit = {"ECMWF": "Data: ECMWF open data (CC BY 4.0)", "GFS": "Data: NOAA GFS"}[model] + f", run of {run:%-d %b %H} UTC. Map: ASIF Charts"
    title = {"temp": "Temperature at 2 m and air pressure", "wind": "Wind at 10 m and air pressure", "precip": "Snow and rain per six hours, and air pressure",
             "upper": "Temperature at 850 hPa (about 1.5 km up) and the height of 500 hPa",
             "z500": "Height of 500 hPa (about 5.5 km up) and air pressure at sea level", "jet": "The jet stream: wind at 250 hPa (about 10 km up)",
             "moist": "Moisture in the air, and the wind at 850 hPa that carries it"}[kind]
    if kind in ("temp", "upper"):
        m = Map(view_key, TEMP_LEVELS, TEMP_CMAP, "°C")
    elif kind == "z500":
        m = Map(view_key, HEIGHT_LEVELS, HEIGHT_CMAP, "Height of 500 hPa, in tens of metres. Low (blue): cold air. High (red): warm air")
        m.im.colorbar.set_ticks(np.arange(480, 601, 12))
    elif kind == "jet":
        m = Map(view_key, JET_LEVELS, JET_CMAP, "Wind speed, m/s. Black lines: height of 250 hPa", extend="max")
    elif kind == "moist":
        m = Map(view_key, MOIST_LEVELS, ListedColormap(MOIST_COLOURS), "All the water vapour above each place, mm")
    elif kind == "wind":
        m = Map(view_key, WIND_LEVELS, WIND_CMAP, "m/s", extend="max")
    else:
        m = Map(view_key, PREC_LEVELS, ListedColormap(SNOW_COLOURS), "Snow, mm of water per six hours",
                second=(PREC_LEVELS, ListedColormap(RAIN_COLOURS), "Rain, mm per six hours"))
        m.ax.set_facecolor("white")
    m.coast(fixed["land"], fixed.get("ice") if kind in ("temp", "wind", "precip") else None, tint=kind == "precip")
    m.title.set_text(f"{title}: {model}")
    m.credit.set_text(credit + (". Dashed white line: the ice edge at the start" if fixed.get("ice") is not None and kind in ("temp", "wind", "precip") else ""))
    name = f"{view_key}_{kind}_{model.lower()}"
    video = Video(OUT / f"{name}.mp4", m.fig.canvas.get_width_height())
    made = 0
    for n_step, s in enumerate(steps):
        if kind == "precip" and n_step == 0:
            continue
        try:
            m.clear()
            p = get(msl_name, 0, s) / 100
            if kind == "temp":
                t = get("2t", 2, s) - 273.15
                m.im.set_data(t)
                m.lines(smooth(t, 4), [0], colour="#5b1a8c", fmt="", lw=1.1, style="dashed")
                m.isobars(p)
            elif kind == "wind":
                u, w = get("10u", 10, s), get("10v", 10, s)
                m.im.set_data(np.hypot(u, w))
                m.arrows(u, w, 480 if view_key == "nhem" else 260)
                m.isobars(p)
            elif kind == "z500":
                m.im.set_data(get("gh", 500, s) / 10)
                m.isobars(p)
            elif kind == "jet":
                u, w = get("u", 250, s), get("v", 250, s)
                m.im.set_data(np.hypot(u, w))
                m.lines(get("gh", 250, s) / 10, np.arange(900, 1120, 12), lw=0.7)
            elif kind == "moist":
                m.im.set_data(get("tcwv", 0, s))
                m.arrows(get("u", 850, s), get("v", 850, s), 520 if view_key == "nhem" else 290)
            elif kind == "upper":
                m.im.set_data(get("t", 850, s) - 273.15)
                m.lines(get("gh", 500, s) / 10, np.arange(450, 620, 6), lw=0.9)
            else:
                prev = steps[n_step - 1]
                total = (get("tp", 0, s) - get("tp", 0, prev)) * 1000
                snow = np.clip((get("sf", 0, s) - get("sf", 0, prev)) * 1000, 0, None)
                rain = np.clip(total - snow, 0, None)
                m.im.set_data(np.ma.masked_less(np.where(snow >= rain, snow, 0), PREC_LEVELS[0]))
                m.im2.set_data(np.ma.masked_less(np.where(rain > snow, rain, 0), PREC_LEVELS[0]))
                m.isobars(p, labels=False)
            m.sub.set_text(f"{v['name']}  ·  {when(run, s)}")
            frame = m.frame()
            video.add(frame)
            if made == 0:
                plt.imsave(OUT / f"{name}.jpg", frame[:, :, :3], pil_kwargs={"quality": 88})
            made += 1
        except Exception as e:
            log(f"{name} step {s}: {e!r}")
    ok = video.close()
    plt.close(m.fig)
    if ok and made > 1:
        items.append({"view": view_key, "view_name": v["name"], "kind": kind, "title": title, "model": model, "video": f"forecast/{name}.mp4",
                      "still": f"forecast/{name}.jpg", "frames": made, "fps": FPS, "step_hours": 6, "first_step": steps[1] if kind == "precip" else steps[0], "run": f"{run:%Y-%m-%d %H} UTC",
                      "mb": round((OUT / f"{name}.mp4").stat().st_size / 1e6, 1)})
        log(f"{name}: {made} pictures, {items[-1]['mb']} MB")
    else:
        log(f"{name}: no video")


def total_precip(view_key, run, data, fixed, stills):
    """Still picture: all the snow and rain of the ten days together."""
    v = VIEWS[view_key]
    side = "n" if v["pole"] > 0 else "s"
    last = max(data[("tp", 0)])
    total = sample(data[("tp", 0)][last][side], view_key) * 1000
    snow = np.clip(sample(data[("sf", 0)][last][side], view_key) * 1000, 0, None)
    rain = np.clip(total - snow, 0, None)
    m = Map(view_key, TOTAL_LEVELS, ListedColormap(SNOW_COLOURS + ["#5a0a5c"]), "Snow, mm of water",
            second=(TOTAL_LEVELS, ListedColormap(RAIN_COLOURS + ["#a3221a"]), "Rain, mm"))
    m.ax.set_facecolor("white")
    m.coast(fixed["land"], fixed.get("ice"), tint=True)
    m.im.set_data(np.ma.masked_less(np.where(snow >= rain, snow, 0), TOTAL_LEVELS[0]))
    m.im2.set_data(np.ma.masked_less(np.where(rain > snow, rain, 0), TOTAL_LEVELS[0]))
    m.title.set_text(f"All the snow and rain of the next {last // 24} days: ECMWF")
    m.sub.set_text(f"{v['name']}  ·  {run:%-d %b %H} UTC to {run + dt.timedelta(hours=last):%-d %b %H} UTC")
    m.credit.set_text(f"Data: ECMWF open data (CC BY 4.0), run of {run:%-d %b %H} UTC. Map: ASIF Charts")
    name = f"{view_key}_total_precip.png"
    m.fig.savefig(OUT / name, dpi=150, facecolor="white")
    plt.close(m.fig)
    stills.append({"view": view_key, "view_name": v["name"], "title": f"All the snow and rain of the next {last // 24} days", "file": f"forecast/{name}"})


def places_chart(series, runs, stills):
    """Temperature of the next ten days at a dozen places, one line per model."""
    fig, axes = plt.subplots(4, 3, figsize=(12, 10.5), sharex=True)
    colours = {"ECMWF": RED, "GFS": "#1d4f91"}
    for ax, (name, lat, lon) in zip(axes.ravel(), PLACES):
        ax.set_facecolor("#eaf3f8")
        ax.grid(True, linestyle="--", alpha=0.5)
        for model, per_place in series.items():
            if name in per_place:
                times, temps = per_place[name]
                ax.plot(times, temps, color=colours[model], lw=1.8, label=model)
        ax.axhline(0, color="#5b1a8c", lw=0.8, linestyle="dashed")
        ax.set_title(name, fontsize=10, fontweight="bold", color=NAVY, loc="left")
        ax.tick_params(labelsize=8)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    import matplotlib.dates as mdates
    for ax in axes[-1]:
        ax.xaxis.set_major_locator(mdates.DayLocator(interval=2))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%-d %b"))
    axes[0, 0].legend(fontsize=8.5, loc="best")
    fig.suptitle("Temperature at 2 m for the next ten days, °C: what the models expect at twelve places", fontweight="bold", color=NAVY, fontsize=13, x=0.01, ha="left")
    fig.text(0.99, 0.005, "Model values for the nearest cell, not measurements. " + "; ".join(f"{m} run of {r:%-d %b %H} UTC" for m, r in runs.items())
             + ". Data: ECMWF open data (CC BY 4.0), NOAA GFS. ASIF Charts", ha="right", va="bottom", fontsize=7.5, style="italic", color="#4a5b6a")
    fig.tight_layout(rect=(0, 0.015, 1, 0.97))
    fig.savefig(OUT / "places.png", dpi=150, facecolor="white")
    plt.close(fig)
    stills.append({"view": "places", "view_name": "Twelve places", "title": "Temperature for the next ten days at twelve places", "file": "forecast/places.png"})


def stations():
    """The weather stations of the site, so each of them can show its forecast. The list is the site's own."""
    try:
        with urllib.request.urlopen(urllib.request.Request(STATIONS_URL, headers={"User-Agent": "ASIF-Charts/1.0"}), timeout=60) as f:
            return [(s["icao"], s["lat"], s["lon"]) for s in json.load(f)["stations"]]
    except Exception as e:
        log(f"station list not read ({e!r})")
        return []


def points(series, runs):
    """The same temperatures as numbers, for the charts drawn in the page: hours after the start of the run, and degrees."""
    out = {}
    for model, per_place in series.items():
        for name, (times, temps) in per_place.items():
            out.setdefault(name, {})[model] = {"hours": [round((x - runs[model]).total_seconds() / 3600) for x in times], "temps": [round(v, 1) for v in temps]}
    return out


def at_places(data, run):
    out = {}
    for name, lat, lon in PLACES + STATIONS:
        side = "n" if lat > 0 else "s"
        times, temps = [], []
        for s in sorted(data[("2t", 2)]):
            cap = data[("2t", 2)][s].get(side)
            if cap is None:
                continue
            i = int(round(min(max((cap.lat_top - lat) / cap.dlat, 0), cap.v.shape[0] - 1)))
            j = int(round((lon % 360) / cap.dlon)) % cap.v.shape[1]
            times.append(run + dt.timedelta(hours=s))
            temps.append(float(cap.v[i, j]) - 273.15)
        if times:
            out[name] = (times, temps)
    return out


def fixed_fields(data, views, land_key=("lsm", 0), ice_key=None):
    out = {}
    for vk in views:
        side = "n" if VIEWS[vk]["pole"] > 0 else "s"
        try:
            caps = next(iter(data[land_key].values()))
            f = {"land": sample(caps[side], vk)}
            if ice_key and ice_key in data:
                ice = sample(next(iter(data[ice_key].values()))[side], vk)
                f["ice"] = (ice > 0.05).astype(np.float32)
            out[vk] = f
        except Exception as e:
            log(f"no land outline for {vk}: {e!r}")
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(exist_ok=True)
    STATIONS[:] = stations()
    items, stills, runs, series = [], [], {}, {}
    text = words.Words()
    north = ["arctic", "atlantic", "siberia", "pacific", "canada"]
    views = ["nhem"] + (north[:1] if MODE in ("quick", "fake") else north + ["antarctic"])
    glaciers = [k for k, v in VIEWS.items() if v.get("group") == "glaciers"]
    if MODE not in ("quick", "fake"):
        views = views + glaciers
    plan = {"nhem": ["z500", "jet", "moist", "temp"], "arctic": ["temp", "wind", "precip", "z500", "jet", "moist", "upper"], "antarctic": ["temp", "wind", "precip", "z500", "jet", "moist"]}
    plan.update({k: ["temp", "precip"] for k in glaciers})
    region_plan = ["temp", "wind", "precip"]

    # --- ECMWF
    try:
        if MODE == "fake":
            run = dt.datetime(2026, 12, 21, 0)
            sfc = fake_fields([("msl", 0), ("2t", 2), ("10u", 10), ("10v", 10), ("tp", 0), ("sf", 0), ("tcwv", 0)], STEPS)
            pl = fake_fields([("t", 850), ("gh", 500), ("gh", 250), ("u", 250), ("v", 250), ("u", 850), ("v", 850)], STEPS)
            fix = fake_fields([("lsm", 0), ("sithick", 0)], [0])
            views = ["nhem", "arctic", "antarctic", "alps"]
        else:
            run, files = ecmwf_download()
            fix = read_grib(files["fix"], {("lsm", 0), ("sithick", 0)})
            sfc = pl = None
        runs["ECMWF"] = run
        fixed = fixed_fields(fix, views, ice_key=("sithick", 0))
        for kinds_name, wanted in (("temp", {("msl", 0), ("2t", 2)}), ("wind", {("msl", 0), ("10u", 10), ("10v", 10)}),
                                   ("precip", {("msl", 0), ("tp", 0), ("sf", 0)}), ("upper", {("msl", 0), ("t", 850), ("gh", 500)}),
                                   ("z500", {("msl", 0), ("gh", 500)}), ("jet", {("msl", 0), ("gh", 250), ("u", 250), ("v", 250)}),
                                   ("moist", {("msl", 0), ("tcwv", 0), ("u", 850), ("v", 850)})):
            try:
                if MODE == "fake":
                    data = {**sfc, **pl}
                else:
                    at_surface = {k for k in wanted if k[1] < 50}
                    data = read_grib(files["sfc"], at_surface)
                    if wanted - at_surface:
                        data.update(read_grib(files["pl"], wanted - at_surface))
                for vk in views:
                    if vk not in fixed or kinds_name not in plan.get(vk, region_plan):
                        continue
                    t0 = time.time()
                    animate(kinds_name, vk, "ECMWF", run, data, fixed[vk], items)
                    log(f"   {time.time() - t0:.0f} s")
                    if kinds_name == "precip" and (vk in ("arctic", "antarctic") or vk in glaciers):
                        try:
                            total_precip(vk, run, data, fixed[vk], stills)
                        except Exception as e:
                            log(f"total snow and rain for {vk}: {e!r}")
                for vk in views:                            # the numbers for the forecast in words
                    if kinds_name in ("temp", "wind", "precip") or (kinds_name == "jet" and vk == "nhem"):
                        try:
                            side = "n" if VIEWS[vk]["pole"] > 0 else "s"
                            text.collect(kinds_name, vk, run, data, next(iter(fix[("lsm", 0)].values()))[side])
                        except Exception as e:
                            log(f"words, {vk} {kinds_name}: {e!r}")
                if kinds_name == "temp":
                    series["ECMWF"] = at_places(data, run)
                del data
            except Exception as e:
                log(f"ECMWF {kinds_name}: {e!r}")
    except Exception as e:
        log(f"ECMWF left out: {e!r}")

    # --- GFS: the same two main maps of the Arctic, to lay beside the European ones
    if MODE != "fake":
        try:
            run, files = gfs_download()
            runs["GFS"] = run
            data = {}
            for f in files:
                for k, per_step in read_grib(f, {("prmsl", 0), ("2t", 2), ("t", 850), ("gh", 500), ("lsm", 0)}).items():
                    data.setdefault(k, {}).update(per_step)
            fixed = fixed_fields(data, ["arctic", "nhem"])
            try:
                text.compare(run, data)
            except Exception as e:
                log(f"words, comparing the models: {e!r}")
            if "nhem" in fixed:
                animate("z500", "nhem", "GFS", run, data, fixed["nhem"], items)
            if "arctic" in fixed:
                animate("temp", "arctic", "GFS", run, data, fixed["arctic"], items)
                animate("upper", "arctic", "GFS", run, data, fixed["arctic"], items)
            series["GFS"] = {k: v for k, v in at_places(data, run).items() if dict((p[0], p[1]) for p in PLACES + STATIONS)[k] > 0}
        except Exception as e:
            log(f"GFS left out: {e!r}")

    if series:
        try:
            places_chart(series, runs, stills)
        except Exception as e:
            log(f"places chart: {e!r}")
    if not items:
        log("nothing was made")
        return
    said = {}
    for vk in views:
        try:
            w = text.write(vk)
            if w:
                said[vk] = w
                log(f"{vk}, {w['area']}")
                for head, line in w["lines"]:
                    log(f"    {head}: {line}")
        except Exception as e:
            log(f"words for {vk}: {e!r}")
    if series:
        (OUT / "places.json").write_text(json.dumps({"runs": {m: f"{r:%Y-%m-%dT%H}:00Z" for m, r in runs.items()}, "places": points(series, runs)}, separators=(",", ":")))
    (SITE / "forecast.json").write_text(json.dumps({
        "updated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "runs": {m: f"{r:%Y-%m-%d %H} UTC" for m, r in runs.items()},
        "views": [{"key": k, "name": VIEWS[k]["name"], "group": VIEWS[k].get("group", "polar")} for k in views], "items": items, "stills": stills, "words": said}, indent=1))
    log(f"{len(items)} animations, {sum(i['mb'] for i in items):.0f} MB; {len(stills)} still pictures")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        log(f"failed: {e!r}")
