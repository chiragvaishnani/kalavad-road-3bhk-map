# Kalavad Road 3 BHK map: how to add or update a property

This repo builds the map at https://chiragvaishnani.github.io/kalavad-road-3bhk-map/ . The owner usually asks from the
Claude mobile app ("add this flat…", "update the price of …", "hide …"). Do this:

1. Edit ONLY `data/manual.json` for owner requests. Never hand-edit `data/squareyards.json` or `data/rera.json` (the fetch
   scripts overwrite them every week).
   - **Add** a property: append an object to `"add"`. Fields (all optional except `name`):
     `name`, `kind` ("resale" for a resale flat, "project" for a new project; default "resale"),
     `lat`, `lon` (or `maps`: a Google Maps link or "lat, lon" text; if only a place name is given, look up the
     coordinates and say they are approximate in `note`), `bhk` (number or list), `sqft` (text, e.g. "1250 super built-up"),
     `price_lakh` (number, or [low, high]), `status` ("Resale", "Ready to move", "Under construction", "New launch"),
     `floor` , `photos` (list of image URLs), `floor_plans` (list of image URLs), `brochure` (PDF URL), `link` (listing URL),
     `contact` (only if the owner gives it), `note`, `added` (date YYYY-MM-DD).
   - **Update** a property that came from Square Yards / RERA: add `"<id>": {field: value}` under `"update"`.
     The id is shown at the bottom of each property's card on the site (e.g. `rera-18863`, `sy-311492`) and is the `id`
     field in the built `data/properties.json`. Use the same field names as above (`price_lakh`, `note`, `bhk`, `status`,
     `photos`, ...). An update replaces that field.
   - **Hide** a property: add its id to `"hide"`.
   - For an owner-added property, update it in place inside `"add"`.
2. Check it builds: `python -I -X utf8 scripts/build.py .` (needs only the Python standard library; it may fetch road
   distances from router.project-osrm.org). Fix any error.
3. Do not commit the build outputs (`index.html`, `ranking.*`, `data/properties.json`; they are git-ignored).
4. Commit on a new branch `update/<short-topic>` (never directly on `main`), push, and open a pull request with a one-line
   summary of the change. Tell the owner the PR link; when they merge it, the GitHub Action publishes the site in about a
   minute. Merge it yourself only if the owner says so ("merge it", "publish it").

Do not put phone numbers or personal details of sellers on the site unless the owner explicitly asks, because the site is public.

- **BHK checked in a brochure / plan**: add `"<id>": {"bhk": [3], "source": "brochure p.4: 3 bedrooms"}` to
  `data/bhk_verified.json` (overrides the estimate).
- The site only shows projects up to `zone.max_age_years` (5) years old, or still being built (owner's rule). Owner-added
  properties are always shown; give them `built` (year) so their age is right.

## Other files
- `data/listings.json`: reference points (school, Rajkot centre, ISKCON Temple, Kataria Automobiles), zone limits, priced ads.
- `scripts/fetch_rera.py`, `scripts/fetch_squareyards.py`: refresh the source data (the Action runs them every Monday, and on
  manual "Run workflow" with refresh = true).
- `scripts/build.py` + `scripts/template.html`: merge everything and write the page.
- `.github/workflows/pages.yml`: build and publish.
