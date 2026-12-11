"""Assemble the static site and check it.

The site is `site/` (page, styles, scripts, font) plus `brainsprite.js` from the pinned
brainsprite package (as cndash's player does) plus the `data/` written by `run-entries`.
"""

import json
import re
import shutil
from pathlib import Path

from cndash.player.build import brainsprite_js_path, brainsprite_version
from PIL import Image

VIEWS = ("volume", "surface", "flat")


def assemble(src, out):
    """Copy `src` into `out` (keeping out/data), add brainsprite.js; return `out`."""
    src, out = Path(src), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for item in out.iterdir():
        if item.name == "data":
            continue
        shutil.rmtree(item) if item.is_dir() else item.unlink()
    for item in src.iterdir():
        if item.name.startswith("."):
            continue
        dest = out / item.name
        shutil.copytree(item, dest) if item.is_dir() else shutil.copyfile(item, dest)
    shutil.copyfile(brainsprite_js_path(), out / "brainsprite.js")
    (out / "build.json").write_text(json.dumps({"brainsprite": brainsprite_version()}) + "\n")
    return out


# Something the page would load from another origin (links to other sites are fine).
URL = re.compile(r"""src\s*=\s*["'](?:https?:)?//|url\(\s*["']?(?:https?:)?//|"""
                 r"""<link[^>]*href\s*=\s*["'](?:https?:)?//|"""
                 r"""(?:fetch|import)\s*\(\s*["'](?:https?:)?//|from\s+["'](?:https?:)?//""")


def entry_files(entry):
    """Every file an entry.json names (relative to its directory)."""
    files = []
    for view in entry["views"].values():
        files += [view["bg_file"], view["lookup_file"]]
        if view.get("hand"):
            files.append(view["hand"]["file"])
    for layer in entry["layers"]:
        files.extend(layer["files"].values())
    files.append(entry["noise_ceiling"]["file"])
    files.extend(m["file"] for m in entry["responses"]["maps"].values())
    return files


# A stimulus name: concept, underscore, two digits and a letter (dog_05s, acorn_01b).
STIMULUS = re.compile(r"_\d\d[a-z]$")


def check_concepts(site, index, thumb_px):
    """The concept pictures: one per concept named in the rankings, each a `thumb_px` square
    named after a concept, never after a stimulus (the THINGS photographs are not shipped)."""
    problems = []
    folder = site / "data" / "concepts"
    for path in sorted(site.rglob("*")):
        if path.is_file() and STIMULUS.search(path.stem) and path.parent.name != "maps":
            problems.append(f"{path.relative_to(site)} is named like a THINGS stimulus")
    for concept in index.get("concepts", []):
        path = folder / f"{concept}.webp"
        if not path.is_file():
            problems.append(f"concept picture {concept} missing")
            continue
        with Image.open(path) as img:
            if img.size != (thumb_px, thumb_px):
                problems.append(f"{path.name}: {img.size}, expected {thumb_px} px square")
    extra = {p.stem for p in folder.glob("*")} - set(index.get("concepts", []))
    if extra:
        problems.append(f"data/concepts holds pictures no ranking uses: {sorted(extra)[:5]}")
    return problems


def check_site(site_dir, max_bytes, thumb_px=96):
    """A list of problems (empty when the site is fine)."""
    site = Path(site_dir)
    problems = []
    if not (site / "index.html").is_file():
        return [f"{site}/index.html missing (run `invoke run-site`)"]
    if not (site / "brainsprite.js").is_file():
        problems.append("brainsprite.js missing")
    total = sum(p.stat().st_size for p in site.rglob("*") if p.is_file())
    if total > max_bytes:
        problems.append(f"site is {total / 1e6:.1f} MB, budget {max_bytes / 1e6:.1f} MB")
    for page in [*site.glob("*.html"), *site.glob("css/*.css"), *site.glob("js/*.js")]:
        if URL.search(page.read_text()):
            problems.append(f"{page.relative_to(site)} loads something from another origin")
    index_path = site / "data" / "index.json"
    if not index_path.is_file():
        return [*problems, "data/index.json missing (run `invoke run-entries`)"]
    index = json.loads(index_path.read_text())
    if not index["entries"]:
        problems.append("data/index.json lists no entry")
    concepts = set(index.get("concepts", []))
    pictures = index.get("pictures", {})
    for item in index["entries"]:
        folder = site / "data" / item["id"]
        entry = json.loads((folder / "entry.json").read_text())
        missing_views = [v for v in VIEWS if v not in entry["views"]]
        if missing_views:
            problems.append(f"{item['id']}: no {', '.join(missing_views)} view")
        for name in entry_files(entry):
            if not (folder / name).is_file():
                problems.append(f"{item['id']}: {name} missing")
        for key, r in entry["rankings"].items():
            for kind in ("best", "mean"):
                for t in r[kind]["top"]:
                    if t["image"] not in entry["responses"]["maps"]:
                        problems.append(f"{item['id']} {key}: no response map for {t['image']}")
                    pic = pictures.get(t["image"], "?")
                    if pic == "?":
                        problems.append(f"{item['id']} {key}: no picture choice for {t['image']}")
                    elif pic and pic.startswith("open:"):
                        if pic[5:] not in index.get("open", {}):
                            problems.append(f"{t['image']}: open picture {pic[5:]} not listed")
                    elif pic and pic not in concepts:
                        problems.append(f"{t['image']}: picture {pic} not listed")
    return problems + check_concepts(site, index, thumb_px) + check_open(site, index)


def check_open(site, index, max_px=256):
    """The open pictures: each listed one present, credited (licence and source), at most
    `max_px` a side, and no file in data/open that none uses."""
    problems = []
    folder = site / "data" / "open"
    listed = index.get("open", {})
    for i, m in listed.items():
        path = folder / m["file"]
        if not path.is_file():
            problems.append(f"open picture {m['file']} missing")
            continue
        if not (m.get("licence") and m.get("licence_url") and m.get("source")):
            problems.append(f"open picture {i}: licence or source missing")
        with Image.open(path) as img:
            if max(img.size) > max_px:
                problems.append(f"{path.name}: {img.size}, larger than {max_px} px")
    extra = {p.name for p in folder.glob("*")} - {m["file"] for m in listed.values()}
    if extra:
        problems.append(f"data/open holds pictures no ranking uses: {sorted(extra)[:5]}")
    return problems
