"""Where every input of the dashboard lives in the cneuromod.all checkout.

All paths are relative to the superdataset root (`source_data/cneuromod.all`). `subject_sources`
resolves them for one subject; `fetch_list` lists what `invoke fetch` gets. Patterns with `*` are
globbed after the subdataset is installed (ROI and ranking file names carry a per-file cutoff and
voxel count).
"""

from pathlib import Path

SUBJECTS = ("01", "02", "03", "06")

# The seven fLoc ROIs, in display order: (key, name, category, full name). `category` is the
# contrast tag of the file names (face, scene, body).
ROIS = (
    ("FFA", "FFA", "face", "Fusiform face area"),
    ("OFA", "OFA", "face", "Occipital face area"),
    ("pSTS", "pSTS", "face", "Posterior superior temporal sulcus"),
    ("PPA", "PPA", "scene", "Parahippocampal place area"),
    ("OPA", "OPA", "scene", "Occipital place area"),
    ("MPA", "MPA", "scene", "Medial place area"),
    ("EBA", "EBA", "body", "Extrastriate body area"),
)
ROI_KEYS = tuple(r[0] for r in ROIS)

# ROIs with no released image ranking: sub-02's MPA mask was built with fwhm-8, which the
# released ranking script (glob `*_fwhm-5_ratio-0.3_*`) does not pick up.
NO_RANKING = {"02": ("MPA",)}

# sub-06 did not do fLoc: its ROIs are noise-ceiling masks within the group parcels.
NO_FLOC = ("06",)

GLMSINGLE = "things/glmsingle"
BIDS = "things/bids"
ROIS_DS = "floc/rois"
SMRIPREP = "anat/smriprep"
PYCORTEX = "anat/pycortex"
SUBDATASETS = (GLMSINGLE, BIDS, ROIS_DS, SMRIPREP, PYCORTEX)

ANNOTATIONS = f"{GLMSINGLE}/task-things_imgAnnotations.json"

# The run drawn in the Paradigm tab and its BOLD sidecar (acquisition facts).
TASK_RUN = f"{BIDS}/sub-01/ses-01/func/sub-01_ses-01_task-things_run-01_events.tsv"
TASK_SIDECAR = f"{BIDS}/task-things_bold.json"


def roi_mask(sub, key, cat):
    derived = f"{ROIS_DS}/sub-{sub}/rois/task-derived/sub-{sub}_task-floc_space-T1w"
    if sub in NO_FLOC:
        return (f"{derived}_stat-noiseCeil_contrast-{cat}_roi-{key}_cutoff-*_nvox-100_fwhm-3"
                "_mask.nii.gz")
    return f"{derived}_stat-tscores_contrast-{cat}_roi-{key}_*_ratio-0.3_desc-unsmooth_mask.nii.gz"


def ranked_rois(sub):
    return tuple(r for r in ROIS if r[0] not in NO_RANKING.get(sub, ()))


def subject_sources(sub):
    """{kind: path or pattern} for one subject (native T1w space)."""
    glm = f"{GLMSINGLE}/sub-{sub}"
    desc = f"{glm}/descriptive/sub-{sub}_task-things"
    model = f"{glm}/glmsingle/output/sub-{sub}_task-things_space-T1w_model-fitHrfGLMdenoiseRR"
    anat = f"{SMRIPREP}/sub-{sub}/anat/sub-{sub}"
    db = f"{PYCORTEX}/db/sub-{sub}"
    return {
        "rois": {key: roi_mask(sub, key, cat) for key, _, cat, _ in ROIS},
        "ranking": {
            key: {stat: f"{desc}_space-T1w_contrast-{cat}_roi-{key}_cutoff-*_nvox-*"
                        f"_stat-{stat}_desc-perImage_statseries.npy"
                  for stat in ("betas", "noiseCeilings")}
            for key, _, cat, _ in ranked_rois(sub)},
        "labels": f"{desc}_desc-perImage_labels.npy",
        "image_betas": f"{model}_stat-imageBetas_desc-zscore_statseries.h5",
        "noise_ceiling": f"{model}_stat-noiseCeilings_statmap.nii.gz",
        "brain_mask": f"{glm}/glmsingle/input/sub-{sub}_task-things_space-T1w_label-brain"
                      "_desc-unionNonNaN_mask.nii",
        "t1": f"{anat}_desc-preproc_T1w.nii.gz",
        "surfaces": {f"{surf}_{h}": f"{anat}_hemi-{h}_{surf}.surf.gii"
                     for surf in ("inflated", "pial", "smoothwm") for h in "LR"},
        "flat": {h: f"{db}/surfaces/flat_{hh}.gii" for h, hh in (("L", "lh"), ("R", "rh"))},
        "curvature": f"{db}/surface-info/curvature.npz",
        "sulc": f"{db}/surface-info/sulcaldepth.npz",
        "overlays_svg": f"{db}/overlays.svg",
    }


def task_sources():
    return {"run": TASK_RUN, "sidecar": TASK_SIDECAR}


def _flatten(tree):
    if isinstance(tree, str):
        yield tree
    else:
        for value in tree.values():
            yield from _flatten(value)


def fetch_list(entries=SUBJECTS):
    """Every path or pattern needed by the selected subjects, the annotations and the task tab."""
    out = [ANNOTATIONS, *_flatten(task_sources())]
    for entry in entries:
        out.extend(_flatten(subject_sources(entry)))
    return sorted(set(out))


def resolve(root, pattern):
    """The one file matching `pattern` under `root` (an error if none or several)."""
    root = Path(root)
    if "*" not in pattern:
        return root / pattern
    hits = sorted(root.glob(pattern))
    if len(hits) != 1:
        raise FileNotFoundError(f"{pattern}: {len(hits)} matches, expected one")
    return hits[0]


def resolve_tree(root, tree):
    """`tree` with every pattern resolved to a Path."""
    if isinstance(tree, str):
        return resolve(root, tree)
    return {k: resolve_tree(root, v) for k, v in tree.items()}
