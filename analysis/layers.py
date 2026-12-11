"""Binary ROI masks -> one integer dseg per layer set, with per-ROI facts.

A layer set (the fLoc ROIs, the ranking voxels of each ROI) is drawn from one lossless
label sprite per view, so its masks are merged into one dseg: ROI k (in the order given) gets
value k + 1. Where masks overlap, the first ROI in that order keeps the voxel; the number of
voxels each ROI loses that way is recorded (`overlap_lost`).
"""

import nibabel
import numpy as np


def load_mask(path):
    img = nibabel.load(str(path))
    return np.asarray(img.dataobj) > 0, img


def merge_masks(masks, keys):
    """(dseg int16 array, [{key, nvox, nvox_shown, overlap_lost}]) of binary arrays `masks`
    (dict key -> bool array of one shape), in the priority order of `keys`."""
    shape = masks[keys[0]].shape
    dseg = np.zeros(shape, dtype=np.int16)
    facts = []
    for value, key in enumerate(keys, start=1):
        mask = masks[key]
        if mask.shape != shape:
            raise ValueError(f"{key}: shape {mask.shape}, expected {shape}")
        free = mask & (dseg == 0)
        dseg[free] = value
        nvox = int(mask.sum())
        facts.append({"key": key, "nvox": nvox, "nvox_shown": int(free.sum()),
                      "overlap_lost": nvox - int(free.sum())})
    return dseg, facts


def centroids_mm(dseg, affine, n):
    """A point inside each of the values 1..n, in world mm (None for an empty one): the voxel of
    its largest connected blob nearest that blob's centre of mass. ROIs are bilateral, so the
    plain centre of mass would fall between the hemispheres."""
    from scipy import ndimage

    out = []
    for value in range(1, n + 1):
        blobs, count = ndimage.label(dseg == value)
        if not count:
            out.append(None)
            continue
        sizes = np.bincount(blobs.ravel())[1:]
        vox = np.argwhere(blobs == 1 + int(np.argmax(sizes)))
        best = vox[np.argmin(((vox - vox.mean(axis=0)) ** 2).sum(axis=1))]
        mm = affine[:3, :3] @ best + affine[:3, 3]
        out.append([round(float(v), 1) for v in mm])
    return out


def build_layer(paths, keys):
    """(dseg Nifti1Image, facts with `centroid_mm`) of the masks at `paths` (dict key -> path)."""
    masks, ref = {}, None
    for key in keys:
        masks[key], img = load_mask(paths[key])
        if ref is None:
            ref = img
        elif not np.allclose(img.affine, ref.affine, atol=1e-3):
            raise ValueError(f"{paths[key]}: affine differs from {paths[keys[0]]}")
    dseg, facts = merge_masks(masks, keys)
    for fact, centroid in zip(facts, centroids_mm(dseg, ref.affine, len(keys)), strict=True):
        fact["centroid_mm"] = centroid
    return nibabel.Nifti1Image(dseg, ref.affine), facts


def select_voxels(roi_mask, noise_ceiling, nc_cutoff=50):
    """The voxels of an ROI used by the released ranking (things.glmsingle
    `rank_img_perVox.py`): up to `nc_cutoff` voxels with the highest noise ceilings in the ROI,
    as (bool vector, threshold). Inputs are vectors over the brain mask.

    As in the released script, the threshold is the `nc_cutoff`-th highest noise ceiling of the
    ROI (zeros outside it), and the voxels kept are those of the ROI at or above it."""
    roi = np.asarray(roi_mask, dtype=bool)
    nc = np.asarray(noise_ceiling, dtype=np.float64)
    cutoff = int(min(roi.sum(), nc_cutoff))
    thresh = np.sort(nc * roi)[-cutoff]
    return roi & (nc >= thresh), float(thresh)
