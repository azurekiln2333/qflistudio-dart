# Hosted Android Dart SDK execution harness

## Recommendation and evidence boundary

Add one x86_64 emulator smoke step to the existing `toolchain-package` job, after final APK verification. A Python process on the Ubuntu runner extracts the **verified APK's exact x86_64 native bytes**, materializes its inventoried SDK data/layout, pushes them to a disposable emulator, and invokes the real action and command PIEs with `adb shell -T`. Python does not run on Android. No additional Flutter application, instrumentation APK, Android Python distribution, signing key, or Core checkout is needed for this intermediate gate.

**Ubuntu cannot execute this Android VM directly.** Matching the x86_64 instruction set is insufficient: the packaged executable uses Android's loader/Bionic environment. Do not point `QFLI_TOOLCHAIN_HOST_BUILD` at Android outputs or substitute the host Flutter Dart executable. Keep all acquisition, building, emulator boot, execution, tests and generated outputs on GitHub-hosted runners.

| Gate | Executes | What success proves | What it does not prove |
| --- | --- | --- | --- |
| Existing `toolchain-host` | Host PIEs and a fake VM | Parser, argument mapping and boundary behavior | Actual Android Dart execution |
| Proposed SDK shell smoke | Final-package Android PIEs plus pinned Android VM in an emulator, UID 2000 | Actual SDK source execution, descriptor-bound Kernel compilation and source-independent Kernel execution through both adapters | Package installation/nativeLibraryDir execution, Next UID/SELinux context, signer trust, supervisor cleanup or availability |
| Next-owned acceptance | Installed extension PIEs launched by the actual Next application | Only the exact device/UID/signer/API/page-size matrix that passes | ARM64 runtime, other devices or production signing without their own evidence |

An API-29 shell smoke is useful minimum-runtime coverage, **not** the Next API29+/actual-16-KiB gate. Keep `nestedPath=false`. Do not infer a Next application ID from the extension ID, the Dart language app, a repository name or an old example.

Research and authorized source implementation on December 3, 2026. Root approved the helper after reading this plan. No local execution, import, build, analyzer, test, emulator, SDK install, artifact download or Git mutation was performed. Hosted execution of this helper remains pending; there is no runtime run ID to report.

## 1. Reviewed authority and implementation

The task is already `in_progress`. Current complete contract authority is Next amendment 3, `2ceb001003b4185b01544242116bb7fb0d07e1e4`, preserved in `research/amendment3/design.md`; its receipt is in `research/freeze-receipt.md`. Amendment 2's private snapshot/parser requirements and amendment 1's release records remain in force. This research does not change them.

Local HEAD during review: `dd12377e546d01e48a6074b9d43605387945c26c`. Other owners were editing concurrently; these source locations describe the inspected files, not an assertion that every working-tree byte is committed at HEAD.

| Source | Relevant behavior |
| --- | --- |
| `native/toolchain/CMakeLists.txt:29-65` | Both outputs are executable PIE targets under `bin/`; Android install destination is `jniLibs/<abi>`. Require static C++ STL and 16-KiB link alignment. |
| `native/toolchain/src/toolchain.cpp:160-175` | Shared raw-VM run and Kernel argument builders. Never forward `run` or `compile kernel` to raw dartvm. |
| `native/toolchain/src/vm.cpp:9-48` | VM is a sibling named `libqfli_dartvm.so`, found from the actual executable directory; child SDK/linker variables are replaced. Compile clears close-on-exec on its reserved output FD. |
| `native/toolchain/src/action.cpp:27-106` | Real request-file invocation, acceptance/correlation, finite stdin, exclusive output reservation, descriptor-bound compile, Kernel magic/hash and terminal/exit agreement. |
| `native/toolchain/src/command.cpp:25-71` | Only `run ENTRY [APP_ARG...]` and `compile kernel ENTRY -o OUTPUT`; SDK variables must match; CLI compilation also uses `/proc/self/fd/N`. |
| `native/toolchain/src/filesystem.cpp:45-155` | No-follow traversal, search-only intermediate ancestors, mode/owner/link-count checks, EOF-bounded input, optional existing package config. |
| `native/toolchain/src/process.cpp:24-133` | Captures VM streams and enforces the action deadline. It is not the Next process-tree supervisor. |
| `lib/native_dart_toolchain.dart:64-98` | Existing app's raw Android VM translation agrees with the adapter design. |
| `android/app/src/main/kotlin/com/example/qflistudio/c/DartSdkRuntime.kt:12-88` | Existing app detects ABI from VM ELF, extracts SDK data, and creates native-layout symlinks. Use as layout evidence, not as a new harness dependency. |
| `native/dart-sdk/android/prepare_sdk.sh:18-31` | Downloads/checks locked package bytes, extracts Termux SDK, repairs platform alias, exports dereferenced data. |
| `native/dart-sdk/android/stage.ps1:8-74` | Every ELF becomes a renamed native member; data ZIP excludes those ELF files. The legacy layout JSON maps original SDK path to native basename. |
| `tool/ci/package_android_toolchain.py:1062-1223` | Universal preparation verifies SDK bytes, strips adapter copies, builds final native inventory and full manifest/layout records. |
| `.github/workflows/application-build.yml:243-363` | Already has host boundaries plus both-ABI staging/build, package preparation, universal APK build and final-byte verification. No actual SDK execution yet in the inspected job. |
| `test/toolchain/test_host_driver.py:135-226,459-503,570-612` | Existing tests use host binaries/fake VM. Their successful cases are not actual SDK proof. Do not replace or edit p5's tests for this research. |

