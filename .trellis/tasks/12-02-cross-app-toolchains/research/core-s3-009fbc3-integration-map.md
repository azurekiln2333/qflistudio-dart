# Core S3 candidate integration map — 009fbc3

## Verdict and evidence boundary

**SOURCE REVIEW CANDIDATE ONLY. Do not adopt this as a green Core pin or enable a receiver.** The exact Core object exists and supplies a portable ArkTS host plus an additive Dart facade. Dart still needs its own OHOS Ability/platform ports, Flutter-to-runtime bridge, finite-input/argv support, bounded raw output and cleanup acknowledgement. A Core SHA replacement alone cannot supply those pieces.

Reviewed on December 3, 2026:

- Core repository: `E:/MyNewProjects/QFLIProjects/qflistudio-core`.
- Exact Core commit: `009fbc3c23860780f9383a4c994fa95b3334b6b8`, `feat(interop): add shared OHOS receiver lifecycle and grants`.
- Dart source baseline: `0d777702db9916c542c83685f2ab619cd36f115b`, the acknowledged layout commit. All `Dart:` references below use this immutable baseline, not concurrent working-tree changes.
- Current adopted Core checkout/provenance pin in Dart workflows remains `8e031313ffc8d531c5a6b4d131f721f35da04c86`. This research does not change it.
- Frozen task authority remains Next `2ceb001003b4185b01544242116bb7fb0d07e1e4` under `research/amendment3/`.
- Core `lib/interop/interop_toolchain.dart` blob: `eba16a08c0493de2e572ba1f031ded632ef97044`.
- Core `interop/ohos/receiver/v1/index.ets` blob: `907ceee83a577eda0b99ee4e13169b75285063b8`.
- Core `tool/interop/sync_ohos_receiver.py` blob: `b7d499d16ea0d674107c3cc73b2a9c3fc18872dd`.

`git cat-file`, `git show` and read-only Git tree/text inspection supplied the evidence. No Core or Dart code was imported or executed. No build, test, analyzer, formatter, dependency installation, artifact/SDK download, fetch, Git mutation, production edit, pin change or availability change was performed. This new research file is the only authored file for this assignment. Existing concurrent test/packager edits were left untouched. No CI conclusion is asserted for the candidate.

## 1. Exact Dart facade: available API, not a receiver registration

Supported import: `package:qfli_studio_core/interop/interop_toolchain.dart`.

At Core `lib/interop/interop_toolchain.dart:8-12`, the facade exports exactly:

- `interop_capabilities.dart`
- `interop_jsonl.dart`
- `toolchain_catalog.dart`
- `toolchain_commands.dart`
- `toolchain_protocol.dart`

It does not export the legacy `interop_protocol.dart`, an OHOS Want adapter, a Flutter channel receiver, an OS identity/grant implementation or a Dart portable-runtime adapter. Existing legacy imports remain separate. Do not invent a `registerReceiver`, `ReceiverAdapter` Dart class or a `StudioProfile` toolchain-receiver property.

### Candidate signatures relevant to this product

