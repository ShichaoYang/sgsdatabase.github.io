"""Generate external-JSON and double-clickable editions from one web source."""
import argparse
import shutil
from pathlib import Path


def build_site(data, output):
    source = Path(__file__).parent / "web"
    output.mkdir(parents=True, exist_ok=True)
    for name in ("gallery.css", "gallery-model.js", "gallery.js"):
        shutil.copy2(source / name, output / name)
    html = (source / "index.html").read_text(encoding="utf-8")
    for name in ("index.html", "skin_gallery.html", "skins_gallery.html"):
        (output / name).write_text(html, encoding="utf-8")
    if data.resolve() != (output / "skins.json").resolve():
        shutil.copy2(data, output / "skins.json")
    embedded = data.read_text(encoding="utf-8").replace("</", "<\\/")
    standalone = html.replace('<link rel="stylesheet" href="gallery.css">', '<style>' + (source / "gallery.css").read_text(encoding="utf-8") + '</style>')
    for name in ("gallery-model.js", "gallery.js"):
        standalone = standalone.replace(f'<script src="{name}"></script>', '<script>' + (source / name).read_text(encoding="utf-8") + '</script>')
    standalone = standalone.replace('<script>', '<script type="application/json" id="embeddedData">' + embedded + '</script><script>', 1)
    (output / "skin_gallery_standalone.html").write_text(standalone, encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build_site(args.data, args.output)
