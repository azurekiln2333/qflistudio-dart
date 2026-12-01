# Release artifact contract

## 1. Scope / Trigger

The private central signing repository consumes `.github/release-artifacts.json`.
Update this contract whenever an application artifact, workflow or package ID
changes. Application CI produces debug-signed Android APKs and unsigned OHOS
HAP/APP files. Production signing belongs to the central signing repository.

## 2. Signatures

The manifest is UTF-8 JSON with `schema: 1` and `branch: "main"`.
The consumer selects a successful run of the named workflow for that branch,
then matches artifact names and package filenames using the manifest globs.
Use `gh run list --branch main --commit <SHA>` and
`gh api repos/azurekiln2333/qflistudio-dart/actions/runs/<ID>/artifacts`
to review exact-revision evidence without downloading packages locally.

## 3. Contracts

| Field | Value |
| --- | --- |
| `android.workflow` | `application-build.yml` |
| `android.artifact` | `app-android-*` |
| `android.files` | `["*.apk"]` |
| `android.applicationId` | `com.azurekiln.qfli.dartwing` |
| `ohos.workflow` | `ohos-build.yml` |
| `ohos.artifact` | `app-ohos-arm64-unsigned` |
| `ohos.bundleName` | `com.azurekiln.qfli.dart` |
| `ohos.hap` | `["*.hap"]` |
| `ohos.app` | `["*.app"]` |

The Android matrix uploads `app-android-arm64-v8a` and `app-android-x86_64`.
Each contains its release-mode `qfli-dart-<abi>-test-signed.apk`.
The OHOS artifact contains both extensions, built for ARM64 with no codesign.
`flutter build app` reaches Hvigor `assembleApp`; a renamed HAP is not an APP.
Keep `ohos/build-profile.json5` signing configurations empty.
Do not add production signing secrets to application CI.

All six workflows support unrestricted `pull_request` and manual dispatch.
Push runs target main. The application, Apple, OHOS and Android SDK workflows
also filter push paths; dispatch them explicitly after a docs-only final commit.
The archive-input workflow only verifies existing locked release asset bytes.
See [Native Dart Runtime](dart-native-runtime.md) for package checks.

## 4. Validation & Error Matrix

| Condition | Required result |
| --- | --- |
| Missing workflow, failed run or expired artifact | Stop artifact selection |
| No APK or either OHOS extension missing | Fail the package upload/check |
| Package ID differs from the manifest | Fix the manifest or packaging before signing |
| OHOS native library ABI is not ARM64 | Fail package inspection |
| Original SDK input asset is missing or differs from its lock | Fail read-only verification |
| Store signature or device execution has no evidence | Keep that gate explicitly open |

## 5. Good / Base / Bad Cases

- Good: both Android ABI jobs and OHOS packaging succeed on the recorded SHA,
  and the uploaded artifacts match this manifest.
- Base: a consumer requests Android only and selects the two APK artifacts.
- Bad: selecting a native SDK input `.deb` as an application installer, or
  treating an unsigned OHOS APP as a store-ready signed package.

## 6. Required Checks

Run checks only on GitHub-hosted runners. Existing application jobs inspect
APK libraries and package metadata, and OHOS inspection checks the HAP/APP
bundle identity and ABI. Upload steps use `if-no-files-found: error`.
Review the exact-SHA run conclusions and artifact inventory through `gh`.
Require every PR job to succeed before merging, then verify all six workflows
on the final main SHA. Package checks do not replace signing or device gates.

## 7. Wrong vs Correct

Wrong: rename an artifact or application ID without updating the selector.
Correct: update the manifest with the producer change and check uploaded names
on the same PR revision before merging.

Wrong: publish SDK release assets from a pull request to make its checks green.
Correct: verify the existing locked assets with `contents: read`; preserve
the original publisher in Git history.
