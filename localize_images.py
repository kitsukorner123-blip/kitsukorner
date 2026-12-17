"""Downloads each figure's photos into images/ and rewrites figures.json to use those local files,
so the site no longer depends on Good Smile / Shopify / Solaris servers.

Run from the folder that holds figures.json:
    python localize_images.py          # cover photo only (img)  -> small, fast
    python localize_images.py --all    # every photo in "imgs"   -> several thousand files, big repo

Safe to re-run: files already downloaded are skipped. A backup is saved as figures.json.bak.
(Also runs automatically in the "Update figures" GitHub workflow.)
NOTE: update_figures.py / update_images.py put remote links back into figures.json when they run,
so run this script again after them, then commit the images/ folder and figures.json.
"""
import hashlib, json, os, re, shutil, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

ALL = "--all" in sys.argv
DEADLINE = time.time() + 12 * 60   # stop downloading after 12 minutes (what we got is still saved)
GS_FAILS = 0                        # Good Smile failures in a row; 5 -> skip the rest of them this run
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
os.makedirs("images", exist_ok=True)


def slug(t):
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")[:70]


def headers(url, variant):
    p = urlparse(url)
    h = {"User-Agent": UA, "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
         "Accept-Language": "en-US,en;q=0.9"}
    if variant == 0:    # looks like a browser on the store's own website
        h["Referer"] = f"{p.scheme}://{p.netloc}/"
    elif variant == 2:  # looks like a browser on the figure's page
        h["Referer"] = "https://www.goodsmile.com/en/"
    return h          # variant 1 = no referrer at all


def fetch(url, dest):
    global GS_FAILS
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        return True
    is_gs = "goodsmile.com" in url
    if time.time() > DEADLINE or (is_gs and GS_FAILS >= 5):
        return False
    err = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers=headers(url, attempt))
            data = urllib.request.urlopen(req, timeout=15).read()
            if len(data) < 500:
                raise ValueError("too small")
            with open(dest, "wb") as f:
                f.write(data)
            if is_gs:
                GS_FAILS = 0
            return True
        except Exception as e:
            err = e
            time.sleep(2 * (attempt + 1))
    if is_gs:
        GS_FAILS += 1
        if GS_FAILS == 5:
            print("Good Smile keeps refusing (site down?) - skipping the rest of its photos this run.")
    print("FAIL", url[:100], "-", err)
    return False


def fetch_slow(url, dest):
    time.sleep(0.5)  # Good Smile: gentle, 2 at a time
    return fetch(url, dest)


def local_name(fig, url, idx):
    ext = os.path.splitext(urlparse(url).path)[1].lower()
    if ext not in (".jpg", ".jpeg", ".png", ".webp", ".gif"):
        ext = ".jpg"
    h = hashlib.md5(url.encode()).hexdigest()[:8]  # same link -> same file name, so re-runs skip it
    return f"images/{slug(fig['n'])}-{h}{ext}"


def main():
    with open("figures.json", encoding="utf-8") as f:
        figs = json.load(f)
    shutil.copyfile("figures.json", "figures.json.bak")

    jobs = []  # (fig, position, url, dest)
    for fig in figs:
        urls = list(dict.fromkeys([u for u in ([fig.get("img")] + (fig.get("imgs") or [])) if u]))
        if not ALL:
            urls = urls[:1]
        fig["_map"] = {}
        for i, u in enumerate(urls):
            if u.startswith("http"):
                dest = local_name(fig, u, i)
                jobs.append((fig, u, dest))

    print(f"{len(jobs)} photos to fetch ...")
    gs = [i for i, j in enumerate(jobs) if "goodsmile.com" in j[1]]
    rest = [i for i in range(len(jobs)) if i not in set(gs)]
    results = [False] * len(jobs)
    with ThreadPoolExecutor(6) as ex:
        for i, r in zip(rest, ex.map(lambda i: fetch(jobs[i][1], jobs[i][2]), rest)):
            results[i] = r
    with ThreadPoolExecutor(2) as ex:  # Good Smile gets only 2 at a time
        for i, r in zip(gs, ex.map(lambda i: fetch_slow(jobs[i][1], jobs[i][2]), gs)):
            results[i] = r

    ok = 0
    for (fig, url, dest), good in zip(jobs, results):
        if good:
            fig["_map"][url] = dest
            ok += 1

    for fig in figs:
        m = fig.pop("_map", {})
        if fig.get("img") in m:
            fig["img"] = m[fig["img"]]
        if fig.get("imgs"):
            fig["imgs"] = [m.get(u, u) for u in fig["imgs"]]
            if fig.get("img") and fig["img"] not in fig["imgs"]:
                fig["imgs"].insert(0, fig["img"])

    with open("figures.json", "w", encoding="utf-8") as f:
        json.dump(figs, f, ensure_ascii=False, indent=1)
    print(f"Done: {ok}/{len(jobs)} downloaded. Failed ones keep their old remote link.")


main()
