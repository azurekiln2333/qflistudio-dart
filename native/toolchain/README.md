# Dart native toolchain boundary

This directory builds two C++17 PIE executables named
`bin/libqfli_toolchain.so` and `bin/libqfli_dart_command.so`.
Android configuration requires `ANDROID_STL=c++_static` and installs both files
under `jniLibs/<abi>`. Packaging owns stripping its copies before inventory.
Native payloads link with a 16 KiB maximum page size.

## Host boundary interface

The hosted Python runner discovers the CMake build directory through
`QFLI_TOOLCHAIN_HOST_BUILD`. Native executables do not read that variable.
Place the host fake VM beside both executables as `libqfli_dartvm.so`.
The executable directory is obtained from `/proc/self/exe`, never an environment
override. Host fake-VM results prove adapter boundaries, not Android Dart VM
execution or foreign-UID availability.

The action invocation is `libqfli_toolchain.so --qfli-request <absolute-json>`.
The request parent must be caller-owned mode 0700. The request must be a regular
caller-owned mode-0600 file with one link, at most 64 KiB. Paths are opened
component-by-component without following symbolic links.

The ordinary CLI supports only:

- `libqfli_dart_command.so run ENTRY [APP_ARG...]`
- `libqfli_dart_command.so compile kernel ENTRY -o OUTPUT`

CLI cwd is the project root. Both `DART_SDK` and `QFLI_DART_SDK` must identify
the same canonical leased SDK directory. The action derives that directory as
`assetsRoot/dart-sdk`. Both routes replace child SDK/linker variables and share
the raw VM argument builder. Run arguments after ENTRY are program arguments.
Compilation never runs its output.

## Artifact binding

Action compile reserves `outputDir/program.dill` with exclusive no-follow
creation. CLI compile also requires a new OUTPUT. Both pass
`--snapshot=/proc/self/fd/<reserved-fd>` and preserve that descriptor across
VM exec. The action hashes the same held descriptor, requires Dart Kernel magic
`90 ab cd ef`, and checks the published pathname still identifies its reserved
inode before emitting a descriptor. Descriptor fields use `id=kernel`,
`path=program.dill`, `type=dart-kernel`, `abi=none`, and `runMode=vm`.
An unsuccessful compile emits no artifact. Existing outputs are never reused.
Actual Android VM support for this descriptor-bound output remains a hosted
real-runtime/device gate.

## Open release blockers

Source validation currently opens project/entry/package-config paths without
following links, then Dart reopens those paths to retain normal relative-import
and package-resolution semantics. This is **not race-free**: holding a validation
descriptor alone does not bind Dart's later pathname reads. No immutable project
snapshot guarantee is currently established.

The proposed host agreement is a complete private per-run project snapshot that
preserves relative directory structure and local package dependencies, prohibits
writes or pathname replacement until supervisor cleanup, and retains the same
lease throughout. Next coordination and review must establish that guarantee
before availability. An entry-only `/proc/self/fd` substitution is not a complete
fix because it changes Dart import-base URIs and does not bind imported files.

The JSON parser retains its strict integer-only default. A separate legal-number
token mode can recognize fractional/exponent or out-of-range numbers without
floating-point conversion. Request use of that mode awaits the contract owner's
scope decision; capability canonicalization continues to reject floats.

Core integration, actual Android VM execution, Next UID execution, nested PATH,
API 29+ and 16 KiB-device proofs remain separate external gates. The driver does
not create a process group or call setsid. The Next supervisor owns full-tree
termination and cleanup confirmation; driver terminal output does not claim that
supervisor cleanup has completed.
