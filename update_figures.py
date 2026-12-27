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

def link_key(u):
    """One key per product, however the link was copied: Good Smile -> product number (any language,
    with or without the name at the end), Solaris -> product name in the link (tracking bits ignored)."""
    u = (u or "").strip()
    m = re.search(r"goodsmile\.com/.*?/product/(\d+)", u)
    if m: return "gs" + m.group(1)
    m = re.search(r"bigbadtoystore\.com/product/[^?#]*?-(\d+)(?:[/?#]|$)", u)
    if m: return "bb" + m.group(1)
    m = re.search(r"solarisjapan\.com/(?:[a-z]{2}/)?products/([^/?#]+)", u)
    if m: return "sj" + m.group(1).lower()
    return re.sub(r"^https?://(www\.)?", "", u.split("#")[0].split("?")[0]).rstrip("/").lower()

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

RERELEASE = r"(?:\(?\b(?:19|20)\d\d\s+)?\(?\bre[- ]?(?:release|issue|run)d?\b\)?"

def strip_rerelease(t):
    """Remove "2027 Re-release", "(Rerelease)", "Reissue" ... from the start or end of a name."""
    t = re.sub(r"(?i)^\s*\[?" + RERELEASE + r"\]?\s*[-:]?\s*", "", t)
    t = re.sub(r"(?i)\s*[-:|]?\s*\[?" + RERELEASE + r"\]?\s*$", "", t)
    return t.strip(" -")

def is_rerelease(t):
    return bool(re.search(r"(?i)\bre[- ]?(?:release|issue|run)d?\b", t or ""))

def clean_name(t):
    t = re.sub(r"\s*(?:｜|\s\|\s).*$", "", t).strip()
    t = strip_rerelease(t)
    return re.sub(r"^POP UP PARADE\s+", "", t).strip()

NOT_FIGURE = r"\b(plush|plushie|acrylic|keychain|key chain|can badge|badge|sticker|mug|poster(?! colou?r)|tapestry|towel|cushion|pouch|rubber strap|charm|plastic model|model kit|moderoid|figure-rise|gashapon|blind box|clear file|tote|t-shirt|playmat|artbook|art book|dakimakura|trading card|booster|nendoroid more|parts)\b"

# adult content: only explicit markers in the name, link or short description (not series or character names)
ADULT = r"(?<![a-z0-9])(futanari|futa|nsfw|r-?18|r-?18g|hentai|uncensored|censored|censor|censorship|white censor(?:ed)?|nude|erotic|lewd|oppai|adults? only|adult ver(?:sion)?\.?|18\s?\+|18\+ only)(?![a-z0-9])"

def is_adult(*texts):
    t = " ".join(x or "" for x in texts).lower().replace("_", " ").replace("-", " ")
    t = re.sub(r"r 18", "r18", t)
    return bool(re.search(ADULT, t))

# blocked.txt: figures you never want (part of the name or link, one per line, # for notes)
BLOCKED, BLOCKED_MAKERS = [], []
try:
    with open("blocked.txt", encoding="utf-8") as _f:
        for _l in _f:
            _l = _l.strip()
            if not _l or _l.startswith("#"):
                continue
            if _l.lower().startswith("maker:"):  # "maker: Insight" blocks every figure from that brand
                BLOCKED_MAKERS.append(slug(_l[6:]))
            else:
                BLOCKED.append(slug(_l))
except FileNotFoundError:
    pass

def maker_blocked(m):
    t = slug(m or "")
    return bool(t) and any(("-" + b + "-") in ("-" + t + "-") for b in BLOCKED_MAKERS)  # brand anywhere in the maker text

def url_brand_blocked(url):
    # Solaris links end with the brand (e.g. ...-1-6-insight), so a blocked brand in the link counts too
    t = slug((url or "").rstrip("/").split("/")[-1])
    return bool(t) and any(("-" + b + "-") in ("-" + t + "-") for b in BLOCKED_MAKERS)

def is_blocked(*texts):
    t = slug(" ".join(x or "" for x in texts))
    return any(b and b in t for b in BLOCKED)

# arcade / crane-game prize figures: known prize lines and words in the name, or a prize maker
PRIZE_WORDS = r"(?<![a-z0-9])(prize figures?|prize(?! on the table)|arcade|bicute|luminasta|coreful|noodle stopper|desktop cute|artist masterpiece|amp\+|espresto|grandista|vibration stars|glitter\s*(?:&|and)\s*glamou?rs|relax time|trio-try-it|precious figure|exceed creative|spm figure|super premium figure|premium figure|q posket|dxf|kyun-chara|bellissima|maximatic|king of artist|match makers|blood of saiyans|solid edge works|aqua float girls|wonderland figure|ichibansho)(?![a-z0-9])"
PRIZE_MAKERS = ("taito", "banpresto", "furyu", "sega", "bandai spirits ichibansho")
def is_prize_maker(m):
    m = (m or "").lower()
    return any(p in m for p in PRIZE_MAKERS)

