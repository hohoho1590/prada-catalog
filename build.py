#!/usr/bin/env python3
"""Build unified data.json from raw Prada HK dumps (women + men, 4 departments)."""
import json
import re
import collections as C
from datetime import date
from pathlib import Path

# --- Official subcategory maps (Prada HK menu IDs) ---
SUB_BAGS_W = {
    "10067HK": ("top", "手挽包"),
    "10066HK": ("shoulder", "肩背包"),
    "10065HK": ("mini", "迷你手袋"),
    "10068HK": ("tote", "托特包"),
    "10063HK": ("backpack", "背囊"),
    "10064HK": ("briefcase", "公事包"),
}
SUB_BAGS_M = {
    "10144HK": ("backpack", "背包及腰包"),
    "10147HK": ("messenger", "郵差包"),
    "10148HK": ("tote", "托特包"),
    "10145HK": ("briefcase", "公事包"),
    "10146HK": ("clutch", "手包"),
}
SUB_RTW_W = {
    "10056HK": ("outerwear", "外套"),
    "10052HK": ("jackets", "外套與大衣"),
    "10054HK": ("knitwear", "針織"),
    "10050HK": ("dresses", "連身裙"),
    "10058HK": ("shirts", "恤衫與上衣"),
    "10061HK": ("tshirts", "T恤與衛衣"),
    "10060HK": ("trousers", "長褲與短褲"),
    "10059HK": ("skirts", "半身裙"),
    "10049HK": ("denim", "牛仔"),
    "11083HK": ("leather_clothing", "皮革服裝"),
    "10057HK": ("pajamas", "睡衣與內衣"),
    "10750HK": ("underwear_beach", "內衣與沙灘裝"),
    "10610HK": ("swimwear", "泳裝"),
}
SUB_RTW_M = {
    "10136HK": ("outerwear", "外套"),
    "10132HK": ("jackets", "外套與大衣"),
    "10134HK": ("knitwear", "針織"),
    "10138HK": ("shirts", "恤衫"),
    "10142HK": ("tshirts", "T恤與 Polo 衫"),
    "10141HK": ("trousers", "長褲與短褲"),
    "10133HK": ("jogging", "運動服與衛衣"),
    "10135HK": ("leather_clothing", "皮革服裝"),
    "10131HK": ("denim", "牛仔"),
    "10139HK": ("suits", "西裝"),
    "10137HK": ("pajamas", "睡衣與內衣"),
}
SUB_SHOES_W = {
    "10071HK": ("boots", "靴子"),
    "10075HK": ("pumps", "高跟鞋及芭蕾舞鞋"),
    "10074HK": ("loafers", "樂福鞋及繫帶鞋"),
    "10720HK": ("sandals", "涼鞋及穆勒鞋"),
    "10078HK": ("sneakers", "運動鞋"),
}
SUB_SHOES_M = {
    "10153HK": ("loafers", "樂福鞋"),
    "10155HK": ("sneakers", "運動鞋"),
    "10150HK": ("boots", "靴子"),
    "10152HK": ("laceups", "繫帶德比鞋"),
    "10154HK": ("sandals", "涼鞋"),
    "10297HK": ("americas_cup", "America's Cup"),
}

LEATHER_MARKERS = (
    "leather", "calf", "nappa", "saffiano", "vernice", "suede", "patent",
    "cuir", "vitello", "vit.", "daino", "crocodile", "nubuck", "brushed",
    "cuoio", "皮革", "nabuk", "kidskin", "deer", "spazzolato",
)
OTHER_FABRIC = (
    "linen", "denim", "corduroy", "satin", "velvet", "silk", "canvas",
    "cotton", "raffia", "straw", "duchesse", "weave", "grass", "wicker", "hemp",
)

OUTERWEAR_SUBS = {"outerwear", "jackets", "leather_clothing"}
OUTERWEAR_GARMENT = (
    "jacket", "coat", "raincoat", "parka", "cape", "blouson", "bomber",
    "trench", "caban", "vest", "blazer", "anorak", "peacoat", "hoodie",
)
EST_SLEEVE_CM = 75.0
SLEEVE_TOLERANCE = 0.10


