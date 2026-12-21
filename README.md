# ASIF animations

Daily Arctic weather animations by Freegrass, made with his Nullschool GIF generator
(`nullschool_gif_generator.py`, unchanged) and shown in full quality on
[ASIF Charts](https://freegrasss.github.io/asif-charts-demo/videos.html).

- `gifs.json`: which animations to make. Edit this to add or change one.
- `make_gifs.py`: runs the generator without a keyboard and makes a still and a video copy of each GIF. Five copies run side by side; `merge_parts.py` puts their work together.
- `.github/workflows/daily-gifs.yml`: runs three times a day (05:07, 13:07, 21:07 UTC) and publishes the result.

The website is replaced on every run, so no old GIFs are stored. The archive is on YouTube.
Wind and weather visualisation: earth.nullschool.net by Cameron Beccario.
