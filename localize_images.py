"""Downloads each figure's photos into images/ and rewrites figures.json to use those local files,
so the site no longer depends on Good Smile / Shopify / Solaris servers.

Run from the folder that holds figures.json:
    python localize_images.py          # cover photo only (img)  -> small, fast
    python localize_images.py --all    # every photo in "imgs"   -> several thousand files, big repo

Safe to re-run: files already downloaded are skipped. A backup is saved as figures.json.bak.
(Also runs automatically in the "Update figures" GitHub workflow.)
NOTE: update_figures.py / update_images.py put remote links back into figures.json when they run,
so run this script again after them, then commit the images/ folder and figures.json.

v2: slower and politer (stores answer 503 / 429 when hit too fast), browser-like headers,
    waits longer between retries, honours Retry-After, and makes a second pass over failures.
"""
import hashlib, json, os, re, shutil, sys, threading, time, urllib.error, urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

ALL = "--all" in sys.argv
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
os.makedirs("images", exist_ok=True)

# minimum seconds between two requests to the same host (all threads together)
HOST_GAP = {"www.goodsmile.com": 0.8, "goodsmile.com": 0.8}
DEFAULT_GAP = 0.15
_lock = threading.Lock()
_next_slot = {}


def throttle(host):
    gap = HOST_GAP.get(host, DEFAULT_GAP)
    with _lock:
        now = time.time()
        slot = max(now, _next_slot.get(host, 0))
        _next_slot[host] = slot + gap
    if slot > now:
        time.sleep(slot - now)


def slug(t):
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")[:70]


def fetch(url, dest, attempts=5, quiet=False):
    """Returns (ok, error_text)."""
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        return True, ""
    p = urlparse(url)
    hdr = {
        "User-Agent": UA,
        "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": f"{p.scheme}://{p.netloc}/",
        "Sec-Fetch-Dest": "image",
        "Sec-Fetch-Mode": "no-cors",
        "Sec-Fetch-Site": "same-origin",
        "Connection": "close",
    }
    err = "unknown"
    for attempt in range(attempts):
        throttle(p.netloc)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=hdr), timeout=30) as r:
                data = r.read()
            if len(data) < 500:
                raise ValueError("too small")
            tmp = dest + ".part"
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, dest)
            return True, ""
        except urllib.error.HTTPError as e:
            err = f"HTTP {e.code}"
            if e.code in (404, 410):  # file really is gone, retrying will not help
                break
            wait = 5 * 2 ** attempt  # 5, 10, 20, 40 s
            ra = e.headers.get("Retry-After") if e.headers else None
            if ra and ra.isdigit():
                wait = max(wait, min(int(ra), 120))
            time.sleep(wait)
        except Exception as e:
            err = str(e)
            time.sleep(2 + 3 * attempt)
    if not quiet:
        print("FAIL", url[:100], "-", err, flush=True)
    return False, err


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

    jobs = []  # (fig, url, dest)
    for fig in figs:
        urls = list(dict.fromkeys([u for u in ([fig.get("img")] + (fig.get("imgs") or [])) if u]))
        if not ALL:
            urls = urls[:1]
        fig["_map"] = {}
        for i, u in enumerate(urls):
            if u.startswith("http"):
                jobs.append((fig, u, local_name(fig, u, i)))

    print(f"{len(jobs)} photos to fetch ...", flush=True)
    with ThreadPoolExecutor(4) as ex:
        results = list(ex.map(lambda j: fetch(j[1], j[2], attempts=3, quiet=True), jobs))

    # second pass: failures get a pause, then one patient retry, one at a time
    failed = [i for i, (good, _) in enumerate(results) if not good]
    if failed:
        print(f"{len(failed)} failed on the first pass, waiting 60 s and retrying slowly ...", flush=True)
        time.sleep(60)
        for i in failed:
            results[i] = fetch(jobs[i][1], jobs[i][2], attempts=4)

    ok = 0
    fail_by_host = Counter()
    for (fig, url, dest), (good, err) in zip(jobs, results):
        if good:
            fig["_map"][url] = dest
            ok += 1
        else:
            fail_by_host[(urlparse(url).netloc, err)] += 1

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
    if fail_by_host:
        print("Failures by site and reason:")
        for (host, err), n in fail_by_host.most_common():
            print(f"  {n:4d}  {host}  {err}")


main()
