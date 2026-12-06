"""Double Down core: verified camera-card offload.

Copies a source folder (a camera card, field drive or any folder) to one or
two destinations, reading the source once. Every file is checksummed while it
is read, written to a temporary name, then renamed. A second pass re-reads
each destination copy from disk and compares its checksum with the source.

Safety rules:
- The source is only read. Nothing on it is changed or deleted.
- An existing destination file is never overwritten. If it already matches
  the source it counts as verified; if it differs it is reported and left
  alone.
- Each destination gets a text report and CSV under <label>/_DoubleDown/ and
  an MHL hash list at the top of <label>/.

Standard library only, so it runs on any Mac with Python 3.
"""

from __future__ import annotations

import csv
import hashlib
import os
import shutil
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional
from xml.sax.saxutils import escape

APP_NAME = "Double Down"
REPORT_DIR = "_DoubleDown"
PART_SUFFIX = ".ddpart"
CHUNK = 8 * 1024 * 1024

# Files and folders that macOS or cameras create and nobody wants copied.
JUNK_NAMES = {".DS_Store", ".Spotlight-V100", ".Trashes", ".fseventsd",
              ".TemporaryItems", ".DocumentRevisions-V100", "System Volume Information"}


def _version() -> str:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    try:
        return (base / "VERSION").read_text().strip()
    except OSError:
        return "0.0.0"


VERSION = _version()


def available_algorithms() -> list[str]:
    algos = ["xxh64"] if _xxhash() else []
    return algos + ["md5", "sha256", "blake2b"]


def _xxhash():
    try:
        import xxhash  # optional, much faster
        return xxhash
    except ImportError:
        return None


def new_hasher(algo: str):
    if algo == "xxh64":
        mod = _xxhash()
        if not mod:
            raise ValueError("xxh64 needs the xxhash package (pip install xxhash)")
        return mod.xxh64()
    if algo not in ("md5", "sha256", "blake2b"):
        raise ValueError(f"Unknown checksum: {algo}")
    return hashlib.new(algo)


def is_junk(name: str) -> bool:
    return name in JUNK_NAMES or name.startswith("._") or name.endswith(PART_SUFFIX)


def default_label(source: Path, when: Optional[datetime] = None) -> str:
    when = when or datetime.now()
    name = source.resolve().name or "Card"
    return f"{when:%Y-%m-%d}_{name}"


@dataclass
class SourceFile:
    rel: str          # path relative to source, with "/" separators
    size: int
    mtime: float


@dataclass
class FileResult:
    rel: str
    size: int
    source_hash: str = ""
    dest_hashes: dict = field(default_factory=dict)   # dest root -> hash
    status: str = "pending"   # verified | already_verified | mismatch | conflict | error | cancelled
    message: str = ""


@dataclass
class OffloadResult:
    source: str
    destinations: list
    label: str
    algo: str
    started: datetime
    finished: Optional[datetime] = None
    files: list = field(default_factory=list)
    cancelled: bool = False
    fatal: str = ""

    @property
    def total_bytes(self) -> int:
        return sum(f.size for f in self.files)

    @property
    def failures(self) -> list:
        return [f for f in self.files if f.status not in ("verified", "already_verified")]

    @property
    def passed(self) -> bool:
        return not self.fatal and not self.cancelled and bool(self.files) and not self.failures

    @property
    def status_word(self) -> str:
        if self.cancelled:
            return "CANCELLED"
        if self.fatal:
            return "FAILED"
        if not self.files:
            return "NOTHING TO COPY"
        return "PASS" if self.passed else "FAIL"


class OffloadError(Exception):
    pass


def scan_source(source: Path) -> list[SourceFile]:
    files: list[SourceFile] = []
    for root, dirs, names in os.walk(source):
        dirs[:] = sorted(d for d in dirs if not is_junk(d))
        for name in sorted(names):
            if is_junk(name):
                continue
            p = Path(root) / name
            if p.is_symlink() or not p.is_file():
                continue
            st = p.stat()
            files.append(SourceFile(p.relative_to(source).as_posix(), st.st_size, st.st_mtime))
    return files


def check_plan(source: Path, destinations: list[Path], label: str) -> None:
    """Raise OffloadError if the offload can't start safely."""
    if not source.is_dir():
        raise OffloadError(f"Source is not a folder: {source}")
    if not destinations:
        raise OffloadError("Choose at least one destination.")
    if not label or "/" in label or label in (".", ".."):
        raise OffloadError(f"Not a usable folder name: {label!r}")
    src = source.resolve()
    seen = set()
    for d in destinations:
        if not d.is_dir():
            raise OffloadError(f"Destination is not a folder: {d}")
        dr = d.resolve()
        if dr in seen:
            raise OffloadError(f"Destination listed twice: {d}")
        seen.add(dr)
        target = dr / label
        if target == src or src in target.parents or target in src.parents:
            raise OffloadError(f"Destination overlaps the source: {target}")