The manifest specs in `implement.jsonl`/`check.jsonl`, task PRD/design/implementation plan, frozen receipt, amendment 3 §§4,6,13, and preserved SDK provenance were reviewed. The preserved-binary source-build/acquisition evidence gap is unchanged by this smoke test.

Locked x86_64 input: Dart `3.13.5`, `137226804` bytes, SHA-256 `5efd7777afcc7697d093f0d4c9cc4a87c8722cebf6c30e6a44a2be5c64be1872`. Keep `packages.lock.json` unchanged.

Selected source SHA-256 readbacks:

```text
a5e18d73b1eff2cff297396f8bd8dc03563e3832edcb3f028c5f2400263da53a  native/dart-sdk/android/packages.lock.json
57e0f330b901d3532b959c2db681363525a970b7cc3acafe4ec648cf41cfda0a  native/dart-sdk/android/stage.ps1
b559e52bf14d9cdd39c22972dbf3e05ae7b75a292508382fc2198e51d1c9d3fa  native/toolchain/src/action.cpp
2a105e00a133b0f8b3b1be069e89154a6470fa754cfa759fe9d525daf1df4185  native/toolchain/src/command.cpp
24b3e41448aa224bfbf798cfda5949e3f787d8d6a6c5e6be3e50812c5a45d863  native/toolchain/src/vm.cpp
e37e93d406d4ad0677b2e71c34662f4a9d42a697179162c0312afa1245a59a26  native/toolchain/src/toolchain.cpp
```

## 2. Smallest hosted integration

Root owns workflow integration. After accepting this research, root authorized this worker to implement only `tool/ci/android_toolchain_runtime.py`. The source now exists; it has not been imported or executed locally and is not a passing runtime result. Its CLI matches the Actions command below.

Reuse the current `toolchain-package` job's NDK `29.0.14206865`, API-29 adapter build, build tools `36.0.0`, prepared directory and verified APK. No second Dart SDK acquisition or native rebuild is needed; the emulator action still acquires Android emulator/system-image packages on the runner. Insert the emulator steps after `Inspect final APK bytes and alignment`. Raise the job timeout if needed for image acquisition/boot; do not make the runtime step `continue-on-error`.

```yaml
# Proposed additions inside the existing GitHub-hosted Ubuntu job only.
- name: Enable hosted KVM access
  shell: bash
  run: |
    echo 'KERNEL=="kvm", GROUP="kvm", MODE="0666", OPTIONS+="static_node=kvm"' | sudo tee /etc/udev/rules.d/99-kvm4all.rules
    sudo udevadm control --reload-rules
    sudo udevadm trigger --name-match=kvm
    test -r /dev/kvm && test -w /dev/kvm
- name: Exercise the real Android Dart SDK through both adapters
  uses: ReactiveCircus/android-emulator-runner@a421e43855164a8197daf9d8d40fe71c6996bb0d
  env:
    QFLI_SOURCE_SHA: ${{ github.event.pull_request.head.sha || github.sha }}
  with:
    api-level: 29
    target: google_apis
    arch: x86_64
    ram-size: 4096M
    disable-linux-hw-accel: false
    disable-animations: true
    emulator-boot-timeout: 600
    emulator-options: -no-window -no-snapshot -gpu swiftshader_indirect -noaudio -no-boot-anim -camera-back none
    working-directory: ${{ github.workspace }}
    script: python3 tool/ci/android_toolchain_runtime.py --apk android/toolchain/build/outputs/qfli-toolchain/toolchain-release-unsigned.apk --prepared "$RUNNER_TEMP/toolchain-prepared" --output "$RUNNER_TEMP/android-dart-runtime"
```

