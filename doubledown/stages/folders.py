"""Stage 2 (planned 0.2): job folder templates.

Plan:
- Templates are JSON files in templates/ (e.g. templates/standard_shoot.json)
  listing folders such as  {job}/01_Footage/{date}/{camera}  and
  {job}/02_Audio, 03_Proxies, 04_Projects, 05_Exports.
- In the window the user picks a template and fills Job, Camera and Day once;
  the offload folder name is built from the template instead of typed.
- Creates folders only. Never moves or renames existing files; an existing
  folder is reused.
- Related tool to reuse ideas from: Folder_Structure_Creator.
"""
from ..pipeline import Stage


class FolderTemplateStage(Stage):
    key, title, planned_for = "folders", "Job folder template", "0.2"
    summary = "Build the job/day/camera folder tree from a template and offload into it."
