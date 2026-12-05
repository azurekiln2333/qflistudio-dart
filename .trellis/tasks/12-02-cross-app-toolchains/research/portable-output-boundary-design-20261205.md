# Portable receiver output boundary — source design

Date: December 5, 2026. Scope: design only. No output implementation is
authorized by this record. The frozen finite-input five-file unit is unchanged.

## Conclusion

A collector cap or an additional SendPort sink cannot satisfy the aggregate
transport requirement with the present synchronous interpreter. The smallest
algorithm that preserves synchronous output uses one run-shared synchronous
append gate and one 4096-byte buffer. This repository has no proven portable
primitive implementing that gate. A port/credit alternative needs transparent
interpreter suspension, which is a separate evaluator change. Do not implement
an allegedly bounded sink while leaving either gap unresolved.

The bound covers retained receiver text and application-directed output
transport. It cannot bound an
arbitrary guest String, arbitrary guest SendPort messages, Isolate.run results,
the number of guest workers, or the existing supervisor's lifecycle metadata.
Those objects are not receiver output. A bound over every runtime queue would
require a separate execution-resource contract. Existing per-sink decoder
residues and worker metadata remain O(worker count); this is not a total-process
memory bound. Their finalization is an additional gap listed below.

## Accepted API and actual source

Core authority is exactly 97cad7ed134f6f9f3f1dae00a1a4a51586b4a524.
Its interop/ohos/receiver/v1/types.ets exports:

- ReceiverPorts.startRuntime(request, context) returns ReceiverRuntimeHandle
  synchronously.
- ReceiverRuntimeHandle exposes completion and stopAndRelease(reason).
- ReceiverRuntimeOutcome contains exitCode, reason, text and outputTruncated.
- ReceiverExecutionContext carries finite input and a deadline. It exposes no
  streaming output callback, output grant broker or shared-memory primitive.

Core event_writer.ets::boundReceiverText retains the scalar-aligned UTF-8
prefix of at most 4096 bytes. It stops at malformed UTF-16. terminalReply ORs
its result with outcome.outputTruncated. That final clamp is a wire safeguard;
it does not bound earlier Dart allocations or isolate queues.

| Source at this worktree | Existing path requiring an opt-in gate |
| --- | --- |
| lib/portable_dart_runtime.dart:189-195,232-234 | Root diagnostics and Zone.print send full strings. |
| lib/portable_dart_runtime.dart:103,131,164 | Cleanup, native error-listener and spawn errors append directly to line sinks. |
| lib/portable_dart_runtime.dart:249-277 | _OutputLines removes LF/CRLF and accumulates an unbounded partial line. Joining its events cannot recover raw text. |
| vendor/tom_d4rt/lib/src/security/offline_host_policy.dart:327-377 | _RunStdout._emit sends text immediately. write/writeAll/writeln can form large extra strings. add/addStream pass through the incremental decoder. |
| vendor/tom_d4rt/lib/src/stdlib/isolate/interpreted_isolate.dart:626-638 | Descendant print sends directly to the app, or uses the legacy _Print relay. |
| same file:163-170,254-260,641-669 | Native error listeners, spawn failures and Isolate.run failures can carry complete error/stack objects before a root collector sees them. |
| vendor/tom_d4rt/lib/src/stdlib/core.dart:130-139 | print is a synchronous NativeFunction returning null. |
| vendor/tom_d4rt/lib/src/callable.dart:2072-2143 | A synchronous interpreted call executes a synchronous block and rejects AsyncSuspensionRequest. |

## Additive receiver surface

Use one explicit receiver-capture option on the existing runtime start path,
plus a bounded raw result with text/outputTruncated. These are proposed Dart
adapter shapes, not existing Core exports. Keep the default option absent.
Existing editor/verifier callers retain their current independent line streams.

In receiver mode, select the bounded raw path before _OutputLines. Do not also
send unlimited copies to the old stdout/stderr streams. Any receiver-mode line
views must derive only from accepted bounded chunks. Map the final raw result
to Core's actual ReceiverRuntimeOutcome fields; do not reconstruct newlines.

