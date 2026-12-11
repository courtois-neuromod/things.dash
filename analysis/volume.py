"""Volume view of an entry: the background sprite and one label sprite per layer set, in
brainsprite's sprite layout; and the value codes of every map.

The background is the anatomy on a 1 mm grid covering the THINGS functional field of view
(cndash's `background_uint8`, lossy WebP). Label sprites (`labels_<set>.png`) are on the
functional grid, lossless PNG.

Value codes (`quantize`, used for the noise ceiling and the response maps of
`analysis/responses.py`) are one byte per value: 0 = no data, otherwise
v = (byte - 128) / 127 * clip, with |v| below `floor` stored as 0 (byte 128), which only the
threshold slider would show and which compresses the file well.
"""

import nibabel
import numpy as np
from brainsprite import save_label_sprite
from cndash.bundle.format import unpack_labels
from cndash.bundle.paths import atomic_output
from cndash.bundle.sprite_layout import volume_to_sprite
from cndash.lanes.atlas import background_uint8, sprite_descriptor, write_background
from PIL import Image

T_FLOOR = 2.0


def quantize(values, clip, floor=T_FLOOR, valid=None):
    """float array -> uint8 codes (see module docstring); `valid` False (or NaN) gives 0."""
    values = np.asarray(values, dtype=np.float64)
    ok = np.isfinite(values) if valid is None else (np.asarray(valid) & np.isfinite(values))
    v = np.where(ok, values, 0.0)
    v = np.where(np.abs(v) < floor, 0.0, v)
    codes = 128 + np.rint(np.clip(v / clip, -1, 1) * 127)
    return np.where(ok, codes, 0).astype(np.uint8)


def dequantize(codes, clip):
    """Inverse of quantize (NaN where 0)."""
    codes = np.asarray(codes, dtype=np.float64)
    return np.where(codes == 0, np.nan, (codes - 128) / 127 * clip)


def t_clip(data, mask=None, percentile=99.9):
    """Robust colour limit of a t-map: the percentile of |t| (inside `mask`), rounded up to 1."""
    values = np.abs(np.asarray(data, dtype=np.float64))
    values = values[np.isfinite(values) & (values > 0) & (True if mask is None else mask)]
    return float(np.ceil(np.percentile(values, percentile))) if values.size else 1.0


def write_label_png(dseg_img, path, n):
    """Lossless label sprite of a dseg holding 0..n; checked to decode back to the dseg."""
    with atomic_output(path) as tmp:
        save_label_sprite(dseg_img, output_sprite=str(tmp), relabel=False)
    decoded = unpack_labels(np.asarray(Image.open(path).convert("RGBA"))) + 1
    expected = volume_to_sprite(np.rint(np.asarray(dseg_img.dataobj)).astype(np.int64))
    if decoded.shape != expected.shape or not np.array_equal(decoded, expected):
        raise ValueError(f"{path.name} does not decode to the dseg")
    if expected.max() > n:
        raise ValueError(f"{path.name}: label {expected.max()} above {n}")


def write_value_png(codes, path):
    """A uint8 picture (2-D) or volume (3-D, sprite layout) of value codes, as greyscale PNG."""
    picture = volume_to_sprite(codes) if codes.ndim == 3 else codes
    with atomic_output(path) as tmp:
        Image.fromarray(np.ascontiguousarray(picture, dtype=np.uint8), "L").save(tmp, format="PNG",
                                                                                 optimize=True)


def write_volume_background(t1_img, grid_img, out_dir):
    """bg.webp of the anatomy over the field of view of `grid_img`; return the view block."""
    bg, bg_affine = background_uint8(t1_img, grid_img)
    return {"bg_file": write_background(bg, out_dir),
            "bg_sprite": sprite_descriptor(bg.shape, bg_affine),
            "sprite": sprite_descriptor(grid_img.shape, grid_img.affine)}


def resample_like(img, ref):
    """`img` on the grid of `ref` (continuous), or as is when already there."""
    if img.shape[:3] == ref.shape[:3] and np.allclose(img.affine, ref.affine, atol=1e-3):
        return img
    from nilearn.image import resample_to_img

    return resample_to_img(img, ref, interpolation="continuous", force_resample=True,
                           copy_header=True)


def load(path):
    return nibabel.load(str(path))
