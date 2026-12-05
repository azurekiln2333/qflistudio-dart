# Portable Dart synchronous start handle and stop receipt

Date: 2026-12-05. Status: implementation source reviewed; hosted checks pending.

The review accepted the single-controller design after adding the explicit
no-mainDone termination branch and its real Isolate.exit regression. Root
assigned only lib/portable_dart_runtime.dart and the focused new
test/portable_dart_controlled_runtime_test.dart. Both files now implement the
reviewed design and passed an independent source review. Exact-head hosted
validation is still pending. This record is not a runtime receipt.

The implemented public surface omits receiverCapture until the bounded-output
unit supplies it. The legacy Future API and controlled API share one private
controller. Tests use narrow zone-scoped acquisition operations with real IO
and the existing supervisor as production defaults. The reviewed file hashes
are runtime `289b80a60c8c27aa8434a104fb6c080d6b3b6047a9c86c7799322a6499c900b0`
and test `fbb4711ee0d8ea8b1f9dc5adc2c27559bf8b5247dac0ba00170419c9d35ea2c7`.
The input snapshot validation and execution-worker suffix remain unchanged.

## Decision and change boundary

Add one synchronous product-owned handle over one run controller. Refactor the
existing Future entry point into a compatibility view of that controller.
Reuse InterpretedIsolateSupervisorHost for every native worker. The controller
owns setup, terminal arbitration and resource cleanup; the supervisor continues
to own native creation, descendants and exit observation. A second receiver
lifecycle or worker tree is rejected.

This research file is the only write in this unit. It does not implement or
activate a receiver. Production code, tests, UI callers, output defaults and
the existing watchdog remain unchanged. The finite-input five-file unit and
portable-output-boundary-design-20261205.md are frozen inputs to this design.

The behavior gap is precise: the receiver needs a stop owner before the first
asynchronous runtime operation and a receipt proving resource release. Today
the owner arrives after setup, and a completed cancellation Future does not
describe scratch-cleanup failure.

## Accepted API and source evidence

Core authority is 97cad7ed134f6f9f3f1dae00a1a4a51586b4a524. The files below were
read from that exact Git object, rather than from the sibling working tree.

| Core97 source | Requirement |
| --- | --- |
| interop/ohos/receiver/v1/types.ets:121-135 | ReceiverStopOutcome has runtimeStopped/resourcesReleased. ReceiverRuntimeHandle has completion and stopAndRelease(reason). Runtime outcome has exitCode/reason/text/outputTruncated. |
| types.ets:237-239 | startRuntime returns its handle synchronously before native asynchronous startup. |
| receiver_host.ets:219-234 | The host stores the handle, marks dispatch, then observes completion. A later continuation must publish runtime results. |
| receiver_host.ets:253-271 | The host latches its first stop reason and publishes its cleanup Promise before notifying callbacks. |
| receiver_host.ets:274-308 | The host awaits preparation and runtime stop. It releases the input stage only when both runtime booleans are true. Unconfirmed stop retains session ownership. |
| receiver_host.ets:311-331 | Timeout/cancel/dispose are host terminal policy. Output is read from the recorded runtime outcome. A nonzero exit or an outcome alone does not prove cleanup. |

Current product anchors refer to the frozen finite-input working files.

| Product source | Current behavior to preserve or close |
| --- | --- |
| lib/portable_dart_runtime.dart:29-79 | An async start snapshots and validates input, then awaits path resolution and scratch creation before constructing a run owner. |
| same file:81-109,136-173 | The Future returns after root spawn. finish caches cleanup, awaits host.stop and scratch deletion, then completes exitCode. |
| same file:100-105 | A FileSystemException during scratch cleanup emits a real diagnostic and changes only exit 0 to 127. cancel still resolves normally. |
| same file:111-133,154-161 | Natural completion requires native idle plus all ordered output exit markers. Output messages are ignored after finish has begun. |
| same file:249-272 | Default streams retain line splitting, final partial lines and CRLF handling. Their close Futures are deliberately not awaited. |
| vendor/tom_d4rt/lib/src/stdlib/isolate/interpreted_isolate.dart:96-140,188-250 | The existing host registers paused native workers, tracks pending creation, kills late workers, awaits native exits and caches stop. |
| lib/dart_runner.dart:364-395 | The UI awaits startPortableDart and forwards its streams, exitCode and cancel. It handles the existing standard startup exceptions. |
| lib/dart_catalog_audit.dart:248-280 | The audit retains a late-launch cleanup continuation after startup timeout. Its existing Future behavior must remain intact. |
| tool/portable_content_runner.dart:11-29 | The content helper awaits the same API, listens to both streams and cancels in finally. |

