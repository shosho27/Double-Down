"""Stage 4 (planned 0.4): hand off to shosho-mam.

Plan:
- After a PASS, add the primary verified copy folder to shosho-mam's
  config/watched_folders.json (the user points Double Down at the MAM folder
  once in settings), then optionally start a MAM scan.
- Write the offload's checksums where the MAM can import them, so it can show
  "verified on ingest" without hashing the media again.
- Keeps shosho-mam's rule intact: the MAM still never copies or moves media.
"""
from ..pipeline import Stage


class MamStage(Stage):
    key, title, planned_for = "mam", "Send to shosho-mam", "0.4"
    summary = "Add the verified copy to shosho-mam's watched folders and pass along checksums."
