"""
The forecast in words: a few sentences for every region, written by fixed rules from the numbers of the models.

Nothing here is made up and nobody edits it: every number in a sentence is worked out from the same fields as the maps.
forecast.py hands over the fields while it draws (collect), and asks for the sentences at the end (write).
"""
import datetime as dt

import numpy as np

# south, north, west, east (degrees east; west may be larger than east), how it is called, only over the sea (pressure and wind)
AREAS = {
    "nhem":      (25, 90, 0, 360, "the northern hemisphere north of 25°N", True),
    "arctic":    (70, 90, 0, 360, "the Arctic north of 70°N", True),
    "atlantic":  (70, 83, 340, 60, "the Greenland Sea, Fram Strait and the Barents Sea (70 to 83°N)", True),
    "siberia":   (70, 82, 60, 180, "the Kara, Laptev and East Siberian Sea (70 to 82°N)", True),
    "pacific":   (60, 78, 165, 235, "the Bering Strait, the Chukchi and the Beaufort Sea (60 to 78°N)", True),
    "canada":    (62, 83, 240, 340, "the Canadian Archipelago, Baffin Bay and Greenland (62 to 83°N)", True),
    "antarctic": (-90, -65, 0, 360, "Antarctica and its coast, south of 65°S", True),
    "alps":      (43.5, 48.5, 5, 16, "the Alps", False),
    "highasia":  (26.5, 40, 71, 100, "the Himalaya, the Karakoram, the Pamir and Tibet", False),
    "alaska":    (56, 64.5, 205, 230, "southern Alaska and the coast ranges", False),
    "atlantic_ice": (60, 71, 335, 20, "Iceland, Norway and the sea between them", False),
    "patagonia": (-55, -45, 283, 292, "Patagonia", False),
}
NAMES = [("near the North Pole", 90, 0), ("north of Svalbard", 84, 20), ("north of Greenland", 85.5, -40), ("north of Franz Josef Land", 85, 60), ("north of the Laptev Sea", 82, 130),
         ("north of the East Siberian Sea", 80, 170), ("north of the Beaufort Sea", 80, -145), ("in Fram Strait", 79.5, -2), ("near Svalbard", 78, 17), ("over the Greenland Sea", 75, -8),
         ("over the Norwegian Sea", 68, 3), ("over the Barents Sea", 74, 38), ("near Novaya Zemlya", 74, 56), ("near Franz Josef Land", 80.7, 55), ("over the Kara Sea", 76, 75),
         ("near Severnaya Zemlya", 79.5, 97), ("over the Laptev Sea", 76, 125), ("near the New Siberian Islands", 75, 143), ("over the East Siberian Sea", 73, 162), ("near Wrangel Island", 71.2, -179.5),
         ("over the Chukchi Sea", 70, -168), ("near the Bering Strait", 66, -169), ("over the Bering Sea", 59, -178), ("over the Beaufort Sea", 72.5, -140), ("near Banks Island", 73, -122),
         ("in the Canadian Archipelago", 75, -100), ("near Ellesmere Island", 80.5, -78), ("in the Lincoln Sea", 83.3, -56), ("over Baffin Bay", 73, -67), ("over Davis Strait", 66, -57),
         ("over the Labrador Sea", 58, -52), ("over Hudson Bay", 59, -86), ("in Foxe Basin", 67, -78), ("in Denmark Strait", 67, -26), ("near Iceland", 64.5, -18), ("near the southern tip of Greenland", 60, -43),
         ("on the south-east coast of Greenland", 65, -38), ("on the north-east coast of Greenland", 78, -19), ("over the Greenland ice sheet", 73, -40), ("in west Greenland", 68, -51),
         ("on the coast of northern Norway", 69.5, 19), ("on the west coast of Norway", 62, 6), ("over the Gulf of Alaska", 56, -146), ("near the Aleutian Islands", 52, -175), ("in south-east Alaska", 58, -135),
         ("on the south coast of Alaska", 60.5, -147), ("in the interior of Alaska", 64, -152), ("in western Alaska", 62, -161), ("in Yukon", 63, -136), ("over the Sea of Okhotsk", 54, 150), ("east of Japan", 38, 148), ("over the Sea of Japan", 40, 135),
         ("over the North Pacific", 44, 175), ("over the North Pacific", 42, -155), ("off the west coast of North America", 45, -130), ("off the east coast of the United States", 38, -70),
         ("near Newfoundland", 47, -52), ("over the North Atlantic", 48, -32), ("over the North Atlantic", 38, -45), ("west of Ireland", 54, -15), ("over the North Sea", 57, 3), ("over the Baltic Sea", 58, 20),
         ("over the Mediterranean", 38, 14), ("over the Black Sea", 43, 35), ("near the Azores", 38, -28), ("on the Taimyr Peninsula", 74, 100), ("on the coast of the Laptev Sea", 71, 128),
         ("over the Weddell Sea", -70, -40), ("on the Antarctic Peninsula", -67, -64), ("over the Bellingshausen Sea", -69, -82), ("over the Amundsen Sea", -71, -110), ("over the Ross Sea", -74, -175),
         ("on the coast of Marie Byrd Land", -75, -140), ("on the coast of Victoria Land", -71, 168), ("on the coast of Adélie Land", -66.5, 140), ("on the coast of Wilkes Land", -66.5, 115), ("over the Davis Sea", -66, 92),
         ("over Prydz Bay", -68, 76), ("on the coast of Enderby Land", -67, 50), ("on the coast of Queen Maud Land", -70, 10), ("on the East Antarctic plateau", -80, 90), ("near the South Pole", -90, 0), ("in West Antarctica", -80, -110),
         ("around Mont Blanc", 45.8, 6.9), ("in the Bernese Alps", 46.5, 8.0), ("in the Ticino Alps", 46.3, 8.8), ("in the eastern Alps", 47.1, 12.7), ("in the Dolomites", 46.4, 11.9), ("in the Julian Alps", 46.4, 13.8), ("in the Maritime Alps", 44.2, 7.2),
         ("in Vorarlberg", 47.2, 10.0), ("on the plain of the Po", 45.0, 10.5), ("north of the Alps", 48.2, 11), ("in the Karakoram", 35.7, 76.5), ("in the Pamir", 38.5, 73), ("in the Hindu Kush", 36, 72), ("in Kashmir", 34, 75),
         ("in the western Himalaya", 31.5, 78.5), ("in Nepal", 28.3, 84), ("around Everest", 28, 87), ("in Bhutan", 27.7, 90.5), ("in the eastern Himalaya", 28.5, 95), ("on the Tibetan plateau", 33, 88), ("in the Kunlun mountains", 36.5, 85),
         ("in the Tian Shan foothills", 39.8, 75), ("over Vatnajökull", 64.4, -16.8), ("in south Iceland", 63.7, -19.5), ("in north Iceland", 65.8, -18), ("around Jostedalsbreen", 61.7, 7), ("around Svartisen", 66.6, 14), ("in Swedish Lapland", 67, 18),
         ("near the Faroe Islands", 62, -7), ("on the Northern Patagonian Icefield", -47, -73.5), ("on the Southern Patagonian Icefield", -49.5, -73.5), ("in Cordillera Darwin", -54.6, -70), ("around the Strait of Magellan", -53, -72.5), ("on the steppe east of the Andes", -48, -70)]