def line_of(t, url):
    tl = t.lower()
    if "pop up parade" in tl: return "POP UP PARADE"
    if "nendoroid" in tl: return "Nendoroid"
    if re.search(r"\bfigma\b", tl): return "figma"
    if "figuarts" in tl: return "S.H.Figuarts"
    if "ichiban" in tl or "一番くじ" in t or "1kuji" in url: return "Ichiban Kuji"
    if re.search(PRIZE_WORDS, tl.replace("_", " ")) and "ichibansho" not in tl: return "Prize figure"
    if re.search(r"(?<![\d/.])1/\d{1,2}(?![\d/])", t) or "scale figure" in tl: return "Scale figure"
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
        if len(urls) > 1 and is_banner(data):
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

def spec_scale(page):
    """Scale from the Specifications text, for Good Smile names that don't include it."""
    m = re.search(r"(?i)\bpainted\b[^<]{0,80}?(?<![\d/.])(1/\d{1,2})\s*scale", page)
    return m.group(1) if m else ""

def is_solaris(url):
    return "solarisjapan.com/products/" in (url or "")

def solaris_info(page):
    """Franchise / brand / release month from the details box of a Solaris Japan product page."""
    t = H.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", page)))
    b = re.search(r"\bFranchise .+? Brand (?!New\b)(.+?) (?:Release Date|Type|Dimensions|Material)\b", t) or \
        re.search(r"\bBrand (?!New\b)(.+?) (?:Release Date|Type|Dimensions|Material)\b", t)
    d = re.search(r"\bRelease Date (?:\d{1,2}\. )?([A-Z][a-z]{2})\.? (\d{4})", t)
    maker = b.group(1).strip() if b and len(b.group(1)) <= 80 else ""
    date = "%s %s" % (d.group(1), d.group(2)) if d and d.group(1) in MON else ""
    return {"maker": maker, "date": date, "soldout": "Brand New - Sold Out" in t}

def _norm_photo(u):
    """Full-size link of a Shopify photo: https, no ?v=..., no _900x / _1024x1024 size ending."""
    u = (u or "").replace("\\/", "/").replace("\\u0026", "&").strip().strip("\"'")
    if u.startswith("//"): u = "https:" + u
    if u.startswith("/"): u = "https://solarisjapan.com" + u
    u = u.split("?")[0]
    return re.sub(r"_(?:\d{2,4}x\d{0,4}|\d{2,4}x|pico|icon|thumb|small|compact|medium|large|grande|master)(?=\.(?:jpg|jpeg|png|webp)$)", "", u, flags=re.I)

def _photo_ok(u):
    return bool(re.search(r"\.(?:jpg|jpeg|png|webp)$", u, re.I)) and not re.search(r"logo|icon|badge|payment|banner|favicon|sprite|placeholder", u, re.I)

def solaris_vendor(url):
    """Brand from the shop's own product data (the "vendor" field), used when the details box has none."""
    try:
        base = (url or "").split("?")[0].split("#")[0].rstrip("/")
        v = str(json.loads(get(base + ".js")).get("vendor") or "").strip()
        return "" if re.search(r"(?i)solaris", v) else v
    except Exception:
        return ""

