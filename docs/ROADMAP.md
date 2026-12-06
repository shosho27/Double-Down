# Roadmap

Double Down grows from a verified offload tool into a shoot-day ingest pipeline. Each stage ships on its own, is tested, and only runs after the offload PASSED. Stage modules live in `doubledown/stages/`; `python3 -m doubledown --stages` prints what is ready.

| Stage | Version | Status | What it does | Builds on |
| --- | --- | --- | --- | --- |
| 1. Verified offload | 0.1 | **Built** | Card to one or two drives, checksum every file, reports + MHL | — |
| 2. Job folder template | 0.2 | Planned | Job/day/camera folder tree from a template; offload goes into it | Folder_Structure_Creator |
| 3. Proxies / transcodes | 0.3 | Planned | Proxy or delivery encodes from the verified copy | HAP-Transcoder presets |
| 4. Send to shosho-mam | 0.4 | Planned | Add copy to MAM watched folders, pass checksums along | shosho-mam |
| 5. Premiere bins | 0.5 | Planned | XML that Premiere imports as per-card bins plus Selects | Atomos-To-Premiere, Premiere_Selects_Builder |

## Next up for 0.1.x (before stage 2)

- Shane's logo and app icon in `assets/`.
- First real-card test on the Mac; confirm the permission prompt says "Double Down".
- Offload queue: line up several cards and run them one after another.
- Notification and sound when an offload finishes.
- Optional: eject the card after PASS (never format or erase).
- Re-verify an existing offload from its MHL later (e.g. before wiping a card).

## Not planned

- Erasing or formatting cards.
- Moving or renaming anything on the source.
