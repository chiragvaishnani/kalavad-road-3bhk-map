"""Fetch residential projects from Gujarat RERA (gujrera.gujarat.gov.in public API) that lie in the zone
(within zone.max_km_anchor km of the anchors in data/listings.json), with units, declared prices, and document links
(brochure, approved building plan = floor plans, layout plan, site photo). Writes data/rera.json.
Raw answers are cached in data/cache/rera/ (delete to refresh).
Usage: python -I -X utf8 scripts/fetch_rera.py ."""
import json, math, os, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

P = sys.argv[1] if len(sys.argv) > 1 else "."
J = lambda p: os.path.join(P, p)
BASE = "https://gujrera.gujarat.gov.in"
DL = BASE + "/vdms/download/"
CACHE = J("data/cache/rera"); os.makedirs(CACHE, exist_ok=True)
cfg = json.load(open(J("data/listings.json"), encoding="utf-8"))
anchors = [cfg["refs"][a] for a in cfg["zone"]["anchors"]]
MAXK = cfg["zone"]["max_km_anchor"]
TERMS = ["Mota Mava", "Nana Mava", "Kalawad Road", "Kalavad Road", "Kalawad Rd", "Kalavad", "Kalawad", "Kankot", "150 Feet Ring Road",
         "150 Ft Ring Road", "Kalawad Marg", "Vagudad", "Ambika Township", "Speedwell", "Mavdi", "Moti Mavdi", "Raiya", "Gandhigram"]
HDR = {"User-Agent": "Mozilla/5.0", "Accept": "application/json", "Content-Type": "application/json"}

def get(path, body=None, key=None):
    f = os.path.join(CACHE, (key or re.sub(r"\W+", "_", path)) + ".json")
    if os.path.exists(f):
        return json.load(open(f, encoding="utf-8"))
    for i in range(3):
        try:
            req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body else None, headers=HDR)
            d = json.load(urllib.request.urlopen(req, timeout=60))
            json.dump(d, open(f, "w", encoding="utf-8"))
            return d
        except Exception as e:
            err = e; time.sleep(2 + i * 3)
    print("fail", path, err); return None

def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    return 2 * 6371 * math.asin(math.sqrt(math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2))

found = {}
for t in TERMS:
    d = get("/project_reg/public/global-search", {"query": t, "startWith": 0, "dataSize": 100}, "search_" + re.sub(r"\W+", "_", t))
    for x in (d or {}).get("data") or []:
        if x.get("entityType") == "PROJECT" and x.get("distCode") == "RAJK" and re.search("Residential|Mixed", x.get("ptype") or "", re.I):
            found[x["entityId"]] = x
print("RERA residential/mixed projects found:", len(found))

def locate(x):
    d = get(f"/maplocation/public/getProjectLocations/{x['entityId']}", key=f"loc_{x['entityId']}")
    pts = [(float(c["lat"]), float(c["lang"])) for c in (d or {}).get("coordinates") or []
           if c.get("lat") and c.get("lang") and 20 < float(c["lat"]) < 25 and 68 < float(c["lang"]) < 75]
    if not pts:
        return None
    lat, lon = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
    return x, round(lat, 6), round(lon, 6), min(km((lat, lon), a) for a in anchors)

with ThreadPoolExecutor(6) as ex:
    locs = [r for r in ex.map(locate, found.values()) if r]
kept = [r for r in locs if r[3] <= MAXK]
print("with map location:", len(locs), "| in zone:", len(kept))

def bhk_of(text):
    return sorted({int(m) for m in re.findall(r"(\d)\s*-?\s*B\.?\s*H\.?\s*K", text or "", re.I)})

def detail(r):
    x, lat, lon, near = r
    i = x["entityId"]
    det = (get(f"/project_reg/public/getproject-details/{i}", key=f"det_{i}") or {}).get("data") or {}
    un = ((get(f"/dashboard/get-all-view-unit-details-by-id/{i}", key=f"units_{i}") or {}).get("data") or [{}])[0] or {}
    doc = ((get(f"/project_reg/public/getproject-doc/{i}", key=f"doc_{i}") or {}).get("data") or {}).get("projectdoc") or {}
    pdt = det.get("projectDetail") or {}
    inv = [{"type": v.get("typeOfInventory"), "count": v.get("noOfInventory"), "booked": v.get("noOfInventoryBooked"),
            "carpet_sqm": v.get("carpetArea")} for d in det.get("dev") or [] for v in d.get("internalDev") or []]
    text = " ".join([x.get("description") or "", pdt.get("projectDesc") or "", " ".join(v["type"] or "" for v in inv)])
    bhk = bhk_of(text); bhk_how = "RERA description" if bhk else ""
    flats = [v for v in inv if re.search("flat|apartment|residential|bhk", v["type"] or "", re.I) and v["count"]]
    avg = None
    if flats:
        avg = sum(v["carpet_sqm"] or 0 for v in flats) / max(1, sum(v["count"] for v in flats))
    elif un.get("averageunit"):
        avg = float(un["averageunit"])
    if not bhk and avg:
        bhk = [1 if avg < 35 else 2 if avg < 62 else 3 if avg < 120 else 4]; bhk_how = f"estimated from average carpet {avg:.0f} sq m"
    f = lambda k: float(un[k]) if un.get(k) not in (None, "", "null") else None
    link = lambda k: DL + doc[k] if doc.get(k) else None
    return {"rera_id": i, "name": (x.get("entityName") or "").strip().title(), "rera": x.get("regNo"), "lat": lat, "lon": lon,
            "near_km": round(near, 2), "type": x.get("ptype"), "description": (x.get("description") or pdt.get("projectDesc") or "").strip(),
            "address": (x.get("address") or "").strip(), "start": pdt.get("startDateStr"), "end": pdt.get("completionDateStr"),
            "rera_status": pdt.get("projectStatus"), "bhk": bhk, "bhk_how": bhk_how, "inventory": inv,
            "carpet_sqm_min": f("mincararea"), "carpet_sqm_max": f("maxcararea"), "units_total": int(f("totunit") or 0) or None,
            "cost_min": f("mincost") or x.get("mincost") or None, "cost_max": f("maxcost") or x.get("maxcost") or None,
            "photo": link("projectphotoUId") or (DL + x["imageUid"] if x.get("imageUid") else None),
            "brochure": link("brochureOfCurrentProjectDocUId"), "floor_plan": link("approvedBuildingPlanPlottingPlanUId"),
            "layout_plan": link("approveLayoutPlanDocUId")}

with ThreadPoolExecutor(5) as ex:
    out = sorted(ex.map(detail, kept), key=lambda r: r["near_km"])
json.dump({"read_on": time.strftime("%Y-%m-%d"), "source": BASE, "projects": out}, open(J("data/rera.json"), "w", encoding="utf-8"),
          ensure_ascii=False, indent=1)
print("wrote data/rera.json:", len(out), "projects;", sum(1 for r in out if 3 in r["bhk"]), "with 3 BHK")
