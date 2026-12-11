"""Flat-map view of an entry: both flattened hemispheres side by side, stored as a one-slice
brainsprite volume, with the hand-drawn pycortex ROI outlines as an optional vector layer.

The layout is pycortex's own: the left patch is moved so that its right edge is at x = 0 and
the right patch so that its left edge is at x = 0 (`nudge`), and the picture frames the joint
extent exactly. pycortex frames its `overlays.svg` the same way (height 1024, width
1024 * x-extent / y-extent, y pointing down), so an SVG point maps to a picture pixel by one
scale per axis. pycortex itself is not needed.

The picture is rasterized here, without a renderer: each pixel centre is assigned the patch
triangle that contains it, with its barycentric weights. Values are then interpolated (sulcal
depth for the background), and labels (ROIs, voxel lookup) are those of the nearest vertex.
"""

import re
import xml.etree.ElementTree as ET

import numpy as np

from analysis.surface import HEMIS

FLAT_HEIGHT_PX = 720
SVG_NS = "{http://www.w3.org/2000/svg}"
INKSCAPE_LABEL = "{http://www.inkscape.org/namespaces/inkscape}label"


def nudged(hemis):
    """{hemi: (xy of every vertex after pycortex's nudge, patch faces)}."""
    out = {}
    for hemi in HEMIS:
        coords, faces = hemis[hemi].flat
        xy = np.asarray(coords, dtype=np.float64)[:, :2].copy()
        used = np.unique(faces)
        xy[:, 0] -= xy[used, 0].max() if hemi == "left" else xy[used, 0].min()
        out[hemi] = (xy, faces)
    return out


def frame(flat):
    """(xmin, ymin, xext, yext) of the vertices used by the patches of both hemispheres."""
    pts = np.vstack([xy[np.unique(faces)] for xy, faces in flat.values()])
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    return float(lo[0]), float(lo[1]), float(hi[0] - lo[0]), float(hi[1] - lo[1])


def picture_size(fr, height=FLAT_HEIGHT_PX):
    return height, int(round(height * fr[2] / fr[3]))


def to_pixels(xy, fr, shape):
    """Flat mm -> pixel coordinates (column, row), y down, pixel centres at +0.5."""
    height, width = shape
    col = (xy[:, 0] - fr[0]) / fr[2] * width
    row = (fr[1] + fr[3] - xy[:, 1]) / fr[3] * height
    return np.stack([col, row], axis=1)


def rasterize(px, faces, shape):
    """(face index picture, -1 outside; barycentric weights (H, W, 3)) of triangles `faces`
    over vertex pixel positions `px` (column, row). A pixel centre inside several triangles
    takes the last one."""
    height, width = shape
    index = np.full(shape, -1, dtype=np.int64)
    weights = np.zeros(shape + (3,), dtype=np.float32)
    tri = px[faces]  # (F, 3, 2)
    lo = np.floor(tri.min(axis=1) - 0.5).astype(np.int64) + 1  # first centre >= min
    hi = np.floor(tri.max(axis=1) - 0.5).astype(np.int64)      # last centre <= max
    lo = np.maximum(lo, 0)
    hi = np.minimum(hi, [width - 1, height - 1])
    span = np.maximum(hi - lo + 1, 0)
    a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
    det = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
    good = (np.abs(det) > 1e-12) & (span[:, 0] > 0) & (span[:, 1] > 0)
    for dx in range(int(span[:, 0].max(initial=0))):
        for dy in range(int(span[:, 1].max(initial=0))):
            sel = np.nonzero(good & (span[:, 0] > dx) & (span[:, 1] > dy))[0]
            if not sel.size:
                continue
            x = lo[sel, 0] + dx
            y = lo[sel, 1] + dy
            cx, cy = x + 0.5, y + 0.5
            s = sel
            ex, ey = cx - c[s, 0], cy - c[s, 1]
            w0 = ((b[s, 1] - c[s, 1]) * ex + (c[s, 0] - b[s, 0]) * ey) / det[s]
            w1 = ((c[s, 1] - a[s, 1]) * ex + (a[s, 0] - c[s, 0]) * ey) / det[s]
            w2 = 1 - w0 - w1
            inside = (w0 >= -1e-9) & (w1 >= -1e-9) & (w2 >= -1e-9)
            index[y[inside], x[inside]] = s[inside]
            weights[y[inside], x[inside]] = np.stack([w0, w1, w2], axis=1)[inside]
    return index, weights


