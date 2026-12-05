# Hosted implementation checkpoint

Task remains in progress. This is component evidence, not final acceptance.

## Exact source 962d525

PR #2 source: `962d525ed014b55f9a0268b1d69d551d0f3490c4`.
All listed runs are pull_request attempt 1 at that exact source revision.

| Workflow | Run ID | Conclusion |
| --- | --- | --- |
| Cloud source and tooling | 47045228712 | success, 2 jobs |
| Android native SDK | 47045228720 | success, 2 jobs |
| OHOS application/native | 47045228689 | success, 1 job |
| Archive SDK inputs | 47045228687 | success, 2 jobs |
| Apple applications/native | 47045228668 | success, 3 jobs |
| Android/Windows/Linux applications | 47045228834 | failure, 5 successful jobs and 1 failed job |

App host job `144043236744` passed native CMake/CTest and the Python
protocol/package suite, including amendment-3 canonical vectors/queryModes.
Windows `144043237040`, Linux `144043237210`, ARM64 `144043237225` and
x86_64 `144043237329` product builds succeeded.

Package job `144051090261` compiled and installed both ABI PIE adapters.
The exact locked inventory then rejected missing ARM64
`bin/resources/devtools/.last_build_id`. PowerShell enumeration omitted hidden
files because `Get-ChildItem` lacked `-Force`. Commit
`bd5ce7b5b935f0c8ae4dee69be3d682b1a2844cf` includes hidden files and directories.
No package pin, byte verifier, alias repair or `.sym` exclusion was weakened.
Fresh runs are required for this fix; the earlier successes are not carried over.

## Exact source 297652ad

PR #2 source: `297652adfc6db699f9c3c6828f42c55a83428b97`.
All listed runs are pull_request attempt 1 at this exact source revision.

| Workflow | Run ID | Conclusion |
| --- | --- | --- |
| Cloud source and tooling | 47060180490 | success, 2 jobs |
| Android native SDK | 47060180240 | success, 2 jobs |
| Archive SDK inputs | 47060180320 | success, 2 jobs |
| OHOS application/native | 47060180204 | success, 1 job |
| Apple applications/native | 47060180201 | success, 3 jobs |
| Android/Windows/Linux applications | 47060180200 | failure, 5 successful jobs and 1 failed job |

Host job `144093436099` passed CMake, CTest and the complete Python suite,
including the byte-identical stage.ps1 hidden-file regression. Windows
`144093436593`, Linux `144093436615`, ARM64 `144093436595` and x86_64
`144093436842` product jobs succeeded.

Extension job `144099732203` passed staging and native adapter compilation.
Package preparation then rejected
`jniLibs/arm64-v8a/libqfli_dart_bin_dart.so` with:

```text
ELF interpreter is present without a valid Android PIE entry
```

The current predicate requires ET_DYN, a nonzero entry inside file-backed
PF_X PT_LOAD bytes, `/system/bin/linker64`, and DF_1_PIE. This log does not
identify which predicate failed. The next hosted workflow prints the ELF
header, program headers and dynamic tags for bin/dart, dartvm and
dartaotruntime in both ABIs before preparation. Package bytes, classifications
and rejection rules remain unchanged pending that evidence.

The final universal APK and emulator steps did not run. The new shell helper
therefore has no runtime pass. This failure does not invalidate the successful
host regression or establish either ABI's complete extension acceptance.

## Exact source 620adde: executable metadata

Source `620adde09806ed6d318ebfb9c030bb7d82245685`, app run `47078870199`,
attempt 1, extension job `144159093824` exposed all six original SDK
executable headers before package inspection. Each is ET_DYN, requests
`/system/bin/linker64`, has its nonzero entry at the start of a file-backed
executable PT_LOAD, and has PT_LOAD alignment `0x10000`. Each dynamic table
has `DT_FLAGS_1=NOW` without `DF_1_PIE`.

| ABI | Original SDK path | Entry and executable LOAD start |
| --- | --- | --- |
| arm64-v8a | bin/dart | 0x199840 |
| arm64-v8a | bin/dartvm | 0x23959c0 |
| arm64-v8a | bin/dartaotruntime | 0x26e000 |
| x86_64 | bin/dart | 0x185cc0 |
| x86_64 | bin/dartvm | 0x2373180 |
| x86_64 | bin/dartaotruntime | 0x25a100 |

