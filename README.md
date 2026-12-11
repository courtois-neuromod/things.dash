# things.dash

A static page about CNeuroMod-THINGS, laid out like the CNeuroMod dataset players: for each face,
place and body region (FFA, OFA, pSTS, PPA, OPA, MPA, EBA) of sub-01, sub-02, sub-03 and sub-06,
the THINGS images with the strongest response, and the whole-brain response to each of them, in
volume, cortical surface and flat-map views. Built with [`airoh`](https://pypi.org/project/airoh/)
on the [`invoke`](https://www.pyinvoke.org/) task runner. The brain data are registered-access
CNeuroMod data.

The THINGS photographs may not be redistributed, so the page never shows them. Each image card
shows an openly licensed copy or close picture (credited), the public-domain THINGSplus picture
of its concept or of a closer one, or a text card. Every choice was reviewed by hand against the
stimulus (`analysis/pictures.tsv`, `analysis/open_pictures.tsv`).

The viewer uses the brainsprite approach. Each participant has one background picture per view
and one lossless label picture per region set and view. A value map (the noise ceiling, the
response to one image) is one small vector over the brain-mask voxels, gathered into the view on
screen through a lookup picture, so a new image costs one file whatever the view. The Python
builders and the viewer library come from the pinned [`cndash`](../cneuromod.dash.code) package
and its pinned brainsprite. cndash itself is not changed.

## Setup

```bash
uv sync
```

Retrieval needs CNeuroMod credentials (`AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY`), see
[`source_data/CONTENT.md`](source_data/CONTENT.md).

## Tasks

| Task           | Description |
| -------------- | ----------- |
| `fetch`        | Clones cneuromod.all at `cneuromod.ref` into `source_data/`, installs five subdatasets, gets the files of the selected participants (`--entry`; each one's image betas are a 3.8 GB file), runs `fetch-public`, writes `MANIFEST.json` |
| `fetch-public` | The THINGSplus public-domain concept pictures (1.2 GB zip) into `source_data/thingsplus/`, and the openly licensed pictures of `analysis/open_pictures.tsv` into `source_data/open_pictures/` |
| `run-entries`  | Builds `output_data/site/data/<entry>/` for each participant, then the pictures of the ranked images (`data/open/`, `data/concepts/`), `data/task.json` and `data/index.json` |
| `run-site`     | Copies `site/` and `brainsprite.js` into `output_data/site/` |
| `run`          | `run-entries`, `run-site`, then `output_data/PROVENANCE.json` |
| `serve`        | Serves `output_data/site` on http://localhost:8000 (`--port`) |
| `verify-site`  | Checks the built site: size budget, no request to another origin, every file named by each `entry.json` present, three views per entry, a response map and a picture for every top image, credits of every open picture, no picture named like a THINGS stimulus |
| `verify`       | airoh's doc and config checks, then `verify-site` |
| `clean`        | Removes `output_data/site` |

```bash
uv run invoke fetch
uv run invoke run
uv run invoke serve
uv run pytest
node --test tests/js/*.test.mjs
```

## What the page shows

- **Image viewer**: participant, region set (the fLoc ROIs, or the up-to-50 voxels of each ROI
  the ranking uses), ranking (best voxel or ROI mean), view (volume, surface, flat). The image
  lane lists the top 10 images of the selected ROI; clicking one shows the brain's response to
  it (smoothed 5 mm, z-scored again per voxel, |z| ≥ 1 in clusters of at least 10 voxels).
  Clicking a region in the brain ranks its images.
- **Noise ceiling**: the GLMsingle noise ceiling over the brain.
- **Distributions**: per ROI, the ranked responses of every image with its face, body and scene
  flags, as in Fig. 5 of St-Laurent et al. (2026).
- **Paradigm**: the trials of one real run (sub-01, ses-01, run 1) and acquisition facts.

sub-06 did not do fLoc: its regions are noise-ceiling masks within the group parcels. sub-02 has
no released MPA ranking.

## Output

`output_data/site/` is a self-contained static site, about 37 MB. Formats are in
[`output_data/CONTENT.md`](output_data/CONTENT.md) and the module docstrings of `analysis/`.
