"""Collect fresh structured properties and page content from an index snapshot."""
import argparse
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from wiki_client import SERVERS, WikiClient, save_json


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def semantic(api, condition):
    results = {}
    offset = 0
    fields = "|?皮肤名|?所属武将|?品质|?画师|?势力|?上线时间|?经典上线时间|?经典画师|?武将名|?武将版本"
    while True:
        data = api.get(action="ask", query=condition + fields + f"|limit=500|offset={offset}")
        results.update(data.get("query", {}).get("results", {}))
        new_offset = data.get("query-continue-offset")
        if new_offset is None:
            return results
        if int(new_offset) <= offset:
            raise RuntimeError("Semantic query continuation did not advance")
        offset = int(new_offset)


def collect(server, out):
    root = out / server
    api = WikiClient(server)
    discovery = {}
    for category in ("皮肤", "武将", "高清皮肤资源"):
        members = (read(root / "skin_category.json") if category == "皮肤" else
                   api.listing("categorymembers", cmtitle="Category:" + category,
                               cmlimit=500, cmprop="title|timestamp|type"))
        discovery["category:" + category] = members
    for template in ("皮肤", "初始皮肤", "武将", "界武将"):
        discovery["template:" + template] = api.listing("embeddedin", eititle="Template:" + template,
                                                       einamespace=0, eilimit=500)
    sem = {}
    for condition in ("[[分类:皮肤]]", "[[所属武将::+]][[品质::+]]", "[[分类:武将]]"):
        sem.update(semantic(api, condition))
    save_json(root / "semantic.json", sem)
    save_json(root / "discovery.json", discovery)
    titles = {p["title"] for items in discovery.values() for p in items if p.get("ns") in (0, 6)}
    titles.update(v["fulltext"] for v in sem.values() if v.get("namespace") == 0)
    # Inspect uncategorized skin-like titles, validating the actual template later.
    titles.update(p["title"] for p in read(root / "articles.json")
                  if "*" in p["title"] and not p["title"].startswith("战功*") and len(p["title"]) < 40)
    print(f"{server}: semantic={len(sem)}, candidates={len(titles)}", flush=True)
    save_json(root / "contents.json", api.pages(titles))
    print(f"{server}: collection complete ({api.requests} requests)", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(lambda code: collect(code, args.out), SERVERS))