# --- RTW silhouette / fit (Algolia RTWWereability → sales 版型) ---
FIT_ZH = {
    "ASCIUTTA": "合身",
    "SLIM": "合身",
    "SLIM FIT": "合身",
    "STRETTA": "合身",
    "ADERENTE": "合身",
    "TIGHT FIT": "合身",
    "AVVITATA": "合身",
    "CLASSIC FIT": "直筒／經典",
    "CLASSICA": "直筒／經典",
    "REGULAR FIT": "直筒／經典",
    "DRITTA": "直筒／經典",
    "BOXY": "方形寬膊",
    "AMPIA": "寬鬆",
    "LOOSE FIT": "寬鬆",
    "OVER": "Oversize",
    "MASCHILE": "男式剪裁（女裝）",
    "MAN'S FIT": "男式剪裁（女裝）",
    "CHEMISIER": "裇衫裙式",
}


def normalize_fit_code(raw):
    if raw is None:
        return None
    if isinstance(raw, dict):
        raw = raw.get("Label") or raw.get("Code") or raw.get("en_GB") or ""
    s = str(raw).strip()
    if not s or s.upper() == "NULL" or s.lower() == "none":
        return None
    return s.upper() if s.upper() in FIT_ZH else s


def fit_from_name(name_en):
    """Light name hints only when official fit missing; never aggressive guess."""
    n = (name_en or "").lower()
    if re.search(r"\boversized\b|\boversize\b", n):
        return "OVER", "Oversize"
    if re.search(r"\bslim\b", n):
        return "SLIM", "合身"
    return None, "未標"


def map_fit(raw, name_en=""):
    code = normalize_fit_code(raw)
    if code:
        # Prefer exact / upper key
        zh = FIT_ZH.get(code) or FIT_ZH.get(code.upper())
        if zh:
            return code if code in FIT_ZH else code.upper(), zh
        # Title-case variants already uppercased above for known keys
        for k, v in FIT_ZH.items():
            if k.upper() == code.upper():
                return k, v
        return code, "未標"
    hint_code, hint_zh = fit_from_name(name_en)
    return hint_code, hint_zh


def commodity_label(h):
    cc = h.get("CommodityClass")
    if isinstance(cc, dict):
        return cc.get("Label") or cc.get("Code")
    return cc



def dim(h):
    p = [h.get(k) for k in ("ProductWidth", "ProductHeight", "ProductLength")]
    if all(x and x.get("Value") for x in p):
        return " × ".join(f"{float(x['Value']):g}" for x in p) + " cm（闊×高×深）"
    return None


def g(h, k, lang="zh_HK"):
    v = h.get(k)
    if isinstance(v, dict):
        return v.get(lang) or v.get("en_GB") or v.get("zh_CN")
    return v


def material_display(h):
    m = h.get("Material") or {}
    if not isinstance(m, dict):
        return ""
    if m.get("en_GB"):
        return m["en_GB"]
    raw = m.get("raw") or ""
    if " - " in raw:
        return raw.split(" - ", 1)[1]
    return raw


def category_ids(h):
    """Prefer Categories; fall back to CategoriesEnriched IDs if Categories is empty."""
    cats = list(h.get("Categories") or [])
    if cats:
        return cats
    out = []
    for c in h.get("CategoriesEnriched") or []:
        if not isinstance(c, str):
            continue
        cid = c.split("|", 1)[0]
        if cid and cid not in out:
            out.append(cid)
    return out


def leather_subtype(blob):
    """Shared leather subtype from material/name blob (lowercased)."""
    if "vernice" in blob or "varnish" in blob or "patent" in blob:
        return "vernice"
    if "saffiano" in blob:
        return "saffiano"
    if "nappa" in blob:
        return "nappa"
    if (
        "suede" in blob
        or "nubuck" in blob
        or "nabuk" in blob
        or "scamosciato" in blob
    ):
        return "suede"
    return "other_leather"


def classify_bags(material, name_en, material_group, raw=""):
    """Bags: 皮革 / 尼龍 / 其他 (+ leather subtypes)."""
    mat = material or ""
    name = name_en or ""
    group = (material_group or "").strip()
    blob = f"{mat} {name} {group} {raw}".lower()
    mat_l = mat.lower().strip()
    group_l = group.lower()

    if (
        "re-nylon" in blob
        or "re nylon" in blob
        or "nylon" in blob
        or group_l == "nylon"
        or mat_l == "vela"
        or mat_l.startswith("vela ")
        or mat_l.startswith("tessuto")
    ):
        return "nylon", None

    if any(x in blob for x in OTHER_FABRIC):
        return "other", None
    if group == "面料":
        return "other", None
    if group == "面料／皮革":
        return "other", None
    if group_l in ("cotton", "wool", "cashmere", "silk", "viscose", "linen/natural", "linen"):
        return "other", None
    if group in ("棉", "羊絨", "羊毛", "絲", "絲綢", "亞麻", "粘膠纖維", "人絲"):
        return "other", None

    is_leather = (
        group in ("皮革", "進口皮革")
        or group_l in ("leather", "sheepskin", "exotic leathers")
        or any(x in blob for x in LEATHER_MARKERS)
    )
    if is_leather:
        return "leather", leather_subtype(blob)

    return "other", None