The supervisor broker orders descendant spawn requests with native exit
observations. Its output-port markers separately order worker output. Keep both
mechanisms. Delays, mainDone alone, a zero exit code or an empty current worker
map do not replace them.

## Proposed additive Dart surface

The following names describe new product-owned Dart API, not Core exports. The
ArkTS adapter still implements the exact Core97 interfaces above.

Proposed entry: startPortableDartControlled(packages, entryUri, projectPath,
argv, stdinBytes, optional receiverCapture). It returns a PortableDartHandle.

PortableDartHandle contains:

- run: PortableDartRun, with the existing stdout, stderr, exitCode and cancel;
- completion: Future<PortableDartOutcome>;
- stopAndRelease(reason): Future<PortableDartStopOutcome>.

PortableDartOutcome contains exitCode, reason, and an optional bounded receiver
output snapshot with text and outputTruncated. PortableDartStopOutcome contains
runtimeStopped and resourcesReleased. Names are provisional until the owning
implementation review; the two booleans and two Core promises are mandatory.

The handle, its run view and all Future identities exist before setup is
scheduled. The controlled entry exposes the same run immediately. The default
capture option is absent, so ordinary callers retain separate line streams.
run.cancel delegates to the same controller with a cancel cause.

receiverCapture is a dependency on the separate output design, not permission
to add a root-only collector. Receiver mapping requires a real bounded raw
snapshot. An absent snapshot cannot be mapped to fabricated empty output. The
unresolved shared append primitive therefore still blocks a complete receiver.
Lifecycle work alone cannot advertise receiver readiness.

No Core stop-reason enum is copied into a second wire schema. A thin adapter
maps Core completed, cancel, timeout, dispose, receiver_error and close values
to a product control reason. It maps the final output snapshot to Core's
text/outputTruncated without reconstructing text from line events.

## One controller and owned resources

The controller records independent facts instead of overloading one
isFinished flag:

- immutable source, argv and stdin snapshots plus any captured validation error;
- setup progress and a setupQuiesced Future completed in setup finally;
- a stop/finish latch, the first committed terminal cause and control reason;
- nullable scratch, output ReceivePort, subscription and supervisor owners;
- the cached native-stop operation and one cached cleanup receipt Future;
- startup outcome, final runtime outcome and output sink state.

The only application worker owner is the existing supervisor. It handles root
and descendant creation through the same host. Do not introduce receiver-only
Isolate.spawn or kill calls, alternate child registries or a second finish
method.

The input projectRoot is borrowed, including a Core-owned materialized stage.
Only the runtime-created scratch leaf belongs to this controller. The runtime
never deletes projectRoot, releases its incoming URI grant or reports that
Core's stage has been released. Those remain stage.release responsibilities.

## Setup and stop protocol

### Synchronous creation

1. Allocate the controller, handle, output views and value-completion holders.
2. Copy and validate packages, argv and stdin synchronously, as before the
   first await today. Retain the original error and StackTrace on failure.
3. Schedule setup for a later continuation and return the handle. Do not
   resolve paths, create scratch, create a supervisor or spawn native workers
   before returning it. Do not call receiver publication callbacks here.
4. The scheduled continuation first checks the stop latch and validation result.
   A stopped or invalid run acquires no new native or filesystem resource.

Known validation failures become a failed controlled handle, not a thrown
receiver startup that can lose an acquired owner. The legacy wrapper described
below still exposes those failures through its Future with the original type.
The controller stores startup failures as values; it does not leave an unused
error Future unobserved when only the receiver API is used.

### Setup acquisition

Setup follows the current sequence: resolve optional project path, create
scratch, create messaging/supervisor owners, then await root spawn. It checks
the stop latch before every new acquisition and after every await. A newly
returned resource is assigned to its owner field before the post-await check.
The check cannot discard a resource acquired while cancellation was pending.

Supervisor construction, owner assignment and root-spawn registration have no
intervening await. The root spawn uses host.spawn, so a stop during native
creation is already covered by the host pending set and paused registration.
The controller never resumes an unowned root on its own.

