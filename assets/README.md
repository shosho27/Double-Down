# Artwork

Shane is supplying the logo and the app icon. They are separate assets.

| Put it here | Used for |
| --- | --- |
| `logo/logo.png` | Window header, left of the name. Transparent PNG, at least 72 px tall. |
| `icon/AppIcon.icns` | The built app's Finder and Dock icon (`build_app.sh` picks it up). |
| `icon/AppIcon.png` | Window icon when running from source. 1024 x 1024. |

Until they arrive the window shows the name only and the app uses the default icon. Nothing else needs changing when they are dropped in; rebuild with `./build_app.sh`.
