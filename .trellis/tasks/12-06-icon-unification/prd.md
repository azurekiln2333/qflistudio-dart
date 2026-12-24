# Unify the QFLIDartWing application icon across every package

## Requirements

- Replace the placeholder launcher art with the QFLIDartWing mark on Android,
  iOS, macOS, Windows, OHOS, web and the Linux Debian package.
- Keep the Flutter asset path `assets/app_icon.png` unchanged because the
  shared core loads it.
- Keep every package identity, ability name, permission row and desktop entry
  key unchanged.
- Ship exactly one master image. Do not track two byte-identical 1 MB copies.
- Prove every output size and opacity rule in GitHub Actions.

## Constraints

- All rasterisation, ICO assembly and format probing run on GitHub-hosted
  runners. Local work is limited to reading bytes, hashing and Git.
- `09-30-dart-toolchain` and `10-15-dart-store-release` own device and signing
  gates. This task does not claim them.
- Signing keys and store listing artwork stay out of this repository.
- Coordination with `11-17-installer-packages` is required before touching
  `tool/ci/windows_installer.iss` or `tool/ci/package_installer.py`.

## Acceptance

- [ ] One tracked master image, and a documented regeneration command.
- [ ] Every file listed in `research/icon-contract.md` section 6 regenerated at
      its declared pixel size.
- [ ] iOS slots, Android legacy densities and OHOS icons are opaque; macOS and
      web maskable icons keep the required alpha.
- [ ] The Windows ICO carries 16/24/32/48/64/128/256 frames.
- [ ] The Debian pixmap is square and at most 512x512.
- [ ] A new fixture test asserts size, colour type and ICO frames.
- [ ] All workflows pass on the final main SHA; the run IDs are recorded.
- [ ] Visual review on real devices stays an explicit open gate.
