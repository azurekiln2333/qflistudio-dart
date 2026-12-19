# Application icon contract and inventory

Read-only research. No product source, generated icon or workflow file was
changed. Every measurement below comes from committed bytes or the working
tree at `ba90a3a` plus two uncommitted paths.

## 0. Working-tree state that triggered this task

| Path | Git state | Size | SHA256 |
| --- | --- | --- | --- |
| `assets/app_icon.png` | modified, unstaged | 1,006,213 B, 1254x1254, colour type 2 (RGB, no alpha) | `ECE124B1A561C465DB15320E88A6BC149DF5E6FCB1EB520A596B74D7A2C87C2E` |
| `icon/QFLIDartWing.png` | untracked | 1,006,213 B, byte-identical to the file above | `ECE124B1...C87C2E` |
| `assets/app_icon.png` at HEAD | committed | 24,467 B, 473x476, colour type 6 (RGBA) | `366E7FC5BA9822FAB4226A213F8FB291C6103F9F893BB766C69E91917B528D3E` |

The HEAD blob of `assets/app_icon.png` is byte-identical to
`ohos/AppScope/resources/base/media/app_icon.png`. The current working copy is
the new 1254x1254 RGB mark. So the working tree holds a half-applied icon
change: one Flutter asset, a duplicate master, and no platform art.

`git log --oneline -- assets/app_icon.png` returns only `69768b2`.

## 1. Consumer inventory (exact files and constraints)

### 1.1 Dart asset consumed by the shared core

- `pubspec.yaml:41` declares `assets/app_icon.png`. Nothing under `lib/`
  reads it; `test/` never references it.
- `../qflistudio-core/lib/splash_screen.dart:25`,
  `pages/about_page.dart:90` and `pages/auth/login_page.dart:231` load
  `'assets/app_icon.png'` through the asset bundle of the host application.
- Constraint: the filename `assets/app_icon.png` is a cross-repository
  contract. Renaming it breaks Core without any compile error in this repo.
  Feed a full-bleed RGBA image here because Core renders it inside its own
  masking/rounded frame.

### 1.2 Linux Debian package

- `tool/ci/package_installer.py:245-247` copies `assets/app_icon.png` verbatim
  to `/usr/share/pixmaps/com.azurekiln.qfli.dartwing.png`.
- `tool/ci/package_installer.py:224` writes `Icon=com.azurekiln.qfli.dartwing`
  into the desktop entry; `tool/ci/test_package_installer.py:55` asserts that
  line.
- Constraint: the pixmap is not scaled. It must be a square PNG, at most
  512x512 (use 256x256 or 512x512), or the panel entry renders badly. A
  1254x1254 source cannot be copied verbatim; the packaging helper needs a
  pre-scaled square file or a resize step. Do not change the `Icon=` key, the
  install path or the unit test.

### 1.3 Android

- `android/app/src/main/AndroidManifest.xml:5` sets
  `android:icon="@mipmap/ic_launcher"`.
- Density set today, all 8-bit palette PNG:
  `mipmap-mdpi` 48x48, `mipmap-hdpi` 72x72, `mipmap-xhdpi` 96x96,
  `mipmap-xxhdpi` 144x144, `mipmap-xxxhdpi` 192x192.
- No `mipmap-anydpi-v26/ic_launcher.xml`, no `ic_launcher_round`, no
  `ic_launcher_foreground`/`background` resources exist. `res/values/styles.xml`
  only defines `LaunchTheme`/`NormalTheme`, so no adaptive icon is declared.
- Constraint: legacy density-only launcher art cannot carry alpha. Android
  will round or corner-mask it. Either keep the legacy densities (regenerated
  from a masked, flattened master) or add an adaptive icon set; the second
  option adds files and must keep `@mipmap/ic_launcher` resolvable.

### 1.4 iOS

- `ios/Runner/Assets.xcassets/AppIcon.appiconset/Contents.json` lists 19 PNG
  entries (iphone, ipad, ios-marketing), all present.
- Sizes present: 20, 40, 60, 29, 58, 87, 76, 120, 152, 167, 180, 1024.
- Constraint: iOS rejects alpha in `ios-marketing` and device icons. Every
  file must be opaque RGB. `Icon-App-40x40@1x.png` and
  `Icon-App-20x20@2x.png` are currently byte-identical (`B9AD02CF...`) and
  `Icon-App-40x40@3x.png` equals `Icon-App-60x60@2x.png`
  (`19BE1714...`), which is expected because they share a pixel size; do not
  "fix" that duplication.

