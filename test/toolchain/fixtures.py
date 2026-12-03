"""Reusable byte-level fixtures for package-boundary tests.

These are data fixtures only. Synthetic ELF bytes are never executed or packaged.
"""
from __future__ import annotations

import hashlib
import io
import struct
import tarfile
import zipfile
from pathlib import Path
from typing import Iterable, Literal, Mapping


PT_LOAD = 1
PT_DYNAMIC = 2
PT_INTERP = 3
PF_X = 1
DT_NULL = 0
DT_NEEDED = 1
DT_STRTAB = 5
DT_STRSZ = 10
DT_SONAME = 14
DT_RPATH = 15
DT_RUNPATH = 29
DT_FLAGS_1 = 0x6FFFFFFB
DT_TEXTREL = 22
DF_1_NOW = 0x1
DF_1_PIE = 0x08000000


def synthetic_elf(
    abi: str = "x86_64",
    *,
    kind: str = "pie",
    needed: Iterable[str] = (),
    search_tag: int | None = None,
    search_path: str = "$ORIGIN",
    entry_outside_file_bytes: bool = False,
    textrel: bool = False,
    load_alignment: int = 16384,
    interpreter: str = "/system/bin/linker64",
    pie_flags_1: int | None = DF_1_PIE,
    elf_type: int = 3,
) -> bytes:
    """Build a minimal ELF64 image accepted by the package inspector.

    The structure is deliberately not executable code. It exists only to
    exercise bounded ELF metadata parsing.
    """
    machine = {"arm64-v8a": 183, "x86_64": 62}[abi]
    if kind not in {"pie", "shared", "data"}:
        raise ValueError(kind)
    base = 0x4000
    header_size = 64
    phentsize = 56
    phnum = 3 if kind == "pie" else 2
    phoff = header_size
    cursor = header_size + phentsize * phnum
    interp_bytes = interpreter.encode("ascii") + b"\0" if kind == "pie" else b""
    interp_offset = cursor
    cursor += len(interp_bytes)
    cursor = max((cursor + 7) & ~7, 0x400)
    dyn_offset = cursor

    strings = bytearray(b"\0")
    needed_offsets: list[int] = []
    for name in needed:
        needed_offsets.append(len(strings))
        strings.extend(name.encode("ascii") + b"\0")
    soname_offset = None
    if kind == "shared":
        soname_offset = len(strings)
        strings.extend(b"libfixture.so\0")
    search_offset = None
    if search_tag is not None:
        search_offset = len(strings)
        strings.extend(search_path.encode("ascii") + b"\0")
    string_offset = dyn_offset + 16 * (1 + len(needed_offsets) + (1 if soname_offset is not None else 0) + (1 if search_offset is not None else 0) + (1 if kind == "pie" else 0) + 2)

    tags: list[tuple[int, int]] = [(DT_STRTAB, base + string_offset), (DT_STRSZ, len(strings))]
    tags.extend((DT_NEEDED, offset) for offset in needed_offsets)
    if soname_offset is not None:
        tags.append((DT_SONAME, soname_offset))
    if search_offset is not None and search_tag is not None:
        tags.append((search_tag, search_offset))
    if kind == "pie" and pie_flags_1 is not None:
        tags.append((DT_FLAGS_1, pie_flags_1))
    if textrel:
        tags.append((DT_TEXTREL, 0))
    tags.append((DT_NULL, 0))
    dynamic_bytes = b"".join(struct.pack("<qQ", tag, value) for tag, value in tags)
    # String addresses must follow the final dynamic-table size.
    string_offset = dyn_offset + len(dynamic_bytes)
    tags[0] = (DT_STRTAB, base + string_offset)
    dynamic_bytes = b"".join(struct.pack("<qQ", tag, value) for tag, value in tags)
    string_offset = dyn_offset + len(dynamic_bytes)
    tags[0] = (DT_STRTAB, base + string_offset)
    dynamic_bytes = b"".join(struct.pack("<qQ", tag, value) for tag, value in tags)
    file_size = string_offset + len(strings)
    entry_offset = file_size + 0x100 if entry_outside_file_bytes else 0x200
    entry = base + entry_offset if kind == "pie" else 0

    ident = b"\x7fELF" + bytes((2, 1, 1, 0)) + bytes(8)
    elf_header = struct.pack(
        "<16sHHIQQQIHHHHHH",
        ident,
        elf_type,
        machine,
        1,
        entry,
        phoff,
        0,
        0,
        header_size,
        phentsize,
        phnum,
        0,
        0,
        0,
    )
    load_filesz = file_size
    load_memsz = max(file_size, entry_offset + 0x100)
    headers = [
        struct.pack("<IIQQQQQQ", PT_LOAD, PF_X | 4, 0, base, base, load_filesz, load_memsz, load_alignment),
    ]
    if kind == "pie":
        headers.append(struct.pack("<IIQQQQQQ", PT_INTERP, 0, interp_offset, base + interp_offset, 0, len(interp_bytes), len(interp_bytes), 1))
    headers.append(struct.pack("<IIQQQQQQ", PT_DYNAMIC, 0, dyn_offset, base + dyn_offset, 0, len(dynamic_bytes), len(dynamic_bytes), 8))
    image = bytearray(file_size)
    image[:header_size] = elf_header
    image[phoff:phoff + phentsize * phnum] = b"".join(headers)
    if interp_bytes:
        image[interp_offset:interp_offset + len(interp_bytes)] = interp_bytes
    image[dyn_offset:dyn_offset + len(dynamic_bytes)] = dynamic_bytes
    image[string_offset:string_offset + len(strings)] = strings
    return bytes(image)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def add_tar_file(archive: tarfile.TarFile, name: str, data: bytes, mode: int = 0o644) -> None:
    info = tarfile.TarInfo(name)
    info.size = len(data)
    info.mode = mode
    archive.addfile(info, io.BytesIO(data))


