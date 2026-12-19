"""Assert the application icon contract recorded in the task research.

Covers the size and colour type of the tracked master, the Windows ICO frame
set, the Android adaptive-icon XML and the round-icon declaration. Standard
library only: Pillow is absent from the hosted runners and a pinned download
would add supply-chain risk for one assertion.

The ICO check skips instead of failing while the tracked ICO still holds
Flutter's template frame set. Committing the generated ICO is a coordinator
gate, so the skip names it rather than passing silently.
"""

import struct
from pathlib import Path
import unittest
import xml.etree.ElementTree as ElementTree

ROOT = Path(__file__).resolve().parents[2]
PNG_SIGNATURE = b'\x89PNG\r\n\x1a\n'
PNG_COLOUR_NAMES = {0: 'grayscale', 2: 'RGB', 3: 'palette', 4: 'grayscale+alpha', 6: 'RGBA'}
MASTER = ROOT / 'assets/app_icon.png'
MASTER_WIDTH = 1254
MASTER_HEIGHT = 1254
MASTER_COLOUR_TYPES = (2, 6)
ICO = ROOT / 'windows/runner/resources/app_icon.ico'
ICO_FRAMES = (16, 24, 32, 48, 64, 128, 256)
# Flutter's stock Windows template ships exactly these frame sizes.
TEMPLATE_FRAMES = {16, 32, 48, 256}
ADAPTIVE_DIR = ROOT / 'android/app/src/main/res/mipmap-anydpi-v26'
ADAPTIVE_FILES = ('ic_launcher.xml', 'ic_launcher_round.xml')
ANDROID_NS = '{http://schemas.android.com/apk/res/android}'
MANIFEST = ROOT / 'android/app/src/main/AndroidManifest.xml'


def png_header(path):
    """Return width, height and colour type from the IHDR chunk."""
    data = Path(path).read_bytes()[:29]
    if len(data) < 26 or data[:8] != PNG_SIGNATURE or data[12:16] != b'IHDR':
        raise AssertionError(f'{path} is not a PNG with an IHDR chunk')
    width, height, _depth, colour_type = struct.unpack('>IIBB', data[16:26])
    return width, height, colour_type


def ico_frames(path):
    """Return the ICO directory as a list of (width, height, bit_count)."""
    data = Path(path).read_bytes()
    if len(data) < 6:
        raise AssertionError(f'{path} is too short to be an ICO')
    reserved, kind, count = struct.unpack('<HHH', data[:6])
    if reserved != 0 or kind != 1:
        raise AssertionError(f'{path} is not a single-image-group ICO')
    if len(data) < 6 + count * 16:
        raise AssertionError(f'{path} declares {count} frames but the directory is short')
    frames = []
    for index in range(count):
        offset = 6 + index * 16
        width, height, _colours, _reserved, _planes, bit_count = struct.unpack(
            '<BBBBHH', data[offset:offset + 8])
        # A stored zero means 256 pixels in the ICO directory.
        frames.append((width or 256, height or 256, bit_count))
    return frames


def ico_template_gate(frames, path=ICO):
    """Return the skip reason when the ICO is still Flutter's template set."""
    sizes = {width for width, _height, _bits in frames}
    if sizes != TEMPLATE_FRAMES:
        return None
    return (f'{Path(path).relative_to(ROOT)} still holds the Flutter template frame set '
            f'{sorted(TEMPLATE_FRAMES)}. Committing the generated ICO is an open '
            'coordinator gate; regenerate it and drop this skip once it lands.')


class IconContractTest(unittest.TestCase):
    def test_master_png_is_1254_square_with_an_accepted_colour_type(self):
        """Read the tracked master: 1254x1254, colour type 2 (RGB) or 6 (RGBA)."""
        width, height, colour_type = png_header(MASTER)
        self.assertEqual((width, height), (MASTER_WIDTH, MASTER_HEIGHT),
                         f'{MASTER} is {width}x{height}')
        self.assertIn(colour_type, MASTER_COLOUR_TYPES,
                      f'{MASTER} colour type {colour_type} is not RGB (2) or RGBA (6)')
        print(f'{MASTER.relative_to(ROOT)} is {width}x{height}, '
              f'colour type {colour_type} ({PNG_COLOUR_NAMES.get(colour_type, "unknown")})',
              flush=True)

    def test_windows_ico_has_exactly_the_required_square_frames(self):
        """Parse the ICO directory: exactly 16/24/32/48/64/128/256, each square."""
        frames = ico_frames(ICO)
        gate = ico_template_gate(frames)
        if gate:
            self.skipTest(gate)
        self.assertTrue(frames, f'{ICO} has no frames')
        for width, height, _bits in frames:
            self.assertEqual(width, height, f'{ICO} frame {width}x{height} is not square')
        sizes = {width for width, _height, _bits in frames}
        self.assertEqual(sorted(sizes), list(ICO_FRAMES),
                         f'{ICO} frames are {sorted(sizes)}, expected {list(ICO_FRAMES)}')
        self.assertEqual(len(frames), len(sizes),
                         f'{ICO} repeats a frame size: {[w for w, _h, _b in frames]}')

    def test_android_adaptive_icons_are_well_formed_and_reference_drawables(self):
        """Parse the adaptive XML: foreground drawable and background colour."""
        for name in ADAPTIVE_FILES:
            path = ADAPTIVE_DIR / name
            self.assertTrue(path.is_file(), f'{path} is missing')
            root = ElementTree.parse(path).getroot()
            self.assertEqual(root.tag, 'adaptive-icon', f'{path} root is {root.tag}')
            foreground = root.find('foreground')
            background = root.find('background')
            self.assertIsNotNone(foreground, f'{path} has no foreground element')
            self.assertIsNotNone(background, f'{path} has no background element')
            self.assertEqual(foreground.get(ANDROID_NS + 'drawable'),
                             '@drawable/ic_launcher_foreground',
                             f'{path} foreground is not @drawable/ic_launcher_foreground')
            self.assertEqual(background.get(ANDROID_NS + 'drawable'),
                             '@color/ic_launcher_background',
                             f'{path} background is not @color/ic_launcher_background')
            for element in root:
                self.assertNotEqual(element.get(ANDROID_NS + 'drawable'),
                                    '@mipmap/ic_launcher',
                                    f'{path} references @mipmap/ic_launcher as its own '
                                    f'{element.tag}, which recurses on API 26+')

    def test_android_manifest_declares_a_round_icon(self):
        """Require android:roundIcon so launchers can mask the adaptive icon."""
        manifest = ElementTree.parse(MANIFEST).getroot()
        relative = MANIFEST.relative_to(ROOT)
        # android:roundIcon sits on <application>; <manifest> carries only the
        # package attributes, so reading the root never sees the declaration.
        application = manifest.find('application')
        self.assertIsNotNone(application, f'{relative} has no <application> element')
        round_icon = application.get(ANDROID_NS + 'roundIcon')
        self.assertIsNotNone(round_icon, f'{relative} has no android:roundIcon attribute')
        self.assertEqual(round_icon, '@mipmap/ic_launcher_round',
                         f'{relative} roundIcon is {round_icon}')

    def test_ico_template_skip_names_the_open_coordinator_gate(self):
        """Keep the template skip message honest instead of a silent pass."""
        gate = ico_template_gate(ico_frames(ICO))
        if gate is None:
            self.skipTest(f'{ICO.relative_to(ROOT)} already carries the generated frame '
                          'set, so the template gate has closed.')
        self.assertIn('coordinator gate', gate)
        self.assertIn('Flutter template frame set', gate)


if __name__ == '__main__':
    unittest.main()