### 1.5 macOS

- `macos/Runner.xcodeproj/project.pbxproj:489,621,641` set
  `ASSETCATALOG_COMPILER_APPICON_NAME = AppIcon`.
- `macos/Runner/Assets.xcassets/AppIcon.appiconset/Contents.json` lists
  `app_icon_16/32/64/128/256/512/1024.png`; all present, all RGBA
  (colour type 6).
- Constraint: macOS art keeps alpha but must follow the macOS squircle
  silhouette and safe margin. A square full-bleed plate shown in Finder and the
  Dock is a visual defect, not a build error. The `512@2x` slot reuses
  `app_icon_1024.png`; keep that mapping.

### 1.6 Windows

- `windows/runner/resources/app_icon.ico`, 33,772 B, frame count 10:
  16/32/48 at 4/8/32 bpp plus 256x256 at 32 bpp. No 64x64, 128x128 or 256x256
  at non-32 bpp.
- Referenced twice: `windows/runner/Runner.rc` (exe icon) and
  `tool/ci/windows_installer.iss:44` (`SetupIconFile=..\..\windows\runner\resources\app_icon.ico`).
- Constraint: regeneration must emit a multi-frame ICO with at least
  16/24/32/48/64/128/256. Inno Setup reads the same file for the setup program,
  so one defective ICO breaks both the installer and the executable icon.

### 1.7 OHOS

- `ohos/AppScope/app.json5:7` uses `$media:app_icon`;
  `ohos/entry/src/main/module.json5:19,21` use `$media:icon` for the ability
  icon and `startWindowIcon`.
- Current assets: `ohos/AppScope/resources/base/media/app_icon.png` 473x476
  RGBA (old placeholder), `ohos/entry/src/main/resources/base/media/icon.png`
  1024x1024 RGB, `ohos/entry/src/ohosTest/resources/base/media/icon.png`
  114x114 RGBA.
- Constraint: `backend/dart-hap-inspection.md` freezes package identity, so the
  icon change must not move `bundleName`, ability name or permission rows.
  The `startWindowIcon` is rendered by `frontend/ohos-startup.md` as a 96 vp
  native icon with 24 vp rounded corners; keep it opaque and centred.
- Target for `ohos/AppScope/resources/base/media/app_icon.png`: 512x512,
  opaque, no alpha channel (colour type 2).
- The entry icon at `ohos/entry/src/main/resources/base/media/icon.png` stays
  1024x1024 and is not resized by this change.

### 1.8 Web

- `web/manifest.json:11-33` references `icons/Icon-192.png`, `Icon-512.png`,
  `Icon-maskable-192.png`, `Icon-maskable-512.png`;
  `web/index.html:27,30` reference `icons/Icon-192.png` and `favicon.png`.
- Constraint: `Icon-192.png` and `Icon-512.png` are RGB (colour type 2) and
  maskable variants are RGBA. PWA icons must stay square and the maskable pair
  needs a 10 percent safe-zone pad, otherwise the platform crop clips the mark.

## 2. Checks that already gate this repository

- `.github/workflows/cloud-check.yml` validates workflow YAML, Python syntax and
  rejects tracked build output, then checks Trellis JSONL targets exist. It does
  not inspect image bytes.
- `.github/workflows/application-build.yml:101-105` regenerates curriculum
  assets and fails on `git diff --exit-code` for the two generated JSON files
  only. A stale icon is not caught.
- `.github/workflows/application-build.yml` push filter includes `assets/**`,
  so an icon commit re-triggers the desktop and Android jobs.
- No workflow, script or test reads `app_icon` other than the Debian packaging
  helper and its unit test.

## 3. Implementation contract for the follow-up work

1. One master decision. Keep `icon/QFLIDartWing.png` as the only source of
   truth. Either commit it, or replace it with a documented regeneration
   command and delete the duplicate. Never leave two tracked 1 MB copies.
2. Master format. The current master is 1254x1254 RGB with no alpha. A 1254
   edge is not a power of two and downscales to 1024 with resampling. Require a
   1024x1024 RGBA master plus one opaque flattened derivative for iOS, Android
   legacy and OHOS. Regenerate from the 1024 master so every platform shares one
   resample chain.
