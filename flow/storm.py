#!/usr/bin/env python3
"""Follows one storm: the camera goes along with its eye (Freegrass, 25 December 2026: "Can we follow a hurricane?"). NOAA GFS, a quarter of a degree, every three hours, from NOAA's archive.
  python3 flow/storm.py bavi [fake]      writes site/<name>.mp4 and .gif. More storms: a line in STORMS. fake: an invented storm, to try the drawing
Between two moments both maps are pushed along with the storm, so the eye glides instead of fading from one place to the next."""
import sys, json, math, subprocess, datetime as dt
from concurrent.futures import ThreadPoolExecutor
NAME = sys.argv[1]; FAKE = "fake" in sys.argv; sys.argv = ["flow.py", "north"]
import numpy as np, cv2, cairocffi as cairo, contourpy
from scipy.ndimage import gaussian_filter1d, map_coordinates, gaussian_filter
import flow as F
from flow import W, H, VH, C, text
#          words in the picture; begin and end; where it is at the begin; places with a name
STORMS = {"bavi": dict(title="Super Typhoon Bavi", file="Super Typhoon Bavi", begin="2026-07-03T00", end="2026-07-13T18", at=(11.6, 154.5), box=(-8, 58, 100, 178),
                       places=[("Guam", 13.45, 144.78), ("Rota", 14.15, 145.21), ("Manila", 14.6, 120.98), ("Taipei", 25.04, 121.55), ("Okinawa", 26.3, 127.8), ("Shanghai", 31.23, 121.47), ("Hong Kong", 22.3, 114.17), ("Seoul", 37.56, 126.98), ("Kagoshima", 31.6, 130.55), ("Beijing", 39.9, 116.4)])}
