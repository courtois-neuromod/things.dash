# Source Data

The brain data are **registered-access CNeuroMod data**. Someone without credentials gets an
empty or partial `source_data/`: that means no permission, not a broken pipeline. The pictures
are public. Only `MANIFEST.json` is committed (see `source_data/.gitignore`).

`invoke fetch` (and `fetch-public`) retrieve; `run-*` only reads. fetch clones its own copy of
the superdataset; no other checkout is touched. The annexed files live on S3 remotes and need
`AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` in the environment. If a file cannot be retrieved,
fetch stops and lists it (also in `.fetch_failures.json`): nothing is skipped silently.

## `cneuromod.all/`

A `datalad clone` of https://github.com/courtois-neuromod/cneuromod.all at `cneuromod.ref`
(invoke.yaml). fetch installs five subdatasets and gets only the files that
`analysis/sources.py` lists, for each selected participant (sub-01, sub-02, sub-03, sub-06):

- `things/glmsingle/`:
  - `task-things_imgAnnotations.json`: the concept of every image and its manual face, body and
    scene flags.
  - `sub-0X/descriptive/`: per ROI, the released ranking inputs
    (`*_contrast-<cat>_roi-<ROI>_cutoff-*_nvox-*_stat-{betas,noiseCeilings}_desc-perImage_statseries.npy`:
    the betas of every image in the up-to-50 voxels of the ROI with the highest noise ceilings,
    and those noise ceilings) and `*_desc-perImage_labels.npy` (the image names). sub-02 has no
    MPA ranking.
  - `sub-0X/glmsingle/output/*_model-fitHrfGLMdenoiseRR_stat-imageBetas_desc-zscore_statseries.h5`:
    the z-scored betas of every image over the brain mask (about 3.8 GB per participant), and
    `*_stat-noiseCeilings_statmap.nii.gz`.
  - `sub-0X/glmsingle/input/*_label-brain_desc-unionNonNaN_mask.nii`: the brain mask, checked
    against the mask stored in the h5.
- `floc/rois/sub-0X/rois/task-derived/`: the seven fLoc ROIs (FFA, OFA, pSTS, PPA, OPA, MPA,
  EBA), `*_stat-tscores_*_ratio-0.3_desc-unsmooth_mask.nii.gz`. sub-06 did not do fLoc: its ROIs
  are `*_stat-noiseCeil_*_nvox-100_fwhm-3_mask.nii.gz` (the 100 voxels with the highest THINGS
  noise ceilings within each group parcel). The cutoff and voxel count are in the names, so the
  names are globbed. All on the THINGS functional grid.
- `anat/smriprep/sub-0X/anat/`: `desc-preproc_T1w` (the volume background) and
  `hemi-{L,R}_{inflated,pial,smoothwm}.surf.gii` (fsnative meshes in T1w space).
- `anat/pycortex/db/sub-0X/`: `surfaces/flat_{lh,rh}.gii`, `surface-info/{curvature,sulcaldepth}.npz`
  and `overlays.svg` (the hand-drawn ROI outlines, layer `rois/shapes`; sub-06's has none of the
  seven ROIs).
- `things/bids/`: `task-things_bold.json` (acquisition facts) and the events of
  `sub-01/ses-01/func/*_run-01_events.tsv` (the Paradigm tab).

## `thingsplus/`

`images_THINGSplus-CC0.zip` (osf.io/jum2f, 1.2 GB), downloaded by `invoke fetch-public`: one
public-domain picture per THINGS concept (Stoinski et al. 2024). Never the THINGS stimuli.

## `open_pictures/`

The openly licensed pictures of `analysis/open_pictures.tsv`, one `<file>.jpg` per row,
downloaded by `invoke fetch-public` from their `image_url` (mostly Wikimedia Commons).

## `MANIFEST.json`

Written by fetch (airoh `record_sources`): the commit of the superdataset and of each subdataset.
