"""Reads products from data/store_products.tsv (your Amazon Smart Biz store)
and turns each into everything a poster/reel needs (name, price, features, hashtags)."""
import json, re, html, urllib.request, os

STORE = "https://www.vinzapstore.in"
FEED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "store_products.tsv")
# products to post first (your best sellers); everything else follows in random order
PRIORITY = {"f10c4186-366e-4a11-8f11-4c6f7fea8899", "76242cac-ca6f-4e45-97dd-20e54cf4d77f"}

def fetch(store=STORE, limit=250):
    """Reads the product list saved in data/store_products.tsv (exported from the Amazon Smart Biz store).
    Line format: sku|name|price|mrp|image_url|bestseller(0/1)|category    -> add a line to add a product."""
    out = []
    for line in open(FEED, encoding="utf-8"):
        f = line.rstrip("\n").split("|")
        if len(f) < 7 or not f[0].strip(): continue
        sku, name, price, mrp, img, best, cat = [x.strip() for x in f[:7]]
        price, mrp = int(float(price)), int(float(mrp or 0))
        out.append(dict(handle=sku, title=name, price=price, compare_at=mrp if mrp > price else 0, type=cat,
                        tags=["bestseller"] if best == "1" else [], images=[img], body="<ul><li>Cash on Delivery available</li></ul>",
                        url=f"{STORE}/product/{sku}"))
    return out[:limit]

HOME_KITCHEN = ("Home & Kitchen", "Kitchen Combos", "Custom Print Drinkware")
def home_kitchen(prods, types=None):
    """keep only kitchen / home products (by the store's own product type); never returns an empty list"""
    types = tuple(types or HOME_KITCHEN)
    return [p for p in prods if p.get("type") in types] or prods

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
