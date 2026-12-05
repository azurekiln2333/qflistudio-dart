#!/usr/bin/env python3
"""Prepare and verify the standalone Dart Android extension package.

All commands are intended for GitHub-hosted CI. This tool does not build native
code, install dependencies, perform Next's on-device lease checks, or claim an
extension is available. ``finalize`` remains fail-closed until adopted candidate
evidence and immutable SDK acquisition inputs are available.
"""
from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import shutil
import stat
import struct
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO, Iterable
import xml.etree.ElementTree as ET

from android_binary_manifest import (
    BinaryElement, BinaryXmlError, MAX_BINARY_XML_BYTES, TYPE_INT_BOOLEAN,
    TYPE_INT_DEC, TYPE_INT_HEX, TYPE_STRING, parse_binary_xml,
)

ROOT = Path(__file__).resolve().parents[2]
LOCK_PATH = ROOT / "native/dart-sdk/android/packages.lock.json"
CAPABILITY_PATH = ROOT / "toolchain/capabilities.json"
ANDROID_PACKAGE = "com.azurekiln.qfli.dart.toolchain"
PROTOCOL = "qfli-toolchain/1"
SDK_VERSION = "3.13.5"
ABIS = ("arm64-v8a", "x86_64")
MACHINES = {"arm64-v8a": 183, "x86_64": 62}
ABI_LIBRARY_DIR = {abi: Path("lib") / abi for abi in ABIS}
METADATA_PREFIX = "com.azurekiln.qfli.toolchain."
METADATA_KEYS = (
    "protocol", "language", "version", "actions", "commands",
    "assetsVersion", "manifest",
)
MANIFEST_ASSET = "qfli-toolchain/manifest.json"
CAPABILITIES_ASSET = "qfli-toolchain/capabilities.json"
MAX_CAPABILITY_BYTES = 16 * 1024
MAX_MANIFEST_BYTES = 32 * 1024 * 1024
MAX_DATA_BYTES = 2 * 1024 * 1024 * 1024
MAX_DATA_FILES = 100_000
MAX_NATIVE_SIZE = 2 * 1024 * 1024 * 1024
MAX_ELF_HEADER_TABLE = 1024 * 1024
MAX_DYNAMIC_STRING_TABLE = 4 * 1024 * 1024
SDK_PACKAGE_PREFIX = "data/data/com.termux/files/usr/lib/dart-sdk/"
SDK_PLATFORM_ALIAS = "lib/_internal/vm_platform_strong.dill"
SDK_PLATFORM_TARGET = "lib/_internal/vm_platform.dill"
# Sources the pinned SDK ships as executable images. Each one must already be a
# real Android PIE; every other SDK ELF keeps whatever kind its own bytes prove.
SDK_EXECUTABLE_SOURCES = ("bin/dartvm", "bin/dartaotruntime")
SDK_DART_LAUNCHER_SOURCE = "bin/dart"
ANDROID_SYSTEM_LIBRARIES = frozenset({
    "libc.so", "libm.so", "libdl.so", "liblog.so", "libandroid.so",
    "libz.so", "libjnigraphics.so", "libmediandk.so", "libnativewindow.so",
    "libEGL.so", "libGLESv1_CM.so", "libGLESv2.so", "libOpenSLES.so",
    "libaaudio.so", "libvulkan.so", "libcamera2ndk.so", "libsync.so",
})
ANDROID_NS = "http://schemas.android.com/apk/res/android"


class PackageError(Exception):
    """A deterministic input, build-output, or evidence error."""


def fail(message: str) -> None:
    raise PackageError(message)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def require_regular_source(path: Path) -> Path:
    absolute = path.absolute()
    for component in (absolute, *absolute.parents):
        if component.is_symlink():
            fail(f"Source path follows a symlink: {component}")
    if not absolute.is_file() or not stat.S_ISREG(absolute.stat().st_mode):
        fail(f"Source is not a regular file: {absolute}")
    return absolute


def source_directory(path: Path) -> Path:
    absolute = path.absolute()
    for component in (absolute, *absolute.parents):
        if component.is_symlink():
            fail(f"Source directory follows a symlink: {component}")
    if not absolute.is_dir():
        fail(f"Source directory is missing: {absolute}")
    return absolute


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_record(path: Path, **fields: Any) -> dict[str, Any]:
    size = path.stat().st_size
    if not 0 < size <= MAX_NATIVE_SIZE:
        fail(f"Native payload size is outside 1..2 GiB: {path}")
    return {"size": size, "sha256": sha256_file(path), **fields}


def reject_constant(value: str) -> None:
    fail(f"Non-JSON numeric constant is forbidden: {value}")


def reject_float(value: str) -> None:
    fail(f"Floating-point value is forbidden in canonical documents: {value}")


def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            fail(f"Duplicate JSON object key: {key}")
        result[key] = value
    return result


