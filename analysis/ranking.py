"""Images ranked by their GLMsingle response within each fLoc ROI (St-Laurent et al. 2026, 2.12).

The released arrays (things.glmsingle `descriptive/`) hold, per ROI, the betas of every image
(mean of 3 answered repetitions, z-scored) in the up-to-50 voxels of the ROI with the highest
noise ceilings, and those voxels' noise ceilings. Two rankings are built from them:

- `best`: the betas of the voxel with the highest noise ceiling (the paper's Fig. 5 and
  Table S2);
- `mean`: the betas averaged over the selected voxels.

For each ranking: the top images (name, beta, flags), the full beta curve sorted from highest
to lowest (sampled at `CURVE_POINTS`), and the flags of every image in rank order, for the bar
strip of Fig. 5: `flagcodes` has one character per image, the digit of a bit field (1 face,
2 body, 4 scene: the manual annotations of Table S1).
"""

import json

import numpy as np

TOP_N = 10
CURVE_POINTS = 240
FLAGS = ("face", "body", "scene")
RANKINGS = ("best", "mean")


def load_annotations(path):
    """{image name: {category, flags: [face, body, scene present]}}."""
    raw = json.loads(open(path).read())
    return {name: {"category": a["image_category"],
                   "flags": [f for f in FLAGS if int(a.get(f"manual_{f}", 0) or 0) == 1]}
            for name, a in raw.items()}


def flag_bits(annotation):
    """1 face + 2 body + 4 scene."""
    flags = annotation.get("flags", [])
    return sum(1 << k for k, f in enumerate(FLAGS) if f in flags)


def scores(betas, noise_ceilings, kind):
    """Per-image score: the best voxel's beta ('best') or the mean over voxels ('mean')."""
    betas = np.asarray(betas, dtype=np.float64)
    if kind == "best":
        return betas[:, int(np.argmax(noise_ceilings))]
    if kind == "mean":
        return betas.mean(axis=1)
    raise ValueError(kind)


def order(values):
    """Image indices from the highest to the lowest score (stable, as numpy's argsort reversed
    for the released ranks)."""
    return np.argsort(values, kind="stable")[::-1]


def rank_roi(labels, betas, noise_ceilings, annotations, top_n=TOP_N):
    """{ranking: {top, curve, flags}} of one ROI."""
    labels = np.asarray(labels).astype(str)
    out = {"nvox": int(np.asarray(betas).shape[1]),
           "best_noise_ceiling": round(float(np.max(noise_ceilings)), 2)}
    for kind in RANKINGS:
        values = scores(betas, noise_ceilings, kind)
        idx = order(values)
        top = []
        for i in idx[:top_n]:
            name = str(labels[i])
            ann = annotations.get(name, {"category": name.rsplit("_", 1)[0], "flags": []})
            top.append({"image": name, "category": ann["category"], "flags": ann["flags"],
                        "beta": round(float(values[i]), 3)})
        sorted_values = values[idx]
        pick = np.linspace(0, len(idx) - 1, CURVE_POINTS).round().astype(int)
        out[kind] = {"top": top, "n_images": int(len(idx)),
                     "curve": [round(float(v), 3) for v in sorted_values[pick]],
                     "flagcodes": "".join(str(flag_bits(annotations.get(str(labels[i]), {})))
                                          for i in idx)}
    return out
