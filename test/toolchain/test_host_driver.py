"""Black-box host boundary tests using a synthetic VM, not a Dart SDK.

These cases prove request/file/CLI translation and transport behavior on the
host. They do not prove Android SDK execution, Android linker compatibility,
Next's UID, or the device acceptance gate.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import unittest

HOST_BUILD = Path(os.environ["QFLI_TOOLCHAIN_HOST_BUILD"]).resolve(strict=True)
BIN_DIR = HOST_BUILD / "bin"
ACTION = BIN_DIR / "libqfli_toolchain.so"
COMMAND = BIN_DIR / "libqfli_dart_command.so"
FAKE_VM = BIN_DIR / "libqfli_dartvm.so"
SESSION_ID = "0123456789abcdef0123456789abcdef"
LEASE = {
    "packageName": "com.azurekiln.qfli.dart.toolchain",
    "longVersionCode": "1",
    "abi": "x86_64",
    "manifestSha256": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
}
KERNEL_MAGIC = b"\x90\xab\xcd\xef"


FAKE_VM_SOURCE = r'''#!/usr/bin/env python3
import pathlib
import sys
import time

args = sys.argv[1:]
if "--snapshot-kind=kernel" in args:
    entry = pathlib.Path(args[-1])
    snapshot = next(arg.split("=", 1)[1] for arg in args if arg.startswith("--snapshot="))
    program = entry.read_bytes()
    if b"COMPILE_FAIL" in program:
        sys.stderr.buffer.write(b"synthetic compiler failure\n")
        raise SystemExit(7)
    pathlib.Path(snapshot).write_bytes(b"\x90\xab\xcd\xef" + program)
    sys.stdout.buffer.write(b"synthetic compiler output\n")
    raise SystemExit(0)

entry_index = next((index for index, arg in enumerate(args)
                    if not arg.startswith("--") and not arg.startswith("-")), None)
if entry_index is None:
    sys.stderr.buffer.write(b"missing entry\n")
    raise SystemExit(90)
entry = pathlib.Path(args[entry_index])
program = entry.read_bytes()
if program.startswith(b"\x90\xab\xcd\xef"):
    program = program[4:]
for raw_line in program.splitlines():
    line = raw_line.decode("utf-8", errors="replace")
    if line.startswith("OUT:"):
        sys.stdout.buffer.write(line[4:].encode("utf-8"))
    elif line.startswith("ERR:"):
        sys.stderr.buffer.write(line[4:].encode("utf-8"))
    elif line == "ECHO_STDIN":
        sys.stdout.buffer.write(sys.stdin.buffer.read())
    elif line == "STDIN_DIGEST":
        import hashlib
        import json
        data = sys.stdin.buffer.read()
        summary = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        sys.stdout.buffer.write(json.dumps(summary, separators=(",", ":")).encode("ascii"))
    elif line.startswith("RAWOUTHEX:"):
        sys.stdout.buffer.write(bytes.fromhex(line[10:]))
    elif line.startswith("FLOOD:"):
        sys.stdout.buffer.write(b"x" * int(line[6:]))
    elif line.startswith("SLEEP:"):
        time.sleep(float(line[6:]))
    elif line.startswith("EXIT:"):
        raise SystemExit(int(line[5:]))
    elif line == "ARGV":
        import json
        sys.stdout.buffer.write(json.dumps(args[entry_index + 1:], ensure_ascii=False).encode("utf-8"))

if pathlib.Path("." , "sdk-probe").exists():
    expected = pathlib.Path("sdk-probe").read_text(encoding="utf-8")
    actual = __import__("os").environ.get("DART_SDK", "")
    qfli = __import__("os").environ.get("QFLI_DART_SDK", "")
    if actual != expected or qfli != expected:
        sys.stderr.buffer.write(b"SDK environment mismatch\n")
        raise SystemExit(91)
raise SystemExit(0)
'''


def raw_request_json(value: dict[str, object], *, raw_values: dict[str, str | bytes] | None = None,
                    omitted: tuple[str, ...] = (),
                    extra_fields: tuple[tuple[str, str], ...] = ()) -> bytes:
    replacements = {} if raw_values is None else raw_values
    fields: list[bytes] = []
    for key, item in value.items():
        if key in omitted:
            continue
        encoded_key = json.dumps(key, separators=(",", ":")).encode("utf-8")
        replacement = replacements.get(key)
        if replacement is None:
            encoded_value = json.dumps(item, separators=(",", ":")).encode("utf-8")
        elif isinstance(replacement, bytes):
            encoded_value = replacement
        else:
            encoded_value = replacement.encode("utf-8")
        fields.append(encoded_key + b":" + encoded_value)
    for key, raw_value in extra_fields:
        encoded_key = json.dumps(key, separators=(",", ":")).encode("utf-8")
        fields.append(encoded_key + b":" + raw_value.encode("utf-8"))
    return b"{" + b",".join(fields) + b"}"


def decode_events(stdout: bytes) -> list[dict[str, object]]:
    lines = stdout.splitlines()
    if not lines:
        return []
    events = [json.loads(line.decode("utf-8", errors="strict")) for line in lines]
    for index, event in enumerate(events, start=1):
        if event["protocol"] != "qfli-toolchain/1":
            raise AssertionError(f"wrong protocol in event {index}")
        if event["sessionId"] != SESSION_ID:
            raise AssertionError(f"wrong sessionId in event {index}")
        if event["seq"] != index:
            raise AssertionError(f"non-contiguous sequence in event {index}")
    if events[0]["event"] != "accepted":
        raise AssertionError("accepted must be first correlated event")
    if events[-1]["event"] not in ("done", "error"):
        raise AssertionError("terminal event is missing")
    if sum(event["event"] in ("done", "error") for event in events) != 1:
        raise AssertionError("exactly one terminal event is required")
    return events


class HostDriverIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if not ACTION.is_file() or not COMMAND.is_file():
            raise RuntimeError(f"CMake host targets are missing under {BIN_DIR}")
        if FAKE_VM.exists() or FAKE_VM.is_symlink():
            raise RuntimeError(f"Refusing to replace an existing VM payload: {FAKE_VM}")
        FAKE_VM.write_text(FAKE_VM_SOURCE, encoding="utf-8", newline="\n")
        FAKE_VM.chmod(0o755)

    @classmethod
    def tearDownClass(cls) -> None:
        if FAKE_VM.is_file() and not FAKE_VM.is_symlink():
            FAKE_VM.unlink()

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="qfli-host-driver-")
        self.root = Path(self.temp.name)
        self.project = self.root / "project"
        self.assets = self.root / "assets"
        self.sdk = self.assets / "dart-sdk"
        self.session = self.root / "session"
        self.output = self.session / "output"
        for directory in (self.project, self.assets, self.session, self.sdk, self.output):
            directory.mkdir(parents=True, exist_ok=True)
            directory.chmod(0o700)
        (self.project / "sdk-probe").write_text(str(self.sdk), encoding="utf-8")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def write_program(self, name: str, content: bytes | str) -> Path:
        path = self.project / name
        data = content.encode("utf-8") if isinstance(content, str) else content
        path.write_bytes(data)
        path.chmod(0o600)
        return path

    def make_request(self, *, action: str = "run", entry: str = "main.dart",
                     stdin_present: bool = False, argv: list[str] | None = None,
                     timeout_ms: int = 5000) -> dict[str, object]:
        return {
            "protocol": "qfli-toolchain/1",
            "sessionId": SESSION_ID,
            "action": action,
            "language": "dart",
            "projectRoot": str(self.project),
            "entry": entry,
            "outputDir": str(self.output),
            "assetsRoot": str(self.assets),
            "timeoutMs": timeout_ms,
            "stdinPresent": stdin_present,
            "argv": [] if argv is None else argv,
            "lease": dict(LEASE),
        }

    def write_request(self, value: dict[str, object] | bytes) -> Path:
        path = self.session / "request.json"
        raw = value if isinstance(value, bytes) else json.dumps(value, separators=(",", ":")).encode("utf-8")
        path.write_bytes(raw)
        path.chmod(0o600)
        return path

    def invoke_action(self, request: dict[str, object] | bytes,
                      stdin: bytes = b"") -> subprocess.CompletedProcess[bytes]:
        request_path = self.write_request(request)
        return subprocess.run(
            [str(ACTION), "--qfli-request", str(request_path)],
            input=stdin,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
            timeout=10,
        )

    def invoke_command(self, *args: str, cwd: Path | None = None,
                       sdk: Path | None = None) -> subprocess.CompletedProcess[bytes]:
        environment = os.environ.copy()
        if sdk is not None:
            environment["DART_SDK"] = str(sdk)
            environment["QFLI_DART_SDK"] = str(sdk)
        return subprocess.run(
            [str(COMMAND), *args],
            cwd=cwd or self.project,
            env=environment,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=False,
            timeout=10,
        )

    def test_action_run_emits_correlated_events_and_forwards_finite_stdin(self) -> None:
        self.write_program("main.dart", "OUT:before|\nECHO_STDIN\nERR:warning\n")
        completed = self.invoke_action(self.make_request(stdin_present=True), b"input\x00bytes")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        events = decode_events(completed.stdout)
        self.assertEqual(events[0]["lease"], LEASE)
        self.assertEqual("".join(str(event["text"]) for event in events if event["event"] == "stdout"),
                         "before|input\x00bytes")
        self.assertEqual("".join(str(event["text"]) for event in events if event["event"] == "stderr"),
                         "warning")
        self.assertEqual(events[-1]["event"], "done")
        self.assertEqual(events[-1]["exitCode"], 0)

    def test_action_enforces_finite_stdin_byte_limit_with_digest_output(self) -> None:
        self.write_program("main.dart", "STDIN_DIGEST\n")
        payload = bytes(range(256)) * 4096 + b"\x00"
        for byte_count in (1048576, 1048577):
            with self.subTest(stdinBytes=byte_count):
                data = payload[:byte_count]
                self.assertEqual(len(data), byte_count)
                completed = self.invoke_action(self.make_request(stdin_present=True), data)
                events = decode_events(completed.stdout)
                self.assertEqual(events[0]["lease"], LEASE)
                self.assertEqual(completed.stderr, b"")
                if byte_count == 1048576:
                    self.assertEqual(completed.returncode, 0)
                    self.assertEqual([event["event"] for event in events
                                      if event["event"] != "stdout"], ["accepted", "done"])
                    self.assertEqual(events[-1]["exitCode"], 0)
                    self.assertFalse(events[-1]["outputTruncated"])
                    stdout = "".join(str(event["text"]) for event in events
                                     if event["event"] == "stdout")
                    expected = {"bytes": byte_count, "sha256": hashlib.sha256(data).hexdigest()}
                    self.assertEqual(stdout, json.dumps(expected, separators=(",", ":")))
                    self.assertLessEqual(len(stdout.encode("utf-8")), 128)
                else:
                    self.assertEqual(completed.returncode, 2)
                    self.assertEqual([event["event"] for event in events], ["accepted", "error"])
                    self.assertEqual(events[-1]["code"], "bad_request")
                    self.assertEqual(events[-1]["exitCode"], 2)

    def test_action_rejects_untrusted_request_before_stdout_with_fixed_bounded_stderr(self) -> None:
        request = self.make_request()
        request["sessionId"] = "not-a-canonical-session"
        completed = self.invoke_action(request)
        self.assertEqual(completed.returncode, 2)
        self.assertEqual(completed.stdout, b"")
        self.assertGreater(len(completed.stderr), 0)
        self.assertLessEqual(len(completed.stderr), 4096)
        self.assertNotIn(b"not-a-canonical-session", completed.stderr)

    def assert_preaccept_rejection(self, completed: subprocess.CompletedProcess[bytes]) -> None:
        self.assertEqual(completed.returncode, 2)
        self.assertEqual(completed.stdout, b"")
        self.assertGreater(len(completed.stderr), 0)
        self.assertLessEqual(len(completed.stderr), 4096)

    def assert_correlated_bad_request(self, completed: subprocess.CompletedProcess[bytes]) -> None:
        self.assertEqual(completed.returncode, 2)
        events = decode_events(completed.stdout)
        self.assertEqual([event["event"] for event in events], ["accepted", "error"])
        self.assertEqual(events[-1]["code"], "bad_request")

    def test_action_rejects_fractional_exponent_and_unbounded_integer_timeout_after_acceptance(self) -> None:
        huge_integer = "9" * 128
        for token in ("1000.5", "1000.0", "1e3", huge_integer):
            with self.subTest(timeoutMs=token[:24]):
                raw = raw_request_json(self.make_request(), raw_values={"timeoutMs": token})
                self.assert_correlated_bad_request(self.invoke_action(raw))

    def test_action_correlates_missing_and_wrong_type_semantic_fields(self) -> None:
        wrong_types = {
            "action": "null",
            "language": "false",
            "projectRoot": "null",
            "entry": "[]",
            "outputDir": "{}",
            "assetsRoot": "null",
            "timeoutMs": '"5000"',
            "stdinPresent": '"false"',
            "argv": "{}",
        }
        for field, wrong_type in wrong_types.items():
            with self.subTest(field=field, problem="missing"):
                missing = raw_request_json(self.make_request(), omitted=(field,))
                self.assert_correlated_bad_request(self.invoke_action(missing))
            with self.subTest(field=field, problem="wrong-type"):
                malformed = raw_request_json(self.make_request(), raw_values={field: wrong_type})
                self.assert_correlated_bad_request(self.invoke_action(malformed))

    def test_action_rejects_untrusted_syntax_duplicate_keys_unknown_keys_and_correlation_preaccept(self) -> None:
        valid = raw_request_json(self.make_request())
        duplicate_top_level = valid[:-1] + b',"action":"run"}'
        duplicate_nested_lease = valid.replace(
            b'"lease":{', b'"lease":{"abi":"x86_64",', 1)
        unknown_top_level = raw_request_json(
            self.make_request(), extra_fields=(("unexpected", "true"),))
        invalid_lease = self.make_request()
        invalid_lease["lease"]["unexpected"] = "value"
        missing_correlation = raw_request_json(self.make_request(), omitted=("lease",))
        wrong_protocol_type = raw_request_json(self.make_request(), raw_values={"protocol": "1"})
        wrong_session_type = raw_request_json(self.make_request(), raw_values={"sessionId": "null"})
        wrong_lease_type = raw_request_json(self.make_request(), raw_values={"lease": "null"})
        wrong_correlation = raw_request_json(
            self.make_request(), raw_values={"protocol": '"qfli-toolchain/1\\u0000"'})
        invalid_session = raw_request_json(
            self.make_request(), raw_values={"sessionId": '"0123456789abcdef0123456789abcdef\\u0000"'})
        unescaped_nul = raw_request_json(
            self.make_request(), raw_values={"entry": b'"main.\x00dart"'})
        malformed_syntax = valid[:-1]
        cases = {
            "malformed-json": malformed_syntax,
            "unescaped-nul": unescaped_nul,
            "duplicate-top-level": duplicate_top_level,
            "duplicate-lease-key": duplicate_nested_lease,
            "unknown-top-level": unknown_top_level,
            "unknown-lease-key": raw_request_json(invalid_lease),
            "missing-lease": missing_correlation,
            "wrong-protocol-type": wrong_protocol_type,
            "wrong-session-type": wrong_session_type,
            "wrong-lease-type": wrong_lease_type,
            "wrong-protocol": wrong_correlation,
            "invalid-session-with-escaped-nul": invalid_session,
        }
        for name, raw in cases.items():
            with self.subTest(case=name):
                self.assert_preaccept_rejection(self.invoke_action(raw))

    def test_action_rejects_noncanonical_and_overflow_lease_versions_preaccept(self) -> None:
        for version in ("0", "01", "9223372036854775808"):
            with self.subTest(longVersionCode=version):
                request = self.make_request()
                request["lease"]["longVersionCode"] = version
                self.assert_preaccept_rejection(self.invoke_action(request))

    def test_action_accepts_maximum_signed_int64_lease_version(self) -> None:
        self.write_program("main.dart", "OUT:max-version\n")
        request = self.make_request()
        request["lease"]["longVersionCode"] = "9223372036854775807"
        completed = self.invoke_action(request)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        events = decode_events(completed.stdout)
        self.assertEqual(events[0]["lease"], request["lease"])
        self.assertEqual(events[-1]["event"], "done")

    def test_action_accepts_generic_lease_packages_and_echoes_exact_identity(self) -> None:
        self.write_program("main.dart", "OUT:package-ok\n")
        for package in ("a.b", "A.B0_", "a.class", "a." + "b" * 221,
                        "com.azurekiln.qfli.sql.toolchain"):
            with self.subTest(packageName=package):
                request = self.make_request()
                request["lease"]["packageName"] = package
                completed = self.invoke_action(request)
                self.assertEqual(completed.returncode, 0, completed.stderr)
                self.assertEqual(completed.stderr, b"")
                events = decode_events(completed.stdout)
                self.assertEqual(events[0]["lease"], request["lease"])
                self.assertEqual([event["event"] for event in events
                                  if event["event"] != "stdout"], ["accepted", "done"])
                self.assertEqual("".join(event["text"] for event in events
                                         if event["event"] == "stdout"), "package-ok")
                self.assertEqual(events[-1]["exitCode"], 0)

    def test_action_applies_package_length_after_json_escape_decoding(self) -> None:
        self.write_program("main.dart", "OUT:package-ok\n")
        package = "a." + "b" * 221
        self.assertEqual(len(package.encode("utf-8")), 223)
        for escaped, value in ((False, package), (True, package), (True, package + "b")):
            with self.subTest(escaped=escaped, decodedBytes=len(value)):
                request = self.make_request()
                request["lease"]["packageName"] = value
                spelling = ('"' + "".join(f"\\u{ord(char):04x}" for char in value) + '"'
                            if escaped else json.dumps(value))
                lease = raw_request_json(request["lease"], raw_values={"packageName": spelling})
                raw = raw_request_json(request, raw_values={"lease": lease})
                output_before = sorted(self.output.iterdir())
                completed = self.invoke_action(raw)
                if len(value) == 224:
                    self.assert_preaccept_rejection(completed)
                    self.assertEqual(completed.stderr, b"qfli toolchain: request rejected\n")
                    self.assertEqual(sorted(self.output.iterdir()), output_before)
                    continue
                self.assertEqual(completed.returncode, 0, completed.stderr)
                self.assertEqual(completed.stderr, b"")
                events = decode_events(completed.stdout)
                self.assertEqual(events[0]["lease"], request["lease"])
                self.assertEqual([event["event"] for event in events
                                  if event["event"] != "stdout"], ["accepted", "done"])
                self.assertEqual("".join(event["text"] for event in events
                                         if event["event"] == "stdout"), "package-ok")
                self.assertEqual(events[-1]["exitCode"], 0)

    def test_action_rejects_malformed_and_missing_lease_packages_preaccept(self) -> None:
        self.write_program("main.dart", "OUT:must-not-run\n")
        values = ("", "a", "ab", "android", ".a", "a.", "a..b", ".", "..",
                  "1a.b", "_a.b", "a.1b", "a._b", "a.$b", "a.b-c", "a.b+c",
                  "a/b", "a\\b", "a:b", 'a."b', " a.b", "a.b ", "a. b",
                  "a.b\n", "a.b\r\n", "a.\x00b", "a.\x7fb", "a.\tb", "a.\rb",
                  "é.b", "a.中", "ａ.b", "a．b", "a.\u2028b", "a.\u2029b", "a.😀",
                  None, 1, True, [], {})
        request = self.make_request()
        output_before = sorted(self.output.iterdir())
        for value in values:
            with self.subTest(packageName=value):
                lease = raw_request_json(
                    request["lease"], raw_values={"packageName": json.dumps(value, ensure_ascii=False)})
                raw = raw_request_json(request, raw_values={"lease": lease})
                completed = self.invoke_action(raw)
                self.assert_preaccept_rejection(completed)
                self.assertEqual(completed.stderr, b"qfli toolchain: request rejected\n")
                self.assertEqual(sorted(self.output.iterdir()), output_before)
        with self.subTest(packageName="missing"):
            lease = raw_request_json(request["lease"], omitted=("packageName",))
            completed = self.invoke_action(raw_request_json(request, raw_values={"lease": lease}))
            self.assert_preaccept_rejection(completed)
            self.assertEqual(completed.stderr, b"qfli toolchain: request rejected\n")
            self.assertEqual(sorted(self.output.iterdir()), output_before)

    def test_action_rejects_duplicate_decoded_package_keys_preaccept(self) -> None:
        self.write_program("main.dart", "OUT:must-not-run\n")
        request = self.make_request()
        request["lease"]["packageName"] = "a.b"
        lease = raw_request_json(request["lease"])
        output_before = sorted(self.output.iterdir())
        for key in (b'"packageName"', b'"pack\\u0061geName"'):
            with self.subTest(key=key):
                duplicate = lease[:-1] + b',' + key + b':"a.b"}'
                raw = raw_request_json(request, raw_values={"lease": duplicate})
                completed = self.invoke_action(raw)
                self.assert_preaccept_rejection(completed)
                self.assertEqual(completed.stderr, b"qfli toolchain: request rejected\n")
                self.assertEqual(sorted(self.output.iterdir()), output_before)

    def test_action_preserves_package_case_before_correlated_semantic_errors(self) -> None:
        self.write_program("main.dart", "OUT:must-not-run\n")
        output_before = sorted(self.output.iterdir())
        for package in ("a.B", "a.b", "com.azurekiln.qfli.sql.toolchain"):
            for field, value, code in (("language", "sql", "unsupported_language"),
                                       ("action", "query", "unsupported_action")):
                with self.subTest(packageName=package, field=field):
                    request = self.make_request()
                    request["lease"]["packageName"] = package
                    request[field] = value
                    completed = self.invoke_action(request)
                    self.assertEqual(completed.returncode, 2)
                    self.assertEqual(completed.stderr, b"")
                    events = decode_events(completed.stdout)
                    self.assertEqual([event["event"] for event in events], ["accepted", "error"])
                    self.assertEqual(events[0]["lease"], request["lease"])
                    self.assertEqual(events[-1]["code"], code)
                    self.assertEqual(events[-1]["exitCode"], 2)
                    self.assertEqual(sorted(self.output.iterdir()), output_before)

    def test_action_enforces_entry_utf8_byte_limit_and_rejects_controls_and_escaped_nul(self) -> None:
        exact_limit_name = ("é" * 117) + "a.dart"
        self.assertLess(len(exact_limit_name), 240)
        self.assertEqual(len(exact_limit_name.encode("utf-8")), 240)
        self.write_program(exact_limit_name, "OUT:utf8-limit\n")
        exact_limit = self.invoke_action(self.make_request(entry=exact_limit_name))
        self.assertEqual(exact_limit.returncode, 0, exact_limit.stderr)
        self.assertEqual(decode_events(exact_limit.stdout)[-1]["event"], "done")

        over_limit_name = ("a" * 236) + ".dart"
        self.assertEqual(len(over_limit_name.encode("utf-8")), 241)
        for codepoint in (*range(0x20), 0x7F):
            control = chr(codepoint)
            with self.subTest(control=codepoint):
                entry = f"invalid{control}.dart"
                if codepoint != 0:
                    self.write_program(entry, "OUT:must-not-run\n")
                raw = raw_request_json(
                    self.make_request(entry=entry),
                    raw_values={"entry": json.dumps(entry, separators=(",", ":"))})
                self.assert_correlated_bad_request(self.invoke_action(raw))
        too_long = raw_request_json(self.make_request(entry=over_limit_name))
        self.assert_correlated_bad_request(self.invoke_action(too_long))

    def test_action_rejects_escaped_nul_argv_after_acceptance(self) -> None:
        request = self.make_request()
        request["argv"] = ["argument\x00with-nul"]
        raw = raw_request_json(request)
        self.assert_correlated_bad_request(self.invoke_action(raw))

    def test_action_runs_through_search_only_nonroot_ancestor_and_restores_permissions(self) -> None:
        if not hasattr(os, "geteuid"):
            self.skipTest("search-only directory permissions require POSIX")
        self.assertNotEqual(os.geteuid(), 0, "the permission test must run as a non-root user")
        ancestor = self.root / "search-only"
        project = ancestor / "child" / "project"
        project.mkdir(parents=True)
        (project / "sdk-probe").write_text(str(self.sdk), encoding="utf-8")
        program = project / "main.dart"
        program.write_text("OUT:search-only-ancestor\n", encoding="utf-8")
        program.chmod(0o600)
        ancestor.chmod(0o111)
        try:
            request = self.make_request()
            request["projectRoot"] = str(project)
            completed = self.invoke_action(request)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            events = decode_events(completed.stdout)
            self.assertEqual(events[-1]["event"], "done")
            self.assertTrue(any(event.get("text") == "search-only-ancestor" for event in events))
        finally:
            ancestor.chmod(0o700)

    def test_action_rejects_a_supported_but_non_host_lease_abi_preaccept(self) -> None:
        request = self.make_request()
        request["lease"]["abi"] = "arm64-v8a"
        completed = self.invoke_action(request)
        self.assertEqual(completed.returncode, 2)
        self.assertEqual(completed.stdout, b"")
        self.assertGreater(len(completed.stderr), 0)
        self.assertLessEqual(len(completed.stderr), 4096)

    def test_action_requires_owned_mode0600_single_link_request(self) -> None:
        self.write_program("main.dart", "OUT:should-not-run\n")
        request_path = self.write_request(self.make_request())
        request_path.chmod(0o644)
        result = subprocess.run([str(ACTION), "--qfli-request", str(request_path)],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b"")
        self.assertLessEqual(len(result.stderr), 4096)

        request_path.chmod(0o600)
        hardlink = self.session / "request-hardlink.json"
        os.link(request_path, hardlink)
        result = subprocess.run([str(ACTION), "--qfli-request", str(request_path)],
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b"")

    def test_action_rejects_oversized_and_invalid_utf8_requests_preaccept(self) -> None:
        for raw in (b" " * (64 * 1024 + 1), b"{\"invalid\":\"\xed\xa0\x80\"}"):
            with self.subTest(length=len(raw)):
                result = self.invoke_action(raw)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, b"")
                self.assertLessEqual(len(result.stderr), 4096)

    def test_semantic_action_error_is_correlated_after_acceptance(self) -> None:
        request = self.make_request()
        request["action"] = "analyze"
        completed = self.invoke_action(request)
        self.assertEqual(completed.returncode, 2)
        events = decode_events(completed.stdout)
        self.assertEqual([event["event"] for event in events], ["accepted", "error"])
        self.assertEqual(events[-1]["code"], "unsupported_action")

    def test_action_rejects_traversal_and_argument_bounds_after_correlation(self) -> None:
        self.write_program("main.dart", "OUT:should-not-run\n")
        cases = [
            {"entry": "../outside.dart"},
            {"argv": ["argument"] * 65},
            {"argv": ["x" * 4097]},
            {"argv": ["x" * 4096, "y" * 4096, "z" * 4096, "w" * 4096, "q"]},
        ]
        for changes in cases:
            with self.subTest(changes=changes):
                request = self.make_request()
                request.update(changes)
                completed = self.invoke_action(request)
                self.assertEqual(completed.returncode, 2)
                events = decode_events(completed.stdout)
                self.assertEqual(events[-1]["event"], "error")
                self.assertIn(events[-1]["code"], {"bad_request", "payload_too_large"})
                self.assertFalse(any(event["event"] in {"stdout", "stderr"} for event in events))

    def test_action_enforces_argv_aggregate_utf8_byte_limit(self) -> None:
        self.write_program("main.dart", "ARGV\n")
        for byte_count in (16384, 16385):
            with self.subTest(argvBytes=byte_count):
                arguments = ["é" * 2048] * 4 + ["x" * (byte_count - 16384)]
                sizes = [len(argument.encode("utf-8")) for argument in arguments]
                self.assertLessEqual(len(arguments), 64)
                self.assertTrue(all(size <= 4096 for size in sizes))
                self.assertEqual(sum(sizes), byte_count)
                self.assertLess(sum(len(argument) for argument in arguments), 16384)
                completed = self.invoke_action(self.make_request(argv=arguments))
                events = decode_events(completed.stdout)
                self.assertEqual(events[0]["lease"], LEASE)
                self.assertEqual(completed.stderr, b"")
                if byte_count == 16384:
                    self.assertEqual(completed.returncode, 0)
                    self.assertEqual(events[-1]["event"], "done")
                    self.assertEqual(events[-1]["exitCode"], 0)
                    echoed = "".join(str(event["text"]) for event in events
                                     if event["event"] == "stdout")
                    self.assertEqual(json.loads(echoed), arguments)
                else:
                    self.assertEqual(completed.returncode, 2)
                    self.assertEqual([event["event"] for event in events], ["accepted", "error"])
                    self.assertEqual(events[-1]["code"], "bad_request")
                    self.assertEqual(events[-1]["exitCode"], 2)

    def test_action_compile_hashes_typed_kernel_and_allows_source_free_run(self) -> None:
        source = self.write_program("main.dart", "OUT:kernel-ran\n")
        compiled = self.invoke_action(self.make_request(action="compile"))
        self.assertEqual(compiled.returncode, 0, compiled.stderr)
        events = decode_events(compiled.stdout)
        self.assertEqual([event["event"] for event in events], ["accepted", "stdout", "artifact", "done"])
        descriptor = events[2]["artifact"]
        kernel = self.output / "program.dill"
        kernel_bytes = kernel.read_bytes()
        self.assertEqual(kernel_bytes[:4], KERNEL_MAGIC)
        self.assertEqual(descriptor["id"], "kernel")
        self.assertEqual(descriptor["path"], "program.dill")
        self.assertEqual(descriptor["type"], "dart-kernel")
        self.assertEqual(descriptor["size"], len(kernel_bytes))
        self.assertEqual(descriptor["sha256"], hashlib.sha256(kernel_bytes).hexdigest())
        self.assertEqual(descriptor["abi"], "none")
        self.assertEqual(descriptor["runMode"], "vm")

        source.unlink()
        entry = self.project / "program.dill"
        shutil.copyfile(kernel, entry)
        run_request = self.make_request(entry="program.dill")
        run = self.invoke_action(run_request)
        self.assertEqual(run.returncode, 0, run.stderr)
        run_events = decode_events(run.stdout)
        self.assertTrue(any(event.get("text") == "kernel-ran" for event in run_events))

    def test_action_compile_failure_has_no_artifact_and_preserves_existing_stale_bytes(self) -> None:
        self.write_program("main.dart", "COMPILE_FAIL\n")
        failed = self.invoke_action(self.make_request(action="compile"))
        self.assertEqual(failed.returncode, 7)
        failed_events = decode_events(failed.stdout)
        self.assertEqual(failed_events[-1]["event"], "error")
        self.assertEqual(failed_events[-1]["code"], "compile_failed")
        self.assertFalse(any(event["event"] == "artifact" for event in failed_events))

        stale = b"old-kernel-must-remain-untouched"
        (self.output / "program.dill").write_bytes(stale)
        refused = self.invoke_action(self.make_request(action="compile"))
        self.assertEqual(refused.returncode, 2)
        refused_events = decode_events(refused.stdout)
        self.assertEqual(refused_events[-1]["code"], "bad_request")
        self.assertFalse(any(event["event"] == "artifact" for event in refused_events))
        self.assertEqual((self.output / "program.dill").read_bytes(), stale)

    def test_action_replaces_invalid_utf8_and_marks_retained_output_truncation(self) -> None:
        invalid = b"RAWOUTHEX:f09f98807880ff\n"
        self.write_program("main.dart", invalid)
        result = self.invoke_action(self.make_request())
        self.assertEqual(result.returncode, 0)
        events = decode_events(result.stdout)
        stdout = "".join(str(event["text"]) for event in events if event["event"] == "stdout")
        self.assertEqual(stdout, "😀x��")

        self.write_program("main.dart", "FLOOD:140000\n")
        flooded = self.invoke_action(self.make_request())
        self.assertEqual(flooded.returncode, 0)
        flood_events = decode_events(flooded.stdout)
        retained = sum(len(str(event.get("text", "")).encode("utf-8"))
                       for event in flood_events if event["event"] in {"stdout", "stderr"})
        self.assertLessEqual(retained, 128 * 1024)
        self.assertTrue(flood_events[-1]["outputTruncated"])

        self.write_program("main.dart", "FLOOD:131071\nRAWOUTHEX:e282ac41\n")
        split_scalar = self.invoke_action(self.make_request())
        self.assertEqual(split_scalar.returncode, 0)
        split_events = decode_events(split_scalar.stdout)
        prefix = "".join(str(event.get("text", "")) for event in split_events
                         if event["event"] == "stdout")
        self.assertEqual(len(prefix.encode("utf-8")), 131071)
        self.assertTrue(prefix.endswith("x"))
        self.assertNotIn("A", prefix)
        self.assertTrue(split_events[-1]["outputTruncated"])

    def test_action_timeout_is_a_correlated_nonzero_terminal(self) -> None:
        self.write_program("main.dart", "SLEEP:2\n")
        request = self.make_request(timeout_ms=1000)
        started = time.monotonic()
        completed = self.invoke_action(request)
        self.assertLess(time.monotonic() - started, 5)
        self.assertEqual(completed.returncode, 124)
        events = decode_events(completed.stdout)
        self.assertEqual(events[-1]["event"], "error")
        self.assertEqual(events[-1]["code"], "timeout")
        self.assertEqual(events[-1]["exitCode"], 124)

    def test_action_timeout_while_reading_open_stdin_is_nonzero(self) -> None:
        self.write_program("main.dart", "ECHO_STDIN\n")
        request_path = self.write_request(self.make_request(timeout_ms=1000))
        started = time.monotonic()
        process = subprocess.Popen(
            [str(ACTION), "--qfli-request", str(request_path)],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            return_code = process.wait(timeout=5)
            stdout, stderr = process.communicate(timeout=2)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=2)
        self.assertLess(time.monotonic() - started, 5)
        self.assertEqual(return_code, 124)
        events = decode_events(stdout)
        self.assertEqual(events[-1]["event"], "error")
        self.assertEqual(events[-1]["code"], "timeout")
        self.assertEqual(events[-1]["exitCode"], 124)
        self.assertEqual(stderr, b"")

    def test_cli_run_preserves_args_stdout_stderr_and_exit_status(self) -> None:
        self.write_program("main.dart", "ARGV\nOUT:|ok\nERR:warning\nEXIT:7\n")
        result = self.invoke_command("run", "main.dart", "alpha", "two words", sdk=self.sdk)
        self.assertEqual(result.returncode, 7)
        self.assertIn(b'["alpha", "two words"]', result.stdout)
        self.assertTrue(result.stdout.endswith(b"|ok"))
        self.assertEqual(result.stderr, b"warning")

    def test_cli_enforces_argv_aggregate_utf8_byte_limit(self) -> None:
        self.write_program("main.dart", "ARGV\n")
        for byte_count in (16384, 16385):
            with self.subTest(argvBytes=byte_count):
                arguments = ["é" * 2048] * 4 + ["x" * (byte_count - 16384)]
                sizes = [len(argument.encode("utf-8")) for argument in arguments]
                self.assertLessEqual(len(arguments), 64)
                self.assertTrue(all(size <= 4096 for size in sizes))
                self.assertEqual(sum(sizes), byte_count)
                self.assertLess(sum(len(argument) for argument in arguments), 16384)
                completed = self.invoke_command("run", "main.dart", *arguments, sdk=self.sdk)
                if byte_count == 16384:
                    self.assertEqual(completed.returncode, 0, completed.stderr)
                    self.assertEqual(completed.stderr, b"")
                    self.assertEqual(json.loads(completed.stdout.decode("utf-8")), arguments)
                else:
                    self.assertEqual(completed.returncode, 2)
                    self.assertEqual(completed.stdout, b"")
                    self.assertEqual(completed.stderr,
                                     b"qfli dart: unsupported command or invalid paths\n")

    def test_cli_compile_kernel_uses_exact_grammar_and_writes_kernel(self) -> None:
        self.write_program("main.dart", "OUT:compile\n")
        result = self.invoke_command("compile", "kernel", "main.dart", "-o", "out.dill", sdk=self.sdk)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b"synthetic compiler output", result.stdout)
        output = self.project / "out.dill"
        self.assertTrue(output.is_file())
        self.assertTrue(output.read_bytes().startswith(KERNEL_MAGIC))

    def test_cli_rejects_unsupported_forms_missing_sdk_and_existing_output(self) -> None:
        self.write_program("main.dart", "OUT:no\n")
        unsupported = self.invoke_command("compile", "exe", "main.dart", sdk=self.sdk)
        self.assertEqual(unsupported.returncode, 2)
        missing_sdk = self.invoke_command("run", "main.dart")
        self.assertEqual(missing_sdk.returncode, 2)
        (self.project / "out.dill").write_bytes(b"stale")
        existing = self.invoke_command("compile", "kernel", "main.dart", "-o", "out.dill", sdk=self.sdk)
        self.assertEqual(existing.returncode, 2)
        self.assertEqual((self.project / "out.dill").read_bytes(), b"stale")

    def test_cli_enforces_matching_sdk_variables_and_cwd_entry_confinement(self) -> None:
        self.write_program("main.dart", "OUT:never\n")
        environment = os.environ.copy()
        environment["DART_SDK"] = str(self.sdk)
        environment["QFLI_DART_SDK"] = str(self.assets)
        mismatch = subprocess.run([str(COMMAND), "run", "main.dart"], cwd=self.project,
                                  env=environment, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  check=False, timeout=10)
        self.assertEqual(mismatch.returncode, 2)
        outside = self.invoke_command("run", str(self.root / "outside.dart"), sdk=self.sdk)
        self.assertEqual(outside.returncode, 2)


if __name__ == "__main__":
    unittest.main()
