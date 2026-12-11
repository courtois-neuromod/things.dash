# Output Data

Written by `invoke run`. Tracked: the site is the deliverable.

## `site/`

A self-contained static site (no request to another origin), served by `invoke serve`.
`index.html`, `css/`, `js/` are copies of `site/`. `brainsprite.js` comes from the pinned
brainsprite package (its version in `build.json`).

### `site/data/index.json`

`entries` (`id`, `label`); `pictures`: for every ranked image, the picture its card shows (a
concept of `concepts/`, `open:<id>` for an open picture, or `null` for a text card); `concepts`:
the pictures in `concepts/`; `open`: per open picture `file`, `concept`, `author`, `licence`,
`licence_url`, `source`.

### `site/data/task.json`

The Paradigm tab: the trials of sub-01 ses-01 run 1 (`onset`, `duration`, `condition`,
`subcondition`, `repetition`, `response`, `error`) and acquisition facts from the BOLD sidecar.

### `site/data/concepts/`, `site/data/open/`

`<concept>.webp`: THINGSplus public-domain concept pictures, 96 px squares.
`<file>.webp`: openly licensed pictures, whole, scaled to fit 128 px. Outside the response maps,
no file is named like a THINGS stimulus (`verify-site` checks it).

### `site/data/<entry>/`

One folder per participant (`sub-01`, `sub-02`, `sub-03`, `sub-06`), in its T1w space:

- `entry.json`: `views` (`volume`, `surface`, `flat`: each `bg_file`, `lookup_file` and
  `sprite` descriptor; the volume also `bg_sprite`; the flat view `zoom`, and `hand` when the
  participant has hand-drawn outlines), `layers` (`rois` and `selected`: `files` per view and
  `rois` with `nvox`, `nvox_shown`, `overlap_lost`, `centroid_mm`, `surface_center`,
  `flat_center`, `color`), `noise_ceiling`, `responses` (`clip`, `floor`, `fwhm_mm`,
  `min_cluster`, `maps` per image), `rankings` (per ROI: `best` and `mean`, each `top`, `curve`,
  `flagcodes`) and `missing_rankings`.
- `bg.webp`, `surf_bg.webp`, `flat_bg.webp`: the three backgrounds.
- `labels_<set>.png`, `surf_labels_<set>.png`, `flat_labels_<set>.png`: lossless label sprites
  (R + 256 G = ROI index + 1); `flat_labels_hand.png`: the hand-drawn outlines, filled.
- `lookup.webp`, `surf_lookup.webp`, `flat_lookup.webp`: lossless RGB, pixel to brain-mask voxel
  (R + 256 G + 65536 B = voxel index + 1).
- `maps/noise_ceiling.webp`, `maps/<image>.webp`: one value code per brain-mask voxel, row by
  row, `v = (byte - 128) / 127 * clip`, 0 = no data (`analysis/responses.py`).

## `PROVENANCE.json`

Written by `run` (airoh `record_run`): project commit, environment, manifest, checksums of
every output. Changes on every run.