def _hash_file(path: Path, algo: str, cancel: threading.Event) -> str:
    h = new_hasher(algo)
    with open(path, "rb", buffering=0) as f:
        _no_cache(f)
        while True:
            if cancel.is_set():
                raise _Cancelled()
            b = f.read(CHUNK)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def _no_cache(f) -> None:
    """Ask the OS to read from disk, not from memory, so verification is real."""
    try:
        import fcntl
        nocache = getattr(fcntl, "F_NOCACHE", 48 if sys.platform == "darwin" else None)
        if nocache is not None:
            fcntl.fcntl(f.fileno(), nocache, 1)
    except (ImportError, OSError):
        pass


def _drop_cache(path: Path) -> None:
    if hasattr(os, "posix_fadvise"):
        try:
            fd = os.open(path, os.O_RDONLY)
            try:
                os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
            finally:
                os.close(fd)
        except OSError:
            pass


class _Cancelled(Exception):
    pass


Log = Callable[[str], None]
Progress = Callable[[int, int, str], None]   # bytes_done, bytes_total, current file


def run_offload(source: Path, destinations: list[Path], label: str, algo: str = "md5",
                log: Log = print, progress: Optional[Progress] = None,
                cancel: Optional[threading.Event] = None,
                _after_write: Optional[Callable[[Path], None]] = None) -> OffloadResult:
    """Copy source into <dest>/<label>/ for each destination and verify every file."""
    cancel = cancel or threading.Event()
    source = Path(source)
    destinations = [Path(d) for d in destinations]
    result = OffloadResult(str(source), [str(d) for d in destinations], label, algo, datetime.now())
    new_hasher(algo)  # fail early on a bad algorithm

    try:
        check_plan(source, destinations, label)
        log(f"{APP_NAME} {VERSION}: offload {source} -> " + ", ".join(str(d / label) for d in destinations))
        files = scan_source(source)
        total = sum(f.size for f in files)
        log(f"Found {len(files)} files, {human_bytes(total)}. Checksum: {algo}.")
        for d in destinations:
            free = shutil.disk_usage(d).free
            if free < total:
                raise OffloadError(f"Not enough space on {d}: needs {human_bytes(total)}, has {human_bytes(free)}")
    except OffloadError as e:
        result.fatal = str(e)
        result.finished = datetime.now()
        log(f"Cannot start: {e}")
        return result

    roots = [d / label for d in destinations]
    done = 0
    work = (1 + len(roots)) * total or 1   # one read pass + one verify pass per destination

    def tick(n: int, name: str) -> None:
        nonlocal done
        done += n
        if progress:
            progress(min(done, work), work, name)

    try:
        # Pass 1: read the source once, write to every destination.
        for sf in files:
            fr = FileResult(sf.rel, sf.size)
            result.files.append(fr)
            if cancel.is_set():
                raise _Cancelled()
            _copy_one(source, roots, sf, fr, algo, cancel, tick, log, _after_write)

        # Pass 2: re-read every destination copy and compare.
        log("Verifying destination copies…")
        for fr in result.files:
            if fr.status != "copied":
                tick(fr.size * len(roots), fr.rel)
                continue
            fr.status = "verified"
            for root in roots:
                if cancel.is_set():
                    raise _Cancelled()
                if str(root) in fr.dest_hashes:   # already matched before copy
                    tick(fr.size, fr.rel)
                    continue
                target = root / fr.rel
                _drop_cache(target)
                try:
                    got = _hash_file(target, algo, cancel)
                except OSError as e:
                    got, fr.message = "", f"cannot read back {target}: {e}"
                fr.dest_hashes[str(root)] = got
                tick(fr.size, fr.rel)
                if got != fr.source_hash:
                    fr.status = "mismatch"
                    fr.message = fr.message or f"checksum differs in {root}"
                    log(f"MISMATCH {fr.rel} in {root}")
    except _Cancelled:
        result.cancelled = True
        for fr in result.files:
            if fr.status in ("pending", "copied"):
                fr.status, fr.message = "cancelled", "not verified"
        log("Cancelled. Partly copied files were removed; finished files were kept.")

    result.finished = datetime.now()
    for root in roots:
        try:
            paths = write_reports(result, root)
            log(f"Report: {paths[0]}")
        except OSError as e:
            log(f"Could not write report in {root}: {e}")
    log(summary_line(result))
    return result


