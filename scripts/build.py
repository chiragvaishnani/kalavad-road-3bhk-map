"""Build the Kalavad Road 3 BHK site.

Inputs (all in data/):
  listings.json     reference points, zone limits, priced ads, source links
  squareyards.json  from scripts/fetch_squareyards.py
  rera.json         from scripts/fetch_rera.py
  manual.json       YOUR additions and corrections (never overwritten by the fetch scripts):
                    {"add": [property, ...], "update": {"<id>": {field: value, ...}}, "hide": ["<id>", ...]}
Outputs: data/properties.json (merged list), ranking.csv, ranking.md, index.html (self-contained page).
Road km/min to the refs come from the public OSRM router, cached in data/road_cache.json.
Usage: python -I -X utf8 scripts/build.py ."""
import csv, datetime, json, math, os, re, sys, urllib.request

P = sys.argv[1] if len(sys.argv) > 1 else "."
J = lambda p: os.path.join(P, p)
R = lambda p: open(J(p), encoding="utf-8").read()
L = lambda p, d=None: json.loads(R(p)) if os.path.exists(J(p)) else d
cfg = L("data/listings.json")
refs, zone = cfg["refs"], cfg["zone"]
SCHOOL, CITY = "School (Mota Vadala)", "Rajkot centre (bus port)"
SQM = 10.7639
TODAY = datetime.date.today()

def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    return 2 * 6371 * math.asin(math.sqrt(math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2))

def lakh(text):
    """'₹97.81 Lac' / '1.98 Cr' -> lakh"""
    m = re.search(r"([\d.]+)\s*(Cr|Lac|L|Lakh)", text or "")
    return round(float(m[1]) * (100 if m[2] == "Cr" else 1), 2) if m else None

def rera_key(no):
    m = re.search(r"/((?:RAA|MAA|RN\d*AA|MN\d*AA|R|M)\d{4,6})", no or "")
    return m[1] if m else None

def norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())

def date(s):
    try:
        return datetime.datetime.strptime(s, "%d-%m-%Y").date()
    except Exception:
        return None

sy = (L("data/squareyards.json", {}) or {}).get("projects", [])
rera = (L("data/rera.json", {}) or {}).get("projects", [])
manual = L("data/manual.json", {"add": [], "update": {}, "hide": []})
verified = L("data/bhk_verified.json", {})  # BHK checked by hand in brochures / plans: {"<id>": {"bhk": [3, 4], "source": "..."}}
by_key = {rera_key(r["rera"]): r for r in rera if rera_key(r["rera"])}
used = set()

def from_rera(r, p):
    """fill property p with RERA facts"""
    end = date(r.get("end"))
    p.update(rera=r["rera"], rera_id=r["rera_id"], rera_desc=r["description"], address=r["address"], possession=r.get("end") or "",
             rera_status=r.get("rera_status"), brochure=r.get("brochure"), floor_plan_pdf=r.get("floor_plan"), layout_plan=r.get("layout_plan"))
    if r.get("bungalows"):
        p["home_type"] = "Bungalows / villas"
    if r.get("flats_filed"):
        p["flats_filed"], p["flats_booked"] = r["flats_filed"], r["flats_booked"]
        p["flat_sizes_sqft"] = sorted({round(float(k) * SQM) for k in (r.get("flat_sizes_sqm") or {})})
    if r.get("photo"):
        p["photos"] = p.get("photos", []) + [r["photo"]]
    if r.get("cost_min"):
        p["rera_price"] = [round(r["cost_min"] / 1e5, 1), round((r.get("cost_max") or r["cost_min"]) / 1e5, 1)]
    if r.get("carpet_sqm_min"):
        p["rera_carpet_sqft"] = [round(r["carpet_sqm_min"] * SQM), round((r.get("carpet_sqm_max") or r["carpet_sqm_min"]) * SQM)]
    if not p.get("bhk") and r.get("bhk"):
        p["bhk"], p["bhk_source"] = r["bhk"], ("RERA" if r["bhk_how"] == "RERA description" else "estimate: " + r["bhk_how"])
    inv = [i for i in r.get("inventory") or [] if i.get("count")]
    flats = [i for i in inv if re.search(r"flat|apartment|residen|bhk|unit", i.get("type") or "", re.I) and not re.search("shop|office|commercial", i.get("type") or "", re.I)]
    if flats and sum(i["count"] for i in flats):
        p["rera_avg_flat_carpet_sqft"] = round(sum(i.get("carpet_sqm") or 0 for i in flats) / sum(i["count"] for i in flats) * SQM)
    if inv:
        p["inventory"] = "; ".join(f"{i['type']}: {i['count']}" + (f" ({i['booked']} booked)" if i.get("booked") else "") for i in inv)
    if not p.get("status"):
        p["status"] = "Ready to move" if end and end < TODAY else "Under construction"
        p["status_note"] = f"from RERA completion date {r.get('end')}" if end else ""

