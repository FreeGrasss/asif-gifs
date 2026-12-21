"""Puts the animations of all parallel jobs together into one site/ folder with one index.json."""
import datetime as dt
import json
from pathlib import Path

site = Path("site")
items = []
for part in sorted(site.glob("part-*.json")):
    items += json.loads(part.read_text())
    part.unlink()
if not items:
    raise SystemExit("No animations were made: keeping the site as it is.")
items.sort(key=lambda i: i["order"])
(site / "index.json").write_text(json.dumps({"updated": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
                                             "items": items}, indent=1))
(site / "index.html").write_text("<!DOCTYPE html><meta charset='utf-8'><title>ASIF animations</title>"
                                 "<p>Daily animations by Freegrass for <a href='https://freegrasss.github.io/asif-charts-demo/videos.html'>ASIF Charts</a>.</p>"
                                 + "".join(f"<p><a href='{i['file']}'>{i['title']}</a> ({i['mb']} MB)</p>" for i in items))
print(f"{len(items)} animations, {sum(i['mb'] for i in items):.0f} MB of GIFs")