| Core source | Exact callable/model | Intended use and limitation |
| --- | --- | --- |
| `lib/interop/interop_capabilities.dart:98,172-190` | `ToolchainCapabilities.decode(List<int> utf8Bytes)`; `Uint8List get canonicalUtf8`; `String sha256`; `ToolchainPlatformProfile profile(String platform)` | Validate the complete language-owned dual-profile document and compare canonical bytes/digest. The factory is not a public map constructor. Profile lookup accepts `android` or `ohos`; it does not merge them. |
| `lib/interop/interop_capabilities.dart:195-216,220-254` | `ToolchainPlatformProfile.action(String name) -> ToolchainActionDescriptor?`; descriptor fields `action`, `engine`, `mode` are strings; optional `stdinPolicy`, `acceptedExtensions`, `commands`, `queryModes` remain nullable | Consumers must not assume descriptor `action` is the `ToolchainAction` enum or fill omitted options with defaults. |
| `lib/interop/toolchain_catalog.dart:10-28,33-67` | `ToolchainProducts.all`; `byId(String)`; `byAndroidExtensionId(String)`; `byReceiverBundle(String)` -> `ToolchainProduct?` | Identity only. The Dart row at `lib/interop/src/toolchain_products.g.dart:13-18` is `qflistudio-dart` / `dart` / `com.azurekiln.qfli.dart.toolchain` / `com.azurekiln.qfli.dart`. No Ability name, route or availability flag is supplied. |
| `lib/interop/toolchain_protocol.dart:112-155` | `ToolchainLease({required String packageName, required String longVersionCode, required String abi, required String manifestSha256})`; `toJson()` | Android installed-package lease. This is not the OHOS receiver/session binding and does not establish filesystem or PackageManager trust. |
| `lib/interop/interop_jsonl.dart:12-20,72,232` | `ToolchainJsonlDecoder({required sessionId, required lease, required limits, action, artifactTypes, programArtifactTypes = const {}})`; `add(List<int>)`; `finish({required int processExitCode, required bool supervisorConfirmedStop})` | Android JSONL consumption/testing. Not an OHOS final-Want codec or a substitute for actual stop evidence. |
| `lib/interop/interop_jsonl.dart:265-292,348-361` | `ToolchainLauncher = Future<ToolchainProcess> Function(ToolchainLaunchContext)`; `ToolchainDispatcher.start({required sessionId, required lease, required limits, required launch, action, artifactTypes, programArtifactTypes, timeout, onEvent, validatePreviewBinding}) -> ToolchainOperation` | Next-owned Android launch/supervisor integration. Do not move this responsibility into the Dart extension or use it as an OHOS interpreter receiver. |
| `lib/interop/interop_jsonl.dart:321-332` | `ToolchainOperation.result`, `done`, `cancel()` | Result, cleanup fence and cancel intent are distinct. A terminal/cancel request alone is not confirmed cleanup. |
| `lib/interop/toolchain_commands.dart:29-42,87-122` | `ToolchainCommandSnapshot({required lease, required nativeLibraryDirectory, required commands, required nativeFiles})`; registry `replaceSnapshots`, `updateSnapshot`, `removeSnapshot`, `resolve(Iterable<String>)` | Pure lookup over Next-validated installed snapshots. No process spawn, PATH alias creation or filesystem verification. No replacement for the app-local terminal delegate is required by S3. |
| `lib/interop/toolchain_protocol.dart:301-331` | `ToolchainRequestEnvelope.decode(List<int> bytes, {required String compiledAbi})`; `validateSemantics({required ToolchainProtocolLimits limits, required int stdinLength})` | Android action envelope, not OHOS `qfli-interop/1` Want parsing. Internal strict JSON implementation types are not directly re-exported by the facade. |

The legacy Core `InteropRequest` still serializes `Map<String, String>` through `toLaunchParameters()` and lacks revision-1 Want `stdinPresent`/generation/argv/options constructor fields (`lib/interop/interop_protocol.dart:285-343`). It cannot be treated as the negotiated OHOS request builder by adding stringified booleans. Conversely, `ToolchainRequestEnvelope` is Android-specific. A future language bridge should receive the ArkTS host's already validated request, not force either incompatible wire model into that role.

Core `lib/services/studio_profile.dart:105-108,155-159` exposes caller-side `interopRunner` and separate background runner, not receiver registration. Wiring those fields would change the standalone app into a cross-app caller; it would not implement the requested receiving boundary.

## 2. Exact ArkTS public entry and port contracts

Consumer import must use the synchronized `index.ets` public entry, not a copied private parser. Core `interop/ohos/receiver/v1/index.ets:1-19` exports the host/types, identity helpers, capability/request codecs, grants and event writers.

Actual factory and lifecycle (`receiver_host.ets:32-49,351-353`; `types.ets:229-237`):