def classify_rtw(material, name_en, material_group, raw=""):
    """
    RTW five categories based on actual MaterialGroup distribution:
      leather        皮革（含綿羊皮）
      wool_cashmere  羊毛／羊絨
      nylon          尼龍
      cotton_linen   棉／麻（含牛仔）
      silk_other     絲／其他（絲、人造絲等）
    Leather subtypes only set when category is leather (nappa/suede/…).
    """
    mat = material or ""
    name = name_en or ""
    group = (material_group or "").strip()
    blob = f"{mat} {name} {group} {raw}".lower()
    group_l = group.lower()

    if group in ("皮革", "綿羊皮", "進口皮革") or group_l in ("leather", "sheepskin", "exotic leathers"):
        return "leather", leather_subtype(blob)
    if group in ("羊毛", "羊絨") or group_l in ("wool", "cashmere"):
        return "wool_cashmere", None
    if group == "尼龍" or group_l == "nylon":
        return "nylon", None
    if group in ("棉", "亞麻布／天然物料", "亞麻") or group_l in ("cotton", "linen/natural", "linen"):
        return "cotton_linen", None
    if group in ("絲", "絲綢", "人造絲", "粘膠纖維") or group_l in ("silk", "viscose"):
        return "silk_other", None

    if any(x in blob for x in ("re-nylon", "re nylon", "nylon", "vela", "tessuto")):
        return "nylon", None
    if any(x in blob for x in LEATHER_MARKERS) or "shearling" in blob or "montone" in blob:
        return "leather", leather_subtype(blob)
    if any(x in blob for x in ("cashmere", "wool", "mohair", "alpaca", "camel", "tweed", "cashwool", "lana", "re-wool")):
        return "wool_cashmere", None
    if any(x in blob for x in ("cotton", "denim", "linen", "chino", "canvas", "poplin", "popeline", "piquet", "chambray", "gabardine")):
        if "nylon" in blob:
            return "nylon", None
        return "cotton_linen", None
    if any(x in blob for x in ("silk", "satin", "duchesse", "faille", "organza", "viscose", "velvet", "velluto", "raso")):
        return "silk_other", None

    return "silk_other", None


def classify_shoes(material, name_en, material_group, raw=""):
    """Shoes: 皮革 / 尼龍 / 其他 (+ leather subtypes), from real MaterialGroup mix."""
    mat = material or ""
    name = name_en or ""
    group = (material_group or "").strip()
    blob = f"{mat} {name} {group} {raw}".lower()
    group_l = group.lower()

    if (
        "re-nylon" in blob
        or "re nylon" in blob
        or "nylon" in blob
        or "mesh" in blob
        or group_l == "nylon"
        or group == "尼龍"
    ):
        return "nylon", None

    is_leather = (
        group in ("皮革", "進口皮革")
        or group_l in ("leather", "sheepskin", "exotic leathers")
        or any(x in blob for x in LEATHER_MARKERS)
    )
    if is_leather:
        return "leather", leather_subtype(blob)

    return "other", None


def classify_jewelry(material, name_en, material_group, raw=""):
    """Jewelry: 皮革 / 925 銀飾 / 金屬 / 其他."""
    mat = material or ""
    name = name_en or ""
    group = (material_group or "").strip()
    blob = f"{mat} {name} {group} {raw}".lower()
    group_l = group.lower()

    if (
        group in ("925 銀飾",)
        or group_l in ("925 silver",)
        or "ag925" in blob
        or "ag.925" in blob
        or "sterling" in blob
    ):
        return "silver", None

    is_leather = (
        group in ("皮革", "進口皮革")
        or group_l in ("leather", "sheepskin", "exotic leathers")
        or any(x in blob for x in LEATHER_MARKERS)
    )
    if is_leather:
        return "leather", leather_subtype(blob)

    if (
        "crystal" in blob
        or group == "面料"
        or group_l in ("fabric", "cotton")
        or "crochet" in blob
    ):
        return "other", None

    # Remaining "Other Materials" are metal / enamel / pearls-on-metal
    return "metal", None


