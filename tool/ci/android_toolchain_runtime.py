#!/usr/bin/env python3
"""GitHub-hosted, shell-UID diagnostic smoke for the actual Android Dart SDK.

This is not Next's installed-extension, signer, supervisor or availability gate.
Python runs on Ubuntu; only packaged Android executables run on the emulator.
No dependency installation, SDK acquisition or emulator lifecycle is done here.
"""
from __future__ import annotations

import argparse
import base64
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import selectors
import shlex
import shutil
import subprocess
import sys
import time
from typing import Any, BinaryIO
import zipfile

sys.dont_write_bytecode = True
import package_android_toolchain as package

ABI = "x86_64"
PROTOCOL = "qfli-toolchain/1"
MAX_TRANSPORT = 1_048_576
MAX_EVENTS = 8192
MAX_DIAGNOSTICS = 131_072
PROGRAM_ARGS = ["two words", "--looks-like-option", "中文"]
PROGRAM_INPUT = b"A\x00B\r\n" + "中文🙂".encode("utf-8") + b"\xff"
SOURCE = """import 'dart:convert';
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
"""
ERROR_CODES = frozenset({
    "bad_request", "unsupported_action", "unsupported_language", "manifest_invalid",
    "signature_mismatch", "package_changed", "abi_unsupported", "toolchain_unavailable",
    "busy", "payload_too_large", "payload_integrity", "insufficient_space",
    "compile_failed", "run_failed", "output_limit", "protocol_error", "timeout",
    "cancelled", "internal",
})