def validate_json_values(value: Any, path: str = "$") -> None:
    if isinstance(value, str):
        if "\x00" in value:
            fail(f"NUL is forbidden in JSON strings: {path}")
        try:
            value.encode("utf-8", errors="strict")
        except UnicodeEncodeError as error:
            fail(f"Invalid Unicode scalar in JSON string: {path}: {error}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            validate_json_values(item, f"{path}[{index}]")
    elif isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                fail(f"JSON object key is not a string: {path}")
            validate_json_values(key, f"{path}.<key>")
            validate_json_values(item, f"{path}.{key}")
    elif value is not None and type(value) not in (int, bool):
        fail(f"Noncanonical JSON value at {path}: {type(value).__name__}")


def parse_json(data: bytes, label: str) -> Any:
    try:
        text = data.decode("utf-8", errors="strict")
        if text.startswith("\ufeff"):
            fail(f"UTF-8 BOM is not allowed: {label}")
        value = json.loads(
            text,
            object_pairs_hook=unique_object,
            parse_float=reject_float,
            parse_constant=reject_constant,
        )
        validate_json_values(value)
        return value
    except PackageError:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as error:
        fail(f"Invalid UTF-8 JSON in {label}: {error}")


def canonical_json(value: Any) -> bytes:
    validate_json_values(value)
    try:
        return json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8", errors="strict")
    except (TypeError, ValueError, UnicodeEncodeError, RecursionError) as error:
        fail(f"Cannot canonicalize JSON: {error}")


def require_object(value: Any, keys: set[str], label: str,
                   optional: set[str] = frozenset()) -> dict[str, Any]:
    if not isinstance(value, dict):
        fail(f"{label} must be an object")
    actual = set(value)
    missing = keys - actual
    extra = actual - keys - optional
    if missing or extra:
        fail(f"{label} keys differ: missing={sorted(missing)}, extra={sorted(extra)}")
    return value


def require_string(value: Any, label: str, pattern: str | None = None,
                   max_bytes: int | None = None) -> str:
    if not isinstance(value, str):
        fail(f"{label} must be a string")
    if pattern is not None and re.fullmatch(pattern, value) is None:
        fail(f"{label} has an invalid value: {value!r}")
    if max_bytes is not None and len(value.encode("utf-8")) > max_bytes:
        fail(f"{label} exceeds {max_bytes} UTF-8 bytes")
    return value


def require_opaque_ascii_token(value: Any, label: str) -> str:
    return require_string(value, label, r"[\x21-\x7e]{1,64}")


def require_sha256(value: Any, label: str) -> str:
    return require_string(value, label, r"[0-9a-f]{64}")


def require_int(value: Any, label: str, minimum: int, maximum: int) -> int:
    if type(value) is not int or not minimum <= value <= maximum:
        fail(f"{label} must be an integer in {minimum}..{maximum}")
    return value


def unique_strings(value: Any, label: str, pattern: str, minimum: int,
                   maximum: int, *, sorted_values: bool = False) -> list[str]:
    if not isinstance(value, list) or not minimum <= len(value) <= maximum:
        fail(f"{label} must contain {minimum}..{maximum} strings")
    result = [require_string(item, f"{label}[{index}]", pattern)
              for index, item in enumerate(value)]
    if len(set(result)) != len(result):
        fail(f"{label} contains duplicates")
    if sorted_values and result != sorted(result):
        fail(f"{label} must be sorted")
    return result


def validate_action(action: Any, languages: list[str], label: str) -> dict[str, Any]:
    required = {"action", "languages", "engine", "mode", "inputs", "outputs"}
    optional = {"analysisLevel", "queryModes", "stdinPolicy",
                "acceptedExtensions", "commands"}
    item = require_object(action, required, label, optional)
    action_name = require_string(item["action"], f"{label}.action",
                                 r"(?:compile|run|analyze|validate|format|query|preview)")
    require_opaque_ascii_token(item["engine"], f"{label}.engine")
    require_string(item["mode"], f"{label}.mode",
                   r"(?:artifact|source-interpreter|vm|native-shared-object|diagnostics|document|project-engine|document-preview)")
    action_languages = unique_strings(item["languages"], f"{label}.languages",
                                      r"[a-z][a-z0-9-]{0,31}", 1, 16)
    if not set(action_languages).issubset(languages):
        fail(f"{label}.languages is not a subset of document languages")
    for field, maximum in (("inputs", 16), ("outputs", 16)):
        unique_strings(item[field], f"{label}.{field}", r"[a-z][a-z0-9-]{0,47}",
                       0 if field == "outputs" else 1, maximum)
    if "analysisLevel" in item:
        require_string(item["analysisLevel"], f"{label}.analysisLevel", r"(?:syntax|semantic)")
    if action_name == "analyze" and "analysisLevel" not in item:
        fail(f"{label}.analysisLevel is required for analyze")
    if action_name == "query":
        if "queryModes" not in item:
            fail(f"{label}.queryModes is required for query")
        unique_strings(item["queryModes"], f"{label}.queryModes",
                       r"(?:statement|script)", 1, 2)
    elif "queryModes" in item:
        fail(f"{label}.queryModes is forbidden for {action_name}")
    if "stdinPolicy" in item:
        require_string(item["stdinPolicy"], f"{label}.stdinPolicy",
                       r"(?:request-only|request-preferred-project-input-file-fallback|project-input-file|none)")
    if "acceptedExtensions" in item:
        unique_strings(item["acceptedExtensions"], f"{label}.acceptedExtensions",
                       r"\.[a-z0-9]+", 1, 32)
    if "commands" in item:
        unique_strings(item["commands"], f"{label}.commands",
                       r"[a-z][a-z0-9+._-]{0,47}", 0, 128)
    return item


def validate_capabilities(value: Any) -> dict[str, Any]:
    document = require_object(value,
                              {"schema", "protocol", "revision", "language", "languages", "platforms"},
                              "capabilities")
    if require_int(document["schema"], "capabilities.schema", 1, 1) != 1:
        fail("Unsupported capability schema")
    if require_string(document["protocol"], "capabilities.protocol") != PROTOCOL:
        fail("Capability protocol differs from frozen contract")
    require_int(document["revision"], "capabilities.revision", 1, 2_147_483_647)
    language = require_string(document["language"], "capabilities.language", r"[a-z][a-z0-9-]{0,31}")
    languages = unique_strings(document["languages"], "capabilities.languages",
                               r"[a-z][a-z0-9-]{0,31}", 1, 16, sorted_values=True)
    if language not in languages:
        fail("Primary language is absent from capabilities.languages")
    platforms = require_object(document["platforms"], {"android", "ohos"}, "capabilities.platforms")
    for platform, profile in platforms.items():
        item = require_object(profile, {"actions", "commands", "delivery", "presentation", "nestedPath"},
                              f"platforms.{platform}")
        if not isinstance(item["actions"], list) or len(item["actions"]) > 7:
            fail(f"platforms.{platform}.actions must contain at most seven descriptors")
        seen_actions: set[str] = set()
        for index, action in enumerate(item["actions"]):
            parsed = validate_action(action, languages, f"platforms.{platform}.actions[{index}]")
            if parsed["action"] in seen_actions:
                fail(f"Duplicate action in {platform}: {parsed['action']}")
            seen_actions.add(parsed["action"])
        if not isinstance(item["commands"], dict) or len(item["commands"]) > 128:
            fail(f"platforms.{platform}.commands must be an object of at most 128 entries")
        for name, command in item["commands"].items():
            require_string(name, f"platforms.{platform}.commands key",
                           r"[a-z][a-z0-9+._-]{0,47}")
            require_object(command, {"file", "kind"}, f"commands.{name}")
            require_string(command["file"], f"commands.{name}.file",
                           r"lib[A-Za-z0-9][A-Za-z0-9+._-]{0,119}\.so")
            if require_string(command["kind"], f"commands.{name}.kind") != "pie":
                fail(f"commands.{name}.kind must be pie")
        require_string(item["delivery"], f"platforms.{platform}.delivery", r"(?:jsonl|final|none)")
        require_string(item["presentation"], f"platforms.{platform}.presentation", r"(?:caller|receiver)")
        if type(item["nestedPath"]) is not bool:
            fail(f"platforms.{platform}.nestedPath must be boolean")

    # Dart revision 1 is intentionally narrower than the general schema:
    # no unproven analyze/format/preview/Kernel-OHOS/command capabilities.
    expected = {
        "schema": 1,
        "protocol": PROTOCOL,
        "revision": document["revision"],
        "language": "dart",
        "languages": ["dart"],
        "platforms": {
            "android": {
                "actions": [
                    {"action": "compile", "languages": ["dart"], "engine": "dart-3.13.5",
                     "mode": "artifact", "inputs": ["source"], "outputs": ["dart-kernel"],
                     "acceptedExtensions": [".dart"], "stdinPolicy": "none", "commands": ["dart"]},
                    {"action": "run", "languages": ["dart"], "engine": "dart-3.13.5",
                     "mode": "vm", "inputs": ["source", "dart-kernel"], "outputs": [],
                     "acceptedExtensions": [".dart", ".dill"], "stdinPolicy": "request-only",
                     "commands": ["dart"]},
                ],
                "commands": {"dart": {"file": "libqfli_dart_command.so", "kind": "pie"}},
                "delivery": "jsonl", "presentation": "caller", "nestedPath": False,
            },
            "ohos": {
                "actions": [
                    {"action": "run", "languages": ["dart"], "engine": "portable-dart",
                     "mode": "source-interpreter", "inputs": ["source"], "outputs": [],
                     "acceptedExtensions": [".dart"], "stdinPolicy": "request-only", "commands": []},
                ],
                "commands": {}, "delivery": "final", "presentation": "receiver", "nestedPath": False,
            },
        },
    }
    if canonical_json(value) != canonical_json(expected):
        fail("Dart capabilities differ from the frozen, source-supported profiles")
    return value


def canonical_path(raw: str, label: str, *, max_bytes: int = 240) -> str:
    require_string(raw, label, max_bytes=max_bytes)
    if not raw or raw.startswith("/") or "\\" in raw or re.match(r"^[A-Za-z]:", raw):
        fail(f"{label} is not a canonical relative path: {raw!r}")
    if any(ord(character) < 32 or ord(character) == 127 for character in raw):
        fail(f"{label} contains a control character")
    pieces = raw.split("/")
    if any(piece in ("", ".", "..") for piece in pieces):
        fail(f"{label} contains an empty, dot, or traversal component: {raw!r}")
    if PurePosixPath(raw).as_posix() != raw:
        fail(f"{label} is not normalized: {raw!r}")
    return raw


def check_path_set(paths: Iterable[str], label: str) -> None:
    ordered = sorted(paths)
    if len(set(ordered)) != len(ordered):
        fail(f"{label} contains duplicate destinations")
    destinations = set(ordered)
    for path in ordered:
        components = path.split("/")
        for index in range(1, len(components)):
            parent = "/".join(components[:index])
            if parent in destinations:
                fail(f"{label} has a file/directory prefix conflict: {parent!r}, {path!r}")


def validate_asset_layout(files: list[dict[str, Any]], links: list[dict[str, Any]]) -> None:
    """Validate every ABI-selected layout, including common entries."""
    destinations: dict[str, list[str]] = {abi: [] for abi in ABIS}
    for item in [*files, *links]:
        abi = require_string(item.get("abi"), "asset inventory ABI", r"(?:arm64-v8a|x86_64|common)")
        path = canonical_path(item.get("path"), "asset destination")
        for selected_abi in ABIS:
            if abi in (selected_abi, "common"):
                destinations[selected_abi].append(path)
    for abi, paths in destinations.items():
        check_path_set(paths, f"selected {abi}+common asset File+Link layout")


def canonicalize_data_archive(source: Path, destination: Path,
                              records: list[dict[str, Any]]) -> None:
    """Keep every staged data byte while fixing ordering, modes and ZIP times."""
    with zipfile.ZipFile(source, "r") as original, zipfile.ZipFile(
        destination, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=9,
        strict_timestamps=True,
    ) as generated:
        for record in sorted(records, key=lambda item: item["path"]):
            info = zipfile.ZipInfo(record["path"], date_time=(1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o600) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            info.file_size = record["size"]
            with original.open(record["path"], "r") as src, generated.open(info, "w") as dst:
                shutil.copyfileobj(src, dst, length=1024 * 1024)
    actual = zip_regular_entries(destination, check_elf=True, require_sorted=True)
    if actual != sorted(records, key=lambda item: item["path"]):
        fail("Canonical data ZIP changed SDK bytes")


def validate_zip_local_header(stream: BinaryIO, info: zipfile.ZipInfo) -> None:
    stream.seek(info.header_offset)
    header = stream.read(30)
    if len(header) != 30:
        fail(f"ZIP local header is truncated: {info.filename}")
    values = struct.unpack("<4s5H3I2H", header)
    signature, _version, flags, method, _time, _date, crc, compressed, decoded, name_size, extra_size = values
    if signature != b"PK\x03\x04" or flags != info.flag_bits or method != info.compress_type:
        fail(f"ZIP local/central flags or compression disagree: {info.filename}")
    raw_name = stream.read(name_size)
    try:
        local_name = raw_name.decode("utf-8" if flags & 0x800 else "cp437")
    except UnicodeDecodeError:
        fail(f"ZIP local name has invalid encoding: {info.filename}")
    if local_name != info.filename or len(stream.read(extra_size)) != extra_size:
        fail(f"ZIP local/central names disagree or extras are truncated: {info.filename}")
    if not flags & 0x8:
        if crc != info.CRC or compressed != info.compress_size or decoded != info.file_size:
            fail(f"ZIP local/central sizes or CRC disagree: {info.filename}")


def zip_regular_entries(archive: Path, *, check_elf: bool,
                        max_files: int = MAX_DATA_FILES,
                        max_bytes: int = MAX_DATA_BYTES,
                        require_sorted: bool = False) -> list[dict[str, Any]]:
    try:
        with zipfile.ZipFile(archive, "r") as package:
            infos = package.infolist()
            if len(infos) > max_files:
                fail(f"ZIP has too many entries: {archive}")
            names: list[str] = []
            total = 0
            records: list[dict[str, Any]] = []
            for info in infos:
                name = canonical_path(info.filename, f"{archive}!{info.filename}")
                names.append(name)
                if info.is_dir() or info.flag_bits & 0x1:
                    fail(f"ZIP contains a directory/encrypted entry instead of a regular file: {name}")
                validate_zip_local_header(package.fp, info)
                if info.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                    fail(f"ZIP uses an unsupported compression method: {name}")
                if info.flag_bits & ~0x080E:
                    fail(f"ZIP uses unsupported encryption/type flags: {name}")
                mode = (info.external_attr >> 16) & 0xFFFF
                file_type = stat.S_IFMT(mode)
                if file_type not in (0, stat.S_IFREG):
                    fail(f"ZIP entry is not a regular file: {name}")
                total += info.file_size
                if info.file_size < 0 or total > max_bytes:
                    fail(f"ZIP decoded data exceeds its limit: {archive}")
                digest = hashlib.sha256()
                first = b""
                actual_size = 0
                with package.open(info, "r") as stream:
                    while True:
                        chunk = stream.read(1024 * 1024)
                        if not chunk:
                            break
                        if len(first) < 4:
                            first += chunk[:4 - len(first)]
                        actual_size += len(chunk)
                        if actual_size > info.file_size or actual_size > max_bytes:
                            fail(f"ZIP entry exceeds its declared or effective size: {name}")
                        digest.update(chunk)
                if actual_size != info.file_size:
                    fail(f"ZIP entry size differs from its central directory: {name}")
                if check_elf and first == b"\x7fELF":
                    fail(f"ELF code is forbidden inside a data archive: {name}")
                records.append({"path": name, "size": actual_size, "sha256": digest.hexdigest()})
            check_path_set(names, f"ZIP {archive}")
            if require_sorted and names != sorted(names):
                fail(f"ZIP entries are not in deterministic path order: {archive}")
            return records
    except (OSError, zipfile.BadZipFile, RuntimeError) as error:
        if isinstance(error, PackageError):
            raise
        fail(f"Cannot inspect ZIP {archive}: {error}")


class ElfReader:
    """Read bounded ELF64 structures without loading whole runtime images."""

    PT_LOAD = 1
    PT_DYNAMIC = 2
    PT_INTERP = 3
    PF_X = 1
    ET_EXEC = 2
    ET_DYN = 3
    DT_NULL = 0
    DT_NEEDED = 1
    DT_STRTAB = 5
    DT_STRSZ = 10
    DT_TEXTREL = 22
    DT_SONAME = 14
    DT_RPATH = 15
    DT_RUNPATH = 29
    DT_FLAGS = 30
    DT_FLAGS_1 = 0x6FFFFFFB
    DF_TEXTREL = 0x4
    DF_1_PIE = 0x08000000

    def __init__(self, path: Path, abi: str):
        self.path = path
        self.abi = abi
        self.size = path.stat().st_size
        if not 64 <= self.size <= MAX_NATIVE_SIZE:
            fail(f"ELF size is outside 64 bytes..2 GiB: {path}")
        self.file: BinaryIO = path.open("rb")
        try:
            self.info = self._inspect()
        finally:
            self.file.close()

    def _read_at(self, offset: int, size: int, label: str) -> bytes:
        if offset < 0 or size < 0 or offset > self.size or size > self.size - offset:
            fail(f"ELF {label} is outside file bounds: {self.path}")
        self.file.seek(offset)
        value = self.file.read(size)
        if len(value) != size:
            fail(f"Short ELF read for {label}: {self.path}")
        return value

    def _inspect(self) -> dict[str, Any]:
        header = self._read_at(0, 64, "header")
        if header[:4] != b"\x7fELF" or header[4:7] != b"\x02\x01\x01":
            fail(f"Native file is not little-endian ELF64: {self.path}")
        fields = struct.unpack("<16sHHIQQQIHHHHHH", header)
        elf_type, machine = fields[1], fields[2]
        entry, phoff, shoff = fields[4], fields[5], fields[6]
        phentsize, phnum = fields[9], fields[10]
        if machine != MACHINES[self.abi]:
            fail(f"ELF machine {machine} does not match {self.abi}: {self.path}")
        if elf_type not in (self.ET_DYN, self.ET_EXEC):
            fail(f"ELF type {elf_type} is not executable/shared payload: {self.path}")
        if fields[3] != 1 or fields[8] != 64:
            fail(f"ELF version/header size is invalid: {self.path}")
        if phentsize != 56 or phnum < 1 or phnum > 4096:
            fail(f"Invalid ELF program-header table: {self.path}")
        table_size = phentsize * phnum
        if table_size > MAX_ELF_HEADER_TABLE:
            fail(f"ELF program-header table exceeds bound: {self.path}")
        raw_headers = self._read_at(phoff, table_size, "program-header table")
        loads: list[dict[str, int]] = []
        dynamic: tuple[int, int] | None = None
        interpreter: str | None = None
        for index in range(phnum):
            values = struct.unpack_from("<IIQQQQQQ", raw_headers, index * phentsize)
            p_type, p_flags, p_offset, p_vaddr, _p_paddr, p_filesz, p_memsz, p_align = values
            if p_offset > self.size or p_filesz > self.size - p_offset:
                fail(f"ELF segment escapes file bounds: {self.path}")
            if p_type == self.PT_LOAD:
                if (p_filesz > p_memsz or p_align < 16_384 or p_align & (p_align - 1)
                        or p_offset % 16_384 != p_vaddr % 16_384
                        or p_offset % p_align != p_vaddr % p_align):
                    fail(f"ELF PT_LOAD is not 16 KiB aligned: {self.path}")
                loads.append({"offset": p_offset, "vaddr": p_vaddr,
                              "filesz": p_filesz, "memsz": p_memsz, "flags": p_flags})
            elif p_type == self.PT_DYNAMIC:
                if dynamic is not None:
                    fail(f"ELF has duplicate PT_DYNAMIC segments: {self.path}")
                dynamic = (p_offset, p_filesz)
            elif p_type == self.PT_INTERP:
                if interpreter is not None or p_filesz > 256:
                    fail(f"ELF has invalid PT_INTERP: {self.path}")
                raw = self._read_at(p_offset, p_filesz, "interpreter")
                if not raw.endswith(b"\0") or raw.count(b"\0") != 1:
                    fail(f"ELF interpreter string is malformed: {self.path}")
                try:
                    interpreter = raw[:-1].decode("ascii")
                except UnicodeDecodeError:
                    fail(f"ELF interpreter is not ASCII: {self.path}")
        if not loads:
            fail(f"ELF has no PT_LOAD segment: {self.path}")
        flags: dict[int, int] = {}
        strings: bytes | None = None
        needed_offsets: list[int] = []
        soname_offset: int | None = None
        has_textrel = False
        if dynamic is not None:
            dyn_offset, dyn_size = dynamic
            if dyn_size == 0 or dyn_size % 16 != 0 or dyn_size > MAX_ELF_HEADER_TABLE:
                fail(f"ELF dynamic table has invalid size: {self.path}")
            dynamic_bytes = self._read_at(dyn_offset, dyn_size, "dynamic table")
            entries: list[tuple[int, int]] = []
            for offset in range(0, dyn_size, 16):
                tag, value = struct.unpack_from("<qQ", dynamic_bytes, offset)
                if tag == self.DT_NULL:
                    break
                entries.append((tag, value))
            else:
                fail(f"ELF dynamic table lacks DT_NULL: {self.path}")
            singleton_tags = {self.DT_STRTAB, self.DT_STRSZ, self.DT_FLAGS, self.DT_FLAGS_1}
            for tag in singleton_tags:
                if sum(1 for candidate, _ in entries if candidate == tag) > 1:
                    fail(f"ELF has duplicate singleton dynamic tag: {tag}: {self.path}")
            strtab_address = next((v for t, v in entries if t == self.DT_STRTAB), None)
            strtab_size = next((v for t, v in entries if t == self.DT_STRSZ), None)
            if strtab_address is not None or strtab_size is not None:
                if strtab_address is None or strtab_size is None or not 0 < strtab_size <= MAX_DYNAMIC_STRING_TABLE:
                    fail(f"ELF dynamic string table has invalid bounds: {self.path}")
                strtab_offset = None
                for load in loads:
                    start = load["vaddr"]
                    end = start + load["filesz"]
                    if start <= strtab_address < end and strtab_size <= end - strtab_address:
                        strtab_offset = load["offset"] + strtab_address - start
                        break
                if strtab_offset is None:
                    fail(f"ELF dynamic string table is outside PT_LOAD: {self.path}")
                strings = self._read_at(strtab_offset, strtab_size, "dynamic string table")
            for tag, value in entries:
                if tag == self.DT_NEEDED:
                    needed_offsets.append(value)
                elif tag == self.DT_SONAME:
                    if soname_offset is not None:
                        fail(f"ELF has duplicate DT_SONAME: {self.path}")
                    soname_offset = value
                elif tag in (self.DT_RPATH, self.DT_RUNPATH):
                    fail(f"ELF RPATH/RUNPATH is forbidden: {self.path}")
                elif tag == self.DT_TEXTREL:
                    has_textrel = True
                elif tag == self.DT_FLAGS and value & self.DF_TEXTREL:
                    has_textrel = True
                elif tag == self.DT_FLAGS_1:
                    flags[tag] = value
        elif elf_type == self.ET_DYN:
            # VM image ELF can be data rather than a dynamic-loader library.
            # It remains installed-native payload and is never a command.
            pass
        if has_textrel:
            fail(f"ELF has text relocations: {self.path}")
        needed: list[str] = []
        soname = None
        if needed_offsets or soname_offset is not None:
            if strings is None:
                fail(f"ELF references strings without DT_STRTAB: {self.path}")
            for offset in needed_offsets:
                needed.append(self._dynamic_string(strings, offset, "DT_NEEDED"))
            if soname_offset is not None:
                soname = self._dynamic_string(strings, soname_offset, "DT_SONAME")
        executable_entry = any(
            load["flags"] & self.PF_X and load["vaddr"] <= entry < load["vaddr"] + load["filesz"]
            for load in loads
        )
        # Android's loader accepts executable ET_DYN images without DF_1_PIE.
        # The pinned SDK uses DT_FLAGS_1=NOW only; validate executable structure
        # instead of requiring that optional marker. A marker alone is never proof.
        is_pie = (
            elf_type == self.ET_DYN and entry != 0 and executable_entry
            and interpreter == "/system/bin/linker64"
        )
        if interpreter is not None and not is_pie:
            fail(f"ELF interpreter is present without a valid Android PIE entry: {self.path}")
        if not is_pie and (entry != 0 or flags.get(self.DT_FLAGS_1, 0) & self.DF_1_PIE):
            fail(f"ELF claims executable entry/PIE flags without a valid Android PIE: {self.path}")
        if elf_type == self.ET_EXEC:
            fail(f"ET_EXEC is not accepted; Android payloads must use PIE/shared ELF: {self.path}")
        kind = "pie" if is_pie else "shared" if soname is not None else "data"
        return {"kind": kind, "machine": machine, "entry": entry,
                "interpreter": interpreter, "needed": needed, "soname": soname,
                "loadSegments": len(loads)}

    @staticmethod
    def _dynamic_string(strings: bytes, offset: int, label: str) -> str:
        if offset < 0 or offset >= len(strings):
            fail(f"ELF {label} offset is outside DT_STRTAB")
        end = strings.find(b"\0", offset)
        if end < 0:
            fail(f"ELF {label} is not NUL terminated")
        try:
            value = strings[offset:end].decode("ascii")
        except UnicodeDecodeError:
            fail(f"ELF {label} is not ASCII")
        if not value or "/" in value or "\\" in value:
            fail(f"ELF {label} is not a library basename")
        return value


def inspect_elf(path: Path, abi: str) -> dict[str, Any]:
    return ElfReader(path, abi).info


def sdk_library_name(source_path: str) -> str:
    """Copy stage.ps1's single naming formula for a staged SDK ELF source."""
    if source_path == "bin/dartvm":
        return "libqfli_dartvm.so"
    return "libqfli_dart_" + re.sub(r"[^A-Za-z0-9_]", "_", source_path) + ".so"


def validate_native_set(records: list[dict[str, Any]], roots: dict[str, Path]) -> None:
    if not isinstance(records, list):
        fail("NativeFile inventory must be an array")
    for index, item in enumerate(records):
        if not isinstance(item, dict):
            fail(f"NativeFile inventory item {index} must be an object")
    if records != sorted(records, key=lambda item: (item.get("abi", ""), item.get("file", ""))):
        fail("NativeFile inventory must be a canonically ordered array")
    by_abi: dict[str, dict[str, dict[str, Any]]] = {abi: {} for abi in ABIS}
    for record in records:
        require_object(record, {"file", "abi", "kind", "size", "sha256"}, "NativeFile")
        abi = require_string(record["abi"], "NativeFile.abi", r"(?:arm64-v8a|x86_64)")
        require_string(record["file"], "NativeFile.file", r"lib[A-Za-z0-9][A-Za-z0-9+._-]{0,119}\.so")
        require_string(record["kind"], "NativeFile.kind", r"(?:pie|shared|data)")
        require_int(record["size"], "NativeFile.size", 1, MAX_NATIVE_SIZE)
        require_string(record["sha256"], "NativeFile.sha256", r"[0-9a-f]{64}")
        if record["file"] in by_abi[abi]:
            fail(f"Duplicate NativeFile (abi,file): {abi}/{record['file']}")
        by_abi[abi][record["file"]] = record
    for abi, inventory in by_abi.items():
        if not inventory:
            fail(f"Universal manifest has no native inventory for {abi}")
        native_root = source_directory(roots[abi])
        for record in inventory.values():
            final_file = native_root / record["file"]
            if not final_file.is_file() or final_file.is_symlink():
                fail(f"NativeFile is missing, linked, or nonregular: {final_file}")
            if final_file.stat().st_size != record["size"] or sha256_file(final_file) != record["sha256"]:
                fail(f"NativeFile bytes differ from inventory: {final_file}")
            info = inspect_elf(final_file, abi)
            if info["kind"] != record["kind"]:
                fail(f"ELF kind differs from inventory for {abi}/{record['file']}: {info['kind']} vs {record['kind']}")
            if record["kind"] == "pie" and info["interpreter"] != "/system/bin/linker64":
                fail(f"PIE has the wrong Android interpreter: {abi}/{record['file']}")
            if record["file"] in ("libqfli_toolchain.so", "libqfli_dart_command.so"):
                if record["kind"] != "pie":
                    fail(f"Required adapter is not an executable PIE: {abi}/{record['file']}")
                if not set(info["needed"]).issubset({"libc.so", "libm.so", "libdl.so"}):
                    fail(f"Adapter has an unexpected non-static dependency: {abi}/{record['file']}")
            for needed in info["needed"]:
                target = inventory.get(needed)
                if target is not None:
                    if target["kind"] != "shared":
                        fail(f"DT_NEEDED does not resolve to a shared object: {abi}/{record['file']} -> {needed}")
                elif needed not in ANDROID_SYSTEM_LIBRARIES:
                    fail(f"Unresolved/non-platform DT_NEEDED: {abi}/{record['file']} -> {needed}")
        for required in ("libqfli_toolchain.so", "libqfli_dart_command.so"):
            target = inventory.get(required)
            if target is None or target["kind"] != "pie":
                fail(f"Required Android executable is not PIE in {abi}: {required}")
        # Classification follows the SDK source, never the staged basename:
        # stage.ps1 renames every SDK ELF, including executable images.
        for source_path in SDK_EXECUTABLE_SOURCES:
            name = sdk_library_name(source_path)
            target = inventory.get(name)
            if target is None or target["kind"] != "pie":
                fail(f"Known Android SDK executable source is not PIE in {abi}: {source_path} -> {name}")


def locked_sdk_inputs(lock_path: Path, packages: dict[str, Path]) -> tuple[dict[str, Any], dict[str, str]]:
    data = lock_path.read_bytes()
    lock = parse_json(data, str(lock_path))
    require_object(lock, {"version", "sdkVersion", "archiveProvenance", "recipeCommit",
                          "sourceSha256", "packages"}, "Android SDK lock")
    if require_int(lock["version"], "Android SDK lock version", 1, 1) != 1 or lock["sdkVersion"] != SDK_VERSION:
        fail("Android SDK lock is not the frozen Dart 3.13.5 input")
    provenance = require_object(lock["archiveProvenance"],
                                {"repository", "runId", "commit", "originalMirror"},
                                "Android SDK archive provenance")
    require_string(provenance["repository"], "SDK archive provenance repository",
                   r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+")
    require_int(provenance["runId"], "SDK source run ID", 1, 9_007_199_254_740_991)
    require_string(provenance["commit"], "SDK source commit", r"[0-9a-f]{40}")
    require_string(provenance["originalMirror"], "SDK original mirror", r"https://[^@\s]+")
    require_string(lock["recipeCommit"], "SDK recipe commit", r"[0-9a-f]{40}")
    require_sha256(lock["sourceSha256"], "SDK source archive SHA-256")
    package_inventory = lock["packages"]
    require_object(package_inventory, set(ABIS), "Android SDK locked packages")
    if set(packages) != set(ABIS):
        fail("Exactly one locked SDK package is required for each ABI")
    digests: dict[str, str] = {}
    for abi in ABIS:
        package = packages[abi]
        expected = package_inventory[abi]
        require_object(expected, {"filename", "url", "sourceArtifactId", "size", "sha256"}, f"lock.packages.{abi}")
        require_string(expected["filename"], f"lock.packages.{abi}.filename",
                       rf"pool/main/d/dart/dart_{re.escape(SDK_VERSION)}_(?:aarch64|x86_64)\.deb")
        expected_arch = "aarch64" if abi == "arm64-v8a" else "x86_64"
        if expected["filename"] != f"pool/main/d/dart/dart_{SDK_VERSION}_{expected_arch}.deb":
            fail(f"Locked SDK package filename does not match {abi}")
        require_string(expected["url"], f"lock.packages.{abi}.url", r"https://[^@\s]+")
        require_int(expected["sourceArtifactId"], f"lock.packages.{abi}.sourceArtifactId",
                    1, 9_007_199_254_740_991)
        require_int(expected["size"], f"lock.packages.{abi}.size", 1, MAX_NATIVE_SIZE)
        require_sha256(expected["sha256"], f"lock.packages.{abi}.sha256")
        actual_size = package.stat().st_size
        actual_hash = sha256_file(package)
        if actual_size != expected["size"] or actual_hash != expected["sha256"]:
            fail(f"SDK .deb does not match the locked {abi} package size/SHA-256")
        digests[abi] = actual_hash
    return lock, digests


def inspect_sdk_package(package: Path) -> dict[str, dict[str, Any]]:
    """Inventory the locked .deb's SDK with exactly prepare_sdk.sh's alias fix.

    The sole approved SDK link is vm_platform_strong.dill. The export script
    replaces its old absolute Termux target, then dereferences it. No other
    symlink, hard link, device, FIFO or socket can become a staging input.
    ``.sym`` files are omitted exactly as stage.ps1 omits them.
    """
    command = ["dpkg-deb", "--fsys-tarfile", str(package)]
    with tempfile.TemporaryFile() as stderr:
        process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=stderr)
        assert process.stdout is not None
        records: dict[str, dict[str, Any]] = {}
        seen: set[str] = set()
        alias_seen = False
        total = 0
        try:
            with tarfile.open(fileobj=process.stdout, mode="r|") as archive:
                for member in archive:
                    name = member.name
                    if name.startswith("./"):
                        name = name[2:]
                    if name == SDK_PACKAGE_PREFIX.rstrip("/") and member.isdir():
                        continue
                    if not name.startswith(SDK_PACKAGE_PREFIX):
                        continue
                    relative = canonical_path(name[len(SDK_PACKAGE_PREFIX):].rstrip("/"),
                                              "locked SDK package path")
                    if relative in seen:
                        fail(f"Locked SDK package repeats a source path: {relative}")
                    seen.add(relative)
                    if member.isdir():
                        continue
                    if relative.endswith(".sym"):
                        if not member.isreg():
                            fail(f"Omitted SDK .sym input is not regular: {relative}")
                        continue
                    if relative == SDK_PLATFORM_ALIAS and member.issym():
                        permitted_targets = {
                            "vm_platform.dill",
                            "/" + SDK_PACKAGE_PREFIX + SDK_PLATFORM_TARGET,
                        }
                        if member.linkname not in permitted_targets:
                            fail(f"Pinned SDK platform alias has an unapproved target: {member.linkname!r}")
                        alias_seen = True
                        continue
                    if not member.isreg():
                        fail(f"Locked SDK source is a nonregular/unapproved link: {relative}")
                    if member.size < 0 or member.size > MAX_NATIVE_SIZE:
                        fail(f"Locked SDK file exceeds 2 GiB: {relative}")
                    source = archive.extractfile(member)
                    if source is None:
                        fail(f"Cannot read locked SDK source: {relative}")
                    digest = hashlib.sha256()
                    actual = 0
                    first = b""
                    with source:
                        for chunk in iter(lambda: source.read(1024 * 1024), b""):
                            if len(first) < 4:
                                first += chunk[:4 - len(first)]
                            actual += len(chunk)
                            total += len(chunk)
                            if actual > member.size or total > 4 * MAX_DATA_BYTES:
                                fail("Locked SDK expansion exceeds its declared/bounded size")
                            digest.update(chunk)
                    if actual != member.size:
                        fail(f"Locked SDK source size differs from tar metadata: {relative}")
                    records[relative] = {"size": actual, "sha256": digest.hexdigest(),
                                         "elf": first == b"\x7fELF"}
                # Consume padding so dpkg-deb cannot be left blocked on its pipe.
                while process.stdout.read(1024 * 1024):
                    pass
            result = process.wait()
            if result != 0:
                stderr.seek(0)
                fail(f"Cannot inventory locked SDK package: {stderr.read(4096).decode('utf-8', errors='replace')}")
        except BaseException:
            process.kill()
            process.wait()
            raise
        finally:
            process.stdout.close()
    if SDK_PLATFORM_TARGET not in records:
        fail("Locked SDK lacks the regular vm_platform.dill alias target")
    if alias_seen:
        records[SDK_PLATFORM_ALIAS] = dict(records[SDK_PLATFORM_TARGET])
    elif SDK_PLATFORM_ALIAS in records:
        # prepare_sdk.sh repairs the alias regardless of the original member.
        records[SDK_PLATFORM_ALIAS] = dict(records[SDK_PLATFORM_TARGET])
    else:
        fail("Locked SDK omits the expected vm_platform_strong.dill alias")
    check_path_set(records, "locked SDK exported file inventory")
    for required in ("bin/dartvm", "bin/dart", "bin/dartaotruntime", "lib/core/core.dart",
                     SDK_PLATFORM_TARGET, "LICENSE", "version"):
        if required not in records:
            fail(f"Locked SDK inventory lacks required source: {required}")
    return records


def verify_sdk_stage_sources(package_records: dict[str, dict[str, Any]],
                              stage: dict[str, Any], entries: list[dict[str, Any]],
                              native_root: Path, abi: str) -> None:
    native_sources = {item["path"]: item["library"] for item in stage["libraries"]}
    data_sources = {item["path"]: item for item in entries}
    if len(native_sources) != len(stage["libraries"]) or len(data_sources) != len(entries):
        fail(f"Staged SDK has duplicate source paths: {abi}")
    staged_sources = set(native_sources) | set(data_sources)
    if set(native_sources) & set(data_sources):
        fail(f"Staged SDK source is both native and data: {abi}")
    if staged_sources != set(package_records):
        fail(f"Staged SDK differs from locked package exports for {abi}: "
             f"missing={sorted(set(package_records)-staged_sources)}, "
             f"extra={sorted(staged_sources-set(package_records))}")
    for source_path, expected in package_records.items():
        if expected["elf"]:
            native_name = native_sources.get(source_path)
            if native_name is None:
                fail(f"Locked SDK ELF was placed in private data instead of installed native files: {source_path}")
            actual_path = native_root / native_name
            actual = {"size": actual_path.stat().st_size, "sha256": sha256_file(actual_path)}
        else:
            if source_path not in data_sources:
                fail(f"Locked non-ELF SDK source is missing from data: {source_path}")
            actual = data_sources[source_path]
        if actual["size"] != expected["size"] or actual["sha256"] != expected["sha256"]:
            fail(f"Staged SDK bytes differ from the locked package: {abi}/{source_path}")


def parse_abi_package(value: str) -> tuple[str, Path]:
    abi, separator, raw = value.partition("=")
    if not separator or abi not in ABIS or not raw:
        fail(f"SDK package must use ABI=PATH: {value!r}")
    return abi, require_regular_source(Path(raw))


def load_sdk_stage(sdk_stage: Path, native_stage: Path, abi: str) -> tuple[dict[str, Any], Path, list[dict[str, Any]], dict[str, Path]]:
    stage_manifest_path = sdk_stage / "assets" / f"dart-sdk-{abi}.json"
    data_zip = sdk_stage / "assets" / f"dart-sdk-{abi}.zip"
    require_regular_source(stage_manifest_path)
    require_regular_source(data_zip)
    stage = parse_json(stage_manifest_path.read_bytes(), str(stage_manifest_path))
    require_object(stage, {"version", "id", "sdkVersion", "libraries"}, f"SDK stage {abi}")
    if require_int(stage["version"], f"SDK stage {abi}.version", 1, 1) != 1 or stage["sdkVersion"] != SDK_VERSION:
        fail(f"SDK stage version differs from locked Dart {SDK_VERSION}: {abi}")
    # stage.ps1 serializes with Sort-Object, whose order depends on the host
    # culture. The stage ID is therefore an opaque producer identifier here:
    # its format is checked, and exact package/stage byte identity is proven by
    # verify_sdk_stage_sources instead of by re-deriving the digest locally.
    require_string(stage["id"], f"SDK stage {abi}.id", rf"android-{re.escape(abi)}-[0-9a-f]{{64}}")
    if not isinstance(stage["libraries"], list):
        fail(f"SDK stage library inventory is malformed: {abi}")
    native_root = source_directory(native_stage / "jniLibs" / abi)
    sdk_libraries: dict[str, str] = {}
    sdk_sources: set[str] = set()
    for index, item in enumerate(stage["libraries"]):
        library = require_object(item, {"path", "library"}, f"SDK stage {abi}.libraries[{index}]")
        source = canonical_path(library["path"], f"SDK source path {abi}")
        name = require_string(library["library"], f"SDK library {abi}",
                              r"lib[A-Za-z0-9][A-Za-z0-9+._-]{0,119}\.so")
        if source in sdk_sources or name in sdk_libraries:
            fail(f"SDK stage has duplicate source/library names: {abi}")
        if name != sdk_library_name(source):
            fail(f"SDK stage library name does not follow stage.ps1: {abi}/{source} -> {name}")
        sdk_sources.add(source)
        sdk_libraries[name] = source
        if not (native_root / name).is_file() or (native_root / name).is_symlink():
            fail(f"Staged SDK native file is missing or is a symlink: {abi}/{name}")
    data_entries = zip_regular_entries(data_zip, check_elf=True)
    all_files = sdk_sources | {entry["path"] for entry in data_entries}
    if len(all_files) != len(sdk_sources) + len(data_entries):
        fail(f"SDK stage maps a source path as both native and data: {abi}")
    actual_names: set[str] = set()
    for path in native_root.iterdir():
        if path.is_symlink() or not path.is_file():
            fail(f"Native staging contains a linked/nonregular entry: {path}")
        actual_names.add(path.name)
    expected_names = set(sdk_libraries) | {"libqfli_toolchain.so", "libqfli_dart_command.so"}
    if actual_names != expected_names:
        fail(f"SDK/native staging inventory differs for {abi}: missing={sorted(expected_names-actual_names)}, extra={sorted(actual_names-expected_names)}")
    for required_source in SDK_EXECUTABLE_SOURCES:
        if required_source not in sdk_sources:
            fail(f"Pinned SDK stage omits required executable source {required_source}: {abi}")
    return stage, data_zip, data_entries, {name: native_root / name for name in sdk_libraries}


def add_asset_file_records(archive_id: str, entries: list[dict[str, Any]], abi: str) -> list[dict[str, Any]]:
    return [{
        "path": f"dart-sdk/{entry['path']}",
        "size": entry["size"],
        "sha256": entry["sha256"],
        "abi": abi,
        "source": {"archive": archive_id, "entry": entry["path"]},
    } for entry in entries]


def limits_for_sdk(entries_by_abi: dict[str, list[dict[str, Any]]]) -> dict[str, int]:
    totals = {abi: sum(item["size"] for item in entries) for abi, entries in entries_by_abi.items()}
    counts = {abi: len(entries) for abi, entries in entries_by_abi.items()}
    asset_bytes = max(totals.values())
    asset_files = max(counts.values())
    if asset_bytes > MAX_DATA_BYTES or asset_files > MAX_DATA_FILES:
        fail("Pinned Dart SDK data exceeds frozen asset limits")
    return {
        "assetBytes": asset_bytes,
        "assetFiles": asset_files,
        "stdinBytes": 1_048_576,
        "argvCount": 64,
        "argvBytes": 16_384,
        "timeoutMs": 120_000,
        "eventLineBytes": 65_536,
        "retainedOutputBytes": 131_072,
        "artifactBytes": 33_554_432,
        "artifactFiles": 64,
    }


def xml_escape_attribute(value: str) -> str:
    return html.escape(value, quote=True)


def write_manifest_template(path: Path, version: str, version_code: int,
                            capabilities: dict[str, Any], assets_version: str) -> None:
    android = capabilities["platforms"]["android"]
    actions = canonical_json([descriptor["action"] for descriptor in android["actions"]]).decode("utf-8")
    commands = canonical_json({name: descriptor["file"] for name, descriptor in android["commands"].items()}).decode("utf-8")
    values = {
        "protocol": PROTOCOL,
        "language": "dart",
        "version": version,
        "actions": actions,
        "commands": commands,
        "assetsVersion": assets_version,
        "manifest": MANIFEST_ASSET,
    }
    metadata = "\n".join(
        f'        <meta-data android:name="{METADATA_PREFIX}{key}" android:value="{xml_escape_attribute(values[key])}" />'
        for key in METADATA_KEYS
    )
    content = f'''<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="{ANDROID_NS}"
    android:versionCode="{version_code}"
    android:versionName="{xml_escape_attribute(version)}">
    <application
        android:allowBackup="false"
        android:extractNativeLibs="true"
        android:hasCode="false"
        android:label="Dart Toolchain"
        android:supportsRtl="true">
{metadata}
    </application>
</manifest>
'''
    path.write_text(content, encoding="utf-8", newline="\n")


def parse_android_version_code(raw: Any) -> int:
    if type(raw) is int:
        if not 1 <= raw <= 2_147_483_647:
            fail("Android version code must be a positive signed 32-bit integer")
        return raw
    value = require_string(raw, "Android version code", r"[1-9][0-9]{0,9}")
    code = int(value)
    if code > 2_147_483_647:
        fail("Android version code exceeds the positive signed 32-bit range")
    return code


def load_capability_inputs(source: Path, canonical: Path, digest: Path) -> tuple[dict[str, Any], bytes, str]:
    source_path = require_regular_source(source)
    canonical_path = require_regular_source(canonical)
    digest_path = require_regular_source(digest)
    raw_capabilities = source_path.read_bytes()
    if len(raw_capabilities) > MAX_CAPABILITY_BYTES:
        fail("Canonical capability document exceeds 16 KiB")
    capabilities = validate_capabilities(parse_json(raw_capabilities, str(source_path)))
    core_capability = canonical_path.read_bytes()
    if len(core_capability) > MAX_CAPABILITY_BYTES:
        fail("Core canonical capability document exceeds 16 KiB")
    if core_capability != canonical_json(capabilities):
        fail("Core capability bytes differ from the validated source canonical JSON")
    raw_digest = digest_path.read_bytes()
    if re.fullmatch(rb"[0-9a-f]{64}", raw_digest) is None:
        fail("Core capability digest must be exactly 64 lowercase ASCII hexadecimal bytes")
    capability_hash = raw_digest.decode("ascii")
    if capability_hash != sha256_bytes(core_capability):
        fail("Core capability digest does not match canonical bytes")
    return capabilities, core_capability, capability_hash


def prepare(args: argparse.Namespace) -> None:
    sdk_stage = source_directory(Path(args.sdk_stage))
    native_stage = source_directory(Path(args.native_stage))
    output = Path(args.output).resolve()
    if output.exists():
        fail(f"Prepared output must not already exist: {output}")
    if not sdk_stage.is_dir() or not native_stage.is_dir():
        fail("SDK stage and native install prefix must be directories")
    version = require_string(args.version, "toolchain version", r"[0-9][A-Za-z0-9._-]{0,63}")
    version_code = parse_android_version_code(args.version_code)
    package_map: dict[str, Path] = {}
    for raw in args.sdk_package:
        abi, package = parse_abi_package(raw)
        if abi in package_map:
            fail(f"Duplicate SDK package input for {abi}")
        package_map[abi] = package
    tracked_lock = require_regular_source(LOCK_PATH)
    lock_path = require_regular_source(Path(args.lock))
    tracked_lock_bytes = tracked_lock.read_bytes()
    if lock_path.read_bytes() != tracked_lock_bytes:
        fail("Android SDK lock override must be byte-identical to the tracked lock")
    lock, package_hashes = locked_sdk_inputs(lock_path, package_map)
    capabilities, canonical_capability, capability_hash = load_capability_inputs(
        Path(args.capabilities), Path(args.canonical_capabilities), Path(args.capability_digest))
    assets_version = f"dart-sdk-{SDK_VERSION}-r{capabilities['revision']}"

    # Native and SDK inputs must be regular and cannot be followed through links.
    for root_path in (sdk_stage, native_stage):
        if root_path.is_symlink():
            fail(f"Staging root is a symlink: {root_path}")
    generated_assets = output / "assets" / "qfli-toolchain"
    generated_native = output / "jniLibs"
    generated_assets.mkdir(parents=True)

    # Validate every SDK archive and locked-package source before inventorying.
    stage_data: dict[str, tuple[dict[str, Any], Path, list[dict[str, Any]], dict[str, Path]]] = {}
    native_records: list[dict[str, Any]] = []
    sdk_elf_paths: dict[str, dict[str, str]] = {abi: {} for abi in ABIS}
    sdk_data_records: dict[str, list[dict[str, Any]]] = {}
    native_roots = {abi: native_stage / "jniLibs" / abi for abi in ABIS}
    for abi in ABIS:
        stage, data_zip, data_entries, sdk_files = load_sdk_stage(sdk_stage, native_stage, abi)
        stage_data[abi] = (stage, data_zip, data_entries, sdk_files)
        sdk_data_records[abi] = data_entries
        verify_sdk_stage_sources(inspect_sdk_package(package_map[abi]), stage,
                                 data_entries, native_roots[abi], abi)
        for name, source_path in sdk_files.items():
            source = next(item["path"] for item in stage["libraries"] if item["library"] == name)
            info = inspect_elf(source_path, abi)
            if source in SDK_EXECUTABLE_SOURCES and info["kind"] != "pie":
                fail(f"Pinned Dart SDK executable must be a valid PIE: {abi}/{source} -> {name}")
            sdk_elf_paths[abi][source] = name
        final_native_root = generated_native / abi
        final_native_root.mkdir(parents=True)
        for name, source in sdk_files.items():
            shutil.copyfile(source, final_native_root / name)
        for name in ("libqfli_toolchain.so", "libqfli_dart_command.so"):
            source = native_roots[abi] / name
            if not source.is_file() or source.is_symlink():
                fail(f"Native install prefix omits p2 output: {abi}/{name}")
            destination = final_native_root / name
            shutil.copyfile(source, destination)
            strip_tool = Path(args.strip_tool).resolve(strict=True)
            subprocess.run([str(strip_tool), "--strip-unneeded", str(destination)], check=True)
            info = inspect_elf(destination, abi)
            if info["kind"] != "pie":
                fail(f"p2 adapter is not a true Android PIE after strip: {abi}/{name}")
        for path in sorted((final_native_root / name for name in
                            [*sdk_elf_paths[abi].values(), "libqfli_toolchain.so", "libqfli_dart_command.so"]),
                           key=lambda item: item.name):
            source_name = path.name
            if source_name == "libqfli_toolchain.so":
                kind = "pie"
            elif source_name == "libqfli_dart_command.so":
                kind = "pie"
            else:
                source_path = next(item for item, library in sdk_elf_paths[abi].items() if library == source_name)
                kind = inspect_elf(path, abi)["kind"]
                if source_path in SDK_EXECUTABLE_SOURCES and kind != "pie":
                    fail(f"Dart SDK executable source is not a PIE: {abi}/{source_path}")
            native_records.append({"file": source_name, "abi": abi, "kind": kind,
                                   **file_record(path)})

    # Verify dependency closure and command identities using the exact stripped bytes.
    if not 1 <= len(native_records) <= 4096:
        fail("Native inventory exceeds the frozen 1..4096 record bound")
    validate_native_set(native_records, {abi: generated_native / abi for abi in ABIS})
    limits = limits_for_sdk(sdk_data_records)
    for abi in ABIS:
        stage, source_zip, entries, sdk_files = stage_data[abi]
        target_zip = generated_assets / "data" / f"dart-sdk-{abi}.zip"
        target_zip.parent.mkdir(parents=True, exist_ok=True)
        canonicalize_data_archive(source_zip, target_zip, entries)

    archives: list[dict[str, Any]] = []
    asset_files: list[dict[str, Any]] = []
    links: list[dict[str, Any]] = []
    for abi in ABIS:
        stage, source_zip, entries, sdk_files = stage_data[abi]
        archive_id = f"dart-sdk-{abi}"
        archive_path = generated_assets / "data" / f"dart-sdk-{abi}.zip"
        relative_asset = f"qfli-toolchain/data/dart-sdk-{abi}.zip"
        archives.append({"id": archive_id, "assetPath": relative_asset, "abi": abi,
                         **file_record(archive_path)})
        asset_files.extend(add_asset_file_records(archive_id, entries, abi))
        for source, native_name in sdk_elf_paths[abi].items():
            links.append({"path": f"dart-sdk/{source}", "nativeFile": native_name, "abi": abi})
    validate_asset_layout(asset_files, links)
    if len(links) > 4096 or len(asset_files) > MAX_DATA_FILES:
        fail("Installed asset file/link inventory exceeds frozen limits")
    manifest = {
        "schema": 1,
        "platform": "android",
        "packageName": ANDROID_PACKAGE,
        "languages": capabilities["languages"],
        "toolchainVersion": version,
        "capabilities": capabilities,
        "actions": [item["action"] for item in capabilities["platforms"]["android"]["actions"]],
        "commands": {name: item["file"] for name, item in capabilities["platforms"]["android"]["commands"].items()},
        "driver": {"file": "libqfli_toolchain.so", "kind": "pie"},
        "nativeFiles": sorted(native_records, key=lambda item: (item["abi"], item["file"])),
        "assets": {"version": assets_version, "archives": archives,
                   "files": sorted(asset_files, key=lambda item: (item["abi"], item["path"])),
                   "links": sorted(links, key=lambda item: (item["abi"], item["path"]))},
        "limits": limits,
    }
    manifest_bytes = canonical_json(manifest)
    if len(manifest_bytes) > MAX_MANIFEST_BYTES:
        fail("Installed manifest exceeds 32 MiB")
    (generated_assets / "manifest.json").write_bytes(manifest_bytes)
    (generated_assets / "capabilities.json").write_bytes(canonical_capability)
    write_manifest_template(output / "AndroidManifest.xml", version, version_code,
                            capabilities, assets_version)
    package_lock_digest = sha256_bytes(tracked_lock_bytes)
    prepared = {
        "schema": 1,
        "applicationId": ANDROID_PACKAGE,
        "toolchainVersion": version,
        "longVersionCode": str(version_code),
        "abis": list(ABIS),
        "capabilitySha256": capability_hash,
        "manifestSha256": sha256_bytes(manifest_bytes),
        "sdkLockSha256": package_lock_digest,
        "sdkLock": lock,
        "sdkPackages": {abi: {"sha256": package_hashes[abi], "size": package_map[abi].stat().st_size,
                               "stageId": stage_data[abi][0]["id"],
                               "stageManifestSha256": sha256_file(sdk_stage / "assets" / f"dart-sdk-{abi}.json"),
                               "dataArchiveSha256": sha256_file(stage_data[abi][1])}
                        for abi in ABIS},
        "nativeFiles": manifest["nativeFiles"],
        "capabilities": capabilities,
    }
    (output / "toolchain-prepared.json").write_bytes(canonical_json(prepared))
    print(f"Prepared universal Dart toolchain input: {output}")


def command_output(command: list[str]) -> str:
    try:
        completed = subprocess.run(command, check=True, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, text=True, encoding="utf-8")
    except (OSError, subprocess.CalledProcessError) as error:
        detail = getattr(error, "stderr", b"")
        if isinstance(detail, bytes):
            detail = detail.decode("utf-8", errors="replace")
        fail(f"Hosted Android inspection command failed: {' '.join(command)}\n{detail}")
    return completed.stdout


def compiled_manifest_element(node: BinaryElement) -> ET.Element:
    # Android reads compiled types/resource IDs, not the printer's raw spelling.
    known_attributes = {
        "name": (0x01010003, (TYPE_STRING,)),
        "value": (0x01010024, (TYPE_STRING,)),
        "resource": (0x01010025, ()),
        "hasCode": (0x0101000C, (TYPE_INT_BOOLEAN,)),
        "versionCode": (0x0101021B, (TYPE_INT_DEC, TYPE_INT_HEX)),
        "versionName": (0x0101021C, (TYPE_STRING,)),
        "extractNativeLibs": (0x010104EA, (TYPE_INT_BOOLEAN,)),
        "versionCodeMajor": (0x01010576, (TYPE_INT_DEC, TYPE_INT_HEX)),
    }
    known_ids = {record[0]: name for name, record in known_attributes.items()}
    tag = f"{{{node.namespace}}}{node.name}" if node.namespace else node.name
    element = ET.Element(tag)
    previous_resource_id = 0
    for attribute in node.attributes:
        # Android's typed attribute lookup scans resource IDs only forwards.
        if attribute.resource_id is not None:
            if attribute.resource_id <= previous_resource_id:
                fail("Compiled manifest resource IDs are not in increasing order")
            previous_resource_id = attribute.resource_id
        if attribute.namespace not in (None, ANDROID_NS):
            fail("Compiled manifest attribute uses an unexpected namespace")
        if attribute.resource_id in known_ids and (
                attribute.namespace != ANDROID_NS or
                attribute.name != known_ids[attribute.resource_id]):
            fail("Compiled Android attribute resource ID differs from its name/namespace")
        if attribute.namespace == ANDROID_NS:
            if attribute.resource_id is None:
                fail("Compiled Android attribute has no framework resource ID")
            if attribute.name in known_attributes:
                resource_id, value_types = known_attributes[attribute.name]
                if attribute.resource_id != resource_id:
                    fail(f"Compiled Android attribute resource ID differs: {attribute.name}")
                if attribute.value_type not in value_types:
                    fail(f"Compiled Android attribute type differs: {attribute.name}")
        elif attribute.resource_id is not None:
            fail("Compiled unnamespaced attribute has a resource ID")
        if node.namespace is None and node.name == "manifest" and attribute.name == "package":
            if attribute.namespace is not None or attribute.value_type != TYPE_STRING:
                fail("Compiled package identity must be an unnamespaced literal string")
            # XmlBlock.getAttributeValue prefers rawValue when it is present.
            if attribute.raw_value is None or attribute.raw_value != attribute.value:
                fail("Compiled package identity differs from its raw string")
        if attribute.value_type == TYPE_STRING:
            value = attribute.value
        elif attribute.value_type == TYPE_INT_BOOLEAN:
            value = "true" if attribute.value else "false"
        elif attribute.value_type in (TYPE_INT_DEC, TYPE_INT_HEX):
            value = str(attribute.value)
        else:
            fail("Compiled manifest contains a nonliteral attribute value")
        key = (f"{{{attribute.namespace}}}{attribute.name}"
               if attribute.namespace else attribute.name)
        element.set(key, value)
    for child in node.children:
        element.append(compiled_manifest_element(child))
    return element


def decode_apk_manifest(apk: Path, _apkanalyzer: Path) -> ET.Element:
    # The CLI path remains a diagnostic input; no display text supplies evidence.
    try:
        with zipfile.ZipFile(apk, "r") as archive:
            manifests = [info for info in archive.infolist()
                         if info.filename == "AndroidManifest.xml"]
            if len(manifests) != 1:
                fail("Final APK must contain exactly one compiled Android manifest")
            info = manifests[0]
            if (info.flag_bits & 1 or stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG)
                    or not 8 <= info.file_size <= MAX_BINARY_XML_BYTES):
                fail("Compiled Android manifest is encrypted, nonregular or oversized")
            validate_zip_local_header(archive.fp, info)
            with archive.open(info, "r") as source:
                data = source.read(MAX_BINARY_XML_BYTES + 1)
            if len(data) != info.file_size:
                fail("Compiled Android manifest length differs from its ZIP inventory")
        return compiled_manifest_element(parse_binary_xml(data))
    except (OSError, zipfile.BadZipFile, RuntimeError, NotImplementedError, BinaryXmlError) as error:
        fail(f"Cannot decode the final APK binary manifest: {error}")


def check_compiled_manifest(apk: Path, prepared: dict[str, Any],
                            apkanalyzer: Path) -> dict[str, str]:
    root = decode_apk_manifest(apk, apkanalyzer)
    if root.tag != "manifest" or root.attrib.get("package") != ANDROID_PACKAGE:
        fail("Final APK applicationId differs from the standalone extension identity")
    if root.attrib.get(f"{{{ANDROID_NS}}}versionCode") != prepared["longVersionCode"]:
        fail("Final APK longVersionCode differs from prepared provenance")
    if root.attrib.get(f"{{{ANDROID_NS}}}versionCodeMajor", "0") != "0":
        fail("Standalone extension requires versionCodeMajor to be absent or zero")
    if root.attrib.get(f"{{{ANDROID_NS}}}versionName") != prepared["toolchainVersion"]:
        fail("Final APK versionName differs from prepared provenance")
    children = list(root)
    if [child.tag for child in children if child.tag == "application"] != ["application"]:
        fail("Merged manifest must contain exactly one application")
    if any(child.tag not in {"application", "uses-sdk"} for child in children):
        fail("Standalone toolchain manifest contains an unexpected root element")
    forbidden = {"uses-permission", "uses-permission-sdk-23", "permission",
                 "activity", "activity-alias", "service", "receiver", "provider"}
    for element in root.iter():
        if element.tag in forbidden or element.tag.startswith("uses-permission-"):
            fail(f"Standalone toolchain manifest contains forbidden component/permission: {element.tag}")
    application = next(child for child in children if child.tag == "application")
    if application.attrib.get(f"{{{ANDROID_NS}}}hasCode") != "false":
        fail("Standalone extension application must declare android:hasCode=false")
    if application.attrib.get(f"{{{ANDROID_NS}}}extractNativeLibs") != "true":
        fail("Legacy native packaging must extract ELF files into nativeLibraryDir")
    actual_metadata: dict[str, str] = {}
    for child in list(application):
        if child.tag != "meta-data":
            fail(f"Unexpected application child in standalone module: {child.tag}")
        if set(child.attrib) != {f"{{{ANDROID_NS}}}name", f"{{{ANDROID_NS}}}value"}:
            fail("Toolchain metadata requires exactly literal android:name and android:value")
        name = child.attrib.get(f"{{{ANDROID_NS}}}name", "")
        if not name.startswith(METADATA_PREFIX):
            fail(f"Standalone module contains non-toolchain metadata: {name}")
        key = name[len(METADATA_PREFIX):]
        value = child.attrib.get(f"{{{ANDROID_NS}}}value")
        if key in actual_metadata or value is None:
            fail(f"Duplicate/incomplete toolchain manifest metadata: {name}")
        actual_metadata[key] = value
    expected = {
        "protocol": PROTOCOL,
        "language": "dart",
        "version": prepared["toolchainVersion"],
        "actions": canonical_json([item["action"] for item in prepared["capabilities"]["platforms"]["android"]["actions"]]).decode("utf-8"),
        "commands": canonical_json({name: item["file"] for name, item in
                                    prepared["capabilities"]["platforms"]["android"]["commands"].items()}).decode("utf-8"),
        "assetsVersion": f"dart-sdk-{SDK_VERSION}-r{prepared['capabilities']['revision']}",
        "manifest": MANIFEST_ASSET,
    }
    for key, value in actual_metadata.items():
        if len(value.encode("utf-8", errors="strict")) > 16 * 1024:
            fail(f"Toolchain metadata value exceeds 16 KiB: {key}")
    if sum(len(value.encode("utf-8", errors="strict")) for value in actual_metadata.values()) > 32 * 1024:
        fail("Aggregate toolchain metadata exceeds 32 KiB")
    if actual_metadata != expected:
        fail(f"Merged APK metadata differs: actual={actual_metadata!r}, expected={expected!r}")
    return actual_metadata


def check_zip_align(apk: Path, zipalign: Path) -> str:
    try:
        completed = subprocess.run([str(zipalign), "-c", "-P", "16", "4", str(apk)],
                                   check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   text=True, encoding="utf-8")
    except (OSError, subprocess.CalledProcessError) as error:
        detail = getattr(error, "stdout", "")
        fail(f"APK fails zipalign -c -P 16 4: {detail}")
    return completed.stdout.strip()


def validate_installed_manifest(manifest: Any, prepared: dict[str, Any],
                                prepared_dir: Path) -> dict[str, Any]:
    required = {"schema", "platform", "packageName", "languages", "toolchainVersion",
                "capabilities", "actions", "commands", "driver", "nativeFiles", "assets", "limits"}
    value = require_object(manifest, required, "installed manifest")
    if type(value["schema"]) is not int or value["schema"] != 1 or value["platform"] != "android":
        fail("Installed manifest schema/platform differs from the frozen contract")
    if value["packageName"] != ANDROID_PACKAGE or value["toolchainVersion"] != prepared["toolchainVersion"]:
        fail("Installed manifest identity/version differs from prepared metadata")
    capabilities = validate_capabilities(value["capabilities"])
    if capabilities != prepared["capabilities"] or value["languages"] != capabilities["languages"]:
        fail("Installed manifest capabilities/languages differ from the canonical full document")
    android = capabilities["platforms"]["android"]
    expected_actions = [item["action"] for item in android["actions"]]
    expected_commands = {name: item["file"] for name, item in android["commands"].items()}
    if value["actions"] != expected_actions or value["commands"] != expected_commands:
        fail("Installed manifest actions/commands differ from the Android profile")
    if value["driver"] != {"file": "libqfli_toolchain.so", "kind": "pie"}:
        fail("Installed manifest driver is not the fixed action PIE")
    native = value["nativeFiles"]
    if not isinstance(native, list) or not 1 <= len(native) <= 4096 or native != prepared["nativeFiles"]:
        fail("Installed manifest native inventory differs from prepared post-strip bytes")
    assets = require_object(value["assets"], {"version", "archives", "files", "links"}, "manifest.assets")
    if assets["version"] != f"dart-sdk-{SDK_VERSION}-r{capabilities['revision']}":
        fail("Installed manifest assets version differs from metadata")
    for field in ("archives", "files", "links"):
        if not isinstance(assets[field], list):
            fail(f"Installed manifest assets.{field} must be an array")
        if any(not isinstance(item, dict) for item in assets[field]):
            fail(f"Installed manifest assets.{field} items must be objects")
    if assets["archives"] != sorted(
            assets["archives"], key=lambda item: (item.get("abi", ""), item.get("assetPath", ""))):
        fail("Asset archive inventory must be canonically ordered")
    if assets["files"] != sorted(
            assets["files"], key=lambda item: (item.get("abi", ""), item.get("path", ""))):
        fail("Asset file inventory must be canonically ordered")
    if assets["links"] != sorted(
            assets["links"], key=lambda item: (item.get("abi", ""), item.get("path", ""))):
        fail("Asset link inventory must be canonically ordered")
    for field, limit in (("archives", 32), ("files", MAX_DATA_FILES), ("links", 4096)):
        if not isinstance(assets[field], list) or len(assets[field]) > limit:
            fail(f"Installed manifest assets.{field} exceeds its inventory bound")
    if len(assets["archives"]) != len(ABIS):
        fail("Universal Dart package requires exactly one data archive per ABI")
    expected_archives = {
        abi: f"qfli-toolchain/data/dart-sdk-{abi}.zip"
        for abi in ABIS
    }
    archives_by_id: dict[str, dict[str, Any]] = {}
    archive_paths: set[str] = set()
    archive_entries: dict[str, dict[str, dict[str, Any]]] = {}
    for archive in assets["archives"]:
        require_object(archive, {"id", "assetPath", "abi", "size", "sha256"}, "asset archive")
        archive_id = require_opaque_ascii_token(archive["id"], "archive.id")
        asset_path = canonical_path(archive["assetPath"], "archive.assetPath")
        require_string(archive["abi"], "archive.abi", r"(?:arm64-v8a|x86_64|common)")
        if not asset_path.startswith("qfli-toolchain/"):
            fail("Data archive APK assetPath escapes qfli-toolchain")
        if archive_id in archives_by_id or asset_path in archive_paths:
            fail("Archive IDs and APK asset paths must be globally unique")
        expected_asset_path = expected_archives.get(archive["abi"])
        if expected_asset_path is None or asset_path != expected_asset_path:
            fail(f"Dart data archive identity/path/ABI is not canonical: {archive_id}")
        require_int(archive["size"], "archive.size", 1, MAX_NATIVE_SIZE)
        require_sha256(archive["sha256"], "archive.sha256")
        path = require_regular_source(prepared_dir / "assets" / asset_path)
        if path.stat().st_size != archive["size"] or sha256_file(path) != archive["sha256"]:
            fail(f"Prepared archive bytes differ from manifest: {asset_path}")
        entries = zip_regular_entries(path, check_elf=True, require_sorted=True)
        archive_entries[archive_id] = {item["path"]: item for item in entries}
        archives_by_id[archive_id] = archive
        archive_paths.add(asset_path)
    if {archive["abi"] for archive in archives_by_id.values()} != set(ABIS):
        fail("Dart data archive inventory is incomplete")
    check_path_set(archive_paths, "APK data archive assets")
    file_paths: set[str] = set()
    file_identities: set[tuple[str, str]] = set()
    referenced: dict[str, set[str]] = {archive_id: set() for archive_id in archives_by_id}
    for record in assets["files"]:
        require_object(record, {"path", "size", "sha256", "abi", "source"}, "asset file")
        destination = canonical_path(record["path"], "asset file.path")
        require_int(record["size"], "asset file.size", 0, MAX_DATA_BYTES)
        require_sha256(record["sha256"], "asset file.sha256")
        source = require_object(record["source"], {"archive", "entry"}, "asset file.source")
        archive_id = require_opaque_ascii_token(source["archive"], "asset file source archive")
        entry = canonical_path(source["entry"], "asset file archive entry")
        archive = archives_by_id.get(archive_id)
        file_abi = require_string(record["abi"], "asset file ABI", r"(?:arm64-v8a|x86_64|common)")
        identity = (file_abi, destination)
        if identity in file_identities:
            fail("Installed asset file repeats an ABI/destination pair")
        file_identities.add(identity)
        file_paths.add(destination)
        if entry != destination.removeprefix("dart-sdk/") or not destination.startswith("dart-sdk/"):
            fail("Dart SDK installed file destination must match its archive entry")
        if archive is None or archive["abi"] != file_abi:
            fail("Asset file source does not resolve to its declared ABI archive")
        if entry in referenced[archive_id]:
            fail("An archive entry has duplicate file-source records")
        actual = archive_entries[archive_id].get(entry)
        if actual is None or actual["size"] != record["size"] or actual["sha256"] != record["sha256"]:
            fail("Asset file bytes differ from its declared archive entry")
        referenced[archive_id].add(entry)
    required_data = {
        "dart-sdk/lib/core/core.dart",
        "dart-sdk/lib/_internal/vm_platform.dill",
        "dart-sdk/lib/_internal/vm_platform_strong.dill",
        "dart-sdk/LICENSE",
        "dart-sdk/version",
    }
    if not required_data.issubset(file_paths):
        fail(f"Installed Dart SDK data inventory is incomplete: {sorted(required_data-file_paths)}")
    if any(not entries for entries in archive_entries.values()):
        fail("Dart SDK data archive is empty")
    for archive_id, entries in archive_entries.items():
        if set(entries) != referenced[archive_id]:
            fail(f"Archive contains missing/extra unmanifested files: {archive_id}")
    native_index = {(item["abi"], item["file"]): item for item in native}
    expected_sdk_link_sources: dict[str, set[str]] = {abi: set() for abi in ABIS}
    for record in assets["links"]:
        require_object(record, {"path", "nativeFile", "abi"}, "host-created SDK link")
        path = canonical_path(record["path"], "SDK link.path")
        native_file = require_string(record["nativeFile"], "SDK link.nativeFile",
                                     r"lib[A-Za-z0-9][A-Za-z0-9+._-]{0,119}\.so")
        abi = require_string(record["abi"], "SDK link.abi", r"(?:arm64-v8a|x86_64)")
        if (abi, native_file) not in native_index:
            fail("Host-created link does not reference an inventoried same-ABI native file")
        if not path.startswith("dart-sdk/"):
            fail("Dart SDK native links must be rooted under dart-sdk")
        source_path = path.removeprefix("dart-sdk/")
        expected_name = sdk_library_name(source_path)
        if native_file != expected_name or source_path in expected_sdk_link_sources[abi]:
            fail(f"Dart SDK native link identity is not canonical: {abi}/{path}")
        expected_sdk_link_sources[abi].add(source_path)
    for abi in ABIS:
        if not set(SDK_EXECUTABLE_SOURCES).issubset(expected_sdk_link_sources[abi]):
            fail(f"Dart SDK executable links are incomplete: {abi}")
        sdk_native_names = {
            item["file"] for item in native
            if item["abi"] == abi and item["file"] not in {
                "libqfli_toolchain.so", "libqfli_dart_command.so"
            }
        }
        linked_native_names = {
            sdk_library_name(source)
            for source in expected_sdk_link_sources[abi]
        }
        if linked_native_names != sdk_native_names:
            fail(f"Dart SDK native link inventory is incomplete or has extras: {abi}")
    validate_asset_layout(assets["files"], assets["links"])
    limit_ranges = {
        "assetBytes": (0, MAX_DATA_BYTES), "assetFiles": (0, MAX_DATA_FILES),
        "stdinBytes": (0, 1_048_576), "argvCount": (0, 64), "argvBytes": (0, 16_384),
        "timeoutMs": (1000, 120_000), "eventLineBytes": (1024, 65_536),
        "retainedOutputBytes": (1024, 131_072), "artifactBytes": (0, 33_554_432),
        "artifactFiles": (0, 64),
    }
    limits = require_object(value["limits"], set(limit_ranges), "manifest.limits")
    for field, (minimum, maximum) in limit_ranges.items():
        require_int(limits[field], f"limits.{field}", minimum, maximum)
    for abi in ABIS:
        selected = [record for record in assets["files"] if record["abi"] in (abi, "common")]
        selected_paths = {record["path"] for record in selected}
        if not required_data.issubset(selected_paths):
            fail(f"Selected {abi} SDK data inventory is incomplete: {sorted(required_data-selected_paths)}")
        launcher_path = f"dart-sdk/{SDK_DART_LAUNCHER_SOURCE}"
        if (launcher_path not in selected_paths
                and SDK_DART_LAUNCHER_SOURCE not in expected_sdk_link_sources[abi]):
            fail(f"Selected {abi} SDK layout is missing required source: {launcher_path}")
        if len(selected) > limits["assetFiles"] or sum(record["size"] for record in selected) > limits["assetBytes"]:
            fail(f"Decoded selected {abi}+common SDK exceeds declared limits")
    return value


def digest_zip_member(package: zipfile.ZipFile, name: str,
                       expected_size: int) -> str:
    if package.getinfo(name).file_size != expected_size:
        fail(f"APK member's central size differs from inventory: {name}")
    digest = hashlib.sha256()
    actual = 0
    with package.open(name, "r") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            actual += len(chunk)
            if actual > expected_size:
                fail(f"APK member expanded beyond its inventory size: {name}")
            digest.update(chunk)
    if actual != expected_size:
        fail(f"APK member is truncated: {name}")
    return digest.hexdigest()


def check_apk_payload(apk: Path, prepared_dir: Path, prepared: dict[str, Any]) -> dict[str, Any]:
    prepared_dir = source_directory(prepared_dir)
    manifest_path = require_regular_source(prepared_dir / "assets/qfli-toolchain/manifest.json")
    capabilities_path = require_regular_source(prepared_dir / "assets/qfli-toolchain/capabilities.json")
    expected_manifest = manifest_path.read_bytes()
    expected_capabilities = capabilities_path.read_bytes()
    if sha256_bytes(expected_manifest) != prepared["manifestSha256"]:
        fail("Prepared manifest changed after generation")
    if sha256_bytes(expected_capabilities) != prepared["capabilitySha256"]:
        fail("Prepared capabilities changed after generation")
    if expected_manifest != canonical_json(parse_json(expected_manifest, "installed manifest")):
        fail("Prepared installed manifest is not canonical JSON")
    if expected_capabilities != canonical_json(validate_capabilities(parse_json(expected_capabilities, "capability asset"))):
        fail("Prepared full capability asset is not canonical JSON")
    validate_installed_manifest(parse_json(expected_manifest, "installed manifest"), prepared, prepared_dir)
    validate_native_set(prepared["nativeFiles"], {abi: prepared_dir / "jniLibs" / abi for abi in ABIS})
    try:
        with zipfile.ZipFile(apk, "r") as package:
            infos = package.infolist()
            names = [item.filename for item in infos]
            if len(names) != len(set(names)):
                fail("APK contains duplicate ZIP paths")
            for info in infos:
                name = info.filename
                if name.endswith("/"):
                    fail(f"Standalone APK contains an unexpected directory member: {name}")
                canonical_path(name, "APK member", max_bytes=4096)
                if info.flag_bits & 0x1 or stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG):
                    fail(f"APK member is encrypted/nonregular: {name}")
                validate_zip_local_header(package.fp, info)
                with package.open(info, "r") as member_stream:
                    prefix = member_stream.read(8)
                if prefix.startswith(b"dex\n") or name.endswith((".class", ".dex", ".jar")):
                    fail(f"Standalone extension contains DEX/Java payload: {name}")
                if name.startswith("flutter_assets/") or "/flutter_assets/" in name:
                    fail(f"Standalone extension contains Flutter payload: {name}")
                if prefix.startswith(b"\x7fELF") and not name.startswith("lib/"):
                    fail(f"ELF code is outside the installed native directory: {name}")
            check_path_set(names, "APK ZIP inventory")
            if "classes.dex" in names or any(re.fullmatch(r"classes\d*\.dex", name.rsplit("/", 1)[-1]) for name in names):
                fail("Standalone extension contains DEX code despite hasCode=false")
            native_records = prepared["nativeFiles"]
            expected_native = {f"lib/{record['abi']}/{record['file']}": record for record in native_records}
            actual_native = {name for name in names if name.startswith("lib/") and not name.endswith("/")}
            if actual_native != set(expected_native):
                fail(f"Universal APK native inventory differs: missing={sorted(set(expected_native)-actual_native)}, extra={sorted(actual_native-set(expected_native))}")
            actual_abis = {name.split("/")[1] for name in actual_native}
            if actual_abis != set(ABIS):
                fail(f"Universal APK must contain exactly both ABI inventories: {sorted(actual_abis)}")
            for name, record in expected_native.items():
                digest = digest_zip_member(package, name, record["size"])
                if digest != record["sha256"]:
                    fail(f"Final APK native bytes differ from post-strip inventory: {name}")
            prefix = "assets/"
            actual_assets = {name[len(prefix):] for name in names
                             if name.startswith(prefix) and not name.endswith("/")}
            expected_assets = {
                "qfli-toolchain/manifest.json",
                "qfli-toolchain/capabilities.json",
                "qfli-toolchain/data/dart-sdk-arm64-v8a.zip",
                "qfli-toolchain/data/dart-sdk-x86_64.zip",
            }
            if actual_assets != expected_assets:
                fail(f"APK toolchain assets differ: missing={sorted(expected_assets-actual_assets)}, extra={sorted(actual_assets-expected_assets)}")
            if package.read("assets/" + MANIFEST_ASSET) != expected_manifest:
                fail("APK's installed manifest is not the generated canonical manifest")
            if package.read("assets/" + CAPABILITIES_ASSET) != expected_capabilities:
                fail("APK capability asset differs from canonical source")
            for abi in ABIS:
                archive_name = f"assets/qfli-toolchain/data/dart-sdk-{abi}.zip"
                staged_archive = prepared_dir / "assets/qfli-toolchain/data" / f"dart-sdk-{abi}.zip"
                digest = digest_zip_member(package, archive_name, staged_archive.stat().st_size)
                if digest != sha256_file(staged_archive):
                    fail(f"APK SDK data archive differs from generated input: {abi}")
            return {"abis": list(ABIS), "nativeFiles": len(native_records),
                    "assetFiles": len(actual_assets), "apkSha256": sha256_file(apk),
                    "apkSize": apk.stat().st_size}
    except (OSError, zipfile.BadZipFile, KeyError, RuntimeError) as error:
        if isinstance(error, PackageError):
            raise
        fail(f"Cannot inspect final APK {apk}: {error}")


