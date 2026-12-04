"""Looks inside Good Smile's search page to see how it lists products. Prints only."""
import re, urllib.request

HDR = {"User-Agent": "Mozilla/5.0 (KitsuKorner catalog updater)"}
URLS = [
    "https://www.goodsmile.com/en/search?search_keyword=Vash+the+Stampede",
    "https://www.goodsmile.com/en/search?search_keyword=POP+UP+PARADE",
]
for u in URLS:
    print("=" * 70)
    print(u)
    try:
        body = urllib.request.urlopen(urllib.request.Request(u, headers=HDR), timeout=30).read().decode("utf-8", "ignore")
    except Exception as e:
        print("FAILED:", e)
        continue
    print("size", len(body))
    for word in ["Vash", "POP UP PARADE", "POP+UP+PARADE", "1140730"]:
        print(word, "->", body.count(word), "times")
    for m in list(re.finditer(r"1140730|Vash the Stampede", body))[:3]:
        a = max(0, m.start() - 250)
        print("--- snippet:", body[a:m.end() + 250].replace("\n", " "))
    api = sorted(set(re.findall(r"""["'](/[^"'\s]*(?:api|search|product)[^"'\s]*)["']""", body)))[:25]
    print("path-like strings with api/search/product:")
    for a in api:
        print("   ", a)
    print("script tags:", re.findall(r'<script[^>]+src=["\']([^"\']+)', body)[:10])