```ts
createInteropReceiverHost(ports: ReceiverPorts): InteropReceiverHost

onColdStart(want: ReceiverWantEnvelope): Promise<ReceiverDecision>
onWarmWant(want: ReceiverWantEnvelope): Promise<ReceiverDecision>
requestCancel(want: ReceiverWantEnvelope): Promise<ReceiverDecision>
onReady(): Promise<void>
dispose(): Promise<void>
publishArtifactGrant(binding: ReceiverRuntimeBinding,
  files: readonly ReceiverArtifact[]): Promise<ReceiverGrantRecord>
sweepGrants(): Promise<void>
```

`requestCancel` takes the raw envelope, not a pre-authenticated binding. All three entry paths route through host authentication. A consumer must not duplicate the host's pending/active/busy registry.

### Want and identity shapes

Core `types.ets:2-29`:

```ts
type ReceiverParameterScalar = string | number | boolean | null;
type ReceiverParameterValue = ReceiverParameterScalar |
  readonly ReceiverParameterScalar[];
type ReceiverParameters = ReadonlyMap<string, ReceiverParameterValue>;

interface ReceiverWantEnvelope {
  readonly parameters: ReceiverParameters;
  readonly uri?: string;
  readonly flags?: number;
  readonly type?: string;
}
interface SystemCaller { readonly bundle: string; readonly uid: number; readonly token: number; }
interface ReceiverIdentity extends SystemCaller { readonly version: string; }
```

This is a **Map**, not the native Want parameter record. The Ability must copy native scalar/array values without converting boolean `stdinPresent` or numeric `generation` into strings. Unsupported parameter shapes must not be made acceptable by stringification.

`normalizeSystemCaller(parameters)` reads the actual system keys `ohos.aafwk.param.callerBundleName`, `callerUid`, `callerToken`; `STUDIO_BUNDLE` is `com.azurekiln.qflistudio` (`identity.ets:3-24`). Core cannot prove how a consumer obtained that map. `readOwnIdentity` must use installed self bundle/UID/access-token/version data, not caller claims or the static AppScope version as a runtime identity receipt. `validateOwnIdentity` checks exact bundle and canonical decimal version (`identity.ets:36-40`). OS extraction/version/flag APIs still require owner-reviewed pinned SDK evidence and eventual device proof; this review does not invent them.

### Required `ReceiverPorts`

Exact properties at Core `types.ets:208-224`:

```ts
receiverBundle: string;
studioBridgeAction: string;
clock: ReceiverClock;
sha256: (bytes: Uint8Array) => string;
readOwnIdentity: () => Promise<ReceiverIdentity>;
readCapabilities: () => string;
hasInputReadGrant: (flags: number) => boolean;
createStage: (binding: ReceiverRuntimeBinding) => Promise<ReceiverProjectStage>;
startRuntime: (request: ReceiverRequest,
  context: ReceiverExecutionContext) => ReceiverRuntimeHandle;
replyToStudio: (reply: ReceiverReply) => Promise<void>;
grants: ReceiverGrantPorts;
```

Notable compatibility requirements:

- `sha256`, `readCapabilities` and `startRuntime` are synchronous. An asynchronous platform hash/resource API or `Future<PortableDartRun>` cannot be assigned to them directly. The platform adapter must present the actual synchronous port contracts without blocking away cancellation.
- `studioBridgeAction` is supplied by the reviewed platform adapter. The reply callback accepts **only** `ReceiverReply`, not an arbitrary target. Legacy `InteropStudio.bridgeAction` is `action.system.qfli.interop.event` in Core `lib/interop/interop_targets.dart:33-43`, but the language's actual Ability/callback route still needs the Next receipt. Do not derive an Ability name from the bundle catalog.
- `clock.now(): number`, `epoch(): string | null`, `schedule(delayMs, callback): () => void` are defined in `types.ets:160-165`. Deadline/epoch continuity is not a wall-clock timestamp substitute.
- Construction makes no port calls. The host authenticates system caller/correlation before capability, identity, URI, grant or session operations (`receiver_host.ets:25-29,82-101`). The Ability must preserve that ordering on cold and warm Wants.