N_LAT, N_LON = np.radians([n[1] for n in NAMES]), np.radians([n[2] for n in NAMES])
FORCE = [(32.7, 12, "hurricane force"), (28.5, 11, "violent storm"), (24.5, 10, "storm"), (20.8, 9, "strong gale"), (17.2, 8, "gale"), (13.9, 7, "near gale"), (10.8, 6, "strong breeze"), (0, 5, "")]


def place(lat, lon):
    la, lo = np.radians(lat), np.radians(lon)
    d = np.sin((N_LAT - la) / 2) ** 2 + np.cos(la) * np.cos(N_LAT) * np.sin((N_LON - lo) / 2) ** 2
    return NAMES[int(np.argmin(d))][0]


def num(v, n=0):
    t = f"{abs(v):.{n}f}"
    return ("−" if v < 0 and float(t) != 0 else "") + t


def day_name(t):
    return f"{t:%A %-d %B}"


def moment(t):
    return f"on {day_name(t)} around {t:%H} UTC"


_cells = {}


def cells(area, cap):
    """Rows and columns of an area on the grid of a field, with their latitudes, longitudes and weights."""
    k = (area, cap.key())
    if k not in _cells:
        south, north, west, east = AREAS[area][:4]
        lat = cap.lat_top - np.arange(cap.v.shape[0]) * cap.dlat
        lon = np.arange(cap.v.shape[1]) * cap.dlon
        rows = np.where((lat >= south - 1e-6) & (lat <= north + 1e-6))[0]
        cols = np.where((lon >= west) & (lon < east) if west < east else (lon >= west) | (lon < east))[0]
        if west > east:
            cols = np.concatenate([cols[lon[cols] >= west], cols[lon[cols] < east]])
        _cells[k] = (np.ix_(rows, cols), lat[rows], lon[cols], np.cos(np.radians(lat[rows]))[:, None] * np.ones(len(cols)))
    return _cells[k]


