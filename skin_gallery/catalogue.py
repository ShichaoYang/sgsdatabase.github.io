"""Build a provenance-preserving skin catalogue from a single fresh wiki snapshot."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).parent / "vendor"))
import mwparserfromhell

from wiki_client import SERVERS, save_json

DEFAULT_NAMES = {"经典形象", "国战形象", "界限突破"}
PREFIXES = ("手杀", "新杀", "OL", "SP", "界", "谋", "势", "威", "星", "乐", "族", "武", "骥", "龙", "新", "旧")
BAD_IMAGE = re.compile(r"头像|点击上传|上传图片|占位|暂无|placeholder|noimage|图标|按钮|表情|动态|出场|待机|攻击|受击|阵亡|局内形象", re.I)
IMAGE_EXT = re.compile(r"\.(png|jpe?g|webp)$", re.I)
QUALITY_RANK = {q: i for i, q in enumerate(["未知", "默认", "原画", "绝版", "普通", "精良", "稀有", "史诗", "传说", "限定", "典藏", "至尊"])}


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def clean(value):
    value = str(value or "")
    value = str(mwparserfromhell.parse(value).strip_code()).strip()
    return re.sub(r"\s+", " ", value)


def text_key(value):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", value)).casefold()


def canonical_general(name, known):
    result = unicodedata.normalize("NFKC", name).strip()
    while not result.startswith(("神", "魔")):
        shortened = next((result[len(p):] for p in PREFIXES
                          if result.startswith(p) and result[len(p):] in known), None)
        if not shortened:
            break
        result = shortened
    return result


def fields(raw):
    code = mwparserfromhell.parse(raw)
    result = {}
    templates = set()
    for template in code.filter_templates():
        name = clean(template.name).removeprefix("模板:")
        if name.startswith("皮肤/") and (template.has("皮肤名") or template.has("所属武将")):
            name = "皮肤"
        templates.add(name)
        if name not in ("皮肤", "初始皮肤", "武将", "界武将"):
            continue
        for param in template.params:
            key = clean(param.name)
            value = clean(param.value)
            if value and not re.search(r"\{\{|\}\}|#(?:var|show|explode)", value):
                result.setdefault(key, value)
    return result, templates


def semantic_field(semantic, field):
    for value in semantic.get("printouts", {}).get(field, []):
        if isinstance(value, dict):
            if "timestamp" in value:
                return datetime.fromtimestamp(int(value["timestamp"]), timezone.utc).isoformat()
            value = value.get("fulltext", "")
        value = clean(value)
        if value:
            return value
    return ""


def date_value(value):
    match = re.search(r"\b(20\d{2})[-/.年](\d{1,2})[-/.月](\d{1,2})", value or "")
    if not match:
        return ""
    try:
        return datetime(*map(int, match.groups()), tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")
    except ValueError:
        return ""


def source_url(server, title):
    return f"https://wiki.biligame.com/{server}/" + quote(title.replace(" ", "_"), safe="/*()")


def valid_image(file):
    return bool(IMAGE_EXT.search(file["name"]) and not BAD_IMAGE.search(file["name"])
                and min(file.get("width", 0), file.get("height", 0)) >= (64 if "经典形象" in file["name"] else 200)
                and file.get("url", "").startswith("https://"))


def file_identity(name, known, lookup=None):
    stem = unicodedata.normalize("NFKC", IMAGE_EXT.sub("", name))
    stem = stem.replace("-旧经典形象", "-经典形象-旧版")
    if lookup is None:
        lookup = {unicodedata.normalize("NFKC", n): n for n in known}
    if "-经典形象" in stem:
        before, after = stem.split("-经典形象", 1)
        after = after.strip("-_()")
        if after in ("大图",) or after.isdigit():
            after = ""
        parts = re.split(r"-(?![^()]*\))", before, maxsplit=1)
        segments = before.split("-")
        if segments[0] not in lookup and len(segments) > 1 and segments[1] in lookup:
            return segments[0], lookup[segments[1]], False
        general = parts[0]
        bracket = re.search(r"\(([^)]+)\)$", general)
        bracket_variant = ""
        if general not in lookup and bracket and general[:bracket.start()] in lookup:
            bracket_variant = bracket.group(1)
            general = general[:bracket.start()]
        variant = "-".join(filter(None, [parts[1] if len(parts) == 2 else "", bracket_variant, after]))
        if general not in lookup:
            return None
        general = lookup[general]
        skin = {"国战": "国战形象", "界限突破": "界限突破"}.get(variant, "经典形象" + (f"（{variant}）" if variant else ""))
        if general.startswith("界") and general[1:] in known and not variant:
            return "界限突破", general[1:], True
        return skin, general, True
    stem = re.sub(r"-(?:静态|大图|完整)(?:\([^)]*\))?(?:[-_]?\d+)?(?:-完整版)?$", "", stem)
    first, _, remainder = stem.partition("-")
    if re.match(r"(?:爆料|冬至|节气|未命名)皮肤", remainder) and 1 < len(first) <= 12:
        return remainder, lookup.get(first, first), False
    # Full identifiers are required: never select a random image just because it is on the page.
    for separator in re.finditer(r"[-*]", stem):
        candidate = stem[separator.end():]
        forms = [candidate, re.sub(r"\([^)]*\)$", "", candidate),
                 re.sub(r"-(?:[^-]{0,10}形态|觉醒前|觉醒后|至臻|剑|双戟|弓|槊|短刀|长剑)$", "", candidate)]
        general = next((lookup[form] for form in forms if form in lookup), None)
        if general:
            skin = stem[:separator.start()]
            if skin and len(skin) <= 32:
                return skin, general, False
    return None


def image_record(server, file):
    return {"url": file["url"], "fileName": file["name"], "width": file["width"],
            "height": file["height"], "sha1": file.get("sha1", ""),
            "uploadedAt": file.get("timestamp", ""), "serverCode": server,
            "sourceUrl": source_url(server, "文件:" + file["name"])}


def build_server(server, root, global_known):
    snapshot = load(root / "contents.json")
    pages, aliases = snapshot["pages"], snapshot["aliases"]
    semantics = load(root / "semantic.json")
    category = {x["title"]: x for x in load(root / "skin_category.json") if x.get("ns") == 0}
    parsed = {name: fields(page.get("raw", "")) for name, page in pages.items()}
    generals = {name: info[0] for name, info in parsed.items()
                if ("武将" in info[1] or "界武将" in info[1])
                and (not info[0].get("武将名") or text_key(info[0]["武将名"]) == text_key(name))
                and not re.search(r"只是一个.*?页面|不是真的武将|不是武将", " ".join(info[0].get(f, "") for f in ("经典获取方式", "国战获取方式")))}
    known = global_known | set(generals)
    known.update(name for name, target in aliases.items() if target in known)
    for file in load(root / "files.json"):
        if valid_image(file) and "-经典形象" in file["name"]:
            before = file["name"].split("-经典形象", 1)[0]
            if "-" not in before and not re.search(r"[（(]", before):
                known.add(before)
    for name, (data, templates) in parsed.items():
        if "皮肤" in templates or "初始皮肤" in templates:
            name_part = name.split("*", 1)[1] if "*" in name else ""
            known.add(data.get("所属武将") or name_part)
    known.discard("")
    files = [f for f in load(root / "files.json") if valid_image(f)]
    identities = defaultdict(list)
    unassigned = []
    known_lookup = {unicodedata.normalize("NFKC", name): name for name in known}
    for file in files:
        identity = file_identity(file["name"], known, known_lookup)
        if identity:
            skin, general, default = identity
            identities[(text_key(skin), canonical_general(general, known), default)].append((identity, file))
        elif "静态" in file["name"] or "经典形象" in file["name"]:
            unassigned.append(file["name"])
    used_files = set()
    rows = []
    skipped = []
    for title, page in pages.items():
        data, templates = parsed[title]
        if not (templates & {"皮肤", "初始皮肤"}):
            if title in category:
                skipped.append(title)
            continue
        parts = title.split("*", 1)
        skin = data.get("皮肤名") or (parts[0] if len(parts) == 2 else "")
        general = data.get("所属武将") or data.get("武将") or (parts[1] if len(parts) == 2 else "")
        if not skin or not general:
            skipped.append(title)
            continue
        default = "初始皮肤" in templates or skin in DEFAULT_NAMES
        source_general = general
        if default and skin == "经典形象" and general.startswith("界") and general[1:] in known:
            skin, general = "界限突破", general[1:]
        semantic = semantics.get(title, {})
        metadata = generals.get(source_general, generals.get(aliases.get(source_general, ""), {}))
        classic_prefix = {"经典形象": "经典", "国战形象": "国战", "界限突破": "界限"}.get(skin, "经典")
        if source_general != general:
            classic_prefix = "经典"
        artist = data.get("画师") or semantic_field(semantic, "画师") or (metadata.get(classic_prefix + "形象画师", "") if default else "")
        if len(artist) > 60 or re.search(r"台词|配音|\{\{|[|]", artist):
            artist = ""
        quality = data.get("品质") or semantic_field(semantic, "品质") or ("默认" if default else "未知")
        if quality not in QUALITY_RANK:
            quality = "默认" if default else "未知"
        release = date_value(data.get("上线时间") or semantic_field(semantic, "上线时间"))
        if default and not release:
            release = date_value(metadata.get(classic_prefix + "上线时间", ""))
        identity = (text_key(skin), canonical_general(general, known), default)
        matches = identities.get(identity, [])
        if len(parts) == 2 and text_key(parts[0]) != text_key(skin):
            matches = matches + identities.get((text_key(parts[0]), canonical_general(general, known), default), [])
        exact_matches = [(ident, file) for ident, file in matches if ident[1] == general]
        observed = [(ident, file) for ident, file in matches if "文件:" + file["name"] in page.get("images", [])]
        matches = observed or exact_matches
        images = [image_record(server, file) for _, file in matches]
        used_files.update(f["name"] for _, f in matches)
        rows.append({"serverCode": server, "pageName": title, "skinName": skin, "generalName": source_general,
                     "canonicalGeneral": canonical_general(general, known), "quality": quality, "artist": artist,
                     "faction": metadata.get("势力") or semantic_field(semantic, "势力"),
                     "isDefaultSkin": default, "images": images, "sourceUrl": source_url(server, title),
                     "releaseDate": release, "categoryTimestamp": category.get(title, {}).get("timestamp", ""),
                     "revisionTimestamp": page.get("timestamp", ""), "revisionId": page.get("revision"),
                     "discovery": "skin-category" if title in category else "template-or-properties"})
    leftovers = defaultdict(list)
    for matches in identities.values():
        for identity, file in matches:
            if file["name"] not in used_files:
                leftovers[identity].append((identity, file))
    for (skin, general, default), remaining in leftovers.items():
        canonical = canonical_general(general, known)
        metadata = generals.get(general, {})
        source_general = general
        variant = "经典"
        if skin == "国战形象":
            variant = "国战"
        elif skin == "界限突破":
            variant = "界限"
            if "界" + general in generals and any(f["name"].startswith("界" + general + "-") for _, f in remaining):
                source_general = "界" + general
                metadata = generals[source_general]
                variant = "经典"
        elif "（" in skin:
            variant = skin.split("（", 1)[1].rstrip("）").replace("形态", "")
        images = [image_record(server, f) for _, f in remaining]
        general_page = pages.get(source_general, {})
        page_backed = default and source_general in generals
        rows.append({"serverCode": server, "pageName": source_general if page_backed else "文件:" + remaining[0][1]["name"],
                     "skinName": skin, "generalName": source_general, "canonicalGeneral": canonical,
                     "quality": "默认" if default else "未知", "artist": metadata.get(variant + "形象画师", "") if default else "",
                     "faction": metadata.get("势力", ""), "isDefaultSkin": default, "images": images,
                     "sourceUrl": source_url(server, source_general) if page_backed else images[0]["sourceUrl"],
                     "releaseDate": date_value(metadata.get(variant + "上线时间", "")) if default else "",
                     "categoryTimestamp": "", "revisionTimestamp": general_page.get("timestamp", ""),
                     "revisionId": general_page.get("revision"),
                     "discovery": "general-page" if page_backed else "file-index"})
        used_files.update(f["name"] for _, f in remaining)
    # Keep actual general pages with absent artwork visible and auditable.
    covered = {r["generalName"] for r in rows if r["isDefaultSkin"]}
    covered.update("界" + r["canonicalGeneral"] for r in rows if r["skinName"] == "界限突破" and r["images"])
    for general, metadata in generals.items():
        if general in covered or "界武将" in parsed[general][1]:
            continue
        rows.append({"serverCode": server, "pageName": general, "skinName": "经典形象", "generalName": general,
                     "canonicalGeneral": canonical_general(general, known), "quality": "默认",
                     "artist": metadata.get("经典形象画师", ""), "faction": metadata.get("势力", ""),
                     "isDefaultSkin": True, "images": [], "sourceUrl": source_url(server, general),
                     "releaseDate": date_value(metadata.get("经典上线时间", "")), "categoryTimestamp": "",
                     "revisionTimestamp": pages[general].get("timestamp", ""), "revisionId": pages[general].get("revision"),
                     "discovery": "general-page"})
    report = {"server": server, "articles": len(load(root / "articles.json")),
              "fileIndex": len(load(root / "files.json")), "skinCategory": len(category), "generalPages": len(generals),
              "records": len(rows), "discovery": dict(Counter(r["discovery"] for r in rows)),
              "skippedCategoryPages": skipped, "unassignedArtFiles": unassigned,
              "missingImage": [{"page": r["pageName"], "sourceUrl": r["sourceUrl"]} for r in rows if not r["images"]]}
    return rows, report


def merge_records(records):
    groups = defaultdict(list)
    for row in records:
        key = (text_key(row["canonicalGeneral"]), text_key(row["skinName"]))
        groups[key].append(row)
    result = []
    for key, sources in groups.items():
        sources.sort(key=lambda r: (list(SERVERS).index(r["serverCode"]), r["pageName"]))
        image_groups = {}
        for source in sources:
            for image in source["images"]:
                ident = image.get("sha1") or image["url"]
                merged = image_groups.setdefault(ident, {**image, "serverCodes": [], "sourceUrls": [], "sourceKeys": []})
                source_key = source["serverCode"] + ":" + source["pageName"]
                if source_key not in merged["sourceKeys"]:
                    merged["sourceKeys"].append(source_key)
                if image["serverCode"] not in merged["serverCodes"]:
                    merged["serverCodes"].append(image["serverCode"])
                if image["sourceUrl"] not in merged["sourceUrls"]:
                    merged["sourceUrls"].append(image["sourceUrl"])
        images = sorted(image_groups.values(), key=lambda im: (-(im["width"] * im["height"]), im["fileName"]))
        # First release of the skin, with first known upload as an explicitly labelled fallback.
        dates = sorted(s["releaseDate"] for s in sources if s["releaseDate"])
        uploads = sorted(i["uploadedAt"] for i in images if i["uploadedAt"])
        timestamp = dates[0] if dates else (uploads[0] if uploads else "")
        server_codes = sorted({s["serverCode"] for s in sources}, key=list(SERVERS).index)
        result.append({"id": hashlib.sha256("|".join(key).encode()).hexdigest()[:16],
                       "skinName": sources[0]["skinName"], "generalName": sources[0]["canonicalGeneral"],
                       "generalNames": sorted({s["generalName"] for s in sources}),
                       "serverCodes": server_codes, "servers": [SERVERS[s] for s in server_codes],
                       "qualities": sorted({s["quality"] for s in sources}, key=lambda q: -QUALITY_RANK.get(q, 0)),
                       "artists": sorted({s["artist"] for s in sources if s["artist"]}),
                       "factions": sorted({s["faction"] for s in sources if s["faction"]}),
                       "isDefaultSkin": any(s["isDefaultSkin"] for s in sources),
                       "images": images, "imageUrls": [i["url"] for i in images],
                       "sources": [{k: v for k, v in s.items() if k != "images"} for s in sources],
                       "sortTimestamp": timestamp, "dateBasis": "release" if dates else ("upload" if uploads else "unknown")})
    return sorted(result, key=lambda row: (row["sortTimestamp"], row["id"]), reverse=True)


def build(snapshot, output):
    known = set()
    for server in SERVERS:
        pages = load(snapshot / server / "contents.json")["pages"]
        for title, page in pages.items():
            if re.search(r"\{\{\s*(?:武将|界武将)\s*[|}\n]", page.get("raw", "")):
                known.add(title)
    records, reports = [], []
    for server in SERVERS:
        server_rows, report = build_server(server, snapshot / server, known)
        records.extend(server_rows)
        reports.append(report)
        print(f"{server}: {len(server_rows)} records, {len(report['missingImage'])} without static artwork", flush=True)
    artist_names = {}
    for row in records:
        original = row["artist"]
        normalized = unicodedata.normalize("NFKC", original).strip()
        normalized = normalized.replace("_", "-")
        if "*" in normalized or normalized in {"未知", "敬请期待", "暂未公开画师", "暂无"}:
            normalized = ""
        key = normalized.casefold()
        row["artist"] = artist_names.setdefault(key, normalized)
        if row["artist"] != original:
            row["artistOriginal"] = original
    merged = merge_records(records)
    report = {"generatedAt": datetime.now(timezone.utc).isoformat(), "snapshot": snapshot.name,
              "sourceRecords": len(records), "uniqueSkins": len(merged),
              "multiServerSkins": sum(len(r["serverCodes"]) > 1 for r in merged),
              "withoutImages": sum(not r["images"] for r in merged), "servers": reports}
    save_json(output / "skins.json", {"schemaVersion": 2, "generatedAt": report["generatedAt"], "skins": merged}, compact=True)
    save_json(output / "source_records.json", records)
    save_json(output / "coverage_report.json", report)
    print(json.dumps({k: v for k, v in report.items() if k != "servers"}, ensure_ascii=False), flush=True)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build(args.snapshot, args.output)
