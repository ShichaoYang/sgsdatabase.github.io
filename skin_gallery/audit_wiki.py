"""Fetch complete public title and file indexes, then inspect their templates."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from wiki_client import SERVERS, WikiClient, save_json


def audit(server, out):
    api = WikiClient(server)
    root = out / server
    site = api.get(action="query", meta="siteinfo", siprop="statistics|extensions")
    save_json(root / "site.json", site)
    indexes = {}
    for namespace, name in ((0, "articles"), (10, "templates"), (14, "categories"), (828, "modules")):
        indexes[name] = api.listing("allpages", apnamespace=namespace, aplimit=500)
        print(f"{server}: {name}={len(indexes[name])}", flush=True)
        save_json(root / f"{name}.json", indexes[name])
    members = api.listing("categorymembers", cmtitle="Category:皮肤", cmlimit=500, cmprop="title|timestamp|type")
    save_json(root / "skin_category.json", members)
    files = api.listing("allimages", ailimit=500, aiprop="url|size|sha1|timestamp|mime")
    save_json(root / "files.json", files)
    print(f"{server}: files={len(files)}, skin category={len(members)}", flush=True)
    probes = [p["title"] for p in indexes["templates"] if any(x in p["title"] for x in ("皮肤", "武将"))]
    probes += ["皮肤", "武将", "武将图鉴", "势魏延", "威曹操", "曹操", "经典形象*曹操"]
    probes += [p["title"] for p in members[:3] if p.get("ns") == 0]
    save_json(root / "probes.json", api.pages(probes))
    print(f"{server}: audit complete ({api.requests} requests)", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(lambda code: audit(code, args.out), SERVERS))