def solaris_photos(page, img, url=""):
    """All photos of one Solaris product, first photo first. Tries (1) the shop's own product data
    (<product link>.js), (2) the product data inside the page, (3) photo links in the page code that
    share the main photo's name pattern. Keeps whichever finds the most."""
    cands = []
    # 1. Shopify product data: lists every photo of the product
    try:
        base = (url or "").split("?")[0].split("#")[0].rstrip("/")
        if base and "/products/" in base:
            data = json.loads(get(base + ".js"))
            imgs = data.get("images") or []
            cands.append([_norm_photo(i if isinstance(i, str) else (i or {}).get("src", "")) for i in imgs])
            cands.append([_norm_photo((m or {}).get("src", "")) for m in (data.get("media") or []) if (m or {}).get("media_type", "image") == "image"])
    except Exception as e:
        print("   solaris product data not available:", e)
    txt = page.replace("\\/", "/").replace("\\u0026", "&")
    # 2. photo lists inside the page (JSON-LD "image", "images": [...], "featured_image" ...)
    for blk in re.findall(r"\"(?:images|image|media)\"\s*:\s*\[(.*?)\]", txt, re.S):
        cands.append([_norm_photo(u) for u in re.findall(r"(?:https?:)?//[^\"'\s,\\]+?\.(?:jpg|jpeg|png|webp)(?:\?[^\"'\s,\\]*)?|\"src\"\s*:\s*\"([^\"]+)\"", blk) if u] or
                     [_norm_photo(u) for u in re.findall(r"(?:https?:)?//[^\"'\s,\\]+?\.(?:jpg|jpeg|png|webp)", blk)])
    # 3. same-name numbered photos, or same-batch random names
    fn = _norm_photo(img).rsplit("/", 1)[-1]
    found = {}
    m = re.match(r"([\w%-]+?)_\d+\.(?:jpg|jpeg|png|webp)$", fn)
    u = re.match(r"([0-9a-f]{8})-([0-9a-f]{4}-[0-9a-f]{4})-[0-9a-f]{4}-[0-9a-f]{12}\.(?:jpg|jpeg|png|webp)$", fn)
    if m:
        for folder, f, n in re.findall(r"cdn/shop/(products|files)/(%s_(\d+)\.(?:jpg|jpeg|png|webp))" % re.escape(m.group(1)), txt):
            found.setdefault(int(n), "https://solarisjapan.com/cdn/shop/%s/%s" % (folder, f))
    elif u:
        base_n = int(u.group(1), 16)
        for folder, f, t in re.findall(r"cdn/shop/(products|files)/(([0-9a-f]{8})-%s-[0-9a-f]{4}-[0-9a-f]{12}\.(?:jpg|jpeg|png|webp))" % re.escape(u.group(2)), txt):
            if abs(int(t, 16) - base_n) <= 0x100000:
                found.setdefault(int(t, 16), "https://solarisjapan.com/cdn/shop/%s/%s" % (folder, f))
    cands.append([found[k] for k in sorted(found)])
    best = []
    for c in cands:
        c = [x for x in dict.fromkeys(c) if x and _photo_ok(x)]
        if len(c) > len(best): best = c
    first = _norm_photo(img)
    if first and _photo_ok(first) and first in best:  # main photo first
        best = [first] + [x for x in best if x != first]
    return best[:10] or ([img] if img else [])

def is_bbts(url):
    return "bigbadtoystore.com/product/" in (url or "")

def bbts_info(page):
    """Name, maker, franchise, release month, stock and photos from a BigBadToyStore product page
    (reads the page's own product data, with the visible 'Estimated to arrive' text for the date)."""
    out = {"name": "", "maker": "", "series": "", "date": "", "soldout": False, "status": "preorder", "imgs": []}
    pid = ""
    for blk in re.findall(r"<script[^>]*application/ld\+json[^>]*>(.*?)</script>", page, re.S):
        try:
            d = json.loads(blk)
        except Exception:
            continue
        for p in (d if isinstance(d, list) else [d]):
            if isinstance(p, dict) and p.get("@type") == "Product":
                out["name"] = H.unescape(p.get("name") or "").strip()
                pid = str(p.get("productID") or "")
                mf, br = p.get("manufacturer"), p.get("brand")
                out["maker"] = (mf.get("name") if isinstance(mf, dict) else mf) or ""
                out["series"] = (br.get("name") if isinstance(br, dict) else br) or ""
                offers = p.get("offers") or []
                offers = offers if isinstance(offers, list) else [offers]
                av = [str(o.get("availability", "")).rsplit("/", 1)[-1] for o in offers if isinstance(o, dict)]
                if av and all(a in ("OutOfStock", "SoldOut", "Discontinued") for a in av):
                    out["soldout"] = True
                elif "PreOrder" in av or "BackOrder" in av:
                    out["status"] = "preorder"
                elif "InStock" in av:
                    out["status"] = "instock"
    t = H.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"<script.*?</script>|<style.*?</style>", " ", page, flags=re.S))))
    d = re.search(r"Estimated to arrive ([A-Z][a-z]+)\.? (\d{4})", t)
    if d and d.group(1)[:3] in MON:
        out["date"] = "%s %s" % (d.group(1)[:3], d.group(2))
    # photos: the 'original' file of every picture of this product, in page order
    seen = []
    for m in re.finditer(r"https://images\.bigbadtoystore\.com/images/product/%s/([0-9a-f-]{36})/original\.(\w+)" % (re.escape(pid) if pid else r"\d+"), page):
        if m.group(1) not in [x[0] for x in seen]:
            seen.append((m.group(1), m.group(0)))
    out["imgs"] = [u for _, u in seen][:10]
    return out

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

