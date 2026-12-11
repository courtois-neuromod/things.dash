"""Every invoke task is listed in README.md (airoh's task_list check reads tasks.py statically)."""

from pathlib import Path

from invoke import Collection

import tasks


def test_every_task_is_in_the_readme():
    readme = Path("README.md").read_text()
    names = Collection.from_module(tasks).task_names
    missing = [n for n in names if f"`{n}`" not in readme]
    assert not missing, f"tasks missing from README.md: {missing}"