The mandatory DF_1_PIE predicate was therefore the false-negative classifier.
Primary Android 10 Bionic source at commit
`290c0cb5044b643e5d6cbcb1a5b275541ca3a89e` (`android-10.0.0_r1`) confirms:
`linker/linker_main.cpp:387-400` rejects main executables whose type is not
ET_DYN, while `linker/linker.cpp:3709-3717` records DT_FLAGS_1 without requiring
DF_1_PIE. Frozen amendment-3 design lines 94-97 require actual executable
entry and Android interpreter/PIE properties, not that optional marker.

The classifier correction retains ET_DYN, nonzero file-backed PF_X entry,
the exact Android interpreter, ABI, PT_LOAD alignment, dependency closure,
text-relocation and RPATH/RUNPATH rejection. Inconsistent executable claims
still fail. No locked SDK bytes or public capability are changed. Synthetic
tests cover both ABIs with the tag absent or NOW-only, alongside malformed
entry/interpreter/type rejections. Pi p6's source review found no blocker.

The same app run's x86_64 product job `144157211790` failed dependency
resolution because Maven returned HTTP 429. The host, Windows, Linux and
ARM64 product jobs passed. Apple run `47078870211` failed to allocate a hosted
runner for iOS job `144157210566` (no runner or steps); both macOS jobs passed.
These infrastructure failures do not change dependency pins or source policy.

Independent layout fix `0d777702db9916c542c83685f2ab619cd36f115b` requires
`dart-sdk/bin/dart` in each selected ABI as either inventoried data or a
validated native link. Exact link identity, native byte inventory, archive
coverage and file/link collision checks remain enforced. Its tests include
mixed ABI representations, a missing launcher, invalid targets and collisions.

## Source reviews and remaining gates

Pi p3 reviewed the helper's final-APK/native/archive/file/link materialization
against the packager. Pi p5 reviewed actual source/Kernel assertions. A separate
workflow review verified pinned emulator serial, working directory, KVM setup
and lifecycle. These are source reviews, not execution conclusions.

Next confirmed frozen authority `2ceb001003b4185b01544242116bb7fb0d07e1e4`
is unchanged. Preserved-acquisition review `71735857d4143fe07749acd6f84b10c2a0f4e2d9`
has no design blocker but remains unadopted research. No authenticated historical
SDK build closure or acquisition receipt is invented.

Core S3 reviewed coherent API/green receipt, actual Next UID harness,
generator/uploader/verifier pins and acquisition authority remain undelivered.
Keep Core `8e031313ffc8d531c5a6b4d131f721f35da04c86` and OHOS cross-app
availability unchanged. Candidate/finalize stay closed. Required Next execution,
signer equality, 16 KiB runtime and supervisor cleanup remain separate from the
shell-UID SDK diagnostic.

## Exact sources 18534422 and 5d0b8ac: Gradle packaging diagnostics

PR #2 source `18534422ef853f2bc4ee2ec8bcef8383d1988456`, app run
`47107239220`, attempt 1: host job `144256174711` succeeded. Extension job
`144256404983` completed the full two-ABI preparation at 12:38:35 UTC on
December 3, 2026, then failed `:packageRelease` at 12:39:54 UTC. Its log
reported only `PackageAndroidArtifact$IncrementalSplitterRunnable`, with no
inner exception or packaging-path cause. ARM64 product job `144256175349`
failed dependency resolution with Maven HTTP 429; that infrastructure failure
is separate from the extension packaging failure.

PR #2 source `5d0b8ac0449c77f0950e333d4a404aaf4d12f3bd`, app run
`47117778715`, pull_request attempt 1:

| Job | Job ID | Conclusion |
| --- | --- | --- |
| Dart toolchain host boundaries | 144293333298 | success |
| Linux x64 product | 144293333650 | success |
| Android arm64-v8a product | 144293333781 | success |
| Android x86_64 product | 144293333804 | success |
| Windows x64 product | 144293333992 | success |
| Universal extension inspection/runtime | 144293788852 | failure |

The extension job checked out synthetic merge
`92d349d` for exact PR source `5d0b8ac0449c77f0950e333d4a404aaf4d12f3bd`
(log line 135). Full two-ABI preparation succeeded at 13:42:08 UTC
(log line 964). Gradle failed `:packageRelease` at 13:43:28 UTC
(log lines 1055-1071), again with only the worker wrapper. Native merge,
stripping and asset compression had completed. Final APK verification and the
real Android SDK emulator diagnostic were not reached; neither has a pass.
The successful host/product jobs do not establish extension acceptance.