# ---- cover photo: put a photo that shows the figure's face first ----
FACE_XML = "lbpcascade_animeface.xml"
FACE_XML_URL = "https://raw.githubusercontent.com/nagadomi/lbpcascade_animeface/master/lbpcascade_animeface.xml"

def face_detector():
    try:
        try:
            import cv2
        except ImportError:
            subprocess.run([sys.executable, "-m", "pip", "install", "-q", "opencv-python-headless<5", "numpy"], check=True)
            import cv2
        if not os.path.exists(FACE_XML):
            data = _download(FACE_XML_URL)
            if not data:
                raise OSError("could not download " + FACE_XML)
            with open(FACE_XML, "wb") as f:
                f.write(data)
        det = cv2.CascadeClassifier(FACE_XML)
        if det.empty():
            raise OSError("bad " + FACE_XML)
        return det
    except Exception as e:
        print("face check not available, covers left as they are:", e)
        return None

def face_size(data, det):
    """Share of the photo covered by the biggest face, 0 if no face is found."""
    import cv2, numpy as np
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE)
    if img is None:
        return 0
    faces = det.detectMultiScale(cv2.equalizeHist(img), scaleFactor=1.05, minNeighbors=4, minSize=(24, 24))
    return max((w * h for _, _, w, h in faces), default=0) / (img.shape[0] * img.shape[1])

def deadline_of(page):
    """Good Smile's pre-order closing time, e.g. 2026-12-16T23:59:59+09:00 (the latest if there are several)."""
    found = re.findall(r'"reservation_deadline"\s*:\s*"(20[^"]+)"', page.replace("\\/", "/"))
    return max(found) if found else ""

def is_closed(dl):
    try:
        return datetime.datetime.fromisoformat(dl) < datetime.datetime.now(datetime.timezone.utc)
    except (ValueError, TypeError):
        return False

deadlines = {}

def is_banner(data):
    """Very wide promo pictures (logo, name, "Feature Site") are not photos of the figure."""
    try:
        from PIL import Image
        w, h = Image.open(io.BytesIO(data)).size
        return w >= 2.5 * h
    except Exception:
        return False

def drop_banner_covers(figs):
    """Saved covers that are banners: take them out, so a real photo is chosen."""
    for x in figs:
        img = x.get("img") or ""
        if img.startswith("http") or not os.path.exists(img):
            continue
        with open(img, "rb") as f:
            if not is_banner(f.read()):
                continue
        rest = [u for u in (x.get("imgs") or []) if u != img]
        if rest:
            x["img"], x["imgs"] = rest[0], rest
            x.pop("fc", None)
            print("BANNER  ", x["n"])

def face_first(fig, det):
    """The closest shot that still shows the figure (biggest face, but not an extreme close-up) becomes the cover."""
    if "outfit set" in fig["n"].lower():  # clothes only: keep the shop's own first photo
        fig["fc"] = 1
        return
    pics = list(dict.fromkeys([u for u in (fig.get("imgs") or [fig.get("img")]) if u]))
    best, best_size, closeup, failed = "", 0, "", False
    for u in pics:
        data = _download(u)
        if data is None:
            failed = True
            continue
        if is_banner(data) and len(fig.get("imgs") or []) > 1:
            fig["imgs"] = [p for p in fig["imgs"] if p != u]
            if fig.get("img") == u:
                fig["img"] = fig["imgs"][0]
            continue
        size = face_size(data, det)
        if best_size < size <= 0.2:
            best, best_size = u, size
        elif size > 0.2 and not closeup:
            closeup = u
    best = best or closeup
    if best:
        fig["img"] = best
        fig["imgs"] = [best] + [u for u in (fig.get("imgs") or pics) if u != best]
        print("COVER   ", fig["n"])
    elif failed:
        return  # try again next run
    else:
        print("NO FACE ", fig["n"], "(cover unchanged)")
    fig["fc"] = 1

with open("figures.json", encoding="utf-8") as f:
    figures = json.load(f)
for x in figures:
    x.setdefault("l", "POP UP PARADE")
    x["st"] = "preorder"  # every figure is a pre-order; "In stock" is no longer used
with open("links.txt", encoding="utf-8") as f:
    urls = [l.strip() for l in f if l.strip().startswith("http")]
print("links in links.txt:", len(urls))
toy = toy_dates()
dated = set()
skipped_old = 0
skipped_done = 0
FULL = os.environ.get("FULL") == "1"  # set FULL=1 to re-scan every figure