Setup always settles setupQuiesced in finally. It records a startup result and
requests finalization without awaiting finalization. Cleanup may await
setupQuiesced; setup must never await cleanup. This removes the setup, cleanup,
setup deadlock on failure or early cancellation.

### Synchronous stop latch

The first stop or finish request sets the launch fence synchronously, before
any await or callback. It publishes a Completer-backed cleanup Future before
starting cleanup or notifying observers. Reentrant and repeated calls receive
that same Future. Do not assign a Future only after an async body's synchronous
prefix has run.

If a supervisor already exists, initiate its cached stop immediately. Do not
wait for setupQuiesced first: setup can be awaiting root creation, and the
supervisor must reject or kill that pending root. If no supervisor exists, the
synchronous launch fence prevents setup from constructing one later.

Cleanup awaits both the outstanding acquisition barrier and the existing
native-stop operation. A stop while resolveSymbolicLinks or createTemp is in
flight waits for that actual operation to settle. Racing it against a stop
Future does not establish quiescence.

| Stop point | Required result |
| --- | --- |
| Immediately after handle return, before setup runs | No path lookup, scratch or native worker starts. Settle startup, outcome and receipt. |
| Path resolution pending | Await resolution or its error. Start no scratch or worker afterward. |
| Scratch creation pending | Capture the returned scratch owner, then clean it. Never abandon its late result. |
| Scratch assigned, before root acquisition | Skip worker acquisition and release the recorded scratch. |
| Native root creation pending | Call the same supervisor stop. Await pending creation, late-worker kill and native exit. Suppress a cancellation-induced spawn-failure diagnostic. |
| Descendant creation pending | Preserve broker ownership and existing pending-spawn and late-worker handling. |
| Program returned but timer or child remains | It is still a live run. Stop must interrupt the owned tree. |
| Natural cleanup already committed | Return its cached operation and preserve its committed terminal cause. |

## Terminal arbitration and completion

The first terminal commitment wins, matching the current cached finish code. A
natural-success commitment occurs only after main completion, supervisor idle
and every created worker's ordered output marker. Before those conditions hold,
cancel can still win. A processed program failure can commit before a later
cancel. Repeated stop never rewrites the cause or starts another cleanup.

| First terminal commitment | Product result before cleanup adjustment |
| --- | --- |
| Natural main plus native idle and output drain | 0, completed |
| Native idle and output drain without mainDone or an earlier failure | 127, programExit; preserve explicit root Isolate.exit termination |
| Syntax or source execution failure | 127, programExit |
| User exception or unhandled child error | 1, programExit |
| Validation, path, scratch preparation or native spawn failure | 127, receiverError |
| Explicit cancel, dispose or timeout control while active | 130, programExit |
| receiverError control while active | 127, receiverError |
| completed control without an already committed result | 127, receiverError; never manufacture successful completion |
| close control while active | 130, programExit; portable run has no preview-close success mode |

Core owns deadline arbitration and maps timeout to 124 in its terminal reply.
The runtime does not replace or modify that watchdog. An external stop reason
remains Core authority even if the runtime just committed its own outcome.
Calling completed after an existing outcome is only a release request.

Completion means that a final execution outcome and output snapshot are
available. It is not a successful-release receipt. The shared finalization
operation settles completion after its cleanup attempt, with the final legacy
exit-code adjustment, and before it delivers the stop receipt. A cleanup
failure still settles an outcome and supplies false release proof; it does not
hang awaiting an outcome that depends on cleanup being invoked again.

For receiver cancellation, keep the accepted bounded output prefix and its
truncation flag through the separately approved output gate. Do not depend on
stdout/stderr listeners or concatenate their lines. Preserve the legacy line
path's behavior of ignoring messages after finalization begins; this unit does
not change cancellation output.

The ArkTS bridge must publish the public completion Promise before resolving
stopAndRelease. Chain the stop return through that same public completion so
Core's registered completion handler records the outcome first. Two separately
delivered platform messages, or only checking a Dart Completer completion bit,
do not prove this ordering. The bridge requires a hosted ordering regression.

## Truthful cleanup receipt

Cleanup performs these steps in order:

1. Keep the launch fence set. Initiate native stop and await setup quiescence.
   No late continuation may acquire another resource.