The action commit was resolved through the GitHub API and its `action.yml`, README, `src/main.ts` and emulator lifecycle source were read. It accepts these inputs, runs `script` **on the host while the emulator is alive**, provides `ANDROID_SERIAL`, then tears the emulator down. Pin the full commit, not mutable `@v2`. Record the installed emulator, platform-tools and system-image package revisions from the actual run. Pinning the action does not pin all Google SDK repository downloads.

Upload the bounded test report and failure diagnostics with an `always()` step, using a distinct run/attempt-qualified inspection artifact. Do not put this private diagnostic report into the closed candidate/provenance/receipt records. Failure must block any future candidate dependency. Same-job reuse avoids transporting hundreds of MB of SDK data between jobs and avoids accidentally selecting an unrelated successful run.

If root needs a separately named job, publish the exact inspected inputs in the same workflow run/attempt and consume their authenticated IDs/hashes. Do not download an old native SDK artifact by a broad name or `latest` run selector.

## 3. Runner-to-emulator path layout

Use a fresh 16-byte CSPRNG token. All paths below are **emulator paths**, never Ubuntu paths:

```text
B=/data/local/tmp/qfli-dart-<runId>-<attempt>-<32hex>
B/                                      0700, shell-owned
  native/                               exact selected-ABI ELF members, files 0555
    libqfli_toolchain.so                 real action PIE
    libqfli_dart_command.so              real command PIE
    libqfli_dartvm.so                    pinned Android VM
    libqfli_dart_*.so                    every other inventoried SDK native member
  layout/
    dart-sdk/                           data files plus host-created native links
      version
      lib/core/core.dart
      lib/_internal/vm_platform.dill
      lib/_internal/vm_platform_strong.dill
      bin/dartvm -> B/native/libqfli_dartvm.so
      ...                               all manifest data and native-layout links
  bin/                                  empty for this direct-executable smoke
  project-src/                          frozen input, main.dart + lib/helper.dart
  project-kernel/                       only program.dill for source-free runs
  sessions/<fresh-sessionId>/            0700, shell-owned
    request.json                        0600, regular, one hard link
    out/                                0700; empty/new for each compile
    home/                               0700
    tmp/                                0700
```

Use canonical `/data/local/tmp/...`, not `/sdcard` aliases or host `$RUNNER_TEMP` in JSON. The ordinary CLI's cwd must be the corresponding emulator project root. Its executable and the VM must be **real sibling files**, not symlinks to executables in different directories: the adapter locates siblings through `/proc/self/exe`.

Concrete transfer shape, executed by host Python/subprocess or an Actions shell only after host-side inventory validation:

```sh
# Here B is the validated remote base and H is runner-temp materialization.
adb -s "$ANDROID_SERIAL" shell -T "umask 077; mkdir '$B' && mkdir '$B/native' '$B/layout' '$B/bin' '$B/sessions'"
adb -s "$ANDROID_SERIAL" push "$H/native/." "$B/native/"
adb -s "$ANDROID_SERIAL" push "$H/layout/." "$B/layout/"
# Python emits one quoted link/chmod command per validated inventory record.
adb -s "$ANDROID_SERIAL" shell -T "ln -s '$B/native/libqfli_dartvm.so' '$B/layout/dart-sdk/bin/dartvm'"
adb -s "$ANDROID_SERIAL" shell -T "chmod 0555 '$B/native/libqfli_toolchain.so' '$B/native/libqfli_dart_command.so' '$B/native/libqfli_dartvm.so'"
# Repeat file-mode setting for every inventoried native member, not a guessed glob.
```

The complete helper also creates any absent link-parent directories, records link targets, pushes project/request regular files, and sets their modes before launch. It must never overwrite/reuse an existing base path.

Host Python preparation sequence:

