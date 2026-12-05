"""Core capability input boundary tests for the hosted Linux test job."""
from __future__ import annotations

from contextlib import redirect_stderr
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tool" / "ci"))
import package_android_toolchain as package  # noqa: E402


class CoreCapabilityInputTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.inputs = self.root / "inputs"
        self.inputs.mkdir()
        self.paths = (self.inputs / "source.json", self.inputs / "canonical.json",
                      self.inputs / "sha256.txt")
        self.source = (ROOT / "toolchain" / "capabilities.json").read_bytes()
        self.capabilities = json.loads(self.source)
        self.canonical = json.dumps(self.capabilities, ensure_ascii=False, sort_keys=True,
                                    separators=(",", ":")).encode("utf-8")
        self.digest = hashlib.sha256(self.canonical).hexdigest()
        self.paths[0].write_bytes(self.source)
        self.paths[1].write_bytes(self.canonical)
        self.paths[2].write_bytes(self.digest.encode("ascii"))

    def test_matching_core_bytes_and_digest_are_returned(self) -> None:
        capabilities, canonical, digest = package.load_capability_inputs(*self.paths)
        self.assertEqual(capabilities, self.capabilities)
        self.assertEqual(canonical, self.canonical)
        self.assertEqual(digest, self.digest)

    def test_noncanonical_or_changed_core_bytes_fail_even_with_matching_digest(self) -> None:
        changed = self.canonical.replace(b'"revision":1', b'"revision":2', 1)
        self.assertNotEqual(changed, self.canonical)
        for raw in (self.canonical + b"\n", b" " + self.canonical,
                    self.canonical.replace(b"{", b"{ ", 1), changed):
            with self.subTest(raw=raw):
                self.paths[1].write_bytes(raw)
                self.paths[2].write_bytes(hashlib.sha256(raw).hexdigest().encode("ascii"))
                with self.assertRaisesRegex(package.PackageError, "Core capability bytes differ"):
                    package.load_capability_inputs(*self.paths)

    def test_wrong_digest_fails(self) -> None:
        wrong = ("0" if self.digest[0] != "0" else "1") + self.digest[1:]
        self.paths[2].write_bytes(wrong.encode("ascii"))
        with self.assertRaisesRegex(package.PackageError, "digest does not match canonical bytes"):
            package.load_capability_inputs(*self.paths)

    def test_digest_requires_exact_lowercase_ascii_hex_without_whitespace(self) -> None:
        digest = self.digest.encode("ascii")
        for raw in (digest.upper(), digest + b"\n", b" " + digest, digest + b" ",
                    b"", digest[:-1], digest + b"0", b"g" * 64,
                    b"\xff" + digest[1:], "é".encode("utf-8") + digest[2:]):
            with self.subTest(raw=raw):
                self.paths[2].write_bytes(raw)
                with self.assertRaisesRegex(package.PackageError, "exactly 64 lowercase ASCII"):
                    package.load_capability_inputs(*self.paths)

    def test_missing_input_fails_for_each_role(self) -> None:
        for index, original in enumerate(self.paths):
            paths = list(self.paths)
            paths[index] = self.inputs / f"missing-{original.name}"
            with self.subTest(role=index), self.assertRaisesRegex(
                package.PackageError, "Source is not a regular file"
            ):
                package.load_capability_inputs(*paths)

    def test_directory_input_fails_for_each_role(self) -> None:
        for index in range(len(self.paths)):
            paths = list(self.paths)
            paths[index] = self.inputs
            with self.subTest(role=index), self.assertRaisesRegex(
                package.PackageError, "Source is not a regular file"
            ):
                package.load_capability_inputs(*paths)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Requires hosted Linux symlinks")
    def test_symlink_input_fails_for_each_role(self) -> None:
        for index, original in enumerate(self.paths):
            linked = self.root / f"linked-{original.name}"
            linked.symlink_to(original)
            paths = list(self.paths)
            paths[index] = linked
            with self.subTest(role=index), self.assertRaisesRegex(
                package.PackageError, "Source path follows a symlink"
            ):
                package.load_capability_inputs(*paths)

    @unittest.skipUnless(sys.platform.startswith("linux"), "Requires hosted Linux symlinks")
    def test_symlink_parent_fails_for_each_role(self) -> None:
        linked = self.root / "linked-inputs"
        linked.symlink_to(self.inputs, target_is_directory=True)
        for index, original in enumerate(self.paths):
            paths = list(self.paths)
            paths[index] = linked / original.name
            with self.subTest(role=index), self.assertRaisesRegex(
                package.PackageError, "Source path follows a symlink"
            ):
                package.load_capability_inputs(*paths)

    def test_source_and_canonical_inputs_keep_the_16_kib_limit(self) -> None:
        for index, original in ((0, self.source), (1, self.canonical)):
            oversized = original + b" " * (package.MAX_CAPABILITY_BYTES + 1 - len(original))
            self.paths[index].write_bytes(oversized)
            with self.subTest(role=index), self.assertRaisesRegex(
                package.PackageError, "exceeds 16 KiB"
            ):
                package.load_capability_inputs(*self.paths)
            self.paths[index].write_bytes(original)

    def test_source_keeps_strict_json_validation(self) -> None:
        for raw, diagnostic in (
            (b'{"schema":1,"schema":1}', "Duplicate JSON object key"),
            (b"\xff", "Invalid UTF-8 JSON"),
            (b"\xef\xbb\xbf" + self.source, "UTF-8 BOM is not allowed"),
        ):
            with self.subTest(raw=raw):
                self.paths[0].write_bytes(raw)
                with self.assertRaisesRegex(package.PackageError, diagnostic):
                    package.load_capability_inputs(*self.paths)

    def test_unsupported_dart_profile_is_rejected(self) -> None:
        self.capabilities["platforms"]["android"]["nestedPath"] = True
        raw = json.dumps(self.capabilities, sort_keys=True, separators=(",", ":")).encode("utf-8")
        self.paths[0].write_bytes(raw)
        self.paths[1].write_bytes(raw)
        self.paths[2].write_bytes(hashlib.sha256(raw).hexdigest().encode("ascii"))
        with self.assertRaisesRegex(package.PackageError, "frozen, source-supported profiles"):
            package.load_capability_inputs(*self.paths)