class FlatPicture:
    """The rasterized flat map of an entry: a face index and weights per pixel, with the global
    vertex numbering (left hemisphere first)."""

    def __init__(self, hemis, height=FLAT_HEIGHT_PX):
        flat = nudged(hemis)
        self.frame = frame(flat)
        self.shape = picture_size(self.frame, height)
        self.n_left = len(flat["left"][0])
        xy = np.vstack([flat[h][0] for h in HEMIS])
        faces = np.vstack([flat["left"][1], flat["right"][1] + self.n_left])
        self.faces = faces
        self.index, self.weights = rasterize(to_pixels(xy, self.frame, self.shape), faces,
                                             self.shape)
        self.inside = self.index >= 0
        tri = faces[np.where(self.inside, self.index, 0)]  # (H, W, 3) vertex ids
        self.vertices = tri
        self.nearest = np.take_along_axis(tri, np.argmax(self.weights, axis=2)[..., None],
                                          axis=2)[..., 0]

    def join(self, per_hemi):
        return np.concatenate([np.asarray(per_hemi[h]) for h in HEMIS])

    def interpolate(self, per_hemi, fill=np.nan):
        values = self.join(per_hemi).astype(np.float64)
        out = (values[self.vertices] * self.weights).sum(axis=2)
        return np.where(self.inside, out, fill)

    def labels(self, per_hemi):
        values = self.join(per_hemi).astype(np.int64)
        return np.where(self.inside, values[self.nearest], 0)

    def background(self, curv_per_hemi):
        """Greyscale uint8 of a sulcal map (FreeSurfer sign: positive in sulci): light gyri,
        dark sulci, black outside the patches."""
        curv = self.interpolate(curv_per_hemi, fill=0.0)
        scale = np.percentile(np.abs(curv[self.inside]), 95) or 1.0
        gray = 0.62 - 0.22 * np.clip(curv / scale, -1, 1)
        return np.where(self.inside, np.rint(gray * 255), 0).astype(np.uint8)


# --- hand-drawn outlines (pycortex overlays.svg, layer rois/shapes) ---------------------------

