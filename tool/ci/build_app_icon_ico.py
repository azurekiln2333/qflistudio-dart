"""Rebuild windows/runner/resources/app_icon.ico from the shared application icon.

The ICO feeds two consumers: Runner.rc embeds IDI_APP_ICON into qfli_dart.exe and
windows_installer.iss reuses the same file as SetupIconFile. Both break when a
frame is missing, so the frame set is fixed and every failure is reported.

Only the Python standard library is used. Pillow is not installed on the hosted
Windows image and a pinned download would add supply-chain risk for one file.
The source PNG is decoded here: palette, grayscale, RGB, RGBA, with or without
interlacing, plus tRNS transparency for palette and RGB images.
"""

import argparse
import struct
import sys
import zlib
from pathlib import Path


PNG_SIGNATURE = b'\x89PNG\r\n\x1a\n'
PNG_DEPTHS = (1, 2, 4, 8, 16)
DEFAULT_SIZES = (16, 24, 32, 48, 64, 128, 256)
# 256 is stored as PNG. Windows Vista and later accept it and Inno Setup 6.7.1
# reads the current file, which already carries a PNG 256 frame.
PNG_FRAME_MIN_SIZE = 256
# Adam7 interlace passes: start column, start row, column step, row step.
ADAM7_PASSES = (
    (0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4),
    (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2),
)


class Png:
    """Decoded RGBA pixels plus the source dimensions."""

    def __init__(self, width, height, pixels):
        self.width = width
        self.height = height
        self.pixels = pixels


def read_chunks(data):
    if not data.startswith(PNG_SIGNATURE):
        raise SystemExit('Not a PNG file: missing signature')
    position = len(PNG_SIGNATURE)
    while position + 8 <= len(data):
        length, kind = struct.unpack('>I4s', data[position:position + 8])
        end = position + 12 + length
        if end > len(data):
            raise SystemExit(f'Truncated PNG chunk: {kind!r}')
        yield kind, data[position + 8:position + 8 + length]
        position = end


def paeth(predicted_a, predicted_b, predicted_c):
    estimate = predicted_a + predicted_b - predicted_c
    distance_a = abs(estimate - predicted_a)
    distance_b = abs(estimate - predicted_b)
    distance_c = abs(estimate - predicted_c)
    if distance_a <= distance_b and distance_a <= distance_c:
        return predicted_a
    if distance_b <= distance_c:
        return predicted_b
    return predicted_c


def unfilter(raw, height, stride, bytes_per_pixel):
    """Undo the per-row PNG filters. Returns one bytes object per row."""
    rows = []
    previous = bytearray(stride)
    position = 0
    for _ in range(height):
        if position >= len(raw):
            raise SystemExit('PNG image data ended before the last row')
        filter_type = raw[position]
        position += 1
        line = bytearray(raw[position:position + stride])
        if len(line) != stride:
            raise SystemExit('PNG image data ended inside a row')
        position += stride
        if filter_type == 1:
            for index in range(bytes_per_pixel, stride):
                line[index] = (line[index] + line[index - bytes_per_pixel]) & 0xFF
        elif filter_type == 2:
            for index in range(stride):
                line[index] = (line[index] + previous[index]) & 0xFF
        elif filter_type == 3:
            for index in range(stride):
                left = line[index - bytes_per_pixel] if index >= bytes_per_pixel else 0
                line[index] = (line[index] + ((left + previous[index]) >> 1)) & 0xFF
        elif filter_type == 4:
            for index in range(stride):
                left = line[index - bytes_per_pixel] if index >= bytes_per_pixel else 0
                above = previous[index]
                upper_left = previous[index - bytes_per_pixel] if index >= bytes_per_pixel else 0
                line[index] = (line[index] + paeth(left, above, upper_left)) & 0xFF
        elif filter_type != 0:
            raise SystemExit(f'Unknown PNG row filter: {filter_type}')
        rows.append(bytes(line))
        previous = line
    return rows


def expand_row(row, width, channels, depth):
    """Split a filtered row into samples, widening sub-byte samples to 0-255."""
    if depth == 8:
        return list(row[:width * channels])
    if depth == 16:
        return [row[index] for index in range(0, width * channels * 2, 2)]
    samples = []
    mask = (1 << depth) - 1
    scale = 255 // mask
    needed = width * channels
    for byte in row:
        shift = 8 - depth
        while shift >= 0 and len(samples) < needed:
            samples.append(((byte >> shift) & mask) * scale)
            shift -= depth
    return samples