### Stage, finite input, runtime and result

Core `types.ets:130-159,112-126`:

```ts
interface ReceiverFiniteInput {
  readonly stdinPresent: boolean;
  readonly bytes: Uint8Array;
  readonly policy?: StdinPolicy;
  readonly fallback: ReceiverInputFallback;
  readonly overlay: ReceiverInputOverlay;
  readonly eof: boolean;
}
interface ReceiverProjectStage {
  readonly binding: ReceiverRuntimeBinding;
  readonly projectRoot: string;
  readonly fresh: boolean;
  readonly readArchive: (uri: string, flags: number) =>
    Promise<readonly ReceiverArchiveEntry[]>;
  readonly materialize: (files: readonly ReceiverFile[]) => Promise<void>;
  readonly prepareInput: (input: ReceiverFiniteInput) => Promise<void>;
  readonly release: () => Promise<boolean>;
}
interface ReceiverRuntimeHandle {
  readonly completion: Promise<ReceiverRuntimeOutcome>;
  readonly stopAndRelease: (reason: ReceiverStopReason) =>
    Promise<ReceiverStopOutcome>;
}
interface ReceiverRuntimeOutcome {
  readonly exitCode: number;
  readonly reason: ReceiverRuntimeReason;
  readonly text: string;
  readonly outputTruncated: boolean;
}
interface ReceiverStopOutcome {
  readonly runtimeStopped: boolean;
  readonly resourcesReleased: boolean;
}
```

`ReceiverExecutionContext` also carries `binding`, `projectRoot`, `input`, `deadlineMs`, `previewReady(): void` and `publishArtifacts(files): Promise<ReceiverGrantRecord>` (`types.ets:152-159`). `ReceiverRequest` includes typed `action`, language/entry, finite stdin bytes, files, `readonly string[] argv`, options and correlation (`types.ets:67-81`). `ReceiverRuntimeBinding` contains authenticated caller, expected receiver bundle, session ID/token, generation **and receiver identity**.

The handle must be returned synchronously before any later asynchronous runtime start (`types.ets:219-220`). Its stop latch must fence cancellation during Flutter/project/runtime startup. Host completion then calls `stopAndRelease`, and releases the input stage only after both runtime booleans are true. Unconfirmed cleanup retains the session/stage and cannot become successful cancellation (`receiver_host.ets:214-230,255-289`). Do not return `{true,true}` merely because an RPC or Future completed.

For Dart's `request-only` profile, host-selected fallback is EOF and overlay is none; explicit bytes remain exact and finite (`receiver_host.ets:200-214`). No project `input.txt` fallback is authorized. The decoder enforces native boolean presence, at most 4096 UTF-8 stdin bytes without NUL, canonical argv/options, at most 64 files/262144 decoded bytes and read-granted payload URI (`request_codec.ets:12-13,97-118,121-133,188-245`). Dart run options must stay `{}`; the shared parser returns no options for non-query/non-preview actions (`request_codec.ets:184-185`).

A current candidate behavior to preserve/review, not silently rewrite: both legacy probe and explicit capabilities route through `capabilityReply`, but only explicit `purpose=capabilities` records execution negotiation (`receiver_host.ets:112-125`). The frozen task's §11 requires additive capability discovery plus explicit negotiation (`Dart: research/amendment3/design.md:1103-1128`). An older Core research proposal is not authority over these current source signatures or frozen text.

## 3. Shared source copy and capability resource mapping

Core's source set has exactly ten files at this candidate:

`capability_codec.ets`, `event_writer.ets`, `identity.ets`, `index.ets`, `payload_grants.ets`, `receiver_host.ets`, `request_codec.ets`, `session_registry.ets`, `strict_json.ets`, `types.ets`.

Core `tool/interop/sync_ohos_receiver.py:19-24,60-102,125-151,155-166` supplies:

- Source: immutable Git blobs under `interop/ohos/receiver/v1` selected with a full `--core-ref`.
- Fixed destination relative to `--consumer-root`: `interop/shared/core`.
- Metadata: `CORE-SOURCE-MANIFEST.json` with `schema`, `sourceRevision`, `sourcePath`, sorted `{path,length,sha256}` records; `CORE-SOURCE.sha256` hashes exact manifest bytes with its own trailing LF.
- `--check` reports missing/changed/unexpected paths without repair. `--sync` never deletes unexpected files and refuses unsafe destinations.

**Integration path trap:** to produce the task's intended compiled subtree `ohos/entry/src/main/ets/interop/shared/core/`, a future authorized invocation must pass **`<Dart>/ohos/entry/src/main/ets`** as `--consumer-root`, not the repository root. The script itself does not append the OHOS path. Do not run sync in this review or copy uncommitted Core files.

Candidate command shape for future hosted integration only, after the root has approved an exact green pin:

```text
python <Core>/tool/interop/sync_ohos_receiver.py --check
  --core-root <Core> --core-ref <approved-full-Core-SHA>
  --consumer-root <Dart>/ohos/entry/src/main/ets
```

`--sync` is the separate source-generation mode; neither mode has been run here. Receiver copying does not generate the language capability resource or any OS adapter.

Language canonical input remains `Dart: toolchain/capabilities.json:1-60`. Its OHOS declaration is only source `.dart` run, `portable-dart`, `request-only`, no outputs/commands, final delivery, receiver presentation, `nestedPath=false` (`:40-57`). The Android compile/run profile stays in that same full document.

A future generated OHOS rawfile resource must contain the **complete dual-profile canonical document**, not only the OHOS action list. Its filename and Flutter/internal-channel resource delivery are language-owned integration choices, not candidate exports. Core Dart `ToolchainCapabilities.decode` returns canonical bytes/digest; ArkTS `decodeReceiverCapabilities(raw, sha256)` validates both profiles, retains the complete canonical JSON/digest, and projects only OHOS actions (`capability_codec.ets:153-185`). `canonicalizeCapabilityInput(raw)` alone is not the full schema validator (`:188-192`). Core's receiver sync tool does not perform this resource generation.

## 4. Concrete Dart/OHOS future file map

New file names marked **proposed** are integration locations, not existing APIs or authorization to implement.