class SmokeError(Exception):
    """A failed observation, including transport uncertainty, never a skip/pass."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SmokeError(message)


@dataclass
class Completed:
    code: int
    stdout: bytes
    stderr: bytes
    seconds: float


def collect(argv: list[str], data: bytes, timeout: float,
            stdout_limit: int = MAX_TRANSPORT,
            stderr_limit: int = MAX_DIAGNOSTICS) -> Completed:
    """Multiplex binary stdin/stdout/stderr with finite memory and wall time.

    Killing this host adb process does not confirm remote process-tree cleanup.
    The caller must fail the suite and let the emulator action tear it down.
    """
    started = time.monotonic()
    child = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, shell=False)
    buffers = {"stdout": bytearray(), "stderr": bytearray()}
    limits = {"stdout": stdout_limit, "stderr": stderr_limit}
    sent = 0
    try:
        with selectors.DefaultSelector() as selector:
            for stream, name in ((child.stdout, "stdout"), (child.stderr, "stderr")):
                os.set_blocking(stream.fileno(), False)
                selector.register(stream, selectors.EVENT_READ, name)
            os.set_blocking(child.stdin.fileno(), False)
            if data:
                selector.register(child.stdin, selectors.EVENT_WRITE, "stdin")
            else:
                child.stdin.close()
            deadline = started + timeout
            while selector.get_map() or child.poll() is None:
                remaining = deadline - time.monotonic()
                require(remaining > 0, "adb deadline exceeded; remote cleanup is unconfirmed")
                for key, _ in selector.select(min(remaining, 0.1)):
                    if key.data == "stdin":
                        try:
                            count = os.write(key.fd, data[sent:sent + 65536])
                            sent += count
                        except BlockingIOError:
                            continue
                        except BrokenPipeError:
                            sent = len(data)
                        if sent == len(data):
                            selector.unregister(key.fileobj)
                            key.fileobj.close()
                    else:
                        try:
                            chunk = os.read(key.fd, 65536)
                        except BlockingIOError:
                            continue
                        if not chunk:
                            selector.unregister(key.fileobj)
                            key.fileobj.close()
                            continue
                        target = buffers[key.data]
                        require(len(target) + len(chunk) <= limits[key.data],
                                f"adb {key.data} transport limit exceeded")
                        target.extend(chunk)
            code = child.wait(timeout=max(0.01, deadline - time.monotonic()))
            return Completed(code, bytes(buffers["stdout"]), bytes(buffers["stderr"]),
                             time.monotonic() - started)
    finally:
        if child.poll() is None:
            child.kill()
        try:
            child.wait(timeout=5)
        finally:
            for stream in (child.stdin, child.stdout, child.stderr):
                stream.close()


def copy_record(source: BinaryIO, destination: Path, record: dict[str, Any],
                *, data_only: bool = False) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    count = 0
    with destination.open("xb") as target:
        while chunk := source.read(65536):
            if count == 0 and data_only:
                require(not chunk.startswith(b"\x7fELF"), "ELF in SDK data")
            count += len(chunk)
            require(count <= record["size"], "APK member exceeds inventoried size")
            digest.update(chunk)
            target.write(chunk)
    require(count == record["size"] and digest.hexdigest() == record["sha256"],
            f"Materialized bytes differ: {destination.name}")


def materialize(apk: Path, prepared_dir: Path, root: Path) -> tuple[dict, dict, dict]:
    raw = package.require_regular_source(prepared_dir / "toolchain-prepared.json").read_bytes()
    prepared = package.parse_json(raw, "toolchain-prepared.json")
    require(package.canonical_json(prepared) == raw, "Noncanonical prepared record")
    package.require_object(prepared, {
        "schema", "applicationId", "toolchainVersion", "longVersionCode", "abis",
        "capabilitySha256", "manifestSha256", "sdkLockSha256", "sdkLock", "sdkPackages",
        "nativeFiles", "capabilities",
    }, "prepared record")
    require(type(prepared["schema"]) is int and prepared["schema"] == 1 and
            prepared["applicationId"] == package.ANDROID_PACKAGE and
            prepared["abis"] == list(package.ABIS), "Prepared package identity differs")
    require(str(package.parse_android_version_code(prepared["longVersionCode"])) ==
            prepared["longVersionCode"], "Noncanonical prepared version code")
    lock_bytes = package.require_regular_source(package.LOCK_PATH).read_bytes()
    lock = package.parse_json(lock_bytes, "SDK lock")
    require(prepared["sdkLock"] == lock and prepared["sdkLockSha256"] ==
            package.sha256_bytes(lock_bytes), "Prepared SDK lock differs from tracked source")
    for abi in package.ABIS:
        sdk = prepared["sdkPackages"][abi]
        require(sdk["sha256"] == lock["packages"][abi]["sha256"] and
                sdk["size"] == lock["packages"][abi]["size"], "SDK package pin differs")
    # Reuse the package owner's full two-ABI/native/data/member boundary checks.
    payload = package.check_apk_payload(package.require_regular_source(apk), prepared_dir, prepared)
    with zipfile.ZipFile(apk) as archive:
        manifest = package.parse_json(archive.read("assets/" + package.MANIFEST_ASSET),
                                      "APK installed manifest")
        native = [r for r in manifest["nativeFiles"] if r["abi"] == ABI]
        assets = manifest["assets"]
        for record in native:
            with archive.open(f"lib/{ABI}/{record['file']}") as source:
                copy_record(source, root / "native" / record["file"], record)
        for index, record in enumerate(assets["archives"]):
            if record["abi"] not in (ABI, "common"):
                continue
            target = root / "archives" / f"archive-{index}.zip"
            with archive.open("assets/" + record["assetPath"]) as source:
                copy_record(source, target, record)
            with zipfile.ZipFile(target) as data_archive:
                for item in assets["files"]:
                    if item["abi"] in (ABI, "common") and item["source"]["archive"] == record["id"]:
                        with data_archive.open(item["source"]["entry"]) as source:
                            copy_record(source, root / "layout" / item["path"], item,
                                        data_only=True)
    payload.update({"preparedSha256": package.sha256_bytes(raw),
                    "manifestSha256": prepared["manifestSha256"],
                    "capabilitiesSha256": prepared["capabilitySha256"],
                    "sdkLockSha256": prepared["sdkLockSha256"],
                    "sdkVersion": package.SDK_VERSION,
                    "sdkPackage": prepared["sdkPackages"][ABI], "nativeFiles": native})
    return prepared, manifest, payload


def event_json(line: bytes) -> dict[str, Any]:
    value = json.loads(line.decode("utf-8", errors="strict"),
                       object_pairs_hook=package.unique_object,
                       parse_float=package.reject_float, parse_constant=package.reject_constant)

    def unicode_strings(item: Any) -> None:
        if isinstance(item, str):
            item.encode("utf-8", errors="strict")  # Reject unpaired surrogates; NUL text is legal.
        elif isinstance(item, dict):
            for key, child in item.items():
                unicode_strings(key)
                unicode_strings(child)
        elif isinstance(item, list):
            for child in item:
                unicode_strings(child)

    unicode_strings(value)
    require(isinstance(value, dict), "Event is not an object")
    return value


def action_events(result: Completed, session_id: str, lease: dict,
                  limits: dict) -> tuple[bytes, bytes, list[dict], dict]:
    require(len(result.stdout) <= MAX_TRANSPORT,
            "Action serialized transport exceeds fixed 1 MiB ceiling")
    require(not result.stderr, "Admitted action leaked raw stderr")
    require(result.stdout.endswith(b"\n"), "Action has no complete terminal frame")
    lines = [line + b"\n" for line in result.stdout[:-1].split(b"\n")]
    require(1 <= len(lines) <= MAX_EVENTS, "Action event count exceeds bounds")
    streams: dict[str, bytearray] = {"stdout": bytearray(), "stderr": bytearray()}
    artifacts: list[dict] = []
    terminal: dict = {}
    retained = 0
    base = {"protocol", "sessionId", "seq", "event"}
    fields = {"accepted": {"lease"}, "stdout": {"text"}, "stderr": {"text"},
              "artifact": {"artifact"}, "done": {"exitCode", "outputTruncated"},
              "error": {"code", "text", "exitCode", "outputTruncated"}}
    for seq, line in enumerate(lines, 1):
        require(b"\r" not in line and len(line) <= limits["eventLineBytes"],
                "Action frame size or delimiter differs")
        event = event_json(line)
        kind = event.get("event")
        require(isinstance(kind, str) and kind in fields and
                set(event) == base | fields[kind], "Unknown/extra event fields")
        require(event["protocol"] == PROTOCOL and event["sessionId"] == session_id and
                type(event["seq"]) is int and event["seq"] == seq and not terminal,
                "Action correlation/order differs")
        if seq == 1:
            require(kind == "accepted" and event["lease"] == lease, "Lease acceptance differs")
        else:
            require(kind != "accepted", "Duplicate accepted event")
        if kind in ("stdout", "stderr", "error"):
            require(isinstance(event["text"], str), "Event text is not a string")
            text = event["text"].encode("utf-8")
            retained += len(text)
            require(retained <= limits["retainedOutputBytes"], "Retained text exceeds limit")
            if kind != "error":
                require(len(text) <= 4096, "Program text chunk exceeds limit")
                streams[kind].extend(text)
        if kind == "artifact":
            item = event["artifact"]
            require(isinstance(item, dict) and set(item) ==
                    {"id", "path", "type", "size", "sha256", "abi", "runMode"},
                    "Artifact descriptor shape differs")
            require(item["id"] == "kernel" and item["path"] == "program.dill" and
                    item["type"] == "dart-kernel" and item["abi"] == "none" and
                    item["runMode"] == "vm" and type(item["size"]) is int and
                    0 < item["size"] <= limits["artifactBytes"], "Kernel descriptor differs")
            package.require_sha256(item["sha256"], "Kernel SHA-256")
            artifacts.append(item)
            require(len(artifacts) <= min(1, limits["artifactFiles"]), "Too many artifacts")
        if kind in ("done", "error"):
            require(type(event["exitCode"]) is int and 0 <= event["exitCode"] <= 255 and
                    event["exitCode"] == result.code and
                    type(event["outputTruncated"]) is bool and not event["outputTruncated"],
                    "Action terminal/exit/truncation differs")
            if kind == "error":
                require(event["code"] in ERROR_CODES and event["exitCode"] != 0,
                        "Invalid error terminal")
            terminal = event
    require(bool(terminal), "EOF without action terminal")
    return bytes(streams["stdout"]), bytes(streams["stderr"]), artifacts, terminal


class Harness:
    def __init__(self, args: argparse.Namespace, report: dict[str, Any]):
        self.root = args.output
        self.report = report
        self.adb = [args.adb, "-s", args.serial]
        self.base = "/data/local/tmp/qfli-dart-" + secrets.token_hex(16)
        self.diagnostic_bytes = 0
        self.prepared: dict = {}
        self.manifest: dict = {}
        self.limits: dict = {}
        report["remoteBase"] = self.base
        report["commands"] = []
        report["cases"] = []
        report["artifacts"] = []

    def command(self, name: str, args: list[str], data: bytes = b"", *,
                timeout: float = 120, diagnostic: bool = False) -> Completed:
        record: dict[str, Any] = {"name": name, "argv": [a[:4096] for a in args],
                                  "argvSha256": package.sha256_bytes(
                                      json.dumps(args, ensure_ascii=True).encode("ascii"))}
        self.report["commands"].append(record)
        try:
            result = collect(args, data, timeout)
        except (SmokeError, OSError, subprocess.SubprocessError) as error:
            record["failure"] = str(error)[:4096]
            self.report["remoteCleanupConfirmed"] = False
            raise
        record.update({"exitCode": result.code, "seconds": round(result.seconds, 3),
                       "stdoutBytes": len(result.stdout), "stderrBytes": len(result.stderr),
                       "stdoutSha256": package.sha256_bytes(result.stdout),
                       "stderrSha256": package.sha256_bytes(result.stderr)})
        if diagnostic:
            for key, value in (("stdout", result.stdout), ("stderr", result.stderr)):
                keep = value[:MAX_DIAGNOSTICS - self.diagnostic_bytes]
                self.diagnostic_bytes += len(keep)
                record[key + "Base64"] = base64.b64encode(keep).decode("ascii")
                record[key + "DiagnosticTruncated"] = len(keep) != len(value)
        return result

    def shell(self, name: str, script: str, *, data: bytes = b"", timeout: float = 120,
              diagnostic: bool = False, checked: bool = True) -> Completed:
        result = self.command(name, [*self.adb, "shell", "-T", script], data,
                              timeout=timeout, diagnostic=diagnostic)
        if checked:
            require(result.code == 0, f"{name}: remote exit {result.code}")
        return result

    def push(self, source: Path | str, destination: str) -> None:
        result = self.command("push", [*self.adb, "push", str(source), destination], timeout=180)
        require(result.code == 0, "adb push failed")

    def setup_device(self) -> None:
        version = self.command("adb-version", [self.adb[0], "version"], diagnostic=True)
        require(version.code == 0, "adb version failed")
        require(self.command("adb-start", [self.adb[0], "start-server"]).code == 0,
                "adb start-server failed")
        probe = self.shell("transport", "printf adb-out; printf adb-err >&2; exit 37",
                           diagnostic=True, checked=False)
        require((probe.code, probe.stdout, probe.stderr) == (37, b"adb-out", b"adb-err"),
                "adb does not preserve remote status/stdout/stderr")
        uid = self.shell("uid", "id -u").stdout.decode("ascii").strip()
        api = self.shell("api", "getprop ro.build.version.sdk").stdout.decode("ascii").strip()
        abi = self.shell("abi", "getprop ro.product.cpu.abi").stdout.decode("ascii").strip()
        require(uid == "2000" and re.fullmatch(r"[0-9]+", api) is not None and
                int(api) >= 29 and abi == ABI, "Required shell UID/API/ABI differs")
        device = {"uid": int(uid), "api": int(api), "abi": abi}
        for field, script in (("identity", "id"), ("selinuxContext", "id -Z"),
                              ("selinux", "getenforce"),
                              ("fingerprint", "getprop ro.build.fingerprint"),
                              ("pageSize", "getconf PAGE_SIZE"),
                              ("bootstrap", "printenv")):
            value = self.shell(field, script).stdout.decode("utf-8", errors="strict").strip()
            if field == "bootstrap":
                names = {"ANDROID_ROOT", "ANDROID_DATA", "ANDROID_ART_ROOT",
                         "ANDROID_I18N_ROOT", "ANDROID_TZDATA_ROOT"}
                self.bootstrap = dict(line.split("=", 1) for line in value.splitlines()
                                      if "=" in line and line.split("=", 1)[0] in names)
            else:
                device[field] = value
        require(device["selinux"] == "Enforcing", "Emulator SELinux is not enforcing")
        require(re.fullmatch(r"[1-9][0-9]*", device["pageSize"]) is not None,
                "Cannot observe actual runtime page size")
        device["pageSize"] = int(device["pageSize"])
        self.report["device"] = device
        sdk_root = os.environ.get("ANDROID_SDK_ROOT") or os.environ.get("ANDROID_HOME")
        if sdk_root:
            revisions = {}
            for relative in ("emulator", "platform-tools",
                             f"system-images/android-{api}/google_apis/{ABI}"):
                properties = Path(sdk_root) / relative / "source.properties"
                if properties.is_file():
                    raw = properties.read_bytes()
                    require(len(raw) <= 65536, "SDK revision metadata exceeds bound")
                    revisions[relative] = raw.decode("utf-8", errors="strict")
            self.report["hostSdkRevisions"] = revisions
        paths = [self.base + "/" + p for p in ("native", "layout", "bin", "sessions")]
        self.shell("mkdir-base", "umask 077; " + shlex.join(["mkdir", self.base]) +
                   " && " + shlex.join(["mkdir", *paths]))

    def stage(self) -> None:
        root = self.root / "materialized"
        # Keep '/.' literal: pathlib normalizes it away and adb would nest directories.
        self.push(str(root / "native") + "/.", self.base + "/native/")
        self.push(str(root / "layout") + "/.", self.base + "/layout/")
        commands = []
        for link in self.manifest["assets"]["links"]:
            if link["abi"] not in (ABI, "common"):
                continue
            path = self.base + "/layout/" + link["path"]
            target = self.base + "/native/" + link["nativeFile"]
            commands.append(shlex.join(["mkdir", "-p", path.rsplit("/", 1)[0]]) +
                            " && " + shlex.join(["ln", "-s", target, path]))
        self.batched_shell("native-links", commands)
        native = [r for r in self.manifest["nativeFiles"] if r["abi"] == ABI]
        data = [r for r in self.manifest["assets"]["files"] if r["abi"] in (ABI, "common")]
        records = [("native/" + r["file"], r["sha256"]) for r in native]
        records += [("layout/" + r["path"], r["sha256"]) for r in data]
        # Hash remote regular bytes, not adb push's progress text or local copies.
        batch: list[tuple[str, str]] = []
        for record in records:
            if batch and sum(len(p.encode("utf-8")) + 80 for p, _ in batch) > 10000:
                self.verify_remote(batch)
                batch = []
            batch.append(record)
        if batch:
            self.verify_remote(batch)
        self.batched_shell("native-modes", [shlex.join(["chmod", "0555", self.base + "/native/" + r["file"]])
                                             for r in native])
        self.seal(self.base + "/layout")
        self.shell("seal-native", shlex.join(["chmod", "0500", self.base + "/native"]))
        self.report["remotePayloadHashesVerified"] = True

    def verify_remote(self, records: list[tuple[str, str]]) -> None:
        result = self.shell("payload-sha256", "cd " + shlex.quote(self.base) + " && " +
                            shlex.join(["sha256sum", *[p for p, _ in records]]))
        expected = "".join(f"{digest}  {path}\n" for path, digest in records).encode("utf-8")
        require(result.stdout == expected and not result.stderr, "Remote payload hashes differ")

    def batched_shell(self, name: str, commands: list[str]) -> None:
        batch: list[str] = []
        size = 0
        for command in commands:
            if batch and size + len(command.encode("utf-8")) > 12000:
                self.shell(name, " && ".join(batch))
                batch, size = [], 0
            batch.append(command)
            size += len(command.encode("utf-8")) + 4
        if batch:
            self.shell(name, " && ".join(batch))

    def seal(self, path: str) -> None:
        self.shell("seal-input", shlex.join(["find", path, "-type", "f", "-exec",
                                            "chmod", "0400", "{}", "+"]) + " && " +
                   shlex.join(["find", path, "-type", "d", "-exec", "chmod", "0500", "{}", "+"]))

    def project(self, name: str, files: dict[str, bytes]) -> str:
        local = self.root / "projects" / name
        for path, data in files.items():
            target = local / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        remote = self.base + "/" + name
        self.shell("mkdir-project", shlex.join(["mkdir", "-m", "0700", remote]))
        self.push(str(local) + "/.", remote + "/")
        self.verify_remote([(name + "/" + path, package.sha256_bytes(data))
                            for path, data in files.items()])
        self.seal(remote)
        return remote

    def session(self) -> tuple[str, str]:
        identity = secrets.token_hex(16)
        remote = self.base + "/sessions/" + identity
        paths = [remote] + [remote + "/" + p for p in ("out", "home", "tmp")]
        self.shell("mkdir-session", "umask 077; " + shlex.join(["mkdir", "-m", "0700", *paths]))
        return identity, remote

    def launch(self, name: str, session: str, project: str, argv: list[str], data: bytes) -> Completed:
        env = {**self.bootstrap, "HOME": session + "/home", "TMPDIR": session + "/tmp",
               "PATH": self.base + "/bin", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8",
               "DART_SDK": self.base + "/layout/dart-sdk",
               "QFLI_DART_SDK": self.base + "/layout/dart-sdk",
               "LD_LIBRARY_PATH": self.base + "/native"}
        script = "cd " + shlex.quote(project) + " && exec " + shlex.join([
            "/system/bin/env", "-i", *[f"{k}={v}" for k, v in sorted(env.items())], *argv])
        require(len(data) <= self.limits["stdinBytes"], "Fixture stdin exceeds effective budget")
        return self.shell(name, script, data=data,
                          timeout=self.limits["timeoutMs"] / 1000 + 20,
                          diagnostic=True, checked=False)

    def action(self, name: str, project: str, entry: str, *, compile: bool = False,
               data: bytes = b"", present: bool = False, args: list[str] | None = None,
               stale: bool = False) -> tuple[Completed, bytes, bytes, list[dict], dict, str]:
        identity, session = self.session()
        lease = {"packageName": package.ANDROID_PACKAGE,
                 "longVersionCode": self.prepared["longVersionCode"], "abi": ABI,
                 "manifestSha256": self.prepared["manifestSha256"]}
        request = {"protocol": PROTOCOL, "sessionId": identity,
                   "action": "compile" if compile else "run", "language": "dart",
                   "projectRoot": project, "entry": entry, "outputDir": session + "/out",
                   "assetsRoot": self.base + "/layout", "timeoutMs": self.limits["timeoutMs"],
                   "stdinPresent": present, "argv": args or [], "lease": lease, "options": {}}
        raw = json.dumps(request, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        require(len(raw) <= 65536, "Fixture request is too large")
        local = self.root / (identity + ".json")
        local.write_bytes(raw)
        self.push(local, session + "/request.json")
        self.shell("request-mode", shlex.join(["chmod", "0600", session + "/request.json"]))
        if stale:
            self.stale_file(session + "/out/program.dill")
        result = self.launch(name, session, project,
                             [self.base + "/native/libqfli_toolchain.so", "--qfli-request",
                              session + "/request.json"], data)
        stdout, stderr, artifacts, terminal = action_events(result, identity, lease, self.limits)
        self.report["cases"].append({"name": name, "route": "action", "exitCode": result.code,
                                      "sessionId": identity, "terminal": terminal,
                                      "artifacts": artifacts})
        return result, stdout, stderr, artifacts, terminal, session

    def cli(self, name: str, project: str, args: list[str], data: bytes = b"", *,
            session: str | None = None) -> Completed:
        if session is None:
            _, session = self.session()
        result = self.launch(name, session, project,
                             [self.base + "/native/libqfli_dart_command.so", *args], data)
        self.report["cases"].append({"name": name, "route": "cli", "exitCode": result.code})
        return result

    def check_program(self, stdout: bytes, stderr: bytes, data: bytes) -> None:
        require(stdout.endswith(b"\n") and stdout.count(b"\n") == 1,
                "Program stdout framing differs")
        observed = event_json(stdout)
        version = observed.get("version")
        require(isinstance(version, str) and
                re.match(r"3\.13\.5(?:\s|$)", version) is not None, "Actual SDK version differs")
        require(observed == {"os": "android", "version": version, "helper": "helper 中文",
                             "args": PROGRAM_ARGS, "stdinBase64": base64.b64encode(data).decode("ascii"),
                             "file": "file 中文🙂"}, "Actual source/Kernel behavior differs")
        require(stderr == "dart-sdk-stderr 中文\n".encode("utf-8"), "Program stderr differs")

    def pull_kernel(self, name: str, remote: str, artifact: dict | None = None) -> bytes:
        target = self.root / (name + ".dill")
        # Stat before pull: never allow an unbounded adb artifact download.
        size = self.shell("kernel-size", shlex.join(["stat", "-c", "%s", remote])).stdout.strip()
        require(re.fullmatch(rb"[1-9][0-9]*", size) is not None and
                int(size) <= self.limits["artifactBytes"], "Kernel size exceeds effective bound")
        result = self.command("pull-kernel", [*self.adb, "pull", remote, str(target)], timeout=120)
        require(result.code == 0, "Cannot pull actual Kernel")
        data = package.require_regular_source(target).read_bytes()
        require(len(data) == int(size) and data.startswith(b"\x90\xab\xcd\xef"),
                "Actual compiler did not produce Kernel")
        digest = package.sha256_bytes(data)
        if artifact is not None:
            require(len(data) == artifact["size"] and digest == artifact["sha256"],
                    "Kernel bytes do not match action descriptor")
        self.report["artifacts"].append({"name": name, "size": len(data), "sha256": digest})
        return data

    def stale_file(self, path: str) -> None:
        self.shell("seed-stale", "printf stale-kernel > " + shlex.quote(path))

    def check_stale(self, path: str) -> None:
        require(self.shell("read-stale", shlex.join(["cat", path])).stdout == b"stale-kernel",
                "Failed compilation replaced stale output")

    def suite(self) -> None:
        source = self.project("project-src", {"main.dart": SOURCE.encode("utf-8"),
                                              "lib/helper.dart": b"String helper() => 'helper \xe4\xb8\xad\xe6\x96\x87';\n"})
        _, probe_session = self.session()
        probe = self.launch("raw-vm-version", probe_session, self.base + "/layout/dart-sdk",
                            [self.base + "/native/libqfli_dartvm.so", "--version"], b"")
        require(probe.code == 0 and re.search(rb'Dart SDK version: 3\.13\.5\b.*on "android_x64"',
                                             probe.stdout + probe.stderr) is not None,
                "Packaged raw VM identity differs")
        for label, data, present in (("finite", PROGRAM_INPUT, True),
                                     ("absent", b"", False), ("empty", b"", True)):
            result, out, err, artifacts, terminal, _ = self.action(
                "source-" + label, source, "main.dart", data=data, present=present, args=PROGRAM_ARGS)
            require(result.code == 0 and terminal["event"] == "done" and not artifacts,
                    "Source action failed")
            self.check_program(out, err, data)
        cli = self.cli("source-cli", source, ["run", "main.dart", *PROGRAM_ARGS], PROGRAM_INPUT)
        require(cli.code == 0, "Source CLI failed")
        self.check_program(cli.stdout, cli.stderr, PROGRAM_INPUT)
        cli = self.cli("source-cli-eof", source, ["run", "main.dart", *PROGRAM_ARGS])
        require(cli.code == 0, "CLI empty stdin did not terminate")
        self.check_program(cli.stdout, cli.stderr, b"")

        result, out, err, artifacts, terminal, session = self.action(
            "compile-action", source, "main.dart", compile=True)
        require(result.code == 0 and terminal["event"] == "done" and len(artifacts) == 1,
                "Actual action Kernel compile failed")
        require(b"dart-sdk-stderr" not in err and b'"stdinBase64"' not in out,
                "Kernel compilation executed the program")
        action_kernel = self.pull_kernel("action-program", session + "/out/program.dill", artifacts[0])
        _, cli_session = self.session()
        cli_path = cli_session + "/out/cli.dill"
        cli = self.cli("compile-cli", source, ["compile", "kernel", "main.dart", "-o", cli_path],
                       session=cli_session)
        require(cli.code == 0 and b"dart-sdk-stderr" not in cli.stderr and
                b'"stdinBase64"' not in cli.stdout, "Actual CLI Kernel compile failed/executed source")
        cli_kernel = self.pull_kernel("cli-program", cli_path)

        # Preserve source, but remove its original URI and deny access before rerunning.
        quarantine = self.base + "/source-quarantine"
        self.shell("quarantine-source", shlex.join(["mv", source, quarantine]) + " && " +
                   shlex.join(["chmod", "0000", quarantine]) + " && " +
                   "test ! -e " + shlex.quote(source + "/main.dart") + " && " +
                   "test ! -e " + shlex.quote(source + "/lib/helper.dart") + " && " +
                   "test ! -r " + shlex.quote(quarantine + "/main.dart"))
        self.report["sourcePathsRemovedBeforeKernelRun"] = True
        for origin, kernel in (("action", action_kernel), ("cli", cli_kernel)):
            project = self.project("kernel-" + origin, {"program.dill": kernel})
            inventory = self.shell("kernel-project-inventory", shlex.join(["find", project, "-type", "f"])).stdout
            require(inventory == (project + "/program.dill\n").encode(), "Kernel project contains source/extra files")
            result, out, err, artifacts, terminal, _ = self.action(
                origin + "-kernel-action", project, "program.dill", data=PROGRAM_INPUT,
                present=True, args=PROGRAM_ARGS)
            require(result.code == 0 and terminal["event"] == "done" and not artifacts,
                    "Source-free action Kernel execution failed")
            self.check_program(out, err, PROGRAM_INPUT)
            cli = self.cli(origin + "-kernel-cli", project,
                           ["run", "program.dill", *PROGRAM_ARGS], PROGRAM_INPUT)
            require(cli.code == 0, "Source-free CLI Kernel execution failed")
            self.check_program(cli.stdout, cli.stderr, PROGRAM_INPUT)
        self.negative_cases()

    def negative_cases(self) -> None:
        missing_import = self.project(
            "project-missing-import",
            {"main.dart": SOURCE.encode("utf-8")},
        )
        action_result, action_out, action_err, action_artifacts, _, _ = self.action(
            "missing-import-action", missing_import, "main.dart")
        cli_result = self.cli("missing-import-cli", missing_import, ["run", "main.dart"])
        require(action_result.code != 0 and cli_result.code != 0 and not action_artifacts,
                "Missing relative import produced success/artifact")
        for stdout, stderr in ((action_out, action_err),
                               (cli_result.stdout, cli_result.stderr)):
            diagnostic = (stdout + b"\n" + stderr).lower()
            require(b"lib/helper.dart" in diagnostic,
                    "Missing-import diagnostic omits the relative import path")
            require(b'"stdinBase64"' not in stdout and b"dart-sdk-stderr" not in stderr,
                    "Missing-import program unexpectedly executed")

        project = self.project("project-errors", {
            "exit.dart": b"import 'dart:io'; void main() { exit(37); }\n",
            "throw.dart": b"void main() { throw StateError('runtime-failure-marker'); }\n",
            "invalid.dart": b"void main( { invalid syntax\n",
        })
        for entry in ("exit.dart", "throw.dart"):
            result, _, err, artifacts, terminal, _ = self.action("action-" + entry, project, entry)
            cli = self.cli("cli-" + entry, project, ["run", entry])
            require(not artifacts and result.code != 0 and cli.code != 0,
                    "Program failure was reported as success")
            if entry == "exit.dart":
                require(result.code == cli.code == 37 and terminal["event"] == "done",
                        "Program exit status was not preserved")
            else:
                require(b"runtime-failure-marker" in err and b"runtime-failure-marker" in cli.stderr,
                        "Actual exception diagnostics are missing")
        result, out, err, artifacts, terminal, _ = self.action(
            "invalid-compile-action", project, "invalid.dart", compile=True)
        require(result.code != 0 and terminal["event"] == "error" and (out or err) and
                terminal["code"] == "compile_failed" and not artifacts,
                "Compiler failure produced success/artifact")
        _, session = self.session()
        path = session + "/out/invalid.dill"
        require(self.cli("invalid-compile-cli", project,
                         ["compile", "kernel", "invalid.dart", "-o", path],
                         session=session).code != 0, "Invalid CLI compile succeeded")
        result, _, _, artifacts, terminal, session = self.action(
            "stale-compile-action", project, "exit.dart", compile=True, stale=True)
        require(result.code == 2 and terminal.get("code") == "bad_request" and not artifacts,
                "Action accepted stale output")
        self.check_stale(session + "/out/program.dill")
        _, session = self.session()
        path = session + "/out/stale.dill"
        self.stale_file(path)
        require(self.cli("stale-compile-cli", project,
                         ["compile", "kernel", "exit.dart", "-o", path],
                         session=session).code == 2, "CLI accepted stale output")
        self.check_stale(path)
        require(self.cli("unsupported-cli", project, ["--version"]).code == 2,
                "CLI silently accepts unsupported grammar")
        result, _, _, artifacts, terminal, _ = self.action(
            "unexpected-stdin", project, "exit.dart", data=b"unexpected", present=False)
        require(result.code == 2 and terminal.get("code") == "bad_request" and not artifacts,
                "Action accepted undeclared stdin")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apk", type=Path, required=True)
    parser.add_argument("--prepared", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--adb", default=shutil.which("adb"))
    parser.add_argument("--serial", default=os.environ.get("ANDROID_SERIAL"))
    args = parser.parse_args()
    # This is an execution guard, not permission to run validation locally.
    if not (os.environ.get("GITHUB_ACTIONS") == "true" and
            os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted" and sys.platform == "linux"):
        parser.error("Execution requires a GitHub-hosted Linux runner")
    if not args.adb or not args.serial:
        parser.error("adb and an explicit --serial/ANDROID_SERIAL are required")
    source_sha = os.environ.get("QFLI_SOURCE_SHA", "")
    if re.fullmatch(r"[0-9a-f]{40}", source_sha) is None:
        parser.error("QFLI_SOURCE_SHA must explicitly identify the 40-hex source revision")
    args.output = args.output.absolute()
    if args.output.exists():
        parser.error("--output must be a fresh runner-temporary directory")
    args.output.mkdir(parents=True)
    report: dict[str, Any] = {
        "kind": "android-sdk-shell-smoke", "status": "failed", "scope": "shell-uid-only",
        "sourceSha": source_sha, "checkoutSha": os.environ.get("GITHUB_SHA"),
        "runId": os.environ.get("GITHUB_RUN_ID"),
        "runAttempt": os.environ.get("GITHUB_RUN_ATTEMPT"), "job": os.environ.get("GITHUB_JOB"),
        "serial": args.serial, "nextUidVerified": False, "availabilityVerified": False,
        "signing": "not evaluated", "remoteCleanupConfirmed": False,
        "requiredNextRuntimeGatePassed": False,
        "protocolBoundaryMatrixComplete": False,
        "helperSha256": package.sha256_file(Path(__file__)),

        "packagerSha256": package.sha256_file(Path(package.__file__)),
        "callingActionRepository": os.environ.get("GITHUB_ACTION_REPOSITORY"),
        "callingActionRef": os.environ.get("GITHUB_ACTION_REF"),
    }
    try:
        harness = Harness(args, report)
        prepared, manifest, payload = materialize(args.apk, args.prepared, args.output / "materialized")
        harness.prepared, harness.manifest, harness.limits = prepared, manifest, manifest["limits"]
        report["inputs"] = payload
        harness.setup_device()
        harness.stage()
        harness.suite()
        report["status"] = "success"
    except (SmokeError, package.PackageError, OSError, ValueError, KeyError, TypeError,
            zipfile.BadZipFile, subprocess.SubprocessError) as error:
        report["failure"] = f"{type(error).__name__}: {error}"[:4096]
        print("Android Dart SDK shell smoke failed: " + report["failure"], file=sys.stderr)
    finally:
        (args.output / "android-runtime-report.json").write_text(
            json.dumps(report, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")
    if report["status"] != "success":
        return 1
    print("Android Dart SDK shell smoke passed; Next UID/signing/16-KiB availability gates remain separate.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
