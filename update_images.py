"""Reads each figure's Good Smile product page (the "url" field in figures.json)
and saves the page's main image link (og:image) into the "img" field."""
import json, re, urllib.request

def og_image(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (KitsuKorner catalog updater)"})
    html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore")
    m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)', html) \
        or re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']', html)
    return m.group(1) if m else ""

with open("figures.json", encoding="utf-8") as f:
    figures = json.load(f)

for fig in figures:
    url = fig.get("url", "")
    if not url:
        continue
    try:
        img = og_image(url)
        if img:
            fig["img"] = img
            print("OK  ", fig["n"], img)
        else:
            print("NONE", fig["n"], "(no og:image found)")
    except Exception as e:
        print("FAIL", fig["n"], e)

with open("figures.json", "w", encoding="utf-8") as f:
    json.dump(figures, f, ensure_ascii=False, indent=1)
