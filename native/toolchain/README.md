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

## Request parsing and correlation

The request parser follows the frozen Android boundary in
`research/amendment5/design.md` (Next `67b384e0be946af43796852ceb920f15ee0b5c42`).

- Syntax first. The parser accepts legal RFC 8259 JSON number tokens and keeps
their exact source spelling, with no floating-point conversion, rounding,
truncation or string coercion. Malformed numbers, `NaN`, `Infinity`, invalid
UTF-8 and duplicate decoded keys stay syntax failures.
- Correlation second. The closed envelope, closed lease, decoded package syntax,
canonical lease ABI and canonical `longVersionCode` must all validate before
`accepted`. Missing or wrong-type protocol/sessionId/lease fields reject
pre-accept too, including the compiled-ABI match. Those rejections emit no
stdout, one fixed diagnostic on raw stderr (at most 4096 bytes including LF)
and exit 2, with no action side effect.
- Semantics third. Once correlation succeeds, `accepted` is emitted before any
side effect. Missing or wrong-type semantic fields, fractional or exponent
`timeoutMs` tokens (`1000.5`, `1000.0`, `1e3`), out-of-range budgets, path,
argv and option violations then fail as correlated `bad_request`,
`unsupported_action` or `unsupported_language`.

An escaped `\u0000` is valid JSON syntax and stays a decoded NUL byte in the
string. Entry and argv carrying it are semantic `bad_request` after `accepted`.
A NUL inside a correlation field (protocol, sessionId, lease keys or values)
fails correlation pre-accept. `toolchain/capabilities.json` canonicalization is
a separate grammar: its Python parser rejects floats, NUL and invalid Unicode
for the whole document.

### packageName

Request and echoed lease package names must match the complete decoded grammar
`[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+` and contain 3..223 UTF-8
bytes. Decode JSON escapes before checking and counting. Require at least two
nonempty segments, each starting with an ASCII letter and continuing with ASCII
letters, digits or underscore. Preserve case and the exact decoded value. No
keyword blacklist, DNS-label limit or separate per-segment limit applies. No
trimming, normalization, URI decoding, suffix insertion or truncation applies.
Controls (including trailing CR/LF), spaces, DEL, non-ASCII and punctuation
outside the grammar reject before `accepted`. Missing and wrong-type names
also reject under the closed lease.

A syntactically valid different package passes this gate and its complete lease
is echoed exactly in `accepted`. Catalog admission, host-app exclusion and
installed-package/snapshot identity checks belong to Next before launch. A
different first `accepted` lease from the host's registered expected lease is a
host/Core `protocol_error` with cleanup. Language, action and other semantic
failures remain correlated errors after `accepted`; package syntax authorizes
no operation. This 223-byte protocol limit leaves the separate 200-character
release `testApk.applicationId` record limit unchanged.

### longVersionCode

Lease versions are canonical positive decimal strings, not numbers and not a
sign or whitespace form: `^[1-9][0-9]{0,18}$` with numerical value at most
`9223372036854775807`. Zero, a leading zero, a sign, whitespace, a decimal
point, an exponent and overflow are invalid lease values. The lease echoes the
string unchanged. This is the toolchain protocol's own restriction and makes no
claim about every Android package's version values.

### Paths

`projectRoot`, `outputDir` and `assetsRoot` are absolute canonical directories.
`entry` is a canonical relative project file: at most 240 UTF-8 bytes, no
leading slash or drive prefix, no colon, backslash, U+0000..U+001F/U+007F, and
no empty, `.` or `..` segment. Entry limits apply to both the action request and
the CLI ENTRY argument.

Directory traversal opens each intermediate component with
`O_PATH|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC`, which needs search permission rather
than directory-list permission. Search-only ancestors such as Android `/data`
and `/data/user` therefore work. The final component keeps its caller-requested
access mode plus `O_NOFOLLOW`; ownership, mode, link count and type checks run
on that descriptor.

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

## Native checks

`native/toolchain/tests/contract_test.cpp` runs as `ctest` target
`qfli_toolchain_contract_test` on a hosted Linux runner. It covers the request
number modes, escaped-NUL correlation versus semantic split, A46 decoded package
grammar and byte bounds (including fully escaped names), exact lease identity
and semantic errors for valid different packages, canonical `longVersionCode`
bounds, entry byte/component rules, path rejection, UTF-8 decoding and the raw
VM argument builders. Hosted black-box driver cases under `test/toolchain/`
cover the same boundary through the built executables.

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

The JSON parser retains its strict integer-only default. The request envelope
opts into a separate legal-number token mode that recognizes fractional,
exponent and out-of-range integer tokens without floating-point conversion;
capability canonicalization continues to reject floats. Semantic integer-only
fields still require an integer value in range, so those tokens are
post-accept `bad_request`.

Core integration, actual Android VM execution, Next UID execution, nested PATH,
API 29+ and 16 KiB-device proofs remain separate external gates. The driver does
not create a process group or call setsid. The Next supervisor owns full-tree
termination and cleanup confirmation; driver terminal output does not claim that
supervisor cleanup has completed.
