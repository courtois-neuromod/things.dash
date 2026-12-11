"""Surface view of an entry: a 3 x 2 montage (lateral, medial and ventral rows; left and right
columns) of the inflated mesh, stored as a one-slice brainsprite volume. The ventral row is there
for fLoc: FFA and PPA lie mostly on the ventral surface.

As in cndash (`cndash/lanes/surface.py`, whose one-slice conventions are reused), the
montage is rendered twice with the same camera: once shaded (the background), once with each face
painted with a colour that encodes its index (R + 256 G + 65536 B = global face index + 1,
no shading, no antialiasing). Every layer set, and the voxel lookup of `analysis/responses.py`,
is then a lookup of per-face values into that face-index picture: one render per entry, whatever
the number of layers and maps.

Label volumes are projected on the mesh between the inner (white) and outer (pial) surfaces with
nilearn's `vol_to_surf` (most frequent value along the line). Every participant uses their own
smriprep meshes (`fsnative`). `fsaverage_hemis` is not used by the build.
"""

import numpy as np
from cndash.lanes.surface import HEMIS, MARGIN_PX, surface_sprite

VIEWS = ("lateral", "medial", "ventral")
FIG_INCHES = (8, 9)

HEMI_KEYS = {"left": "L", "right": "R"}


class Hemi:
    """The meshes and per-vertex maps of one hemisphere."""

    def __init__(self, inner, outer, inflated, sulc, curv, flat=None):
        self.inner, self.outer, self.inflated = inner, outer, inflated  # (coords, faces)
        self.sulc, self.curv, self.flat = sulc, curv, flat
        self.n_vertices = len(outer[0])


def _gifti(path):
    import nibabel

    img = nibabel.load(str(path))
    return (np.asarray(img.darrays[0].data, dtype=np.float64),
            np.asarray(img.darrays[1].data, dtype=np.int64))


def native_hemis(src):
    """{hemi: Hemi} of a subject: smriprep meshes, pycortex sulcal depth, curvature, flat patch."""
    sulc, curv = np.load(src["sulc"]), np.load(src["curvature"])
    out = {}
    for hemi, h in HEMI_KEYS.items():
        surf = src["surfaces"]
        hemi_obj = Hemi(_gifti(surf[f"smoothwm_{h}"]), _gifti(surf[f"pial_{h}"]),
                        _gifti(surf[f"inflated_{h}"]), np.asarray(sulc[hemi], dtype=np.float64),
                        np.asarray(curv[hemi], dtype=np.float64), _gifti(src["flat"][h]))
        for name in ("inner", "inflated", "flat"):
            n = len(getattr(hemi_obj, name)[0])
            if n != hemi_obj.n_vertices:
                raise ValueError(f"{hemi} {name}: {n} vertices, pial has {hemi_obj.n_vertices}")
        for name in ("sulc", "curv"):
            if len(getattr(hemi_obj, name)) != hemi_obj.n_vertices:
                raise ValueError(f"{hemi} {name}: not one value per vertex")
        out[hemi] = hemi_obj
    return out


def fsaverage_hemis(mesh="fsaverage", data_dir=None):
    """{hemi: Hemi} of fsaverage (nilearn), flat patch included."""
    from nilearn.datasets import load_fsaverage, load_fsaverage_data

    fs = load_fsaverage(mesh, data_dir=data_dir)
    sulc = load_fsaverage_data(mesh, mesh_type="inflated", data_type="sulcal", data_dir=data_dir)
    curv = load_fsaverage_data(mesh, mesh_type="inflated", data_type="curvature",
                               data_dir=data_dir)

    def part(name, hemi):
        m = fs[name].parts[hemi]
        return (np.asarray(m.coordinates, dtype=np.float64), np.asarray(m.faces, dtype=np.int64))

    return {hemi: Hemi(part("white_matter", hemi), part("pial", hemi), part("inflated", hemi),
                       np.asarray(sulc.data.parts[hemi], dtype=np.float64).ravel(),
                       np.asarray(curv.data.parts[hemi], dtype=np.float64).ravel(),
                       part("flat", hemi))
            for hemi in HEMIS}


def project(img, hemis, kind):
    """{hemi: per-vertex values} of a volume: kind 'label' (int, most frequent along the line
    from inner to outer surface) or 'value' (mean)."""
    from nilearn.surface import InMemoryMesh, vol_to_surf

    out = {}
    for hemi, h in hemis.items():
        values = vol_to_surf(
            img, surf_mesh=InMemoryMesh(*h.outer), inner_mesh=InMemoryMesh(*h.inner),
            interpolation="nearest_most_frequent" if kind == "label" else "linear",
            n_samples=10)
        values = np.asarray(values).ravel()
        out[hemi] = np.rint(np.nan_to_num(values)).astype(np.int64) if kind == "label" else values
    return out


def face_offsets(hemis):
    """{hemi: index of its first face in the global face numbering} (inflated faces)."""
    offsets, total = {}, 0
    for hemi in HEMIS:
        offsets[hemi] = total
        total += len(hemis[hemi].inflated[1])
    return offsets, total


def _grab(fig):
    fig.canvas.draw()
    return np.asarray(fig.canvas.buffer_rgba()).copy()


def encode_index(values):
    """int array -> RGBA floats (0..1) of R + 256 G + 65536 B."""
    v = np.asarray(values, dtype=np.int64)
    return np.stack([v & 255, (v >> 8) & 255, (v >> 16) & 255, np.full_like(v, 255)],
                    axis=1) / 255.0


