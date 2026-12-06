# Changelog

## 0.1.0 (2026-12-06)

- Project laid out as the `doubledown` package with a pipeline of five stages; offload is built, the other four are planned slots with design notes (`python3 -m doubledown --stages`).
- Docs: roadmap, architecture, safety rules. Asset slots for logo and app icon. Draft folder template.

- First version: verified offload of a card or folder to one or two destinations.
- Reads the source once, writes every destination, then re-reads each copy from disk and compares checksums (xxh64 when installed, MD5, SHA-256, BLAKE2b).
- Never overwrites: identical existing files count as verified, different ones are reported and left alone. Safe to re-run after an interruption.
- Partial files use a `.ddpart` name and are removed on cancel or error. Modified times are preserved. macOS junk files are skipped.
- Checks free space and refuses destinations that overlap the source.
- Per-destination text report, CSV manifest and MHL hash list.
- Window with version label, drag-and-drop source, remembered destinations, progress with time left, PASS/FAIL banner, session log with Copy log.
- `--version` and `--self-check` for the app and the command-line tool.