class CoreCapabilityArgumentTests(unittest.TestCase):
    def prepare_arguments(self) -> list[str]:
        return ["prepare", "--sdk-stage", "sdk", "--native-stage", "native",
                "--sdk-package", "arm64-v8a=package.deb", "--strip-tool", "strip",
                "--output", "prepared", "--version", "1.0", "--version-code", "1"]

    def test_prepare_requires_both_core_output_paths(self) -> None:
        for missing, supplied in (
            (("--canonical-capabilities", "--capability-digest"), []),
            (("--canonical-capabilities",), ["--capability-digest", "digest.txt"]),
            (("--capability-digest",), ["--canonical-capabilities", "canonical.json"]),
        ):
            with self.subTest(missing=missing):
                stderr = io.StringIO()
                with redirect_stderr(stderr), self.assertRaises(SystemExit) as error:
                    package.build_parser().parse_args(self.prepare_arguments() + supplied)
                self.assertEqual(error.exception.code, 2)
                for option in missing:
                    self.assertIn(option, stderr.getvalue())

    def test_prepare_preserves_source_option_and_accepts_core_paths(self) -> None:
        core = ["--canonical-capabilities", "canonical.json", "--capability-digest", "digest.txt"]
        for source in ([], ["--capabilities", "source.json"]):
            with self.subTest(source=source):
                args = package.build_parser().parse_args(self.prepare_arguments() + core + source)
                self.assertEqual(args.capabilities, "source.json" if source else str(package.CAPABILITY_PATH))
                self.assertEqual(args.canonical_capabilities, "canonical.json")
                self.assertEqual(args.capability_digest, "digest.txt")


if __name__ == "__main__":
    unittest.main()
