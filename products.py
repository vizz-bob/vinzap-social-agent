"""Reads products from data/store_products.tsv (your Amazon Smart Biz store)
and turns each into everything a poster/reel needs (name, price, features, hashtags)."""
import json, re, html, urllib.request, os

STORE = "https://www.vinzapstore.in"
FEED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "store_products.tsv")
# products to post first (your best sellers); everything else follows in random order
PRIORITY = {"f10c4186-366e-4a11-8f11-4c6f7fea8899", "76242cac-ca6f-4e45-97dd-20e54cf4d77f"}

SEARCH_TERMS = ("kitchen storage organizer bottle light decor toothbrush car bathroom cleaning cutter holder brush box tray set stainless plastic garden pen led "
    "travel toy baby jewelry bag hanger fan lamp basket clip tool mug glass cup knife soap wall hook tape massage pet christmas mirror rack spoon container sensor comb "
    "rechargeable electric magnetic folding portable dispenser cloth scissors shelf pooja kumkum kit cover bowl plate lunch umbrella shoe towel wipe cable phone "
    "charger gift festive flower plant seed trowel paint wood metal rubber silicone fridge sink drain lock door window curtain bed pillow blanket wallet card id file "
    "marker eraser notebook folder pill medicine hair oil face skin nail ice egg fruit vegetable peeler grater juicer sipper tumbler jar spice oil water").split()

def _row(p):
    i = p["itemDetails"]
    if i.get("deactivated"): return None
    ok = ((i.get("buyingOptions") or {}).get("singlePurchase") or {}).get("availability", {}).get("inStock", True)
    if not ok or not i.get("imageUrl") or not i.get("sellingPrice"): return None
    return dict(sku=p["itemSku"], name=" ".join(i["name"].split()).replace("|", "/"), price=int(i["sellingPrice"]), mrp=int(i.get("mrp") or 0),
                img=i["imageUrl"], best=1 if i.get("bestSeller") else 0, cat=(i.get("businessCategory") or "General").replace("|", "/"))

def _live(max_seconds=120):
    """Reads the public store pages (search results are server-rendered with the product data inside) and collects the catalog."""
    import time
    from concurrent.futures import ThreadPoolExecutor
    t0 = time.time(); found = {}
    def one(term):
        if time.time() - t0 > max_seconds: return []
        try:
            req = urllib.request.Request(f"{STORE}/search/{term}", headers={"User-Agent": "Mozilla/5.0"})
            h = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")
            m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', h, re.S)
            return json.loads(m.group(1))["props"]["pageProps"].get("initialProducts") or [] if m else []
        except Exception: return []
    with ThreadPoolExecutor(6) as ex:
        for prods in ex.map(one, SEARCH_TERMS):
            for p in prods:
                try:
                    r = _row(p)
                    if r: found[r["sku"]] = r
                except Exception: pass
    return found

def _read_feed():
    rows = {}
    if os.path.exists(FEED):
        for line in open(FEED, encoding="utf-8"):
            f = line.rstrip("\n").split("|")
            if len(f) < 7 or not f[0].strip(): continue
            sku, name, price, mrp, img, best, cat = [x.strip() for x in f[:7]]
            try: rows[sku] = dict(sku=sku, name=name, price=int(float(price)), mrp=int(float(mrp or 0)), img=img, best=int(best or 0), cat=cat)
            except ValueError: pass
    return rows

def fetch(store=STORE, limit=2000, refresh=True):
    """Product list = data/store_products.tsv (saved list) + whatever the public store shows right now.
    New products found are added to the saved list, so it grows to the whole catalog. If the store can't be read, the saved list is used.
    Line format: sku|name|price|mrp|image_url|bestseller(0/1)|category"""
    rows = _read_feed()
    if refresh:
        live = _live()
        if live:
            print(f"store: {len(live)} products read live, {len(rows)} in saved list", flush=True)
            changed = len(set(live) - set(rows)) > 0 or any(rows[k]["price"] != live[k]["price"] for k in rows.keys() & live.keys())
            rows.update(live)
            if changed:
                try:
                    with open(FEED, "w", encoding="utf-8") as fh:
                        for r in rows.values():
                            fh.write("|".join(str(r[k]) for k in ("sku", "name", "price", "mrp", "img", "best", "cat")) + "\n")
                except Exception as e: print("could not save product list:", e)
        else: print("store not readable from here - using saved list of", len(rows), flush=True)
    out = []
    for r in rows.values():
        out.append(dict(handle=r["sku"], title=r["name"], price=r["price"], compare_at=r["mrp"] if r["mrp"] > r["price"] else 0, type=r["cat"],
                        tags=["bestseller"] if r["best"] else [], images=[r["img"]], body="<ul><li>Cash on Delivery available</li></ul>",
                        url=f"{STORE}/product/{r['sku']}"))
    return out[:limit]