def product_height_cm(h):
    ph = h.get("ProductHeight") or {}
    try:
        return float(ph.get("Value"))
    except (TypeError, ValueError):
        return None


def classify_sleeve(name_en):
    """sleeveless | short | long | unknown — from English product name."""
    n = (name_en or "").lower()
    if any(
        w in n
        for w in (
            "sleeveless",
            "sleeve-less",
            "without sleeves",
            "no sleeve",
        )
    ):
        return "sleeveless"
    if any(w in n for w in ("tank top", "tank ", " tank", "camisole", "halter", "gilet")):
        return "sleeveless"
    if re.search(r"\bvest\b", n):
        return "sleeveless"
    if any(
        w in n
        for w in (
            "short-sleeve",
            "short sleeve",
            "shortsleeve",
            "short sleeved",
            "cap sleeve",
            "cap-sleeve",
        )
    ):
        return "short"
    if any(
        w in n
        for w in (
            "three-quarter sleeve",
            "3/4 sleeve",
            "¾ sleeve",
        )
    ):
        return "short"
    if any(
        w in n
        for w in (
            "long-sleeve",
            "long sleeve",
            "longsleeve",
            "long sleeved",
        )
    ):
        return "long"
    return "unknown"


def load_outerwear_overrides():
    """Manual short|long fixes; win over image/name map on rebuild."""
    p = Path("outerwear_overrides.json")
    if not p.exists():
        return {}
    raw = json.load(open(p))
    return {k: v for k, v in raw.items() if not str(k).startswith("_") and v in ("short", "long")}


def load_outerwear_map():
    """code -> short|long from classify_outerwear.py (image body vs sleeve)."""
    m = {}
    p = Path("outerwear_length_map.json")
    if p.exists():
        m.update(json.load(open(p)))
    ov = load_outerwear_overrides()
    if ov:
        m.update(ov)
        print("outerwear overrides", len(ov), sorted(ov))
    return m


def is_outerwear_garment(name_en, subcats):
    subs = set(subcats or [])
    name = (name_en or "").lower()
    if subs & {"outerwear", "jackets"}:
        return True
    if "leather_clothing" in subs and any(w in name for w in OUTERWEAR_GARMENT):
        return True
    # Official category sometimes missing; still classify clear outerwear names
    if any(w in name for w in OUTERWEAR_GARMENT):
        if any(w in name for w in ("dress", "skirt", "trouser", "pant", "shirt")) and not any(
            w in name for w in ("jacket", "coat", "cape", "hoodie", "blouson", "bomber")
        ):
            return False
        return True
    return False


def classify_outerwear_length(name_en, subcats, height_cm=None, code=None, ow_map=None):
    """
    long / short for outerwear-like garments; None if not outerwear.
    Prefer image-based map from classify_outerwear.py (+ manual overrides).
    Fallback bias: jacket-family → short; coat/trench → long; raincoat/parka
    long only if height clearly tall; do not treat modest body>sleeve as long.
    """
    if not is_outerwear_garment(name_en, subcats):
        return None
    if ow_map and code and code in ow_map:
        return ow_map[code]
    name = (name_en or "").lower()
    if re.search(r"\bvest\b", name) or "capelet" in name or "sleeveless" in name:
        return "short"
    if any(
        w in name
        for w in (
            "cropped", "crop ", "bomber", "blouson", "trucker", "bolero",
            "anorak", "windbreaker", "hoodie",
        )
    ):
        return "short"
    if "jacket" in name or "caban" in name or "blazer" in name:
        return "short"
    if any(w in name for w in ("trench", "overcoat", "duster", "car coat", "carcoat")):
        return "long"
    if (
        ("raincoat" in name)
        or ("parka" in name and "crop" not in name)
        or any(w in name for w in ("down", "puffer", "quilted", "quilt "))
    ):
        if height_cm is not None and height_cm >= 95:
            return "long"
        return "short"
    if re.search(r"\bcoat\b", name) and "jacket" not in name and "raincoat" not in name:
        if height_cm is not None and height_cm < 90:
            return "short"
        return "long"
    if height_cm is not None and height_cm >= 100:
        return "long"
    return "short"