props = []
for s in sy:
    p = {"id": "sy-" + s["url"].rstrip("/").split("/")[-2], "kind": "project", "name": s["name"], "lat": s["lat"], "lon": s["lon"],
         "locality": s["locality"], "status": (s.get("status") or "").capitalize(), "bhk": s.get("bhk") or [],
         "bhk_source": "Square Yards" if s.get("bhk") else "", "photos": list(s.get("photos") or []), "floor_plans": list(s.get("floor_plans") or []),
         "units": s.get("units") or [], "units_total": s.get("units_total"), "size": s.get("size"), "psf": s.get("psf"), "psf_from": s.get("psf_from"),
         "sy_price": s.get("price"), "sy_url": s["url"]}
    k = rera_key(s.get("rera"))
    r = by_key.get(k)
    if not r:  # fall back: same name within 400 m
        r = next((x for x in rera if x["rera_id"] not in used and km((x["lat"], x["lon"]), (s["lat"], s["lon"])) < 0.4
                  and (norm(x["name"]) in norm(s["name"]) or norm(s["name"]) in norm(x["name"]))), None)
    if r and r["rera_id"] not in used:
        used.add(r["rera_id"]); p["id"] = f"rera-{r['rera_id']}"; from_rera(r, p)
    elif s.get("rera"):
        p["rera"] = s["rera"]
    props.append(p)
for r in rera:
    if r["rera_id"] in used:
        continue
    p = {"id": f"rera-{r['rera_id']}", "kind": "project", "name": r["name"], "lat": r["lat"], "lon": r["lon"], "locality": "",
         "photos": [], "floor_plans": [], "units": [], "new_from_rera": True}
    from_rera(r, p)
    props.append(p)

# drop government allotment schemes (not on the open market), then manual: hide, update, add
if zone.get("exclude_name"):
    props = [p for p in props if not re.search(zone["exclude_name"], p["name"] + " " + (p.get("rera_desc") or ""), re.I)]
hide = set(manual.get("hide") or [])
props = [p for p in props if p["id"] not in hide]
for p in props:
    v = verified.get(p["id"])
    if v:
        p["bhk"], p["bhk_source"] = v["bhk"], v["source"]
for pid, ch in (manual.get("update") or {}).items():
    for p in props:
        if p["id"] == pid:
            p.update(ch); p["edited"] = True
for a in manual.get("add") or []:
    a = dict(a); a.setdefault("kind", "resale"); a.setdefault("photos", []); a.setdefault("floor_plans", []); a.setdefault("units", [])
    a.setdefault("id", "my-" + norm(a.get("name"))[:40]); a["mine"] = True
    if isinstance(a.get("bhk"), int):
        a["bhk"] = [a["bhk"]]
    if a.get("lat") is None and a.get("maps"):
        m = re.search(r"(-?\d+\.\d+),\s*(-?\d+\.\d+)", a["maps"])
        if m:
            a["lat"], a["lon"] = float(m[1]), float(m[2])
    props.append(a)

# area rate (Rs per sq ft): the project's own Square Yards rate, else its locality average, else the nearest Square Yards
# project's locality (for RERA-only and your own entries)
LOAD = 1.35  # RERA gives carpet area; Rajkot prices are quoted on super built-up, roughly carpet x 1.35
loc_rate = {}
for s in sy:
    if s.get("psf_from") == "locality average" and s.get("psf"):
        loc_rate[s["locality"]] = s["psf"]
