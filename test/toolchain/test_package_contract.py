"""Pure package-contract tests. Intended for the hosted Linux test job only."""
from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest import mock
from xml.sax.saxutils import quoteattr
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tool" / "ci"))
import package_android_toolchain as package  # noqa: E402

from fixtures import (DF_1_NOW, make_package_fixture, make_sdk_tar, sha256, synthetic_elf,
                      write_apk_fixture, write_zip)  # noqa: E402


CAPABILITIES = json.loads((ROOT / "toolchain" / "capabilities.json").read_text(encoding="utf-8"))
# Exact Next amendment-3 vectors, copied without reserialization.
# Commit: 2ceb001003b4185b01544242116bb7fb0d07e1e4
# Git blob: e08296014837f5095f462db3e62af126d8a6bb85
# Copied vector-file SHA-256: 7dc9305f570ff454750e24ffe04152eef229cdbe1f26a37e8f704ab528b8a2e1
CANONICAL_VECTORS_PATH = Path(__file__).with_name("capability-canonical-vectors.json")
MISSING_QUERY_MODES = object()


# Synthetic schema fixture only; the Dart capability profile does not advertise query.
def query_action() -> dict[str, object]:
    return {
        "action": "query",
        "languages": ["dart"],
        "engine": "sqlite",
        "mode": "project-engine",
        "inputs": ["sql"],
        "outputs": ["query-result"],
        "queryModes": ["statement"],
    }


def sync_fixture_manifest(fixture: dict[str, object]) -> None:
    """Update every canonical manifest representation after a test mutation."""
    raw = package.canonical_json(fixture["manifest"])
    fixture["manifestBytes"] = raw
    fixture["prepared"]["manifestSha256"] = sha256(raw)
    (fixture["preparedDir"] / "assets/qfli-toolchain/manifest.json").write_bytes(raw)


def rename_fixture_archives(fixture: dict[str, object], names: dict[str, object]) -> None:
    """Change only opaque IDs and exact references, never their paths or bytes."""
    assets = fixture["manifest"]["assets"]
    for archive in assets["archives"]:
        archive["id"] = names[archive["abi"]]
    for record in assets["files"]:
        record["source"]["archive"] = names[record["abi"]]
    sync_fixture_manifest(fixture)


class StrictJsonAndCapabilityTests(unittest.TestCase):
    def test_canonical_json_recursively_sorts_keys_and_keeps_array_order(self) -> None:
        value = {"z": [{"b": 2, "a": "é"}], "a": [3, 1]}
        expected = '{"a":[3,1],"z":[{"a":"é","b":2}]}'.encode("utf-8")
        self.assertEqual(package.canonical_json(value), expected)

    def test_json_rejects_duplicate_keys_float_invalid_utf8_bom_and_nul(self) -> None:
        for raw in (
            b'{"schema":1,"schema":1}',
            b'{"revision":1.0}',
            b'{"value":"\xed\xa0\x80"}',
            b'\xef\xbb\xbf{}',
            b'{"value":"\\u0000"}',
        ):
            with self.subTest(raw=raw), self.assertRaises(package.PackageError):
                package.parse_json(raw, "fixture")

    def test_json_rejects_surrogates_and_nonfinite_numbers(self) -> None:
        for raw in (b'{"x":"\\ud800"}', b'{"x":NaN}', b'{"x":Infinity}'):
            with self.subTest(raw=raw), self.assertRaises(package.PackageError):
                package.parse_json(raw, "fixture")

    def test_amendment3_canonical_vectors_match_exact_bytes_lengths_hex_and_sha256(self) -> None:
        vectors = json.loads(CANONICAL_VECTORS_PATH.read_text(encoding="utf-8"))
        self.assertEqual(vectors["fixture"], "qfli-capability-canonical-strings/1")
        self.assertEqual(len(vectors["valid"]), 4)
        for vector in vectors["valid"]:
            with self.subTest(vector=vector["id"]):
                value = package.parse_json(vector["inputJson"].encode("utf-8"), vector["id"])
                actual = package.canonical_json(value)
                self.assertEqual(actual, vector["canonical"].encode("utf-8"))
                self.assertFalse(actual.startswith(b"\xef\xbb\xbf"))
                self.assertFalse(actual.endswith(b"\n"))
                self.assertEqual(len(actual), vector["byteLength"])
                self.assertEqual(actual.hex(), vector["utf8Hex"])
                self.assertEqual(hashlib.sha256(actual).hexdigest(), vector["sha256"])

    def test_amendment3_canonical_vectors_reject_all_frozen_negative_cases(self) -> None:
        vectors = json.loads(CANONICAL_VECTORS_PATH.read_text(encoding="utf-8"))
        self.assertEqual(len(vectors["reject"]), 7)
        for vector in vectors["reject"]:
            with self.subTest(vector=vector["id"]), self.assertRaises(package.PackageError):
                package.parse_json(vector["inputJson"].encode("utf-8"), vector["id"])

    def test_query_modes_are_required_nonempty_unique_known_strings_and_preserve_order(self) -> None:
        for modes in (["statement"], ["script"], ["statement", "script"], ["script", "statement"]):
            with self.subTest(valid_modes=modes):
                descriptor = query_action()
                descriptor["queryModes"] = list(modes)
                valid = package.validate_action(descriptor, ["dart"], "query")
                self.assertEqual(valid["queryModes"], modes)
                encoded = package.canonical_json(valid)
                self.assertEqual(json.loads(encoded)["queryModes"], modes)

        invalid_cases = (
            ("missing", MISSING_QUERY_MODES, r"query\.queryModes is required for query"),
            ("empty", [], r"query\.queryModes must contain 1\.\.2 strings"),
            ("duplicate", ["statement", "statement"], r"query\.queryModes contains duplicates"),
            ("unknown", ["batch"], r"query\.queryModes\[0\] has an invalid value: 'batch'"),
            ("wrong-type-string", "statement", r"query\.queryModes must contain 1\.\.2 strings"),
            ("wrong-type-null", None, r"query\.queryModes must contain 1\.\.2 strings"),
            ("wrong-type-object", {"mode": "statement"}, r"query\.queryModes must contain 1\.\.2 strings"),
            ("wrong-type-integer", 1, r"query\.queryModes must contain 1\.\.2 strings"),
            ("wrong-type-boolean", True, r"query\.queryModes must contain 1\.\.2 strings"),
            ("wrong-type-entry", ["statement", 1], r"query\.queryModes\[1\] must be a string"),
        )
        for name, modes, message in invalid_cases:
            with self.subTest(case=name), self.assertRaisesRegex(package.PackageError, message):
                descriptor = query_action()
                if modes is MISSING_QUERY_MODES:
                    del descriptor["queryModes"]
                else:
                    descriptor["queryModes"] = modes
                package.validate_action(descriptor, ["dart"], "query")

    def test_query_modes_are_forbidden_for_nonquery_actions(self) -> None:
        action_specs = (
            ("compile", "artifact", ["dart-kernel"]),
            ("run", "vm", []),
            ("analyze", "diagnostics", ["diagnostics"]),
            ("validate", "document", []),
            ("format", "document", ["formatted-document"]),
            ("preview", "document-preview", []),
        )
        for action_name, mode, outputs in action_specs:
            with self.subTest(action=action_name):
                descriptor = {
                    "action": action_name,
                    "languages": ["dart"],
                    "engine": "contract-test",
                    "mode": mode,
                    "inputs": ["source"],
                    "outputs": outputs,
                }
                if action_name == "analyze":
                    descriptor["analysisLevel"] = "syntax"
                self.assertEqual(package.validate_action(descriptor, ["dart"], action_name), descriptor)
                descriptor["queryModes"] = ["statement"]
                with self.assertRaisesRegex(
                        package.PackageError,
                        rf"{action_name}\.queryModes is forbidden for {action_name}"):
                    package.validate_action(descriptor, ["dart"], action_name)

    def test_valid_frozen_dual_platform_capability_document(self) -> None:
        self.assertEqual(package.validate_capabilities(CAPABILITIES), CAPABILITIES)
        canonical = package.canonical_json(CAPABILITIES)
        self.assertLessEqual(len(canonical), package.MAX_CAPABILITY_BYTES)

    def test_capabilities_reject_unknown_fields_enums_and_duplicate_actions(self) -> None:
        unknown_field = json.loads(json.dumps(CAPABILITIES))
        unknown_field["future"] = True
        unknown_enum = json.loads(json.dumps(CAPABILITIES))
        unknown_enum["platforms"]["android"]["actions"][0]["mode"] = "shell"
        duplicate_action = json.loads(json.dumps(CAPABILITIES))
        duplicate_action["platforms"]["android"]["actions"].append(
            json.loads(json.dumps(duplicate_action["platforms"]["android"]["actions"][0]))
        )
        duplicate_values = json.loads(json.dumps(CAPABILITIES))
        duplicate_values["platforms"]["android"]["actions"][0]["inputs"] = ["source", "source"]
        for value in (unknown_field, unknown_enum, duplicate_action, duplicate_values):
            with self.subTest(value=value), self.assertRaises(package.PackageError):
                package.validate_capabilities(value)


