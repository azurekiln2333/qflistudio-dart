# Hosted progress on December 4, 2026

All timestamps below identify GitHub-hosted execution. Local work was limited
to source edits/readback, Git, hashes, coordination and remote logs/metadata.
No local build, test, import for validation or dependency installation ran.

## Heap and generated Java payload

Source `790e6621a6e634e0e1bb66cd6f22288de81d7fec`, application run
`47148901219`, attempt 1, extension job `144405043469` built the APK after
the standalone heap correction. Final verification rejected `classes.dex`.
The job log shows Java compilation had no source, but `dexBuilderRelease`
processed the generated resource `R.jar`. No runtime diagnostic ran.

Source `4c829d315b239a6c31856ec79d5efa5ca58f0bc0`, application run
`47167400566`, attempt 1, repeated the same final DEX rejection in extension
job `144471857833` at 17:57:23 UTC on December 3. Host `144471151129`,
Windows `144471151549`, Android ARM64 `144471151606`, Android x64
`144471151681` and Linux `144471151852` all succeeded.

Commit `3a9c3114c818c9c7e6e8ac9e445abdd5bf88ea59` adds complete-APK
negative fixtures for DEX magic and Java/DEX filenames. Each negative adds
one unique member and requires the exact production rejection.

Commit `292974b2795481849ccf062830959769873c2863` changes only release
`isMinifyEnabled` to true. Resource shrinking remains false. The final
no-DEX/native/data/hash checks are unchanged.

## Exact source 292974b

Application run `47180457549`, pull_request attempt 1:

| Job | Job ID | Conclusion |
| --- | --- | --- |
| Host boundaries | 144517947466 | success |
| Windows x64 product | 144517948031 | success |
| Linux x64 product | 144517948061 | success |
| Android ARM64 product | 144517948087 | success |
| Android x64 product | 144517947920 | failure: Maven HTTP 429 |
| Universal extension | 144518503403 | failure: manifest text parsing |

The Android x64 job could not resolve Kotlin 2.0.21 artifacts from Maven
Central because the server returned HTTP 429. No dependency pin changed.

The extension built successfully and passed `check_apk_payload`, including
no-DEX and complete native/data byte inventory. It then failed
`ET.fromstring(apkanalyzer manifest print ...)` at line 37, column 29.
ZIP alignment and Android runtime execution had not yet been reached.

## Exact source c1eaa046

Commit `c1eaa04650145e28afea74828f4a794034b015bb` adds a hosted diagnostic
that logs the compiled manifest printer output only after checking its
size is at most 65536 bytes. The verifier remains the final failing command.

Application run `47188702619`, pull_request attempt 1:

| Job | Job ID | Conclusion |
| --- | --- | --- |
| Host boundaries | 144547832396 | success |
| Android ARM64 product | 144547832718 | success |
| Linux x64 product | 144547833084 | success |
| Android x64 product | 144547833150 | success |
| Windows x64 product | 144547833202 | success |
| Universal extension | 144548307044 | failure: manifest printer escaping |

The extension log at 19:50:01 UTC on December 3 shows correct `&quot;`
escaping in the generated merged XML. At 19:50:26, `apkanalyzer` prints
the compiled values as `android:value="["compile","run"]"` and
`android:value="{"dart":"libqfli_dart_command.so"}"`. These unescaped
inner quotes cause the XML parse failure at 19:50:32. This is the observed
inspection boundary defect. The canonical metadata content is unchanged.

The five non-application workflows at this exact source are successful:
native Android `47188702585`, Cloud `47188702634`, Archive `47188702692`,
OHOS `47188702591`, Apple `47188702539`, all attempt 1. These do not
substitute for the failed extension or the skipped runtime diagnostic.

The next implementation reads typed binary XML from the actual APK member,
preserving namespace, attribute resource ID and value type. It must retain
all existing identity, components, metadata equality and alignment gates.
No text sanitization or replacement of metadata values is accepted.

## Authority and undelivered gates

Current frozen contract is Next amendment 4,
`bd9a9e5fd29ed2fbdaef3309efb719ea43fcbfcd`, preserved in `amendment4/`.
Its opaque ASCII identity change does not activate availability or release.
The separately accepted signature classifier is
`3ae0f5b7648df0f3585cbdbb6fb2243b135383d2`.

Core candidate `009fbc3c23860780f9383a4c994fa95b3334b6b8` remains source
review only. The adopted pin remains
`8e031313ffc8d531c5a6b4d131f721f35da04c86`. Accepted green Core, actual
Next UID, harness, uploader and attestation-verifier implementation pins
are undelivered. Preserved-acquisition proposals `685fcbb...` and
`2d6724...` are unadopted. No adopted input policy or authenticated
runtime-build receipt exists in this owner task.

At `292974b`, packager Git blob is
`44b2f10240655755d262e50c3b3078d4ea65f119`; runtime-helper blob is
`e89f2e94028f93972750596d05b19ebc534e178a`. These are component source
identities, not release-acquisition implementations. Candidate/gate/promote
evidence remains absent, and `finalize` remains fail-closed.

## Binary manifest reader and current hosted result

The uncommitted binary reader now parses the final APK AndroidManifest.xml directly from the ZIP and preserves typed values, raw strings, resource IDs and namespaces. It rejects unsupported chunks, malformed bounds, duplicate attributes, namespace violations, resource-ID order inversions, missing or conflicting raw package identity, and cumulative string expansion beyond its bounded budget. The compiled-manifest integration tests use independent UTF-8/UTF-16 binary fixtures and assert the printer is not consulted.

Exact source `66b9dcd839bac36958b58b929070c718a6a9d532` application run `47197532740`, attempt 1, had all five non-app workflows successful. The application host, ARM64, Linux, Windows and x86_64 jobs succeeded. Extension job `144595127934` failed because the old verifier still parsed lossy `apkanalyzer manifest print` text and rejected unescaped metadata quotes. This run predates the binary reader unit and is not acceptance for the uncommitted changes.

P3 and p6 independently confirmed Android resource-ID ordering and raw package-string semantics from AOSP. A45 tests cover opaque engine/archive IDs and real materialize ordinal paths. Amendment 5 contract ACK was read from the Next contract worktree: `design.md` SHA-256 `6b924e7460b2574e7df2140133e35bcdaaf0d92d539e09722757e7f3e2aeefcaf`, `implement.md` SHA-256 `53d6fef082e9f996accceb6e1a936be14e94b3ea848350e2b43934ef5e76628b`, and `research/amendment5-review-receipt.md` SHA-256 `e50208aa1dff37c9018b271e03b56d23e606904e6e74d9743eb485b9a506a654`. These are contract evidence only.