2. Await the supervisor's actual stop. On success require activeWorkerCount=0,
   pendingSpawnCount=0 and createdWorkerCount=exitedWorkerCount. If no
   supervisor was acquired, setup quiescence plus the fence proves no worker.
3. Only after native stop is confirmed, close runtime-owned message resources
   and release owned scratch. Await recursive deletion of that recorded leaf,
   not a scheduled deletion or unawaited Future.
4. Finalize output sinks and snapshot, then settle the outcome before delivering
   the cached receipt. Clear releasable source references when ownership allows.
   Never await a consumer's stream-close Future.

runtimeStopped is true only after step 2 supplies proof. resourcesReleased is
true only when no acquisition remains, runtime-owned ports/subscriptions are
closed, scratch was never created or its removal is confirmed, and receiver
capture is finalized or released. No subscriber must consume buffered line
events to prove native or filesystem cleanup. Buffered events retained by a
caller's run view are caller-owned stream data, not a live worker.

An awaited successful delete proves removal. A precise path-not-found result
for the exact owned leaf may prove it was already removed. A generic false
exists check, permission failure or attempted delete is not release proof.
Use the platform's actual error type rather than guessed errno values. Delete
no borrowed project or stage path.

| Cleanup observation | runtimeStopped | resourcesReleased | Required handling |
| --- | --- | --- | --- |
| Stopped before any acquisition | true | true | Complete once without starting setup. |
| Native tree stopped and all owned resources released | true | true | Return confirmed runtime receipt. Core separately releases its stage. |
| Native tree stopped, scratch deletion fails | true | false | Keep real diagnostic and owned-path evidence. Preserve scratch for recovery. |
| Native stop throws or exit ownership is unconfirmed | false | false | Retain scratch and required ownership and exit-observation infrastructure. Do not authorize stage deletion. |
| Required port or capture release fails | true if native proof exists | false | Retain the failed owner and report its actual error. |
| Setup or native creation has not quiesced | not settled | not settled | Keep the receipt pending; do not race a timer and report success. |

A scratch cleanup failure preserves today's legacy code rule: change 0 to 127,
keep existing nonzero codes, and emit the real cleanup diagnostic. A previously
successful result then has receiverError reason. A prior user failure or cancel
retains its execution cause; the false receipt independently reports release
failure. Native stop failure produces an internal failure outcome and false
booleans. It never turns cancellation into confirmed stop.

Retain original errors and StackTraces internally for diagnostics and legacy
cancel error propagation. The Core-facing receipt contains the actual two
booleans, without an invented success field or a parallel error envelope.

The first cleanup attempt and its receipt are cached even when false. Core97
can ask to stop an unconfirmed retained session again; it receives the same
truthful receipt. Add no hidden retry that changes a prior false receipt to
true and no recovery API. A later reviewed recovery operation needs its own
ownership and receipt contract.

## Legacy Future compatibility

Keep the public signature and defaults of Future<PortableDartRun>
startPortableDart unchanged. Its async wrapper creates the same controller,
awaits a private value-based startup outcome, then returns handle.run. The
controlled entry exposes the same run immediately. Neither path owns a second
startup, supervisor or cleanup implementation.

| Existing case | Compatibility behavior |
| --- | --- |
| Invalid entry, argv or finite stdin | Legacy Future fails with the same ArgumentError or FormatException and StackTrace. Snapshot and validation still precede asynchronous setup. |
| Path resolution or scratch creation fails | Legacy Future fails with its original standard exception. The controller also settles its internal failure and releases owned resources. |
| Root spawn succeeds | Legacy Future resolves at the current startup boundary, not after program exit. |
| Root spawn fails | Preserve real stderr plus a returned failed run and exit 127 after finalization, as the current catch does. |
| Normal program ends | Preserve line contents, final partial lines, CRLF handling, status and timer or descendant liveness. |
| cancel is repeated or follows normal exit | Delegate to cached cleanup. Preserve the first committed exit code. |
| Scratch cleanup fails | Preserve real stderr and current 0-to-127 mapping. Legacy cancel remains Future<void>; receiver callers inspect the separate false receipt. |
| Native stop throws | Legacy cancel rethrows the retained native stop error. The controlled receipt remains false rather than discarding ownership facts. |

The wrapper must not create an unhandled startup-error Future for controlled
callers. It maps a stored startup result to an error only when the legacy
wrapper is actually awaited. Internal completion is value-based for failures.
An early stop also settles startup, so no compatibility observer is stranded.