soldout_urls = set()
nonfig_urls = set()
# same product copied twice (different language, tracking text, trailing slash ...) -> keep the first one only
seen_keys, uniq_urls = set(), []
for u in urls:
    k = link_key(u)
    if k in seen_keys:
        print("DUPLICATE LINK skipped:", u)
        continue
    seen_keys.add(k)
    uniq_urls.append(u)
print("duplicate links skipped:", len(urls) - len(uniq_urls))
def is_amiami(u):
    return bool(re.search(r"https?://(?:[\w-]+\.)*amiami\.", u or "", re.I))  # the AmiAmi shop itself, not a Solaris link that mentions it

CANON = {n.lower(): n for n in ["APEX Innovation", "Phat! Company", "AniGame", "Wings Inc.", "Alter", "Good Smile Arts Shanghai / Good Smile Company",
         "Luminous Box", "FuRyu (F:NEX)", "FREEing / Union Creative", "Max Factory", "Alphamax", "Kotobukiya", "Union Creative", "Solarain",
         "Myethos", "Alice Glint", "Daiki Kougyou", "Brilliant Journey!", "Wing", "Mimeyoi"]}
CANON["apex"] = "APEX Innovation"
CANON["apex toys"] = "APEX Innovation"
CANON["phat company"] = "Phat! Company"
CANON["good smile arts shanghai"] = "Good Smile Company"
CANON["good smile arts shanghai, good smile company"] = "Good Smile Company"
CANON["good smile company, good smile arts shanghai"] = "Good Smile Company"
CANON["good smile arts shanghai / good smile company"] = "Good Smile Company"
CANON["good smile company / good smile arts shanghai"] = "Good Smile Company"
CANON["magi arts"] = "MAGI ARTS"
CANON["design coco"] = "Design Coco"
CANON["bell fine"] = "Bell Fine"

def clean_maker(m):
    """Drop the shop label ("AmiAmi as Manufacturer", "AmiAmi /") and give each maker one spelling."""
    m = re.sub(r"\s+", " ", m or "").strip()
    # "Orange Rouge as ManufacturerGood Smile Company" -> the brand before "as Manufacturer" (Orange Rouge);
    # for the AmiAmi shop label the maker after it is kept instead
    _m = re.match(r"(?i)^(.+?)\s*\bas\s*manufacturer\s*(.*)$", m)
    if _m:
        m = (_m.group(2) if re.match(r"(?i)^amiami\b", _m.group(1)) and _m.group(2) else _m.group(1)).strip()
    m = re.sub(r"(?i)^amiami\s*(?:as\s+manufacturer|/|-|:)?\s*", "", m).strip() if re.match(r"(?i)^amiami\b", m) else m
    return CANON.get(m.lower(), m)