## Satisfying append-gate algorithm

This specifies the required semantics, not a delivered platform primitive.

1. The application creates one run-owned control block before worker dispatch:
   a fixed 4096-byte UTF-8 buffer, committed length, sealed/truncated flags and
   ownership metadata. Every descendant receives a handle to the same block,
   not a copied counter. No worker count restriction is introduced.
2. Every receiver output operation enters the same synchronous gate. Its
   serial acquisition order defines combined stdout/stderr/diagnostic order.
   Scan existing text by Unicode scalar. Do not encode the full source string
   or create a full replacement/newline/join copy. Only the gate holder may
   stage encoded output, at most four bytes per scalar.
3. Commit each complete scalar, including every actual CR and LF, only if it
   fits. At the first scalar that does not fit, seal the entire prefix and set
   truncated. Never fill the remaining one-to-three bytes from later output.
   Exactly 4096 bytes with no discarded text leaves truncated false. Invalid
   UTF-16 seals before the invalid code unit, matching Core's final safeguard.
4. Once sealed, subsequent emissions discard without output messages or
   per-worker overflow notifications. The shared flag supplies the result.
   No output payload is ever sent to an isolate port in this final-only mode.
   There is no unbounded output-request, acknowledgement or wake-up queue.
5. Root print, policy stdout/stderr, decoder output, descendant print and all
   runtime-owned diagnostic formatting use this gate. Preserve the existing
   decoder/lineTerminator semantics. Implement writeln as text plus its actual
   terminator and writeAll as incremental elements/separators under one logical
   operation, rather than allocating the full concatenation.
6. Per-stream decoder state must survive IOOverrides reentry and be finalized
   at a proven stream/worker end. An incomplete encoded tail cannot disappear
   merely because main returned. Handle split UTF-8, explicit close, encoding
   changes and late timer/descendant output. The current code does not provide
   a worker-idle decoder finalization hook; this remains an implementation gate.
7. After all workers and pending spawns settle, read one committed snapshot.
   The retained buffer is 4096 bytes total, independent of worker count. Each
   final snapshot/encoding copy is separately at most 4096 UTF-8 bytes; an
   ASCII UTF-16 representation is at most 8192 bytes. Root/ArkTS/final-reply
   copies must have fixed lifetimes and counts, not retain every snapshot.
   Guest strings remain guest heap objects, not additional queued output.

An actual native/shared primitive would need owner-death recovery and a valid
committed-prefix protocol. Killing a worker while it holds the gate cannot
deadlock other workers or corrupt the prefix. A native mutex with an unproven
kill/recovery rule is not sufficient. Dart-to-native conversion must also obey
the pre-allocation gate; allocating 4KiB per waiting worker is not an aggregate
storage bound. Adding native bridges is new scope and needs separate review.

## Why a port broker alone does not close the gap

SendPort.send is nonblocking. A producer can enqueue indefinitely while the
consumer is paused. Limiting each chunk or each worker does not limit their
aggregate. Credit requests, one overflow notice per worker, or one pending
4KiB fragment per worker also grow with worker count.

A correct pure-Dart credit design must first provide transparent receiver-only
continuations for synchronous output and bounded admission for grant requests.
It must suspend before allocating/sending output when no run-wide credit is
held, resume the exact call once, and preserve synchronous return values,
exceptions, reentrant callbacks and argument side effects. Simply returning a
Future or AsyncSuspensionRequest from print fails the current synchronous call
contract. Existing async statement machinery is evidence to study, not proof
that arbitrary synchronous calls can suspend safely.

A design could then use one globally admitted emission, bounded scalar-sized
staging, and coordinator polling of registered cooperative workers instead of
an unbounded ready-request port. Workers executing long synchronous code must
reach internal checkpoints so polling cannot block all other output. This is
an evaluator/scheduler project, not the smallest sink-only extension. Arbitrary
worker support remains; no fabricated fixed worker limit solves admission.

