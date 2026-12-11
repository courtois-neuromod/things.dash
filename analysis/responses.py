"""Whole-brain maps over the GLMsingle brain mask: one small file per map, painted in the browser.

Every map of an entry (the noise ceiling, the response to each top image) is a vector over the
voxels of the unionNonNaN brain mask, in the mask's C order (the order of the `betas` in the
imageBetas h5). It is stored as value codes (one byte per voxel, as `volume.quantize`) laid out
row by row in a greyscale picture `VECTOR_WIDTH` wide, padded with 0. Pictures are lossless WebP
(about 40% smaller than PNG here), checked to decode back.

Each view has one lookup picture (lossless WebP RGB, R + 256 G + 65536 B = voxel index + 1,
0 = no voxel), in that view's overlay layout: the brainsprite sprite for the volume, the picture
itself for the surface montage and the flat map. The browser gathers a map's codes through the
lookup of the view on screen, so a new image costs one vector, whatever the view.

Surface and flat pixels take the voxel at mid-depth of the cortex: the midpoint between the
smoothwm and pial positions of each vertex (surface: mean of the face's three vertices; flat:
the pixel's nearest vertex), rounded to the nearest voxel of the grid. A pixel whose voxel is
outside the mask gets 0.
"""

import numpy as np
from cndash.bundle.paths import atomic_output
from cndash.bundle.sprite_layout import volume_to_sprite
from PIL import Image

from analysis.surface import HEMIS

VECTOR_WIDTH = 1024


class MaskGrid:
    """The brain mask of an entry: its voxels in C order, and voxel <-> index."""

    def __init__(self, mask, affine):
        self.mask = np.asarray(mask) > 0
        self.affine = np.asarray(affine, dtype=np.float64)
        self.n = int(self.mask.sum())
        self.index = np.zeros(self.mask.shape, dtype=np.int64)  # voxel index + 1, 0 outside
        self.index[self.mask] = np.arange(1, self.n + 1)

    def unmask(self, vector, fill=0.0):
        out = np.full(self.mask.shape, fill, dtype=np.float64)
        out[self.mask] = vector
        return out

    def apply(self, volume):
        return np.asarray(volume)[self.mask]

    def index_at_mm(self, xyz):
        """Voxel index + 1 (0 outside the grid or the mask) of world points (N, 3)."""
        inv = np.linalg.inv(self.affine)
        ijk = np.rint(xyz @ inv[:3, :3].T + inv[:3, 3]).astype(np.int64)
        ok = np.all((ijk >= 0) & (ijk < np.array(self.mask.shape)), axis=1)
        out = np.zeros(len(xyz), dtype=np.int64)
        out[ok] = self.index[tuple(ijk[ok].T)]
        return out


def mid_depth(hemi):
    return (hemi.inner[0] + hemi.outer[0]) / 2


def vertex_index(grid, hemis):
    """{hemi: voxel index + 1 of each vertex at mid-depth}."""
    return {h: grid.index_at_mm(mid_depth(hemis[h])) for h in HEMIS}


def face_index(grid, hemis):
    """Global per-face voxel index + 1 (entry 0 = background), in the face numbering of
    `surface.face_offsets`: the voxel at the centroid of the face's mid-depth vertices."""
    parts = [np.zeros(1, dtype=np.int64)]
    for h in HEMIS:
        mid = mid_depth(hemis[h])
        parts.append(grid.index_at_mm(mid[hemis[h].inflated[1]].mean(axis=1)))
    return np.concatenate(parts)


def encode_rgb(values):
    """int picture (< 2**24) -> uint8 RGB picture of R + 256 G + 65536 B."""
    v = np.asarray(values, dtype=np.int64)
    if v.min() < 0 or v.max() >= 1 << 24:
        raise ValueError("lookup values outside 0..2**24")
    return np.stack([v & 255, (v >> 8) & 255, (v >> 16) & 255], axis=-1).astype(np.uint8)