_TOKEN = re.compile(r"[MmLlHhVvCcSsQqTtAaZz]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def _cubic(p0, p1, p2, p3, n=12):
    t = np.linspace(0, 1, n + 1)[1:, None]
    return ((1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t ** 2 * p2
            + t ** 3 * p3)


def _quad(p0, p1, p2, n=8):
    t = np.linspace(0, 1, n + 1)[1:, None]
    return (1 - t) ** 2 * p0 + 2 * (1 - t) * t * p1 + t ** 2 * p2


def parse_path(d):
    """SVG path data -> list of polylines (arrays of points); curves are sampled, arcs are drawn
    as straight lines to their end point."""
    tokens = _TOKEN.findall(d)
    polys, cur, start = [], None, np.zeros(2)
    pos = np.zeros(2)
    last_ctrl = None
    cmd = None
    i = 0

    def num():
        nonlocal i
        i += 1
        return float(tokens[i - 1])

    def point(rel):
        p = np.array([num(), num()])
        return pos + p if rel else p

    while i < len(tokens):
        if re.fullmatch(r"[A-Za-z]", tokens[i]):
            cmd = tokens[i]
            i += 1
        rel = cmd.islower()
        c = cmd.upper()
        if c == "Z":
            if cur is not None:
                cur.append(start.copy())
            pos = start.copy()
            last_ctrl = None
            continue
        if c == "M":
            pos = point(rel)
            start = pos.copy()
            cur = [pos.copy()]
            polys.append(cur)
            cmd = "l" if rel else "L"  # following pairs are line-tos
            last_ctrl = None
            continue
        if c == "L":
            pos = point(rel)
            cur.append(pos.copy())
            last_ctrl = None
        elif c == "H":
            x = num()
            pos = np.array([pos[0] + x if rel else x, pos[1]])
            cur.append(pos.copy())
            last_ctrl = None
        elif c == "V":
            y = num()
            pos = np.array([pos[0], pos[1] + y if rel else y])
            cur.append(pos.copy())
            last_ctrl = None
        elif c == "C":
            p1, p2, p3 = point(rel), point(rel), point(rel)
            cur.extend(_cubic(pos, p1, p2, p3))
            pos, last_ctrl = p3, p2
        elif c == "S":
            p1 = 2 * pos - last_ctrl if last_ctrl is not None else pos
            p2, p3 = point(rel), point(rel)
            cur.extend(_cubic(pos, p1, p2, p3))
            pos, last_ctrl = p3, p2
        elif c == "Q":
            p1, p2 = point(rel), point(rel)
            cur.extend(_quad(pos, p1, p2))
            pos, last_ctrl = p2, None
        elif c == "T":
            p2 = point(rel)
            cur.extend([p2])
            pos, last_ctrl = p2, None
        elif c == "A":
            for _ in range(5):
                num()
            pos = point(rel)
            cur.append(pos.copy())
            last_ctrl = None
        else:
            raise ValueError(f"unsupported path command {cmd}")
    return [np.asarray(p) for p in polys if len(p) > 1]


def _translate(el):
    tr = el.get("transform")
    if not tr:
        return np.zeros(2)
    m = re.fullmatch(r"\s*translate\(\s*([-\d.eE+]+)[ ,]*([-\d.eE+]*)\s*\)\s*", tr)
    if not m:
        raise ValueError(f"unsupported SVG transform {tr!r}")
    return np.array([float(m.group(1)), float(m.group(2) or 0)])


def svg_outlines(svg_path, names):
    """({name: [polylines in SVG units]}, (svg width, svg height)) of the `rois/shapes` layer."""
    root = ET.parse(str(svg_path)).getroot()
    size = (float(root.get("width")), float(root.get("height")))
    rois = next(g for g in root.findall(f"{SVG_NS}g") if g.get(INKSCAPE_LABEL) == "rois")
    shapes = next(g for g in rois if g.get(INKSCAPE_LABEL) == "shapes")
    base = _translate(rois) + _translate(shapes)
    out = {}
    for group in shapes:
        name = group.get(INKSCAPE_LABEL)
        if name not in names:
            continue
        shift = base + _translate(group)
        lines = []
        for path in group.iter(f"{SVG_NS}path"):
            lines.extend(p + shift + _translate(path) for p in parse_path(path.get("d", "")))
        out[name] = lines
    return out, size


def outlines_to_pixels(outlines, svg_size, shape, decimals=1):
    """SVG polylines -> picture pixel polylines [[x, y], ...] (columns, rows)."""
    height, width = shape
    sx, sy = width / svg_size[0], height / svg_size[1]
    return {name: [np.round(line * [sx, sy], decimals).tolist() for line in lines]
            for name, lines in outlines.items()}


def zoom_window(pictures, margin):
    """The part of the flat picture the viewer opens on: the box around every labelled pixel of
    `pictures` (label pictures of one shape, 0 = none), padded by `margin` pixels and kept
    inside the picture. {"x", "y", "w", "h"} in pixels (x, y: top-left), or None if no label."""
    pictures = list(pictures)
    mask = np.any([np.asarray(p) > 0 for p in pictures], axis=0)
    if not mask.any():
        return None
    height, width = mask.shape
    rows, cols = np.nonzero(mask)
    x0, y0 = max(int(cols.min()) - margin, 0), max(int(rows.min()) - margin, 0)
    x1, y1 = min(int(cols.max()) + 1 + margin, width), min(int(rows.max()) + 1 + margin, height)
    return {"x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0}


def outline_labels(lines, keys, shape):
    """The hand-drawn outlines as a label picture (H, W): pixels inside a closed outline of
    keys[i] get i + 1, 0 elsewhere. `lines` is outlines_to_pixels' {name: [[[x, y], ...]]}.
    Where outlines overlap, the first key wins, as in merge_masks."""
    from PIL import Image, ImageDraw

    height, width = shape
    picture = np.zeros(shape, np.int32)
    for i in reversed(range(len(keys))):
        mask = Image.new("1", (width, height))
        draw = ImageDraw.Draw(mask)
        for line in lines.get(keys[i], []):
            if len(line) >= 3:
                draw.polygon([tuple(p) for p in line], fill=1)
        picture[np.asarray(mask)] = i + 1
    return picture