class OpaqueEngineTokenTests(unittest.TestCase):
    """Amendment 4 A45 at the action boundary, then the fixed Dart profile."""

    def parse_action(self, wire_token: bytes) -> dict[str, object]:
        raw = package.canonical_json(query_action()).replace(
            b'"engine":"sqlite"', b'"engine":' + wire_token)
        return package.parse_json(raw, "A45 action")

    def test_all_94_visible_ascii_characters_are_lexically_valid_engines(self) -> None:
        for codepoint in range(0x21, 0x7F):
            with self.subTest(codepoint=codepoint):
                descriptor = query_action()
                descriptor["engine"] = chr(codepoint)
                actual = package.validate_action(descriptor, ["dart"], "query")
                self.assertEqual(actual["engine"], chr(codepoint))

    def test_decoded_engine_identity_and_canonical_spelling(self) -> None:
        for expected, spellings in (
            ("!", (b'"!"', b'"\\u0021"')),
            ("/", (b'"/"', b'"\\/"', b'"\\u002f"')),
            ("!" * 64, (b'"' + b"!" * 64 + b'"', b'"' + b"\\u0021" * 64 + b'"')),
            ('"' * 64, (b'"' + b'\\"' * 64 + b'"', b'"' + b"\\u0022" * 64 + b'"')),
            ("\\" * 64, (b'"' + b"\\\\" * 64 + b'"', b'"' + b"\\u005c" * 64 + b'"')),
        ):
            canonical = []
            for spelling in spellings:
                with self.subTest(expected=expected, spelling=spelling):
                    action = package.validate_action(self.parse_action(spelling), ["dart"], "query")
                    self.assertEqual(action["engine"], expected)
                    canonical.append(package.canonical_json(action))
            self.assertTrue(all(item == canonical[0] for item in canonical))
            expected_action = query_action()
            expected_action["engine"] = expected
            self.assertEqual(canonical[0], package.canonical_json(expected_action))

    def test_engine_rejects_invalid_decoded_tokens_and_types(self) -> None:
        invalid = ["", " ", " a", "a ", "a b", "a\n", "\x7f", "\x80", "é", "中",
                   "!" * 65, '"' * 65, "\\" * 65, None, 1, 1.5, True, [], {}]
        invalid.extend(chr(value) for value in range(0x20))
        for value in invalid:
            with self.subTest(value=value), self.assertRaises(package.PackageError):
                action = query_action()
                action["engine"] = value
                package.validate_action(action, ["dart"], "query")
        for wire_token in (b'"' + b"\\u0021" * 65 + b'"', b'"valid\\n"', b'"\\u0000"'):
            with self.subTest(wire_token=wire_token), self.assertRaises(package.PackageError):
                package.validate_action(self.parse_action(wire_token), ["dart"], "query")

    def test_engine_case_and_percent_spellings_remain_distinct(self) -> None:
        for left, right in (("A", "a"), ("/", "%2F")):
            with self.subTest(left=left, right=right):
                canonical = []
                for engine in (left, right):
                    action = query_action()
                    action["engine"] = engine
                    actual = package.validate_action(action, ["dart"], "query")
                    self.assertEqual(actual["engine"], engine)
                    canonical.append(package.canonical_json(actual))
                self.assertNotEqual(*canonical)

    def test_complete_dart_profiles_keep_their_fixed_advertised_engines(self) -> None:
        self.assertEqual(package.validate_capabilities(CAPABILITIES), CAPABILITIES)
        for platform, index in (("android", 0), ("android", 1), ("ohos", 0)):
            for engine in ("!", "../x", "DART-3.13.5", "portable-Dart", "/", "%2F"):
                with self.subTest(platform=platform, index=index, engine=engine):
                    capabilities = json.loads(json.dumps(CAPABILITIES))
                    action = capabilities["platforms"][platform]["actions"][index]
                    action["engine"] = engine
                    self.assertEqual(package.validate_action(action, ["dart"], "action")["engine"], engine)
                    with self.assertRaisesRegex(package.PackageError, "Dart capabilities differ"):
                        package.validate_capabilities(capabilities)

    def test_token_rule_does_not_widen_other_action_fields(self) -> None:
        for field, value in (("future", True), ("inputs", ["../x"]),
                             ("commands", ["../x"]), ("mode", "../x")):
            with self.subTest(field=field), self.assertRaises(package.PackageError):
                action = query_action()
                action["engine"] = "../x"
                action[field] = value
                package.validate_action(action, ["dart"], "query")