def verify_package(apk: Path, prepared_dir: Path, apkanalyzer: Path,
                   zipalign: Path) -> dict[str, Any]:
    prepared_path = require_regular_source(prepared_dir / "toolchain-prepared.json")
    prepared_bytes = prepared_path.read_bytes()
    prepared = parse_json(prepared_bytes, "toolchain-prepared.json")
    if canonical_json(prepared) != prepared_bytes:
        fail("Prepared package record is not canonical JSON")
    require_object(prepared, {"schema", "applicationId", "toolchainVersion", "longVersionCode",
                              "abis", "capabilitySha256", "manifestSha256", "sdkLockSha256", "sdkLock",
                              "sdkPackages", "nativeFiles", "capabilities"}, "prepared package")
    if require_int(prepared["schema"], "prepared.schema", 1, 1) != 1 or prepared["applicationId"] != ANDROID_PACKAGE:
        fail("Prepared package identity is invalid")
    require_string(prepared["toolchainVersion"], "prepared.toolchainVersion", r"[0-9][A-Za-z0-9._-]{0,63}")
    expected_version_code = parse_android_version_code(prepared["longVersionCode"])
    if str(expected_version_code) != prepared["longVersionCode"]:
        fail("Prepared Android version code is not canonical decimal")
    if prepared["abis"] != list(ABIS):
        fail("Prepared package ABI inventory differs from the universal package contract")
    require_sha256(prepared["capabilitySha256"], "prepared capability SHA-256")
    require_sha256(prepared["manifestSha256"], "prepared manifest SHA-256")
    expected_lock_path = require_regular_source(LOCK_PATH)
    expected_lock_bytes = expected_lock_path.read_bytes()
    expected_lock = parse_json(expected_lock_bytes, str(expected_lock_path))
    if (prepared["sdkLockSha256"] != sha256_bytes(expected_lock_bytes)
            or prepared["sdkLock"] != expected_lock):
        fail("Prepared package does not use the tracked Android SDK lock")
    package_records = prepared["sdkPackages"]
    require_object(package_records, set(ABIS), "prepared SDK packages")
    for abi in ABIS:
        package_record = require_object(package_records[abi],
                                        {"sha256", "size", "stageId", "stageManifestSha256", "dataArchiveSha256"},
                                        f"prepared SDK package {abi}")
        locked = expected_lock["packages"][abi]
        if (require_int(package_record["size"], f"prepared SDK package {abi}.size", 1, MAX_NATIVE_SIZE) != locked["size"]
                or require_sha256(package_record["sha256"], f"prepared SDK package {abi}.sha256") != locked["sha256"]):
            fail(f"Prepared SDK package identity differs from the tracked {abi} lock")
        require_string(package_record["stageId"], f"prepared SDK stage {abi}.stageId",
                       rf"android-{re.escape(abi)}-[0-9A-Fa-f]{{64}}")
        require_sha256(package_record["stageManifestSha256"], f"prepared SDK stage {abi} manifest SHA-256")
        require_sha256(package_record["dataArchiveSha256"], f"prepared SDK stage {abi} archive SHA-256")
    expected_capability_path = require_regular_source(CAPABILITY_PATH)
    expected_capability_value = validate_capabilities(
        parse_json(expected_capability_path.read_bytes(), str(expected_capability_path)))
    expected_capability_bytes = canonical_json(expected_capability_value)
    if (prepared["capabilities"] != expected_capability_value
            or prepared["capabilitySha256"] != sha256_bytes(expected_capability_bytes)):
        fail("Prepared capability profile differs from the tracked canonical source")
    if len(expected_capability_bytes) > MAX_CAPABILITY_BYTES:
        fail("Tracked canonical capability profile exceeds the 16 KiB limit")
    apk = require_regular_source(apk)
    generated = check_apk_payload(apk, prepared_dir, prepared)
    metadata = check_compiled_manifest(apk, prepared, apkanalyzer)
    alignment = check_zip_align(apk, zipalign)
    return {"schema": 1, "applicationId": ANDROID_PACKAGE,
            "version": prepared["toolchainVersion"], "longVersionCode": prepared["longVersionCode"],
            "abis": list(ABIS), "nativeFiles": generated["nativeFiles"],
            "apkSize": generated["apkSize"], "apkSha256": generated["apkSha256"],
            "manifestSha256": prepared["manifestSha256"],
            "capabilitiesSha256": prepared["capabilitySha256"],
            "sdkLockSha256": prepared["sdkLockSha256"],
            "metadata": metadata, "zipalign": alignment}