Preassigned permanent per-worker quotas can discard an earlier causal output
while retaining a later worker's output. They do not establish the true prefix.
Isolate.pause is a control message, not a synchronous acknowledgement barrier.
Busy-waiting a Dart Future prevents its receive-port acknowledgement running.

## Diagnostics, drainage and shutdown

Guest errors must reach the receiver diagnostic gate before crossing an
application-owned error port. Guard root and descendant entry/async zones in
receiver mode; bound runtime-owned error/stack formatting before any send.
Preserve explicitly handled guest error ports as program semantics. Their
messages are guest inter-isolate data, not a receiver text stream.

The current native onError forwarding is an outstanding bypass. Prove that
all user-controlled uncaught diagnostic strings are caught before the VM sends
them to the app; do not claim this from a clamp after receipt. Bootstrap/native
failure handling also needs an explicit bounded envelope or a documented
non-user-controlled bound. Status/control messages contain fixed fields, never
a second unlimited error string. Root spawn/cleanup errors share the same text
budget even after user output exhausts it; failure status remains independent.

Normal completion still waits for native idle, pending creation and every
ordered worker-exit observation. mainDone alone never closes capture. On stop,
keep the gate/storage alive until the supervisor observes all owned exits and
gate ownership is settled. Finalize decoder state and take the committed
snapshot before releasing capture resources. Do not close a port while a
producer can still send. Existing stop idempotency and full-tree ownership stay.
Core completion and stopAndRelease remain distinct. A bounded text snapshot
does not establish resourcesReleased or confirmedStop.

## Rejected portable shortcuts and primary sources

Read-only SDK source inspected at Dart commit
95f52d3c770f600a6a3667a6ac60c74f577ce852:

This is API-contract evidence, not execution proof for packaged Dart 3.13.5.

- sdk/lib/isolate/isolate.dart, SendPort.send: send does not wait for delivery;
  immutable strings may be shared, while other object graphs may be copied.
  Queued references alone can retain unbounded text; copying is not required.
- Same source, Isolate.pause: pause is requested through a command port. It
  does not synchronously return an output grant to the current Dart call.
- sdk/lib/io/file.dart, RandomAccessFile.lockSync: Linux/macOS locks are
  process-level; several isolates in one process can obtain the same exclusive
  file lock. This cannot implement the proposed cross-isolate gate.

Primary source locations:
https://github.com/dart-lang/sdk/blob/95f52d3c770f600a6a3667a6ac60c74f577ce852/sdk/lib/isolate/isolate.dart
https://github.com/dart-lang/sdk/blob/95f52d3c770f600a6a3667a6ac60c74f577ce852/sdk/lib/io/file.dart

No atomic filesystem-rename mutex is adopted. It would add private storage,
contention, owner-death recovery and target filesystem guarantees. No such
implementation or hosted/device proof exists in the current portable runtime.

## Review decision and hosted proof

Keep output implementation blocked on a reviewed shared-gate or continuation
design. Do not weaken the aggregate bound, activate the receiver or alter the
default UI as a workaround. A shared synchronous gate minimizes guest-visible
semantic change; it is not yet a proven portable mechanism in this repository.

The subsequent hosted matrix must cover combined stdout/stderr/diagnostic
Unicode prefixes at 4095/4096/4097 bytes, a four-byte scalar crossing the last
three bytes, CRLF/final partial text, byte-decoder tails, exact-limit false vs
discard true, endless writes, concurrent children/grandchildren, causal output,
late child output, uncaught errors and output after close. Instrument aggregate
queued output bytes/messages before send, including a deliberately stalled
collector. Test owner death during gate use, cancellation during pending spawn,
normal idle drainage and unchanged default editor/verifier line behavior.

Only this research file was written. Local work used source/Git-object reads
and hashes; no builds, tests, analyzers, imports, installation, artifact downloads,
Git mutations or watchdog interactions occurred.