def make_sdk_tar() -> bytes:
    """Create the minimum pinned-layout stream consumed by inspect_sdk_package."""
    output = io.BytesIO()
    prefix = "data/data/com.termux/files/usr/lib/dart-sdk/"
    with tarfile.open(fileobj=output, mode="w") as archive:
        root = tarfile.TarInfo(prefix.rstrip("/") + "/")
        root.type = tarfile.DIRTYPE
        archive.addfile(root)
        add_tar_file(archive, prefix + "bin/dartvm", b"\x7fELFfixture-vm")
        add_tar_file(archive, prefix + "bin/dart", b"dart launcher")
        add_tar_file(archive, prefix + "bin/dartaotruntime", b"aot runtime")
        add_tar_file(archive, prefix + "lib/core/core.dart", b"library core;")
        add_tar_file(archive, prefix + "lib/_internal/vm_platform.dill", b"platform bytes")
        alias = tarfile.TarInfo(prefix + "lib/_internal/vm_platform_strong.dill")
        alias.type = tarfile.SYMTYPE
        alias.linkname = "/data/data/com.termux/files/usr/lib/dart-sdk/lib/_internal/vm_platform.dill"
        archive.addfile(alias)
        add_tar_file(archive, prefix + "lib/_internal/kernel.sym", b"debug symbols")
        add_tar_file(archive, prefix + "LICENSE", b"license")
        add_tar_file(archive, prefix + "version", b"3.13.5\n")
    return output.getvalue()


def write_zip(path: Path, entries: list[tuple[str, bytes]], *, symlink_name: str | None = None) -> None:
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as archive:
        for name, data in entries:
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = ((0o120777 if name == symlink_name else 0o100600) << 16)
            archive.writestr(info, data)