def apply_outerwear_subcats(subs, sub_zh, ow_len, name_en):
    """
    Replace API outerwear/jackets with top-level 短外套/長外套.
    Leather jackets/coats leave leather_clothing so they live under short/long only.
    """
    if ow_len not in ("short", "long"):
        return subs, sub_zh
    key = "short_outerwear" if ow_len == "short" else "long_outerwear"
    zh = "短外套" if ow_len == "short" else "長外套"
    new_ids = []
    new_zh = []
    for sid, sz in zip(subs, sub_zh):
        if sid in ("outerwear", "jackets"):
            continue
        if sid == "leather_clothing" and any(
            w in (name_en or "").lower() for w in OUTERWEAR_GARMENT
        ):
            continue
        if sid not in new_ids:
            new_ids.append(sid)
            new_zh.append(sz)
    if key not in new_ids:
        new_ids.insert(0, key)
        new_zh.insert(0, zh)
    return new_ids, new_zh


def classify_bottom_length(name_en, subcats, height_cm=None, kind="trousers"):
    """short / long for trousers or skirts; None if not applicable."""
    subs = set(subcats or [])
    name = (name_en or "").lower()

    if kind == "trousers":
        if "trousers" not in subs and "denim" not in subs:
            return None
        if "denim" in subs and "trousers" not in subs:
            if not any(w in name for w in ("jean", "pant", "trouser", "short", "bermuda", "chino", "jogger")):
                return None
        if any(w in name for w in ("short", "shorts", "bermuda", "bermudas", "hot pant", "swim trunk")):
            return "short"
        if any(w in name for w in ("pant", "trouser", "jogger", "legging", "chino", "jean")):
            return "long"
        if height_cm is not None:
            return "short" if height_cm < 80 else "long"
        return "unknown"

    if kind == "skirts":
        if "skirts" not in subs:
            return None
        if any(w in name for w in ("miniskirt", "mini-skirt", "mini skirt", "mini-skirt")):
            return "short"
        if "mini" in name and "skirt" in name:
            return "short"
        if any(w in name for w in ("midi", "maxi", "full skirt", "full-skirt")):
            return "long"
        if height_cm is not None:
            return "short" if height_cm < 55 else "long"
        return "unknown"

    return None


def infer_rtw_subcats(name_en, gender):
    """Fill official-category gaps from the product name."""
    n = (name_en or "").lower()
    tee_zh = "T恤與 Polo 衫" if gender == "men" else "T恤與衛衣"
    shirt_zh = "恤衫" if gender == "men" else "恤衫與上衣"
    if any(w in n for w in ("swim trunk", "swimwear", "bikini", "swimsuit", "swimming")):
        return [("swimwear", "泳裝")]
    if any(w in n for w in ("cardigan", "sweater", "turtleneck", "crew-neck", "v-neck", "boat-neck", "knit")):
        if "polo" in n and "sweater" not in n:
            return [("tshirts", tee_zh)]
        return [("knitwear", "針織")]
    if "polo" in n:
        return [("tshirts", tee_zh)]
    if any(w in n for w in ("t-shirt", "tshirt", "sweatshirt")):
        return [("tshirts", tee_zh)]
    if "shirt" in n and not any(w in n for w in ("jacket", "coat")):
        return [("shirts", shirt_zh)]
    if any(w in n for w in ("pant", "trouser", "bermuda", "chino", "jogger")):
        return [("trousers", "長褲與短褲")]
    if "jean" in n or "denim" in n:
        return [("denim", "牛仔")]
    if any(w in n for w in ("dress",)):
        return [("dresses", "連身裙")]
    if "skirt" in n:
        return [("skirts", "半身裙")]
    return []


def infer_shoe_subcats(name_en, gender):
    n = (name_en or "").lower()
    out = []
    if "america" in n and "cup" in n:
        if gender == "men":
            out.append(("americas_cup", "America's Cup"))
    if any(w in n for w in ("sneaker", "trainer")):
        out.append(("sneakers", "運動鞋"))
    elif any(w in n for w in ("sandal", "mule", "slide", "flip-flop", "flip flop")):
        label = "涼鞋及穆勒鞋" if gender == "women" else "涼鞋"
        out.append(("sandals", label))
    elif any(w in n for w in ("bootie", "boot")):
        out.append(("boots", "靴子"))
    elif any(w in n for w in ("pump", "ballerina", "slingback", "stiletto", "heel")):
        out.append(("pumps", "高跟鞋及芭蕾舞鞋"))
    elif "loafer" in n:
        label = "樂福鞋及繫帶鞋" if gender == "women" else "樂福鞋"
        out.append(("loafers", label))
    elif any(w in n for w in ("lace-up", "lace up", "derby", "oxford")):
        if gender == "men":
            out.append(("laceups", "繫帶德比鞋"))
        else:
            out.append(("loafers", "樂福鞋及繫帶鞋"))
    return out


