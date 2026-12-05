"""Hosted-only A45 materialization tests using complete synthetic APK payloads.

No Android executable or device is used here. These tests cover host extraction
and exact opaque identity lookup, not SDK execution or Next-UID availability.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock
import zipfile


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tool" / "ci"))
import android_toolchain_runtime as runtime  # noqa: E402
import package_android_toolchain as package  # noqa: E402

from fixtures import make_package_fixture, sha256, write_apk_fixture  # noqa: E402
from test_package_contract import rename_fixture_archives, sync_fixture_manifest  # noqa: E402


CAPABILITIES = json.loads((ROOT / "toolchain/capabilities.json").read_text(encoding="utf-8"))


class OpaqueArchiveMaterializationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="qfli-runtime-opaque-")
        self.root = Path(self.temp.name)
        self.fixture = make_package_fixture(self.root / "fixture", package, CAPABILITIES)
        # Exercise the real tracked-lock check. Synthetic native/data bytes do
        # not constitute acquired-SDK or runtime evidence, regardless of pins.
        lock_bytes = package.LOCK_PATH.read_bytes()
        lock = package.parse_json(lock_bytes, "tracked SDK lock fixture metadata")
        self.fixture["prepared"].update({
            "sdkLock": lock,
            "sdkLockSha256": sha256(lock_bytes),
            "sdkPackages": {
                abi: {"sha256": lock["packages"][abi]["sha256"],
                      "size": lock["packages"][abi]["size"]}
                for abi in package.ABIS
            },
        })
        self.apk = self.root / "synthetic.apk"

    def tearDown(self) -> None:
        self.temp.cleanup()

    def write_package(self) -> None:
        sync_fixture_manifest(self.fixture)
        prepared_dir = self.fixture["preparedDir"]
        (prepared_dir / "toolchain-prepared.json").write_bytes(
            package.canonical_json(self.fixture["prepared"]))
        write_apk_fixture(self.apk, self.fixture)

    def guarded_materialize(self, destination: Path) -> tuple[dict, dict, dict]:
        """Check destinations before delegating to the actual copying code."""
        self.assertEqual(runtime.ABI, "x86_64")
        manifest = self.fixture["manifest"]
        allowed = {Path("native") / record["file"] for record in manifest["nativeFiles"]
                   if record["abi"] == "x86_64"}
        allowed.update(Path("layout") / record["path"] for record in manifest["assets"]["files"]
                       if record["abi"] in ("x86_64", "common"))
        # ABI selection happens after enumeration of the complete two-ABI list.
        # This fixed name must not come from a filtered index or archive ID.
        allowed.add(Path("archives/archive-1.zip"))
        copied: set[Path] = set()
        copy_record = runtime.copy_record
        boundary = destination.resolve()

        def guarded_copy(source, path, record, *, data_only=False):
            resolved = path.resolve()
            self.assertTrue(resolved.is_relative_to(boundary), f"Copy escaped boundary: {path}")
            relative = resolved.relative_to(boundary)
            self.assertIn(relative, allowed, f"Copy used an untrusted or unexpected name: {relative}")
            self.assertNotIn(relative, copied)
            copied.add(relative)
            return copy_record(source, path, record, data_only=data_only)

        with mock.patch.object(runtime, "copy_record", side_effect=guarded_copy) as copy:
            result = runtime.materialize(self.apk, self.fixture["preparedDir"], destination)
        self.assertEqual(copied, allowed)
        self.assertEqual(copy.call_count, len(allowed))
        return result

    @staticmethod
    def snapshot(root: Path) -> dict[str, bytes]:
        return {path.relative_to(root).as_posix(): path.read_bytes()
                for path in root.rglob("*") if path.is_file()}

    def assert_selected_bytes(self, destination: Path) -> None:
        assets = self.fixture["manifest"]["assets"]
        selected = [item for item in assets["archives"] if item["abi"] == "x86_64"]
        self.assertEqual(len(selected), 1)
        archive_bytes = (self.fixture["preparedDir"] / "assets" / selected[0]["assetPath"]).read_bytes()
        self.assertEqual((destination / "archives/archive-1.zip").read_bytes(), archive_bytes)
        self.assertFalse((destination / "archives/archive-0.zip").exists())
        with zipfile.ZipFile(destination / "archives/archive-1.zip") as data:
            for record in assets["files"]:
                if record["abi"] == "x86_64":
                    self.assertEqual((destination / "layout" / record["path"]).read_bytes(),
                                     data.read(record["source"]["entry"]))
        for record in self.fixture["manifest"]["nativeFiles"]:
            if record["abi"] == "x86_64":
                self.assertEqual((destination / "native" / record["file"]).read_bytes(),
                                 (self.fixture["preparedDir"] / "jniLibs/x86_64" / record["file"]).read_bytes())

    def test_id_only_renames_preserve_actual_archive_layout_and_native_bytes(self) -> None:
        self.write_package()
        baseline = self.root / "materialized-baseline"
        prepared, manifest, payload = self.guarded_materialize(baseline)
        self.assertEqual(prepared, self.fixture["prepared"])
        self.assertEqual(manifest, self.fixture["manifest"])
        self.assertEqual(payload["sdkLockSha256"], sha256(package.LOCK_PATH.read_bytes()))
        self.assert_selected_bytes(baseline)
        expected = self.snapshot(baseline)
        for index, identity in enumerate(("../x", "/", "\\", '"', ":", "A", "a", "%2F",
                                          "!" * 64, '"' * 64, "\\" * 64)):
            with self.subTest(identity=identity):
                rename_fixture_archives(self.fixture, {"arm64-v8a": "unused-abi", "x86_64": identity})
                self.write_package()
                destination = self.root / f"materialized-{index}"
                _, actual_manifest, actual_payload = self.guarded_materialize(destination)
                self.assertEqual(actual_manifest["assets"]["archives"][1]["id"], identity)
                self.assertEqual(actual_payload["manifestSha256"], self.fixture["prepared"]["manifestSha256"])
                self.assert_selected_bytes(destination)
                self.assertEqual(self.snapshot(destination), expected)

    def test_case_and_percent_spelling_remain_exact_during_real_materialization(self) -> None:
        baseline = None
        for index, (left, right) in enumerate((("A", "a"), ("/", "%2F"), ("%2F", "/"))):
            with self.subTest(left=left, right=right):
                rename_fixture_archives(self.fixture, {"arm64-v8a": left, "x86_64": right})
                self.write_package()
                destination = self.root / f"distinct-{index}"
                _, manifest, _ = self.guarded_materialize(destination)
                self.assertEqual([item["id"] for item in manifest["assets"]["archives"]], [left, right])
                self.assert_selected_bytes(destination)
                contents = self.snapshot(destination)
                if baseline is None:
                    baseline = contents
                self.assertEqual(contents, baseline)

    def test_invalid_exact_refs_reject_before_any_copy(self) -> None:
        cases = (("A", "B", "missing"), ("A", "B", "b"), ("A", "a", "A"),
                 ("/", "%2F", "/"), ("/", "%2F", "%2f"), ("left", "right", " right"))
        for index, (left, right, reference) in enumerate(cases):
            with self.subTest(left=left, right=right, reference=reference):
                rename_fixture_archives(self.fixture, {"arm64-v8a": left, "x86_64": right})
                selected = next(item for item in self.fixture["manifest"]["assets"]["files"]
                                if item["abi"] == "x86_64")
                selected["source"]["archive"] = reference
                self.write_package()
                destination = self.root / f"rejected-{index}"
                with mock.patch.object(runtime, "copy_record") as copy:
                    with self.assertRaises(package.PackageError):
                        runtime.materialize(self.apk, self.fixture["preparedDir"], destination)
                copy.assert_not_called()
                self.assertFalse(destination.exists())

    def test_duplicate_ids_and_independent_path_traversal_reject_before_copy(self) -> None:
        original = json.loads(json.dumps(self.fixture["manifest"]))
        for index, mutation in enumerate(("duplicate", "assetPath", "entry", "destination")):
            with self.subTest(mutation=mutation):
                self.fixture["manifest"] = json.loads(json.dumps(original))
                rename_fixture_archives(self.fixture, {"arm64-v8a": "../x", "x86_64": "\\"})
                assets = self.fixture["manifest"]["assets"]
                if mutation == "duplicate":
                    assets["archives"][1]["id"] = "../x"
                elif mutation == "assetPath":
                    assets["archives"][1]["assetPath"] = "../outside.zip"
                elif mutation == "entry":
                    next(item for item in assets["files"] if item["abi"] == "x86_64")["source"]["entry"] = "../outside"
                else:
                    next(item for item in assets["files"] if item["abi"] == "x86_64")["path"] = "../outside"
                self.write_package()
                destination = self.root / f"invalid-layout-{index}"
                with mock.patch.object(runtime, "copy_record") as copy:
                    with self.assertRaises(package.PackageError):
                        runtime.materialize(self.apk, self.fixture["preparedDir"], destination)
                copy.assert_not_called()
                self.assertFalse(destination.exists())


if __name__ == "__main__":
    unittest.main()
