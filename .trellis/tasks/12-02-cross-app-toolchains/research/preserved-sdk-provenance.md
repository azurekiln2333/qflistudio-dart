# Preserved Dart SDK evidence

Recorded by Dart coordinator w6M:p1 on 2026-12-02. This is research and an
evidence inventory, not a release-schema amendment or source-build attestation.
The current contract remains Next
`a22773e89f6a04bfcb3006342c10da84fd1217cb`.

## Immutable repository evidence

All paths below exist at Dart
`59799506469c856a1ca135509f0555a303331cd1`:

- `native/dart-sdk/android/packages.lock.json`: SDK version, package URLs,
  package hashes and sizes, original archive identifiers, recipe commit and
  source archive hash.
- `native/dart-sdk/android/prepare_sdk.sh`: acquire the pinned package, check
  its exact size and SHA-256, extract it, repair the platform-library alias,
  and export the SDK with dereferenced links.
- `native/dart-sdk/android/stage.ps1`: select native ELF payloads, validate
  architecture/alignment, omit `.sym` files, and create data/layout inventories.
- `native/dart-sdk/android/README.md`: original recovery and preservation
  account, installed layout, and the difference between packaging and device
  execution evidence.
- `.github/workflows/archive-native-inputs.yml`: read-only verification of
  the existing release assets and their locked bytes on hosted runners.
- `.github/workflows/native-android-sdk.yml`: per-ABI acquisition/staging and
  hosted package evidence.

The lock identifies Dart `3.13.5` and these original package bytes:

| ABI | Bytes | SHA-256 | Original artifact ID |
| --- | ---: | --- | ---: |
| arm64-v8a | 96044396 | `430f2daab52d5b6b8c08f80a2f12a370f959f671a0943399d15c9f8c01709163` | 11040083261 |
| x86_64 | 137226804 | `5efd7777afcc7697d093f0d4c9cc4a87c8722cebf6c30e6a44a2be5c64be1872` | 11040667633 |

Original archive repository: `termux/termux-packages`.
Original run: `36575536133`.
Original archive commit: `1b6180296c5b6c302f8c9bc9e1ed0b1e6f865c80`.
Recipe commit: `d0f94da1e578a0c9550a84d408bc8ed0003882ec`,
path `packages/dart/build.sh`.
The locked source archive SHA-256 is
`2da077bf89f3a14ae5a741728549371d87013265df49b8cace6475bd9ffc59e3`.

The prior read-only GitHub API review found preserved release
`native-sdk-inputs-3.13.5`, release ID `447373505`, with asset IDs `755817233`
(arm64-v8a) and `755816295` (x86_64). Their uploaded state, sizes and API digests
matched the lock. This metadata observation is not an authenticated historical
runtime-build receipt.

At the exact Dart evidence commit, the hosted archive verification run
`46880824509` and native staging run `46880824373` both succeeded. Root read
their conclusions through `gh run list`. These checks do not validate the
uncommitted cross-app adapters or prove a historical source build.

## Source-build closure gap

The earlier exact-recipe review found a shallow mutable `depot_tools` clone,
a Dart tag clone, and `gclient sync`. The retained evidence does not inventory
every resolved transitive repository revision, tool input, recipe and patch.
The source archive hash and final package hashes cannot supply those missing
historical identities.

Under the adopted closed records, these fields cannot be populated truthfully
from the current evidence:

- `runtimeInputs[].buildInputs`: a complete immutable source/lock/recipe/patch
  closure for the historical runtime build is absent.
- `runtimeInputs[].producer`: `null` would assert a source build in the current
  producer run/attempt, whereas this workflow acquires preserved binaries.
- A separate producer's signed runtime-build receipt, authenticated producer
  job/attempt and corresponding attestation are absent from this inventory.

The new packager can prove locked package -> staged files -> final APK payload
byte identity. That proof does not create the missing historical build closure.

## Coordination and publication boundary

Root sent these exact paths, identities and blocked fields to release w82:p1
and Next w6D:p1. Release is researching preserved-binary acquisition evidence
for Next review. No schema change is authorized by that research alone.

Keep the existing SDK pins. Require an externally reviewed immutable build-input
descriptor when candidate serialization is enabled. Do not generate a
placeholder descriptor, invent historic commits, rebuild or upgrade the SDK,
or publish a candidate using a private substitute receipt. Prepare and package
inspection can proceed independently. Candidate publication stays closed until
the owners provide an applicable immutable amendment and required evidence.