for url in uniq_urls:
    if is_amiami(url):
        print("SKIPPED  AmiAmi link:", url)
        continue
    if is_solaris(url) or is_bbts(url):
        url = url.split("?")[0]  # drop tracking bits such as ?oid=...&qid=... or ?variation=...
    if pid_of(url) and int(pid_of(url)) < 1000000 and not any(pid_of(x.get("url")) == pid_of(url) for x in figures):
        skipped_old += 1  # old released product: don't even open the page
        continue
    known = next((x for x in figures if link_key(x.get("url")) == link_key(url)), None)
    if known and known.get("pc") and known.get("r") not in ("", "TBA", None) and ("dl" in known or "goodsmile.com" not in url) and not FULL:
        skipped_done += 1  # already scanned with a date and clean photos: nothing to check
        continue
    try:
        page = get(url)
        time.sleep(1)
        if "goodsmile.com" in url:
            deadlines[link_key(url)] = deadline_of(page)
        title = title_of(page)
        name = clean_name(title)
        if not name:
            print("NO-NAME ", url)
            continue
        if re.search(NOT_FIGURE, (title + " " + name).lower()):
            print("SKIPPED  not a figure:", name)
            nonfig_urls.add(url)
            continue
        if url_brand_blocked(url):
            print("SKIPPED  blocked brand (in link):", name)
            nonfig_urls.add(url)
            continue
        if is_blocked(title, name, url):
            print("SKIPPED  blocked.txt:", name)
            nonfig_urls.add(url)
            continue
        if is_adult(title, name, url, meta(page, "og:description")):
            print("SKIPPED  adult content:", name)
            nonfig_urls.add(url)
            continue
        line = line_of(title, url)
        sc_text = title
        if line == "Other" and "goodsmile.com" in url and spec_scale(page):
            line, sc_text = "Scale figure", title + " " + spec_scale(page)
        if line == "Other":  # the name shows no section: a prize maker (Taito, SEGA, FuRyu, Banpresto) means a prize figure
            _mk = bbts_info(page)["maker"] if is_bbts(url) else solaris_info(page)["maker"] if is_solaris(url) else ""
            if is_prize_maker(_mk) or is_prize_maker(meta(page, "og:description")):
                line = "Prize figure"
        if line == "Other":  # no "Other" section: only figures that fit a section stay
            print("SKIPPED  no section (Other):", name)
            nonfig_urls.add(url)
            continue
        img = meta(page, "og:image")
        img = "" if "ogp.png" in img else img
        sol = is_solaris(url)
        bb = is_bbts(url)
        if bb:
            info = bbts_info(page)
            if maker_blocked(info["maker"]):
                print("SKIPPED  blocked brand (%s):" % info["maker"], name)
                nonfig_urls.add(url)
                continue
            if info["soldout"]:
                print("SKIPPED  sold out (BBTS):", name)
                soldout_urls.add(url)
                continue
            imgs = unique_photos(info["imgs"]) or ([img] if img else [])
            img = imgs[0] if imgs else img
        elif sol:
            info = solaris_info(page)
            if maker_blocked(info["maker"]):
                print("SKIPPED  blocked brand (%s):" % info["maker"], name)
                nonfig_urls.add(url)
                continue
            name = re.sub(r"\s*\([^()]*\)\s*$", "", name)  # drop the "(Brand)" at the end
            if info["soldout"]:
                print("SKIPPED  sold out (brand new):", name)
                soldout_urls.add(url)
                continue
            imgs = unique_photos(solaris_photos(page, img, url))
            img = imgs[0] if imgs else img
        else:
            imgs = unique_photos(gallery(page, img, url))
        if len(imgs) < 2:
            print("   only %d photo found for %s" % (len(imgs), name))
            debug_page(page, name)
        s = re.search(r"search_title=\d+[\"'][^>]*>([^<]+)<", page)
        series = H.unescape(s.group(1)).strip() if s else ""
        if bb:
            date = info["date"]
            series = info["series"] or series
            maker = clean_maker(info["maker"])
            if maker_blocked(maker):
                print("SKIPPED  blocked brand (%s):" % maker, name)
                nonfig_urls.add(url)
                continue
            status = "preorder"  # never "instock"
        elif sol:
            date = info["date"]
            series = title.split(" - ")[0].strip()
            maker = clean_maker(info["maker"]) or clean_maker(solaris_vendor(url))  # no brand found -> left empty, never "Solaris Japan"
            if maker_blocked(maker):
                print("SKIPPED  blocked brand (%s):" % maker, name)
                nonfig_urls.add(url)
                continue
            now = datetime.date.today()
            d0 = ym(date)
            status = "preorder"  # never "instock"
        else:
            date = release(page) or (toy_date_for(name, toy) if line == "POP UP PARADE" else "")
            maker = maker_of(line, url, page)
            status = "preorder"
        if not date:
            txt = re.sub(r"<[^>]+>", " ", page)
            print("   no date for", name, "- hints:", [m.strip() for m in re.findall(r".{0,30}\b20(?:26|27|28)\b.{0,30}", txt)[:3]])
        fig = next((x for x in figures if link_key(x.get("url")) == link_key(url) or slug(x["n"]) == slug(name)), None)
        if fig and sol and "goodsmile.com" in (fig.get("url") or ""):
            print("SKIPPED  already listed from Good Smile:", name)
            continue
        if fig:
            fig["url"] = url
            fig["pc"] = 1
            fig.pop("fc", None)  # photos may change, check the cover again
            fig["l"] = line
            if line == "Scale figure":  # keep the scale, or the clean-up below drops names without "1/7"
                fig["sc"] = scale_of(line, name, sc_text)
            if img: fig["img"] = img
            if is_rerelease(title): fig["rr"] = 1
            else: fig.pop("rr", None)
            if imgs and (len(imgs) > 1 or not fig.get("imgs")): fig["imgs"] = imgs
            if date:
                fig["r"] = date
                dated.add(slug(fig["n"]))
            if series and fig.get("s") in ("", "POP UP PARADE"): fig["s"] = series
            if bb:
                fig["st"] = status
                if maker: fig["m"] = clean_maker(maker)
            if sol:
                fig["st"] = status
                if maker or fig.get("m", "").lower() == "solaris japan": fig["m"] = clean_maker(maker)
            print("UPDATED ", "[%s]" % line, name, "|", date or "date not found", "|", "%d photos" % len(imgs) if imgs else "NO IMG")
        else:
            if pid_of(url) and int(pid_of(url)) < 1000000:
                print("SKIPPED  old product (already released):", name)
                continue
            figures.append({"n": name, "l": line, "s": series or line, "m": maker,
                            "sc": scale_of(line, name, sc_text), "r": date or "TBA", "img": img, "imgs": imgs, "url": url, "pc": 1,
                            "st": status, "ad": datetime.date.today().isoformat(), **({"rr": 1} if is_rerelease(title) else {})})
            print("ADDED   ", "[%s]" % line, name, "|", date or "date not found", "|", "%d photos" % len(imgs) if imgs else "NO IMG")
    except Exception as e:
        print("FAIL    ", url, e)
        if is_bbts(url) and ("403" in str(e) or "429" in str(e)):
            print("         BBTS blocked the workflow (automatic visitors are refused).")

