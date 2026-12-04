"""Final APK binary-manifest policy regressions; hosted execution only."""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tool" / "ci"))
import package_android_toolchain as package  # noqa: E402
from fixtures import write_zip  # noqa: E402
from test_android_binary_manifest import BinaryXmlFixture  # noqa: E402


class CompiledManifestTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory(prefix="qfli-compiled-manifest-")
        self.addCleanup(self.temp.cleanup)
        self.apk = Path(self.temp.name) / "toolchain.apk"
        self.capabilities = json.loads((ROOT / "toolchain/capabilities.json").read_bytes())
        self.prepared = {"longVersionCode": "1", "toolchainVersion": "1.0.0",
                         "capabilities": self.capabilities}
        self.metadata = {
            "protocol": "qfli-toolchain/1", "language": "dart", "version": "1.0.0",
            "actions": '["compile","run"]',
            "commands": '{"dart":"libqfli_dart_command.so"}',
            "assetsVersion": "dart-sdk-3.13.5-r1", "manifest": package.MANIFEST_ASSET,
        }

    def manifest(self, *, utf8: bool = True, changes: dict | None = None,
                 major: int | None = None, extra_metadata: bool = False,
                 reverse_application_attributes: bool = False) -> bytes:
        fixture = BinaryXmlFixture()
        overrides = changes or {}

        def attribute(owner, name, value, kind, resource_id, namespace=package.ANDROID_NS,
                      metadata_key=None):
            args = {"namespace": namespace, "name": name, "value": value,
                    "value_type": kind, "resource_id": resource_id,
                    "raw_value": value if owner == "manifest" and name == "package" else None}
            args.update(overrides.get(f"{owner}.{name}", {}))
            if metadata_key is not None:
                args.update(overrides.get(f"{owner}.{metadata_key}.{name}", {}))
            return fixture.attribute(**args)

        root_attrs = [
            attribute("manifest", "package", package.ANDROID_PACKAGE, 3, 0, None),
            attribute("manifest", "versionCode", 1, 0x10, 0x0101021B),
            attribute("manifest", "versionName", "1.0.0", 3, 0x0101021C),
        ]
        if major is not None:
            root_attrs.append(attribute("manifest", "versionCodeMajor", major, 0x10, 0x01010576))
        app_attrs = [attribute("application", "hasCode", 0, 0x12, 0x0101000C),
                     attribute("application", "extractNativeLibs", 0xFFFFFFFF, 0x12, 0x010104EA)]
        if reverse_application_attributes:
            app_attrs.reverse()
        events = [fixture.start_namespace("android", package.ANDROID_NS),
                  fixture.start("manifest", root_attrs), fixture.start("application", app_attrs)]
        for key, value in self.metadata.items():
            attrs = [attribute("meta-data", "name", package.METADATA_PREFIX + key, 3,
                               0x01010003, metadata_key=key),
                     attribute("meta-data", "value", value, 3, 0x01010024, metadata_key=key)]
            if extra_metadata:
                attrs.append(fixture.attribute(None, "extra", "ignored"))
            events += [fixture.start("meta-data", attrs), fixture.end("meta-data")]
        events += [fixture.end("application"), fixture.end("manifest"),
                   fixture.end_namespace("android", package.ANDROID_NS)]
        return fixture.build(events, utf8=utf8)

    def check(self, manifest: bytes) -> dict[str, str]:
        write_zip(self.apk, [("AndroidManifest.xml", manifest)])
        with mock.patch.object(package, "command_output", side_effect=AssertionError("No printer")):
            return package.check_compiled_manifest(self.apk, self.prepared, Path("unused-apkanalyzer"))

    def test_real_apk_binary_strings_preserve_json_quotes_in_both_encodings(self) -> None:
        for utf8 in (True, False):
            with self.subTest(utf8=utf8):
                self.assertEqual(self.check(self.manifest(utf8=utf8)), self.metadata)

    def test_raw_spelling_does_not_replace_compiled_metadata_value(self) -> None:
        changes = {"meta-data.protocol.value": {
            "value": "wrong", "raw_value": "qfli-toolchain/1"}}
        with self.assertRaisesRegex(package.PackageError, "metadata differs"):
            self.check(self.manifest(changes=changes))

    def test_wrong_raw_spelling_does_not_override_correct_compiled_metadata(self) -> None:
        changes = {"meta-data.protocol.value": {
            "value": "qfli-toolchain/1", "raw_value": "wrong"}}
        self.assertEqual(self.check(self.manifest(changes=changes)), self.metadata)

    def test_package_raw_string_cannot_disagree_with_compiled_identity(self) -> None:
        self.assertEqual(self.check(self.manifest(changes={"manifest.package": {
            "raw_value": package.ANDROID_PACKAGE}})), self.metadata)
        with self.assertRaisesRegex(package.PackageError, "package identity differs"):
            self.check(self.manifest(changes={"manifest.package": {
                "raw_value": None}}))
        with self.assertRaisesRegex(package.PackageError, "package identity differs"):
            self.check(self.manifest(changes={"manifest.package": {
                "raw_value": "com.example.other"}}))

    def test_android_typed_attribute_order_cannot_hide_has_code(self) -> None:
        with self.assertRaisesRegex(package.PackageError, "resource IDs.*increasing order"):
            self.check(self.manifest(reverse_application_attributes=True))

    def test_metadata_requires_typed_literal_strings(self) -> None:
        for kind, value in ((0x01, 0x7F010001), (0x10, 1), (0x12, 0xFFFFFFFF)):
            with self.subTest(kind=kind), self.assertRaisesRegex(
                    package.PackageError, "attribute type differs: value"):
                self.check(self.manifest(changes={"meta-data.value": {
                    "value_type": kind, "value": value, "raw_value": "qfli-toolchain/1"}}))

    def test_android_resource_identity_and_namespace_must_agree(self) -> None:
        cases = (
            {"resource_id": 0}, {"resource_id": 0x01010025},
            {"namespace": None}, {"name": "renamedValue"},
        )
        for change in cases:
            with self.subTest(change=change), self.assertRaisesRegex(
                    package.PackageError, "resource ID"):
                self.check(self.manifest(changes={"meta-data.value": change}))

    def test_boolean_and_version_types_are_not_coerced_from_strings(self) -> None:
        cases = (("application.hasCode", "false"),
                 ("application.extractNativeLibs", "true"), ("manifest.versionCode", "1"))
        for field, value in cases:
            with self.subTest(field=field), self.assertRaisesRegex(
                    package.PackageError, "attribute type differs"):
                self.check(self.manifest(changes={field: {"value_type": 3, "value": value}}))

    def test_major_version_participates_in_exact_version_identity(self) -> None:
        self.assertEqual(self.check(self.manifest(major=0)), self.metadata)
        with self.assertRaisesRegex(package.PackageError, "versionCodeMajor"):
            self.check(self.manifest(major=1))

    def test_metadata_cannot_carry_an_ignored_extra_attribute(self) -> None:
        with self.assertRaisesRegex(package.PackageError, "exactly literal"):
            self.check(self.manifest(extra_metadata=True))

    def test_missing_or_oversized_compiled_member_is_rejected(self) -> None:
        write_zip(self.apk, [("other.bin", b"x")])
        with self.assertRaisesRegex(package.PackageError, "exactly one compiled"):
            package.decode_apk_manifest(self.apk, Path("unused"))
        with self.assertRaisesRegex(package.PackageError, "oversized"):
            self.check(b"x" * (package.MAX_BINARY_XML_BYTES + 1))


if __name__ == "__main__":
    unittest.main()