def decode_rgb(rgb):
    rgb = np.asarray(rgb).astype(np.int64)
    return rgb[..., 0] + (rgb[..., 1] << 8) + (rgb[..., 2] << 16)


def _save_lossless(image, path):
    with atomic_output(path) as tmp:
        image.save(tmp, format="WEBP", lossless=True, quality=100, method=6)


def write_lookup(picture, path):
    """A lookup picture (2-D, or 3-D volume to put in sprite layout) as lossless RGB WebP;
    checked to decode back."""
    pic = volume_to_sprite(picture) if picture.ndim == 3 else np.asarray(picture)
    _save_lossless(Image.fromarray(encode_rgb(pic), "RGB"), path)
    if not np.array_equal(decode_rgb(np.asarray(Image.open(path).convert("RGB"))), pic):
        raise ValueError(f"{path.name} does not decode to the lookup")
    return pic


def write_vector(codes, path, width=VECTOR_WIDTH):
    """uint8 codes of one map (one per mask voxel) as a greyscale lossless WebP, row by row;
    checked to decode back."""
    codes = np.asarray(codes, dtype=np.uint8)
    padded = np.zeros(-(-codes.size // width) * width, dtype=np.uint8)
    padded[:codes.size] = codes
    _save_lossless(Image.fromarray(padded.reshape(-1, width), "L"), path)
    if not np.array_equal(read_vector(path, codes.size), codes):
        raise ValueError(f"{path.name} does not decode to the map")


def read_vector(path, n):
    return np.asarray(Image.open(path).convert("RGB"))[..., 0].ravel()[:n]


def gather(codes, lookup):
    """The codes of a view: lookup 0 -> 0, else codes[lookup - 1] (as the browser does)."""
    codes = np.concatenate([[0], np.asarray(codes, dtype=np.uint8)])
    return codes[np.asarray(lookup)]


# The response maps shown are smoothed, re-standardized and cleaned of small clusters; the
# rankings use the released (unsmoothed) betas.

def smoother(grid, fwhm_mm):
    """vector -> the same map smoothed by a Gaussian of `fwhm_mm` within the mask (normalized by
    the smoothed mask, so voxels at its edge are not pulled to 0). Identity if fwhm_mm <= 0."""
    from scipy import ndimage

    if fwhm_mm <= 0:
        return lambda vector: np.asarray(vector, dtype=np.float64)
    voxel = np.sqrt((grid.affine[:3, :3] ** 2).sum(axis=0))
    sigma = fwhm_mm / (2 * np.sqrt(2 * np.log(2))) / voxel
    weight = grid.apply(ndimage.gaussian_filter(grid.mask.astype(np.float64), sigma))
    return lambda vector: grid.apply(ndimage.gaussian_filter(grid.unmask(vector), sigma)) / weight


def voxel_stats(vectors, n):
    """(mean, sd) per voxel over an iterable of vectors of length n."""
    total, total2, count = np.zeros(n), np.zeros(n), 0
    for v in vectors:
        total += v
        total2 += v * v
        count += 1
    mean = total / count
    return mean, np.sqrt(np.maximum(total2 / count - mean ** 2, 0.0))


def standardize(vector, mean, sd):
    """z per voxel; 0 where sd is 0."""
    return np.divide(vector - mean, sd, out=np.zeros_like(vector), where=sd > 0)


def drop_small_clusters(vector, grid, floor, min_voxels):
    """Set to 0 the voxels of clusters of |value| >= floor smaller than `min_voxels` (26-connected,
    positive and negative values apart). Values below `floor` are left as they are."""
    from scipy import ndimage

    out = np.array(vector, dtype=np.float64)
    if min_voxels <= 1:
        return out
    structure = ndimage.generate_binary_structure(3, 3)
    for sign in (1.0, -1.0):
        labels, _ = ndimage.label(grid.unmask(sign * out) >= floor, structure)
        sizes = np.bincount(labels.ravel())
        small = sizes < min_voxels
        small[0] = False
        out[small[grid.apply(labels)]] = 0.0
    return out
