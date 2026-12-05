"""Independent binary XML fixtures and tests; execute only in hosted CI.

The fixture writer uses the literal AOSP ResourceTypes.h layout, not decoder
internals. It is also reusable by final-APK metadata policy integration tests.
"""
from __future__ import annotations

from pathlib import Path
import struct
import sys
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tool" / "ci"))
import android_binary_manifest as binary  # noqa: E402


ANDROID_NS = "http://schemas.android.com/apk/res/android"
NO_INDEX = 0xFFFFFFFF


def chunk(kind: int, payload: bytes, header_size: int = 8) -> bytes:
    return struct.pack("<HHI", kind, header_size, 8 + len(payload)) + payload


def node(kind: int, payload: bytes) -> bytes:
    return chunk(kind, struct.pack("<II", 1, NO_INDEX) + payload, 16)


def document(parts: list[bytes]) -> bytes:
    return chunk(0x0003, b"".join(parts))


def replace_number(data: bytes, offset: int, value: int, fmt: str = "<I") -> bytes:
    result = bytearray(data)
    struct.pack_into(fmt, result, offset, value)
    return bytes(result)


def document_chunks(data: bytes) -> list[bytes]:
    """Split a known-good fixture for one-boundary-at-a-time corruption."""
    parts = []
    offset = 8
    while offset < len(data):
        size, = struct.unpack_from("<I", data, offset + 4)
        parts.append(data[offset:offset + size])
        offset += size
    return parts