Next independently approved correcting the optional DF_1_PIE marker requirement
while retaining structural checks. Both preparation successes follow that
source correction: ET_DYN, nonzero file-backed executable entry, exact Android
interpreter, ABI, alignment, dependency and relocation/search-path checks
remain enforced. No SDK byte substitution or new capability follows.

The next hosted standalone Gradle invocation adds `--stacktrace --info` to
expose the first inner cause and actual daemon JVM arguments. Immediately
before it, bounded resource output records `df -h` for `RUNNER_TEMP` and
`GITHUB_WORKSPACE`, `free -m`, and `du -sh` for the prepared directory, both
native adapter build roots and the native SDK stage. These are fixed summary
paths, not recursive file listings or artifact uploads. `set -euo pipefail`
remains explicit, and Gradle stays the final command with no pipe, fallback or
`continue-on-error`; its failure exit is not converted into success.

Source inspection found no confirmed packaging collision. The standalone
`android/toolchain` settings root has no `gradle.properties`; the existing
8 GiB JVM setting is outside it at `android/gradle.properties:1`. Full SDK
native payload compression, effective JVM memory and retained staging disk
usage are diagnostic risks, not established causes. The worker class name is
not proof of an ABI-split fault: ABI splits are disabled. Keep heap,
compression, SDK inputs, ABI policy and verification rules unchanged until the
hosted nested exception/resource evidence identifies a cause.

The diagnostic workflow edit has not been executed or validated locally.
Root owns commit, push and exact-head hosted validation. Core source mapping
commit `5d0b8ac` remains research only; Core stays pinned to
`8e031313ffc8d531c5a6b4d131f721f35da04c86`, and OHOS cross-app availability,
candidate publication and final promotion remain unchanged.

## Exact source cdbaa644: confirmed packaging heap exhaustion

PR #2 source `cdbaa644d43fad89ee146b5aa82eaa278b82cf54`, app run
`47133829964`, pull_request attempt 1:

| Job | Job ID | Conclusion |
| --- | --- | --- |
| Windows x64 product | 144350414401 | success |
| Linux x64 product | 144350415058 | success |
| Dart toolchain host boundaries | 144350415188 | success |
| Android x86_64 product | 144350415209 | success |
| Android arm64-v8a product | 144350415238 | success |
| Universal extension inspection/runtime | 144353341187 | failure |

The extension log identifies exact PR source `cdbaa644` in its synthetic
merge checkout (line 135). Two-ABI preparation succeeded at 15:28:48 UTC on
December 3, 2026 (line 967). Resource diagnostics reported 84 GiB free disk,
14763 MiB available memory, a 555 MiB prepared tree and a 571 MiB native stage
(lines 999-1007). The actual Gradle daemon command used `-Xmx512m` (line 1022).

The nested packaging cause is now confirmed, not a hypothesis:

```text
java.lang.OutOfMemoryError: Java heap space
  NoCopyByteArrayOutputStream.<init>(NoCopyByteArrayOutputStream.java:27)
  Compressor.deflate(Compressor.java:35)
  BytesSource.build(BytesSource.java:89)
```

The wrapping stack includes `ApkFlinger.close(ApkFlinger.kt:246)`
(lines 4615-4619); the heap-allocation cause is at lines 4654-4657.
`:packageRelease` failed at 15:29:48 UTC. Final APK verification and the Android
runtime diagnostic were not reached. The five successful host/product jobs
are separate evidence, not extension or runtime acceptance.

The daemon command in this exact run used `-Xmx512m` (line 1022).
The standalone settings root is `android/toolchain`; the existing `-Xmx8G`
setting is only in `android/gradle.properties:1`. The new
`android/toolchain/gradle.properties` supplies an explicit heap setting at the
standalone build root. This conclusion uses the observed command and source
configuration, not an unread documentation source.

The authorized correction adds only `android/toolchain/gradle.properties`:

```properties
# The standalone SDK package build owns its Gradle heap settings.
org.gradle.jvmargs=-Xmx4g -XX:MaxMetaspaceSize=512m -Dfile.encoding=UTF-8
```

Existing hosted resource diagnostics and `--stacktrace --info` remain intact.
No compression, SDK bytes, ABI, Core pin, capability or verification rule is
changed. This source edit has not been executed or validated locally and has
no hosted success receipt yet. Root owns commit/push and fresh exact-head
hosted validation; independent p6 review follows. Candidate publication,
final promotion and OHOS cross-app availability remain unchanged.