def _copy_one(source, roots, sf, fr, algo, cancel, tick, log, after_write) -> None:
    src = source / sf.rel
    targets = [r / sf.rel for r in roots]

    # Never overwrite. Existing files must already match.
    existing = [t for t in targets if t.exists()]
    if existing:
        try:
            fr.source_hash = _hash_file(src, algo, cancel)
        except OSError as e:
            fr.status, fr.message = "error", f"cannot read source: {e}"
            log(f"ERROR {sf.rel}: {fr.message}")
            tick(sf.size, sf.rel)
            return
        for t, root in zip(targets, roots):
            if t.exists():
                h = _hash_file(t, algo, cancel)
                if h != fr.source_hash:
                    fr.status = "conflict"
                    fr.message = f"a different file already exists at {t}; left untouched"
                    log(f"CONFLICT {sf.rel}: {fr.message}")
                    tick(sf.size, sf.rel)
                    return
                fr.dest_hashes[str(root)] = h
        if len(existing) == len(targets):
            fr.status, fr.message = "already_verified", "already present and identical"
            log(f"Already there, verified: {sf.rel}")
            tick(sf.size, sf.rel)
            return

    to_write = [(t, r) for t, r in zip(targets, roots) if not t.exists()]
    parts = [t.with_name(t.name + PART_SUFFIX) for t, _ in to_write]
    outs = []
    try:
        for p in parts:
            p.parent.mkdir(parents=True, exist_ok=True)
            outs.append(open(p, "xb"))
        h = new_hasher(algo)
        with open(src, "rb", buffering=0) as f:
            _no_cache(f)
            while True:
                if cancel.is_set():
                    raise _Cancelled()
                b = f.read(CHUNK)
                if not b:
                    break
                h.update(b)
                for o in outs:
                    o.write(b)
                tick(len(b), sf.rel)
        for o in outs:
            o.flush()
            os.fsync(o.fileno())
            o.close()
        digest = h.hexdigest()
        if fr.source_hash and fr.source_hash != digest:
            raise OSError("source changed while it was being read")
        fr.source_hash = digest
        for p, (t, _) in zip(parts, to_write):
            os.utime(p, (sf.mtime, sf.mtime))
            os.replace(p, t)
            if after_write:
                after_write(t)
        fr.status = "copied"
    except _Cancelled:
        _cleanup(outs, parts)
        raise
    except OSError as e:
        _cleanup(outs, parts)
        fr.status, fr.message = "error", str(e)
        log(f"ERROR {sf.rel}: {e}")
        tick(sf.size, sf.rel)


def _cleanup(outs, parts) -> None:
    for o in outs:
        try:
            o.close()
        except OSError:
            pass
    for p in parts:
        try:
            p.unlink()
        except OSError:
            pass


# ---------------------------------------------------------------- reports

def human_bytes(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1000 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.2f} {unit}"
        n /= 1000
    return f"{n} B"


def summary_line(r: OffloadResult) -> str:
    secs = max((r.finished or datetime.now()).timestamp() - r.started.timestamp(), 0.001)
    ok = len(r.files) - len(r.failures)
    return (f"{r.status_word}: {ok}/{len(r.files)} files verified, {human_bytes(r.total_bytes)} "
            f"in {secs:.1f}s ({human_bytes(r.total_bytes / secs)}/s) to {len(r.destinations)} destination(s)")