1. Open the already verified APK and compare its manifest bytes with `--prepared/assets/qfli-toolchain/manifest.json` and `toolchain-prepared.json.manifestSha256`. Check the exact APK SHA-256 as a report input. Load the canonical manifest using the existing package boundary logic; do not invent another canonicalization algorithm.
2. For each `nativeFiles` record with `abi=x86_64`, extract exactly `lib/x86_64/<file>` into a fresh runner-temp `native/`. Check regular member type, size and SHA-256. Include **all** native records, not just the VM and two adapters. These are the post-strip bytes inspected in the final APK. Never add a host fake VM.
3. Select `assets.files`, `assets.links` and archives for `common` plus `x86_64` after validating the complete two-ABI inventory. Archive names come from `assetPath`; files go to their declared destination `path`, usually `dart-sdk/...`. Verify archive and file size/hash, canonical paths, collision rules and effective limits. Reject links/nonregular ZIP entries and ELF magic in data. Use manifest records rather than unrestricted `extractall`.
4. Push regular native and data files with `adb -s SERIAL push`. Create the root/destination directories first. On the emulator, create each declared link as `layout/<path> -> B/native/<nativeFile>`. For example: `layout/dart-sdk/bin/dartvm -> B/native/libqfli_dartvm.so`. Never push host-created symlinks whose target is an Ubuntu path. Never execute the launcher `bin/dart` to hide missing raw-VM support.
5. Use remote `umask 077`; set mode 0700 on session/output/home/tmp directories and 0600 on each pushed request. Do not rely on `adb push`'s default mode. Make SDK/input regular files read-only and seal them against this harness's cooperating writes until the invocation and stream cleanup finish. Preserve enough writable parent scope for explicit between-test transitions only.
6. Transfer a checksum list made from validated manifest records and verify remote payload bytes using Android `sha256sum`; fail rather than skipping unavailable byte verification. Hash returned Kernel bytes on the host as well. Do not infer remote file identity from a successful `adb push` status alone.

For the earlier **stage-only** diagnostic variant, data comes from `native/build/android/assets/dart-sdk-x86_64.zip`, native files from `native/build/android/jniLibs/x86_64/`, and links from legacy `dart-sdk-x86_64.json.libraries[{path,library}]`. Its JSON is not the extension manifest; its `id` is not `manifestSha256`. Prefer the verified-APK variant for the actual job because it also binds the stripped adapter bytes.

`vm_platform_strong.dill` is already repaired by `prepare_sdk.sh` before its dereferenced TAR is staged. Materialize the recorded bytes; do not reintroduce the absolute Termux link. Do not manufacture a missing frontend/platform snapshot, copy one from host Flutter, or silently upgrade Dart.

## 4. Host Python and adb transport

Start the adb server before capturing protocol output. Select the explicit serial from the action's `ANDROID_SERIAL` and use `-s` on **every** command. Collect `adb version`, `adb shell -T id`, `getprop ro.build.version.sdk`, `getprop ro.product.cpu.abi`, `getprop ro.build.fingerprint`, `getconf PAGE_SIZE`, and SELinux `getenforce`. Require UID 2000, API at least 29 and x86_64 for this shell test. Do not call `adb root`, `su`, `setenforce 0` or a writable-code execution workaround.

First prove the transport, before invoking the SDK:

```python
# Host-side sketch; execute only in GitHub Actions.
# adb is [absolute_adb_path, "-s", os.environ["ANDROID_SERIAL"]].
p = subprocess.run(
    [*adb, "shell", "-T", "printf adb-out; printf adb-err >&2; exit 37"],
    input=b"", capture_output=True, timeout=15, check=False,
)
assert (p.returncode, p.stdout, p.stderr) == (37, b"adb-out", b"adb-err")
```

This small fixed-output probe is the only place the sketch uses unconstrained `capture_output`. Actual VM/driver invocations should use `Popen` with a bounded streaming collector: feed at most the effective finite stdin budget, close stdin, concurrently drain both streams in binary chunks, and maintain an overall monotonic deadline. A feeder thread plus `selectors` for stdout/stderr is sufficient on Ubuntu. Do not read one stream to EOF before draining the other. Keep request/input/argv bounds from the frozen contract.

Use `shell -T`, **not** `shell -t`, `-tt`, `-x`, or `exec-out` for the behavioral assertions. `-T` disables a PTY; `-x` disables the very exit-code/stderr separation required here. Do not use `-n` for program invocations that need supplied stdin. Keep bytes throughout adb transport: no `text=True`, newline conversion, `.strip()`, or line-buffered program reads. Only JSONL frame decoding is strict UTF-8. A zero-byte `input` still means close with EOF, not leave an interactive pipe open.