for x in figures:
    if x.get("l") == "POP UP PARADE" and slug(x["n"]) not in dated:
        d = toy_date_for(x["n"], toy)
        if d and d != x.get("r"):
            print("DATE    ", x["n"], ":", x.get("r"), "->", d)
            x["r"] = d

# fix figures that were put in the Scale figure section by the older, looser rule
for x in figures:
    if x.get("l") == "Scale figure" and not re.search(NOT_FIGURE, x["n"].lower()):
        sc = x.get("sc") or ""
        text = x["n"] + (" " + sc if re.search(r"1/\d", sc) else "")
        new_line = line_of(text, x.get("url") or "")
        if new_line != "Scale figure":
            print("RECLASSIFIED", x["n"], ": Scale figure ->", new_line)
            x["l"] = new_line
            x["sc"] = new_line

print("old products skipped without opening:", skipped_old)
print("already scanned, skipped:", skipped_done)

# remove duplicates: same Good Smile product number -> keep one, prefer the one with a real date
byid, unique = {}, []
for x in figures:
    k = link_key(x.get("url"))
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

for x in figures:
    x["m"] = clean_maker(x.get("m"))
    if x["m"].lower() == "solaris japan":  # the shop is not a manufacturer
        x["m"] = ""
    _n = strip_rerelease(x["n"])
    if _n and _n != x["n"]:
        print("RENAMED ", x["n"], "->", _n)
        x["n"] = _n
        x["rr"] = 1
today = datetime.date.today()
this_month = (today.year, today.month - 1)
kept = []
for x in figures:
    d = ym(x.get("r"))
    if pid_of(x.get("url")) and int(pid_of(x.get("url"))) < 1000000:
        print("REMOVED ", x["n"], "(old product)")
    elif x.get("l") == "Other":
        print("REMOVED ", x["n"], "(no section: Other)")
    elif is_amiami(x.get("url")):
        print("REMOVED ", x["n"], "(AmiAmi shop link)")
    elif maker_blocked(x.get("m")):
        print("REMOVED ", x["n"], "(blocked brand: %s)" % x.get("m"))
    elif url_brand_blocked(x.get("url")):
        print("REMOVED ", x["n"], "(blocked brand in link)")
    elif is_blocked(x["n"], x.get("url")):
        print("REMOVED ", x["n"], "(blocked.txt)")
    elif is_adult(x["n"], x.get("url"), x.get("s")):
        print("REMOVED ", x["n"], "(adult content)")
    elif re.search(NOT_FIGURE, x["n"].lower()) or x.get("url") in nonfig_urls:
        print("REMOVED ", x["n"], "(not a figure)")
    elif x.get("url") in soldout_urls:
        print("REMOVED ", x["n"], "(sold out)")
    elif d and d < this_month and not is_solaris(x.get("url")) and not is_bbts(x.get("url")):
        print("REMOVED ", x["n"], "(release month passed)")
    else:
        kept.append(x)
# the same figure from both Good Smile and Solaris: remove the Solaris copy only when it is clearly the same item
GS_MAKERS = ("good smile", "max factory", "phat", "orange rouge", "freeing")
EDITIONS = {"dx", "deluxe", "bonus", "limited", "exclusive", "special", "another"}

def _words(t):
    t = re.sub(r"(?<![\d/.])1/\d{1,2}(?![\d/])", " ", (t or "").lower())
    skip = ("scale", "figure", "pop", "up", "parade", "nendoroid", "figma", "the", "of", "ver", "version")
    return {w for w in re.findall(r"[^\W_]+", t) if w not in skip}

