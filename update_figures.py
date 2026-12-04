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

def toy_dates():
    """Release dates from the toy-people.com POP UP PARADE news page (used when Good Smile's page has none).
    Each announcement on that page shows its title and a "Scheduled Release" date."""
    out = []
    try:
        listing = get("https://www.toy-people.com/en/?tag=pop-up-parade")
        marks = [(m.start(), m.group(1)) for m in re.finditer(r'href=["\'](?:https://www\.toy-people\.com)?/en/\?p=(\d+)["\']', listing)]
        firsts = []
        for pos, pid in marks:
            if not firsts or firsts[-1][1] != pid:
                firsts.append((pos, pid))
        for i, (pos, pid) in enumerate(firsts):
            end = firsts[i + 1][0] if i + 1 < len(firsts) else len(listing)
            text = H.unescape(re.sub(r"<[^>]+>", " ", listing[pos:end]))
            d = re.search(r"Scheduled Release[：:]\s*([A-Z][a-z]{2} \d{4})", text)
            if d:
                out.append((slug(text), d.group(1)))
        print("release dates read from news page:", len(out), "of", len(firsts), "announcements")
    except Exception as e:
        print("news page not available:", e)
    return out

def toy_date_for(name, toy):
    n = slug(name)
    return next((d for t, d in toy if n and n in t), "")

with open("figures.json", encoding="utf-8") as f:
    figures = json.load(f)
with open("links.txt", encoding="utf-8") as f:
    urls = [l.strip() for l in f if l.strip().startswith("http")]
print("links in links.txt:", len(urls))
toy = toy_dates()
dated = set()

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
        date = release(page) or toy_date_for(name, toy)
        if not date:
            txt = re.sub(r"<[^>]+>", " ", page)
            print("   no date for", name, "- hints:", [m.strip() for m in re.findall(r".{0,30}\b20(?:26|27|28)\b.{0,30}", txt)[:3]])
        fig = next((x for x in figures if x.get("url") == url or slug(x["n"]) == slug(name)), None)
        if fig:
            fig["url"] = url
            if img: fig["img"] = img
            if date:
                fig["r"] = date
                dated.add(slug(fig["n"]))
            if series and fig.get("s") in ("", "POP UP PARADE"): fig["s"] = series
            print("UPDATED ", name, "|", date or "date not found", "|", "img" if img else "NO IMG")
        else:
            figures.append({"n": name, "s": series or "POP UP PARADE", "m": "Good Smile Company",
                            "sc": scale_of(name), "r": date or "TBA", "img": img, "url": url})
            print("ADDED   ", name, "|", date or "date not found", "|", "img" if img else "NO IMG")
    except Exception as e:
        print("FAIL    ", url, e)

for x in figures:
    if slug(x["n"]) not in dated:
        d = toy_date_for(x["n"], toy)
        if d and d != x.get("r"):
            print("DATE    ", x["n"], ":", x.get("r"), "->", d)
            x["r"] = d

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
