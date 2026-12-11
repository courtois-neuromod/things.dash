"""things.dash tasks: fetch the THINGS rankings, betas and anatomy, build the entries, assemble the
static site."""

import json
import shutil
import subprocess
from pathlib import Path

from invoke import task


def _cfg(c, key):
    return dict(c.config.get(key) or {})


def _entries(c, entry=None):
    if entry:
        return [e.strip().removeprefix("sub-") for e in str(entry).split(",") if e.strip()]
    return [str(e) for e in _cfg(c, "build").get("entries", [])]


def _datalad(args, cwd):
    return subprocess.run(["datalad", *args], cwd=cwd, capture_output=True, text=True)


@task(help={"entry": "Comma-separated subjects (01, 02, 03, 06; default: build.entries)."})
def fetch(c, entry=None):
    """
    Clone cneuromod.all at cneuromod.ref into source_data/, install the subdatasets, get the
    files of the selected subjects (each one's image betas are a 3.8 GB file); write MANIFEST.json.

    Stops with the list of files that could not be retrieved (needs CNeuroMod credentials).
    """
    from airoh.provenance import record_sources

    from analysis.sources import SUBDATASETS, fetch_list

    cfg = _cfg(c, "cneuromod")
    root = Path(cfg["dir"])
    if not (root / ".git").exists():
        print(f"📥 cloning {cfg['url']} into {root}")
        root.parent.mkdir(parents=True, exist_ok=True)
        c.run(f"datalad clone {cfg['url']} {root}")
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True,
                          text=True).stdout.strip()
    if not head.startswith(cfg["ref"]):
        c.run(f"git -C {root} checkout -q {cfg['ref']}")
    for sub in SUBDATASETS:
        if not (root / sub / ".git").exists():
            res = _datalad(["get", "-n", sub], root)
            if res.returncode:
                raise SystemExit(f"❌ cannot install {sub}:\n{res.stderr}")
    files = []
    for pattern in fetch_list(_entries(c, entry)):
        hits = sorted(root.glob(pattern)) if "*" in pattern else [root / pattern]
        if not hits:
            raise SystemExit(f"❌ no file matches {pattern}")
        files.extend(str(p.relative_to(root)) for p in hits)
    print(f"📥 datalad get: {len(files)} files")
    res = _datalad(["get", "-J", str(cfg.get("jobs", 4)), *files], root)
    missing = [f for f in files if not (root / f).exists()]
    if missing:
        Path(".fetch_failures.json").write_text(json.dumps(missing, indent=1))
        raise SystemExit(f"❌ {len(missing)} files could not be retrieved (CNeuroMod credentials?):"
                         f"\n  " + "\n  ".join(missing[:20]) + f"\n{res.stderr[-2000:]}")
    fetch_public(c)
    record_sources(c)


@task
def fetch_public(c):
    """
    Download the THINGSplus public-domain concept pictures (osf.io/jum2f,
    images_THINGSplus-CC0.zip, 1.2 GB) into source_data/thingsplus/, and the openly licensed
    pictures of thumbnails.open_table into thumbnails.open_dir. Files present are skipped.
    """
    import urllib.request

    from analysis.thumbs import fetch_open, load_open

    thumbs = _cfg(c, "thumbnails")
    dest = Path(thumbs["zip"])
    if dest.is_file():
        print(f"📥 {dest} already there")
    else:
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(".part")
        print(f"📥 {thumbs['url']} -> {dest}")
        urllib.request.urlretrieve(thumbs["url"], tmp)
        tmp.rename(dest)
    rows = load_open(thumbs["open_table"])
    paths = fetch_open(rows, thumbs["open_dir"])
    print(f"📥 {len(paths)} open pictures in {thumbs['open_dir']}")


