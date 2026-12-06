# PyInstaller spec - build with ./build_app.sh
import os
VERSION = open("VERSION").read().strip()
ICON = "assets/icon/AppIcon.icns" if os.path.exists("assets/icon/AppIcon.icns") else None
datas = [("VERSION", ".")] + [(f"assets/{d}/{n}", f"assets/{d}")
                              for d, n in (("logo", "logo.png"), ("icon", "AppIcon.png"))
                              if os.path.exists(f"assets/{d}/{n}")]

a = Analysis(["app.py"], pathex=["."], datas=datas,
             excludes=["tkinter", "PySide6.QtQml", "PySide6.QtQuick",
                       "PySide6.QtWebEngineCore", "PySide6.QtMultimedia",
                       "PySide6.QtPdf", "PySide6.Qt3DCore"])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Double Down",
          console=False, argv_emulation=False)
coll = COLLECT(exe, a.binaries, a.datas, name="Double Down")
app = BUNDLE(coll, name="Double Down.app", icon=ICON,
             bundle_identifier="com.shosho.doubledown",
             info_plist={"CFBundleName": "Double Down",
                         "CFBundleDisplayName": "Double Down",
                         "CFBundleShortVersionString": VERSION,
                         "CFBundleVersion": VERSION,
                         "NSHighResolutionCapable": True,
                         "NSRemovableVolumesUsageDescription":
                             "Double Down reads camera cards so it can copy and verify them.",
                         "NSDocumentsFolderUsageDescription":
                             "Double Down copies cards into folders you choose.",
                         "NSDesktopFolderUsageDescription":
                             "Double Down copies cards into folders you choose.",
                         "LSMinimumSystemVersion": "11.0"})