S = STORMS[NAME]; T0, T1 = (dt.datetime.fromisoformat(S[k] + ":00") for k in ("begin", "end")); LA0, LA1, LO0, LO1 = S["box"]; HOURS = list(range(0, int((T1 - T0).total_seconds() // 3600) + 1, 3)); KM, PER, FPS = 2.3, 3, 24; GW, GH = 400, 246
RAMP = F.hexes([(0, "#081c2e"), (5, "#0f3350"), (10, "#155c78"), (15, "#1d8a8c"), (20, "#52b26c"), (26, "#d9d650"), (32, "#ee9a36"), (39, "#d9402f"), (47, "#a01c68"), (56, "#d86fc4"), (68, "#ffffff")]); WANT = {("UGRD", "10 m above ground"): "u", ("VGRD", "10 m above ground"): "v", ("PRMSL", "mean sea level"): "p"}
crop = lambda v: v[int((90 - LA1) * 4):int((90 - LA0) * 4) + 1, LO0 * 4:LO1 * 4 + 1].astype(np.float32)

def one(h):
    t = T0 + dt.timedelta(hours=h)
    if FAKE:
        la, lo = np.meshgrid(np.arange(LA1, LA0 - .01, -.25), np.arange(LO0, LO1 + .01, .25), indexing="ij"); y, x = 11.6 + h * .09, 154.5 - h * .13; dy, dx = (la - y) * 111, (lo - x) * 111 * np.cos(np.radians(la)); r = np.hypot(dx, dy) + 1; s = 62 * np.where(r < 45, r / 45, (45 / r) ** .55) * np.exp(-r / 1600)
        return h, dict(u=(-dy / r * s + 4).astype(np.float32), v=(dx / r * s).astype(np.float32), p=(1010 - 85 * np.exp(-(r / 170) ** .8)).astype(np.float32))
    import eccodes, forecast as fc
    r = t - dt.timedelta(hours=3); r = r.replace(hour=r.hour // 6 * 6); s = int((t - r).total_seconds() // 3600); url = f"https://noaa-gfs-bdp-pds.s3.amazonaws.com/gfs.{r:%Y%m%d}/{r:%H}/atmos/gfs.t{r:%H}z.pgrb2.0p25.f{s:03d}"; rows = [l.split(":") for l in fc.fetch(url + ".idx").decode().splitlines()]; got = {}
    for i, q in enumerate(rows):
        k = WANT.get((q[3], q[4]))
        if k and k not in got: a, b = int(q[1]), int(rows[i + 1][1]); g = eccodes.codes_new_from_message(fc.fetch(url, a, b - a)); got[k] = crop(eccodes.codes_get_values(g).reshape(721, 1440)); eccodes.codes_release(g)
    got["p"] = got["p"] / 100; return h, got

with ThreadPoolExecutor(6) as pool: data = dict(pool.map(one, HOURS))
print(len(data), "moments", flush=True)
# ---- the eye: the lowest pressure near where it was, to a tenth of a cell
eye, last, low = [], S["at"], []
for h in HOURS:
    p = gaussian_filter(data[h]["p"], .8); la, lo = np.meshgrid(np.arange(LA1, LA0 - .01, -.25), np.arange(LO0, LO1 + .01, .25), indexing="ij"); far = np.hypot(la - last[0], (lo - last[1]) * np.cos(np.radians(la))); q = np.where(far < (4 if h == 0 else 2.2), p, 9e9); i, j = np.unravel_index(q.argmin(), q.shape)
    i, j = min(max(i, 1), p.shape[0] - 2), min(max(j, 1), p.shape[1] - 2); f = lambda a, b, c: 0 if a - 2 * b + c <= 0 else max(-.5, min(.5, .5 * (a - c) / (a - 2 * b + c))); last = (LA1 - .25 * (i + f(p[i - 1, j], p[i, j], p[i + 1, j])), LO0 + .25 * (j + f(p[i, j - 1], p[i, j], p[i, j + 1]))); eye.append(last); low.append(float(data[h]["p"][max(0, i - 2):i + 3, max(0, j - 2):j + 3].min()))
eye = np.array(eye); eye = np.stack([gaussian_filter1d(eye[:, k], .7) for k in (0, 1)], 1); print("eye", [(round(a, 1), round(b, 1), round(c)) for (a, b), c in zip(eye[::8], low[::8])], flush=True)
N = HOURS[-1] * PER + 1; hh = np.arange(N) / PER; at = np.stack([np.interp(hh, HOURS, eye[:, k]) for k in (0, 1)], 1); at = np.stack([gaussian_filter1d(at[:, k], 3) for k in (0, 1)], 1); cam = np.stack([gaussian_filter1d(at[:, k], 14 * PER, mode="nearest") for k in (0, 1)], 1); press = np.interp(hh, HOURS, low); deepest = int(np.argmin(press))
# ---- the map: stereographic, with its middle in the camera
def onto(la, lo, c):
    a, b, a0, b0 = np.radians(la), np.radians(lo), math.radians(c[0]), math.radians(c[1]); k = 2 / (1 + np.sin(a0) * np.sin(a) + np.cos(a0) * np.cos(a) * np.cos(b - b0)); return W / 2 + 6371 * k * np.cos(a) * np.sin(b - b0) / KM, H / 2 - 6371 * k * (np.cos(a0) * np.sin(a) - np.sin(a0) * np.cos(a) * np.cos(b - b0)) / KM
gx, gy = np.meshgrid((np.arange(GW) + .5) * W / GW, (np.arange(GH) + .5) * H / GH)
def ground(c):
    x, y = (gx - W / 2) * KM / 6371, -(gy - H / 2) * KM / 6371; r = np.hypot(x, y) + 1e-9; d = 2 * np.arctan(r / 2); a0 = math.radians(c[0]); la = np.arcsin(np.cos(d) * np.sin(a0) + y * np.sin(d) * np.cos(a0) / r); lo = math.radians(c[1]) + np.arctan2(x * np.sin(d), r * np.cos(a0) * np.cos(d) - y * np.sin(a0) * np.sin(d)); return np.degrees(la), np.degrees(lo)
LAND = [q for q in (np.array(r, float).reshape(-1, 2) for r in json.loads((F.HERE / "land.json").read_text()))]; LAND = [np.where(q[:, :1] < -30, q + [360, 0], q) for q in LAND]; LAND = [q for q in LAND if q[:, 0].max() > LO0 - 30 and q[:, 0].min() < LO1 + 25 and q[:, 1].max() > LA0 - 15]
def coast(c, m):
    for q in LAND:
        x, y = onto(q[:, 1], q[:, 0], m); ok = (np.abs(x - W / 2) < 2600) & (np.abs(y - H / 2) < 2000); up = True
        if not ((x > -50) & (x < W + 50) & (y > -50) & (y < H + 50)).any(): continue
        for i in range(len(x)):
            if not ok[i]: up = True; continue
            (c.move_to if up else c.line_to)(x[i], y[i]); up = False
vals = np.linspace(RAMP[0][0], RAMP[-1][0], 512); lut = np.ascontiguousarray(np.stack([np.interp(vals, [r[0] for r in RAMP], [r[1][k] for r in RAMP]) for k in range(3)], 1).round().astype(np.uint8)); ticks = [0, 10, 20, 30, 40, 50, 60]; scale = ([(p, lut[int(p * 60 / 68 * 511)]) for p in np.linspace(0, 1, 60)], [(v / 60, str(v)) for v in ticks]); o = dict(label=f"{S['title']}  |  Wind @ Surface", credit="NOAA GFS | ASIF Charts by FreeGrass", unit="m/s")
TMP = F.TMP / NAME; TMP.mkdir(); OUT = F.OUT; mp4, gif = OUT / f"{S['file']}.mp4", OUT / f"{S['file']}.gif"; life = 34.; P = np.zeros((9000, 4), np.float32); C.seed(P, len(P), W, H, life); trail, buf, push = np.zeros((H, W), np.float32), np.zeros((H, W, 4), np.uint8), .30 * 3.6 / PER / KM; cut = (H - VH) // 2
ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{VH}", "-r", str(FPS), "-i", "-", "-vf", "tpad=stop_mode=clone:stop_duration=1.5", "-c:v", "libx264", "-preset", "slow", "-crf", "19", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(mp4)], stdin=subprocess.PIPE); EVERY = 3 * PER; count = 0
for k in range(-50, N):
    q = max(k, 0); h = q / PER; i = min(int(h // 3), len(HOURS) - 2); a = (h - HOURS[i]) / 3; A, B = data[HOURS[i]], data[HOURS[i + 1]]; m = cam[q]; la, lo = ground(m); d = eye[i + 1] - eye[i]; near = np.exp(-(np.hypot(la - at[q, 0], (lo - at[q, 1]) * np.cos(np.radians(la))) / 9) ** 4)
    pick = lambda f, s: map_coordinates(f, [(LA1 - (la - s * d[0] * near)) * 4, ((lo - s * d[1] * near) - LO0) * 4], order=1 if FAKE else 3, mode="nearest"); mix = lambda n: (pick(A[n], a) * (1 - a) + pick(B[n], a - 1) * a).astype(np.float32); u, v = mix("u"), mix("v")
    x0, y0 = onto(la, lo, m); x1, y1 = onto(la + .05, lo, m); nx, ny = x1 - x0, y1 - y0; l = np.hypot(nx, ny); nx, ny = nx / l, ny / l; U, Vv = -ny * u + nx * v, nx * u + ny * v          # east is north turned to the right
    if k > 0: sx, sy = onto(cam[q - 1, 0], cam[q - 1, 1], m); sx, sy = float(sx) - W / 2, float(sy) - H / 2; P[:, 0] += sx; P[:, 1] += sy; trail = np.ascontiguousarray(cv2.warpAffine(trail, np.float32([[1, 0, sx], [0, 1, sy]]), (W, H)))
    C.step(trail, W, H, P, len(P), np.ascontiguousarray((U * push).astype(np.float32)), np.ascontiguousarray((Vv * push).astype(np.float32)), GW, GH, .5 ** (1 / 7.5), life, 1.05, .12 * 22 * push, 22 * push)
    if k < 0: continue
    C.paint(buf, W, H, np.ascontiguousarray(np.hypot(u, v)), GW, GH, lut, 512, vals[0], vals[-1]); C.tint(buf, trail, W * H, np.array((255, 255, 255), np.uint8), .8); s = cairo.ImageSurface.create_for_data(memoryview(buf.reshape(-1)), cairo.FORMAT_RGB24, W, H, W * 4); c = cairo.Context(s); c.set_line_join(1)
    p = mix("p")
    for lv in range(900, 1040, 6):
        for l in contourpy.contour_generator(gx, gy, p).lines(lv):
            if len(l) > 12: c.move_to(*l[0]); [c.line_to(*z) for z in l[1:]]
    c.set_source_rgba(.02, .05, .1, .42); c.set_line_width(1.4); c.stroke()
    coast(c, m); c.set_source_rgba(0, 0, 0, .55); c.set_line_width(3); c.stroke_preserve(); c.set_source_rgba(1, 1, 1, .95); c.set_line_width(1.4); c.stroke()
    tx, ty = onto(at[:q + 1, 0], at[:q + 1, 1], m); c.move_to(tx[0], ty[0]); [c.line_to(*z) for z in zip(tx[1:], ty[1:])]; c.set_dash([0, 13]); c.set_line_cap(1); c.set_source_rgba(0, 0, 0, .6); c.set_line_width(7.5); c.stroke_preserve(); c.set_source_rgba(1, 1, 1, .95); c.set_line_width(4.5); c.stroke(); c.set_dash([])
    keep = buf.copy() if k % EVERY == 0 else None
    def words(c, y_, y2, z, h_):
        for n, a_, b_ in S["places"]:
            X, Y = onto(a_, b_, m); X, Y = float(X), float(Y)
            if 30 < X < W - 140 * z and y_ + 20 < Y < y2 - 110 * z and not (X < 380 * z and Y < y_ + 90 * z): c.arc(X, Y, 4.5 * z, 0, 7); c.set_source_rgba(0, 0, 0, .7); c.fill_preserve(); c.set_source_rgb(1, 1, 1); c.set_line_width(1.8 * z); c.stroke(); text(c, X + 9 * z, Y + 6 * z, n, 17 * z, halo=(0, 0, 0, .75))
        X, Y = float(tx[-1]), float(ty[-1]); r = 58 * z; text(c, X + r, Y - r * .8, f"{press[q]:.0f} hPa", 25 * z, (1, 1, 1), halo=(0, 0, 0, .8))
    q_ = np.ascontiguousarray(buf[cut:cut + VH]); s2 = cairo.ImageSurface.create_for_data(memoryview(q_.reshape(-1)), cairo.FORMAT_RGB24, W, VH, W * 4); c2 = cairo.Context(s2); c2.save(); c2.translate(0, -cut); words(c2, cut, cut + VH, 1., VH); c2.restore(); now = T0 + dt.timedelta(hours=int(h)); F.signs(c2, o, W, VH, 1., now, scale); s2.flush(); ff.stdin.write(q_.tobytes())
    if keep is not None: s3 = cairo.ImageSurface.create_for_data(memoryview(keep.reshape(-1)), cairo.FORMAT_RGB24, W, H, W * 4); c3 = cairo.Context(s3); words(c3, 0, H, 1.4, H); F.signs(c3, o, W, H, 1.4, now, scale); s3.flush(); s3.write_to_png(str(TMP / f"{count:03d}.png")); count += 1
ff.stdin.close(); ff.wait()
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "9", "-i", str(TMP / "%03d.png"), "-filter_complex", "scale=780:480:flags=lanczos,split[a][b];[a]palettegen=max_colors=200:stats_mode=full[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle", "-loop", "0", "-final_delay", "150", str(gif)], check=True)
print(N, "pictures", round(mp4.stat().st_size / 1e6, 1), "MB video,", count, "in the gif", round(gif.stat().st_size / 1e6, 1), "MB")