@task(help={"entry": "Comma-separated subjects (01, 02, 03, 06; default: build.entries)."})
def run_entries(c, entry=None):
    """
    Build the data of each subject into site.dir/data/<id>/, then the pictures of the ranked
    images as thumbnails.pictures gives them (data/open/: openly licensed pictures; data/concepts/:
    THINGSplus concept pictures; or a text card), data/task.json (the Paradigm tab) and
    data/index.json.
    """
    from analysis.build import build_entry, entry_id, images_of, write_index
    from analysis.ranking import load_annotations
    from analysis.sources import ANNOTATIONS, resolve_tree, task_sources
    from analysis.task import task_json
    from analysis.thumbs import (
        OPEN,
        load_open,
        load_pictures,
        picture_map,
        write_open,
        write_thumbs,
    )

    build = _cfg(c, "build")
    root = Path(_cfg(c, "cneuromod")["dir"])
    data = Path(_cfg(c, "site")["dir"]) / "data"
    data.mkdir(parents=True, exist_ok=True)
    annotations = load_annotations(root / ANNOTATIONS)
    src = resolve_tree(root, task_sources())
    task_json(src["run"], src["sidecar"], data / "task.json")
    for e in _entries(c, entry):
        print(f"🧠 sub-{e}")
        build_entry(e, root, data, build, annotations)
    built = [e for e in _entries(c) if (data / entry_id(e) / "entry.json").is_file()]
    images = set()
    for e in built:
        images |= images_of(json.loads((data / entry_id(e) / "entry.json").read_text()))
    thumbs = _cfg(c, "thumbnails")
    rows = load_open(thumbs["open_table"])
    pictures = picture_map(images, annotations, load_pictures(thumbs["pictures"]), rows)
    concepts = {p for p in pictures.values() if p and not p.startswith(OPEN)}
    files = write_thumbs(thumbs["zip"], concepts, data / "concepts",
                         size=int(thumbs.get("size_px", 96)),
                         quality=int(thumbs.get("webp_quality", 70)))
    open_ids = {p[len(OPEN):] for p in pictures.values() if p and p.startswith(OPEN)}
    open_meta = write_open(rows, open_ids, thumbs["open_dir"], data / "open",
                           size=int(thumbs.get("open_px", 128)),
                           quality=int(thumbs.get("webp_quality", 70)))
    for folder, keep in ((data / "concepts", set(files.values())),
                         (data / "open", {m["file"] for m in open_meta.values()})):
        for stale in folder.glob("*.webp"):
            if stale.name not in keep:
                stale.unlink()
    write_index(data, built, pictures, open_meta)
    n_open = sum(1 for p in pictures.values() if p and p.startswith(OPEN))
    stand_ins = sum(p is not None and not p.startswith(OPEN) and p != annotations[i]["category"]
                    for i, p in pictures.items())
    cards = sum(p is None for p in pictures.values())
    print(f"✅ {len(built)} entries, {len(images)} ranked images: {n_open} with an open picture "
          f"({len(open_meta)} pictures), {len(files)} concept pictures ({stand_ins} images with a "
          f"stand-in), {cards} text cards, in {data}")


@task
def run_site(c):
    """
    Copy the page sources (site/) and brainsprite.js into site.dir, next to data/.
    """
    from analysis.site import assemble

    site = _cfg(c, "site")
    out = assemble(site["src"], site["dir"])
    print(f"✅ site in {out}")


@task(help={"entry": "Comma-separated entries (default: build.entries)."})
def run(c, entry=None):
    """
    Build everything: the entries, then the site, then the provenance record.
    """
    from airoh.provenance import record_run

    run_entries(c, entry)
    run_site(c)
    record_run(c, tasks="run-entries,run-site")


@task
def serve(c, port=None):
    """
    Serve site.dir over http (the label sprites must be read from the same origin).
    """
    site = _cfg(c, "site")
    port = int(port or site.get("port", 8000))
    print(f"🌐 http://localhost:{port}/")
    c.run(f"python -m analysis.serve {site['dir']} {port}", pty=True)


@task
def verify_site(c):
    """
    Check the built site: size budget, no external URLs in the page, every file named by
    every entry.json present, all three views per entry, a response map and a concept picture
    for every top image, and no picture named like a THINGS stimulus.
    """
    from analysis.site import check_site

    site = _cfg(c, "site")
    problems = check_site(site["dir"], int(site.get("max_bytes", 40_000_000)),
                          int(_cfg(c, "thumbnails").get("size_px", 96)))
    for p in problems:
        print(f"❌ {p}")
    if problems:
        raise SystemExit(1)
    print("✅ site checks passed")


@task
def clean(c):
    """
    Remove the built site (output_data/site). source_data/ is left alone.
    """
    out = Path(_cfg(c, "site")["dir"])
    if out.exists():
        shutil.rmtree(out)
        print(f"🧹 removed {out}")


@task(help={
    "skip": "Comma-separated check names to skip.",
    "strict": "Treat warnings as failures.",
})
def verify(c, skip=None, strict=False):
    """
    Check that the code, config, data and docs still agree, then check the built site.
    """
    from airoh.verify import verify as airoh_verify

    airoh_verify(c, skip=skip, strict=strict)
    verify_site(c)