def _scale(x):
    m = re.search(r"(?<![\d/.])1/\d{1,2}(?![\d/])", "%s %s" % (x["n"], x.get("sc") or ""))
    return m.group(0) if m else ""

def compare(gs, sj):
    """"same", "maybe" (only warn) or "" for a Good Smile figure and a Solaris figure."""
    series = _words(sj.get("s"))
    a, b = _words(gs["n"]), _words(sj["n"])
    if b - series:  # Solaris names start with the series, Good Smile names don't
        a, b = a - series or a, b - series
    if not a or not a <= b:
        return ""
    extra = (_words(sj.get("url", "").split("/")[-1].replace("-", " ")) & EDITIONS) - _words(gs["n"])
    same_scale = not (_scale(gs) and _scale(sj)) or _scale(gs) == _scale(sj)
    same_maker = any(m in (sj.get("m") or "").lower() for m in GS_MAKERS)
    if a == b and not extra and same_scale and same_maker and gs.get("l") == sj.get("l"):
        return "same"
    return "maybe" if len(a) >= 2 else ""

_gs = [x for x in kept if "goodsmile.com" in (x.get("url") or "")]
_drop = []
for sj in [x for x in kept if is_solaris(x.get("url"))]:
    for gs in _gs:
        result = compare(gs, sj)
        if result == "same":
            if gs.get("r") in ("", "TBA", None) and ym(sj.get("r")) and ym(sj["r"]) >= this_month:
                gs["r"] = sj["r"]  # keep the date Solaris had
            print("REMOVED ", sj["n"], "(Solaris copy of Good Smile:", gs["n"] + ")")
            _drop.append(sj)
            break
        if result == "maybe":
            print("CHECK possible duplicate (Good Smile / Solaris):", gs["n"], "|", sj["n"])
kept = [x for x in kept if x not in _drop]
drop_banner_covers(kept)
det = face_detector()
if det is not None:
    for x in kept:
        if not x.get("fc"):
            try:
                face_first(x, det)
            except Exception as e:
                print("face check failed for", x["n"], e)
for x in kept:
    k = link_key(x.get("url"))
    if k in deadlines:
        x["dl"] = deadlines[k]
    x["st"] = "closed" if is_closed(x.get("dl")) else "preorder"
print("closed pre-orders:", sum(x["st"] == "closed" for x in kept))
# fix entries already filed as prize figures only because of "Prize on the Table" in the name
for x in kept:
    if x.get("l") == "Prize figure" and "prize on the table" in x.get("n", "").lower():
        x["l"] = x["sc"] = "Scale figure"

# descriptions from Good Smile product pages (the whole "Product Description" section)
def cut_notes(t):
    """Keep only the description: stop at purchase, consideration and order notes."""
    return re.split(r"(?i)where to purchase|(?:■\s*)?for customers |important (?:announcement|notice|consideration)|considerations?\s*(?::|\n)|about orders|product specifications|please (?:see the following|note)|good smile company bonuses are", t or "")[0].rstrip(" \n*-■・").strip()

def description_of(page):
    body = re.sub(r"(?s)<script.*?</script>|<style.*?</style>", " ", page)
    m = re.search(r"(?s)>\s*Product Description\s*</[^>]+>(.*?)(?=Product Specifications|Where to Purchase|About Orders|Good Smile Company Bonuses are)", body)
    if not m:
        return ""
    t = re.sub(r"\s*\n\s*", " ", m.group(1))
    t = re.sub(r"(?i)<br\s*/?>|</(?:p|div|li|h\d)>", "\n", t)
    t = H.unescape(re.sub(r"<[^>]*>|<[^>]*$", "", t)).replace("\xa0", " ")
    t = "\n".join(l.strip() for l in t.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", t).strip().rstrip("*").strip()

for x in kept:
    if x.get("dfull") or "goodsmile.com" not in (x.get("url") or ""):
        continue
    try:
        page = get(x["url"])
        time.sleep(1)
    except Exception as e:
        print("no description for", x["n"], e)  # tried again next run
        continue
    full, short = description_of(page), meta(page, "og:description").strip()
    if not full:
        print("no Product Description section found for", x["n"])
    if not x.get("desc") or x["desc"] == short:  # your own text is never replaced
        x["desc"] = full
    if full:
        x["dfull"] = 1
for x in kept:
    if x.get("dfull"):
        x["desc"] = cut_notes(x.get("desc"))
print("figures with a full description:", sum(bool(x.get("dfull")) for x in kept))
with open("figures.json", "w", encoding="utf-8") as f:
    json.dump(kept, f, ensure_ascii=False, indent=1)
print("figures in list now:", len(kept))