with_loc = [p for p in props if p.get("locality") and p.get("lat") is not None]
for p in props:
    if not p.get("locality") and p.get("lat") is not None and with_loc:
        n = min(with_loc, key=lambda q: km((p["lat"], p["lon"]), (q["lat"], q["lon"])))
        if km((p["lat"], p["lon"]), (n["lat"], n["lon"])) < 1.5:
            p["locality"] = n["locality"]
    if p.get("rate"):  # your entry
        p["rate_from"] = "your entry"
    elif p.get("psf") and p.get("psf_from") == "project":
        p["rate"], p["rate_from"] = p["psf"], "this project (Square Yards)"
    elif loc_rate.get(p.get("locality")):
        p["rate"], p["rate_from"] = loc_rate[p["locality"]], f"{p['locality']} average (Square Yards)"

def price_list(p):
    """unit-by-unit price list for one property"""
    rows, rate = [], p.get("rate")
    for u in p.get("price_list") or []:  # your entry
        rows.append({"type": u.get("type", ""), "sqft": u.get("sqft"), "lakh": u.get("price_lakh"), "how": "your entry"})
    if not rows:
        for u in p.get("units") or []:
            v = lakh(u.get("price"))
            if v:
                rows.append({"type": u["type"], "sqft": u["sqft"], "lakh": v, "how": "published (Square Yards)"})
            elif rate:
                rows.append({"type": u["type"], "sqft": u["sqft"], "lakh": round(rate * u["sqft"] / 1e5, 1), "how": f"estimate at Rs {rate:,}/sq ft"})
    if not rows and p.get("flat_sizes_sqft") and rate:  # every distinct flat size filed with RERA (sizes within 3% merged)
        groups = []
        for c in sorted(p["flat_sizes_sqft"]):
            if c < 350:
                continue
            if groups and c <= groups[-1][0] * 1.03:
                groups[-1].append(c)
            else:
                groups.append([c])
        vb = verified.get(p["id"], {}).get("bhk")
        for g in groups[:8]:
            c = round(sum(g) / len(g)); sqm = c / SQM
            bk = [1] if sqm < 35 else [2] if sqm < 58 else [3] if sqm < 120 else [3, 4] if sqm < 150 else [4]
            if vb and len(groups) == len(vb):
                bk = [vb[groups.index(g)]]
            sb = round(c * LOAD)
            rows.append({"type": "/".join(map(str, bk)) + " BHK", "sqft": sb, "carpet": c, "lakh": round(rate * sb / 1e5, 1),
                         "how": f"estimate: carpet {c} sq ft x {LOAD} = {sb} super built-up, at Rs {rate:,}/sq ft"})
    if not rows and (p.get("rera_avg_flat_carpet_sqft") or p.get("rera_carpet_sqft")) and rate:
        lo, hi = p.get("rera_carpet_sqft") or (None, None)
        avg = p.get("rera_avg_flat_carpet_sqft")
        bhk = "/".join(map(str, p.get("bhk") or [])) + " BHK" if p.get("bhk") else "Unit"
        sizes = []
        if lo and lo >= 350 and (not avg or lo >= 0.6 * avg) and (not avg or lo < 0.95 * avg):
            sizes.append(("smallest", lo))
        if avg and avg >= 350:
            sizes.append(("average", avg))
        if hi and hi >= 350 and (not avg or (1.05 * avg < hi <= 2.5 * avg)):
            sizes.append(("largest", hi))
        if not sizes and lo and lo >= 350:
            sizes.append(("", lo))
        for label, c in sizes:
            sb = round(c * LOAD)
            rows.append({"type": f"{bhk} {label}".strip(), "sqft": sb, "carpet": c, "lakh": round(rate * sb / 1e5, 1),
                         "how": f"estimate: carpet {c} sq ft x {LOAD} = {sb} super built-up, at Rs {rate:,}/sq ft"})
    if p.get("rera_price"):
        rows.append({"type": "RERA declared", "sqft": None, "lakh": p["rera_price"], "how": "cost per unit filed with RERA (all unit types; usually below market)"})
    return rows

def ddmmyy(s):
    try:
        return datetime.datetime.strptime(s, "%d%m%y").date()
    except Exception:
        return None

def completion(p):
    """(date, how): when the project was / will be finished. Newer first is the default ranking."""
    if p.get("built"):  # your entry: a year, e.g. 2022
        return datetime.date(int(p["built"]), 7, 1), "your entry"
    d = date(p.get("possession") or "")
    if d:
        return d, "RERA completion date"
    no = p.get("rera") or ""
    ds = [x for x in (ddmmyy(g) for g in re.findall(r"/(\d{6})(?=/|$)", no)) if x]
    if len(ds) >= 2:
        return ds[-1], "completion date in the RERA number"
    if ds:
        reg = ds[0]
        return reg.replace(year=reg.year + 3), f"about 3 years after RERA registration ({reg:%b %Y})"
    return None, "no RERA number: most likely finished before RERA began (2017)"

