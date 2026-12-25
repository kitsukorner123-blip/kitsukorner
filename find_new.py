"""Finds new preorder links and adds them to links.txt. Run before update_figures.py."""
import datetime, json, re, time, urllib.parse, urllib.request

HDR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36",
       "Accept-Language": "en-US,en;q=0.9"}
DAYS = 30  # Solaris: only products published in the last 30 days

def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers=HDR), timeout=30).read().decode("utf-8", "ignore")

def key(u):
    m = re.search(r"goodsmile\.com/.*?/product/(\d+)", u)
    if m: return "gs" + m.group(1)
    m = re.search(r"solarisjapan\.com/(?:[a-z]{2}/)?products/([^/?#\s]+)", u)
    return "sj" + m.group(1).lower() if m else u.strip()

# names that are not figures, so they are never added to links.txt
GOODS = r"plush|chocopuni|kuripan|huggy|rubber|cycling|plamax|plamatea|moderoid|plastic model|model series|blind box|keychain|backpack|outfit set|face plate|care parts|more custom|decals|coin bank|dioramansion|pouch|\\bbag\\b|pu ball|night light|water bottle|nendoroid more|nendoroid plus"

def goodsmile():
    """Every product on Good Smile's Preorder list, 60 at a time (the same request as its "See more" button)."""
    flt = {"search_keyword": "", "search_over18": False, "search_category": [], "search_maker": [], "search_title": [],
           "search_status": "1", "release_date_from": "", "release_date_to": "", "search_bonus": False,
           "search_exclusive": False, "search_sale": False, "search_sales_origin": False, "tag": []}
    out, seen = [], set()
    for n in range(30):
        q = urllib.parse.urlencode({"filter": json.dumps(flt, separators=(",", ":")), "orderBy": 1, "limit": 60,
                                    "offset": n * 60, "couponId": "null", "searchIndex": -1})
        page = get("https://www.goodsmile.com/en/search/list?" + q)
        fresh = 0
        for pid, body in re.findall(r'<a[^>]+href="[^"]*?/en/product/(\d+)[^"]*"[^>]*>(.*?)</a>', page, re.S):
            if pid in seen:
                continue
            seen.add(pid)
            fresh += 1
            if not re.search(GOODS, re.sub(r"<[^>]+>|\s+", " ", body), re.I):
                out.append("https://www.goodsmile.com/en/product/" + pid)
        if not fresh:
            break
        time.sleep(1)
    if not seen:
        raise ValueError("the pre-order list came back empty (the site may have changed)")
    return out

def solaris():
    cutoff = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=DAYS)
    out = []
    for n in range(1, 21):
        url = "https://solarisjapan.com/collections/figure-pre-orders/products.json?limit=250&page=%d" % n
        items = json.loads(get(url)).get("products") or []
        if not items:
            break
        for p in items:
            d = p.get("published_at")
            if d and datetime.datetime.fromisoformat(d.replace("Z", "+00:00")) >= cutoff:
                out.append("https://solarisjapan.com/products/" + p["handle"])
        time.sleep(1)
    return out

with open("links.txt", encoding="utf-8") as f:
    text = f.read()
seen = {key(l) for l in text.splitlines() if l.startswith("http")}
new = []
for name, finder in (("Good Smile", goodsmile), ("Solaris", solaris)):
    try:
        found = finder()
        added = 0
        for u in found:
            if key(u) not in seen:
                seen.add(key(u))
                new.append(u)
                added += 1
        print("%s: %d links found, %d new" % (name, len(found), added))
    except Exception as e:
        print("%s: could not check -" % name, e)  # the normal update still runs
if new:
    with open("links.txt", "a", encoding="utf-8") as f:
        f.write(("" if text.endswith("\n") or not text else "\n") + "\n".join(new) + "\n")