| Dart consumer path | Existing evidence at baseline | Future integration responsibility / preserve |
| --- | --- | --- |
| `ohos/entry/src/main/ets/interop/shared/core/` (new generated tree) | Absent from Dart Git tree | Copy all ten exact approved Core sources plus generated provenance using the actual sync destination rule. Never hand-edit shared codec/registry files. |
| `ohos/entry/src/main/ets/entryability/EntryAbility.ets` | `:18-84` has only window/engine setup and platform channel; no cold/warm receiver or destruction hooks. `:40-82` handles progress/offline URL/share/picker only. | Existing engine owner is the concrete Flutter-channel attachment/readiness point if reused. A separate receiver Ability needs its own reviewed engine/bootstrap path. Preserve plugin registration, startup progress, colors, offline `openUrl/openAgreement` refusal and local picker/share. Readiness means runtime bridge ready, not merely window creation. |
| `ohos/entry/src/main/ets/interop/InteropAbility.ets` (proposed language-owned route) | No receiver Ability exists; `module.json5:14-35` registers only `EntryAbility` with home action. | After an actual Next route receipt, wire platform cold/warm Want envelopes, ready/dispose and fixed replies to `createInteropReceiverHost`. Whether this is a new Ability or reviewed extension of the current one is an owner decision. Core identity catalog does not settle it. |
| `ohos/entry/src/main/ets/interop/InteropReceiver.ets` (proposed adapter) | Absent | Own `ReceiverPorts`: native Want Map conversion, self identity, SHA-256/clock/capability access, OS-granted ZIP staging and exact runtime bridge. Keep common auth/path/busy/cancel/result policy in Core. |
| `ohos/entry/src/main/module.json5` | Home-only Ability; permission list is READ_PASTEBOARD (`:24-44`) | Add only the reviewed receiver route/metadata when authorized. Preserve existing launcher, permission, bundle and API/ABI policy. Do not invent action/Ability strings or add a service/background fallback. |
| `ohos/entry/src/main/resources/rawfile/<capability-resource>` (proposed generated resource) | No capability resource in baseline tree | Generate full canonical `toolchain/capabilities.json` and compare exact digest with Android/Core. No hand-maintained OHOS-only declaration. |
| `lib/main.dart` and a proposed `lib/interop/dart_receiver_runtime.dart` | `main.dart:67-84` initializes binding/profile and starts app; only `qflistudio/platform` progress calls at `:82-94`. | Register a language-owned internal receiver/runtime channel and its synchronous-start/stop fence early enough for cold-start queued work, then signal readiness. Method names/channel schema do not exist in candidate Core and need a separate owner design; do not pretend `StudioProfile.interopRunner` registers a receiver. Keep ordinary app profile/availability unchanged until gates. |
| `lib/portable_dart_runtime.dart` | `startPortableDart` signature `:27-31`; `PortableDartRun` line-stream/exit/cancel model `:11-22`; async setup and spawn precede returned handle `:40-49,100-135`. | Reuse real interpreter/supervisor, but extend an opt-in cross-app path for bounded finite bytes, argv and bounded raw output. Provide a handle before any async start, real cleanup outcomes and a distinct completion/stop fence; do not claim existing return type already matches S3. Preserve default editor/content behavior. |
| `lib/dart_project_sources.dart` | `load({required projectPath, required entryFile})` `:12-46`; source tree loader ignores hidden/build and reads `.dart` files `:49-67`. | Reuse package/import mapping only for the fresh validated receiver stage and bound entry. It is not an authenticated URI/archive parser and must not read the caller's original project path. Preserve admitted non-Dart data files in the stage for runtime IO. |
| `lib/dart_runner.dart` | Portable local branch `:364-378` loads project then awaits `startPortableDart`; returned `ProgramRunResult` is a UI line-stream wrapper. | Keep the ordinary local runner intact. A dedicated receiver adapter may reuse the same lower runtime, not simulate an OHOS request by calling a UI runner that cannot receive stdin/argv or typed cleanup. |
| `vendor/tom_d4rt/lib/src/security/offline_host_policy.dart` | Constructor has roots/output only `:16-26`; `stdin` always throws `:184-187`; output sends raw text without quota `:225-243`. | Opt-in finite supplied-input and bounded output implementation is required. Default denied stdin, network/process/path ceiling and existing tests stay unchanged. Do not expose real host stdin or infer input.txt fallback. |
| `vendor/tom_d4rt/lib/src/stdlib/isolate/interpreted_isolate.dart` | Child `_request` passes `runtime?.hostPolicy` unchanged `:563-595`. | Future finite-input policy must prevent replay into every descendant. Task's existing chosen policy is root input, descendant EOF; preserve real supervisor ownership. |
| `test/portable_dart_runtime_test.dart`, `test/portable_offline_policy_test.dart`, `test/portable_isolate_supervisor_test.dart` | Existing production runtime/policy tests; no new S3 integration in baseline | Extend opt-in input/argv/raw-output/late-start/stop proof separately; retain omitted-input denial and existing local semantics. Root/p5 own test implementation, not this review. |
| `test/native_entry_ability_test.cjs` and future receiver adapter tests | Existing harness asserts exactly the one platform channel `:81-82` and preserves offline routes `:102-135` | Any future receiver channel needs deliberate harness coverage, native scalar preservation, cold/warm auth-before-side-effect, fixed callback, readiness/busy/cancel/generation and cleanup outcomes. Do not erase existing offline assertions to make added channels pass. |
| `.github/workflows/ohos-build.yml` | Core env/ref `:51,82`; packages through `tool/ci/ohos_build.py` `:108` | After actual approved Core receipt, align env/ref, generated-copy checks, capability parity and adapter tests. Exact SDK ArkTS/HAP/device evidence remains separate from portable Node doubles. |
| `.github/workflows/application-build.yml`, `.github/workflows/apple-build.yml` | Existing Core refs/provenance list in section 6 | A future shared pin affects all product platforms, not only OHOS. Keep stock-Core preparation and existing product jobs; require exact-head hosted integration before adopting. |

