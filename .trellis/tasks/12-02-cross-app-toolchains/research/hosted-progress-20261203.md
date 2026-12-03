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
