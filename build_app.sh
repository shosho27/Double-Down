#!/bin/bash
# Build "Double Down.app" (ad-hoc signed, this machine only).
# Same recipe as Atomos-To-Premiere/build_app.sh: Qt's helper apps are
# stripped before signing or codesign fails on their symlinks.
set -euo pipefail
cd "$(dirname "$0")"
APP="dist/Double Down.app"

if [[ ! -x .venv/bin/pyinstaller ]]; then
    python3 -m venv .venv
    .venv/bin/pip install -q PySide6-Essentials pyinstaller xxhash
fi

.venv/bin/python -m unittest discover -s tests

rm -rf build dist
.venv/bin/pyinstaller --noconfirm DoubleDown.spec

for helper in Assistant Designer Linguist; do
    rm -rf "$APP/Contents/Resources/PySide6/$helper.app" \
           "$APP/Contents/Frameworks/PySide6/$helper.app" \
           "$APP/Contents/Frameworks/PySide6/${helper}__dot__app"
done
rm -rf "$APP/Contents/Frameworks/PySide6/qml" "$APP/Contents/Resources/PySide6/qml"

codesign --force --deep -s - "$APP"
codesign --verify --deep "$APP" && echo "signed ad-hoc (this machine only)"

"$APP/Contents/MacOS/Double Down" --version
"$APP/Contents/MacOS/Double Down" --self-check

rm -rf "Double Down.app"
ditto "$APP" "Double Down.app"
du -sh "Double Down.app"
