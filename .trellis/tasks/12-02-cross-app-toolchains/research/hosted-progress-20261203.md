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
