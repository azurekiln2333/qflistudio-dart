"""Read the final APK's binary XML without a lossy XML/text rendering step.

Layout authority: AOSP frameworks/base at
1cdfff555f4a21f71ccc978290e2e212e2f8b168:
libs/androidfw/include/androidfw/ResourceTypes.h (ResChunk_header,
ResStringPool_header, ResXMLTree_node/attrExt/attribute and Res_value), and
libs/androidfw/ResourceTypes.cpp (string-pool length decoding and XML accessors).

This bounded manifest reader retains resource IDs, namespaces, raw strings and
compiled value types. It does not resolve resource references or enforce product
metadata policy. Styled strings, text nodes and unknown chunks are outside the
native-only manifest format and fail closed. It uses no external executable.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import struct


MAX_BINARY_XML_BYTES = 1024 * 1024
# Charge every decoded string reference to bound downstream ET materialization.
MAX_EXPANDED_STRING_CHARS = 4 * MAX_BINARY_XML_BYTES
MAX_ELEMENT_DEPTH = 256
MAX_NAMESPACE_BINDINGS = 256
TYPE_STRING = 0x03
TYPE_INT_DEC = 0x10
TYPE_INT_HEX = 0x11
TYPE_INT_BOOLEAN = 0x12

_NO_INDEX = 0xFFFFFFFF
_STRING_POOL = 0x0001
_XML = 0x0003
_START_NAMESPACE = 0x0100
_END_NAMESPACE = 0x0101
_START_ELEMENT = 0x0102
_END_ELEMENT = 0x0103
_RESOURCE_MAP = 0x0180
_VALUE_TYPES = frozenset((0, 1, 2, 3, 4, 5, 6, 7, 8, 16, 17, 18, 28, 29, 30, 31))
_XML_NAMESPACE = "http://www.w3.org/XML/1998/namespace"
_XMLNS_NAMESPACE = "http://www.w3.org/2000/xmlns/"


class BinaryXmlError(ValueError):
    """The bounded binary manifest is malformed or uses unsupported structure."""


@dataclass(frozen=True)
class BinaryAttribute:
    namespace: str | None
    name: str
    resource_id: int | None
    raw_value: str | None
    value_type: int
    value: int | str


@dataclass
class BinaryElement:
    namespace: str | None
    name: str
    attributes: list[BinaryAttribute] = field(default_factory=list)
    children: list[BinaryElement] = field(default_factory=list)


@dataclass(frozen=True)
class _Chunk:
    kind: int
    start: int
    header_size: int
    end: int


@dataclass
class _Namespace:
    prefix: str
    uri: str
    depth: int
    used: bool = False


class _Reader:
    def __init__(self, data: bytes):
        self.data = data
        self.strings: list[str] | None = None
        self.validated_names: set[str] = set()
        self.expanded_string_chars = 0
        self.resource_ids: list[int] = []
        self.namespaces: list[_Namespace] = []
        self.elements: list[BinaryElement] = []
        self.root: BinaryElement | None = None
        self.node_count = 0
        self.attribute_count = 0

    def unpack(self, fmt: str, position: int, end: int) -> tuple[int, ...]:
        size = struct.calcsize(fmt)
        if position < 0 or end > len(self.data) or position > end - size:
            raise BinaryXmlError("Binary XML field extends beyond its chunk")
        return struct.unpack_from(fmt, self.data, position)

    def chunk(self, position: int, end: int) -> _Chunk:
        kind, header, size = self.unpack("<HHI", position, end)
        if (position % 4 or header < 8 or header % 4 or size < header or
                size % 4 or size > end - position):
            raise BinaryXmlError("Invalid binary XML chunk size or alignment")
        return _Chunk(kind, position, header, position + size)

    def string(self, index: int, *, optional: bool = False) -> str | None:
        if optional and index == _NO_INDEX:
            return None
        if self.strings is None or index >= len(self.strings):
            raise BinaryXmlError("Binary XML string index is outside the pool")
        value = self.strings[index]
        self.expanded_string_chars += len(value)
        if self.expanded_string_chars > MAX_EXPANDED_STRING_CHARS:
            raise BinaryXmlError("Binary XML cumulative string expansion exceeds the limit")
        return value

    def length(self, position: int, end: int, utf8: bool) -> tuple[int, int]:
        width, fmt, flag, shift = (1, "<B", 0x80, 8) if utf8 else (2, "<H", 0x8000, 16)
        first, = self.unpack(fmt, position, end)
        position += width
        if first & flag:
            second, = self.unpack(fmt, position, end)
            position += width
            return ((first & (flag - 1)) << shift) | second, position
        return first, position

    def pool_string(self, position: int, end: int, utf8: bool) -> str:
        units, position = self.length(position, end, utf8)
        if utf8:
            byte_count, position = self.length(position, end, True)
            terminator = 1
        else:
            byte_count, terminator = units * 2, 2
        if byte_count > MAX_BINARY_XML_BYTES or byte_count > end - position - terminator:
            raise BinaryXmlError("Binary XML string length extends beyond the pool")
        raw = self.data[position:position + byte_count]
        if self.data[position + byte_count:position + byte_count + terminator] != b"\0" * terminator:
            raise BinaryXmlError("Binary XML string is not terminated")
        try:
            value = raw.decode("utf-8" if utf8 else "utf-16-le", errors="strict")
        except UnicodeDecodeError as error:
            raise BinaryXmlError("Binary XML string has invalid Unicode") from error
        if len(value.encode("utf-16-le")) // 2 != units:
            raise BinaryXmlError("Binary XML string UTF-16 length differs from its contents")
        return value

    def read_pool(self, chunk: _Chunk) -> None:
        if self.strings is not None or chunk.header_size != 28:
            raise BinaryXmlError("Duplicate or unsupported binary XML string pool")
        count, styles, flags, strings_start, styles_start = self.unpack(
            "<IIIII", chunk.start + 8, chunk.end)
        if styles or styles_start or flags & ~0x101:
            raise BinaryXmlError("Styled strings or unknown string-pool flags are unsupported")
        indices_end = chunk.start + chunk.header_size + count * 4
        start = chunk.start + strings_start
        if (not count or count > len(self.data) // 4 or indices_end > chunk.end or
                start < indices_end or start >= chunk.end or start % 4):
            raise BinaryXmlError("Invalid binary XML string-pool offsets or count")
        offsets = [self.unpack("<I", chunk.start + chunk.header_size + index * 4,
                               indices_end)[0] for index in range(count)]
        if any(offset >= chunk.end - start or (not flags & 0x100 and offset % 2)
               for offset in offsets):
            raise BinaryXmlError("Binary XML string offset is outside or misaligned in the pool")
        # Cache shared offsets and bound each record by the next distinct start.
        # This rejects overlapping encodings and prevents alias amplification.
        unique = sorted(set(offsets))
        decoded: dict[int, str] = {}
        for index, offset in enumerate(unique):
            end = start + unique[index + 1] if index + 1 < len(unique) else chunk.end
            decoded[offset] = self.pool_string(start + offset, end, bool(flags & 0x100))
        # Shared records decode once, but string() charges every decoded reference.
        # Repeated indices and aliases count toward the ET materialization bound.
        self.strings = [decoded[offset] for offset in offsets]

    def read_resource_map(self, chunk: _Chunk) -> None:
        if chunk.header_size != 8 or self.strings is None:
            raise BinaryXmlError("Invalid binary XML resource map")
        count = (chunk.end - chunk.start - 8) // 4
        if count > len(self.strings):
            raise BinaryXmlError("Binary XML resource map exceeds the string pool")
        self.resource_ids = [self.unpack("<I", chunk.start + 8 + index * 4, chunk.end)[0]
                             for index in range(count)]

    def name(self, value: str | None) -> str:
        if value and value in self.validated_names:
            return value
        if not value or any(ord(char) <= 0x20 or char in "<>/&='\" :" for char in value):
            raise BinaryXmlError("Invalid binary XML local name")
        self.validated_names.add(value)
        return value

    def namespace(self, index: int) -> str | None:
        uri = self.string(index, optional=True)
        if uri is None:
            return None
        active = {"xml": _XML_NAMESPACE}
        active.update((item.prefix, item.uri) for item in self.namespaces)
        if not uri or uri not in active.values():
            raise BinaryXmlError("Binary XML namespace is not in scope")
        return uri

    def ready_for_element(self) -> None:
        if self.root is not None and not self.elements:
            raise BinaryXmlError("Binary XML contains multiple roots or trailing nodes")
        if any(item.used and item.depth >= len(self.elements) for item in self.namespaces):
            raise BinaryXmlError("Binary XML namespace scope was not closed")

    def read_namespace(self, chunk: _Chunk) -> None:
        if chunk.end != chunk.start + 24:
            raise BinaryXmlError("Invalid binary XML namespace node size")
        prefix_index, uri_index = self.unpack("<II", chunk.start + 16, chunk.end)
        prefix = self.string(prefix_index, optional=True) or ""
        if prefix:
            self.name(prefix)
        uri = self.string(uri_index)
        if not uri or "\0" in uri or uri == _XMLNS_NAMESPACE or prefix == "xmlns":
            raise BinaryXmlError("Invalid binary XML namespace binding")
        if (prefix == "xml") != (uri == _XML_NAMESPACE):
            raise BinaryXmlError("Invalid reserved XML namespace binding")
        if chunk.kind == _START_NAMESPACE:
            if len(self.namespaces) >= MAX_NAMESPACE_BINDINGS:
                raise BinaryXmlError("Binary XML active namespace bindings exceed the limit")
            self.ready_for_element()
            if any(item.depth == len(self.elements) and item.prefix == prefix
                   for item in self.namespaces):
                raise BinaryXmlError("Duplicate namespace prefix at one element")
            self.namespaces.append(_Namespace(prefix, uri, len(self.elements)))
        else:
            if not self.namespaces:
                raise BinaryXmlError("Unmatched binary XML namespace end")
            current = self.namespaces[-1]
            if (not current.used or current.depth != len(self.elements) or
                    current.prefix != prefix or current.uri != uri):
                raise BinaryXmlError("Mismatched binary XML namespace end")
            self.namespaces.pop()

    def read_attribute(self, position: int, end: int) -> BinaryAttribute:
        ns, name_index, raw_index, size, reserved, value_type, value = self.unpack(
            "<IIIHBBI", position, end)
        if size != 8 or reserved != 0 or value_type not in _VALUE_TYPES:
            raise BinaryXmlError("Invalid binary XML typed attribute")
        resource_id = (self.resource_ids[name_index]
                       if name_index < len(self.resource_ids) else 0)
        return BinaryAttribute(
            namespace=self.namespace(ns), name=self.name(self.string(name_index)),
            resource_id=resource_id or None,
            raw_value=self.string(raw_index, optional=True), value_type=value_type,
            value=self.string(value) if value_type == TYPE_STRING else value,
        )

    def start_element(self, chunk: _Chunk) -> None:
        self.ready_for_element()
        if len(self.elements) >= MAX_ELEMENT_DEPTH:
            raise BinaryXmlError("Binary XML element depth exceeds the limit")
        ns, name_index, attribute_start, attribute_size, count, id_index, class_index, style_index = (
            self.unpack("<IIHHHHHH", chunk.start + 16, chunk.end))
        start = chunk.start + 16 + attribute_start
        if (attribute_start != 20 or attribute_size != 20 or
                start + count * attribute_size != chunk.end or
                any(index > count for index in (id_index, class_index, style_index))):
            raise BinaryXmlError("Invalid binary XML attribute offsets, size or count")
        self.attribute_count += count
        if self.attribute_count > len(self.data) // 20:
            raise BinaryXmlError("Binary XML attribute count exceeds its byte budget")
        for item in self.namespaces:
            if item.depth == len(self.elements):
                item.used = True
        element = BinaryElement(self.namespace(ns), self.name(self.string(name_index)))
        names: set[tuple[str | None, str]] = set()
        resource_ids: set[int] = set()
        for index in range(count):
            attribute = self.read_attribute(start + index * attribute_size, chunk.end)
            expanded = (attribute.namespace, attribute.name)
            if expanded in names:
                raise BinaryXmlError("Duplicate binary XML expanded attribute name")
            names.add(expanded)
            if attribute.resource_id is not None:
                if attribute.resource_id in resource_ids:
                    raise BinaryXmlError("Duplicate binary XML attribute resource ID")
                resource_ids.add(attribute.resource_id)
            element.attributes.append(attribute)
        if self.elements:
            self.elements[-1].children.append(element)
        else:
            self.root = element
        self.elements.append(element)

    def end_element(self, chunk: _Chunk) -> None:
        if chunk.end != chunk.start + 24 or not self.elements:
            raise BinaryXmlError("Invalid or unmatched binary XML element end")
        if any(item.depth >= len(self.elements) for item in self.namespaces):
            raise BinaryXmlError("Unclosed or unused binary XML namespace scope")
        ns, name_index = self.unpack("<II", chunk.start + 16, chunk.end)
        element = self.elements[-1]
        if (self.namespace(ns), self.name(self.string(name_index))) != (element.namespace, element.name):
            raise BinaryXmlError("Mismatched binary XML element end")
        self.elements.pop()

    def parse(self) -> BinaryElement:
        outer = self.chunk(0, len(self.data))
        if outer.kind != _XML or outer.header_size != 8 or outer.end != len(self.data):
            raise BinaryXmlError("Input is not one complete binary XML document")
        position = 8
        map_seen = False
        nodes_seen = False
        while position < outer.end:
            chunk = self.chunk(position, outer.end)
            if self.strings is None:
                if chunk.kind != _STRING_POOL:
                    raise BinaryXmlError("Binary XML must begin with its string pool")
                self.read_pool(chunk)
            elif chunk.kind == _RESOURCE_MAP:
                if map_seen or nodes_seen:
                    raise BinaryXmlError("Duplicate or misplaced binary XML resource map")
                self.read_resource_map(chunk)
                map_seen = True
            elif chunk.kind in (_START_NAMESPACE, _END_NAMESPACE, _START_ELEMENT, _END_ELEMENT):
                nodes_seen = True
                self.node_count += 1
                if chunk.header_size != 16 or self.node_count > len(self.data) // 16:
                    raise BinaryXmlError("Invalid binary XML node header or count")
                _, comment = self.unpack("<II", position + 8, chunk.end)
                self.string(comment, optional=True)
                if chunk.kind in (_START_NAMESPACE, _END_NAMESPACE):
                    self.read_namespace(chunk)
                elif chunk.kind == _START_ELEMENT:
                    self.start_element(chunk)
                else:
                    self.end_element(chunk)
            else:
                raise BinaryXmlError("Unsupported binary XML chunk or text node")
            position = chunk.end
        if self.root is None or self.elements or self.namespaces:
            raise BinaryXmlError("Binary XML root or namespace scopes are incomplete")
        return self.root


def parse_binary_xml(data: bytes) -> BinaryElement:
    """Decode one bounded, native-manifest binary XML document.

    Product checks must inspect both ``value_type`` and ``value``. In particular,
    a raw string spelling does not turn a compiled resource reference into a
    literal. Boolean values retain the Android uint32 payload (true is commonly
    0xffffffff); this parser deliberately does not coerce it to a Python bool.
    """
    if not isinstance(data, bytes) or not 8 <= len(data) <= MAX_BINARY_XML_BYTES:
        raise BinaryXmlError("Binary XML must contain 8..1048576 bytes")
    return _Reader(data).parse()