class BinaryXmlFixture:
    """Small independent writer for Android's v1 binary XML structures."""

    def __init__(self) -> None:
        self.strings: list[str] = []
        self.resource_ids: dict[int, int] = {}

    def string(self, value: str | None) -> int:
        if value is None:
            return NO_INDEX
        if value not in self.strings:
            self.strings.append(value)
        return self.strings.index(value)

    def attribute(self, namespace: str | None, name: str, value: str | int, *,
                  value_type: int = 0x03, resource_id: int = 0,
                  raw_value: str | None = None) -> bytes:
        namespace_index = self.string(namespace)
        name_index = self.string(name)
        raw_index = self.string(raw_value)
        if resource_id:
            previous = self.resource_ids.setdefault(name_index, resource_id)
            if previous != resource_id:
                raise ValueError("Fixture name has conflicting resource IDs")
        encoded_value = self.string(value) if value_type == 0x03 else value
        return struct.pack("<IIIHBBI", namespace_index, name_index, raw_index,
                           8, 0, value_type, encoded_value)

    def start(self, name: str, attributes: tuple[bytes, ...] | list[bytes] = (),
              namespace: str | None = None) -> bytes:
        return node(0x0102, struct.pack("<IIHHHHHH", self.string(namespace),
                    self.string(name), 20, 20, len(attributes), 0, 0, 0)
                    + b"".join(attributes))

    def end(self, name: str, namespace: str | None = None) -> bytes:
        return node(0x0103, struct.pack("<II", self.string(namespace), self.string(name)))

    def start_namespace(self, prefix: str | None, uri: str) -> bytes:
        return node(0x0100, struct.pack("<II", self.string(prefix), self.string(uri)))

    def end_namespace(self, prefix: str | None, uri: str) -> bytes:
        return node(0x0101, struct.pack("<II", self.string(prefix), self.string(uri)))

    @staticmethod
    def _length(value: int, utf8: bool) -> bytes:
        if utf8:
            if value > 0x7FFF:
                raise ValueError("UTF-8 fixture length exceeds its 15-bit field")
            return bytes((0x80 | (value >> 8), value & 0xFF)) if value > 0x7F else bytes((value,))
        if value > 0x7FFFFFFF:
            raise ValueError("UTF-16 fixture length exceeds its 31-bit field")
        return (struct.pack("<HH", 0x8000 | (value >> 16), value & 0xFFFF)
                if value > 0x7FFF else struct.pack("<H", value))

    def build(self, events: list[bytes], *, utf8: bool = True,
              include_map: bool = True) -> bytes:
        records = bytearray()
        offsets = []
        for value in self.strings:
            offsets.append(len(records))
            utf16 = value.encode("utf-16-le")
            records.extend(self._length(len(utf16) // 2, utf8))
            if utf8:
                encoded = value.encode("utf-8")
                records.extend(self._length(len(encoded), True))
                records.extend(encoded + b"\0")
            else:
                records.extend(utf16 + b"\0\0")
        records.extend(b"\0" * (-len(records) % 4))
        strings_start = 28 + len(offsets) * 4
        pool = chunk(0x0001, struct.pack("<IIIII", len(offsets), 0,
                     0x100 if utf8 else 0, strings_start, 0)
                     + b"".join(struct.pack("<I", item) for item in offsets)
                     + records, 28)
        parts = [pool]
        if include_map:
            count = max(self.resource_ids, default=-1) + 1
            parts.append(chunk(0x0180, b"".join(
                struct.pack("<I", self.resource_ids.get(index, 0)) for index in range(count))))
        return document(parts + events)


def minimal_fixture(*, utf8: bool = True) -> bytes:
    fixture = BinaryXmlFixture()
    return fixture.build([fixture.start("manifest"), fixture.end("manifest")], utf8=utf8)


def attribute_fixture(attribute: bytes, fixture: BinaryXmlFixture, *, utf8: bool = True) -> bytes:
    return fixture.build([
        fixture.start_namespace("android", ANDROID_NS),
        fixture.start("manifest", [attribute]), fixture.end("manifest"),
        fixture.end_namespace("android", ANDROID_NS),
    ], utf8=utf8)


class BinaryXmlValueTests(unittest.TestCase):
    def test_exact_json_strings_survive_both_pool_encodings(self) -> None:
        strings = (
            '["compile","run"]',
            '{"dart":"libqfli_dart_command.so"}',
            '{"text":"quote \\" slash \\\\ escaped \\n"}',
            'literal line\nnext\tcolumn café 中文 \U0001F680',
        )
        for utf8 in (True, False):
            for text in strings:
                with self.subTest(utf8=utf8, text=text):
                    fixture = BinaryXmlFixture()
                    attribute = fixture.attribute(ANDROID_NS, "value", text,
                                                  resource_id=0x01010024, raw_value=text)
                    root = binary.parse_binary_xml(attribute_fixture(attribute, fixture, utf8=utf8))
                    actual, = root.attributes
                    self.assertEqual(actual.namespace, ANDROID_NS)
                    self.assertEqual(actual.name, "value")
                    self.assertEqual(actual.resource_id, 0x01010024)
                    self.assertEqual(actual.value_type, 3)
                    self.assertEqual(actual.value, text)
                    self.assertEqual(actual.raw_value, text)

    def test_variable_length_string_prefixes(self) -> None:
        for utf8, value in ((True, "é" * 200), (False, "x" * 32768 + "\U0001F680")):
            with self.subTest(utf8=utf8):
                fixture = BinaryXmlFixture()
                attribute = fixture.attribute(None, "value", value)
                root = binary.parse_binary_xml(attribute_fixture(attribute, fixture, utf8=utf8))
                self.assertEqual(root.attributes[0].value, value)

    def test_types_retain_uint32_and_do_not_resolve_raw_spelling(self) -> None:
        cases = ((0, 0), (1, 0x7F010001), (2, 0x01010003), (4, 0x3F800000),
                 (5, 0x12345678), (6, 0x01000000), (7, 0x02010001), (8, 0x02010002),
                 (16, 42), (17, 0xFFFFFFFF), (18, 0xFFFFFFFF), (18, 0),
                 (28, 0xFFAABBCC), (29, 0x00AABBCC), (30, 0x0000ABCD), (31, 0x00000ABC))
        for value_type, value in cases:
            with self.subTest(value_type=value_type, value=value):
                fixture = BinaryXmlFixture()
                attribute = fixture.attribute(ANDROID_NS, "value", value,
                    value_type=value_type, raw_value="true", resource_id=0x01010024)
                actual = binary.parse_binary_xml(attribute_fixture(attribute, fixture)).attributes[0]
                self.assertEqual(actual.value_type, value_type)
                self.assertEqual(actual.value, value)
                self.assertIs(type(actual.value), int)
                self.assertEqual(actual.raw_value, "true")

    def test_raw_and_compiled_string_values_are_independent(self) -> None:
        fixture = BinaryXmlFixture()
        attribute = fixture.attribute(None, "value", "compiled", raw_value="raw")
        actual = binary.parse_binary_xml(attribute_fixture(attribute, fixture)).attributes[0]
        self.assertEqual(actual.raw_value, "raw")
        self.assertEqual(actual.value, "compiled")
        self.assertIsNone(actual.resource_id)
        self.assertIsNone(actual.namespace)

    def test_optional_resource_map_and_absent_raw_value(self) -> None:
        fixture = BinaryXmlFixture()
        events = [fixture.start("manifest", [fixture.attribute(None, "package", "example.pkg")]),
                  fixture.end("manifest")]
        for include_map in (True, False):
            with self.subTest(include_map=include_map):
                actual = binary.parse_binary_xml(fixture.build(events, include_map=include_map)).attributes[0]
                self.assertIsNone(actual.resource_id)
                self.assertIsNone(actual.raw_value)
                self.assertEqual(actual.value, "example.pkg")

    def test_nested_tree_and_namespace_shadowing(self) -> None:
        fixture = BinaryXmlFixture()
        events = [fixture.start_namespace("p", "urn:outer"), fixture.start("manifest"),
                  fixture.start_namespace("p", "urn:inner"),
                  fixture.start("application", namespace="urn:inner"),
                  fixture.end("application", "urn:inner"),
                  fixture.end_namespace("p", "urn:inner"),
                  fixture.start("sibling", namespace="urn:outer"),
                  fixture.end("sibling", "urn:outer"), fixture.end("manifest"),
                  fixture.end_namespace("p", "urn:outer")]
        root = binary.parse_binary_xml(fixture.build(events))
        self.assertEqual(root.name, "manifest")
        self.assertEqual([(child.namespace, child.name) for child in root.children],
                         [("urn:inner", "application"), ("urn:outer", "sibling")])

    def test_default_and_predefined_xml_namespaces(self) -> None:
        fixture = BinaryXmlFixture()
        xml_namespace = "http://www.w3.org/XML/1998/namespace"
        attribute = fixture.attribute(xml_namespace, "lang", "en")
        events = [fixture.start_namespace(None, "urn:default"),
                  fixture.start("manifest", [attribute], "urn:default"),
                  fixture.end("manifest", "urn:default"),
                  fixture.end_namespace(None, "urn:default")]
        root = binary.parse_binary_xml(fixture.build(events))
        self.assertEqual(root.namespace, "urn:default")
        self.assertEqual(root.attributes[0].namespace, xml_namespace)

    def test_shared_string_offsets_remain_valid(self) -> None:
        fixture = BinaryXmlFixture()
        fixture.string("manifest")
        fixture.string("unused")
        parts = document_chunks(fixture.build([fixture.start("manifest"), fixture.end("manifest")]))
        parts[0] = replace_number(parts[0], 32, 0)
        self.assertEqual(binary.parse_binary_xml(document(parts)).name, "manifest")


class BinaryXmlExpansionTests(unittest.TestCase):
    def test_reused_names_are_validated_once_across_xml_roles(self) -> None:
        fixture = BinaryXmlFixture()
        shared_name = "n" * 4096
        uri = "urn:cached"
        attribute = fixture.attribute(uri, shared_name, "literal")
        start = fixture.start(shared_name, [attribute], uri)
        end = fixture.end(shared_name, uri)
        events = [fixture.start_namespace(shared_name, uri), fixture.start("manifest")]
        events += [start, end] * 8
        events += [fixture.end("manifest"), fixture.end_namespace(shared_name, uri)]
        data = fixture.build(events)
        with mock.patch.object(binary, "ord", wraps=ord, create=True) as character_check:
            root = binary.parse_binary_xml(data)
        self.assertEqual(character_check.call_count, len(shared_name) + len("manifest"))
        self.assertEqual(len(root.children), 8)
        self.assertTrue(all(child.name == shared_name and
                            child.attributes[0].name == shared_name
                            for child in root.children))

    def test_validated_names_are_cached_across_shared_pool_offsets(self) -> None:
        fixture = BinaryXmlFixture()
        fixture.string("manifest")
        fixture.string("alias")
        parts = document_chunks(fixture.build([
            fixture.start("manifest"), fixture.end("alias")]))
        parts[0] = replace_number(parts[0], 32, 0)
        with mock.patch.object(binary, "ord", wraps=ord, create=True) as character_check:
            root = binary.parse_binary_xml(document(parts))
        self.assertEqual(root.name, "manifest")
        self.assertEqual(character_check.call_count, len("manifest"))

    def test_cumulative_expansion_has_an_exact_character_boundary(self) -> None:
        text = "café 中文 \U0001F680"
        repetitions = 3
        fixture = BinaryXmlFixture()
        attribute = fixture.attribute(None, "value", text, raw_value=text)
        start = fixture.start("item", [attribute])
        end = fixture.end("item")
        events = [fixture.start("manifest")] + [start, end] * repetitions
        events += [fixture.end("manifest")]
        budget = (2 * len("manifest") + repetitions *
                  (2 * len("item") + len("value") + 2 * len(text)))
        for utf8 in (True, False):
            with self.subTest(utf8=utf8):
                data = fixture.build(events, utf8=utf8)
                with mock.patch.object(binary, "MAX_EXPANDED_STRING_CHARS", budget):
                    root = binary.parse_binary_xml(data)
                self.assertEqual(len(root.children), repetitions)
                for child in root.children:
                    self.assertEqual(child.attributes[0].value, text)
                    self.assertEqual(child.attributes[0].raw_value, text)
                with mock.patch.object(binary, "MAX_EXPANDED_STRING_CHARS", budget - 1):
                    with self.assertRaisesRegex(binary.BinaryXmlError, "cumulative string expansion"):
                        binary.parse_binary_xml(data)

    def test_shared_long_name_is_charged_on_every_reference(self) -> None:
        fixture = BinaryXmlFixture()
        shared_name = "n" * 480_000
        start, end = fixture.start(shared_name), fixture.end(shared_name)
        repetitions = 4
        events = [fixture.start("manifest")] + [start, end] * repetitions
        events += [fixture.end("manifest")]
        data = fixture.build(events, utf8=False)
        self.assertLess(len(data), binary.MAX_BINARY_XML_BYTES)
        budget = 2 * len("manifest") + 2 * repetitions * len(shared_name)
        with mock.patch.object(binary, "MAX_EXPANDED_STRING_CHARS", budget):
            root = binary.parse_binary_xml(data)
        self.assertEqual(len(root.children), repetitions)
        self.assertEqual(root.children[0].name, shared_name)
        self.assertIs(root.children[0].name, root.children[-1].name)
        amplified = fixture.build(
            [events[0]] + [start, end] * 1000 + [events[-1]], utf8=False)
        self.assertLess(len(amplified), binary.MAX_BINARY_XML_BYTES)
        with self.assertRaisesRegex(binary.BinaryXmlError, "cumulative string expansion"):
            binary.parse_binary_xml(amplified)

    def test_reused_raw_and_compiled_values_share_the_expansion_budget(self) -> None:
        text = "x" * 32_000
        repetitions = binary.MAX_EXPANDED_STRING_CHARS // len(text) + 1
        for utf8 in (True, False):
            for raw_only in (True, False):
                with self.subTest(utf8=utf8, raw_only=raw_only):
                    fixture = BinaryXmlFixture()
                    attribute = fixture.attribute(
                        None, "value", 0 if raw_only else text,
                        value_type=0x10 if raw_only else 0x03,
                        raw_value=text if raw_only else None)
                    start, end = fixture.start("item", [attribute]), fixture.end("item")
                    events = [fixture.start("manifest")] + [start, end] * repetitions
                    events += [fixture.end("manifest")]
                    data = fixture.build(events, utf8=utf8)
                    self.assertLess(len(data), binary.MAX_BINARY_XML_BYTES)
                    with self.assertRaisesRegex(binary.BinaryXmlError, "cumulative string expansion"):
                        binary.parse_binary_xml(data)

    def test_aliases_are_charged_per_reference_not_per_pool_entry(self) -> None:
        text = "n" * 32_000
        accepted_count = (binary.MAX_EXPANDED_STRING_CHARS - 2 * len("manifest")) // (2 * len(text))

        def aliased_document(count: int, utf8: bool, referenced: bool) -> bytes:
            fixture = BinaryXmlFixture()
            names = [text] + [f"alias{index}" for index in range(1, count)]
            for name in names:
                fixture.string(name)
            events = [fixture.start("manifest")]
            if referenced:
                for name in names:
                    events += [fixture.start(name), fixture.end(name)]
            events += [fixture.end("manifest")]
            parts = document_chunks(fixture.build(events, utf8=utf8))
            pool = bytearray(parts[0])
            # All alias indices refer to the first encoded record at offset zero.
            for index in range(1, count):
                struct.pack_into("<I", pool, 28 + index * 4, 0)
            parts[0] = bytes(pool)
            return document(parts)

        for utf8 in (True, False):
            with self.subTest(utf8=utf8):
                valid = aliased_document(accepted_count, utf8, True)
                self.assertLess(len(valid), binary.MAX_BINARY_XML_BYTES)
                root = binary.parse_binary_xml(valid)
                self.assertEqual(len(root.children), accepted_count)
                self.assertEqual(root.children[0].name, text)
                self.assertIs(root.children[0].name, root.children[-1].name)
                oversized = aliased_document(accepted_count + 1, utf8, True)
                self.assertLess(len(oversized), binary.MAX_BINARY_XML_BYTES)
                with self.assertRaisesRegex(binary.BinaryXmlError, "cumulative string expansion"):
                    binary.parse_binary_xml(oversized)
                unused = aliased_document(2 * accepted_count + 2, utf8, False)
                self.assertEqual(binary.parse_binary_xml(unused).children, [])


class BinaryXmlBoundsTests(unittest.TestCase):
    def assert_invalid(self, data: bytes) -> None:
        with self.assertRaises(binary.BinaryXmlError):
            binary.parse_binary_xml(data)

    def test_document_header_and_trailing_bytes(self) -> None:
        valid = minimal_fixture()
        cases = (b"", valid[:7], valid[:-1], valid + b"\0" * 4,
                 replace_number(valid, 0, 2, "<H"), replace_number(valid, 2, 12, "<H"),
                 replace_number(valid, 4, len(valid) - 4),
                 replace_number(valid, 4, len(valid) + 4),
                 replace_number(valid, 12, 7), replace_number(valid, 10, 7, "<H"))
        for index, data in enumerate(cases):
            with self.subTest(case=index):
                self.assert_invalid(data)

    def test_nonbytes_and_document_budget(self) -> None:
        for value in (None, "xml", bytearray(minimal_fixture()), b"x" * (1024 * 1024 + 1)):
            with self.subTest(type=type(value).__name__), self.assertRaises(binary.BinaryXmlError):
                binary.parse_binary_xml(value)

    def test_string_pool_header_count_and_offsets(self) -> None:
        original = document_chunks(minimal_fixture())
        pool = original[0]
        for offset, value, fmt in (
            (2, 24, "<H"), (8, 0, "<I"), (8, 0xFFFFFFFF, "<I"),
            (12, 1, "<I"), (16, 0x102, "<I"), (20, 28, "<I"),
            (20, len(pool), "<I"), (20, 33, "<I"), (24, 32, "<I"),
            (28, 0xFFFFFFFF, "<I"),
        ):
            with self.subTest(offset=offset, value=value):
                self.assert_invalid(document([replace_number(pool, offset, value, fmt)] + original[1:]))

    def test_utf8_invalid_bytes_lengths_and_terminator(self) -> None:
        original = document_chunks(minimal_fixture())
        pool = original[0]
        start, = struct.unpack_from("<I", pool, 20)
        for offset, value in ((start, 7), (start + 1, 0x7F), (start + 2, 0xFF),
                              (start + 10, 1)):
            with self.subTest(offset=offset):
                self.assert_invalid(document([replace_number(pool, offset, value, "<B")] + original[1:]))

    def test_utf16_unpaired_surrogate_missing_terminator_and_alignment(self) -> None:
        original = document_chunks(minimal_fixture(utf8=False))
        pool = original[0]
        start, = struct.unpack_from("<I", pool, 20)
        for offset, value, fmt in ((start + 2, 0xD800, "<H"), (start + 18, 1, "<H"),
                                   (start, 0x7FFF, "<H"), (28, 1, "<I")):
            with self.subTest(offset=offset, value=value):
                self.assert_invalid(document([replace_number(pool, offset, value, fmt)] + original[1:]))

    def test_string_records_cannot_overlap(self) -> None:
        fixture = BinaryXmlFixture()
        fixture.string("manifest")
        fixture.string("unused")
        parts = document_chunks(fixture.build([fixture.start("manifest"), fixture.end("manifest")]))
        parts[0] = replace_number(parts[0], 32, 1)
        self.assert_invalid(document(parts))

    def test_truncated_variable_length_prefix(self) -> None:
        for utf8 in (True, False):
            original = document_chunks(minimal_fixture(utf8=utf8))
            pool = original[0]
            start, = struct.unpack_from("<I", pool, 20)
            width = 1 if utf8 else 2
            bad = replace_number(pool, 28, len(pool) - start - width)
            bad = replace_number(bad, len(pool) - width, 0x80 if utf8 else 0x8000,
                                 "<B" if utf8 else "<H")
            with self.subTest(utf8=utf8):
                self.assert_invalid(document([bad] + original[1:]))

    def test_missing_repeated_or_misplaced_pool_and_map(self) -> None:
        pool, resource_map, start, end = document_chunks(minimal_fixture())
        cases = ([start, end], [pool, pool, start, end],
                 [pool, resource_map, resource_map, start, end],
                 [pool, start, resource_map, end], [pool, start, pool, end],
                 [pool, replace_number(resource_map, 2, 12, "<H"), start, end],
                 [pool, chunk(0x0180, struct.pack("<II", 1, 2)), start, end])
        for index, parts in enumerate(cases):
            with self.subTest(case=index):
                self.assert_invalid(document(parts))

    def test_unknown_and_text_chunks_fail_closed(self) -> None:
        parts = document_chunks(minimal_fixture())
        for kind in (0x0104, 0x0105, 0x9999):
            with self.subTest(kind=kind):
                self.assert_invalid(document(parts[:3] + [node(kind, b"\0" * 12)] + parts[3:]))

    def test_attribute_structure_indexes_types_and_duplicate_names(self) -> None:
        fixture = BinaryXmlFixture()
        attribute = fixture.attribute(None, "value", "text", raw_value="raw")
        events = [fixture.start("manifest", [attribute]), fixture.end("manifest")]
        original = document_chunks(fixture.build(events))
        start = original[2]
        cases = ((2, 12, "<H"), (12, 0xFFFFFFFE, "<I"), (20, 0xFFFFFFFE, "<I"),
                 (24, 16, "<H"), (26, 24, "<H"), (28, 2, "<H"),
                 (30, 2, "<H"), (32, 2, "<H"), (34, 2, "<H"),
                 (40, 0xFFFFFFFE, "<I"), (44, 0xFFFFFFFE, "<I"),
                 (48, 7, "<H"), (50, 1, "<B"), (51, 9, "<B"),
                 (52, 0xFFFFFFFE, "<I"))
        for offset, value, fmt in cases:
            with self.subTest(offset=offset):
                self.assert_invalid(document(original[:2] + [replace_number(start, offset, value, fmt)]
                                             + original[3:]))
        duplicate = fixture.start("manifest", [attribute, attribute])
        self.assert_invalid(fixture.build([duplicate, fixture.end("manifest")]))

    def test_duplicate_resource_ids_are_rejected(self) -> None:
        fixture = BinaryXmlFixture()
        attrs = [fixture.attribute(ANDROID_NS, "first", "1", resource_id=0x01010024),
                 fixture.attribute(ANDROID_NS, "second", "2", resource_id=0x01010024)]
        self.assert_invalid(fixture.build([
            fixture.start_namespace("android", ANDROID_NS), fixture.start("manifest", attrs),
            fixture.end("manifest"), fixture.end_namespace("android", ANDROID_NS)]))

    def test_bad_element_name_or_missing_string_index_is_rejected(self) -> None:
        for name in ("", "with space", "bad:name", "bad/name", "bad\0name"):
            fixture = BinaryXmlFixture()
            with self.subTest(name=name):
                self.assert_invalid(fixture.build([fixture.start(name), fixture.end(name)]))

    def test_mismatched_unclosed_multiple_and_missing_roots(self) -> None:
        fixture = BinaryXmlFixture()
        start, end = fixture.start("manifest"), fixture.end("manifest")
        cases = ([end], [start], [start, fixture.end("different")],
                 [start, end, start, end], [], [start, fixture.start("child"), end])
        for index, events in enumerate(cases):
            with self.subTest(case=index):
                self.assert_invalid(fixture.build(events))

    def test_depth_limit_has_an_accepted_boundary(self) -> None:
        fixture = BinaryXmlFixture()
        start, end = fixture.start("element"), fixture.end("element")
        binary.parse_binary_xml(fixture.build([start] * 256 + [end] * 256))
        self.assert_invalid(fixture.build([start] * 257 + [end] * 257))

    def test_active_namespace_binding_limit_accepts_256_and_rejects_257(self) -> None:
        for utf8 in (True, False):
            for count in (256, 257):
                with self.subTest(utf8=utf8, count=count):
                    fixture = BinaryXmlFixture()
                    bindings = [(f"p{index}", f"urn:{index}") for index in range(count)]
                    events = [fixture.start_namespace(prefix, uri) for prefix, uri in bindings]
                    uri = bindings[-1][1]
                    events += [fixture.start("manifest", namespace=uri),
                               fixture.end("manifest", namespace=uri)]
                    events += [fixture.end_namespace(prefix, uri)
                               for prefix, uri in reversed(bindings)]
                    data = fixture.build(events, utf8=utf8)
                    if count == 256:
                        root = binary.parse_binary_xml(data)
                        self.assertEqual(root.name, "manifest")
                        self.assertEqual(root.namespace, uri)
                    else:
                        with self.assertRaisesRegex(binary.BinaryXmlError,
                                                    "active namespace bindings exceed the limit"):
                            binary.parse_binary_xml(data)

    def test_undeclared_and_shadowed_namespace_uris_are_rejected(self) -> None:
        fixture = BinaryXmlFixture()
        self.assert_invalid(fixture.build([
            fixture.start("manifest", namespace="urn:unknown"),
            fixture.end("manifest", "urn:unknown")]))
        self.assert_invalid(fixture.build([
            fixture.start_namespace("p", "urn:outer"), fixture.start("manifest"),
            fixture.start_namespace("p", "urn:inner"),
            fixture.start("child", namespace="urn:outer"), fixture.end("child", "urn:outer"),
            fixture.end_namespace("p", "urn:inner"), fixture.end("manifest"),
            fixture.end_namespace("p", "urn:outer")]))

    def test_namespace_scope_order_duplicates_and_unused_bindings(self) -> None:
        fixture = BinaryXmlFixture()
        begin = fixture.start_namespace("p", "urn:one")
        finish = fixture.end_namespace("p", "urn:one")
        start, end = fixture.start("manifest"), fixture.end("manifest")
        cases = ([finish, start, end], [begin, finish, start, end],
                 [begin, begin, start, end, finish, finish], [begin, start, end],
                 [begin, start, finish, end],
                 [begin, start, end, fixture.end_namespace("p", "urn:wrong")],
                 [start, begin, end],
                 [start, begin, fixture.start("child"), fixture.end("child"),
                  fixture.start("sibling"), fixture.end("sibling"), finish, end],
                 [begin, fixture.start_namespace("q", "urn:two"), start, end,
                  finish, fixture.end_namespace("q", "urn:two")])
        for index, events in enumerate(cases):
            with self.subTest(case=index):
                self.assert_invalid(fixture.build(events))

    def test_reserved_namespace_bindings_and_namespace_node_size(self) -> None:
        for prefix, uri in (("xmlns", "urn:one"), ("p", "http://www.w3.org/2000/xmlns/"),
                            ("xml", "urn:wrong"), ("p", "http://www.w3.org/XML/1998/namespace"),
                            ("p", ""), ("p", "urn:bad\0value")):
            fixture = BinaryXmlFixture()
            with self.subTest(prefix=prefix, uri=uri):
                self.assert_invalid(fixture.build([
                    fixture.start_namespace(prefix, uri), fixture.start("manifest"),
                    fixture.end("manifest"), fixture.end_namespace(prefix, uri)]))
        fixture = BinaryXmlFixture()
        invalid = fixture.start_namespace("p", "urn:one") + b"\0" * 4
        invalid = replace_number(invalid, 4, len(invalid))
        self.assert_invalid(fixture.build([invalid, fixture.start("manifest"), fixture.end("manifest")]))


if __name__ == "__main__":
    unittest.main()
