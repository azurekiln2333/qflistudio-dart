# Dart cross-app toolchains

## Goal

Let QFLIStudio compile Dart source to Kernel and run Dart source or Kernel through an installed Android extension. On OHOS, let the existing Dart app receive authenticated requests and run source with its portable interpreter.

## Authority and scope

The user approved implementation on 2026-12-02. Current complete authority is Next revision 1 amendment 6, `b3c53351fd01cc3dd6996aa910e9bbbaa302098d`, preserved under `research/amendment6/`. Its JSON-only product exception does not change Dart. Amendment 5 separates decoded Android lease package syntax from identity and correlation. Amendment 4 defines opaque engine/archive/artifact identities. Amendment 2 settles Android snapshot and parser boundaries. Amendment 1 remains the source for unchanged closed release records under `research/amendment1/release-gate/`. Earlier immutable receipts and the original `research/frozen-next-contract.md` remain historical evidence.

Requirements:

1. Publish one canonical capability document with both Android and OHOS profiles. Android advertises only proven Kernel compile and source/Kernel run; OHOS advertises only portable source run. Do not advertise analyze, format, preview, or nested PATH until their owner gates pass.
2. Provide real PIE action and ordinary Dart command adapters using the existing pinned Android SDK inputs. Preserve app behavior and SDK identities.
3. Package one pure Android universal extension, `com.azurekiln.qfli.dart.toolchain`, with both arm64-v8a and x86_64. Include no Flutter, launcher, components, permissions, or code outside the installed native directory.
4. Keep request, event, artifact, lease, byte limits, failure, cancellation, and CLI semantics identical to the frozen contract. Never run an old Kernel after compilation failure.
5. Add the exact producer selector and same-run/attempt provenance specified in contract section 13. Upload a run/attempt-qualified candidate after package checks; promote its original members only after the adopted Next gate succeeds.
6. Integrate the shared Core codec, capability model, and authenticated OHOS receiver only after its owner supplies a green merged SHA and actual API receipt.
7. Prove Android execution from the actual Next UID, same current signer set, API 29+, and an actual 16 KiB x86_64 runtime. Shell execution and host tests do not substitute for this gate.

## Acceptance

- Both PIE binaries and the SDK native payload pass ABI, entry/interpreter, dependency, and 16 KiB inspection on hosted runners.
- Action/CLI parser parity, raw VM translation, finite stdin, output bounds, malformed requests, path confinement, real Kernel compile/run, errors and exit status are tested in GitHub Actions.
- The universal APK has both ABI inventories. Final packaged native hashes, capabilities, manifest and metadata agree. Data archives contain no ELF.
- The artifact is `qfli-toolchain-dart-android`, containing exactly one `packages/qfli-toolchain-dart-<version>-android-arm64-x64.apk`, `toolchain-provenance.json`, and `SHA256SUMS`.
- Core integration uses an exact green commit. OHOS shared-source synchronization and authentication/cancel/limit cases pass hosted checks.
- Next records successful real UID execution and signer/page-size evidence. Signing/device limitations are explicit.
- Every code/workflow change is reviewed in a PR with all exact-head checks successful before merge. Final main workflows succeed; temporary worktrees are preserved in ARecyclerBin after merge and branch retirement.

## Boundaries

This task does not upgrade SDK inputs, change the language app identity, add package installation, execute writable-private ELF, implement the Next supervisor, modify shared Core, or claim OHOS Kernel support. Local builds, tests, analyzers, linters, formatters, installation and downloads remain forbidden. User icon changes stay in the original checkout.

## Dependencies

Core S3 owner acceptance is now recorded at merge `97cad7ed134f6f9f3f1dae00a1a4a51586b4a524`, with main runs `47254204593` and `47254204633` successful. The current Dart Core pin is still `8e031313ffc8d531c5a6b4d131f721f35da04c86`; adopting the accepted API and validating this owner integration are separate unfinished work. Next owns the host supervisor and real UID execution harness. Independent native and packaging preparation can proceed now.