Build **one** safely quoted remote shell command, for example with `shlex.quote` for every trusted path/argv/env value. Host `subprocess` uses an argv list and `shell=False`; adb's remote shell remains an explicit boundary. Quote it correctly even for fixed fixture arguments containing spaces, non-ASCII text and leading `--`.

A remote launch should have this shape, with every placeholder resolved to the remote layout/session:

```sh
cd "$PROJECT" && exec /system/bin/env -i \
  HOME="$SESSION/home" TMPDIR="$SESSION/tmp" PATH="$B/bin" \
  LANG=C.UTF-8 LC_ALL=C.UTF-8 \
  ANDROID_ROOT=/system ANDROID_DATA=/data \
  DART_SDK="$B/layout/dart-sdk" QFLI_DART_SDK="$B/layout/dart-sdk" \
  LD_LIBRARY_PATH="$B/native" \
  "$B/native/libqfli_toolchain.so" --qfli-request "$SESSION/request.json"
```

In generated commands, expand these values on the host and quote the resulting strings; they are not inherited Ubuntu variables on the emulator. Collect required Android bootstrap values from the emulator's environment and preserve only the allowlisted keys in `vm.cpp` (`ANDROID_ART_ROOT`, `ANDROID_I18N_ROOT`, `ANDROID_TZDATA_ROOT` when present, in addition to `ANDROID_ROOT`/`ANDROID_DATA`). Do not copy the whole host/device environment or supply `LD_PRELOAD`, alternate SDK paths or another linker search root.

Use the same environment for direct CLI invocations. The action derives its SDK from request `assetsRoot/dart-sdk`; the CLI requires **both** SDK variables to equal that directory. `PATH` can name the empty per-harness bin because these fixtures launch no nested programs. This does not test PATH aliasing or `execvp`.

Enforce action JSONL's 64-KiB line, 1-MiB serialized stream and 8192-event ceilings; retain at most 128 KiB decoded output across streams/diagnostics, with smaller effective package limits honored. Keep raw driver stderr separately bounded. CLI streams are ordinary bytes, not JSON. Continue draining after a retention cap; fail a transport-budget breach without allocating unbounded memory or disk.

A host timeout or killed adb client does **not** prove that the Android child tree died. Mark the whole smoke failed, preserve bounded diagnostics and return nonzero so the action tears down its disposable emulator. Do not continue testing in that uncertain emulator or issue a successful cleanup/Next supervisor receipt. The smallest suite uses no user-spawned descendants. Full cancellation/descendant cleanup remains Next-owned.

## 5. Exact adapter and raw-VM commands

These are **Android commands**, sent through the transport above. New output paths must not already exist.

```sh
# Preflight only: real VM identity, not a supported command-adapter subcommand.
"$B/native/libqfli_dartvm.so" --version

# Ordinary CLI adapter: cwd=$PROJECT and matching SDK variables.
"$B/native/libqfli_dart_command.so" run main.dart 'two words' '--looks-like-option' '中文'
"$B/native/libqfli_dart_command.so" compile kernel main.dart -o "$SESSION/out/cli.dill"
"$B/native/libqfli_dart_command.so" run program.dill 'two words' '--looks-like-option' '中文'

# Action adapter: request path and project/SDK paths are all remote.
"$B/native/libqfli_toolchain.so" --qfli-request "$SESSION/request.json"
```

Expected VM translations from the inspected source:

```text
RUN:
B/native/libqfli_dartvm.so --disable-dart-dev [--packages=PROJECT/.dart_tool/package_config.json] PROJECT/ENTRY APP_ARG...

COMPILE (both adapters):
B/native/libqfli_dartvm.so --disable-dart-dev [--packages=PROJECT/.dart_tool/package_config.json] --snapshot-kind=kernel --snapshot=/proc/self/fd/N PROJECT/ENTRY
```

`N` is the adapter's **reserved inherited output descriptor**, not a constant for the harness to guess. The CLI reserves the requested output; the action reserves `out/program.dill`, then checks the same inode and hashes its held descriptor. Real SDK support for reopening `/proc/self/fd/N` is an explicit reason this test is required. If a regular-path raw-VM diagnostic compile works but the adapter compile fails, preserve both diagnostics and assign the descriptor-compatibility failure to p2/root. Do not fall back to a pathname output, host compiler or fake Kernel.

