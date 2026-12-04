"""Finds upcoming POP UP PARADE releases and updates figures.json.
1. Reads the toy-people.com POP UP PARADE news page to find recent announcements.
2. For each, finds the link to the Good Smile product page and reads the figure's
   name, series and main image from Good Smile's own page.
3. Adds new figures, updates dates and pictures of existing ones, and removes
   figures whose release month has passed.
Prints a line for everything it does, so problems are easy to spot."""
import datetime, html as H, json, re, time, urllib.request

HDR = {"User-Agent": "Mozilla/5.0 (KitsuKorner catalog updater)"}
TAG = "https://www.toy-people.com/en/?tag=pop-up-parade"
MAX_ARTICLES = 40
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

def get(u):
    r = urllib.request.urlopen(urllib.request.Request(u, headers=HDR), timeout=30)
    return r.read().decode("utf-8", "ignore")

def slug(t):
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")

def ym(r):
    m = re.search(r"([A-Z][a-z]{2}) (\d{4})", r or "")
    return (int(m.group(2)), MON.index(m.group(1))) if m and m.group(1) in MON else None

def meta(page, prop):
    m = re.search(r'<meta[^>]+property=["\']%s["\'][^>]+content=["\']([^"\']*)' % prop, page) or \
        re.search(r'<meta[^>]+content=["\']([^"\']*)["\'][^>]+property=["\']%s["\']' % prop, page)
    return H.unescape(m.group(1)) if m else ""

def title_of(page):
    t = meta(page, "og:title")
    if not t:
        m = re.search(r"<title>(.*?)</title>", page, re.S)
        t = H.unescape(m.group(1)).strip() if m else ""
    return t

def clean_name(t):
    t = re.sub(r"\s*[｜|].*$", "", t).strip()
    t = re.sub(r"^\(?Rerelease\)?\s*", "", t)
    return re.sub(r"^POP UP PARADE\s+", "", t).strip()

def scale_of(name):
    return "POP UP PARADE L" if "L Size" in name else "POP UP PARADE SP" if name.startswith("SP ") else "POP UP PARADE"

with open("figures.json", encoding="utf-8") as f:
    figures = json.load(f)

today = datetime.date.today()
this_month = (today.year, today.month - 1)

listing = get(TAG)
links = []
for h in re.findall(r'href=["\'](?:https://www\.toy-people\.com)?(/en/\?p=\d+)["\']', listing):
    if h not in links:
        links.append(h)
print("articles found on listing page:", len(links))

debug_left = 4
for h in links[:MAX_ARTICLES]:
    try:
        art = get("https://www.toy-people.com" + h)
        time.sleep(1)
        title = title_of(art)
        if "POP UP PARADE" not in title.upper():
            continue
        d = re.search(r"Scheduled Release[：:]\s*([A-Z][a-z]{2} \d{4})", art)
        date = d.group(1) if d else ""
        gl = re.findall(r"https?://(?:www\.)?goodsmile\.(?:com|info)/[a-z\-]{2,7}/product/\d+", art)
        gl = [u for u in gl if not u.endswith(("add-to-cart", "apply"))]
        if not gl:
            seen = [u for u in dict.fromkeys(re.findall(r'href=["\']([^"\']*(?:goodsmile|gsc|good-smile)[^"\']*)["\']', art, re.I))][:6]
            print("NO-LINK ", title[:70])
            if debug_left > 0:
                debug_left -= 1
                print("   goodsmile-related hrefs on that page:", seen if seen else "none")
            continue
        gs_url = re.sub(r"/[a-z\-]{2,7}/product/", "/en/product/", gl[0])
        gs = get(gs_url)
        time.sleep(1)
        name = clean_name(title_of(gs))
        img = meta(gs, "og:image")
        s = re.search(r"search_title=\d+[\"'][^>]*>([^<]+)<", gs)
        series = H.unescape(s.group(1)).strip() if s else ""
        if not name:
            print("NO-NAME ", gs_url)
            continue
        match = next((x for x in figures if x.get("url") == gs_url or slug(x["n"]) == slug(name)), None)
        if match:
            match["url"] = gs_url
            if img and "ogp.png" not in img:
                match["img"] = img
            if date:
                match["r"] = date
            print("UPDATED ", name, "|", date, "|", "img" if img else "no img")
        else:
            figures.append({"n": name, "s": series or "POP UP PARADE", "m": "Good Smile Company",
                            "sc": scale_of(name), "r": date or "TBA",
                            "img": img if "ogp.png" not in img else "", "url": gs_url})
            print("ADDED   ", name, "|", date, "|", series)
    except Exception as e:
        print("FAIL    ", h, e)

kept = []
for x in figures:
    d = ym(x.get("r"))
    if d and d < this_month:
        print("REMOVED ", x["n"], "(release month passed)")
    else:
        kept.append(x)

with open("figures.json", "w", encoding="utf-8") as f:
    json.dump(kept, f, ensure_ascii=False, indent=1)
print("figures in list now:", len(kept))
