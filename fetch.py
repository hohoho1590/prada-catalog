#!/usr/bin/env python3
"""Fetch Women's + Men's Bags, RTW, Shoes, Jewelry from Prada HK Algolia."""
import json
import time
import urllib.request

A = "OCPT799JD8"
K = "ff0caf66bf2f4d3b10b59c95711ddaf8"
INDEX = "PLP_COLOR_PRADA_Online_HK"

# Official Prada HK menu category IDs (Accessories > Jewels for jewelry).
CATEGORIES = {
    "women_bags": "10062HK",
    "women_rtw": "10048HK",
    "women_shoes": "10070HK",
    "women_jewelry": "10621HK",
    "men_bags": "10143HK",
    "men_rtw": "10130HK",
    "men_shoes": "10149HK",
    "men_jewelry": "10622HK",
}


def query(cat, hits_per=100, page=0, ts=None):
    ts = ts or int(time.time())
    params = (
        f"facetFilters=%5B%5B%22CategoriesEnriched%3A{cat}%7Cfalse%7Cfalse%22%5D%5D"
        f"&hitsPerPage={hits_per}&page={page}&facets=%5B%22*%22%5D"
        f"&filters=OnlineStartDate%20%3C%3D%20{ts}%20AND%20OnlineEndDate%20%3E%3D%20{ts}"
    )
    body = json.dumps({"params": params}).encode()
    req = urllib.request.Request(
        f"https://{A.lower()}-dsn.algolia.net/1/indexes/{INDEX}/query",
        body,
        {
            "X-Algolia-Application-Id": A,
            "X-Algolia-API-Key": K,
            "Content-Type": "application/json",
            "Referer": "https://www.prada.com/",
            "Origin": "https://www.prada.com",
            "User-Agent": "Mozilla/5.0 Chrome/126",
        },
    )
    return json.load(urllib.request.urlopen(req))


def fetch_all(cat):
    hits, page, ts = [], 0, int(time.time())
    while True:
        d = query(cat, hits_per=100, page=page, ts=ts)
        hits.extend(d["hits"])
        if page + 1 >= d["nbPages"]:
            return {"nbHits": d["nbHits"], "facets": d.get("facets"), "hits": hits}
        page += 1


if __name__ == "__main__":
    for key, cat in CATEGORIES.items():
        data = fetch_all(cat)
        out = f"raw_{key}.json"
        json.dump(data, open(out, "w"), ensure_ascii=False)
        print(key, cat, len(data["hits"]), data["nbHits"], "->", out)
        if len(data["hits"]) != data["nbHits"]:
            print("  WARNING count mismatch", key)

    # Backwards-compatible aliases used by older build scripts
    import shutil
    shutil.copyfile("raw_women_bags.json", "raw_bags.json")
    shutil.copyfile("raw_women_rtw.json", "raw_rtw.json")
    shutil.copyfile("raw_women_bags.json", "raw.json")
    print("done")