# derived fields: price, sizes, distances
for p in props:
    p.setdefault("bhk", [])
    d, how = completion(p)
    p["done"], p["done_how"] = (d.isoformat() if d else None), how
    p["age"] = round((TODAY - d).days / 365.25, 1) if d else None  # negative = still being built
    if d and d <= TODAY and p.get("status") == "Under construction" and "RERA" in how and "about" not in how:
        p["status"], p["status_note"] = "Ready to move", f"RERA completion date {d:%d-%m-%Y} has passed"
    three = [u for u in p.get("units") or [] if u["type"].startswith("3")]
    prices = [lakh(u["price"]) for u in three if lakh(u["price"])]
    p["sizes_3bhk"] = sorted({int(u["sqft"]) for u in three})
    p["price_list"] = price_list(p)
    est3 = [r["lakh"] for r in p["price_list"] if r["how"].startswith("estimate") and r["type"].startswith("3")]
    est = [r["lakh"] for r in p["price_list"] if r["how"].startswith("estimate")]
    sy_v = [x for x in (lakh(s) for s in re.findall(r"[\d.]+ ?(?:Lac|Cr)", p.get("sy_price") or "")) if x]
    if p.get("price_lakh"):  # your entry: a number or [low, high]
        v = p["price_lakh"] if isinstance(p["price_lakh"], list) else [p["price_lakh"], p["price_lakh"]]
        p["price"], p["price_how"] = v, "your entry"
    elif prices:
        p["price"], p["price_how"] = [min(prices), max(prices)], "Square Yards, 3 BHK"
    elif sy_v:
        p["price"], p["price_how"] = [min(sy_v), max(sy_v)], "Square Yards (all sizes)"
    elif est3 or est:
        v = est3 or est
        p["price"], p["price_how"] = [min(v), max(v)], f"estimate at Rs {p['rate']:,}/sq ft ({p['rate_from']})" + ("" if est3 else ", all unit sizes")
    elif p.get("rera_price") and p["rera_price"][1] <= 3 * p["rera_price"][0]:  # a wide range mixes shops/sizes: card only
        p["price"], p["price_how"] = p["rera_price"], "RERA declared cost per unit (all unit types; often below market)"
    if p.get("lat") is not None:
        da = {a: round(km((p["lat"], p["lon"]), refs[a]), 2) for a in zone["anchors"]}
        p["km_iskcon"], p["km_kataria"] = da["ISKCON Temple"], da["Kataria Automobiles"]
        p["near"] = min(da.values()); p["near_to"] = min(da, key=da.get)
        p["gmaps"] = f"https://www.google.com/maps/search/?api=1&query={p['lat']},{p['lon']}"

cache_f = J("data/road_cache.json")
cache = json.load(open(cache_f, encoding="utf-8")) if os.path.exists(cache_f) else {}
key = lambda p: f"{p['lat']:.5f},{p['lon']:.5f}"
road = [SCHOOL, CITY]
need = sorted({key(p) for p in props if p.get("lat") is not None and any(key(p) + "|" + n not in cache for n in road)})
for i in range(0, len(need), 80):
    chunk = need[i:i + 80]
    pts = [f"{refs[n][1]},{refs[n][0]}" for n in road] + [f"{c.split(',')[1]},{c.split(',')[0]}" for c in chunk]
    url = ("https://router.project-osrm.org/table/v1/driving/" + ";".join(pts) + "?sources=" + ";".join(str(j) for j in range(len(road))) +
           "&annotations=distance,duration")
    try:
        res = json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "flat-distance-helper/1.0"}), timeout=120))
        for si, n in enumerate(road):
            for di, c in enumerate(chunk):
                cache[c + "|" + n] = [round(res["distances"][si][len(road) + di] / 1000, 1), round(res["durations"][si][len(road) + di] / 60)]
    except Exception as e:
        print("road distances not fetched:", e)
json.dump(cache, open(cache_f, "w", encoding="utf-8"), indent=0)

