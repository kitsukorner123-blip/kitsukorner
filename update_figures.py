"""Reads links.txt (one product page link per line) and updates figures.json with each
figure's name, line (POP UP PARADE, Nendoroid, figma, scale figure, S.H.Figuarts, Ichiban Kuji),
series, release date and main picture. Works best with Good Smile pages; other sites are read
from their standard page tags and may give less. Removes figures whose release month has passed."""
import datetime, html as H, json, re, time, urllib.request

HDR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36", "Accept-Language": "en-US,en;q=0.9", "Accept": "text/html,application/xhtml+xml"}
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

def get(u):
    return urllib.request.urlopen(urllib.request.Request(u, headers=HDR), timeout=30).read().decode("utf-8", "ignore")

def pid_of(u):
    m = re.search(r"/product/(\d+)", u or "")
    return m.group(1) if m else ""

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
    t = re.sub(r"\s*(?:｜|\s\|\s).*$", "", t).strip()
    t = re.sub(r"^\(?Rerelease\)?\s*", "", t)
    return re.sub(r"^POP UP PARADE\s+", "", t).strip()

def line_of(t, url):
    tl = t.lower()
    if "pop up parade" in tl: return "POP UP PARADE"
    if "nendoroid" in tl: return "Nendoroid"
    if re.search(r"\bfigma\b", tl): return "figma"
    if "figuarts" in tl: return "S.H.Figuarts"
    if "ichiban" in tl or "一番くじ" in t or "1kuji" in url: return "Ichiban Kuji"
    if re.search(r"\b1/\d{1,2}\b", t) or "scale figure" in tl: return "Scale figure"
    return "Other"


import hashlib, io, os, subprocess, sys
try:
    from PIL import Image
except ImportError:
    try:
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pillow"], check=True)
        from PIL import Image
    except Exception:
        Image = None
        print("Pillow not available: only identical files can be detected as duplicate photos")

def photo_sig(data):
    md5 = hashlib.md5(data).hexdigest()
    ah = None
    if Image:
        try:
            px = list(Image.open(io.BytesIO(data)).convert("L").resize((8, 8)).getdata())
            avg = sum(px) / 64.0
            ah = sum(1 << i for i, v in enumerate(px) if v >= avg)
        except Exception:
            pass
    return md5, ah

def _download(u):
    try:
        return urllib.request.urlopen(urllib.request.Request(u, headers=HDR), timeout=30).read()
    except Exception:
        return None

def unique_photos(urls):
    """Drop photos that look the same as an earlier one (same file, or the same picture under another name)."""
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(6) as ex:
        datas = list(ex.map(_download, urls))
    keep, sigs = [], []
    for u, data in zip(urls, datas):
        if data is None:
            keep.append(u)
            continue
        md5, ah = photo_sig(data)
        if any(md5 == m or (ah is not None and a is not None and bin(ah ^ a).count("1") <= 3) for m, a in sigs):
            print("   duplicate photo skipped:", u.rsplit("/", 1)[-1])
            continue
        sigs.append((md5, ah))
        keep.append(u)
    return keep

def gallery(page, img, url):
    """All photos of the product. The main picture (og:image) is usually a copy of the first
    gallery photo under another file name, so it is dropped when the page has its own gallery."""
    txt = page.replace("\\/", "/").replace("\\u002F", "/").replace("\\u002f", "/").replace("&amp;", "&")
    found = []
    pid = re.search(r"/product/image/(\d+)/", img or "")
    if pid:
        base = img.split("product/image/")[0]
        for fn in re.findall(r"product/image/%s/([\w.-]+\.(?:jpg|jpeg|png|webp))" % pid.group(1), txt):
            found.append(base + "product/image/%s/%s" % (pid.group(1), fn))
    elif img and "/" in img:  # other websites: pictures in the same folder as the main picture
        folder = re.escape(img.rsplit("/", 1)[0] + "/")
        found += re.findall(r"%s[\w.-]+\.(?:jpg|jpeg|png|webp)" % folder, txt)
    main = img.rsplit("/", 1)[-1].lower() if img else ""
    out, seen = [], set()
    for u in found:
        u = H.unescape(u)
        key = u.rsplit("/", 1)[-1].lower()
        if key != main and key not in seen and "ogp.png" not in key and "logo" not in key:
            seen.add(key)
            out.append(u)
    if out:
        return out[:10]
    return [img] if img else []

_debugged = []
def debug_page(page, name):
    if _debugged:
        return
    _debugged.append(1)
    print("   --- DEBUG for", name, "---")
    print("   page length:", len(page), "| <img tags:", page.count("<img"), "| 'product/image' count:", page.count("product/image"),
          "| next_f:", "next_f" in page, "| __NEXT_DATA__:", "__NEXT_DATA__" in page)
    for m in list(re.finditer(r"product/image", page))[:6]:
        print("   >>", page[max(0, m.start() - 60):m.start() + 140].replace("\n", " "))
    print("   --- END DEBUG ---")

def maker_of(line, url, page):
    if "goodsmile" in url: return "Good Smile Company"
    if line in ("S.H.Figuarts", "Ichiban Kuji"): return "Bandai Spirits"
    return meta(page, "og:site_name") or "Other"

def scale_of(line, name, title):
    if line == "POP UP PARADE":
        return "POP UP PARADE L" if "L Size" in name else "POP UP PARADE SP" if name.startswith("SP ") else "POP UP PARADE"
    r = re.search(r"\b1/\d{1,2}\b", title)
    return (r.group(0) + " scale") if r else line

