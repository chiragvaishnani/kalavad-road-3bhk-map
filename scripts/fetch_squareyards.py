"""Fetch Square Yards projects in the zone (within zone.max_km_anchor km of the anchors in data/listings.json):
list pages for nearby localities, then each project page (status, BHK config, sizes, unit table with prices, price per
sq ft, photos). Writes data/squareyards.json. Raw pages are cached in data/cache/sy/ (delete to refresh).
Usage: python -I -X utf8 scripts/fetch_squareyards.py ."""
import html, json, math, os, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

P = sys.argv[1] if len(sys.argv) > 1 else "."
J = lambda p: os.path.join(P, p)
CACHE = J("data/cache/sy"); os.makedirs(CACHE, exist_ok=True)
cfg = json.load(open(J("data/listings.json"), encoding="utf-8"))
anchors = [cfg["refs"][a] for a in cfg["zone"]["anchors"]]
MAXK = cfg["zone"]["max_km_anchor"]
LOCS = ["mota-mava", "nana-mava", "kalavad-road", "kalawad-road", "kankot", "150-feet-ring-road", "mavdi"]
NAMES = {"mota-mava": "Mota Mava", "nana-mava": "Nana Mava", "kalavad-road": "Kalavad Road", "kalawad-road": "Kalavad Road",
         "kankot": "Kankot", "150-feet-ring-road": "150 Ft Ring Road", "mavdi": "Mavdi"}
HDR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36",
       "Accept": "text/html"}

def get(url):
    f = os.path.join(CACHE, re.sub(r"\W+", "_", url.split("squareyards.com/")[1])[:150] + ".html")
    if os.path.exists(f):
        return open(f, encoding="utf-8").read()
    for i in range(3):
        try:
            h = urllib.request.urlopen(urllib.request.Request(url, headers=HDR), timeout=60).read().decode("utf-8", "ignore")
            open(f, "w", encoding="utf-8").write(h)
            return h
        except Exception as e:
            if getattr(e, "code", 0) == 404:
                return ""
            time.sleep(2 + 3 * i)
    return ""

text = lambda h: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?s)<(script|style).*?</\1>", " ", h)))).strip()

def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    return 2 * 6371 * math.asin(math.sqrt(math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2))

cards = {}
for loc in LOCS:
    for page in range(1, 9):
        h = get(f"https://www.squareyards.com/projects-in-{loc}-rajkot" + (f"?page={page}" if page > 1 else ""))
        new = 0
        for m in re.finditer(r'<[^>]*data-lat="([\d.]+)"[^>]*>', h):
            tag = m.group(0)
            a = dict(re.findall(r'data-(\w+)="([^"]*)"', tag))
            if not a.get("long") or not a.get("url"):
                continue
            key = a["url"]
            if key in cards:
                continue
            new += 1
            cards[key] = {"name": html.unescape(a.get("name", "")), "lat": float(a["lat"]), "lon": float(a["long"]), "locality": NAMES[loc],
                          "url": "https://www.squareyards.com/" + a["url"].lstrip("/")}
        if not new:
            break
inzone = [c for c in cards.values() if min(km((c["lat"], c["lon"]), a) for a in anchors) <= MAXK]
print("Square Yards projects listed:", len(cards), "| in zone:", len(inzone))

def project(c):
    h = get(c["url"])
    t = text(h)
    a = t.find("See on map"); b = t.find("On this page", a)
    head = t[a:b if b > a else a + 1500] if a >= 0 else ""
    g = lambda rx: (re.search(rx, head) or [None, ""])[1].strip()
    units, seen = [], set()
    for row in re.findall(r"(?s)<tr[^>]*>(.*?)</tr>", h):
        cells = [text(x) for x in re.findall(r"(?s)<td[^>]*>(.*?)</td>", row)]
        if len(cells) >= 2 and re.search(r"\d\s*BHK|RK", cells[0]) and re.fullmatch(r"[\d,.]+", cells[1]):
            k = "|".join(cells[:3])
            if k not in seen:
                seen.add(k); units.append({"type": re.sub(r" (Apartment|Flat|Villa)s?$", "", cells[0]), "sqft": float(cells[1].replace(",", "")),
                                           "price": cells[2] if len(cells) > 2 else ""})
    psf, psf_from = None, ""
    for row in re.findall(r"(?s)<tr[^>]*>(.*?)</tr>", h):
        cells = [text(x) for x in re.findall(r"(?s)<td[^>]*>(.*?)</td>", row)]
        if len(cells) == 2 and re.fullmatch(r"₹\s?[\d,]+", cells[1]):
            v = int(re.sub(r"\D", "", cells[1]))
            if cells[0].lower() == c["name"].lower():
                psf, psf_from = v, "project"
            elif not psf_from and cells[0].lower() == c["locality"].lower():
                psf, psf_from = v, "locality average"
    own = re.search(r"₹\s?([\d,]+) Per Sq\. ?Ft", head)
    if own:
        psf, psf_from = int(own[1].replace(",", "")), "project"
    slug = c["url"].rstrip("/").split("/")[-3]
    imgs = sorted({u for u in re.findall(r"https://static\.squareyards\.com/resources/images/[^\"' ?)]+\.(?:jpg|jpeg|png|webp)", h, re.I)
                   if slug in u.lower() and not re.search(r"/tn-|logo|floor", u, re.I)})
    plans = sorted({u for u in re.findall(r"https://static\.squareyards\.com/resources/images/[^\"' ?)]+\.(?:jpg|jpeg|png|webp)", h, re.I)
                    if slug in u.lower() and re.search(r"floor", u, re.I)})
    cfg_txt = g(r"Unit Config (.*?) Size") or g(r"with ([\d, ]+BHK)")
    bhk = sorted({int(x) for x in re.findall(r"\d", " ".join([cfg_txt] + [u["type"] for u in units]))} & {1, 2, 3, 4, 5})
    return dict(c, status=g(r"Project Status (.*?) (?:RERA|Unit Config|Possession|Why)"), rera=g(r"RERA: (\S+)"),
                price=(re.search(r"₹\s?[\d.]+ ?(?:Lac|Cr|L)(?: - [\d.]+ ?(?:Lac|Cr))?", head) or [""])[0],
                config=cfg_txt, size=g(r"Size (.*?) Sq\. ?Ft"), units_total=int(g(r"Number of Units (\d+)") or 0) or None,
                bhk=bhk, units=units, psf=psf, psf_from=psf_from, photos=imgs[:6], floor_plans=plans[:6])

with ThreadPoolExecutor(6) as ex:
    out = list(ex.map(project, inzone))
json.dump({"read_on": time.strftime("%Y-%m-%d"), "projects": out}, open(J("data/squareyards.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("wrote data/squareyards.json:", len(out), "| with BHK:", sum(1 for p in out if p["bhk"]), "| with photo:", sum(1 for p in out if p["photos"]),
      "| with price:", sum(1 for p in out if p["price"] or any("Lac" in u["price"] or "Cr" in u["price"] for u in p["units"])))