def infer_bag_subcats(name_en, gender):
    n = (name_en or "").lower()
    if "duffel" in n or "duffle" in n or "travel bag" in n:
        return [("duffel", "行李袋")]
    if gender == "men":
        if "messenger" in n:
            return [("messenger", "郵差包")]
        if "clutch" in n or "pouch" in n:
            return [("clutch", "手包")]
        if "backpack" in n or "belt bag" in n:
            return [("backpack", "背包及腰包")]
        if "tote" in n:
            return [("tote", "托特包")]
        if "briefcase" in n or "work bag" in n:
            return [("briefcase", "公事包")]
    return []


def jewelry_subcats(name_en):
    n = (name_en or "").lower()
    if "cufflink" in n:
        return [("cufflinks", "袖扣")]
    if "bolo" in n:
        return [("bolo", "領結")]
    if "brooch" in n or "pin" in n and "safety pin" in n:
        return [("brooch", "胸針")]
    if "brooch" in n:
        return [("brooch", "胸針")]
    if "earring" in n:
        return [("earrings", "耳環")]
    if any(w in n for w in ("necklace", "choker", "pendant")):
        return [("necklace", "項鏈")]
    if "bracelet" in n or "bangle" in n:
        return [("bracelet", "手鍊")]
    if "ring" in n:
        return [("ring", "戒指")]
    return []


def size_sort_key(s):
    sl = (s or "").replace(",", ".").replace(" ", "")
    order = {"XXS": 0, "XS": 1, "S": 2, "M": 3, "L": 4, "XL": 5, "XXL": 6, "XXXL": 7, "TU": 99}
    if sl.upper() in order:
        return (0, order[sl.upper()], s)
    try:
        return (1, float(sl), s)
    except ValueError:
        return (2, 0, s)


def extract_sizes(h):
    labels = []
    for s in h.get("availableSizes") or []:
        if isinstance(s, dict) and s.get("label") and s["label"] != "TU":
            labels.append(s["label"])
    if not labels:
        sg = h.get("SizeGroup") or {}
        if isinstance(sg, dict):
            for x in sg.get("zh_HK") or sg.get("en_GB") or []:
                if x and x != "TU":
                    labels.append(x)
    # unique, sorted
    seen = []
    for x in labels:
        if x not in seen:
            seen.append(x)
    return sorted(seen, key=size_sort_key)