def make_package_fixture(root: Path, package: object, capabilities: dict[str, object], *,
                         dart_layout: Mapping[str, Literal["data", "link", "missing"]] | None = None
                         ) -> dict[str, object]:
    """Build a complete synthetic two-ABI manifest and inventory.

    ``dart_layout`` independently selects how each ABI supplies ``bin/dart``:
    ``data`` uses shell text in the SDK archive, ``link`` uses a synthetic PIE,
    and ``missing`` omits the launcher. It does not model a real SDK.
    """
    prepared_dir = root / "prepared"
    assets_dir = prepared_dir / "assets" / "qfli-toolchain"
    native_records: list[dict[str, object]] = []
    archives: list[dict[str, object]] = []
    asset_files: list[dict[str, object]] = []
    links: list[dict[str, object]] = []
    layouts: dict[str, Literal["data", "link", "missing"]] = {
        abi: "data" for abi in ("arm64-v8a", "x86_64")
    }
    if dart_layout is not None:
        if not set(dart_layout).issubset(layouts):
            raise ValueError(f"invalid synthetic dart ABI: {dart_layout!r}")
        layouts.update(dart_layout)
    if any(layout not in {"data", "link", "missing"} for layout in layouts.values()):
        raise ValueError(f"invalid synthetic dart layout: {layouts!r}")
    native_specs = [
        ("libqfli_dart_command.so", "pie"),
        ("libqfli_dartvm.so", "pie"),
        ("libqfli_toolchain.so", "pie"),
        ("libqfli_dart_bin_dartaotruntime.so", "pie"),
    ]
    for abi in ("arm64-v8a", "x86_64"):
        native_root = prepared_dir / "jniLibs" / abi
        native_root.mkdir(parents=True)
        specs = list(native_specs)
        if layouts[abi] == "link":
            specs.append(("libqfli_dart_bin_dart.so", "pie"))
        for name, kind in specs:
            data = synthetic_elf(abi, kind=kind)
            (native_root / name).write_bytes(data)
            native_records.append({
                "file": name,
                "abi": abi,
                "kind": kind,
                "size": len(data),
                "sha256": sha256(data),
            })

    common_sdk_entries = [
        ("lib/core/core.dart", b"library core;\\n"),
        ("lib/_internal/vm_platform.dill", b"platform bytes\\n"),
        ("lib/_internal/vm_platform_strong.dill", b"platform bytes\\n"),
        ("LICENSE", b"license\\n"),
        ("version", b"3.13.5\\n"),
    ]
    sdk_entries_by_abi: dict[str, list[tuple[str, bytes]]] = {}
    for abi in ("arm64-v8a", "x86_64"):
        sdk_entries = list(common_sdk_entries)
        if layouts[abi] == "data":
            # Existing positive data representation: shell text, not an ELF.
            sdk_entries.insert(0, ("bin/dart", b"dart launcher\\n"))
        sdk_entries_by_abi[abi] = sdk_entries
        archive_id = f"dart-sdk-{abi}"
        target = assets_dir / "data" / f"{archive_id}.zip"
        target.parent.mkdir(parents=True, exist_ok=True)
        source = root / f"{archive_id}-source.zip"
        write_zip(source, sdk_entries)
        entry_records = [
            {"path": path, "size": len(data), "sha256": sha256(data)}
            for path, data in sdk_entries
        ]
        package.canonicalize_data_archive(source, target, entry_records)
        archive_bytes = target.read_bytes()
        archives.append({
            "id": archive_id,
            "assetPath": f"qfli-toolchain/data/{archive_id}.zip",
            "abi": abi,
            "size": len(archive_bytes),
            "sha256": sha256(archive_bytes),
        })
        asset_files.extend({
            "path": f"dart-sdk/{record['path']}",
            "size": record["size"],
            "sha256": record["sha256"],
            "abi": abi,
            "source": {"archive": archive_id, "entry": record["path"]},
        } for record in entry_records)
        links.extend([
            {"path": "dart-sdk/bin/dartvm", "nativeFile": "libqfli_dartvm.so", "abi": abi},
            {"path": "dart-sdk/bin/dartaotruntime", "nativeFile": "libqfli_dart_bin_dartaotruntime.so", "abi": abi},
        ])
        if layouts[abi] == "link":
            links.append({"path": "dart-sdk/bin/dart",
                          "nativeFile": "libqfli_dart_bin_dart.so", "abi": abi})

    native_records.sort(key=lambda item: (str(item["abi"]), str(item["file"])))
    asset_files.sort(key=lambda item: (str(item["abi"]), str(item["path"])))
    links.sort(key=lambda item: (str(item["abi"]), str(item["path"])))
    assets_version = "dart-sdk-3.13.5-r1"
    limits = {
        "assetBytes": max(sum(len(data) for _, data in entries)
                            for entries in sdk_entries_by_abi.values()),
        "assetFiles": max(len(entries) for entries in sdk_entries_by_abi.values()),
        "stdinBytes": 1_048_576,
        "argvCount": 64,
        "argvBytes": 16_384,
        "timeoutMs": 120_000,
        "eventLineBytes": 65_536,
        "retainedOutputBytes": 131_072,
        "artifactBytes": 33_554_432,
        "artifactFiles": 64,
    }
    manifest = {
        "schema": 1,
        "platform": "android",
        "packageName": package.ANDROID_PACKAGE,
        "languages": capabilities["languages"],
        "toolchainVersion": "1.0.0",
        "capabilities": capabilities,
        "actions": [item["action"] for item in capabilities["platforms"]["android"]["actions"]],
        "commands": {name: item["file"] for name, item in capabilities["platforms"]["android"]["commands"].items()},
        "driver": {"file": "libqfli_toolchain.so", "kind": "pie"},
        "nativeFiles": native_records,
        "assets": {"version": assets_version, "archives": archives, "files": asset_files, "links": links},
        "limits": limits,
    }
    manifest_bytes = package.canonical_json(manifest)
    (assets_dir / "manifest.json").write_bytes(manifest_bytes)
    (assets_dir / "capabilities.json").write_bytes(package.canonical_json(capabilities))
    prepared = {
        "schema": 1,
        "applicationId": package.ANDROID_PACKAGE,
        "toolchainVersion": "1.0.0",
        "longVersionCode": "1",
        "abis": ["arm64-v8a", "x86_64"],
        "capabilitySha256": sha256(package.canonical_json(capabilities)),
        "manifestSha256": sha256(manifest_bytes),
        "nativeFiles": native_records,
        "capabilities": capabilities,
    }
    return {"preparedDir": prepared_dir, "prepared": prepared, "manifest": manifest,
            "manifestBytes": manifest_bytes}


def write_apk_fixture(path: Path, fixture: dict[str, object]) -> None:
    """Assemble ZIP-shaped APK bytes from a synthetic package inventory."""
    prepared_dir = fixture["preparedDir"]
    entries: list[tuple[str, bytes]] = []
    for asset in (
        "assets/qfli-toolchain/manifest.json",
        "assets/qfli-toolchain/capabilities.json",
        "assets/qfli-toolchain/data/dart-sdk-arm64-v8a.zip",
        "assets/qfli-toolchain/data/dart-sdk-x86_64.zip",
    ):
        entries.append((asset, (prepared_dir / asset).read_bytes()))
    for record in fixture["prepared"]["nativeFiles"]:
        native_path = prepared_dir / "jniLibs" / record["abi"] / record["file"]
        entries.append((f"lib/{record['abi']}/{record['file']}", native_path.read_bytes()))
    write_zip(path, entries)
