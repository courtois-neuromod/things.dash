"""Build the data of every subject (sub-01, 02, 03, 06) into the site's `data/` folder.

Per subject, in its T1w space: three backgrounds (volume `bg.webp`, `surf_bg.webp`,
`flat_bg.webp`); two ROI layer sets (the fLoc ROIs, and the voxels of each ROI used by the
ranking), one label picture per view; one lookup picture per view (pixel -> brain-mask voxel,
see `analysis/responses.py`); the noise-ceiling map and the response map of every top image as
vectors over the brain mask (`maps/`); the image rankings of each ROI. `entry.json` lists them.
`data/index.json` lists the entries and `data/concepts/` holds the concept pictures.
Read-only on `source_data/`.
"""

import json
from pathlib import Path

import h5py
import nibabel
import numpy as np
from brainsprite import save_label_sprite
from cndash.bundle.paths import atomic_output
from cndash.lanes.surface import parcel_centers, picture_volume, surface_sprite
from PIL import Image

from analysis import flat as flatmod
from analysis import ranking
from analysis import responses as resp
from analysis import surface as surfmod
from analysis import volume as volmod
from analysis.layers import centroids_mm, merge_masks, select_voxels
from analysis.sources import NO_FLOC, ROI_KEYS, ROIS, SUBJECTS, resolve_tree, subject_sources

ROI_COLORS = {"FFA": "#ef4444", "OFA": "#f59e0b", "pSTS": "#facc15",
              "PPA": "#22c55e", "OPA": "#14b8a6", "MPA": "#84cc16", "EBA": "#60a5fa"}
ROI_INFO = {key: {"name": name, "category": cat, "full_name": full}
            for key, name, cat, full in ROIS}
BG_WEBP_QUALITY = 85
RESPONSE_CLIP = 2.0
RESPONSE_FLOOR = 1.0
RESPONSE_FWHM_MM = 5.0
RESPONSE_MIN_CLUSTER = 10


def layer_about(sub):
    if sub in NO_FLOC:
        rois = ("sub-06 did not do fLoc: its ROIs are the voxels with the highest THINGS noise "
                "ceilings within each group parcel (floc/rois, stat-noiseCeil, 100 voxels).")
    else:
        rois = ("The fLoc ROIs used by the ranking: the unsmoothed fLoc ROIs (floc/rois "
                "task-derived, ratio 0.3).")
    return {
        "rois": ("fLoc ROIs", rois),
        "selected": ("Ranking voxels",
                     "Within each ROI, the (up to) 50 voxels with the highest THINGS noise "
                     "ceilings: the voxels the images are ranked in. The crosshair goes to the "
                     "one with the highest noise ceiling (the 'best voxel')."),
    }


def _save_gray(gray, path):
    with atomic_output(path) as tmp:
        Image.fromarray(gray, "L").save(tmp, format="WEBP", quality=BG_WEBP_QUALITY, method=6)


def _save_picture_labels(picture, path, n):
    """A label picture (0 = none, 1..n) as a lossless one-slice label sprite."""
    if picture.min() < 0 or picture.max() > n:
        raise ValueError(f"{path.name}: labels outside 0..{n}")
    with atomic_output(path) as tmp:
        save_label_sprite(picture_volume(picture.astype(np.int32), np.int32),
                          output_sprite=str(tmp), relabel=False)
    from cndash.bundle.format import unpack_labels

    back = unpack_labels(np.asarray(Image.open(path).convert("RGBA"))) + 1
    if not np.array_equal(back, picture):
        raise ValueError(f"{path.name} does not decode to the label picture")


def _picture_point(picture, value):
    """[y, z] (column, H - 1 - row) of the pixel of `picture == value` nearest their centroid,
    or None."""
    rows, cols = np.nonzero(picture == value)
    if not rows.size:
        return None
    k = int(np.argmin((rows - rows.mean()) ** 2 + (cols - cols.mean()) ** 2))
    return [int(cols[k]), int(picture.shape[0] - 1 - rows[k])]