`ohos/entry/src/main/ets/entryability/PickerBridge.ets:74-81` reads a whole URI file based on its size and has no interop quota/archive ownership contract. It is a user picker route, not an implementation of `ReceiverProjectStage.readArchive`. Do not reuse it unbounded or route untrusted interop requests through an unauthenticated picker method.

`ohos/entry/src/main/ets/pages/Index.ets:56-79` is ordinary FlutterPage/splash/back routing. It needs no speculative redesign for source-run reception. Preserve it unless the chosen actual Ability/engine route requires an explicitly assigned lifecycle hook.

## 5. Concrete incompatibilities and owner decisions

### I1 — Async local start is not S3's synchronous cancellation handle

Core `types.ets:219-220` requires `startRuntime(...) -> ReceiverRuntimeHandle` synchronously. Dart `startPortableDart` returns a Future and awaits canonicalization, scratch creation and host spawn before returning its cancel closure (`lib/portable_dart_runtime.dart:27-49,100-135`). A wrapper that awaits this Future before registering cancel can launch after timeout/cancel. Required future adapter contract: synchronously publish a generation-bound stop latch; apply it before/after every asynchronous startup transition; retain a real completion/cleanup acknowledgement. No implementation or new API name is approved here.

### I2 — Supplied stdin and argv are not implemented in the current interpreter boundary

Core request/context carries `stdinPresent`, finite bytes, EOF and argv. Current runtime signature has neither; `_ExecutionRequest` has neither (`:138-145`); interpreted main receives an empty argument list (`:179-181`), and policy stdin always throws. Therefore the declared OHOS request-only action cannot be accepted by simply adding a MethodChannel call. Explicit empty input must yield EOF, supplied bytes must remain finite/bounded, and omitted ordinary local input must retain existing denial. The authenticated receiver supplies EOF for absent request-only input; it does not read the app's stdin or a project file.

### I3 — Existing output streams cannot provide bounded exact final text

`_OutputLines.add` concatenates unbounded pending text until LF, removes LF and strips CR (`portable_dart_runtime.dart:208-230`). A later join cannot reconstruct original output. Vendor `_RunStdout._emit` sends unrestricted text messages (`offline_host_policy.dart:225-243`). Core `boundReceiverText` caps the **already accumulated final string** at 4096 UTF-8 bytes (`event_writer.ets:12-32`); it does not bound earlier Dart allocations, line buffers or channel queues. A future receiver path needs bounded raw capture before line splitting/message accumulation, accurate truncation and continued owned-worker cleanup. Keep local UI line-stream semantics separate.

### I4 — Successful Future/cancel return is not a typed cleanup receipt

Existing runtime `finish` awaits `host.stop`, attempts scratch deletion and can encode cleanup failure as a diagnostic/exit 127, then returns a generic `Future<void>` cancel (`portable_dart_runtime.dart:58-75,130-135`). It supplies no separate `runtimeStopped` / `resourcesReleased` result. It also does not own/release the OHOS granted input stage. S3 requires actual runtime stop/resource proof and independently calls stage release before `confirmedStop=true` (`receiver_host.ets:255-289`). Future integration must preserve error/unconfirmed states; converting any completed cancel Future into both true booleans is invalid.

### I5 — Required platform ports and inter-language bridge are not included