def build_product(h, gender, department, sub_map, default_sub_zh, ow_map=None):
    cats = category_ids(h)
    subs = [sub_map[c] for c in sub_map if c in cats]
    col = lambda s: (s or "").split("|||")
    url_path = (h.get("UrlReconstructed") or {}).get("en_GB") or ""
    url = "https://www.prada.com/hk/en" + url_path if url_path else ""
    m = h.get("Material") if isinstance(h.get("Material"), dict) else {}
    mat_en = (m or {}).get("en_GB") or ""
    raw = (m or {}).get("raw") or ""
    material = material_display(h)
    material_group = g(h, "MaterialGroup")
    name_en = g(h, "ProductName", "en_GB")
    raw_for_class = raw if (
        "nylon" in raw.lower() or "vela" in raw.lower() or "tessuto" in raw.lower()
        or "ag925" in raw.lower() or "ag.925" in raw.lower()
    ) else ""
    height_cm = product_height_cm(h)
    sleeve = classify_sleeve(name_en)
    bottom_len = None
    ow_len = None
    sizes = extract_sizes(h) if department in ("shoes", "jewelry", "rtw") else []
    # Shoes always keep sizes; RTW sizes optional (not shown as primary filter)

    if department == "bags":
        cat, lt = classify_bags(mat_en, name_en, material_group, raw_for_class)
        sleeve = None
        if not subs:
            subs = infer_bag_subcats(name_en, gender)
        sub_ids = [s[0] for s in subs]
        sub_zh_list = [s[1] for s in subs] or [default_sub_zh]
        sizes = []
    elif department == "rtw":
        cat, lt = classify_rtw(mat_en, name_en, material_group, raw_for_class)
        if not subs:
            subs = infer_rtw_subcats(name_en, gender)
        subcat_ids = [s[0] for s in subs]
        code = h["objectID"]
        ow_len = classify_outerwear_length(name_en, subcat_ids, height_cm, code, ow_map)
        if set(subcat_ids) & {"trousers", "denim"}:
            bottom_len = classify_bottom_length(name_en, subcat_ids, height_cm, "trousers")
        if bottom_len is None and "skirts" in subcat_ids:
            bottom_len = classify_bottom_length(name_en, subcat_ids, height_cm, "skirts")
        sub_ids = [s[0] for s in subs]
        sub_zh_list = [s[1] for s in subs] or [default_sub_zh]
        sub_ids, sub_zh_list = apply_outerwear_subcats(sub_ids, sub_zh_list, ow_len, name_en)
    elif department == "shoes":
        cat, lt = classify_shoes(mat_en, name_en, material_group, raw_for_class)
        sleeve = None
        if not subs:
            subs = infer_shoe_subcats(name_en, gender)
        # If official subcats exist but America's Cup is only in the name, add it
        if gender == "men" and infer_shoe_subcats(name_en, gender):
            have = {s[0] for s in subs}
            for pair in infer_shoe_subcats(name_en, gender):
                if pair[0] not in have:
                    # only add americas_cup on top of official types
                    if pair[0] == "americas_cup":
                        subs.append(pair)
        sub_ids = [s[0] for s in subs]
        sub_zh_list = [s[1] for s in subs] or [default_sub_zh]
    elif department == "jewelry":
        cat, lt = classify_jewelry(mat_en, name_en, material_group, raw_for_class)
        sleeve = None
        subs = jewelry_subcats(name_en) or subs
        sub_ids = [s[0] for s in subs]
        sub_zh_list = [s[1] for s in subs] or [default_sub_zh]
    else:
        raise ValueError(department)

    fit_code, fit_zh = (None, None)
    if department == "rtw":
        fit_code, fit_zh = map_fit(h.get("RTWWereability"), name_en)

    imgs = h.get("Images") or {}
    plp = imgs.get("PLPBKG") or ""
    image = (plp + "/_jcr_content/renditions/cq5dam.web.hebebed.800.800.jpg") if plp else ""
    gender_label = g(h, "Gender")
    if isinstance(h.get("Gender"), dict):
        # Gender is often {"en_GB": ["Woman"], ...}
        gl = h["Gender"].get("zh_HK") or h["Gender"].get("en_GB") or []
        if isinstance(gl, list):
            gender_label = gl[0] if gl else None
    return dict(
        code=h["objectID"],
        model=(h.get("Model") or {}).get("Code") if isinstance(h.get("Model"), dict) else h.get("Model"),
        gender=gender,
        department=department,
        name_en=name_en,
        name_zh=g(h, "ProductName"),
        price=(h.get("Price") or {}).get("Value"),
        color_en=col(g(h, "Color", "en_GB") or "")[0],
        color_zh=col(g(h, "Color") or "")[0],
        color_hex=col(g(h, "Color", "en_GB") or "")[-1],
        color_group=col(g(h, "ColorGroup") or "")[0],
        color_group_en=col(g(h, "ColorGroup", "en_GB") or "")[0],
        material=material,
        material_group=material_group,
        primary_material_category=cat,
        leather_type=lt,
        outerwear_length=ow_len,
        garment_length=bottom_len,
        sleeve_type=sleeve,
        height_cm=height_cm,
        size=g(h, "BagDimension", "zh_HK") if department == "bags" else None,
        sizes=sizes,
        dimensions=dim(h),
        subcats=sub_ids,
        subcat_zh=sub_zh_list,
        line=g(h, "ProductType", "en_GB"),
        other_colors=[
            o["Code"] for o in h.get("OtherColors") or []
            if isinstance(o, dict) and "Code" in o
        ],
        image=image,
        image2=imgs.get("HoverBKG"),
        url=url,
        availability=h.get("Availability"),
        commodity_class=commodity_label(h) if department == "rtw" else None,
        fit=(fit_code if department == "rtw" else None),
        fit_zh=(fit_zh if department == "rtw" else None),
    )


def load_raw(name):
    p = Path(name)
    if not p.exists():
        raise SystemExit(f"missing {name}; run fetch.py first")
    return json.load(open(p))


