# Kalavad Road 3 BHK map

**Site: https://chiragvaishnani.github.io/kalavad-road-3bhk-map/**

Flats and projects on Kalavad Road, Rajkot (newest first; by default only those up to 5 years old or still being built), within 2 km of ISKCON Temple or Kataria Automobiles (and at most 11 km by road
from the ST bus port). Tap a pin or a list row for photos, floor plans / building plan, brochure, layout plan, price, RERA
details, Google Maps and directions.

Data:
- **Gujarat RERA** (gujrera.gujarat.gov.in public search): every registered residential project with a map location in the zone,
  with declared unit cost, carpet areas, completion date, brochure, approved building plan, layout plan and site photo.
  This also finds projects the property portals do not list (tagged "RERA").
- **Square Yards** project pages: status, BHK configuration, unit sizes, prices where published, photos.
- **Your own entries** in `data/manual.json` (resale flats you saw, corrections, hidden items). See `CLAUDE.md`.

Prices: Square Yards 3 BHK prices when published, else an estimate (rate per sq ft x size), else the RERA declared cost
(often below market). BHK marked "est." is guessed from the RERA average carpet area. Always confirm with the builder.

## Update from your phone
Open the Claude app, start a Code session on this repo, and say what to add or change, for example
"add a resale 3 BHK at Ambika Township, 1250 sq ft, 62 lakh, 4th floor, photos: <links>". Claude edits `data/manual.json`
and opens a pull request; merge it and the site updates in about a minute.

## Build locally
```
python -I -X utf8 scripts/fetch_rera.py .        # optional: refresh RERA data
python -I -X utf8 scripts/fetch_squareyards.py . # optional: refresh Square Yards data
python -I -X utf8 scripts/build.py .             # writes index.html, ranking.md/csv, data/properties.json
```
The GitHub Action (`.github/workflows/pages.yml`) builds and publishes on every push to `main`, and refreshes the data every Monday.
