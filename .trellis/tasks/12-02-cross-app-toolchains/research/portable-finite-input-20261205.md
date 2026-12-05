# Portable finite input and argv

This scoped prerequisite adds optional argv and finite stdin to the existing
portable execution API. It does not activate the OHOS receiver. The supplied
input ceiling is 4096 valid UTF-8 bytes without NUL. Null keeps the existing
stdin denial; an empty list gives EOF. Argv is copied before the first await,
with 64 entries, 4096 bytes per entry and 16384 combined bytes. Argument-taking
main receives its own mutable list. Existing no-argument main stays unchanged.

The offline policy owns one finite cursor across getters and zone reentry.
Synchronous bytes, lines and a lazy single-subscription stream share it. Line
reads preserve explicit encoding, CRLF and retainNewlines. The existing
interpreted isolate request path creates descendant policies with empty input
instead of transferring the parent's reader or replaying its bytes. Omitted
input remains denied in descendants. Existing permissions are unchanged.

The two existing host suites add 18 behavioral tests, including exact bounds,
Unicode, mutation after start, byte/line/stream consumption, pause/cancel,
single subscription and child/grandchild EOF. Independent source review passed
all five frozen source/test files. No local build, test, import, analyzer,
formatter or dependency command ran. Hosted validation must use the committed
source. Raw bounded receiver output, a synchronous stop handle and truthful
cleanup receipts remain separate unfinished units.

## Prior Core integration checkpoint

At source `c87bf1e4e01af6b517874685cde0571ec0225509`, application run
`47513517604`, pull_request attempt 1, passed six jobs: host boundaries
`145653886604`, actual Core producer `145653886826`, Android arm64
`145653886829`, Linux `145653886870`, Android x64 `145653886925` and Windows
`145653886960`. Universal extension job `145654649722` failed in the Gradle
build after inventory preparation. Its actual exception chain identifies
HTTP 429 responses from Maven Central during dependency resolution, including
ASM, protobuf and JDOM POMs. The log ends `BUILD FAILED in 2m 34s`. This is
dependency-service rate limiting; final APK inspection and runtime were not
reached. The next source push will regenerate the same-attempt Core outputs
and rerun the complete workflow. No dependency, repository or verifier changes
are justified by that failure.

## Finite-input hosted diagnostic

Exact source `7001c6ec6393e54cbf156311338b4fcc08ca5134`, application run
`47517201530`, attempt 1, failed Linux job `145665307117` in the host suite.
The log at 12:20:47 UTC reports the descendant/grandchild EOF case at
`test/portable_dart_runtime_test.dart:308`: four output lines were expected,
but the actual list was empty. The first output assertion hid the collected
runtime stderr and exit status. The suite ended with 239 passed, one failed
and three skipped. This is a concrete failed behavioral test, not an accepted
finite-input implementation.

The diagnostic-only follow-up checks the existing stderr and exit assertions
before the unchanged output assertion. It preserves the program, expected
output and production code. The next hosted run must expose the runtime cause
before a production correction is selected.

At source `7e09a7310dbac9db79ae044635554b96736c3321`, application
`47522521803` attempt 1, Linux job `145681819083`, the follow-up log exposed
the cause at `2026-12-05T13:03:39.3609773Z`:
`_RunStdin` was an unsendable object in the descendant `_Request` message
(`_stdin -> OfflineHostPolicy -> hostPolicy -> _SpawnRequest`). The failure
occurred before the child ran, so the output list was empty. The correction
keeps only absolute roots, the output port and null-or-const-empty stdin mode
in the sendable request record, then reconstructs `OfflineHostPolicy` inside
the actual worker. It adds a child/grandchild regression for omitted input
denial and keeps the supplied-input EOF case unchanged.

At the prior source `7001c6e`, Core producer `145665306850` and host boundaries
`145665307047` passed. Universal extension job `145669523355` again failed
dependency resolution with Maven Central HTTP 429. Package/runtime acceptance
is still absent for this source. A new source push reruns the entire workflow,
including its same-run/attempt capability producer.

At diagnostic source `7e09a73`, Core producer `145681819088`, host boundaries
`145681819123` and universal extension `145685563678` completed successfully.
Android x64 job `145681818879` failed resolving Kotlin 2.0.21 with a Maven
Central HTTP 429. Linux failed the unsendable-input test above. The application
workflow is not green. The extension success remains component evidence;
it does not satisfy actual Next UID, signer, page-size or promotion gates.

## Sendable-policy correction verified

Implementation commit `d17cdba6fedc4ddfce764c18a926d39e47d4a7e2` replaces
the live policy in descendant messages with a sendable configuration. At exact
source `f1d90512a82b6d31c99a1af64ab459d14a882893`, application `47527926467`
attempt 1, Linux job `145698614421` passed. The analyzer reported no issues.
Both descendant/grandchild EOF and omitted-input denial tests passed at
14:03:09 UTC. The complete suite reported 241 passed and three skipped at
14:03:39 UTC. This verifies the finite-input correction on the hosted Linux
runtime; it does not validate the later lifecycle controller.

The same attempt passed all four application platform jobs, host boundaries
and the Core capability producer. Universal extension job `145698788046`
failed Maven Central dependency resolution with HTTP 429, including JDOM,
protobuf and jsr305 POMs, at 14:04:22 UTC. Root requested a whole-workflow
rerun, now attempt 2, so the capability producer and package consumer share
the new attempt. No previous-attempt artifact fallback was added.