def write_reports(r: OffloadResult, root: Path) -> list[Path]:
    out = root / REPORT_DIR
    out.mkdir(parents=True, exist_ok=True)
    stamp = r.started.strftime("%Y%m%d-%H%M%S")
    txt, csv_path, mhl = (out / f"{r.label}_{stamp}_report.txt",
                          out / f"{r.label}_{stamp}_manifest.csv",
                          root / f"{r.label}_{stamp}.mhl")   # MHL paths are relative to its folder

    lines = [f"{APP_NAME} {VERSION} offload report", "",
             f"Result:       {r.status_word}",
             f"Source:       {r.source}",
             f"Destinations: " + "; ".join(str(Path(d) / r.label) for d in r.destinations),
             f"Checksum:     {r.algo}",
             f"Started:      {r.started:%Y-%m-%d %H:%M:%S}",
             f"Finished:     {(r.finished or datetime.now()):%Y-%m-%d %H:%M:%S}",
             f"Summary:      {summary_line(r)}"]
    if r.fatal:
        lines.append(f"Error:        {r.fatal}")
    if r.failures:
        lines += ["", "Problems:"] + [f"  {f.status.upper():9} {f.rel}  {f.message}" for f in r.failures]
    lines += ["", "Files:"] + [f"  {f.status:16} {f.size:>14}  {f.source_hash}  {f.rel}" for f in r.files]
    txt.write_text("\n".join(lines) + "\n")

    with open(csv_path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["file", "size", "status", f"source_{r.algo}", f"dest_{r.algo}", "message"])
        for f in r.files:
            w.writerow([f.rel, f.size, f.status, f.source_hash, f.dest_hashes.get(str(root), ""), f.message])

    # MHL 1.1 hash list of the verified files in this destination.
    tag = {"md5": "md5", "sha256": "sha256", "xxh64": "xxhash64be", "blake2b": "blake2b"}[r.algo]
    now = datetime.now().strftime("%Y-%m-%dT%H:%M:%SZ")
    x = ['<?xml version="1.0" encoding="UTF-8"?>', '<hashlist version="1.1">',
         "  <creatorinfo>",
         f"    <tool>{escape(APP_NAME)} {escape(VERSION)}</tool>",
         f"    <startdate>{r.started:%Y-%m-%dT%H:%M:%S}</startdate>",
         f"    <finishdate>{(r.finished or datetime.now()):%Y-%m-%dT%H:%M:%S}</finishdate>",
         "  </creatorinfo>"]
    for f in r.files:
        dh = f.dest_hashes.get(str(root))
        if f.status in ("verified", "already_verified") and dh:
            mtime = datetime.fromtimestamp((root / f.rel).stat().st_mtime).strftime("%Y-%m-%dT%H:%M:%S")
            x += ["  <hash>", f"    <file>{escape(f.rel)}</file>", f"    <size>{f.size}</size>",
                  f"    <lastmodificationdate>{mtime}</lastmodificationdate>",
                  f"    <{tag}>{dh}</{tag}>", f"    <hashdate>{now}</hashdate>", "  </hash>"]
    x.append("</hashlist>")
    mhl.write_text("\n".join(x) + "\n")
    return [txt, csv_path, mhl]


# ---------------------------------------------------------------- CLI

def self_check() -> int:
    """Offload a small generated card to two temp folders and confirm it passes."""
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        card = t / "CARD"
        (card / "DCIM" / "100CLIP").mkdir(parents=True)
        (card / "DCIM" / "100CLIP" / "A001.MOV").write_bytes(os.urandom(3 * 1024 * 1024 + 7))
        (card / "DCIM" / "100CLIP" / "A001.XML").write_text("<clip/>")
        (card / ".DS_Store").write_bytes(b"junk")
        (t / "D1").mkdir(), (t / "D2").mkdir()
        r = run_offload(card, [t / "D1", t / "D2"], "selfcheck", "md5", log=lambda m: None)
        ok = r.passed and len(r.files) == 2
    print(f"{APP_NAME} {VERSION} self-check: {'OK' if ok else 'FAILED'}")
    return 0 if ok else 1


def main(argv: Optional[list[str]] = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="python3 -m doubledown", description=f"{APP_NAME}: verified card offload.")
    ap.add_argument("--version", action="version", version=f"{APP_NAME} {VERSION}")
    ap.add_argument("--self-check", action="store_true", help="run a quick built-in offload test")
    ap.add_argument("--stages", action="store_true", help="list pipeline stages and which are ready")
    ap.add_argument("source", nargs="?", type=Path)
    ap.add_argument("dest", nargs="*", type=Path, help="one or two destination folders")
    ap.add_argument("--label", help="folder name created in each destination (default: date_sourcename)")
    ap.add_argument("--checksum", default="xxh64" if _xxhash() else "md5", choices=available_algorithms())
    a = ap.parse_args(argv)
    if a.self_check:
        return self_check()
    if a.stages:
        from .pipeline import describe
        print(describe())
        return 0
    if not a.source or not a.dest:
        ap.error("give a source and at least one destination")
    if len(a.dest) > 2:
        ap.error("at most two destinations")
    stamp = lambda m: print(f"[{datetime.now():%H:%M:%S}] {m}", flush=True)
    r = run_offload(a.source, a.dest, a.label or default_label(a.source), a.checksum, log=stamp)
    return 0 if r.passed else 1


if __name__ == "__main__":
    sys.exit(main())