The raw version response must identify Dart `3.13.5` and Android x64. Also check `Platform.operatingSystem == 'android'` from a real program; neither a basename nor a successful ELF inventory is runtime identity proof.

### Request construction

Create a new request/session/output directory per action. Derive `longVersionCode` and manifest hash from the inspected package/prepared record, not `"1"` or a placeholder hash. Generate a fresh 32-lowercase-hex session ID. A run request is exactly:

```python
request = {
    "protocol": "qfli-toolchain/1",
    "sessionId": secrets.token_hex(16),
    "action": "run",
    "language": "dart",
    "projectRoot": remote_project,
    "entry": "main.dart",
    "outputDir": remote_session + "/out",
    "assetsRoot": remote_base + "/layout",
    "timeoutMs": 120000,
    "stdinPresent": True,
    "argv": ["two words", "--looks-like-option", "中文"],
    "lease": {
        "packageName": "com.azurekiln.qfli.dart.toolchain",
        "longVersionCode": prepared["longVersionCode"],
        "abi": "x86_64",
        "manifestSha256": prepared["manifestSha256"],
    },
    "options": {},
}
```

For compile set `action="compile"`, `stdinPresent=False`, `argv=[]`; supply zero stdin bytes then EOF. For a Kernel rerun set `projectRoot` to the new Kernel-only project and `entry="program.dill"`, with its own session/output directory. All request JSON must stay within 64 KiB. A matching `accepted` lease proves driver correlation only: the shell harness is not PackageManager/Next trust verification.

## 6. Required real-runtime cases and assertions

### A. Source, imports, async IO, finite binary stdin and argv

Create `main.dart` plus `lib/helper.dart`. A concrete fixture is:

```dart
// main.dart
import 'dart:convert';
import 'dart:io';
import 'lib/helper.dart';

Future<void> main(List<String> args) async {
  final input = <int>[];
  await for (final chunk in stdin) {
    input.addAll(chunk);
  }
  final file = File('${Platform.environment['TMPDIR']!}/runtime-io.txt');
  await file.writeAsString('file 中文🙂');
  stdout.writeln(jsonEncode({
    'os': Platform.operatingSystem,
    'version': Platform.version,
    'helper': helper(),
    'args': args,
    'stdinBase64': base64Encode(input),
    'file': await file.readAsString(),
  }));
  stderr.writeln('dart-sdk-stderr 中文');
}
```

```dart
// lib/helper.dart
String helper() => 'helper 中文';
```

A useful fixed host input is `b"A\x00B\r\n" + "中文🙂".encode("utf-8") + b"\xff"`. This fixture consumes raw bytes, so the intentionally invalid UTF-8 input is not decoded by Dart stdin.

Run through **both** the action and ordinary CLI. Verify actual platform/version, exact argv and raw-byte base64, UTF-8 helper/file content, trailing newlines and stderr separation. For the action, concatenate each stream's `text` in its own event order; do not require a global stdout/stderr ordering. Assert the raw process stdout contains JSONL only and raw stderr contains no leaked program marker. No Python/fake-VM marker counts as this case.

Also exercise absent stdin (`stdinPresent=false`, zero bytes and EOF) and explicitly empty supplied stdin (`true`, zero bytes and EOF). Both terminate and produce an empty stdin payload. The flag remains explicit. The drivers implement Dart `request-only`; do not accidentally import the app's `input.txt` fallback. A separate self-package fixture can include an owned standard `.dart_tool/package_config.json`; no `pub get`, package download or network dependency is needed.

### B. Compile, validate actual Kernel, then run without source

1. Compile the real source through the action into its fresh `out/program.dill`. Repeat through the CLI into a different fresh `out/cli.dill`. Neither compile may execute the program's IO/print markers.
2. Action success requires remote exit 0, one final `done(exitCode=0)`, and exactly one typed artifact with `id=kernel`, `path=program.dill`, `type=dart-kernel`, `abi=none`, `runMode=vm`. Check its positive bounded size, SHA-256 and leading bytes `90 ab cd ef` against bytes pulled from that output path. CLI success also requires a real nonempty Kernel with the same magic; it does not emit a protocol descriptor. Do not require byte-identical Kernel outputs across independently compiled paths.
3. Only after each compile fully completes, move the entire original source project to a quarantine path in the disposable emulator and make that quarantined tree inaccessible for the following tests. Assert the original source/import/package-config paths no longer exist. This preserves files without recreating source under their old URIs; never alter input during a live run.
4. Populate fresh Kernel-only projects with the compiled artifacts. Inventory them: `.dill` only, no `.dart` or `.dart_tool` tree. Run each compiled output through both adapters, with the same argv/stdin and fresh writable home/tmp directories. Require the same program results as the source run. Keep the SDK data because runtime/platform libraries are not user source.

