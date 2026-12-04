"""Checks which Good Smile / news pages the GitHub runner can read, and what they contain.
Only prints information. Changes nothing."""
import re, urllib.request

URLS = [
    "https://www.goodsmile.com/robots.txt",
    "https://www.goodsmile.com/sitemap.xml",
    "https://www.goodsmile.com/en/sitemap.xml",
    "https://www.goodsmile.com/en/search?search_keyword=POP+UP+PARADE",
    "https://www.goodsmile.com/en/product/1140730/POP+UP+PARADE+Vash+the+Stampede+L+Size",
    "https://www.goodsmile.info/en/products/",
    "https://www.toy-people.com/en/?tag=pop-up-parade",
]
HDR = {"User-Agent": "Mozilla/5.0 (KitsuKorner catalog updater)"}

for u in URLS:
    print("=" * 70)
    print(u)
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers=HDR), timeout=30)
        body = r.read().decode("utf-8", "ignore")
        print("STATUS", r.status, "| size", len(body))
        links = sorted(set(re.findall(r'/en/product/\d+/[^"\'\s<>)]+', body)))
        print("product links found:", len(links))
        for l in links[:8]:
            print("   ", l)
        og = re.search(r'og:image["\'][^>]*content=["\']([^"\']+)', body)
        print("og:image:", og.group(1) if og else "none")
        for m in re.findall(r'(?:Release Date|Scheduled Release)[^<\n]{0,40}', body)[:5]:
            print("   date text:", m.strip())
        if "robots" in u or "sitemap" in u:
            print(body[:600])
    except Exception as e:
        print("FAILED:", e)
