"""Stage 5 (planned 0.5): Premiere project with bins.

Plan:
- Write an FCP7 XML (xmeml) that Premiere imports as bins: one bin per
  camera/card, plus a Selects bin, pointing at the verified copy (or proxies).
- Reuse the xmeml writer approach from Atomos-To-Premiere; Atomos takes keep
  using that tool's converter.
- Ideas from Premiere_Selects_Builder for the Selects bin.
"""
from ..pipeline import Stage


class PremiereStage(Stage):
    key, title, planned_for = "premiere", "Premiere bins", "0.5"
    summary = "Write an XML Premiere imports as bins for each card, plus a Selects bin."