def decode_index(rgba):
    """RGBA picture -> int picture of R + 256 G + 65536 B."""
    rgba = np.asarray(rgba).astype(np.int64)
    return rgba[..., 0] + (rgba[..., 1] << 8) + (rgba[..., 2] << 16)


def render_montage(hemis, dpi=150):
    """(shaded RGBA, face-index picture: global face + 1, 0 = background), pixel-aligned."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from nibabel import Nifti1Image
    from nilearn.plotting import plot_img_on_surf
    from nilearn.surface import InMemoryMesh

    mesh = {}
    for hemi in HEMIS:
        h = hemis[hemi]
        mesh[f"infl_{hemi}"] = InMemoryMesh(*h.inflated)
        mesh[f"pial_{hemi}"] = InMemoryMesh(*h.outer)
        mesh[f"sulc_{hemi}"] = h.sulc
        mesh[f"curv_{hemi}"] = h.sulc  # the shading: binarized sulcal depth (gyri light)
    offsets, _ = face_offsets(hemis)
    fig, axes = plot_img_on_surf(
        Nifti1Image(np.zeros((4, 4, 4), dtype=np.float32), np.eye(4)),
        surf_mesh=mesh, views=list(VIEWS), hemispheres=list(HEMIS), inflate=True,
        colorbar=False, threshold=1)
    try:
        fig.set_size_inches(*FIG_INCHES)
        fig.set_dpi(dpi)
        fig.patch.set_facecolor("black")
        for ax in axes:
            ax.set_facecolor("black")
        shaded = _grab(fig)
        for ax, hemi in zip(axes, [h for _ in VIEWS for h in HEMIS], strict=True):
            coll = ax.collections[0]
            n = len(hemis[hemi].inflated[1])
            if len(coll.get_facecolors()) != n:
                raise ValueError(f"{hemi}: {len(coll.get_facecolors())} drawn faces, mesh has {n}")
            rgb = encode_index(offsets[hemi] + 1 + np.arange(n))
            coll.set_facecolors(rgb)
            coll.set_edgecolors(rgb)
            coll.set_antialiased(False)
            if hasattr(coll, "set_shade"):
                coll.set_shade(False)
        encoded = _grab(fig)
    finally:
        plt.close(fig)
    return shaded, decode_index(encoded)


def montage_boxes(gray, n_rows):
    """Bounding box (row slice, col slice) of the non-black pixels of each cell of the
    n_rows x 2 grid, row by row."""
    cell_h, cell_w = gray.shape[0] // n_rows, gray.shape[1] // 2
    boxes = []
    for r in range(n_rows):
        for c in range(2):
            r0, c0 = r * cell_h, c * cell_w
            rows, cols = np.nonzero(gray[r0:r0 + cell_h, c0:c0 + cell_w] > 0)
            if not rows.size:
                raise ValueError("an empty view in the surface montage")
            boxes.append((slice(r0 + rows.min(), r0 + rows.max() + 1),
                          slice(c0 + cols.min(), c0 + cols.max() + 1)))
    return boxes


def tile(image, boxes, top=0, margin=MARGIN_PX):
    """The cropped views of `image` in a tight grid of two columns (under `top` empty rows)."""
    n_rows = len(boxes) // 2
    cell_h = max(b[0].stop - b[0].start for b in boxes) + 2 * margin
    cell_w = max(b[1].stop - b[1].start for b in boxes) + 2 * margin
    out = np.zeros((top + n_rows * cell_h, 2 * cell_w) + image.shape[2:], dtype=image.dtype)
    for k, (rows, cols) in enumerate(boxes):
        piece = image[rows, cols]
        r0 = top + (k // 2) * cell_h + (cell_h - piece.shape[0]) // 2
        c0 = (k % 2) * cell_w + (cell_w - piece.shape[1]) // 2
        out[r0:r0 + piece.shape[0], c0:c0 + piece.shape[1]] = piece
    return out


def montage(hemis, dpi=150, top_band_px=0):
    """(greyscale uint8 picture, face-index picture) of the tiled 2 x 2 montage."""
    shaded, index = render_montage(hemis, dpi)
    gray = shaded[..., :3].astype(np.float64).mean(axis=2)
    boxes = montage_boxes(gray, len(VIEWS))
    gray = np.rint(tile(gray, boxes, top_band_px)).astype(np.uint8)
    index = tile(index, boxes, top_band_px)
    _, total = face_offsets(hemis)
    if index.max() > total:
        raise ValueError(f"face index {index.max()} above the {total} faces")
    return gray, index


def face_values(vertex_values, hemis, kind):
    """Global per-face values (index 0 = background) from {hemi: per-vertex values}: majority of
    the three vertices for labels, their mean for values."""
    parts = [np.zeros(1, dtype=np.int64 if kind == "label" else np.float64)]
    if kind != "label":
        parts[0][0] = np.nan
    for hemi in HEMIS:
        tri = np.asarray(vertex_values[hemi])[hemis[hemi].inflated[1]]
        if kind == "label":
            parts.append(np.where(tri[:, 1] == tri[:, 2], tri[:, 1], tri[:, 0]))
        else:
            parts.append(tri.mean(axis=1))
    return np.concatenate(parts)


def view_block(gray, mesh_name):
    height, width = gray.shape
    return {"sprite": surface_sprite(height, width), "mesh": mesh_name,
            "views": [f"{view}_{hemi}" for view in VIEWS for hemi in HEMIS]}