class OpaqueArchiveIdentityTests(unittest.TestCase):
    """A45 through the full two-ABI installed manifest and final APK payload."""

    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="qfli-opaque-archive-")
        self.root = Path(self.temp.name)
        self.fixture = make_package_fixture(self.root, package, CAPABILITIES)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def validate_manifest(self) -> dict[str, object]:
        raw = self.fixture["manifestBytes"]
        self.assertEqual(raw, package.canonical_json(self.fixture["manifest"]))
        self.assertEqual(self.fixture["prepared"]["manifestSha256"], sha256(raw))
        return package.validate_installed_manifest(
            package.parse_json(raw, "A45 manifest"), self.fixture["prepared"], self.fixture["preparedDir"])

    def check_apk(self) -> dict[str, object]:
        apk = self.root / "opaque-ids.apk"
        write_apk_fixture(apk, self.fixture)
        return package.check_apk_payload(apk, self.fixture["preparedDir"], self.fixture["prepared"])

    def test_all_94_visible_ascii_archive_ids_resolve_exact_references(self) -> None:
        original_paths = [item["assetPath"] for item in self.fixture["manifest"]["assets"]["archives"]]
        for codepoint in range(0x21, 0x7F):
            with self.subTest(codepoint=codepoint):
                rename_fixture_archives(self.fixture, {"arm64-v8a": chr(codepoint), "x86_64": "other"})
                manifest = self.validate_manifest()
                self.assertEqual(manifest["assets"]["archives"][0]["id"], chr(codepoint))
                self.assertEqual([item["assetPath"] for item in manifest["assets"]["archives"]], original_paths)

    def test_punctuation_and_64_character_ids_pass_complete_apk_checks(self) -> None:
        original_payload = self.check_apk()
        for value in ("../x", "/", "\\", '"', ":", "!" * 64, '"' * 64, "\\" * 64):
            with self.subTest(value=value):
                rename_fixture_archives(self.fixture, {"arm64-v8a": "other", "x86_64": value})
                manifest = self.validate_manifest()
                self.assertEqual(manifest["assets"]["archives"][1]["id"], value)
                report = self.check_apk()
                for key in ("abis", "nativeFiles", "assetFiles"):
                    self.assertEqual(report[key], original_payload[key])

    def test_escaped_id_and_reference_spellings_have_identical_canonical_identity(self) -> None:
        for identity, spellings in (
            ("!", (b'"!"', b'"\\u0021"')),
            ("/", (b'"/"', b'"\\/"', b'"\\u002f"')),
            ("!" * 64, (b'"' + b"!" * 64 + b'"', b'"' + b"\\u0021" * 64 + b'"')),
        ):
            canonical = []
            rename_fixture_archives(self.fixture, {"arm64-v8a": "token-placeholder", "x86_64": "other"})
            source = self.fixture["manifestBytes"]
            for spelling in spellings:
                with self.subTest(identity=identity, spelling=spelling):
                    raw = source.replace(b'"id":"token-placeholder"', b'"id":' + spelling)
                    raw = raw.replace(b'"archive":"token-placeholder"', b'"archive":' + spelling)
                    self.fixture["manifest"] = package.parse_json(raw, "A45 escaped manifest")
                    sync_fixture_manifest(self.fixture)
                    manifest = self.validate_manifest()
                    self.assertEqual(manifest["assets"]["archives"][0]["id"], identity)
                    canonical.append(self.fixture["manifestBytes"])
            self.assertTrue(all(item == canonical[0] for item in canonical))

    def test_invalid_ids_and_refs_reject_the_complete_manifest(self) -> None:
        invalid = ["", " ", " a", "a ", "a b", "a\n", "\x7f", "\x80", "é", "中",
                   "!" * 65, '"' * 65, "\\" * 65, None, 1, 1.5, True, [], {}]
        invalid.extend(chr(value) for value in range(0x20))
        for value in invalid:
            for target in ("id", "reference"):
                with self.subTest(value=value, target=target):
                    rename_fixture_archives(self.fixture, {"arm64-v8a": "left", "x86_64": "right"})
                    manifest = self.fixture["manifest"]
                    if target == "id":
                        manifest["assets"]["archives"][0]["id"] = value
                    else:
                        manifest["assets"]["files"][0]["source"]["archive"] = value
                    with self.assertRaises(package.PackageError):
                        package.validate_installed_manifest(
                            manifest, self.fixture["prepared"], self.fixture["preparedDir"])
        rename_fixture_archives(self.fixture, {"arm64-v8a": "token-placeholder", "x86_64": "other"})
        raw = self.fixture["manifestBytes"].replace(
            b'"id":"token-placeholder"', b'"id":"' + b"\\u0021" * 65 + b'"')
        with self.assertRaises(package.PackageError):
            package.validate_installed_manifest(package.parse_json(raw, "A45 long escaped ID"),
                                               self.fixture["prepared"], self.fixture["preparedDir"])

    def test_case_and_percent_spelling_are_distinct_valid_archive_identities(self) -> None:
        for left, right in (("A", "a"), ("/", "%2F")):
            with self.subTest(left=left, right=right):
                rename_fixture_archives(self.fixture, {"arm64-v8a": left, "x86_64": right})
                self.validate_manifest()
                self.assertEqual(self.check_apk()["abis"], ["arm64-v8a", "x86_64"])

    def test_missing_wrongcase_percent_decoded_and_cross_abi_refs_are_rejected(self) -> None:
        for left, right, reference in (("A", "B", "missing"), ("A", "B", "a"),
                                       ("/", "%2F", "%2f"), ("/", "%2F", "%2F"),
                                       ("A", "a", "a")):
            with self.subTest(left=left, right=right, reference=reference):
                rename_fixture_archives(self.fixture, {"arm64-v8a": left, "x86_64": right})
                self.fixture["manifest"]["assets"]["files"][0]["source"]["archive"] = reference
                sync_fixture_manifest(self.fixture)
                with self.assertRaisesRegex(package.PackageError, "does not resolve to its declared ABI archive"):
                    self.validate_manifest()

    def test_duplicate_decoded_ids_reject_alternate_json_escape_spellings(self) -> None:
        for token, spelling in (("!", b'"\\u0021"'), ("/", b'"\\/"')):
            with self.subTest(token=token):
                rename_fixture_archives(self.fixture, {"arm64-v8a": token, "x86_64": token})
                raw = self.fixture["manifestBytes"].replace(
                    b'"id":' + package.canonical_json(token), b'"id":' + spelling, 1)
                parsed = package.parse_json(raw, "A45 duplicate decoded IDs")
                self.assertEqual(parsed["assets"]["archives"][0]["id"], parsed["assets"]["archives"][1]["id"])
                with self.assertRaisesRegex(package.PackageError, "must be globally unique"):
                    package.validate_installed_manifest(parsed, self.fixture["prepared"], self.fixture["preparedDir"])

    def test_opaque_id_does_not_relax_asset_entry_or_destination_paths(self) -> None:
        rename_fixture_archives(self.fixture, {"arm64-v8a": "../x", "x86_64": "\\"})
        self.validate_manifest()
        for path in ("../x", "/", "\\", ":", "dart-sdk/../x"):
            for target in ("assetPath", "entry", "destination"):
                with self.subTest(path=path, target=target):
                    manifest = json.loads(json.dumps(self.fixture["manifest"]))
                    if target == "assetPath":
                        manifest["assets"]["archives"][0]["assetPath"] = path
                    elif target == "entry":
                        manifest["assets"]["files"][0]["source"]["entry"] = path
                    else:
                        manifest["assets"]["files"][0]["path"] = path
                    with self.assertRaises(package.PackageError):
                        package.validate_installed_manifest(manifest, self.fixture["prepared"], self.fixture["preparedDir"])

    def test_opaque_id_does_not_widen_closed_archive_or_version_fields(self) -> None:
        rename_fixture_archives(self.fixture, {"arm64-v8a": "../x", "x86_64": ":"})
        for mutation in ("unknown-key", "version"):
            with self.subTest(mutation=mutation):
                manifest = json.loads(json.dumps(self.fixture["manifest"]))
                if mutation == "unknown-key":
                    manifest["assets"]["archives"][0]["future"] = True
                else:
                    manifest["assets"]["version"] = "../x"
                with self.assertRaises(package.PackageError):
                    package.validate_installed_manifest(manifest, self.fixture["prepared"], self.fixture["preparedDir"])


