# Component evidence and remaining acceptance — December 5, 2026

## Exact PR source baseline

Source: `637bfce4ab417629e5376734f69aa20da2a30b0a`, PR #2 in
`azurekiln2333/qflistudio-dart`. Re-read the PR and Actions API on December 5.
The PR is open, `mergedAt` and `mergeCommit` are null, and the source head is
unchanged. Every run below is the latest pull_request attempt 1 for that head.

| Workflow | Run ID | Conclusion |
| --- | --- | --- |
| Android Windows Linux applications | 47233844444 | success |
| Android native SDK | 47233844436 | success |
| OHOS application and native libraries | 47233844413 | success |
| Archive native SDK inputs | 47233844300 | success |
| Cloud source and tooling checks | 47233844287 | success |
| Apple applications and native dependencies | 47233844269 | success |

Application jobs all succeeded: host boundaries `144707632268`, Android arm64
`144707632628`, Windows x64 `144707632663`, Android x86_64 `144707632727`,
Linux x64 `144707632817`, and universal extension `144710155515`. The last
job's live job API reports success for final APK inspection/alignment, the
real Android SDK execution step and the separate open-gates summary step.

Apple jobs: iOS `144707631609`, macOS arm64 `144707632098`, macOS x64
`144707632475`, all success. Apple run completed December 4 at 01:13:27 UTC.

## Scope of the Android result

The extension now builds and passes final binary Manifest, native/data
inventory, hash, ELF, no-DEX and alignment checks. The real packaged SDK
passes source and source-free Kernel execution through action and CLI
adapters in the hosted API 29 x86_64 emulator under shell UID 2000.

This is component acceptance. `android_toolchain_runtime.py` explicitly
leaves `nextUidVerified`, `availabilityVerified`,
`requiredNextRuntimeGatePassed` and `protocolBoundaryMatrixComplete` false.
The workflow uploads diagnostic evidence, not a release candidate or promoted
extension. There is no new Next UID, signer or actual 16 KiB-runtime proof.

Artifact API metadata was inspected without downloading either artifact:

| Artifact | ID | API SHA-256 digest |
| --- | --- | --- |
| dart-toolchain-package-inspection-47233844444-1 | 15787799018 | 82557abee41d3c209909af503a627594c907f9808399f5391d58c5fce52c4b47 |
| dart-toolchain-android-runtime-47233844444-1 | 15789620730 | 5965f6a96140d479f2a86c5846892e601b07e5d4ecf8a74ea457e38c5f0a6240 |

The API digest identifies the artifact archive. It is not an authenticated
uploader attestation or a claim about uninspected report members.

## Correction to completion status

The earlier conversational `ALL-DONE` was premature: component CI success
did not close the task's acceptance criteria. The task remains `in_progress`.
Core integration, actual Next UID/signer/16 KiB runtime, immutable acquisition
adoption and candidate/gate/promotion implementation remain open. Merge,
exact-main validation, branch retirement and task archival are also unfinished.

## Newly received Core implementation evidence

The dependency audit found Core S3 merge
`97cad7ed134f6f9f3f1dae00a1a4a51586b4a524`, Core PR #5 merged on
December 4 at 02:46:20 UTC. Core's archived task contains
`research/accepted-merge-receipt.md`. Exact-merge main run `47254204593`
attempt 1 passed 9/9 jobs; run `47254204633` attempt 1 passed 2/2.

This supersedes the old claim that no accepted Core implementation receipt
exists. Dart still uses `8e031313ffc8d531c5a6b4d131f721f35da04c86`. Its scoped
API/receiver adoption and hosted owner validation remain undone. Core's
receipt does not itself authorize a cross-product dependency pin wave or
establish Next/device/release acceptance.

## Next owned unit: amendment 5 / A46

The preserved authority is Next `67b384e0be946af43796852ceb920f15ee0b5c42`.
The baseline native parser still compares `lease.packageName` with the fixed
Dart extension ID. Replace that syntax check with the frozen decoded ASCII
segment grammar and 3..223-byte bounds, retain exact lease echo, and test the
preaccept/semantic split. No implementation acceptance is claimed for this
unit until its own source commit and hosted runs succeed.

All changes and checks in this resumed session are source editing, readback,
Git metadata and hosted API inspection. Local builds, imports, tests, linters,
dependency installation and artifact downloads are not used.

## A46 source checkpoint and hosted KVM failure

Native A46 implementation/direct tests were committed as `88cd049`; authority
and acceptance records followed in exact source
`dcebcb64bfb2308df5e370d4081356abfbea781c`. Application run `47508370475`,
attempt 1, passed host job `145637835132`, including the new native parser
tests. The additional real-adapter A46 host test unit is still being written
and is not covered by this checkpoint.

Universal extension job `145638000367` passed package generation and final
APK byte/alignment inspection. Inspection artifact API ID is `15928330245`,
digest `a840a2847c5e51601b0652f1a91fa31f9fc85b14b2e1f212b49b170c1537cd9b`.
Its only failed step was `Enable hosted KVM access` at 10:19:00 UTC on
December 5. The step installed/reloaded the udev rule, triggered the KVM event
and immediately checked device readability/writability; it exited 1 without
a more specific diagnostic. The emulator step was skipped and no runtime
report was created. This run provides no Android execution pass.

The bounded workflow correction waits for the udev event queue with
`sudo udevadm settle --timeout=30` and prints `/dev/kvm` metadata before the
unchanged mandatory access check. Official systemd 255 `udevadm` documentation
defines `settle` as waiting for queued events and supports an explicit timeout.
The failure log alone does not establish whether event timing caused the
failed access check; the next hosted attempt must validate this correction.

## A46 and KVM hosted success

Exact source `1b1a0a06d238755a373d48d0552e74766a70df93` includes the native
A46 change, five real-adapter host tests and the bounded KVM wait. Application
run `47509771741`, pull_request attempt 1, completed successfully. All six
jobs passed: Windows `145642236856`, Linux `145642237044`, host boundaries
`145642237064`, Android arm64 `145642237127`, Android x64 `145642237147`,
and universal extension `145642332870`. The host log reports CTest 1/1 and
132 Python tests passing. The extension passed final APK inspection, KVM
preparation and the real Android SDK double-adapter runtime step.

At the same source, Cloud `47509771731`, Archive `47509771760`, Android SDK
`47509771806` and OHOS `47509771780` completed successfully. Apple
`47509771904` was still queued at this checkpoint. This is not an all-six
workflow receipt. Later Core/portable edits require their own exact-head runs.
The Android execution remains the API29 x86_64 shell-UID component diagnostic;
actual Next UID, device/signing and publication gates remain open.

At the later final-head read, all six latest pull_request runs at `1b1a0a0`
were completed/success, attempt 1. Apple `47509771904` also passed all three
jobs: iOS `145642254517`, macOS x64 `145642254634` and macOS arm64
`145642254690`. The final PR head remained the full `1b1a0a0` source SHA
above. This closes the component CI checkpoint only; the pending Core and
portable source units still need fresh hosted checks.