def release(page):
    m = re.search(r"Shipping\s*(\d{2})/(\d{4})", page) or re.search(r"Release Date:?\s*(\d{2})/(\d{4})", page)
    if m and 1 <= int(m.group(1)) <= 12:
        return "%s %s" % (MON[int(m.group(1)) - 1], m.group(2))
    m = re.search(r"Release Date\s*(\d{4})/(\d{2})", page) or re.search(r"(20\d\d)年\s*(\d{1,2})月", page)
    if m and 1 <= int(m.group(2)) <= 12:
        return "%s %s" % (MON[int(m.group(2)) - 1], m.group(1))
    return ""

def ym(r):
    m = re.search(r"([A-Z][a-z]{2}) (\d{4})", r or "")
    return (int(m.group(2)), MON.index(m.group(1))) if m and m.group(1) in MON else None

def toy_dates():
    """Release dates for POP UP PARADE from the toy-people.com news page (used when the product page has none)."""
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
for x in figures:
    x.setdefault("l", "POP UP PARADE")
with open("links.txt", encoding="utf-8") as f:
    urls = [l.strip() for l in f if l.strip().startswith("http")]
print("links in links.txt:", len(urls))
toy = toy_dates()
dated = set()
skipped_old = 0
skipped_done = 0
FULL = os.environ.get("FULL") == "1"  # set FULL=1 to re-scan every figure

for url in dict.fromkeys(urls):
    if pid_of(url) and int(pid_of(url)) < 1000000 and not any(pid_of(x.get("url")) == pid_of(url) for x in figures):
        skipped_old += 1  # old released product: don't even open the page
        continue
    known = next((x for x in figures if x.get("url") == url or (pid_of(url) and pid_of(x.get("url")) == pid_of(url))), None)
    if known and known.get("pc") and known.get("r") not in ("", "TBA", None) and not FULL:
        skipped_done += 1  # already scanned with a date and clean photos: nothing to check
        continue
    try:
        page = get(url)
        time.sleep(1)
        title = title_of(page)
        name = clean_name(title)
        if not name:
            print("NO-NAME ", url)
            continue
        line = line_of(title, url)
        img = meta(page, "og:image")
        img = "" if "ogp.png" in img else img
        imgs = unique_photos(gallery(page, img, url))
        if len(imgs) < 2:
            print("   only %d photo found for %s" % (len(imgs), name))
            debug_page(page, name)
        s = re.search(r"search_title=\d+[\"'][^>]*>([^<]+)<", page)
        series = H.unescape(s.group(1)).strip() if s else ""
        date = release(page) or (toy_date_for(name, toy) if line == "POP UP PARADE" else "")
        if not date:
            txt = re.sub(r"<[^>]+>", " ", page)
            print("   no date for", name, "- hints:", [m.strip() for m in re.findall(r".{0,30}\b20(?:26|27|28)\b.{0,30}", txt)[:3]])
        fig = next((x for x in figures if x.get("url") == url or (pid_of(url) and pid_of(x.get("url")) == pid_of(url)) or slug(x["n"]) == slug(name)), None)
        if fig:
            fig["url"] = url
            fig["pc"] = 1
            fig["l"] = line
            if img: fig["img"] = img
            if imgs and (len(imgs) > 1 or not fig.get("imgs")): fig["imgs"] = imgs
            if date:
                fig["r"] = date
                dated.add(slug(fig["n"]))
            if series and fig.get("s") in ("", "POP UP PARADE"): fig["s"] = series
            print("UPDATED ", "[%s]" % line, name, "|", date or "date not found", "|", "%d photos" % len(imgs) if imgs else "NO IMG")
        else:
            if pid_of(url) and int(pid_of(url)) < 1000000:
                print("SKIPPED  old product (already released):", name)
                continue
            figures.append({"n": name, "l": line, "s": series or line, "m": maker_of(line, url, page),
                            "sc": scale_of(line, name, title), "r": date or "TBA", "img": img, "imgs": imgs, "url": url, "pc": 1})
            print("ADDED   ", "[%s]" % line, name, "|", date or "date not found", "|", "%d photos" % len(imgs) if imgs else "NO IMG")
    except Exception as e:
        print("FAIL    ", url, e)

for x in figures:
    if x.get("l") == "POP UP PARADE" and slug(x["n"]) not in dated:
        d = toy_date_for(x["n"], toy)
        if d and d != x.get("r"):
            print("DATE    ", x["n"], ":", x.get("r"), "->", d)
            x["r"] = d

print("old products skipped without opening:", skipped_old)
print("already scanned, skipped:", skipped_done)

# remove duplicates: same Good Smile product number -> keep one, prefer the one with a real date
byid, unique = {}, []
for x in figures:
    k = pid_of(x.get("url"))
    if not k:
        unique.append(x)
    elif k not in byid:
        byid[k] = x
        unique.append(x)
    else:
        keep = byid[k]
        if keep.get("r") in ("", "TBA", None) and x.get("r") not in ("", "TBA", None):
            keep["r"] = x["r"]
        if len(x.get("imgs") or []) > len(keep.get("imgs") or []):
            keep["imgs"] = x["imgs"]
        print("DUPLICATE removed:", x["n"])
figures = unique

today = datetime.date.today()
this_month = (today.year, today.month - 1)
kept = []
for x in figures:
    d = ym(x.get("r"))
    if pid_of(x.get("url")) and int(pid_of(x.get("url"))) < 1000000:
        print("REMOVED ", x["n"], "(old product)")
    elif d and d < this_month:
        print("REMOVED ", x["n"], "(release month passed)")
    else:
        kept.append(x)
with open("figures.json", "w", encoding="utf-8") as f:
    json.dump(kept, f, ensure_ascii=False, indent=1)
print("figures in list now:", len(kept))
