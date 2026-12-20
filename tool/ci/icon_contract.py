"""Single source of truth for every application icon this repository tracks.

One table drives three consumers: the cloud generators (`generate_icons.py`),
the tracked-file guards in the icon workflows, and the fixture test in
`test_icon_contract.py`. Rasterisation stays on GitHub-hosted runners; this
module only declares sizes, formats and opacity rules, and proves the result
from the real bytes.

Standard library only. Pixels come from `build_app_icon_ico.decode_png`, so a
file is judged by what it contains, not by a tool's format string.
"""

import struct

import build_app_icon_ico

PNG_SIGNATURE = b'\x89PNG\r\n\x1a\n'
COLOUR_NAMES = {
    0: 'grayscale',
    2: 'RGB',
    3: 'palette',
    4: 'grayscale+alpha',
    6: 'RGBA',
}

ANDROID_RES = 'android/app/src/main/res'
IOS_ICONS = 'ios/Runner/Assets.xcassets/AppIcon.appiconset'
MACOS_ICONS = 'macos/Runner/Assets.xcassets/AppIcon.appiconset'
OHOS_APP = 'ohos/AppScope/resources/base/media/app_icon.png'
OHOS_ENTRY = 'ohos/entry/src/main/resources/base/media/icon.png'
OHOS_TEST = 'ohos/entry/src/ohosTest/resources/base/media/icon.png'

# macOS keeps its alpha channel, insets the artwork to Apple's 824/1024 grid
# and rounds the silhouette, so Finder and the Dock never show a full-bleed
# plate. The visual result on a real Dock stays a human review gate.
MACOS_CONTENT_RATIO = 824 / 1024
MACOS_CORNER_RATIO = 0.2237


class ContractError(AssertionError):
    """A tracked or generated icon breaks its declared contract."""


class Target:
    """One icon file: exact pixel size, PNG colour type and alpha policy.

    `colour_type` 2 means PNG24: no alpha channel at all, so the image cannot
    carry transparency. `colour_type` 6 means PNG32 with a retained alpha
    channel. `mark` is the edge in pixels of the opaque artwork centred on a
    transparent canvas; None means the artwork covers the whole canvas.
    `flatten` composites the mark over the launcher background colour, which is
    what an opaque legacy launcher icon needs.
    """

    __slots__ = ('path', 'size', 'colour_type', 'mark', 'flatten', 'rounded')

    def __init__(self, path, size, colour_type, mark=None, flatten=False,
                 rounded=False):
        self.path = path
        self.size = size
        self.colour_type = colour_type
        self.mark = mark
        self.flatten = flatten
        self.rounded = rounded

    @property
    def policy(self):
        if self.rounded:
            return 'rounded'
        if self.mark is not None:
            return 'padded'
        return 'opaque' if self.colour_type == 2 else 'channel'

    def __repr__(self):
        return f'Target({self.path!r}, {self.size}, {self.colour_type})'


def _ios(name, size):
    return Target(f'{IOS_ICONS}/{name}', size, 2)


def _macos(name, size):
    return Target(f'{MACOS_ICONS}/{name}', size, 6,
                  mark=max(1, round(size * MACOS_CONTENT_RATIO)), rounded=True)


ANDROID_TARGETS = [
    # Legacy launchers mask these, so they stay full-bleed and opaque.
    Target(f'{ANDROID_RES}/mipmap-mdpi/ic_launcher.png', 48, 2, flatten=True),
    Target(f'{ANDROID_RES}/mipmap-hdpi/ic_launcher.png', 72, 2, flatten=True),
    Target(f'{ANDROID_RES}/mipmap-xhdpi/ic_launcher.png', 96, 2, flatten=True),
    Target(f'{ANDROID_RES}/mipmap-xxhdpi/ic_launcher.png', 144, 2, flatten=True),
    Target(f'{ANDROID_RES}/mipmap-xxxhdpi/ic_launcher.png', 192, 2, flatten=True),
    # A 184 px mark fits inside the 264 px safe circle of the 432 px layer.
    Target(f'{ANDROID_RES}/drawable-nodpi/ic_launcher_foreground.png', 432, 6, mark=184),
]

OHOS_TARGETS = [
    Target(OHOS_APP, 512, 2),
    Target(OHOS_ENTRY, 1024, 2),
    Target(OHOS_TEST, 114, 2),
]

APPLE_TARGETS = [
    _ios('Icon-App-20x20@1x.png', 20),
    _ios('Icon-App-20x20@2x.png', 40),
    _ios('Icon-App-20x20@3x.png', 60),
    _ios('Icon-App-29x29@1x.png', 29),
    _ios('Icon-App-29x29@2x.png', 58),
    _ios('Icon-App-29x29@3x.png', 87),
    _ios('Icon-App-40x40@1x.png', 40),
    _ios('Icon-App-40x40@2x.png', 80),
    _ios('Icon-App-40x40@3x.png', 120),
    _ios('Icon-App-60x60@2x.png', 120),
    _ios('Icon-App-60x60@3x.png', 180),
    _ios('Icon-App-76x76@1x.png', 76),
    _ios('Icon-App-76x76@2x.png', 152),
    _ios('Icon-App-83.5x83.5@2x.png', 167),
    _ios('Icon-App-1024x1024@1x.png', 1024),
    _macos('app_icon_16.png', 16),
    _macos('app_icon_32.png', 32),
    _macos('app_icon_64.png', 64),
    _macos('app_icon_128.png', 128),
    _macos('app_icon_256.png', 256),
    _macos('app_icon_512.png', 512),
    _macos('app_icon_1024.png', 1024),
]

