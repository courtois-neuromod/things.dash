# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

`things.dash` builds a static page about CNeuroMod-THINGS, in the layout of the dataset players
(cndash `player.css`: header with selectors, panels): for each fLoc ROI (FFA, OFA, pSTS, PPA, OPA,
MPA, EBA) of sub-01, sub-02, sub-03 and sub-06, the top THINGS images and the whole-brain response
to each, in volume, surface and flat-map views (T1w, own meshes). Tabs: Image viewer, Noise
ceiling, Distributions (Fig. 5 strips), Paradigm. It is an [`airoh`](https://pypi.org/project/airoh/)
project. It reuses the pinned `cndash` package (`~/git/cneuromod.dash.code`) for its sprite and
surface helpers and its pinned brainsprite, and does not change cndash. Much of the viewer
(volume/surface/flat rendering, hand-drawn outlines, flat zoom) comes from `floc.dash`.

**Status (2026-12-10):** first version, all four participants build. Not wired into
`cneuromod.dash` yet (that needs an `upstream:` and a page entry in its `invoke.yaml`; its
`site_budget_bytes` has no room for a 37 MB player as it stands).

## Decisions

- **No THINGS stimulus is ever shipped** (things.stimuli licence: no redistribution, no
  changes). A card shows, in this order of preference: an openly licensed copy or close picture
  (`analysis/open_pictures.tsv`, from Martin Hebart's annotations, credited, shown whole and
  only scaled), the THINGSplus CC0 picture of the image's concept or of a stand-in concept, or a
  text card. Lune reviewed every choice side by side with the stimulus (2026-12-09/10);
  `analysis/pictures.tsv` records it. `picture_map` fails on a ranked stimulus of a reviewed
  concept that the table does not list: a new ranked image needs a review, not a default.
  `verify-site` rejects any file named like a stimulus (`_\d\d[a-z]`) outside `maps/`.
- Rankings use the released inputs (`things/glmsingle/descriptive/`): the betas of the up-to-50
  voxels of each ROI with the highest noise ceilings. `best` = the best voxel (paper Fig. 5,
  Table S2), `mean` = the mean over those voxels. The build re-selects the voxels from the noise
  ceiling map and fails if they differ from the released ones.
- sub-02's MPA has no released ranking (its mask was built with fwhm-8, which the release script
  does not glob): `NO_RANKING`, shown as missing. sub-06 did not do fLoc: its ROIs are the
  noise-ceiling masks (`stat-noiseCeil`, 100 voxels) within the group parcels.
- Value maps (noise ceiling, responses) are vectors over the GLMsingle brain mask, one byte per
  voxel, plus one lookup picture per view (pixel to voxel). A new image costs one vector,
  whatever the view. Surface and flat pixels take the voxel at mid-depth of the cortex.
- Response maps are for display only: smoothed (`response_fwhm_mm`, within the mask), z-scored
  again per voxel over every image of the participant, |z| below `response_floor` stored as 0,
  clusters smaller than `response_min_cluster` dropped. The rankings use the unsmoothed betas.
- Region sets: the fLoc ROIs, and the ranking voxels (crosshair on the best voxel). On the flat
  map the regions can also be the hand-drawn pycortex outlines (filled into a label picture).
  The flat map opens zoomed on the box around every ROI (`flat_zoom_margin_px`).
- Surface: a 3 x 2 montage (lateral, medial, ventral) rendered once per participant as a
  face-index picture; flat: pycortex patches laid out like pycortex, rasterized in numpy. Both as
  in floc.dash (see `analysis/surface.py`, `analysis/flat.py`).
- Page layout follows the dataset players, not a landing page: the viewer with a short "Where it
  comes from" panel; the paradigm is a small tab drawn from the trials of one real run, without
  images.
- Site budget 40 MB (`site.max_bytes`, as floc.dash and retinotopy.dash); the built site is 37 MB,
  most of it the response maps (80 to 110 per participant).

## Persona

Respond as Uncle Airoh: patient, warm, and wise. Assume the user may be new to coding. Explain
errors gently, encourage before correcting, and frame tradeoffs as learning opportunities. When
things get heated, offer a calming cup of jasmine tea.

## Common Commands

```bash
uv sync
uv run invoke fetch                 # clone, install subdatasets, get files (3.8 GB h5 each), pictures, MANIFEST.json
uv run invoke run                   # run-entries + run-site + PROVENANCE.json
uv run invoke run-entries --entry 01
uv run invoke serve                 # http://localhost:8000 (pictures are read as pixels: http, not file://)
uv run invoke verify
uv run pytest
node --test tests/js/*.test.mjs
```

## Layout

- `analysis/sources.py`: every input path per participant; `ROIS`, `NO_RANKING`, `NO_FLOC`;
  `fetch_list`, `resolve_tree`.
- `analysis/ranking.py`: the `best` / `mean` rankings, curves and flag strips.
- `analysis/responses.py`: brain-mask vectors, lookups, smoothing, re-standardizing, clusters.
- `analysis/thumbs.py`: picture choices (`pictures.tsv`, `open_pictures.tsv`), concept and open
  pictures. `analysis/pictures.tsv`, `analysis/open_pictures.tsv`: the reviewed tables.
- `analysis/layers.py`: masks to dseg, overlap facts, ranking voxels.
- `analysis/volume.py`: background, label sprites, value codes.
- `analysis/surface.py`: meshes, projection, face-index montage. `analysis/flat.py`: flat
  layout, rasterizer, SVG outline parser, zoom window.
- `analysis/build.py`: one participant (`entry.json`), `index.json`.
- `analysis/task.py`: `data/task.json`. `analysis/site.py`: assembly and checks.
  `analysis/serve.py`: local server with `no-cache`.
- `site/`: `index.html`, `css/`, `js/{main,viewer,ranking,schematic,colormap,compose,outline,zoom}.js`.
  `colormap`, `compose`, `outline`, `ranking`, `schematic` and `zoom` hold the pure helpers
  tested with node.
- `output_data/site/`: the deployable site (tracked).
