# Cross-app Dart boundary

## 1. Scope / Trigger

Read this before changing `native/toolchain`, the standalone Android extension,
its package verifier, or hosted runtime gates. Frozen Next amendment 6 is
`b3c53351fd01cc3dd6996aa910e9bbbaa302098d`, preserved in the task's
`research/amendment6/`. Its JSON-only exception leaves Dart's amendment 5
package grammar and amendment 4 opaque identity rules unchanged.

## 2. Signatures

- `libqfli_toolchain.so --qfli-request ABSOLUTE_JSON` emits correlated JSONL.
- `libqfli_dart_command.so run ENTRY [ARGS...]` emits ordinary program streams.
- `libqfli_dart_command.so compile kernel ENTRY -o OUTPUT` reserves a new output.
- `package_android_toolchain.py prepare` consumes both locked SDK packages,
  staged SDKs, installed adapters and required `--canonical-capabilities` /
  `--capability-digest` Core outputs; `verify` checks the final universal APK.
- Hosted host tests use `QFLI_TOOLCHAIN_HOST_BUILD` after CMake/CTest. This
  environment variable belongs to the test harness, never native discovery.

## 3. Contracts

Request syntax and capability canonicalization are distinct. Requests retain
legal fractional/exponent/out-of-int64 JSON tokens without numeric coercion.
Malformed JSON, duplicate decoded keys, unknown envelope/lease keys, unsafe
request files and invalid correlation fail before accepted: empty stdout,
one fixed stderr diagnostic of at most 4096 bytes including LF, exit 2.
The lease ABI must match the compiled driver. Version is a positive canonical
decimal string bounded to `9223372036854775807`.

Lease package names use the complete decoded ASCII grammar
`[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+`, 3..223 UTF-8 bytes.
Decode JSON escapes before validating; preserve the exact decoded identity.
Do not trim, fold case, impose DNS/keyword rules or require the fixed Dart ID
at this syntax boundary. Invalid names reject before accepted. Valid different
names correlate and echo unchanged; subsequent action/language failures stay
structured. Next owns allowlist, host-package and installed-identity checks.

Once correlation is trusted, semantic failures follow accepted. Escaped NUL
in entry/argv and noninteger timeout tokens produce `bad_request`. Intermediate
directories use `O_PATH` plus no-follow flags; final descriptors retain required
access and owner/mode/type checks. Next owns the complete frozen input snapshot.
Compilation writes through an inherited reserved descriptor, hashes that same
descriptor and checks the published inode.

Capabilities reject NUL, floats, invalid Unicode and duplicate decoded keys.
Canonical strings and scalar key ordering follow the frozen vectors. queryModes
is required only for query, nonempty and unique, containing statement/script.
Preserve array order. No normalization, BOM, whitespace or final LF is added.

The accepted Core `97cad7ed134f6f9f3f1dae00a1a4a51586b4a524` CLI generates
the complete capability document and digest on a hosted runner. Preparation
compares the supplied bytes with independent strict-profile/canonical checks,
requires exactly 64 lowercase ASCII digest bytes, checks SHA-256 and packages
those supplied bytes. Missing, linked or changed inputs fail closed. The
producer and consumer share a run/attempt-qualified artifact. A retry must
rerun the entire application workflow so the new attempt generates its own
outputs; never consume a previous attempt's artifact.

The SDK stage ID is an opaque format-checked producer identifier. PowerShell
Sort-Object order is not Python ordinal order. Verify every exported SDK path,
size and digest against the locked package after the documented alias repair
and `.sym` omission. Use one source-to-native-name function matching stage.ps1.
Classify ELF kind from bytes; a `libqfli_dart_` prefix does not mean shared.
`bin/dartvm` and `bin/dartaotruntime` must be real PIE executables.

## 4. Validation & Error Matrix

| Input | Required result |
| --- | --- |
| Opposite compiled ABI, zero/overflow lease version | Preaccept rejection |
| Package `a.b`, 223-byte valid name, equivalent JSON escapes | Correlate and echo exact decoded lease |
| Package over 223 bytes, bad segments, controls or non-ASCII | Preaccept rejection |
| Valid different package plus unsupported language | Accepted exact lease then unsupported_language |
| Legal timeout `1000.0`/`1e3`, semantic escaped NUL | Accepted then bad_request |
| Non-root traversal through 0111 ancestor | Valid final file remains accessible |
| SDK path missing, extra or digest changed | Preparation fails |
| SDK executable labelled shared | Native inventory fails |
| Unique APK member changes after inventory | Final native-byte digest check fails |
| Query without modes, modes on run | Entire capability document fails |

## 5. Good / Base / Bad Cases

Good: locked SDK export inventory equals staging, adapter copies are stripped
before hashing, and final APK bytes match that inventory. Base: host fixtures
prove protocol behavior with a synthetic VM. Bad: treating host fixtures or ELF
alignment as execution under Android or the real Next UID.

For lease syntax, `a.B` and `a.b` are distinct valid identities; escaped
`a.b` decodes to the same identity as literal `a.b`. A valid different package
reaches normal semantics. Replacing it with the fixed Dart ID would destroy
host correlation and is forbidden.

## 6. Required Checks

All execution stays on GitHub-hosted runners. Native CTest and the Python host
suite precede both-ABI NDK/package inspection. A separate real Android SDK gate
must run source, compile actual Kernel and run it with source unavailable.
Actual Next UID, installed-native-directory, signer equality, API/page size and
supervisor cleanup remain separate required gates. Candidate/finalize remain
closed until adopted provenance and real implementation pins exist.

Positive fixtures must reach the intended API with a complete valid inventory.
Negative cases must change one boundary and assert its specific diagnostic.
Rebuild a unique-member ZIP to test native tampering; appending a duplicate tests
the duplicate-member guard instead. Keep normative fixtures under `test/` so
archiving Trellis records cannot break CI. Discover exact-head run IDs after
each push; never carry a previous head's successful conclusion forward.

A46 native and real-adapter host tests require 3/222/223-byte valid names,
224-byte rejection, decoded escape-length checks, invalid segment/control/
Unicode/type/duplicate-key rejection, exact lease echo and postaccept semantic
errors. Preaccept failures must have empty stdout, the fixed stderr diagnostic
and exit 2. These tests do not stand in for Next installed-package checks.

## 7. Wrong vs Correct

Wrong: infer shared ELF kind from its renamed `.so` file, reproduce a producer
digest with a different sorting algorithm, or test only isolated helpers.
Correct: inspect byte-derived kind and complete source inventory, then invoke
the real stage loader and final APK boundary with both positive and negative
fixtures. Check hosted build-tool paths explicitly rather than assuming PATH.

Wrong: accept a package by prefix match, count JSON escape spelling or reject
a valid different package at the grammar boundary. Correct: validate the
complete decoded value, retain its exact identity and keep host identity
authorization separate from driver syntax.
