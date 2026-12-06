# Architecture

```
Double-Down/
├── app.py                      Starts the window (PyInstaller entry point)
├── VERSION                     Single version number, shown in UI, CLI, reports, Info.plist
├── doubledown/
│   ├── __init__.py             APP_NAME, VERSION
│   ├── __main__.py             python3 -m doubledown  (command line)
│   ├── offload.py              Stage 1: scan, copy, verify, reports, MHL, CLI, self-check
│   ├── pipeline.py             Job, Stage base class, stage order, run rules
│   ├── stages/                 Planned stages 2–5, one module each, with their design notes
│   │   ├── folders.py
│   │   ├── transcode.py
│   │   ├── mam.py
│   │   └── premiere.py
│   └── ui/
│       └── main_window.py      PySide6 window, worker thread, session log, Copy log
├── templates/                  Folder templates for stage 2 (draft)
├── assets/logo/, assets/icon/  Shane's artwork goes here
├── tests/                      unittest suite (no Qt needed for core tests)
├── docs/                       Roadmap, architecture, safety rules
├── DoubleDown.spec             PyInstaller spec (bundle id com.shosho.doubledown)
└── build_app.sh                Tests, build, ad-hoc sign, --version and --self-check
```

## How a run flows

1. The window collects source, destinations, folder name and checksum, then starts a `Worker` thread.
2. `offload.run_offload` checks the plan (folders exist, no overlap, enough space), scans the source, and copies each file once to every destination via `.ddpart` temp files.
3. A verify pass re-reads every copy (asking the OS to bypass its cache) and compares checksums.
4. Reports are written per destination; the result returns to the window for the PASS/FAIL banner.
5. Later: `pipeline.run` continues with the next ready stage only if the offload passed.

## Adding a stage

1. Fill in the stage's module in `doubledown/stages/`, implement `run(job, log)`, set `ready = True`.
2. Add tests in `tests/`.
3. Add its controls to the window and a line to `CHANGELOG.md`; bump `VERSION`.