Core receiver source deliberately imports no OHOS SDK or Flutter services. Dart's current Ability has no receiver lifecycle, no native identity/version lookup, no input-grant check, no owned ZIP stage and no fixed Studio reply implementation. The bridge must carry already validated scalar/byte/binding facts to Dart, not make Flutter re-authenticate caller-supplied claims. Exact OHOS SDK APIs, receiver Ability routing, channel names and message contract require root/Next review. This is an integration gap, not a reason to modify Core's common state machine.

### I6 — New catalog does not finish legacy discovery/route migration

Candidate `ToolchainProducts` has the eleven identities but explicitly excludes Ability names/support (`toolchain_catalog.dart:31-32`). Legacy `InteropTargets.all` remains `[java, cpp, python]` (`lib/interop/interop_targets.dart:45-101`), and generator `tool/interop/generate_catalog.py:18-21,78-98` emits Dart rows and a JSON query export, not an ArkTS Ability-route catalog. Thus the candidate alone does not make Next discover or launch Dart. Next/Core own the reviewed discovery/route handoff; Dart must not invent an `InteropTargets.dart` getter, implicit route or availability claim.

### I7 — Source copy API differs from older proposal names

The actual input is `ReadonlyMap`, actual port type is `ReceiverPorts`, runtime return is `ReceiverRuntimeHandle`, and cancellation accepts `ReceiverWantEnvelope`. Earlier research mentioning `ReceiverPlatformPorts`, `ReceiverAdapter`, record parameters or `requestCancel(binding)` is a proposal, not the candidate API. Consumer code must use `index.ets` exports at the exact adopted revision and the real signatures in section 2.

### I8 — No separate grant exemption is needed or authorized for Dart run

`ReceiverPorts.grants` is required even though Dart's OHOS profile has `outputs=[]`. Its exact operations are `create(binding, files, createdAtMs, expiresAtMs) -> Promise<ReceiverGrantCreated>`, `persist`, `recover`, `revoke`, `deleteOwnedData` (`types.ets:199-207`). Core controls 900000 ms retention and epoch recovery (`payload_grants.ets:7,30-63,78-95,137-170`). This unit should never publish a Kernel/output grant for OHOS run. A future no-artifact adapter still needs truthful grant/storage behavior; do not fabricate success, relax output validation, or claim copy-only provenance supplies OS grant proof.

## 6. Deferred pin and hosted integration surface

No pin change is proposed now. Once the Core owner supplies a reviewed green merged SHA/API receipt, root must consider the complete existing pin surface at Dart baseline:

- `.github/workflows/application-build.yml:68` checkout and `:184` emitted `coreCommit`.
- `.github/workflows/apple-build.yml:66,237` checkouts and `:160,286` emitted `coreCommit`.
- `.github/workflows/ohos-build.yml:51` `CORE_REVISION`, `:82` checkout; `tool/ci/ohos_build.py:235` records the env value.
- `pubspec.yaml:13-14` and `pubspec.lock` use sibling path `../qflistudio-core`, not a Git SHA dependency. Do not invent a pubspec Git pin or run dependency restore locally.
- Active official-Flutter preparation is Core-owned `tool/ci/prepare_flutter_core.py`, invoked by Dart application workflow `:99` and Apple `:104,255`. The old local `tool/ci/prepare_core.py:18` has a different historical `573d1b6...` default, but those workflows do not invoke it. Do not mechanically rewrite it or reapply the old stock patch to the developer's shared Core.

Required future evidence remains exact approved Core source, exact Dart PR head, synchronized file/manifest digest, full dual-profile capability parity, hosted producer/runtime/adapter checks, genuine ArkTS/HAP build, and separate installed OHOS caller identity/grants/runtime/cancel evidence. Android Next-UID/signer/16-KiB and preserved-SDK provenance gates are unaffected.

## Handoff

**READY as a source integration map only.** Exact candidate objects were available. No production/pin/availability changes were made. Root owns any adoption, actual route/SDK decisions and implementation assignment; p5 owns future regression work. Do not report Core S3 green, a compiled receiver, authenticated device reception or OHOS execution availability from this file.