A fake four-byte magic file is not a Kernel execution pass. Successful host compilation followed by an Android run is also not this Android compile proof. If the real SDK still needs the removed source, this gate fails.

### C. Failures, program exit and stale-output prevention

- A program calling `exit(37)` yields ordinary CLI status 37; action yields terminal `done(exitCode=37)` and process status 37. Do not require every nonzero program exit to be an `error` event.
- A thrown runtime exception yields real diagnostics and nonzero status; do not hard-code an unverified Dart exception status.
- Invalid Dart source fails both compile routes. The action emits `error(code="compile_failed")`, no artifact, and a nonzero exit matching its terminal. A reserved empty/partial file may remain; **absence of an artifact is not a promise that no filesystem entry exists**. Never run it or reuse the output directory.
- Precreate distinct stale bytes at the requested compile destination. Both routes reject rather than overwrite/run them; assert those bytes remain unchanged. Every normal successful compile uses a fresh destination.
- Unsupported CLI forms fail with status 2. Raw dartvm must never receive `run` or `compile kernel`; the successful real commands above are the regression proof.
- Action `stdinPresent=false` with nonempty bytes is correlated `bad_request`/2 and performs no VM work. Compilation cannot take supplied input or program argv.
- A bounded hanging-program case may assert action `timeout`/124 and matching process status, preferably using precompiled loop Kernel to separate startup cost. This is driver deadline evidence, not Next full-tree cancellation proof.

For every admitted action validate protocol/session, first `accepted` with exact lease, consecutive sequence numbers starting at 1, allowed closed event shapes, exactly one terminal, no trailing frames and terminal/adb-exit agreement. Preaccept invalid-request tests retain the separate empty-stdout/fixed-stderr/exit-2 grammar. Existing p5 host tests own the broader malformed JSON, limits and path matrix; this research does not modify them.

## 7. Evidence, remaining gates and ownership

Root's diagnostic report should record exact source SHA, workflow run ID/attempt and job, APK/manifest/capability/lock hashes, selected native hashes, action SHA, SDK package hash, emulator package/build fingerprint, adb/emulator versions, Android API, ABI, `id`/SELinux context and actual page size. Record per-case command shape, result, bounded streams/event validation, source-removal checks and compiled artifact size/hash. A source SHA alone cannot bind uncommitted local work; the actual hosted run must consume root's committed revision.

Label the result `android-sdk-shell-smoke` with actual UID 2000 and no availability/signature/Next-runtime claim. This is diagnostic evidence, **not** a new private release-record schema. Keep preserved SDK input provenance and its unresolved historical build-input closure explicit. Do not publish/promote a candidate on the strength of this report alone.

The later Next-owned gate must still:

- Install the exact candidate/test-signed extension and real Next test application with the same **current signer set**; compare allowed payload bytes against the original candidate using the adopted gate contract.
- Obtain Next's real application identity, UID and installed native directory from its implementation/PackageManager receipt, never a guessed package string.
- Launch the installed extension PIEs from Next's actual process/UID/SELinux context with its private request/snapshot/assets leases. Shell `run-as`, a different toy application or direct `/data/local/tmp` execution is not that proof.
- Exercise API 29+ and the actual 16-KiB x86_64 environment, record `getconf PAGE_SIZE=16384` and exact image/ABI/runtime evidence, and fail if the required environment is unavailable. ELF alignment, a simulated-page label or an image target name alone is not that pass. Any alternate simulation acceptance requires the contract owner's explicit decision; it is not authorized here. This document does not assert that the selected API-29 image has 16-KiB pages.
- Prove complete project snapshot sealing, update/cleanup races, full-tree stop acknowledgement, installed native-directory loading, and actual command/PATH behavior before changing availability or `nestedPath`.

Root owns workflow integration and publication gates. p2 retains `native/toolchain/`; p3 retains module/package generation; p5 retains tests. p5's isolated `test_package_contract.py` stage.ps1 regression method is a separate owner change and invokes a temporary copy only in the GitHub-hosted unittest suite; this worker leaves it untouched. This worker's authorized writable boundary is only this research file plus `tool/ci/android_toolchain_runtime.py`. No commits, pushes, task-state changes or other-owner edits are part of this assignment.

