"""Pictures for the image lane: openly licensed pictures, THINGSplus public-domain concept pictures.

The THINGS stimuli themselves may not be distributed or altered (things.stimuli LICENSE.txt), so
the page never shows them. THINGSplus (Stoinski et al. 2024) released one public-domain picture
per THINGS concept, "for any purpose without restriction" (`images_THINGSplus-CC0.zip` on
osf.io/jum2f). The lane shows that picture for the concept of each top image, labelled as an
illustration of the concept, not the stimulus.

Where the concept picture misses what the stimulus shows (often a face or body part), Lune
reviewed each ranked stimulus of that concept side by side with the CC0 pictures (2026-12-10):
analysis/pictures.tsv names the picture it gets, its own concept, a stand-in concept or none (a
text card). `picture_map` applies that table and fails on a ranked stimulus of a reviewed concept
that the table does not list, so no stimulus gets a picture nobody checked against it.

Then (2026-12-10) Lune reviewed openly licensed copies of THINGS images found by Martin Hebart
(analysis/open_pictures.tsv): where one is close to the stimulus, the card shows it, credited
(author, licence, source). It is shown whole, only scaled, since some licences forbid changes.

Each concept picture is cropped to a square (it already is one), resized to `size` px and saved
as WebP. Each open picture is scaled to fit `open_px` and saved as WebP.
"""

import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from PIL import Image, ImageOps

ZIP_DIR = "object_images_CC0"


def concept_names(zip_path):
    with zipfile.ZipFile(zip_path) as z:
        return {Path(n).stem for n in z.namelist() if n.startswith(ZIP_DIR) and n.endswith(".jpg")}


OPEN = "open:"
OPEN_COLUMNS = ["id", "concept", "file", "licence", "licence_url", "author", "source_page",
                "image_url"]


def _rows(path):
    return [line.split("\t") for line in Path(path).read_text().splitlines()
            if line and not line.startswith("#")]


def load_open(path):
    """analysis/open_pictures.tsv as {id: row dict}."""
    rows = _rows(path)
    if rows[0] != OPEN_COLUMNS:
        raise ValueError(f"{path}: header must be {OPEN_COLUMNS}, got {rows[0]}")
    out = {}
    for row in rows[1:]:
        d = dict(zip(OPEN_COLUMNS, (cell.strip() for cell in row)))
        if d["id"] in out:
            raise ValueError(f"{path}: {d['id']} listed twice")
        out[d["id"]] = d
    files = [d["file"] for d in out.values()]
    if len(set(files)) != len(files):
        raise ValueError(f"{path}: two rows share a file name")
    return out


def load_pictures(path):
    """analysis/pictures.tsv as {stimulus: concept, "open:<id>" or None for a text card}."""
    rows = _rows(path)
    if rows[0] != ["stimulus", "picture"]:
        raise ValueError(f"{path}: header must be 'stimulus<TAB>picture', got {rows[0]}")
    out = {}
    for row in rows[1:]:
        stimulus, picture = (cell.strip() for cell in row)
        if stimulus in out:
            raise ValueError(f"{path}: {stimulus} listed twice")
        out[stimulus] = None if picture == "-" else picture
    return out


def picture_map(images, annotations, reviewed, open_rows=None):
    """{image: concept or None} for the ranked `images`: the reviewed choice when the stimulus is
    listed, else its own concept; an unlisted stimulus of a reviewed concept is an error."""
    unknown = sorted(s for s in reviewed if s not in annotations)
    if unknown:
        raise ValueError(f"pictures.tsv lists unknown stimuli: {unknown[:5]}")
    missing = sorted(p for p in reviewed.values()
                     if p and p.startswith(OPEN) and p[len(OPEN):] not in (open_rows or {}))
    if missing:
        raise ValueError("pictures.tsv names open pictures not in open_pictures.tsv: "
                         f"{missing[:5]}")
    reviewed_concepts = {annotations[s]["category"] for s in reviewed}
    out, unreviewed = {}, []
    for image in sorted(images):
        concept = annotations[image]["category"]
        if image in reviewed:
            out[image] = reviewed[image]
        elif concept in reviewed_concepts:
            unreviewed.append(image)
        else:
            out[image] = concept
    if unreviewed:
        raise ValueError("ranked stimuli of reviewed concepts missing from pictures.tsv "
                         f"(review them and add rows): {unreviewed}")
    return out


def write_thumbs(zip_path, concepts, out_dir, size=96, quality=70):
    """data/concepts/<concept>.webp for each concept; return {concept: file name}."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files = {}
    with zipfile.ZipFile(zip_path) as z:
        names = {Path(n).stem: n for n in z.namelist()
                 if n.startswith(ZIP_DIR) and n.endswith(".jpg")}
        missing = sorted(set(concepts) - set(names))
        if missing:
            raise ValueError(f"no THINGSplus picture for {missing}")
        for concept in sorted(concepts):
            dest = out_dir / f"{concept}.webp"
            if not dest.exists():
                with z.open(names[concept]) as fh:
                    img = ImageOps.fit(Image.open(fh).convert("RGB"), (size, size),
                                       Image.LANCZOS)
                img.save(dest, "WEBP", quality=quality, method=6)
            files[concept] = dest.name
    return files


def _download(url, user_agent, tries=6):
    """GET `url`; on HTTP 429 (Wikimedia rate limit) wait and retry, longer each time."""
    req = urllib.request.Request(url, headers={"User-Agent": user_agent})
    for k in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
            time.sleep(0.5)  # stay under the rate limits
            return data
        except urllib.error.HTTPError as err:
            if err.code != 429 or k == tries - 1:
                raise
            time.sleep(10 * (k + 1))


def fetch_open(rows, src_dir, user_agent="things.dash picture fetch"):
    """Download each open picture to src_dir/<file>.jpg (skip those present); return the paths."""
    src_dir = Path(src_dir)
    src_dir.mkdir(parents=True, exist_ok=True)
    paths = {}
    for d in rows.values():
        dest = src_dir / f"{d['file']}.jpg"
        if not dest.is_file():
            data = _download(d["image_url"], user_agent)
            tmp = dest.with_suffix(".part")
            tmp.write_bytes(data)
            Image.open(tmp).verify()
            tmp.rename(dest)
        paths[d["id"]] = dest
    return paths


def write_open(rows, ids, src_dir, out_dir, size=128, quality=75):
    """data/open/<file>.webp for each open picture in `ids`, whole and scaled to fit `size` px;
    return {id: {file, concept, author, licence, licence_url, source}} for index.json."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    meta = {}
    for i in sorted(ids):
        d = rows[i]
        src = Path(src_dir) / f"{d['file']}.jpg"
        if not src.is_file():
            raise ValueError(f"{src} missing (run `invoke fetch-public`)")
        dest = out_dir / f"{d['file']}.webp"
        if not dest.exists():
            with Image.open(src) as img:
                img = ImageOps.contain(ImageOps.exif_transpose(img).convert("RGB"), (size, size),
                                       Image.LANCZOS)
            img.save(dest, "WEBP", quality=quality, method=6)
        meta[i] = {"file": dest.name, "concept": d["concept"],
                   "author": None if d["author"] == "-" else d["author"],
                   "licence": d["licence"], "licence_url": d["licence_url"],
                   "source": d["source_page"]}
    return meta
