"""Stage 3 (planned 0.3): proxies and transcodes.

Plan:
- After a PASS, queue video files from ONE verified copy (never the card)
  for proxy or delivery encodes into {job}/03_Proxies.
- Reuse HAP Transcoder's ffmpeg presets (ProRes Proxy/LT, H.264, HAP) by
  calling its converter module or a bundled ffmpeg, not by copying its code.
- Runs in the background with its own progress row and log lines; a failed
  encode never changes the offload result.
"""
from ..pipeline import Stage


class TranscodeStage(Stage):
    key, title, planned_for = "transcode", "Proxies / transcodes", "0.3"
    summary = "Make proxies or delivery files from the verified copy (HAP Transcoder presets)."
