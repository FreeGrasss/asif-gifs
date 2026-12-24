"""Of the films that flow.py makes only two pictures stay: header.jpg, and the still of temperature and wind as weather.jpg."""
import json
from pathlib import Path
site = Path("site"); part = site / "part-arctic.json"; item = next((i for i in json.loads(part.read_text()) if i["name"] == "Temperature and wind"), None)
if item: (site / item["still"]).rename(site / "weather.jpg"); (site / "weather.json").write_text(json.dumps({"updated": item["updated"]}))
for f in site.iterdir():
    if f.name not in ("header.jpg", "weather.jpg", "weather.json"): f.unlink()
print(sorted(f.name for f in site.iterdir()))