WEB_TARGETS = [
    Target('web/favicon.png', 16, 6),
    Target('web/icons/Icon-192.png', 192, 2),
    Target('web/icons/Icon-512.png', 512, 2),
    # A maskable icon needs a 10 percent safe-zone pad: the mark covers 80
    # percent of the canvas so the platform crop keeps all of it.
    Target('web/icons/Icon-maskable-192.png', 192, 6, mark=154),
    Target('web/icons/Icon-maskable-512.png', 512, 6, mark=410),
]

PLATFORMS = {
    'android': ANDROID_TARGETS,
    'ohos': OHOS_TARGETS,
    'apple': APPLE_TARGETS,
    'web': WEB_TARGETS,
}


def probe(path):
    """Return the IHDR fields plus whether a tRNS chunk is present."""
    data = path.read_bytes()
    if len(data) < 33 or data[:8] != PNG_SIGNATURE:
        raise ContractError(f'{path}: not a PNG file (missing signature)')
    if data[12:16] != b'IHDR':
        raise ContractError(f'{path}: first chunk is {data[12:16]!r}, not IHDR')
    width, height, depth, colour_type = struct.unpack('>IIBB', data[16:26])
    transparency = False
    position = 8
    while position + 8 <= len(data):
        length = struct.unpack('>I', data[position:position + 4])[0]
        kind = data[position + 4:position + 8]
        if kind == b'tRNS':
            transparency = True
        if kind in (b'IDAT', b'IEND'):
            break
        position += 12 + length
    return {
        'width': width,
        'height': height,
        'depth': depth,
        'colour_type': colour_type,
        'transparency': transparency,
        'bytes': len(data),
    }


def alpha_range(path):
    """Decode the real pixels and return the minimum and maximum alpha byte."""
    image = build_app_icon_ico.decode_png(path)
    alpha = image.pixels[3::4]
    return min(alpha), max(alpha)


def describe(path, root):
    header = probe(root / path.path)
    parts = [f'{path.path}: {header["width"]}x{header["height"]}',
             f'colour-type={header["colour_type"]}',
             f'({COLOUR_NAMES.get(header["colour_type"], "unknown")})',
             f'depth={header["depth"]}']
    if header['colour_type'] == 6:
        low, high = alpha_range(root / path.path)
        parts.append(f'alpha={low}..{high}')
    elif header['transparency']:
        parts.append('tRNS=present')
    else:
        parts.append('alpha=none')
    return ' '.join(parts)


def verify(target, root):
    """Raise ContractError unless root/target.path meets the table.

    Every failure names the file, the rule and both the observed and the
    required value, so a red run never needs a second guess.
    """
    path = root / target.path
    if not path.is_file():
        raise ContractError(
            f'{target.path}: file is missing. Generate it on a hosted runner with '
            f'tool/ci/generate_icons.py and commit the artifact byte for byte.')
    header = probe(path)
    if (header['width'], header['height']) != (target.size, target.size):
        raise ContractError(
            f'{target.path}: {header["width"]}x{header["height"]}, '
            f'expected {target.size}x{target.size}.')
    if header['depth'] != 8:
        raise ContractError(f'{target.path}: bit depth {header["depth"]}, expected 8.')
    if header['colour_type'] != target.colour_type:
        expected = ('PNG24 / colour type 2 (no alpha channel)'
                    if target.colour_type == 2
                    else 'PNG32 / colour type 6 (RGBA)')
        raise ContractError(
            f'{target.path}: colour type {header["colour_type"]} '
            f'({COLOUR_NAMES.get(header["colour_type"], "unknown")}), '
            f'expected {target.colour_type}. The file must be {expected}.')
    if target.colour_type == 2 and header['transparency']:
        raise ContractError(
            f'{target.path}: carries a tRNS chunk, so a pixel can still be '
            f'transparent. An opaque target must not have one.')
    if target.policy == 'padded':
        low, high = alpha_range(path)
        if low != 0 or high != 255:
            raise ContractError(
                f'{target.path}: alpha range {low}..{high}, expected 0..255. '
                f'A padded target needs fully transparent padding around '
                f'fully opaque artwork.')
    elif target.policy == 'rounded':
        # A rounded plate keeps alpha, so the corner pixel must be transparent
        # while the centre stays fully opaque.
        low, high = alpha_range(path)
        if low != 0:
            raise ContractError(
                f'{target.path}: alpha range {low}..{high}, expected a minimum of 0. '
                f'The rounded silhouette is missing outside the corner radius.')
        if high != 255:
            raise ContractError(
                f'{target.path}: alpha range {low}..{high}, expected a maximum of 255.')
        image = build_app_icon_ico.decode_png(path)
        size = target.size
        corners = [0, size - 1, (size - 1) * size, size * size - 1]
        for index in corners:
            if image.pixels[index * 4 + 3] != 0:
                raise ContractError(
                    f'{target.path}: corner pixel is opaque, so the plate is '
                    f'square instead of rounded.')
        centre = ((size // 2) * size + size // 2) * 4
        if image.pixels[centre + 3] != 255:
            raise ContractError(
                f'{target.path}: centre pixel is not fully opaque.')
    elif target.colour_type == 6:
        # Alpha is retained by design; the file must still hold at least one
        # fully opaque pixel or the mark would be invisible.
        low, high = alpha_range(path)
        if high != 255:
            raise ContractError(
                f'{target.path}: alpha range {low}..{high}, expected a maximum of 255.')
    return describe(target, root)


def verify_all(platforms, root):
    """Verify every target for the named platforms and return observation lines."""
    lines = []
    failures = []
    for platform in platforms:
        if platform not in PLATFORMS:
            raise ContractError(f'unknown icon platform: {platform}')
        for target in PLATFORMS[platform]:
            try:
                lines.append(verify(target, root))
            except ContractError as error:
                failures.append(f'{platform}: {error}')
    if failures:
        raise ContractError('\n'.join(failures))
    return lines