def finalize(_args: argparse.Namespace) -> None:
    fail("Publication is blocked until the adopted candidate, gate, and promotion evidence inputs are implemented and verified")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    prepare_parser = subparsers.add_parser("prepare", help="validate locked inputs and generate the standalone module inputs")
    prepare_parser.add_argument("--sdk-stage", required=True)
    prepare_parser.add_argument("--native-stage", required=True)
    prepare_parser.add_argument("--sdk-package", action="append", required=True, metavar="ABI=PATH")
    prepare_parser.add_argument("--strip-tool", required=True)
    prepare_parser.add_argument("--output", required=True)
    prepare_parser.add_argument("--version", required=True)
    prepare_parser.add_argument("--version-code", required=True)
    prepare_parser.add_argument("--lock", default=str(LOCK_PATH))
    prepare_parser.add_argument("--capabilities", default=str(CAPABILITY_PATH))
    prepare_parser.add_argument("--canonical-capabilities", required=True)
    prepare_parser.add_argument("--capability-digest", required=True)
    verify_parser = subparsers.add_parser("verify", help="inspect final APK bytes, manifest, assets and 16 KiB alignment")
    verify_parser.add_argument("--apk", required=True)
    verify_parser.add_argument("--prepared", required=True)
    verify_parser.add_argument("--apkanalyzer", required=True)
    verify_parser.add_argument("--zipalign", required=True)
    verify_parser.add_argument("--report")
    finalize_parser = subparsers.add_parser("finalize", help="fail closed until adopted candidate, gate and promotion evidence are implemented")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "prepare":
            prepare(args)
        elif args.command == "verify":
            report = verify_package(Path(args.apk), Path(args.prepared),
                                    Path(args.apkanalyzer).resolve(strict=True),
                                    Path(args.zipalign).resolve(strict=True))
            if args.report:
                Path(args.report).write_bytes(canonical_json(report) + b"\n")
            print(json.dumps(report, ensure_ascii=False, sort_keys=True))
        elif args.command == "finalize":
            finalize(args)
        else:
            fail(f"Unsupported command: {args.command}")
        return 0
    except (PackageError, OSError, subprocess.CalledProcessError, zipfile.BadZipFile) as error:
        print(f"package_android_toolchain: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
