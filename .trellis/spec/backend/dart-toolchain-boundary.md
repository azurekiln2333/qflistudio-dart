# Cross-app Dart boundary

## 1. Scope / Trigger

Read this before changing `native/toolchain`, the standalone Android extension,
its package verifier, or hosted runtime gates. Frozen Next amendment 3 is
`2ceb001003b4185b01544242116bb7fb0d07e1e4`; later amendments need an exact receipt.

## 2. Signatures

- `libqfli_toolchain.so --qfli-request ABSOLUTE_JSON` emits correlated JSONL.
- `libqfli_dart_command.so run ENTRY [ARGS...]` emits ordinary program streams.
- `libqfli_dart_command.so compile kernel ENTRY -o OUTPUT` reserves a new output.
- `package_android_toolchain.py prepare` consumes both locked SDK packages,
  staged SDKs and installed adapters; `verify` checks the final universal APK.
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

## 7. Wrong vs Correct

Wrong: infer shared ELF kind from its renamed `.so` file, reproduce a producer
digest with a different sorting algorithm, or test only isolated helpers.
Correct: inspect byte-derived kind and complete source inventory, then invoke
the real stage loader and final APK boundary with both positive and negative
fixtures. Check hosted build-tool paths explicitly rather than assuming PATH.