def load_inputs(sub, root):
    """Everything read from source_data for one subject (the h5 stays open)."""
    src = resolve_tree(root, subject_sources(sub))
    h5 = h5py.File(src["image_betas"], "r")
    grid = resp.MaskGrid(np.array(h5["mask_array"]), np.array(h5["mask_affine"]))
    mask_img = nibabel.load(str(src["brain_mask"]))
    if not (np.array_equal(np.asarray(mask_img.dataobj) > 0, grid.mask)
            and np.allclose(mask_img.affine, grid.affine, atol=1e-3)):
        raise ValueError(f"sub-{sub}: the h5 mask differs from {src['brain_mask'].name}")
    nc_img = nibabel.load(str(src["noise_ceiling"]))
    rois = {}
    for key in ROI_KEYS:
        img = nibabel.load(str(src["rois"][key]))
        if img.shape[:3] != grid.mask.shape or not np.allclose(img.affine, grid.affine,
                                                               atol=1e-3):
            raise ValueError(f"{src['rois'][key].name}: not on the THINGS grid")
        rois[key] = np.asarray(img.dataobj) > 0
    return {"src": src, "h5": h5, "grid": grid, "rois": rois,
            "nc": grid.apply(np.nan_to_num(np.asarray(nc_img.dataobj, dtype=np.float64))),
            "labels": np.load(src["labels"]).astype(str)}