def to_rgba(row, width, color_type, depth, palette, transparency):
    samples = expand_row(row, width, {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color_type], depth)
    pixels = bytearray(width * 4)
    for x in range(width):
        if color_type == 3:
            index = samples[x]
            red, green, blue = palette[index * 3:index * 3 + 3]
            alpha = transparency[index] if index < len(transparency) else 255
        elif color_type == 2:
            red, green, blue = samples[x * 3:x * 3 + 3]
            alpha = 255
        elif color_type == 6:
            red, green, blue, alpha = samples[x * 4:x * 4 + 4]
        elif color_type == 0:
            red = green = blue = samples[x]
            alpha = 255
            if len(transparency) >= 2:
                # tRNS for grayscale stores the transparent sample value.
                key = transparency[0] if depth == 16 else transparency[1]
                if depth < 8:
                    key *= 255 // ((1 << depth) - 1)
                if samples[x] == key:
                    alpha = 0
        else:
            gray = samples[x * 2]
            red = green = blue = gray
            alpha = samples[x * 2 + 1]
        pixels[x * 4:x * 4 + 4] = bytes((red, green, blue, alpha))
    return pixels


def grid_offsets(axis, scale):
    """Integer box-filter coverage for one axis.

    Starts are evenly spaced and every window is at least one pixel wide, so a
    scale larger than the axis still yields valid offsets instead of a hole.
    """
    offsets = []
    last = max(0, axis - 1)
    for index in range(scale):
        start = min(index * axis // scale, last)
        end = min(max(start + 1, (index + 1) * axis // scale), axis)
        offsets.append((start, max(1, end - start)))
    return offsets


def downsample(image, size):
    """Exact area average. 1254 is not a power of two, so plain halving loses detail."""
    if size == image.width == image.height:
        return bytes(image.pixels)
    columns = grid_offsets(image.width, size)
    rows = grid_offsets(image.height, size)
    pixels = bytearray(size * size * 4)
    for target_y, (source_y, count_y) in enumerate(rows):
        for target_x, (source_x, count_x) in enumerate(columns):
            total = [0, 0, 0, 0]
            for y in range(source_y, source_y + count_y):
                for x in range(source_x, source_x + count_x):
                    offset = (min(y, image.height - 1) * image.width
                              + min(x, image.width - 1)) * 4
                    for channel in range(4):
                        total[channel] += image.pixels[offset + channel]
            divisor = count_x * count_y
            base = (target_y * size + target_x) * 4
            for channel in range(4):
                pixels[base + channel] = (total[channel] + divisor // 2) // divisor
    return bytes(pixels)


def dib_frame(pixels, size):
    """32-bit bottom-up DIB with an all-zero AND mask."""
    header = struct.pack('<IiiHHIIiiII', 40, size, size * 2, 1, 32, 0, 0, 0, 0, 0, 0)
    body = bytearray()
    for y in range(size - 1, -1, -1):
        for x in range(size):
            offset = (y * size + x) * 4
            red, green, blue = pixels[offset:offset + 3]
            # The application mark has no transparent pixel. Force every frame
            # opaque so a launcher or Explorer never shows a hole.
            body += bytes((blue, green, red, 255))
    mask_row = ((size + 31) // 32) * 4
    mask = bytes(mask_row * size)
    return header + bytes(body) + mask


def stored_deflate(data):
    """Wrap bytes in a zlib stream using stored (uncompressed) deflate blocks.

    zlib.compress output depends on the zlib build that CPython links. The
    workflow compares the committed ICO with the generated bytes, so the
    encoder must produce identical output on every hosted runner image. Stored
    blocks are fully defined by this function. The CRC and Adler-32 values are
    fixed by their specifications.
    """
    body = bytearray()
    for start in range(0, len(data), 65535):
        block = data[start:start + 65535]
        final = 1 if start + 65535 >= len(data) else 0
        body.append(final)
        body += struct.pack('<HH', len(block), len(block) ^ 0xFFFF)
        body += block
    if not data:
        body += b'\x01\x00\x00\xff\xff'
    return b'\x78\x01' + bytes(body) + struct.pack('>I', zlib.adler32(data) & 0xFFFFFFFF)


def png_frame(pixels, size):
    """Encode one square RGBA image as PNG using stored deflate blocks."""
    raw = bytearray()
    stride = size * 4
    for y in range(size):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]

    def chunk(kind, payload):
        crc = zlib.crc32(kind + payload) & 0xFFFFFFFF
        return struct.pack('>I', len(payload)) + kind + payload + struct.pack('>I', crc)

    header = struct.pack('>IIBBBBB', size, size, 8, 6, 0, 0, 0)
    return (PNG_SIGNATURE + chunk(b'IHDR', header) + chunk(b'IDAT', stored_deflate(bytes(raw)))
            + chunk(b'IEND', b''))


def build_ico(image, sizes):
    frames = []
    for size in sizes:
        if size > image.width or size > image.height:
            raise SystemExit(f'Frame {size}px is larger than the {image.width}px source')
        pixels = downsample(image, size)
        payload = png_frame(pixels, size) if size >= PNG_FRAME_MIN_SIZE else dib_frame(pixels, size)
        frames.append((size, payload))
    directory = struct.pack('<HHH', 0, 1, len(frames))
    offset = 6 + 16 * len(frames)
    entries = bytearray()
    data = bytearray()
    for size, payload in frames:
        dimension = 0 if size >= 256 else size
        entries += struct.pack('<BBBBHHII', dimension, dimension, 0, 0, 1, 32, len(payload), offset)
        data += payload
        offset += len(payload)
    return directory + bytes(entries) + bytes(data), frames


def decode_png(path):
    data = path.read_bytes()
    header = None
    palette = b''
    transparency = b''
    image_data = bytearray()
    for kind, payload in read_chunks(data):
        if kind == b'IHDR':
            header = struct.unpack('>IIBBBBB', payload)
        elif kind == b'PLTE':
            palette = payload
        elif kind == b'tRNS':
            transparency = payload
        elif kind == b'IDAT':
            image_data += payload
        elif kind == b'IEND':
            break
    if header is None:
        raise SystemExit(f'PNG header is missing: {path}')
    width, height, depth, color_type, compression, filtering, interlace = header
    if width != height:
        raise SystemExit(f'Source icon is not square: {width}x{height}')
    if depth not in PNG_DEPTHS:
        raise SystemExit(f'Unsupported PNG bit depth: {depth}')
    if color_type not in (0, 2, 3, 4, 6):
        raise SystemExit(f'Unsupported PNG colour type: {color_type}')
    if compression != 0 or filtering != 0:
        raise SystemExit('Unsupported PNG compression or filter method')
    if color_type == 3 and not palette:
        raise SystemExit('Palette PNG without a PLTE chunk')
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color_type]
    bits_per_pixel = channels * depth
    # IDAT holds one zlib stream. Passing it to unfilter unmodified feeds the
    # 0x78 header byte in as a row filter and fails on every real PNG.
    try:
        raw = zlib.decompress(bytes(image_data))
    except zlib.error as error:
        raise SystemExit(f'PNG image data is not a valid zlib stream: {error}')
    rows = []
    if interlace == 0:
        stride = (width * bits_per_pixel + 7) // 8
        rows = [to_rgba(row, width, color_type, depth, palette, transparency)
                for row in unfilter(raw, height, stride, max(1, bits_per_pixel // 8))]
    elif interlace == 1:
        rows = [bytearray(width * 4) for _ in range(height)]
        position = 0
        for start_x, start_y, step_x, step_y in ADAM7_PASSES:
            pass_width = (width - start_x + step_x - 1) // step_x if width > start_x else 0
            pass_height = (height - start_y + step_y - 1) // step_y if height > start_y else 0
            if pass_width == 0 or pass_height == 0:
                continue
            stride = (pass_width * bits_per_pixel + 7) // 8
            needed = pass_height * (stride + 1)
            pass_rows = unfilter(raw[position:position + needed], pass_height, stride,
                                 max(1, bits_per_pixel // 8))
            position += needed
            for row_index, row in enumerate(pass_rows):
                rgba = to_rgba(row, pass_width, color_type, depth, palette, transparency)
                target_y = start_y + row_index * step_y
                for column in range(pass_width):
                    target_x = start_x + column * step_x
                    rows[target_y][target_x * 4:target_x * 4 + 4] = rgba[column * 4:column * 4 + 4]
    else:
        raise SystemExit(f'Unsupported PNG interlace method: {interlace}')
    pixels = b''.join(bytes(row) for row in rows)
    return Png(width, height, pixels)


def verify(payload):
    """Parse the produced bytes back so a broken frame fails here, not in Inno Setup.

    Returns the frame table as (size, encoding) pairs. Every frame must be square,
    every size must be unique, and the sizes must be exactly the required set.
    """
    reserved, kind, count = struct.unpack('<HHH', payload[:6])
    if (reserved, kind) != (0, 1):
        raise SystemExit('ICO directory header is malformed')
    if count != len(DEFAULT_SIZES):
        raise SystemExit(f'ICO carries {count} frames, expected {len(DEFAULT_SIZES)}')
    table = []
    for index in range(count):
        entry = struct.unpack('<BBBBHHII', payload[6 + index * 16:22 + index * 16])
        width, height, _, _, planes, bits, length, offset = entry
        actual_size = width or 256
        if (height or 256) != actual_size:
            raise SystemExit(f'ICO frame {index} is not square: {width}x{height}')
        if planes != 1 or bits != 32:
            raise SystemExit(f'ICO frame {index} has planes={planes} bits={bits}')
        if offset + length > len(payload):
            raise SystemExit(f'ICO frame {index} points past the file end')
        body = payload[offset:offset + length]
        if actual_size >= PNG_FRAME_MIN_SIZE:
            if not body.startswith(PNG_SIGNATURE):
                raise SystemExit(f'ICO frame {index} is not a PNG')
            frame_width, frame_height = struct.unpack('>II', body[16:24])
            if (frame_width, frame_height) != (actual_size, actual_size):
                raise SystemExit(f'ICO frame {index} PNG is {frame_width}x{frame_height}')
            table.append((actual_size, 'png'))
        else:
            header_size, dib_width, dib_height, _, dib_bits = struct.unpack('<IiiHH', body[:16])
            if header_size != 40 or dib_width != actual_size or dib_height != actual_size * 2:
                raise SystemExit(f'ICO frame {index} DIB header is inconsistent')
            if dib_bits != 32:
                raise SystemExit(f'ICO frame {index} DIB is {dib_bits} bpp')
            table.append((actual_size, 'dib'))
    sizes = [size for size, _ in table]
    if len(set(sizes)) != len(sizes):
        raise SystemExit(f'ICO repeats a frame size: {sizes}')
    if sizes != sorted(DEFAULT_SIZES):
        raise SystemExit(f'ICO frames are {sizes}, expected {list(DEFAULT_SIZES)}')
    return table


def describe(path):
    """Print the frame table of an existing ICO after the same assertions."""
    payload = Path(path).read_bytes()
    table = verify(payload)
    for size, encoding in table:
        print(f'  {size}x{size} {encoding}')
    print(f'{path}: {len(table)} frames ({payload.__len__()} bytes)')
    return table


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path,
                        help='Master PNG, for example assets/app_icon.png')
    parser.add_argument('--output', type=Path,
                        help='ICO destination; omit it in --compare-only mode')
    parser.add_argument('--sizes', nargs='+', type=int, default=list(DEFAULT_SIZES),
                        help='Frame sizes in pixels (default: 16 24 32 48 64 128 256)')
    parser.add_argument('--describe', type=Path, metavar='ICO',
                        help='Print and validate the frame table of an existing ICO')
    parser.add_argument('--compare', type=Path, metavar='ICO',
                        help='Exit 3 when the generated bytes differ from this ICO; never writes it')
    args = parser.parse_args()
    if args.describe:
        describe(args.describe)
        return 0
    if not args.source:
        parser.error('--source is required unless --describe is used')
    if not args.output and not args.compare:
        parser.error('provide --output, --compare, or both')
    if args.output and args.compare and args.output.resolve() == args.compare.resolve():
        # Writing --output first would make the comparison read its own bytes.
        parser.error('--output and --compare must be different paths')
    if len(set(args.sizes)) != len(args.sizes):
        raise SystemExit('Frame sizes must be unique')
    sizes = sorted(args.sizes)
    if any(size < 16 or size > 256 for size in sizes):
        raise SystemExit('Frame sizes must stay within 16-256 pixels')
    missing = [size for size in DEFAULT_SIZES if size not in sizes]
    if missing:
        raise SystemExit(f'Windows requires the 16/24/32/48/64/128/256 frames; missing {missing}')
    source = args.source.resolve(strict=True)
    image = decode_png(source)
    payload, frames = build_ico(image, sizes)
    table = verify(payload)
    sizes_text = ', '.join(f'{size}x{size}' for size, _ in frames)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(payload)
        print(f'Wrote {args.output} with {len(table)} frames ({sizes_text}) from {source.name}')
    if args.compare:
        committed = args.compare.read_bytes() if args.compare.is_file() else b''
        if committed != payload:
            print(f'{args.compare} differs from the icon regenerated from {source.name}. '
                  'Upload the generated file and commit it before this guard can pass.',
                  file=sys.stderr)
            return 3
        print(f'{args.compare} matches the regenerated icon ({len(table)} frames: {sizes_text})')
    return 0


if __name__ == '__main__':
    sys.exit(main())