3. Alpha policy per platform. Opaque required: iOS all slots, Android legacy
   densities, OHOS `app_icon`/`icon`. Alpha required: macOS catalog, web
   maskable, Core splash asset (if a rounded mark is desired). Never ship an
   RGBA PNG into an iOS iOS-marketing slot.
4. Size table is fixed. Do not invent sizes; use the exact pixel dimensions
   already in `Contents.json`, `res/mipmap-*`, the ICO frames and the web
   manifest, plus a square 512 max for the Debian pixmap.
5. Filenames and keys are frozen. `assets/app_icon.png`, `@mipmap/ic_launcher`,
   `Icon-App-<size>@<scale>.png`, `app_icon_<size>.png`,
   `app_icon.ico`, `$media:app_icon`, `$media:icon`, `Icon-<size>.png`,
   `Icon-maskable-<size>.png`, `Icon=com.azurekiln.qfli.dartwing`.
6. Two-file edit limit on tooling. The Debian pixmap may only gain a square
   pre-scaled asset or an explicit `PIL`-free resize helper; changing the
   `Icon=` key, the install path or `test_package_installer.py:55` is out of
   scope.
7. No local generation. Icon rasterisation, ICO assembly and format probing
   run in GitHub Actions. Locally the allowed operations are reading bytes,
   hashing and Git metadata. The research above used only byte/IHDR/ICO header
   reads.

## 4. Validation to add in CI (GitHub-hosted only)

Proposal, not implemented:

- A fixture test under `tool/ci/` that reads each icon file header and asserts
  the expected pixel size and colour type from the table in section 1.
- An opacity assertion for every iOS slot and every Android legacy density.
- A ICO frame assertion for the Windows file.
- A `git diff --exit-code` guard on the generated icon tree after running the
  regeneration command in the same job, mirroring the curriculum guard at
  `application-build.yml:105`.
- The Debian job already installs the package and checks
  `/usr/share/pixmaps/<APP_ID>.png`; extend that check to assert square
  dimensions.

## 5. Open gates and honest limits

- Visual review is manual. No hosted runner proves the mark looks correct in
  the Dock, on a Pixel launcher or on an OHOS home screen.
- Store-listing icons (Play/App Store/AppGallery artwork) are out of scope and
  belong to the private signing repository.
- `09-30-dart-toolchain` and `10-15-dart-store-release` remain the place for
  device and signing gates; this task must not claim them.
- `11-17-installer-packages` owns the Windows ICO and Debian pixmap consumers.
  Its `task.json.branch` is still `ci/installer-packages` while only `main`
  exists; coordinate before touching `windows_installer.iss`.

## 6. File-level task boundary

In scope when implemented:

| Area | Files |
| --- | --- |
| Master | `icon/QFLIDartWing.png`, `assets/app_icon.png` |
| Android | `android/app/src/main/res/mipmap-{mdpi,hdpi,xhdpi,xxhdpi,xxxhdpi}/ic_launcher.png` |
| iOS | `ios/Runner/Assets.xcassets/AppIcon.appiconset/*.png` |
| macOS | `macos/Runner/Assets.xcassets/AppIcon.appiconset/app_icon_*.png` |
| Windows | `windows/runner/resources/app_icon.ico` |
| OHOS | `ohos/AppScope/resources/base/media/app_icon.png`, `ohos/entry/src/main/resources/base/media/icon.png`, `ohos/entry/src/ohosTest/resources/base/media/icon.png` |
| Web | `web/favicon.png`, `web/icons/Icon-{192,512}.png`, `web/icons/Icon-maskable-{192,512}.png` |
| Linux | square pixmap source for `tool/ci/package_installer.py` |
| Guards | one new fixture test under `tool/ci/` plus `.github/workflows/application-build.yml` |
| Docs | `.trellis/spec/frontend/directory-structure.md` (asset table), journal |

Out of scope: `lib/**`, `test/**` application code, `../qflistudio-core`,
`pubspec.yaml` dependency changes, signing material, store listing art.

## 7. Evidence commands used (read-only)

```powershell
git diff --stat                       # assets/app_icon.png 24467 -> 1006213
git cat-file -s HEAD:assets/app_icon.png
Get-FileHash <path> -Algorithm SHA256  # per-file identity table
# PNG IHDR parsed from offset 16..25; ICO directory parsed from offset 6..166
```

No build, test, analyzer, formatter, pub or packaging command ran. Temporary
copy: `E:\MyNewProjects\Temp\qflistudio-dart-icon-research-20261202`.
