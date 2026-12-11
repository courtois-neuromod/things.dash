"""Synthetic checks of the build: dsegs, sprites, rasterizer, SVG outlines, value codes."""

import json
from pathlib import Path

import nibabel
import numpy as np
import pytest
from cndash.bundle.format import unpack_labels
from cndash.bundle.sprite_layout import volume_to_sprite
from PIL import Image

from analysis import flat, layers, volume
from analysis.build import _save_picture_labels
from analysis.site import check_site, entry_files

SITE = Path("output_data/site")


def test_merge_masks_priority_and_overlap():
    a = np.zeros((4, 4, 4), bool)
    b = np.zeros((4, 4, 4), bool)
    a[0:2] = True
    b[1:3] = True
    dseg, facts = layers.merge_masks({"A": a, "B": b}, ["A", "B"])
    assert (dseg[0:2] == 1).all() and (dseg[2] == 2).all() and (dseg[3] == 0).all()
    assert facts[1] == {"key": "B", "nvox": 32, "nvox_shown": 16, "overlap_lost": 16}


def test_centroid_is_inside_the_largest_blob():
    dseg = np.zeros((20, 5, 5), np.int16)
    dseg[1:3, 2, 2] = 1      # small blob
    dseg[12:18, 1:4, 1:4] = 1  # large blob
    (c,) = layers.centroids_mm(dseg, np.eye(4), 1)
    assert dseg[tuple(int(v) for v in c)] == 1 and c[0] >= 12


def test_label_sprite_round_trip(tmp_path):
    data = np.zeros((7, 6, 5), np.int16)
    data[2:4, 1:3, 1:4] = 1
    data[5, 4, 2] = 3
    img = nibabel.Nifti1Image(data, np.diag([2, 2, 2, 1]))
    path = tmp_path / "labels.png"
    volume.write_label_png(img, path, 3)
    decoded = unpack_labels(np.asarray(Image.open(path).convert("RGBA"))) + 1
    assert np.array_equal(decoded, volume_to_sprite(data.astype(np.int64)))


def test_picture_labels_round_trip(tmp_path):
    pic = np.zeros((9, 13), np.int64)
    pic[2:5, 3:9] = 2
    pic[7, 1] = 1
    _save_picture_labels(pic, tmp_path / "p.png", 2)
    back = unpack_labels(np.asarray(Image.open(tmp_path / "p.png").convert("RGBA"))) + 1
    assert np.array_equal(back, pic)


def test_quantize_round_trip():
    t = np.array([np.nan, 0.5, -2.5, 3.72, 10.0, 99.0])
    codes = volume.quantize(t, clip=20.0, floor=2.0)
    assert codes[0] == 0 and codes[1] == 128
    back = volume.dequantize(codes, 20.0)
    assert np.allclose(back[2:5], t[2:5], atol=20 / 127)
    assert back[5] == pytest.approx(20.0)


def test_rasterize_two_triangles():
    px = np.array([[0, 0], [10, 0], [0, 10], [10, 10]], float)
    faces = np.array([[0, 1, 2], [1, 3, 2]])
    index, weights = flat.rasterize(px, faces, (10, 10))
    assert (index >= 0).all()  # the square is covered
    assert index[1, 1] == 0 and index[8, 8] == 1
    assert np.allclose(weights.sum(axis=2), 1, atol=1e-5)


def test_zoom_window_boxes_every_label():
    a = np.zeros((20, 30), int)
    b = np.zeros((20, 30), int)
    a[5:8, 10:12] = 1
    b[9, 20] = 3
    assert flat.zoom_window([a, b], margin=2) == {"x": 8, "y": 3, "w": 15, "h": 9}
    # kept inside the picture
    assert flat.zoom_window([a, b], margin=50) == {"x": 0, "y": 0, "w": 30, "h": 20}
    assert flat.zoom_window([np.zeros((4, 4), int)], margin=2) is None


def test_parse_path_and_mapping():
    lines = flat.parse_path("M 10,20 L 30,20 l 0,10 Z m 5 5 c 1 1 2 2 3 3")
    assert np.allclose(lines[0][:4], [[10, 20], [30, 20], [30, 30], [10, 20]])
    assert np.allclose(lines[1][-1], [18, 28])  # after Z the pen is back at (10, 20)
    px = flat.outlines_to_pixels({"A": [np.array([[100.0, 50.0]])]}, (200, 100), (50, 100))
    assert px == {"A": [[[50.0, 25.0]]]}


def test_svg_outlines(tmp_path):
    svg = tmp_path / "o.svg"
    svg.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" '
        'xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" width="200" height="100">'
        '<g inkscape:label="rois" id="rois" transform="translate(0,0)">'
        '<g inkscape:label="shapes"><g inkscape:label="FFA"><path d="M 1 2 L 3 4"/></g>'
        '<g inkscape:label="other"><path d="M 0 0 L 1 1"/></g></g></g></svg>')
    out, size = flat.svg_outlines(svg, ["FFA"])
    assert size == (200.0, 100.0) and list(out) == ["FFA"]
    assert np.allclose(out["FFA"][0], [[1, 2], [3, 4]])


