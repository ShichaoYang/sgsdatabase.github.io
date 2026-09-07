"""One command refresh: fresh indexes -> content -> normalized data -> static site."""
import argparse
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from audit_wiki import audit
from build_site import build_site
from catalogue import build
from collect_wiki import collect
from wiki_client import SERVERS, save_json
from validate_catalogue import validate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parents[1] / "outputs" / "skin_live_crawl" / "v2")
    parser.add_argument("--rebuild", type=Path, help="Rebuild one previously collected snapshot without making network requests")
    args = parser.parse_args()
    output = args.output.resolve()
    snapshot = args.rebuild or output.parent / "snapshots" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if not args.rebuild:
        save_json(snapshot / "manifest.json", {"startedAt": datetime.now(timezone.utc).isoformat(), "status": "collecting"})
        try:
            with ThreadPoolExecutor(max_workers=3) as pool:
                list(pool.map(lambda code: audit(code, snapshot), SERVERS))
            with ThreadPoolExecutor(max_workers=3) as pool:
                list(pool.map(lambda code: collect(code, snapshot), SERVERS))
        except Exception as exc:
            save_json(snapshot / "manifest.json", {"status": "incomplete", "error": str(exc)})
            raise
        save_json(snapshot / "manifest.json", {"finishedAt": datetime.now(timezone.utc).isoformat(), "status": "complete"})
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="gallery-build-", dir=output.parent) as temp:
        staging = Path(temp)
        report = build(snapshot, staging)
        if any(server["skippedCategoryPages"] for server in report["servers"]):
            raise RuntimeError("Unrecognized skin pages were found; inspect the snapshot before publishing")
        validate(staging / "skins.json")
        build_site(staging / "skins.json", staging)
        output.mkdir(parents=True, exist_ok=True)
        for source in staging.iterdir():
            target = output / source.name
            pending = target.with_suffix(target.suffix + ".tmp")
            shutil.copy2(source, pending)
            pending.replace(target)
    print(f"Site: {output / 'index.html'}; {report['uniqueSkins']} unique skins")


if __name__ == "__main__":
    main()
