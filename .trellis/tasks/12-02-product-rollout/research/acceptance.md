# Product rollout acceptance

## Scope and delivery

- Implemented approved rollout sections 0–2 and the section 5 README scope: collaboration rules, Trellis integrations, UI review, artifact selection, PR checks, and user documentation.
- Published the Trellis 0.6.17 Codex/shared-skill integration in `1483019d2cb9eaf280b8c4b3b2ba659b674aeb32`. The 54/54 baseline integrations are present; runtime/session state and credentials stay ignored.
- Completed a read-only audit of 114 tracked Dart-owned UI/text/resource files. No product-source edits were needed. Routed two shared-Core wording findings (`savedExamplesUnavailable`, `refreshProjectsFailed`) to Core coordinator `w6A:p1`; Dart made no Core changes.
- Added `.github/release-artifacts.json` in `8053922cc4c5951056d19499116417bd2d90be4d`. Android selectors use workflow `application-build.yml`, artifact `app-android-*`, `*.apk`, application ID `com.azurekiln.qfli.dartwing`. OHOS selectors use workflow `ohos-build.yml`, artifact `app-ohos-arm64-unsigned`, `*.hap` and `*.app`, bundle name `com.azurekiln.qfli.dart`.
- Rewrote three user READMEs with title `QFLIDartWing`, the same 8 features, 4 platform bullets, 5 steps, privacy facts, and 5 limits. Preserved developer material in `docs/development.md` and `docs/development.en.md`. README commits:
  - `README.md` — `863ef040aa9ff24900351acc1f182eb3dac17f3a`; scope clarification `502247f0af7d6c38a9ecfe9aaa0eca207cc7fa0b`
  - `docs/README.zh-CN.md` — `3c00f8220c2737d973eda73420718808a6c0e7e2`; platform-scope follow-up `4051c566e726056418e6a949ae648f6884d38c14`; terminology correction `6f67910f95239c99ba02271abca0a11aa04fa38d`
  - `docs/README.zh-TW.md` — `1cff440e6c25f2a768c760d90f50e4cf4cf8a942`
  - Developer documentation relocation — `83698bea5d9a58cbbe0af10b083c8d6509a99efb`; English preservation `e7e826c312667ee124c5c48afce409cc5035d5a7`; cloud-command preservation `2158b5e2083cce24e7ede8412458fc70da78420a`
- Root integrated the documentation in `b59a0e1fadc7ba2db633255902cb75bc0c31af5a` and updated hosted lint paths in `7e6c596daef6401cfd83ceb465aac1ae3ae38f04`. All six workflows support unrestricted PR checks. The SDK-input archive workflow verifies existing pinned assets without publishing them from PRs.
- After ancestry verification, retired `ci/installer-packages` at `24b6e11a80c26beef83eac00c594dd42e5bfc4c8`, `docs/user-readmes` at `2158b5e2083cce24e7ede8412458fc70da78420a`, and `feat/product-rollout` at `6f67910f95239c99ba02271abca0a11aa04fa38d`. Every tip is reachable from main; no archive tag was needed.

## Hosted PR checks

All six runs below target source SHA `6f67910f95239c99ba02271abca0a11aa04fa38d`. Root verified all six workflows and all 14 jobs succeeded before merging PR #1. The API inventory contains 30 unexpired artifacts; exact IDs, SHA-256 digests and sizes are preserved in `pr-ci-evidence.json`.

| Run | Workflow | Observed status |
|---|---|---|
| `46794753762` | Archive native SDK inputs | success |
| `46794753962` | Cloud source and tooling checks | success; Chinese lint and Windows archive/junction checks passed |
| `46794753814` | Android native SDK | success |
| `46794754074` | OHOS application and native libraries | success |
| `46794753888` | Apple applications and native dependencies | success; all three Apple jobs succeeded |
| `46794753751` | Android Windows Linux applications | success; all four jobs succeeded |

PR #1 merged normally as `411c93e9d3538d0648316d8540a8ff766100eb0d` after the complete green gate. The source revisions of the three README files remain distinct commits. Main is synchronized by fast-forward. `git branch -a` contains main and origin/main (plus origin/HEAD), and `gh pr list` returns an empty array. Contract: `.trellis/spec/backend/release-artifacts.md`.

## Open gates and coordination

- Android artifacts use an ephemeral debug signing key. OHOS HAP/APP artifacts are unsigned. Production signing remains in private `qflistudio-release`.
- Store-signature verification, Apple distribution signing/notarization, and target-device execution remain separate gates. No OHOS device acceptance is recorded here; Android ARM64 still needs target-device evidence. Packaging success is not device acceptance.
- Cross-app implementation waits for the next contract freeze.
- User-owned `assets/app_icon.png` and `icon/` remain untouched and uncommitted.

## Preserved workspace and final verification

The README worktree was clean, detached at `2158b5e2083cce24e7ede8412458fc70da78420a`, and moved with `git worktree move` to `E:/MyNewProjects/Temp/ARecyclerBin/qflistudio-dart-readme-20261202`. No worktree files were deleted. The main checkout stays at its product path. The old migration source, private backup, WSL and ACLs remain preserved.

Final documentation and Trellis commits require a fresh exact-main-SHA gate. Cloud and SDK-input checks trigger on push. Dispatch `application-build.yml`, `apple-build.yml`, `ohos-build.yml` and `native-android-sdk.yml` on the final main revision because their push filters omit documentation-only changes. Do not report final delivery until all six latest-SHA workflows succeed. The final pane receipt identifies that SHA and the six run IDs; the committed PR evidence remains immutable.
