"""Reads links.txt (one Good Smile product page link per line) and updates figures.json
with each figure's name, series, release date and main picture, taken from Good Smile's own page.
Figures whose release month has passed are removed. Prints one line per link."""
import datetime, html as H, json, re, time, urllib.request

HDR = {"User-Agent": "Mozilla/5.0 (KitsuKorner catalog updater)"}
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers=HDR), timeout=30).read().decode("utf-8", "ignore")

def slug(t):
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")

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

def release(page):
    m = re.search(r"Shipping\s*(\d{2})/(\d{4})", page) or re.search(r"Release Date:?\s*(\d{2})/(\d{4})", page)
    if m:
        return "%s %s" % (MON[int(m.group(1)) - 1], m.group(2)) if 1 <= int(m.group(1)) <= 12 else ""
    m = re.search(r"Release Date\s*(\d{4})/(\d{2})", page)
    if m and 1 <= int(m.group(2)) <= 12:
        return "%s %s" % (MON[int(m.group(2)) - 1], m.group(1))
    return ""

def ym(r):
    m = re.search(r"([A-Z][a-z]{2}) (\d{4})", r or "")
    return (int(m.group(2)), MON.index(m.group(1))) if m and m.group(1) in MON else None

def scale_of(name):
    return "POP UP PARADE L" if "L Size" in name else "POP UP PARADE SP" if name.startswith("SP ") else "POP UP PARADE"

with open("figures.json", encoding="utf-8") as f:
    figures = json.load(f)
with open("links.txt", encoding="utf-8") as f:
    urls = [l.strip() for l in f if l.strip().startswith("http")]
print("links in links.txt:", len(urls))

for url in dict.fromkeys(urls):
    try:
        page = get(url)
        time.sleep(1)
        name = clean_name(title_of(page))
        if not name:
            print("NO-NAME ", url)
            continue
        img = meta(page, "og:image")
        img = "" if "ogp.png" in img else img
        s = re.search(r"search_title=\d+[\"'][^>]*>([^<]+)<", page)
        series = H.unescape(s.group(1)).strip() if s else ""
        date = release(page)
        fig = next((x for x in figures if x.get("url") == url or slug(x["n"]) == slug(name)), None)
        if fig:
            fig["url"] = url
            if img: fig["img"] = img
            if date: fig["r"] = date
            if series and fig.get("s") in ("", "POP UP PARADE"): fig["s"] = series
            print("UPDATED ", name, "|", date or "date not found", "|", "img" if img else "NO IMG")
        else:
            figures.append({"n": name, "s": series or "POP UP PARADE", "m": "Good Smile Company",
                            "sc": scale_of(name), "r": date or "TBA", "img": img, "url": url})
            print("ADDED   ", name, "|", date or "date not found", "|", "img" if img else "NO IMG")
    except Exception as e:
        print("FAIL    ", url, e)

today = datetime.date.today()
this_month = (today.year, today.month - 1)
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