### Implementation handoff

Exact hosted invocation, from the repository root while the emulator action is alive:

```sh
python3 tool/ci/android_toolchain_runtime.py \
  --apk android/toolchain/build/outputs/qfli-toolchain/toolchain-release-unsigned.apk \
  --prepared "$RUNNER_TEMP/toolchain-prepared" \
  --output "$RUNNER_TEMP/android-dart-runtime"
```

`--serial` defaults to the action's `ANDROID_SERIAL`; `--adb` defaults to PATH discovery. `--output` must not exist yet. Execution fails closed unless `GITHUB_ACTIONS=true`, `RUNNER_ENVIRONMENT=github-hosted` and the host platform is Linux. The workflow must explicitly set `QFLI_SOURCE_SHA` to `${{ github.event.pull_request.head.sha || github.sha }}`; the helper requires a full lowercase 40-hex value and records it as `sourceSha`. It separately retains actual `GITHUB_SHA` as `checkoutSha`, so a PR synthetic merge revision is not mislabeled as the submitted source revision. The helper creates only runner-temp outputs and a fresh private emulator base. Root should upload only `android-runtime-report.json` as bounded diagnostic evidence; SDK materialization and pulled test Kernel files are runner scratch, not release members.

The source reuses `parse_json`, `canonical_json`, `check_apk_payload`, `unique_object`, numeric rejection helpers and package constants. It does not add a packager API. p3 completed a read-only review of the earlier helper SHA-256 `24c33fe9cc2a4a5217f60cfc8673ef879690680b6393b7eb293c8b9b878cdc94` and found no prepared/manifest/materialization API blocker. That review confirmed full two-ABI validation before selection, final APK/archive hashes, all native kinds, `layout/<file.path>`, remote native links, effective limits, lease fields, literal `/.` push handling, project byte verification and diagnostic metadata. The helper records required `QFLI_SOURCE_SHA` as `sourceSha` and actual `GITHUB_SHA` separately as `checkoutSha`. The completed follow-up directly asserts the serialized `MAX_TRANSPORT` ceiling, exercises missing-relative-import failure independently through action and CLI, separates their diagnostics with an actual LF byte, and records `requiredNextRuntimeGatePassed=false` and `protocolBoundaryMatrixComplete=false`. p5's behavior review is complete. This is source-level review only; root owns workflow integration, hosted validation and commit. No hosted runtime pass is established here.

Implemented cases: raw VM version/Android identity, action finite/absent/explicit-empty stdin, CLI finite/empty stdin, relative imports, binary input, Unicode argv and async temporary file IO; action and CLI real Kernel compilation; both Kernel outputs run through both adapters with original source paths removed and quarantine denied; real program exit/exception, compile errors, stale-output rejection, unsupported CLI grammar and undeclared stdin. Protocol output is validated separately from raw CLI bytes. Output/transport/deadline failure aborts the suite; the helper never claims Android process-tree cleanup.

The optional self-package fixture, driver timeout fixture, larger malformed-request/output-flood matrices, actual Next application execution, signer/install checks, PATH aliases, ARM64 runtime and 16-KiB acceptance remain separate. The diagnostic report records actual page size, not a 16-KiB pass flag. Root owns hosted validation and commit receipts.

## Primary external references inspected

These are source/documentation references, not downloaded SDK/artifact inputs. Action pin and source were also read through the GitHub Contents API; no package was downloaded locally.

```text
ReactiveCircus action inputs, pinned source:
https://github.com/ReactiveCircus/android-emulator-runner/blob/a421e43855164a8197daf9d8d40fe71c6996bb0d/action.yml
https://github.com/ReactiveCircus/android-emulator-runner/blob/a421e43855164a8197daf9d8d40fe71c6996bb0d/src/main.ts
https://github.com/ReactiveCircus/android-emulator-runner/blob/a421e43855164a8197daf9d8d40fe71c6996bb0d/README.md

AOSP adb manual: shell -T, -n, -x, serial selection and transfers:
https://android.googlesource.com/platform/packages/modules/adb/+/refs/heads/main/docs/user/adb.1.md

Python subprocess: binary input/EOF, return codes, concurrent communication and timeout scope:
https://docs.python.org/3/library/subprocess.html

Android page-size validation: runtime environment and page-size checks:
https://developer.android.com/guide/practices/page-sizes
```