SOURCES = [
    ("raw_women_bags.json", "women", "bags", SUB_BAGS_W, "其他（小袋／吊飾等）",
     "https://www.prada.com/hk/en/womens/bags/c/10062HK"),
    ("raw_women_rtw.json", "women", "rtw", SUB_RTW_W, "其他成衣",
     "https://www.prada.com/hk/en/womens/ready-to-wear/c/10048HK"),
    ("raw_women_shoes.json", "women", "shoes", SUB_SHOES_W, "其他鞋履",
     "https://www.prada.com/hk/en/womens/shoes/c/10070HK"),
    ("raw_women_jewelry.json", "women", "jewelry", {}, "其他首飾",
     "https://www.prada.com/hk/en/womens/accessories/jewels/c/10621HK"),
    ("raw_men_bags.json", "men", "bags", SUB_BAGS_M, "其他袋",
     "https://www.prada.com/hk/en/mens/bags/c/10143HK"),
    ("raw_men_rtw.json", "men", "rtw", SUB_RTW_M, "其他成衣",
     "https://www.prada.com/hk/en/mens/ready-to-wear/c/10130HK"),
    ("raw_men_shoes.json", "men", "shoes", SUB_SHOES_M, "其他鞋履",
     "https://www.prada.com/hk/en/mens/shoes/c/10149HK"),
    ("raw_men_jewelry.json", "men", "jewelry", {}, "其他首飾",
     "https://www.prada.com/hk/en/mens/accessories/jewels/c/10622HK"),
]


def main():
    ow_map = load_outerwear_map()
    source_urls = {}
    by_key = C.Counter()
    out = []
    seen = set()
    for fname, gender, department, sub_map, default_zh, url in SOURCES:
        raw = load_raw(fname)
        source_urls[f"{gender}_{department}"] = url
        built = [build_product(h, gender, department, sub_map, default_zh, ow_map) for h in raw["hits"]]
        n = 0
        for p in built:
            key = (p["gender"], p["department"], p["code"])
            if p["code"] in seen and key not in seen:
                # same SKU listed in two departments: keep both gender+dept rows only if codes clash across depts
                pass
            if (p["gender"], p["code"]) in seen:
                continue
            seen.add((p["gender"], p["code"]))
            out.append(p)
            n += 1
        by_key[f"{gender}_{department}"] = n
        print(f"{gender} {department}: {n} (raw {len(raw['hits'])})")
        print("  subcats", C.Counter(s for o in built for s in o["subcat_zh"]))
        print("  material", C.Counter(o["primary_material_category"] for o in built))
        if department == "bags":
            print("  leather", C.Counter(o["leather_type"] for o in built if o["primary_material_category"] == "leather"))
        if department == "rtw":
            ow = [o for o in built if o["outerwear_length"] is not None]
            print("  outerwear_length", C.Counter(o["outerwear_length"] for o in ow), "n", len(ow))
            print("  sleeve_type", C.Counter(o["sleeve_type"] for o in built))
            print("  garment_length", C.Counter(o.get("garment_length") for o in built if o.get("garment_length") is not None))
            print("  fit_zh", C.Counter(o.get("fit_zh") for o in built))
            shirts = [o for o in built if "shirts" in (o.get("subcats") or []) or o.get("commodity_class") == "CAMICIE"]
            print("  shirts fit_zh", C.Counter(o.get("fit_zh") for o in shirts), "n", len(shirts))
        if department == "shoes":
            print("  leather", C.Counter(o["leather_type"] for o in built if o["primary_material_category"] == "leather"))
            print("  with sizes", sum(1 for o in built if o["sizes"]))
        if department == "jewelry":
            print("  leather", C.Counter(o["leather_type"] for o in built if o["primary_material_category"] == "leather"))

    counts = {
        "women": {d: by_key[f"women_{d}"] for d in ("bags", "rtw", "shoes", "jewelry")},
        "men": {d: by_key[f"men_{d}"] for d in ("bags", "rtw", "shoes", "jewelry")},
    }
    payload = {
        "source": {**source_urls, "ui": "gender-departments-v13"},
        "fetched": date.today().isoformat(),
        "count": len(out),
        "counts": counts,
        "products": out,
    }
    json.dump(payload, open("data.json", "w"), ensure_ascii=False)
    print("total", len(out), "counts", json.dumps(counts, ensure_ascii=False))
    print("missing image", sum(1 for o in out if not o["image"]))
    print("missing price", sum(1 for o in out if not o["price"]))
    print("missing url", sum(1 for o in out if not o["url"]))
    print("missing name_zh", sum(1 for o in out if not o["name_zh"]))
    shoes = [o for o in out if o["department"] == "shoes"]
    print("shoes missing sizes", sum(1 for o in shoes if not o["sizes"]), "/", len(shoes))


if __name__ == "__main__":
    main()