def spread(field, k):
    """Running mean over (2k+1) x (2k+1) cells, so that one odd cell does not make the news."""
    p = np.pad(field, k, mode="edge")
    c = np.pad(np.cumsum(np.cumsum(p, axis=0, dtype=np.float64), axis=1), ((1, 0), (1, 0)))
    n = 2 * k + 1
    return (c[n:, n:] - c[:-n, n:] - c[n:, :-n] + c[:-n, :-n]) / (n * n)


def by_day(steps, run):
    """{date: [steps]} for the days with all four six-hourly values."""
    out = {}
    for s in steps:
        out.setdefault((run + dt.timedelta(hours=s)).date(), []).append(s)
    return {d: v for d, v in out.items() if len(v) == 4}


class Words:
    def __init__(self):
        self.f = {}                                        # area: what was found

    def collect(self, kind, area, run, data, land):
        """'land' is the land mask (a Cap) of this model on the side of the world where the area lies."""
        side = "n" if AREAS[area][1] > 0 else "s"
        me = self.f.setdefault(area, {})
        sea_only = AREAS[area][5]

        def steps(name, level):
            return {s: c[side] for s, c in sorted(data.get((name, level), {}).items()) if side in c}
        if kind == "temp":
            t2, p = steps("2t", 2), steps("msl", 0)
            days = {}
            for d, ss in by_day(t2, run).items():
                ix, lat, lon, w = cells(area, t2[ss[0]])
                mean = np.mean([t2[s].v[ix] for s in ss], axis=0) - 273.15
                days[d] = (float((mean * w).sum() / w.sum()), spread(mean, 3 if sea_only else 1))
            me["temp"] = {d: v[0] for d, v in days.items()}
            order = sorted(days)
            if order:
                first = days[order[0]][1]
                best = {}
                for d in order[1:]:
                    diff = days[d][1] - first
                    for sign in (1, -1):
                        i, j = np.unravel_index(np.argmax(diff * sign), diff.shape)
                        if sign not in best or diff[i, j] * sign > best[sign][0]:
                            best[sign] = (float(diff[i, j] * sign), d, place(lat[i], lon[j]))
                me["change"] = best
            low = high = None
            for s, c in p.items():
                ix, lat, lon, w = cells(area, c)
                f = c.v[ix] / 100
                if sea_only:                               # open sea only: beside an ice sheet the pressure at sea level is disturbed too
                    f = np.where(spread(land.v[cells(area, land)[0]], 4) < 0.25, f, np.nan)
                if np.all(np.isnan(f)):
                    continue
                i, j = np.unravel_index(np.nanargmin(f), f.shape)
                if low is None or f[i, j] < low[0]:
                    low = (float(f[i, j]), run + dt.timedelta(hours=s), place(lat[i], lon[j]))
                i, j = np.unravel_index(np.nanargmax(f), f.shape)
                if high is None or f[i, j] > high[0]:
                    high = (float(f[i, j]), run + dt.timedelta(hours=s), place(lat[i], lon[j]))
            if sea_only:                                   # over mountains the pressure at sea level is a calculation, not weather
                me["low"], me["high"] = low, high
            # for the comparison with the other model: every twelve hours, on a coarse grid
            me["t12"] = {run + dt.timedelta(hours=s): c for s, c in t2.items() if s % 12 == 0}
            me["p12"] = {run + dt.timedelta(hours=s): c for s, c in p.items() if s % 12 == 0}
            me["land"] = land
        elif kind in ("wind", "jet"):
            u, v = (steps("10u", 10), steps("10v", 10)) if kind == "wind" else (steps("u", 250), steps("v", 250))
            best = None
            for s in u:
                if s not in v:
                    continue
                ix, lat, lon, w = cells(area, u[s])
                f = spread(np.hypot(u[s].v[ix], v[s].v[ix]), 1)
                if sea_only and kind == "wind":
                    f = np.where(land.v[cells(area, land)[0]] < 0.5, f, 0)
                i, j = np.unravel_index(np.argmax(f), f.shape)
                if best is None or f[i, j] > best[0]:
                    best = (float(f[i, j]), run + dt.timedelta(hours=s), place(lat[i], lon[j]))
            me[kind] = best
        elif kind == "precip":
            tp, sf = steps("tp", 0), steps("sf", 0)
            last = max(tp)
            ix, lat, lon, w = cells(area, tp[last])
            total, snow = tp[last].v[ix] * 1000, np.clip(sf[last].v[ix] * 1000, 0, None)
            m = spread(total, 1)
            i, j = np.unravel_index(np.argmax(m), m.shape)
            daily = {}
            for d, ss in by_day([s for s in tp if s > 0], run).items():
                a, b = tp[max(ss)], tp.get(min(ss) - 6)
                if b is not None:
                    daily[d] = float((((a.v[ix] - b.v[ix]) * 1000) * w).sum() / w.sum())
            me["precip"] = dict(mean=float((total * w).sum() / w.sum()), share=float((snow * w).sum() / max((total * w).sum(), 1e-9)),
                                most=float(m[i, j]), most_snow=float(spread(snow, 1)[i, j]), where=place(lat[i], lon[j]), daily=daily, days=round(last / 24))

    def compare(self, run, data):
        """The other model (GFS, northern half only): until when do the two agree?"""
        for area, me in self.f.items():
            if AREAS[area][1] <= 0 or "t12" not in me:
                continue
            sea = AREAS[area][5]
            ours, name, limit = (me["p12"], ("prmsl", 0), 6.0) if sea else (me["t12"], ("2t", 2), 3.0)
            theirs = {run + dt.timedelta(hours=s): c["n"] for s, c in data.get(name, {}).items() if "n" in c}
            until, bias = None, {}
            checked = 0
            for t in sorted(set(ours) & set(theirs)):
                a, b = ours[t], theirs[t]
                k = int(round(b.dlat / a.dlat))
                aa = type(a)(a.v[::k, ::k], a.lat_top, a.dlat * k, a.dlon * k)
                rows = min(aa.v.shape[0], b.v.shape[0])
                aa.v, b2 = aa.v[:rows], type(b)(b.v[:rows], b.lat_top, b.dlat, b.dlon)
                ix, lat, lon, w = cells(area, b2)
                d = aa.v[ix] - b2.v[ix]
                if sea:
                    land = type(a)(me["land"].v[::k, ::k][:rows], a.lat_top, a.dlat * k, a.dlon * k)
                    w, d = w * (land.v[ix] < 0.5), d / 100
                else:                                      # each model has its own mountains: the difference it starts with does not count
                    d = d - bias.setdefault(t.hour, d)
                rms = float(np.sqrt((d * d * w).sum() / w.sum()))
                checked += 1
                if rms > limit:
                    break
                until = t
            if checked:
                me["agree"] = (until, until == max(set(ours) & set(theirs)))

    def write(self, area):
        me, name = self.f.get(area), AREAS[area][4]
        if not me:
            return None
        lines = []
        t = me.get("temp")
        if t and len(t) > 5 and area != "nhem":
            ds = sorted(t)
            a, z = t[ds[0]], t[ds[-1]]
            far = max(ds[1:], key=lambda d: abs(t[d] - a))
            s = f"The average over the area is {num(a, 1)} °C on {day_name(ds[0])}."
            if abs(t[far] - a) < 1.5:
                s += f" It hardly changes: between {num(min(t.values()), 1)} and {num(max(t.values()), 1)} °C until {day_name(ds[-1])}."
            else:
                s += f" It {'rises' if t[far] > a else 'falls'} to {num(t[far], 1)} °C on {day_name(far)}"
                s += "." if far == ds[-1] else f" and is {num(z, 1)} °C on {day_name(ds[-1])}."
            c = me.get("change") or {}
            parts = [(c[k][0], f"{num(c[k][0])} °C {'warmer' if k > 0 else 'colder'} than on the first day {c[k][2]}, on {day_name(c[k][1])}") for k in (1, -1) if k in c and c[k][0] >= 5]
            if parts:
                s += " The biggest changes: " + "; ".join(x[1] for x in sorted(parts, reverse=True)) + "."
            lines.append(["Temperature", s])
        s = ""
        if me.get("low") and me["low"][0] < 1005:
            v, when, where = me["low"]
            s += f"The deepest low reaches {num(v)} hPa {where}, {moment(when)}."
        if me.get("high") and area != "nhem" and me["high"][0] > 1022:
            v, when, where = me["high"]
            s += f" The highest pressure is {num(v)} hPa {where}, {moment(when)}."
        if me.get("wind"):
            v, when, where = me["wind"]
            f = next(x for x in FORCE if v >= x[0])
            s += f" The strongest wind{' over the sea' if AREAS[area][5] else ''} is {num(v)} m/s ({num(v * 3.6)} km/h" + (f", {f[2]}" if f[2] else "") + f") {where}, {moment(when)}."
        if me.get("jet") and area == "nhem":
            v, when, where = me["jet"]
            s += f" The jet stream is strongest {where}: {num(v)} m/s ({num(v * 3.6)} km/h), {moment(when)}."
        if s:
            lines.append(["Pressure and wind", s.strip()])
        r = me.get("precip")
        if r and area != "nhem":
            kind = "nearly all of it snow" if r["share"] > 0.95 else "nearly all of it rain" if r["share"] < 0.05 else f"{num(r['share'] * 100)}% of it as snow"
            s = f"The area gets {num(r['mean'], 0 if r['mean'] >= 10 else 1)} mm on average in {r['days']} days, {kind}."
            snowy = r["most_snow"] / max(r["most"], 1e-9)
            s += f" The most falls {r['where']}: {num(r['most'])} mm" + (", as snow (a millimetre of water is about a centimetre of fresh snow)." if snowy > 0.8 else ", as rain." if snowy < 0.2 else ", as snow and rain.")
            if r["daily"]:
                d = max(r["daily"], key=r["daily"].get)
                s += f" The wettest day over the whole area is {day_name(d)}."
            lines.append(["Snow and rain", s])
        if "agree" in me:
            until, always = me["agree"]
            lines.append(["How sure is it?", "The European and the American model stay close together for the whole period." if always else
                          "The European and the American model already differ on the first day." if until is None else
                          f"The European and the American model stay close together until {day_name(until)}. After that they go their own way, so take what comes later as one possibility."])
        else:
            lines.append(["How sure is it?", "Only the European model is used here. As a rule, the first five days are solid and the rest is one possibility."])
        return {"area": name, "lines": lines}
