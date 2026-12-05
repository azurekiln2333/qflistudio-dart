# Dart implementation boundary

## Behavior gap

The app already stages and invokes the pinned Dart 3.13.5 VM. It does not publish a cross-app extension or implement the frozen action/command interfaces. Add those boundaries without changing the app-local runner.

## Data flow

Pinned SDK lock -> existing stage.ps1 -> inventoried installed ELF plus data ZIP -> extension APK -> Next verified lease/layout -> PIE action or CLI adapter -> raw dartvm -> bounded events or ordinary command output. Core later supplies the canonical codec and OHOS receiver; Dart supplies only its runtime mapping.

## Owned files

- `native/toolchain/`: C++ PIE sources, minimal boundary helpers, CMake definitions, and native behavior tests. The action and CLI adapters share raw VM argument construction. No runtime downloads or shell execution.
- `android/toolchain/`: standalone pure Android module, native packaging configuration, generated-manifest/resource inputs. Reuse pinned Android tooling and SDK staging rather than Flutter dependencies.
- `toolchain/capabilities.json`: canonical full-document source with truthful platform profiles.
- `tool/ci/package_android_toolchain.py`: build-time inventory/resource/provenance generation and final APK verification. Reuse existing SDK staging outputs. Validate final ELF bytes after stripping and ZIP alignment.
- `tool/ci/android_toolchain_runtime.py`: hosted API-29 x86_64 shell-UID diagnostic for the verified APK's actual SDK and adapters. Keep its source/Kernel evidence separate from the Next UID, signing, supervisor and 16 KiB runtime gate.
- `test/toolchain/`: hosted protocol/CLI/package boundary fixtures and behavioral checks.
- `.github/workflows/application-build.yml`: exact extension producer. Add independent hosted native tests and packaging jobs; upload after action/package gates. `.github/workflows/cloud-checks.yml` only if an existing job is the correct host-test owner.
- `.github/release-artifacts.json`: add the frozen four-field selector after the producer exists.
- Later, after Core receipt: `lib/` Dart runtime adapter, `ohos/entry/src/main/ets/interop/` synchronized shared sources and provenance, Core pin references, and matching tests.

## Native interfaces

Executable names are `libqfli_toolchain.so` and `libqfli_dart_command.so`; both are true PIE. VM remains `libqfli_dartvm.so`. Driver invocation and wire data follow frozen sections 6 and 7. The installed native directory is obtained from the running executable; VM execution remains there. SDK layout comes from the validated lease/assets root. Never trust inherited arbitrary SDK or linker overrides.

Ordinary CLI documents a finite subset: `dart run <file.dart|file.dill> [program args...]` and `dart compile kernel <file.dart> -o <output.dill>`. It translates to the same raw VM argument builder used by the action driver. Unsupported options and package management fail explicitly. Any additional accepted form needs matching parser and semantic tests.

The action boundary owns strict bounded JSON parsing, no-follow/ownership/path checks, one output writer, incremental UTF-8 replacement, retained-output and transport budgets, artifact validation, and terminal/exit agreement. It captures both child streams, does not daemonize or create an escaping process group, and leaves full-tree cancellation to the Next supervisor.

## Packaging identity

Extension ID: `com.azurekiln.qfli.dart.toolchain`.
Producer: `application-build.yml`.
Artifact: `qfli-toolchain-dart-android`.
APK selector: `packages/qfli-toolchain-dart-*-android-arm64-x64.apk`.
SDK lock and existing per-ABI staging remain the inputs. Both ABI ELF inventories and archives are in one manifest. Metadata and generated Android/OHOS resources derive from one capability input. `nestedPath` remains false until the Next execvp gate passes.

## Dependencies and availability

Independent packaging and driver preparation preceded Core S3. Its green merge receipt now permits scoped adoption of `97cad7ed134f6f9f3f1dae00a1a4a51586b4a524`. Use the actual exported codec and receiver APIs. Do not invent exported symbols or duplicate its shared codec in Dart/ArkTS. Adopt amendment 1 release schemas from `research/amendment1/release-gate/`. No full availability claim or acceptance closure without Next UID execution and Core/OHOS integration. Report any contradiction to w6D:p1 before changing the frozen schema.

Next amendment 6 `b3c53351fd01cc3dd6996aa910e9bbbaa302098d` is current full authority. Its JSON-only applicability changes do not extend to Dart; A5 package grammar is unchanged. Next owns a complete private frozen input snapshot through process and stream cleanup, preserving relative import paths. This resolves the previously open cooperating-host pathname agreement; it does not create a malicious same-UID sandbox. Runtime proof of that host implementation remains pending.

### Amendment 5 owned change

Before amendment 5 the native request parser compared `lease.packageName` with
the Dart extension ID before establishing correlation. It now uses generic
decoded package syntax at that point: a fullmatch of
`[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+`, with 3..223 decoded
UTF-8 bytes in `native/toolchain/src/toolchain.cpp`, preserving
the exact decoded value in the accepted lease. Invalid syntax stays preaccept.
Valid different names reach the existing action/language semantic checks.
Next owns allowlist, host-package and installed-identity rejection before launch.

Direct native tests and `test/toolchain/test_host_driver.py` cover decoded
lengths, segment rules, escape equivalence, exact identity and failure stages.
The native README and backend boundary spec record this split. No package
identity, capability, release schema, path grammar or Core pin changes.

## Core capability producer integration

All three product workflows pin the accepted Core merge and record that same
SHA in existing provenance. A separate application-workflow job resolves the
product dependencies and calls Core's `canonicalize_capabilities.dart` with
the product package configuration. It generates and checks the complete
dual-profile capability bytes and their lowercase SHA-256 digest.

The universal extension consumes only the same run/attempt's two-file artifact.
Its prepare entry requires both files, compares them against independent
Python strict-profile/canonical/hash checks, then writes the supplied Core
bytes and digest into the existing package layout. No missing-input fallback
or schema extension is introduced. Final APK byte/hash checks stay mandatory.
OHOS receiver ports and device availability remain separate unfinished units.

## Review and rollback

Workers edit disjoint files in one isolated worktree. Root alone stages, commits, pushes, opens PRs and merges. Existing app workflows and tests stay active. A failed extension gate blocks its upload. A code rollback is a reviewed revert; preserved worktrees and user files are never deleted.
