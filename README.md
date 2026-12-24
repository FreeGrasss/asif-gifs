# Forecast and pictures for ASIF Charts

Until 25 December 2026 this repository made the weather films of [ASIF Charts](https://freegrasss.github.io/asif-charts-demo/). The weather map of the site draws all of that itself now, from the numbers of
[asif-globe](https://github.com/FreeGrasss/asif-globe). What is left here, four times a day:

- `forecast.py`, `words.py`: the forecast in words, the maps for the mountain glaciers and the forecast at the weather stations (ECMWF and GFS).
- `flow/`, `pictures.py`: the wind of now behind the title of the site, and the weather of now for the front page.
- `merge_parts.py`, `.github/workflows/daily-gifs.yml`: put it together and publish it. The website is replaced on every run.

The code of the films is still in `flow/flow.py`. Data: NOAA GFS (public domain), ECMWF open data (CC BY 4.0), Natural Earth.
