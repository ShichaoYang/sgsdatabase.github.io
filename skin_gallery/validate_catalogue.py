"""Validate published identities and image provenance; old data is audit-only."""
import argparse
import json
from pathlib import Path
from urllib.parse import urlparse

from catalogue import canonical_general, load, text_key
from wiki_client import save_json


def validate(path, old=None):
    data = load(path)
    rows = data["skins"]
    assert data["schemaVersion"] == 2 and rows
    assert len({r["id"] for r in rows}) == len(rows), "Duplicate gallery IDs"
    assert len({(text_key(r["skinName"]), text_key(r["generalName"])) for r in rows}) == len(rows), "Duplicate skin identities"
    assert all(rows[i]["sortTimestamp"] >= rows[i+1]["sortTimestamp"] for i in range(len(rows)-1)), "Chronology is not descending"
    known = {s["generalName"] for r in rows for s in r["sources"]} | {r["generalName"] for r in rows}
    for row in rows:
        assert row["serverCodes"] == list(dict.fromkeys(s["serverCode"] for s in row["sources"]))
        assert row["skinName"] and row["generalName"]
        for source in row["sources"]:
            assert source["serverCode"] in {"sgs", "msgs", "sgsol"}
            assert urlparse(source["sourceUrl"]).hostname == "wiki.biligame.com"
            assert canonical_general(source["generalName"], known) == row["generalName"]
        for image in row["images"]:
            minimum = 64 if "经典形象" in image["fileName"] else 200
            assert image["width"] >= minimum and image["height"] >= minimum
            assert image["url"].startswith("https://patchwiki.biligame.com/")
            assert not any(word in image["fileName"] for word in ("点击上传", "头像", "占位"))
            assert set(image["serverCodes"]) <= set(row["serverCodes"])
        for artist in row["artists"]:
            assert not any(word in artist for word in ("台词", "{{", "配音")), (row["id"], artist)
    summary = {"skins": len(rows), "sourceRecords": sum(len(r["sources"]) for r in rows),
               "multiServer": sum(len(r["serverCodes"]) > 1 for r in rows),
               "threeServers": sum(len(r["serverCodes"]) == 3 for r in rows),
               "missingImages": sum(not r["images"] for r in rows)}
    if old:
        def key(s):
            skin, general = s["skinName"], s["generalName"]
            if skin == "经典形象" and general.startswith("界") and general[1:] in known:
                skin, general = "界限突破", general[1:]
            return (s["serverCode"], text_key(skin), canonical_general(general, known))
        before = {key(s) for s in load(old)}
        after = {key(s) for r in rows for s in r["sources"]}
        summary.update(previousSourceIdentities=len(before), addedSourceIdentities=len(after-before),
                       absentSourceIdentities=sorted(before-after), newSourceIdentities=sorted(after-before))
    save_json(Path(path).parent / "validation_report.json", summary)
    print(json.dumps({k:v for k,v in summary.items() if not isinstance(v,list)}, ensure_ascii=False))
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("data", type=Path)
    parser.add_argument("--compare", type=Path)
    args = parser.parse_args()
    validate(args.data, args.compare)