def test_nudged_frame_matches_pycortex_svg_width():
    class H:
        def __init__(self, xy):
            self.flat = (np.c_[xy, np.zeros(len(xy))], np.array([[0, 1, 2]]))

    hemis = {"left": H(np.array([[-5, 0], [5, 0], [0, 10]], float)),
             "right": H(np.array([[20, 0], [30, 0], [25, 10]], float))}
    fr = flat.frame(flat.nudged(hemis))
    assert fr == (-10.0, 0.0, 20.0, 10.0)
    assert flat.picture_size(fr, 1024) == (1024, 2048)


built = pytest.mark.skipif(not (SITE / "data" / "index.json").is_file(),
                           reason="site not built (invoke run)")


@built
def test_built_site_checks():
    assert check_site(SITE, 60_000_000) == []


@built
def test_entry_voxel_counts_match_source_names():
    """nvox of the fLoc ROIs = the mask's voxel count = the nvox in the ROI file name; nvox of
    the ranking voxels = the voxels of the released ranking."""
    from analysis.sources import resolve_tree, subject_sources

    root = Path("source_data/cneuromod.all")
    for item in json.loads((SITE / "data" / "index.json").read_text())["entries"]:
        entry = json.loads((SITE / "data" / item["id"] / "entry.json").read_text())
        assert all((SITE / "data" / item["id"] / f).is_file() for f in entry_files(entry))
        if not root.is_dir():
            continue
        src = resolve_tree(root, subject_sources(item["id"].removeprefix("sub-")))
        layers_ = {layer["key"]: layer for layer in entry["layers"]}
        for roi in layers_["rois"]["rois"]:
            path = src["rois"][roi["key"]]
            assert roi["nvox"] == int((np.asarray(nibabel.load(path).dataobj) > 0).sum())
            assert f"_nvox-{roi['nvox']}_" in path.name
        for roi in layers_["selected"]["rois"]:
            assert roi["nvox"] == entry["rankings"][roi["key"]]["nvox"]


def test_outline_labels_first_key_wins():
    square = [[2, 2], [8, 2], [8, 8], [2, 8]]
    right = [[6, 2], [12, 2], [12, 8], [6, 8]]
    pic = flat.outline_labels({"A": [square], "B": [right], "C": [[[0, 0], [1, 1]]]},
                              ["A", "B", "C"], (10, 14))
    assert pic[5, 4] == 1 and pic[5, 7] == 1   # A, and the overlap goes to A
    assert pic[5, 10] == 2 and pic[0, 0] == 0  # B; the open line C fills nothing
    assert not (pic == 3).any()


def test_response_smoothing_and_clusters():
    from analysis import responses as resp

    mask = np.ones((12, 12, 12), bool)
    grid = resp.MaskGrid(mask, np.diag([2.0, 2.0, 2.0, 1.0]))
    vec = np.zeros(grid.n)
    vol = grid.unmask(vec)
    vol[2:5, 2:5, 2:5] = 3.0    # 27 voxels: kept
    vol[9, 9, 9] = 3.0          # 1 voxel: dropped
    vol[9, 2, 2:4] = -3.0       # 2 voxels, negative: dropped
    vol[9, 2, 6] = 0.5          # below the floor: left as is
    out = resp.drop_small_clusters(grid.apply(vol), grid, floor=1.0, min_voxels=10)
    back = grid.unmask(out)
    assert (back[2:5, 2:5, 2:5] == 3).all() and back[9, 9, 9] == 0 and (back[9, 2, 2:4] == 0).all()
    assert back[9, 2, 6] == 0.5
    # smoothing keeps a constant map constant (normalized by the mask) and spreads a spike
    smooth = resp.smoother(grid, 5.0)
    assert np.allclose(smooth(np.full(grid.n, 2.0)), 2.0)
    spike = grid.unmask(np.zeros(grid.n))
    spike[6, 6, 6] = 1.0
    s = grid.unmask(smooth(grid.apply(spike)))
    assert s[6, 6, 6] < 1 and s[7, 6, 6] > 0 and s.sum() == pytest.approx(1.0, rel=1e-3)
    assert np.array_equal(resp.smoother(grid, 0)(grid.apply(spike)), grid.apply(spike))
    mean, sd = resp.voxel_stats([np.array([1.0, 2.0]), np.array([3.0, 2.0])], 2)
    assert np.allclose(mean, [2, 2]) and np.allclose(sd, [1, 0])
    assert np.allclose(resp.standardize(np.array([3.0, 2.0]), mean, sd), [1, 0])
