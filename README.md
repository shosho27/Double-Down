# Double Down

Copies a camera card (or any folder) to two drives and checks that every file arrived intact.

Version is in [`VERSION`](VERSION) and is shown in the window title and header.

## What it does

1. Reads each file on the card once and writes it to Destination 1 and Destination 2 at the same time.
2. Computes a checksum while reading.
3. Re-reads every copy from disk and compares its checksum with the card's.
4. Shows **PASS** only when every file on every destination matches.
5. Writes a report into each destination.

The card is only read. Nothing on it is changed or deleted, and Double Down never erases or formats cards.

### Safety rules

- **Never overwrites.** If a file already exists on a destination and matches the card, it counts as verified. If it differs, it is reported as a conflict and left alone.
- **Safe to re-run.** If an offload stops partway, run it again with the same folder name. Finished files are checked and skipped; only the missing ones are copied.
- Files are written under a temporary `.ddpart` name and renamed only once fully written. Cancel or an error removes them.
- Modified dates are kept. macOS junk (`.DS_Store`, `._*`, `.Spotlight-V100`, `.Trashes`, `.fseventsd`) is skipped.
- Refuses to start if a destination lacks space or overlaps the source.

### What it writes

Each destination gets `<Folder name>/` holding the card's contents, plus:

| File | Contents |
| --- | --- |
| `<name>_<time>.mhl` | MHL 1.1 hash list of verified files, readable by other offload tools |
| `_DoubleDown/<name>_<time>_report.txt` | Result, source, destinations, timing, problems and every file's checksum |
| `_DoubleDown/<name>_<time>_manifest.csv` | One row per file: size, status, card and destination checksums |

### Checksums

`xxh64` (fast, the default when the `xxhash` package is installed, which the app build includes), `md5`, `sha256` or `blake2b`.

## Use the app

1. Open **Double Down.app**.
2. Drop the card on the window, or click **Choose…** next to Source.
3. Pick Destination 1 and Destination 2. Both are remembered for next time.
4. Check the folder name (defaults to `date_cardname`) and click **Start offload**.
5. Wait for the green **PASS** banner. **Show report** reveals the report in Finder. **Copy log** copies the session log for troubleshooting.

macOS may ask for access to removable volumes or folders the first time. The prompt names **Double Down**.

## Command line

```sh
python3 -m doubledown /Volumes/A001 /Volumes/RAID/Jobs /Volumes/Shuttle --label 2026-12-06_A001
python3 -m doubledown --version
python3 -m doubledown --self-check
python3 -m doubledown --stages      # which pipeline stages are built
```

Exit code is 0 only on PASS.

## Build

Requires Python 3 on a Mac.

```sh
./build_app.sh
```

This creates a virtual environment, installs PySide6, PyInstaller and xxhash, runs the tests, builds and ad-hoc signs `Double Down.app`, then runs its `--version` and `--self-check`.

Run from source without building:

```sh
python3 -m venv .venv && .venv/bin/pip install PySide6-Essentials xxhash
.venv/bin/python app.py
```

Tests: `python3 -m unittest discover -s tests`

## Artwork

Logo goes in `assets/logo/`, app icon in `assets/icon/` (see [assets/README.md](assets/README.md)).

## Project layout and plans

- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): folder layout and how a run flows.
- [docs/ROADMAP.md](docs/ROADMAP.md): the five pipeline stages. Offload is built; folder templates, proxies, shosho-mam hand-off and Premiere bins each have a planned slot in `doubledown/stages/`.
- [docs/SAFETY.md](docs/SAFETY.md): rules every stage keeps.
