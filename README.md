# ASIF animations

The weather animations of [ASIF Charts](https://freegrasss.github.io/asif-charts-demo/): eighteen films of the last two days and the next five,
drawn from the numbers of the weather model themselves.

- `flow/flow.py` and `flow/flow.c`: make the films (Arctic, northern hemisphere, Antarctica, and the ice of the US Navy's HYCOM model under the weather), each as a video for the site and a GIF of 780 by 480 for the forum. The list of films, their colours and labels is at the top of `flow.py`.
- `forecast.py`, `words.py`: the forecast in words, the maps for the mountain glaciers and the forecast at the weather stations (ECMWF and GFS).
- `.github/workflows/daily-gifs.yml`: runs four times a day and publishes the result. The website is replaced on every run, so nothing old is stored.
- `.github/workflows/try-forecast.yml`: test lane; run it by hand on a branch, the films land on the branches `flow-<view>`.

Data: NOAA GFS (public domain), ECMWF open data (CC BY 4.0), US Navy ESPC-D V02 through HYCOM.org, Natural Earth.
Until 23 December 2026 the animations were made with Freegrass's own generator from screenshots of earth.nullschool.net by Cameron Beccario; it is in the history of this repository.