HOME_KITCHEN = ("Home & Kitchen", "Kitchen Combos", "Custom Print Drinkware")
def home_kitchen(prods, types=None):
    """Smart Biz store: post from the whole catalog (the old Shopify type filter no longer applies)."""
    return prods

def clean(s): return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()

def short_name(title, n=44):
    t = title.split(":")[0]
    t = re.split(r"\s+(?:for|with|-|–|—|\|)\s+", t, maxsplit=1)[0]
    t = re.sub(r"\b\d+\s?(pcs?|pieces?|set)\b", "", t, flags=re.I).strip(" -,:–—")
    if len(t) < 4 or len(t) > n: t = title[:n].rsplit(" ", 1)[0]
    return re.sub(r"(\s+(for|and|with|of|to|in|the|a|an|or|on|at|by))+$", "", t, flags=re.I).strip(" -,:–—")

_STOP = {"for", "and", "with", "of", "to", "in", "the", "a", "an", "or", "on", "at", "by"}
def _cut(s, n):
    if len(s) <= n: return s
    w = s[:n].rsplit(" ", 1)[0].split()
    while w and w[-1].lower() in _STOP: w.pop()
    return " ".join(w)

def features(p, k=3, maxlen=34):
    items = [clean(x) for x in re.findall(r"<li[^>]*>(.*?)</li>", p["body"], flags=re.S | re.I)]
    out = []
    for it in items:
        it = re.sub(r"^(material|capacity|size|colou?r|pack|includes?)\s*:\s*", lambda m: m.group(1).capitalize() + ": ", it, flags=re.I)
        it = it.split(",")[0].strip()
        it = _cut(it, maxlen)
        if len(it) > 3: out.append(it)
        if len(out) == k: break
    if not out:
        first = clean(p["body"]).split(". ")[0]
        out = [_cut(first, maxlen)] if first else ["Everyday home essential"]
    return out

_TAGS = [("kitchen", "#kitchengadgets #kitchenessentials"), ("combo", "#combooffer #valuedeals"), ("storage", "#storageideas #organizer"),
         ("clean", "#cleaninghacks #homecleaning"), ("bottle", "#bottle #homeessentials"), ("mug", "#mug #giftideas"),
         ("pet", "#petlovers #petessentials"), ("lunch", "#lunchbox #tiffin"), ("bath", "#bathroomaccessories"), ("gift", "#giftideas #festivegifts")]
def hashtags(p):
    text = (p["title"] + " " + p["type"] + " " + " ".join(p["tags"])).lower(); out = ["#homekitchen", "#vinzapstore"]
    for k, v in _TAGS:
        if k in text: out += v.split()
    return " ".join(dict.fromkeys(out))[:200]

def trending_keywords(handle, n=None):
    """1-2 trending keywords (from keywords.json, refreshed from vidIQ) picked in rotation per product"""
    try:
        d = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "keywords.json")))
        kws = [k.strip() for k in d.get("keywords", []) if k.strip()]; n = n or int(d.get("how_many_per_post", 2))
    except Exception: return []
    if not kws: return []
    import zlib; start = zlib.crc32(handle.encode()) % len(kws)
    return [kws[(start + i) % len(kws)] for i in range(min(n, len(kws)))]

def download(urls, dest_dir, prefix):
    paths = []
    for n, u in enumerate(urls):
        fn = f"{prefix}_{n}.jpg"; fp = os.path.join(dest_dir, fn)
        try:
            req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"})
            open(fp, "wb").write(urllib.request.urlopen(req, timeout=30).read()); paths.append(fn)
        except Exception: pass
    return paths
