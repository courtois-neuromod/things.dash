"""The Paradigm tab's data (`data/task.json`): the trials of one real run and the acquisition
facts of the task's BOLD sidecar. No image is used: trials are drawn by condition."""

import json
from pathlib import Path

import pandas as pd

SOURCE = "sub-01, ses-01, run 1"


def run_trials(events_tsv):
    """[{onset, duration, subcondition, repetition, response, error}] of one run's events.tsv.
    `response` is the first key press mapped to 2 = seen (sure), 1 = seen (unsure),
    -1 = unseen (unsure), -2 = unseen (sure); None when no answer was recorded."""
    ev = pd.read_csv(events_tsv, sep="\t")
    out = []
    for _, row in ev.iterrows():
        resp = row["response"]
        err = row["error"]
        out.append({"onset": round(float(row["onset"]), 2),
                    "duration": round(float(row["duration"]), 2),
                    "condition": str(row["condition"]),
                    "subcondition": str(row["subcondition"]),
                    "repetition": int(row["repetition"]),
                    "response": None if pd.isna(resp) else int(resp),
                    "error": None if pd.isna(err) else bool(err == True)})  # noqa: E712
    return out


def task_json(run, sidecar, out_path):
    side = json.loads(Path(sidecar).read_text())
    trials = run_trials(run)
    onsets = [t["onset"] for t in trials]
    content = {
        "source": SOURCE,
        "tr_s": side["RepetitionTime"], "echo_time_s": side.get("EchoTime"),
        "flip_angle": side.get("FlipAngle"),
        "multiband": side.get("MultibandAccelerationFactor"),
        "scanner": f"{side.get('Manufacturer', 'Siemens')} {side.get('ManufacturersModelName', '')}"
                   .replace("_", " ").strip(),
        "field_t": side.get("MagneticFieldStrength"),
        "n_trials": len(trials),
        "trial_s": round(onsets[1] - onsets[0], 2) if len(onsets) > 1 else None,
        "image_s": trials[0]["duration"] if trials else None,
        "trials": trials,
    }
    Path(out_path).write_text(json.dumps(content, indent=1) + "\n")
    return content