No changes are needed in DartProgramRunner, dart_catalog_audit or the content
helper for this unit. Do not replace the audit timeout and late-cancel path or
add startup cancellation UI as an incidental refactor.

## Future implementation file boundary

- lib/portable_dart_runtime.dart: additive controlled handle and value types,
  shared controller, compatibility wrapper and existing sink integration.
- test/portable_dart_controlled_runtime_test.dart: controlled startup races,
  truthful cleanup and unchanged legacy observations. Keep existing runtime
  tests intact as the independent compatibility suite.
- test/portable_isolate_supervisor_test.dart: retain ownership tests; extend
  only if a demonstrated missing native-ownership case requires it.
- A later owned ArkTS/runtime bridge unit: exact Core97 adaptation and
  completion-before-receipt ordering. It must use this handle, not await the
  old Future before constructing a receiver owner.

No supervisor reimplementation, offline-policy change, UI call-site migration,
capability activation, Core edit, watchdog edit or output implementation is
authorized by this research document. Root owns spec integration, commits,
pushes and hosted evidence after implementation is authorized.

## Required GitHub-hosted verification

Use deterministic acquisition gates and narrowly injected operation failures
to force setup races. Tests must invoke the same controller and supervisor,
not a mock lifecycle. Production public defaults remain real IO and native
workers. Supplement forced failures with actual native and heartbeat and
scratch-removal observations. Run every check on GitHub-hosted runners.

| Case | Required assertions |
| --- | --- |
| Handle returned synchronously | Stop owner exists before any asynchronous path, temp or native operation. No publication occurs inside startRuntime. |
| Immediate stop before setup continuation | No acquisition or launch; completion and one true/true receipt settle. |
| Stop during path resolution, including rejection | Await actual operation; never create scratch or spawn afterward. Original startup error remains available. |
| Stop during scratch creation | A late scratch result is recorded and removed before receipt. Creation rejection does not strand setupQuiesced. |
| Stop between scratch assignment and root spawn | No worker starts; exact owned scratch is removed. |
| Root spawn pending | Existing onSpawnRequested and native creation gate proves workers exit and active/pending become zero. |
| Descendant, grandchild and burst spawn races | Reuse current supervisor tests and verify created equals exited. |
| Main returned with live timer or queued unawaited grandchild | Completion remains pending until true idle and ordered output drain. |
| Root calls Isolate.exit before mainDone | Actual native exit and output drain settle completion with 127; cleanup returns true/true and never waits forever for mainDone. |
| Natural result races cancel or failure | Assert first committed cause and one finalization; no false success before idle and drain. |
| Reentrant and repeated stop | Same cached receipt Future/result; one host stop and one deletion attempt, including cached false result. |
| Scratch delete denied or fails | Native stopped true, resources false, real diagnostic, no claimed stage release; legacy 0 becomes 127. |
| Native stop failure | false/false, retained scratch and owner, nonzero outcome, legacy cancel error preserved. |
| Root spawn failure | Legacy returned failed run remains distinct from pre-spawn Future exceptions. Cleanup does not deadlock on setup. |
| Validation and pre-spawn IO failures | Old exception types and copies are preserved; controlled outcome settles without an unhandled async error. |
| stdout/stderr never listened to, or listener paused | Cancel and receipt settle after cleanup without awaiting stream consumer completion. |
| Actual synchronous loop and nested busy worker | Existing real heartbeat stops changing before true receipt; no mock is accepted as tree-stop proof. |
| Receiver completion and stop ordering | After cancellation, Core sees the accepted output snapshot before stopAndRelease resolves and retains the slot on false proof. |
| Default callers | Existing runner, content and audit suites keep signatures, line events, failure mapping and timeout cleanup behavior. |

Relevant existing tests are portable_dart_runtime_test.dart:618-665 for busy
loop and nested real-heartbeat cancellation, and
portable_isolate_supervisor_test.dart:353-379 for pending root, descendant and
burst creation plus natural timer and grandchild liveness. They do not yet cover
a handle available before setup or an independent cleanup receipt.

No hosted run was triggered by this research-only unit. Source readback and
hash equality are preservation checks, not runtime validation. Final acceptance
requires authorized implementation, exact-head hosted results and the separate
bounded-output and platform-port gates.