out, dropped = [], []
for p in props:
    if p.get("lat") is not None and key(p) + "|" + CITY in cache:
        p["km_school"], p["min_school"] = cache[key(p) + "|" + SCHOOL]
        p["km_city"], p["min_city"] = cache[key(p) + "|" + CITY]
    in_zone = p.get("near") is not None and p["near"] <= zone["max_km_anchor"] and p.get("km_city", 0) <= zone["max_road_km_centre"]
    max_age = zone.get("max_age_years")
    if max_age is not None and not p.get("mine") and (p.get("age") is None or p["age"] > max_age):
        in_zone = False  # too old (or age unknown: no RERA number, so most likely built before 2017)
    (out if in_zone or p.get("mine") else dropped).append(p)
out.sort(key=lambda r: (r.get("done") or "0000"), reverse=True)  # newest first
for i, r in enumerate(out, 1):
    r["rank"] = i
json.dump(out, open(J("data/properties.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

fmt_price = lambda p: (f"Rs {p['price'][0]:g}" + (f"-{p['price'][1]:g}" if p['price'][1] != p['price'][0] else "") + " lakh") if p.get("price") else ""
bhk_txt = lambda p: (", ".join(map(str, p["bhk"])) + " BHK" + (" (est.)" if (p.get("bhk_source") or "").startswith("estimate") else "")) if p.get("bhk") else "not known"
cols = ["rank", "id", "name", "kind", "locality", "status", "possession", "bhk", "bhk_source", "sizes_3bhk", "price", "price_how", "near_to", "near",
        "km_city", "min_city", "km_school", "min_school", "rera", "brochure", "floor_plan_pdf", "gmaps", "sy_url", "note"]
with open(J("ranking.csv"), "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, cols, extrasaction="ignore"); w.writeheader()
    for p in out:
        w.writerow(dict(p, bhk=bhk_txt(p), price=fmt_price(p), sizes_3bhk=", ".join(map(str, p["sizes_3bhk"]))))
md = ["# 3 BHK on Kalavad Road (Rajkot), near ISKCON Temple / Kataria Automobiles", "",
      f"Built {TODAY}. Zone: within {zone['max_km_anchor']} km of ISKCON Temple or Kataria Automobiles and at most {zone['max_road_km_centre']} km by road "
      "from the ST bus port. Sources: Square Yards, Gujarat RERA, your own entries (data/manual.json).", "",
      "| # | Name | BHK | 3 BHK sizes (sq ft) | Price | Status | Near | To centre | Brochure / plan |", "|---|---|---|---|---|---|---|---|---|"]
for p in out:
    docs = " ".join(x for x in [f"[brochure]({p['brochure']})" if p.get("brochure") else "", f"[plan]({p['floor_plan_pdf']})" if p.get("floor_plan_pdf") else ""] if x)
    md.append(f"| {p['rank']} | {p['name']}{' (yours)' if p.get('mine') else ''} | {bhk_txt(p)} | {', '.join(map(str, p['sizes_3bhk']))} | {fmt_price(p)} | "
              f"{p.get('status', '')} | {p.get('near', '')} km {(p.get('near_to') or '').split()[0]} | {p.get('km_city', '')} km | {docs} |")
open(J("ranking.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")

t = R("scripts/template.html")
t = t.replace("/*LEAFLET_CSS*/", R("vendor/leaflet.css")).replace("/*LEAFLET_JS*/", R("vendor/leaflet.js"))
data = {"projects": out, "ads": cfg["ads"], "refs": refs, "zone": zone, "sources": cfg["sources"], "built": str(TODAY),
        "counts": {"sy": len(sy), "rera": len(rera), "mine": sum(1 for p in out if p.get("mine"))}}
t = t.replace("/*DATA*/null", json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))
open(J("index.html"), "w", encoding="utf-8").write(t)
print("ok:", len(out), "properties (", sum(1 for p in out if p.get("new_from_rera")), "only in RERA,", sum(1 for p in out if p.get("mine")), "yours );",
      sum(1 for p in out if 3 in p["bhk"]), "with 3 BHK;", sum(1 for p in out if p.get("price")), "with a price;",
      sum(1 for p in out if p["photos"]), "with photos;", sum(1 for p in out if p.get("floor_plan_pdf") or p["floor_plans"]), "with floor plan;",
      len(dropped), "outside the zone")