def build_entry(sub, root, out_dir, cfg, annotations, log=print):
    """Write data/sub-<sub>/ and return its entry.json content (with the concepts it needs)."""
    out = Path(out_dir) / entry_id(sub)
    (out / "maps").mkdir(parents=True, exist_ok=True)
    inp = load_inputs(sub, root)
    src, grid, h5 = inp["src"], inp["grid"], inp["h5"]
    hemis = surfmod.native_hemis(src)
    grid_img = nibabel.Nifti1Image(grid.mask.astype(np.int16), grid.affine)

    log(f"  sub-{sub}: volume background")
    views = {"volume": volmod.write_volume_background(volmod.load(src["t1"]), grid_img, out)}
    log(f"  sub-{sub}: surface montage")
    gray, sindex = surfmod.montage(hemis, dpi=int(cfg.get("surface_dpi", 150)))
    _save_gray(gray, out / "surf_bg.webp")
    views["surface"] = {"bg_file": "surf_bg.webp", **surfmod.view_block(gray, "fsnative")}
    log(f"  sub-{sub}: flat map")
    fp = flatmod.FlatPicture(hemis, int(cfg.get("flat_height_px", flatmod.FLAT_HEIGHT_PX)))
    _save_gray(fp.background({h: hemis[h].sulc for h in hemis}), out / "flat_bg.webp")
    views["flat"] = {"bg_file": "flat_bg.webp", "sprite": surface_sprite(*fp.shape),
                     "mesh": "fsnative"}
    # the regions of the flat map: the hand-drawn pycortex outlines, filled into a label picture
    outlines, size = flatmod.svg_outlines(src["overlays_svg"], list(ROI_KEYS))
    hand = None
    if outlines:
        lines = flatmod.outlines_to_pixels(outlines, size, fp.shape)
        keys = [k for k in ROI_KEYS if k in lines]
        hand = flatmod.outline_labels(lines, keys, fp.shape)
        _save_picture_labels(hand, out / "flat_labels_hand.png", len(keys))
        views["flat"]["hand"] = {
            "file": "flat_labels_hand.png",
            "about": "The ROIs as drawn by hand on this participant's flat map (anat/pycortex "
                     "overlays.svg). Click one to rank its images.",
            "rois": [{"key": k, **ROI_INFO[k], "color": ROI_COLORS[k], "flat_center": c}
                     for k, c in zip(keys, parcel_centers(hand, len(keys)))]}

    log(f"  sub-{sub}: lookups")
    lookups = {"volume": resp.write_lookup(grid.index, out / "lookup.webp"),
               "surface": resp.write_lookup(resp.face_index(grid, hemis)[sindex],
                                            out / "surf_lookup.webp"),
               "flat": resp.write_lookup(fp.labels(resp.vertex_index(grid, hemis)),
                                         out / "flat_lookup.webp")}
    for view, name in (("volume", "lookup.webp"), ("surface", "surf_lookup.webp"),
                       ("flat", "flat_lookup.webp")):
        views[view]["lookup_file"] = name

    # layer sets: the ROI masks, and the voxels each ranking uses
    selected, best = {}, {}
    for key in inp["src"]["ranking"]:
        sel, thresh = select_voxels(grid.apply(inp["rois"][key]), inp["nc"])
        released = np.load(src["ranking"][key]["noiseCeilings"])
        if sel.sum() != released.size or not np.allclose(inp["nc"][sel], released, atol=1e-4):
            raise ValueError(f"sub-{sub} {key}: rebuilt voxels differ from the released ones")
        selected[key] = grid.unmask(sel) > 0
        best[key] = int(np.flatnonzero(sel)[np.argmax(inp["nc"][sel])])
    sets = {"rois": inp["rois"], "selected": selected}
    layers = []
    flats = []
    for set_key, masks in sets.items():
        keys = [k for k in ROI_KEYS if k in masks]
        dseg, facts = merge_masks(masks, keys)
        centers = centroids_mm(dseg, grid.affine, len(keys))
        log(f"  sub-{sub}: layer {set_key}")
        volmod.write_label_png(nibabel.Nifti1Image(dseg, grid.affine),
                               out / f"labels_{set_key}.png", len(keys))
        vertex = surfmod.project(nibabel.Nifti1Image(dseg, grid.affine), hemis, "label")
        surf = np.where(sindex > 0, surfmod.face_values(vertex, hemis, "label")[sindex], 0)
        _save_picture_labels(surf, out / f"surf_labels_{set_key}.png", len(keys))
        flat = fp.labels(vertex)
        flats.append(flat)
        _save_picture_labels(flat, out / f"flat_labels_{set_key}.png", len(keys))
        s_centers, f_centers = parcel_centers(surf, len(keys)), parcel_centers(flat, len(keys))
        rois = []
        for i, fact in enumerate(facts):
            roi = {**fact, **ROI_INFO[fact["key"]], "color": ROI_COLORS[fact["key"]],
                   "centroid_mm": centers[i], "surface_center": s_centers[i],
                   "flat_center": f_centers[i]}
            if set_key == "selected":
                b = best[fact["key"]]
                ijk = np.argwhere(grid.index == b + 1)[0]
                roi["centroid_mm"] = [round(float(v), 1)
                                      for v in grid.affine[:3, :3] @ ijk + grid.affine[:3, 3]]
                roi["surface_center"] = (_picture_point(lookups["surface"], b + 1)
                                         or s_centers[i])
                roi["flat_center"] = _picture_point(lookups["flat"], b + 1) or f_centers[i]
            rois.append(roi)
        label, about = layer_about(sub)[set_key]
        layers.append({"key": set_key, "label": label, "about": about,
                       "files": {"volume": f"labels_{set_key}.png",
                                 "surface": f"surf_labels_{set_key}.png",
                                 "flat": f"flat_labels_{set_key}.png"},
                       "rois": rois})
    # the viewer opens the flat map on the occipito-temporal cortex: every ROI of every layer set
    zoom = flatmod.zoom_window(flats + ([hand] if hand is not None else []),
                               int(cfg.get("flat_zoom_margin_px", 24)))
    if zoom is not None:
        views["flat"]["zoom"] = zoom

    log(f"  sub-{sub}: noise ceiling")
    nc_clip = float(np.ceil(np.percentile(inp["nc"][inp["nc"] > 0], 99.9)))
    resp.write_vector(volmod.quantize(inp["nc"], nc_clip, 0.0), out / "maps" / "noise_ceiling.webp")
    noise_ceiling = {"file": "maps/noise_ceiling.webp", "clip": nc_clip, "floor": 0.0,
                     "unit": "%", "label": "Noise ceiling"}

    log(f"  sub-{sub}: rankings")
    rankings, images = {}, set()
    for key, files in src["ranking"].items():
        r = ranking.rank_roi(inp["labels"], np.load(files["betas"]),
                             np.load(files["noiseCeilings"]), annotations,
                             top_n=int(cfg.get("top_n", ranking.TOP_N)))
        rankings[key] = r
        for kind in ranking.RANKINGS:
            images.update(t["image"] for t in r[kind]["top"])

    clip = float(cfg.get("response_clip", RESPONSE_CLIP))
    floor = float(cfg.get("response_floor", RESPONSE_FLOOR))
    fwhm = float(cfg.get("response_fwhm_mm", RESPONSE_FWHM_MM))
    min_cluster = int(cfg.get("response_min_cluster", RESPONSE_MIN_CLUSTER))
    smooth = resp.smoother(grid, fwhm)

    def betas(image):
        vec = np.nan_to_num(np.array(h5[image]["betas"], dtype=np.float64))
        if vec.size != grid.n:
            raise ValueError(f"sub-{sub} {image}: {vec.size} betas, mask has {grid.n}")
        return vec

    # smoothing shrinks the z-scores: z-score each voxel again, over every image of the h5
    everything = sorted(k for k in h5 if isinstance(h5[k], h5py.Group) and "betas" in h5[k])
    log(f"  sub-{sub}: smoothing ({fwhm:g} mm), voxel sd over {len(everything)} images")
    mean, sd = resp.voxel_stats((smooth(betas(k)) for k in everything), grid.n)
    log(f"  sub-{sub}: {len(images)} response maps")
    maps = {}
    for image in sorted(images):
        g = h5[image]
        vec = resp.standardize(smooth(betas(image)), mean, sd)
        vec = resp.drop_small_clusters(vec, grid, floor, min_cluster)
        resp.write_vector(volmod.quantize(vec, clip, floor), out / "maps" / f"{image}.webp")
        maps[image] = {"file": f"maps/{image}.webp",
                       "num_reps": int(np.array(g["num_reps"])[0])}
    h5.close()

    content = {"id": entry_id(sub), "label": entry_label(sub), "space": "T1w",
               "no_floc": sub in NO_FLOC, "n_voxels": grid.n,
               "vector_width": resp.VECTOR_WIDTH,
               "views": views, "layers": layers, "noise_ceiling": noise_ceiling,
               "responses": {"clip": clip, "floor": floor, "fwhm_mm": fwhm,
                             "min_cluster": min_cluster, "maps": maps},
               "rankings": rankings,
               "missing_rankings": [k for k in ROI_KEYS if k not in rankings]}
    (out / "entry.json").write_text(json.dumps(content, separators=(",", ":")) + "\n")
    return content


def entry_id(sub):
    return f"sub-{sub}"


def entry_label(sub):
    return f"sub-{sub}"


def images_of(entry):
    return {t["image"] for r in entry["rankings"].values() for kind in ranking.RANKINGS
            for t in r[kind]["top"]}


def write_index(out_dir, entries, pictures, open_meta=None):
    """index.json: the entries; `pictures` {image: concept picture, "open:<id>" or null (text
    card)} for every ranked image; `concepts` the pictures in data/concepts/; `open` {id: file in
    data/open/, concept, author, licence, licence_url, source}."""
    index = {"entries": [{"id": entry_id(e), "label": entry_label(e)} for e in entries],
             "concepts": sorted({c for c in pictures.values() if c and not c.startswith("open:")}),
             "pictures": dict(sorted(pictures.items())),
             "open": dict(sorted((open_meta or {}).items()))}
    (Path(out_dir) / "index.json").write_text(json.dumps(index, indent=1) + "\n")
    return index


__all__ = ["SUBJECTS", "build_entry", "write_index", "images_of"]
