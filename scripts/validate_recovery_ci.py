#!/usr/bin/env python3
"""Check that the two independent labs cover each offline drill exactly once."""

from collections import Counter
from pathlib import Path
import shlex
import sys

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server/recovery"))
from ci_rehearsals import EVIDENCE

JOBS = ("recovery-backups", "recovery-continuity")
IMAGE_DRILLS = {"provision", "hosting"}
DIRECT = ("", " --loss", " --monitor", " --reconcile")
LAB = shlex.split(
    "runuser -u recovery -- env -i HOME=/home/recovery "
    "PATH=/home/recovery/venv/bin:/home/recovery/pgsql/bin:$PATH"
)
GUARD = "${{ !cancelled() && steps.build_lab.outcome == 'success' }}"


def validate(jobs):
    expected = Counter(f"python3 recovery/ci_rehearsals.py {key}" for key in EVIDENCE.keys() - IMAGE_DRILLS)
    expected.update("./recovery/rehearse.sh" + option for option in DIRECT)
    actual = Counter()
    setup = None
    for name in JOBS:
        job = jobs[name]
        if any(key in job for key in ("needs", "if", "strategy", "concurrency", "continue-on-error")):
            raise ValueError(f"{name} must be an independent, unconditional job")
        steps = job["steps"]
        [build] = [i for i, step in enumerate(steps) if step.get("id") == "build_lab"]
        lab = (job["runs-on"], job["container"], job["defaults"], steps[:build + 1])
        if setup is not None and lab != setup:
            raise ValueError("Recovery labs must have identical setup")
        setup = lab
        drills = steps[build + 1:]
        if not drills or job["timeout-minutes"] != 30:
            raise ValueError(f"{name} needs drills and a 30-minute limit")
        for step in drills:
            if step.get("if") != GUARD or step.get("continue-on-error"):
                raise ValueError(f"Unexpected failure handling in {step['name']}")
            args = shlex.split(step["run"].replace("\\\n", ""))
            if args[:len(LAB)] != LAB or step.get("working-directory") != "/home/recovery/server":
                raise ValueError(f"Expected an isolated lab for {step['name']}")
            actual[shlex.join(args[len(LAB):])] += 1
        print(f"{name}: {len(drills)} drills")

    if actual != expected:
        raise ValueError(f"Missing: {expected - actual}. Extra or repeated: {actual - expected}")


if __name__ == "__main__":
    workflow = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text())
    validate(workflow["jobs"])
