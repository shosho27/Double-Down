"""The ingest pipeline: an ordered list of stages that run after one another.

Stage 1 (offload) is built. The others are planned slots: each has its own
module in doubledown/stages/ that says what it will do, so they can be built
one at a time without reshaping the app. A stage receives the Job (what was
offloaded and where) and returns it, adding what it produced.

Rule: no stage runs unless the offload before it PASSED. Later stages only
read the verified copies; none of them touch the card.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional


@dataclass
class Job:
    source: Path
    destinations: list[Path]
    label: str
    offload: object = None                     # offload.OffloadResult once stage 1 ran
    outputs: dict = field(default_factory=dict)  # stage key -> what it produced (paths, notes)

    @property
    def copies(self) -> list[Path]:
        """The verified copy folders, <dest>/<label>, one per destination."""
        return [d / self.label for d in self.destinations]


class Stage:
    key = ""
    title = ""
    summary = ""
    ready = False        # True once the stage is built and tested
    planned_for = ""     # version it is planned for

    def run(self, job: Job, log: Callable[[str], None]) -> Job:
        raise NotImplementedError(f"{self.title} is planned for {self.planned_for}, not built yet")


class OffloadStage(Stage):
    key, title, ready, planned_for = "offload", "Verified offload", True, "0.1"
    summary = "Copy the card to one or two drives and check every file with a checksum."

    def run(self, job: Job, log: Callable[[str], None]) -> Job:
        from .offload import run_offload
        job.offload = run_offload(job.source, job.destinations, job.label, log=log)
        return job


def all_stages() -> list[Stage]:
    from .stages import folders, mam, premiere, transcode
    return [OffloadStage(), folders.FolderTemplateStage(), transcode.TranscodeStage(),
            mam.MamStage(), premiere.PremiereStage()]


def run(job: Job, log: Callable[[str], None] = print, only: Optional[list[str]] = None) -> Job:
    for stage in all_stages():
        if only and stage.key not in only:
            continue
        if not stage.ready:
            log(f"Skipping {stage.title}: planned for {stage.planned_for}.")
            continue
        if stage.key != "offload" and not (job.offload and job.offload.passed):
            log(f"Stopping before {stage.title}: the offload did not pass.")
            break
        job = stage.run(job, log)
    return job


def describe() -> str:
    lines = ["Double Down pipeline:"]
    for i, s in enumerate(all_stages(), 1):
        state = "ready" if s.ready else f"planned {s.planned_for}"
        lines.append(f"  {i}. {s.title:24} [{state}]  {s.summary}")
    return "\n".join(lines)