class PathAndZipBoundaryTests(unittest.TestCase):
    def test_canonical_path_rejects_links_traversal_and_ambiguous_components(self) -> None:
        self.assertEqual(package.canonical_path("dart-sdk/lib/core.dart", "path"), "dart-sdk/lib/core.dart")
        for value in ("", "/absolute", "C:/drive", "dart-sdk/../escape", "dart-sdk//file", "dart-sdk/./file", r"dart-sdk\\file", "dart-sdk/file\x00"):
            with self.subTest(value=value), self.assertRaises(package.PackageError):
                package.canonical_path(value, "path")

    def test_path_set_catches_duplicate_and_nonadjacent_prefix_conflict(self) -> None:
        with self.assertRaises(package.PackageError):
            package.check_path_set(["dart-sdk/a", "dart-sdk/a-keep", "dart-sdk/a/file"], "regression")
        with self.assertRaises(package.PackageError):
            package.check_path_set(["same", "same"], "duplicate")
        with self.assertRaises(package.PackageError):
            package.check_path_set(["root/dir", "root/dir/file"], "prefix")

    def test_selected_abi_plus_common_file_link_conflicts_are_rejected(self) -> None:
        files = [{"abi": "common", "path": "dart-sdk/a"}]
        links = [{"abi": "x86_64", "path": "dart-sdk/a/file"}]
        with self.assertRaises(package.PackageError):
            package.validate_asset_layout(files, links)
        with self.assertRaises(package.PackageError):
            package.validate_asset_layout([], [
                {"abi": "arm64-v8a", "path": "dart-sdk/a"},
                {"abi": "arm64-v8a", "path": "dart-sdk/a/file"},
            ])

    def test_cross_exclusive_abi_duplicate_path_is_allowed(self) -> None:
        package.validate_asset_layout(
            [{"abi": "arm64-v8a", "path": "dart-sdk/lib"}],
            [{"abi": "x86_64", "path": "dart-sdk/lib", "nativeFile": "libdart.so"}],
        )

    def test_zip_rejects_traversal_duplicate_symlink_and_embedded_elf(self) -> None:
        bad_cases = (
            [("../escape", b"x")],
            [("dart/file", b"a"), ("dart/file", b"b")],
            [("dart/link", b"target")],
            [("dart/native.so", b"\x7fELFnot-data")],
        )
        for index, entries in enumerate(bad_cases):
            with self.subTest(entries=entries), tempfile.TemporaryDirectory() as temp:
                path = Path(temp) / f"{index}.zip"
                write_zip(path, entries, symlink_name="dart/link" if index == 2 else None)
                with self.assertRaises(package.PackageError):
                    package.zip_regular_entries(path, check_elf=True)

    def test_data_archive_canonicalizer_sorts_and_rechecks_payload(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "source.zip"
            target = Path(temp) / "canonical.zip"
            write_zip(source, [("z/file", b"z"), ("a/file", b"a")])
            records = [
                {"path": "z/file", "size": 1, "sha256": sha256(b"z")},
                {"path": "a/file", "size": 1, "sha256": sha256(b"a")},
            ]
            package.canonicalize_data_archive(source, target, records)
            actual = package.zip_regular_entries(target, check_elf=True, require_sorted=True)
            self.assertEqual([item["path"] for item in actual], ["a/file", "z/file"])
            self.assertEqual({item["path"]: item["sha256"] for item in actual}, {item["path"]: item["sha256"] for item in records})


class ElfBoundaryTests(unittest.TestCase):
    def _inspect(self, data: bytes, abi: str = "x86_64") -> dict[str, object]:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "fixture.elf"
            path.write_bytes(data)
            return package.inspect_elf(path, abi)

    def test_synthetic_pie_has_entry_interpreter_and_16k_load(self) -> None:
        info = self._inspect(synthetic_elf("x86_64", kind="pie", needed=("libc.so",)))
        self.assertEqual(info["kind"], "pie")
        self.assertEqual(info["interpreter"], "/system/bin/linker64")
        self.assertEqual(info["needed"], ["libc.so"])

    def test_synthetic_pie_without_df_1_pie_marker_is_valid_for_both_abis(self) -> None:
        for abi in ("arm64-v8a", "x86_64"):
            for flags_1 in (None, DF_1_NOW):
                with self.subTest(abi=abi, flags_1=flags_1):
                    info = self._inspect(
                        synthetic_elf(abi, kind="pie", pie_flags_1=flags_1), abi=abi)
                    self.assertEqual(info["kind"], "pie")
                    self.assertEqual(info["interpreter"], "/system/bin/linker64")
                    self.assertNotEqual(info["entry"], 0)

    def test_elf_rejects_wrong_abi_and_entry_beyond_file_backed_executable_segment(self) -> None:
        with self.assertRaises(package.PackageError):
            self._inspect(synthetic_elf("x86_64", kind="pie"), abi="arm64-v8a")
        with self.assertRaises(package.PackageError):
            self._inspect(synthetic_elf("x86_64", kind="pie", entry_outside_file_bytes=True))
        with self.assertRaises(package.PackageError):
            self._inspect(synthetic_elf("x86_64", kind="pie", entry_outside_file_bytes=True,
                                        pie_flags_1=DF_1_NOW))

    def test_elf_rejects_textrel_and_unapproved_runpath(self) -> None:
        with self.assertRaises(package.PackageError):
            self._inspect(synthetic_elf("x86_64", kind="shared", textrel=True))
        for tag in (package.ElfReader.DT_RPATH, package.ElfReader.DT_RUNPATH):
            with self.subTest(tag=tag), self.assertRaises(package.PackageError):
                self._inspect(synthetic_elf("x86_64", kind="shared", search_tag=tag, search_path="/tmp/untrusted"))

    def test_elf_rejects_unaligned_load_and_wrong_interpreter(self) -> None:
        with self.assertRaises(package.PackageError):
            self._inspect(synthetic_elf("x86_64", kind="pie", load_alignment=4096))
        with self.assertRaises(package.PackageError):
            self._inspect(synthetic_elf("x86_64", kind="pie", interpreter="/lib64/ld-linux.so.2"))
        with self.assertRaises(package.PackageError):
            self._inspect(synthetic_elf("x86_64", kind="pie", interpreter="/lib64/ld-linux.so.2",
                                        pie_flags_1=DF_1_NOW))
        for elf_type in (1, 2):
            with self.subTest(elf_type=elf_type), self.assertRaises(package.PackageError):
                self._inspect(synthetic_elf("x86_64", kind="pie", elf_type=elf_type,
                                            pie_flags_1=DF_1_NOW))


class SdkInventoryTests(unittest.TestCase):
    def test_locked_sdk_inspector_repairs_approved_alias_and_omits_sym(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            package_path = Path(temp) / "fixture.deb"
            package_path.write_bytes(b"dpkg-deb input placeholder")
            stream = io.BytesIO(make_sdk_tar())

            class FakeProcess:
                stdout = stream
                returncode = 0

                def wait(self) -> int:
                    return 0

                def kill(self) -> None:
                    raise AssertionError("unexpected kill")

            with mock.patch.object(package.subprocess, "Popen", return_value=FakeProcess()):
                inventory = package.inspect_sdk_package(package_path)
            alias = "lib/_internal/vm_platform_strong.dill"
            target = "lib/_internal/vm_platform.dill"
            self.assertEqual(inventory[alias], inventory[target])
            self.assertNotIn("lib/_internal/kernel.sym", inventory)

    def test_stage_inventory_compares_exact_native_and_data_bytes(self) -> None:
        dartvm = b"dartvm executable bytes"
        aot = b"dartaotruntime executable bytes"
        data = b"vm platform data"
        package_records = {
            "bin/dartvm": {"elf": True, "size": len(dartvm), "sha256": sha256(dartvm)},
            "bin/dartaotruntime": {"elf": True, "size": len(aot), "sha256": sha256(aot)},
            "lib/core/core.dart": {"elf": False, "size": len(data), "sha256": sha256(data)},
        }
        stage = {"libraries": [
            {"path": "bin/dartvm", "library": "libqfli_dartvm.so"},
            {"path": "bin/dartaotruntime", "library": "libqfli_dart_bin_dartaotruntime.so"},
        ]}
        entries = [{"path": "lib/core/core.dart", "size": len(data), "sha256": sha256(data)}]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "libqfli_dartvm.so").write_bytes(dartvm)
            (root / "libqfli_dart_bin_dartaotruntime.so").write_bytes(aot)
            package.verify_sdk_stage_sources(package_records, stage, entries, root, "x86_64")
            (root / "libqfli_dart_bin_dartaotruntime.so").write_bytes(b"changed")
            with self.assertRaisesRegex(package.PackageError, "Staged SDK bytes differ from the locked package"):
                package.verify_sdk_stage_sources(package_records, stage, entries, root, "x86_64")
            with self.assertRaises(package.PackageError):
                package.verify_sdk_stage_sources(package_records, stage, entries[:-1], root, "x86_64")


class SdkStageLoaderTests(unittest.TestCase):
    ABI = "x86_64"
    SDK_LIBRARIES = (
        ("bin/dartvm", "libqfli_dartvm.so"),
        ("bin/dartaotruntime", "libqfli_dart_bin_dartaotruntime.so"),
    )
    REQUIRED_ADAPTERS = ("libqfli_toolchain.so", "libqfli_dart_command.so")

    def create_stage(self, root: Path, *, libraries: tuple[tuple[str, str], ...] | None = None,
                     adapters: tuple[str, ...] | None = None,
                     extra_native: tuple[str, ...] = ()) -> tuple[Path, Path]:
        sdk_stage = root / "sdk-stage"
        native_stage = root / "native-stage"
        assets = sdk_stage / "assets"
        native_root = native_stage / "jniLibs" / self.ABI
        assets.mkdir(parents=True)
        native_root.mkdir(parents=True)
        selected_libraries = self.SDK_LIBRARIES if libraries is None else libraries
        selected_adapters = self.REQUIRED_ADAPTERS if adapters is None else adapters
        for _, name in selected_libraries:
            (native_root / name).write_bytes(synthetic_elf(self.ABI, kind="pie"))
        for name in selected_adapters:
            (native_root / name).write_bytes(synthetic_elf(self.ABI, kind="pie"))
        for name in extra_native:
            (native_root / name).write_bytes(synthetic_elf(self.ABI, kind="pie"))
        write_zip(assets / f"dart-sdk-{self.ABI}.zip", [("lib/core/core.dart", b"library core;")])
        stage = {
            "version": 1,
            "id": f"android-{self.ABI}-{'a' * 64}",
            "sdkVersion": package.SDK_VERSION,
            "libraries": [{"path": source, "library": name}
                          for source, name in selected_libraries],
        }
        (assets / f"dart-sdk-{self.ABI}.json").write_bytes(package.canonical_json(stage))
        return sdk_stage, native_stage

    def test_load_accepts_exact_sdk_names_both_executables_and_required_adapters(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            sdk_stage, native_stage = self.create_stage(Path(temp))
            stage, data_zip, entries, sdk_files = package.load_sdk_stage(
                sdk_stage, native_stage, self.ABI)
            self.assertEqual({item["path"] for item in stage["libraries"]},
                             {"bin/dartvm", "bin/dartaotruntime"})
            self.assertEqual(set(sdk_files), {
                "libqfli_dartvm.so", "libqfli_dart_bin_dartaotruntime.so"})
            self.assertEqual([item["path"] for item in entries], ["lib/core/core.dart"])
            native_names = {path.name for path in (native_stage / "jniLibs" / self.ABI).iterdir()}
            self.assertEqual(native_names, set(self.REQUIRED_ADAPTERS) | set(sdk_files))
            package_records = {
                source: {"elf": True, "size": sdk_files[name].stat().st_size,
                         "sha256": sha256(sdk_files[name].read_bytes())}
                for source, name in self.SDK_LIBRARIES
            }
            package_records.update({
                item["path"]: {"elf": False, "size": item["size"], "sha256": item["sha256"]}
                for item in entries
            })
            package.verify_sdk_stage_sources(
                package_records, stage, entries,
                native_stage / "jniLibs" / self.ABI, self.ABI)
            self.assertTrue(data_zip.is_file())

    def test_load_rejects_wrong_stage_name_missing_executable_and_adapter(self) -> None:
        invalid_fixtures = (
            ("wrong-name", (("bin/dartvm", "libqfli_dart_lib_dart.so"),
                             self.SDK_LIBRARIES[1]), self.REQUIRED_ADAPTERS, (),
             "does not follow stage.ps1"),
            ("missing-executable", (self.SDK_LIBRARIES[0],), self.REQUIRED_ADAPTERS, (),
             "omits required executable source"),
            ("missing-adapter", self.SDK_LIBRARIES, ("libqfli_toolchain.so",), (),
             "staging inventory differs"),
            ("unexpected-native", self.SDK_LIBRARIES, self.REQUIRED_ADAPTERS,
             ("libqfli_dart_bin_dartvm.so",), "staging inventory differs"),
        )
        for name, libraries, adapters, extra_native, message in invalid_fixtures:
            with self.subTest(case=name), tempfile.TemporaryDirectory() as temp:
                sdk_stage, native_stage = self.create_stage(
                    Path(temp), libraries=libraries, adapters=adapters,
                    extra_native=extra_native)
                with self.assertRaisesRegex(package.PackageError, message):
                    package.load_sdk_stage(sdk_stage, native_stage, self.ABI)


class StageScriptRoundTripTests(unittest.TestCase):
    """Run the real stage.ps1 bytes against a synthetic SDK inside a temp root."""

    ABI = "x86_64"
    SCRIPT = ROOT / "native" / "dart-sdk" / "android" / "stage.ps1"
    SDK_FILES = (
        ("bin/dartvm", synthetic_elf(ABI, kind="pie")),
        ("bin/dart", b"#!/system/bin/sh\nexec dartvm.precompiled\n"),
        ("bin/dartaotruntime", synthetic_elf(ABI, kind="pie")),
        ("lib/core/core.dart", b"library core;\n"),
        ("lib/_internal/vm_platform.dill", b"vm platform data\n"),
        ("LICENSE", b"Dart SDK license\n"),
        ("version", b"3.13.5\n"),
        (".last_build_id", b"last build id\n"),
        (".hidden/notes.txt", b"hidden directory data\n"),
        ("bin/resources/devtools/.last_build_id", b"nested devtools build id\n"),
        ("lib/_internal/kernel.sym", b"symbols that stage.ps1 omits\n"),
    )

    def stage_synthetic_sdk(self, root: Path) -> Path:
        sdk = root / "sdk"
        for relative, data in self.SDK_FILES:
            path = sdk / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        # The stage.ps1 repo root is PSScriptRoot/../../..; place the identical
        # script bytes so that resolution lands inside this temporary root.
        script = root / "native" / "dart-sdk" / "android" / "stage.ps1"
        script.parent.mkdir(parents=True)
        shutil.copyfile(self.SCRIPT, script)
        self.assertEqual(script.read_bytes(), self.SCRIPT.read_bytes())
        return root / "native" / "build" / "android"

    def test_byte_identical_stage_script_round_trips_exact_native_and_data_bytes(self) -> None:
        with tempfile.TemporaryDirectory(prefix="qfli-stage-script-") as temp:
            root = Path(temp)
            stage_root = self.stage_synthetic_sdk(root)
            pwsh = shutil.which("pwsh")
            self.assertIsNotNone(pwsh, "stage.ps1 requires the hosted pwsh tool")
            completed = subprocess.run(  # noqa: S603 - fixed interpreter and script path
                [pwsh, "-NoProfile", "-NonInteractive", "-File",
                 str(root / "native" / "dart-sdk" / "android" / "stage.ps1"),
                 "-Abi", self.ABI, "-Sdk", str(root / "sdk")],
                capture_output=True, text=True, check=False, timeout=60)
            self.assertEqual(completed.returncode, 0, completed.stderr)

            sources = dict(self.SDK_FILES)
            expected_libraries = {
                "libqfli_dartvm.so": "bin/dartvm",
                "libqfli_dart_bin_dartaotruntime.so": "bin/dartaotruntime",
            }
            native_root = stage_root / "jniLibs" / self.ABI
            self.assertEqual({path.name for path in native_root.iterdir()},
                             set(expected_libraries))
            for name, source in expected_libraries.items():
                self.assertEqual((native_root / name).read_bytes(), sources[source])

            expected_data = {path: data for path, data in sources.items()
                             if path not in expected_libraries.values()
                             and not path.endswith(".sym")}
            self.assertIn(".last_build_id", expected_data)
            self.assertIn(".hidden/notes.txt", expected_data)
            self.assertIn("bin/resources/devtools/.last_build_id", expected_data)
            assets = stage_root / "assets"
            data_zip = assets / f"dart-sdk-{self.ABI}.zip"
            entries = package.zip_regular_entries(data_zip, check_elf=False)
            self.assertEqual({entry["path"] for entry in entries}, set(expected_data))
            with zipfile.ZipFile(data_zip, "r") as archive:
                for path, data in expected_data.items():
                    with self.subTest(path=path):
                        self.assertEqual(archive.read(path), data)

            stage = package.parse_json((assets / f"dart-sdk-{self.ABI}.json").read_bytes(),
                                       "synthetic stage")
            self.assertEqual(stage["version"], 1)
            self.assertEqual(stage["sdkVersion"], "3.13.5")
            self.assertEqual({item["path"]: item["library"] for item in stage["libraries"]},
                             {source: name for name, source in expected_libraries.items()})
            for item in stage["libraries"]:
                self.assertEqual(item["library"], package.sdk_library_name(item["path"]))

            # Locked-package view of the same inventory: ELF sources are native,
            # every remaining non-.sym source is private data.
            package_records = {
                path: {"elf": data.startswith(b"\x7fELF"), "size": len(data),
                       "sha256": sha256(data)}
                for path, data in sources.items() if not path.endswith(".sym")
            }
            self.assertEqual(set(package_records), set(expected_data) | set(expected_libraries.values()))
            package.verify_sdk_stage_sources(package_records, stage, entries, native_root, self.ABI)


class NativeKindClassificationTests(unittest.TestCase):
    SDK_EXECUTABLES = {
        "bin/dartvm": "libqfli_dartvm.so",
        "bin/dartaotruntime": "libqfli_dart_bin_dartaotruntime.so",
    }
    ADAPTERS = ("libqfli_toolchain.so", "libqfli_dart_command.so")

    def create_native_inventory(self, root: Path, *, wrong_sdk_kind: str | None = None
                                ) -> tuple[list[dict[str, object]], dict[str, Path]]:
        records: list[dict[str, object]] = []
        roots: dict[str, Path] = {}
        for abi in package.ABIS:
            native_root = root / abi
            native_root.mkdir()
            roots[abi] = native_root
            files = [(name, "pie") for name in self.SDK_EXECUTABLES.values()]
            files.extend((name, "pie") for name in self.ADAPTERS)
            if wrong_sdk_kind is not None:
                wrong_name = self.SDK_EXECUTABLES[wrong_sdk_kind]
                files = [(name, "shared" if name == wrong_name else kind)
                         for name, kind in files]
            for name, kind in files:
                data = synthetic_elf(abi, kind=kind)
                (native_root / name).write_bytes(data)
                records.append({"file": name, "abi": abi, "kind": kind,
                                "size": len(data), "sha256": sha256(data)})
        records.sort(key=lambda item: (item["abi"], item["file"]))
        return records, roots

    def test_sdk_executable_source_names_are_required_to_be_pie(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            records, roots = self.create_native_inventory(Path(temp))
            package.validate_native_set(records, roots)

    def test_sdk_shared_object_kind_cannot_masquerade_as_executable_source(self) -> None:
        for source in self.SDK_EXECUTABLES:
            with self.subTest(source=source), tempfile.TemporaryDirectory() as temp:
                records, roots = self.create_native_inventory(Path(temp), wrong_sdk_kind=source)
                with self.assertRaisesRegex(package.PackageError,
                                            "Known Android SDK executable source is not PIE"):
                    package.validate_native_set(records, roots)


class CompletePackageInventoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="qfli-package-inventory-")
        self.root = Path(self.temp.name)
        self.fixture = make_package_fixture(self.root, package, CAPABILITIES)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_complete_dual_abi_manifest_and_canonical_apk_inventory(self) -> None:
        prepared_dir = self.fixture["preparedDir"]
        manifest = self.fixture["manifest"]
        package.validate_installed_manifest(manifest, self.fixture["prepared"], prepared_dir)
        apk = self.root / "complete.apk"
        write_apk_fixture(apk, self.fixture)
        report = package.check_apk_payload(apk, prepared_dir, self.fixture["prepared"])
        self.assertEqual(report["abis"], ["arm64-v8a", "x86_64"])
        self.assertEqual(report["nativeFiles"], 8)
        self.assertEqual(report["assetFiles"], 4)
        self.assertEqual(report["apkSha256"], sha256(apk.read_bytes()))

    def test_apk_rejects_dex_magic_and_java_extensions(self) -> None:
        base_apk = self.root / "valid-base.apk"
        write_apk_fixture(base_apk, self.fixture)
        with zipfile.ZipFile(base_apk, "r") as baseline:
            baseline_entries = [(info.filename, baseline.read(info.filename))
                                for info in baseline.infolist()]

        cases = (
            ("payload.bin", b"dex\n035\x00"),
            ("runtime.class", b"Java class bytes"),
            ("renamed.dex", b"non-DEX file bytes"),
            ("dependencies.jar", b"JAR file bytes"),
            ("classes2.dex", b"non-DEX multidex member"),
        )
        for member_name, payload in cases:
            with self.subTest(member=member_name):
                apk = self.root / f"rejected-{member_name.replace('.', '-')}.apk"
                write_zip(apk, [*baseline_entries, (member_name, payload)])

                with zipfile.ZipFile(apk, "r") as candidate:
                    names = [info.filename for info in candidate.infolist()]
                    self.assertEqual(len(names), len(set(names)))
                    self.assertEqual(candidate.read(member_name), payload)

                with self.assertRaises(package.PackageError) as caught:
                    package.check_apk_payload(
                        apk, self.fixture["preparedDir"], self.fixture["prepared"])
                self.assertEqual(
                    str(caught.exception),
                    f"Standalone extension contains DEX/Java payload: {member_name}")

    def test_manifest_rejects_archive_file_mismatch_and_missing_abi(self) -> None:
        for mutation in ("wrong_archive", "missing_abi"):
            fixture = make_package_fixture(self.root / mutation, package, CAPABILITIES)
            manifest = fixture["manifest"]
            if mutation == "wrong_archive":
                manifest["assets"]["files"][0]["source"]["archive"] = "unknown-sdk-archive"
            else:
                manifest["nativeFiles"] = [item for item in manifest["nativeFiles"]
                                           if item["abi"] != "arm64-v8a"]
                fixture["prepared"]["nativeFiles"] = manifest["nativeFiles"]
            with self.subTest(mutation=mutation), self.assertRaises(package.PackageError):
                package.validate_installed_manifest(manifest, fixture["prepared"], fixture["preparedDir"])

    def test_dart_launcher_accepts_mixed_per_abi_data_and_native_link_layout(self) -> None:
        fixture = make_package_fixture(
            self.root / "mixed-dart-layout",
            package,
            CAPABILITIES,
            dart_layout={"arm64-v8a": "data", "x86_64": "link"},
        )
        package.validate_installed_manifest(
            fixture["manifest"], fixture["prepared"], fixture["preparedDir"])
        files = fixture["manifest"]["assets"]["files"]
        links = fixture["manifest"]["assets"]["links"]
        self.assertIn(("arm64-v8a", "dart-sdk/bin/dart"),
                      {(item["abi"], item["path"]) for item in files})
        self.assertNotIn(("arm64-v8a", "dart-sdk/bin/dart"),
                         {(item["abi"], item["path"]) for item in links})
        self.assertNotIn(("x86_64", "dart-sdk/bin/dart"),
                         {(item["abi"], item["path"]) for item in files})
        self.assertIn({"abi": "x86_64", "path": "dart-sdk/bin/dart",
                       "nativeFile": "libqfli_dart_bin_dart.so"}, links)

    def test_dart_launcher_missing_for_either_abi_is_rejected_with_selected_abi(self) -> None:
        for missing_abi in ("arm64-v8a", "x86_64"):
            other_abi = "x86_64" if missing_abi == "arm64-v8a" else "arm64-v8a"
            fixture = make_package_fixture(
                self.root / f"missing-dart-{missing_abi}", package, CAPABILITIES,
                dart_layout={missing_abi: "missing", other_abi: "data"},
            )
            with self.subTest(abi=missing_abi), self.assertRaisesRegex(
                    package.PackageError,
                    rf"Selected {missing_abi} SDK layout is missing required source: dart-sdk/bin/dart"):
                package.validate_installed_manifest(
                    fixture["manifest"], fixture["prepared"], fixture["preparedDir"])

    def test_dart_launcher_dangling_and_wrong_target_links_are_rejected(self) -> None:
        for mutation in ("dangling", "wrong-target"):
            fixture = make_package_fixture(
                self.root / f"invalid-dart-link-{mutation}", package, CAPABILITIES,
                dart_layout={"arm64-v8a": "link", "x86_64": "data"},
            )
            link = next(item for item in fixture["manifest"]["assets"]["links"]
                        if item["abi"] == "arm64-v8a" and item["path"] == "dart-sdk/bin/dart")
            if mutation == "dangling":
                link["nativeFile"] = "libqfli_dart_bin_dart_missing.so"
                expected = "Host-created link does not reference an inventoried same-ABI native file"
            else:
                link["nativeFile"] = "libqfli_dartvm.so"
                expected = "Dart SDK native link identity is not canonical"
            with self.subTest(mutation=mutation), self.assertRaisesRegex(
                    package.PackageError, expected):
                package.validate_installed_manifest(
                    fixture["manifest"], fixture["prepared"], fixture["preparedDir"])

    def test_dart_launcher_file_link_destination_collision_is_rejected(self) -> None:
        fixture = make_package_fixture(
            self.root / "dart-file-link-collision", package, CAPABILITIES)
        library = package.sdk_library_name("bin/dart")
        native_bytes = synthetic_elf("arm64-v8a", kind="pie")
        native_path = fixture["preparedDir"] / "jniLibs" / "arm64-v8a" / library
        native_path.write_bytes(native_bytes)
        fixture["manifest"]["nativeFiles"].append({
            "file": library,
            "abi": "arm64-v8a",
            "kind": "pie",
            "size": len(native_bytes),
            "sha256": sha256(native_bytes),
        })
        fixture["manifest"]["nativeFiles"].sort(
            key=lambda item: (str(item["abi"]), str(item["file"])))
        fixture["prepared"]["nativeFiles"] = fixture["manifest"]["nativeFiles"]
        fixture["manifest"]["assets"]["links"].append({
            "path": "dart-sdk/bin/dart",
            "nativeFile": library,
            "abi": "arm64-v8a",
        })
        fixture["manifest"]["assets"]["links"].sort(
            key=lambda item: (str(item["abi"]), str(item["path"])))
        with self.assertRaisesRegex(package.PackageError, "contains duplicate destinations"):
            package.validate_installed_manifest(
                fixture["manifest"], fixture["prepared"], fixture["preparedDir"])

    def test_apk_rejects_post_inventory_native_byte_change(self) -> None:
        apk = self.root / "changed.apk"
        original = self.fixture["prepared"]["nativeFiles"][0]
        member_name = f"lib/{original['abi']}/{original['file']}"
        original_bytes = (self.fixture["preparedDir"] / "jniLibs" /
                          original["abi"] / original["file"]).read_bytes()
        replacement = bytearray(original_bytes)
        replacement[-1] ^= 1
        self.assertNotEqual(bytes(replacement), original_bytes)

        entries: list[tuple[str, bytes]] = []
        base_apk = self.root / "unique-members-base.apk"
        write_apk_fixture(base_apk, self.fixture)
        with zipfile.ZipFile(base_apk, "r") as base:
            for info in base.infolist():
                data = base.read(info.filename)
                entries.append((info.filename,
                                bytes(replacement) if info.filename == member_name else data))
        write_zip(apk, entries)

        with zipfile.ZipFile(apk, "r") as rebuilt:
            names = [info.filename for info in rebuilt.infolist()]
            self.assertEqual(len(names), len(set(names)))
            self.assertEqual(rebuilt.read(member_name), bytes(replacement))
        with self.assertRaisesRegex(package.PackageError,
                                    "Final APK native bytes differ from post-strip inventory"):
            package.check_apk_payload(apk, self.fixture["preparedDir"], self.fixture["prepared"])


class StrictMetadataTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="qfli-metadata-")
        self.root = Path(self.temp.name)
        self.prepared = {
            "longVersionCode": "1",
            "toolchainVersion": "1.0.0",
            "capabilities": CAPABILITIES,
        }
        self.metadata = {
            "protocol": package.PROTOCOL,
            "language": "dart",
            "version": "1.0.0",
            "actions": '["compile","run"]',
            "commands": '{"dart":"libqfli_dart_command.so"}',
            "assetsVersion": "dart-sdk-3.13.5-r1",
            "manifest": package.MANIFEST_ASSET,
        }
        self.apk = self.root / "fixture.apk"
        self.apk.write_bytes(b"not executed by check_compiled_manifest")
        self.apkanalyzer = self.root / "apkanalyzer"
        self.apkanalyzer.write_text("fixture executable placeholder", encoding="utf-8")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def manifest_xml(self, metadata: dict[str, str] | None = None, *,
                     root_children: str = "", app_children: str = "") -> str:
        values = self.metadata if metadata is None else metadata
        meta = "".join(
            f'<meta-data android:name={quoteattr(package.METADATA_PREFIX + key)} '
            f'android:value={quoteattr(value)} />'
            for key, value in values.items()
        )
        return (
            f'<manifest xmlns:android="{package.ANDROID_NS}" package="{package.ANDROID_PACKAGE}" '
            'android:versionCode="1" android:versionName="1.0.0">'
            f'{root_children}<application android:hasCode="false" android:extractNativeLibs="true">'
            f'{meta}{app_children}</application></manifest>'
        )

    def check_xml(self, xml: str) -> dict[str, str]:
        with mock.patch.object(package, "decode_apk_manifest", return_value=package.ET.fromstring(xml)):
            return package.check_compiled_manifest(self.apk, self.prepared, self.apkanalyzer)

    def test_exact_package_identity_and_complete_metadata_are_required(self) -> None:
        self.assertEqual(self.check_xml(self.manifest_xml()), self.metadata)
        bad_package = self.manifest_xml().replace(package.ANDROID_PACKAGE, "com.example.other")
        with self.assertRaises(package.PackageError):
            self.check_xml(bad_package)
        wrong_command = dict(self.metadata, commands='{"dart":"libqfli_dartvm.so"}')
        with self.assertRaises(package.PackageError):
            self.check_xml(self.manifest_xml(wrong_command))

    def test_rejects_permissions_components_and_unowned_metadata(self) -> None:
        for xml in (
            self.manifest_xml(root_children="<uses-permission android:name=\"android.permission.INTERNET\" />"),
            self.manifest_xml(app_children="<service android:name=\"bad.Service\" />"),
            self.manifest_xml(app_children="<meta-data android:name=\"unowned\" android:value=\"x\" />"),
        ):
            with self.subTest(xml=xml), self.assertRaises(package.PackageError):
                self.check_xml(xml)

    def test_duplicate_and_oversized_metadata_are_rejected(self) -> None:
        duplicate = self.manifest_xml().replace(
            "</application>",
            f'<meta-data android:name="{package.METADATA_PREFIX}language" android:value="dart" /></application>',
        )
        with self.assertRaises(package.PackageError):
            self.check_xml(duplicate)
        oversized = dict(self.metadata, version="v" * (16 * 1024 + 1))
        with self.assertRaises(package.PackageError):
            self.check_xml(self.manifest_xml(oversized))
