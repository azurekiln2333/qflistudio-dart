# Dependency readiness audit — December 5, 2026

Read-only audit of immutable local Git objects, owner receipts and GitHub
metadata/logs. No upstream source edits, Git mutations or artifact downloads.

## Core S3: accepted, awaiting scoped Dart adoption

Accepted implementation: `97cad7ed134f6f9f3f1dae00a1a4a51586b4a524`.
Core PR #5 merged on December 4 at 02:46:20 UTC. Original acceptance record
was published in documentation commit
`0fff0893c8faee2d2a6f72d5c703d5d9acdbe74a`, blob
`2adbaa469ba2178c3a903ff133572d4a7ddf1ad5`. Current archived path is
`.trellis/tasks/archive/2026-12/12-03-cross-app-toolchains/research/accepted-merge-receipt.md`,
blob `5da314cd7c215c78ec9eb5e05e557833b28ea54f`.

| Exact merge run / attempt | Verified result | Selected job evidence |
| --- | --- | --- |
| 47254204593 / 1 | 9/9 success | check 144777262008; interop-contract 144777261819; interop-arkts 144777261962 |
| 47254204633 / 1 | 2/2 success | official consumer 144777261710; OHOS consumer 144777262098 |

The accepted source includes hosted A46 package grammar and correlation tests.
The codec entry is `lib/interop/interop_toolchain.dart`; capability parsing uses
`ToolchainCapabilities.decode`, `canonicalUtf8` and `profile`. The canonical
producer is `tool/interop/canonicalize_capabilities.dart`, blob
`a9f3e0142a5f57e4af02c98962518e3eb7b9d5dd`, with input/output/digest-output
arguments and an optional check mode. Execute it only in hosted CI.

OHOS synchronization uses `tool/interop/sync_ohos_receiver.py --sync|--check`
with the exact core root/ref and consumer root. Public receiver entry is
`interop/ohos/receiver/v1/index.ets`; `createInteropReceiverHost` takes
`ReceiverPorts`. The accepted ten-file receiver manifest digest is
`075d71ab737c731414a804c094583484210efeb0ddd045df2e9f045a68c497de`.

The receipt covers real ArkTS compilation at API 26. This product's API 24
consumer must compile its actual synchronized receiver and ports in its own
hosted workflow. OS caller identity, URI grants, runtime stop, installed-device
execution, signing and promotion are not accepted by this Core receipt.

Core finite-input types and separate completion/stopAndRelease handles exist.
Dart's portable backend still needs its owned finite raw input, argv, bounded
raw output and cleanup acknowledgement integration. A dependency pin alone
cannot implement these ports. The receipt bars an automatic cross-product pin
wave; it does not bar this task's already-authorized scoped Dart integration.

## Next: host subunits, no complete runtime/release gate receipt

Next PR #3 merge `fc60974438fef2786dfeb0095722c29a091c869c` is a package
identity subunit. Its PR and `research/android-host-unit1-source.md` explicitly
exclude availability and actual Next UID execution. At audited remote main
`972bbf25dcdd32b64abebbfeb48674fac63822d6`, workflow inventory contains only
agent-conversation-ui, android-toolchain-host-check,
android-toolchain-snapshot-native-check and app-installers. No accepted actual
Next UID/API29+/16 KiB reusable gate, uploader wrapper or attestation-verifier
implementation receipt/pin was found. Manifest-decoder PR #4 is open at
`4717bad66743cddfa12972d6ab17cc031b598671`; other source subunits do not
constitute complete runtime acceptance.

Release's `validation.md:211-221`, updated in
`3c1c3bd7596d4173469068553c91a97c2d411225`, independently preserves the
missing Next UID/signer/device, uploader/verifier and hosted acceptance gates.

## Acquisition: no adopted implementation

Preserved-binary proposal `4cae11d82149d614887f8d5b762ebf5a2876ef65` remains
UNADOPTED in release `validation.md:155-161`. Next review
`71735857d4143fe07749acd6f84b10c2a0f4e2d9` accepted architecture only. A6
also keeps acquisition and the canonical ZIP/payload adapter unadopted. No
approved input-policy bootstrap pin or authenticated acquisition/build receipt
was found. Public signing-tools main
`a41ff44c81426da2fd8f0ace5d152984e6bbad8c` transports the signature classifier;
it does not deliver those missing gates.

## Contract update

Next A6 `b3c53351fd01cc3dd6996aa910e9bbbaa302098d` is officially adopted.
Root preserved its exact objects under `research/amendment6/`. Its changes
are JSON-product-only; no additional Dart implementation is required beyond
the already pending A46 work. No contract SHA is implementation acceptance.
