"""Finds new preorder links and adds them to links.txt. Run before update_figures.py."""
import datetime, json, re, time, urllib.request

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

def goodsmile():
    page = get("https://www.goodsmile.com/en").replace("\\/", "/")
    paths = re.findall(r"/en/product/\d{7,}(?:/[^\"'\s<>?#\\)]*)?", page)
    return ["https://www.goodsmile.com" + p for p in paths]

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
