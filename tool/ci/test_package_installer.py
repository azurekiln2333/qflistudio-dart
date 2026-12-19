import json
import os
from pathlib import Path
import plistlib
import shutil
import struct
import subprocess
import tempfile
import unittest
import zipfile
import zlib
from unittest.mock import patch

import package_installer


class PackageInstallerTest(unittest.TestCase):
    def test_reads_the_application_version(self):
        with tempfile.TemporaryDirectory() as directory:
            pubspec = Path(directory) / 'pubspec.yaml'
            pubspec.write_text('name: qfli_dart\nversion: 1.2.3+45\nenvironment:\n  sdk: ^3.0.0\n')
            self.assertEqual(package_installer.read_version(pubspec), '1.2.3+45')
            pubspec.write_text('name: qfli_dart\n')
            with self.assertRaises(SystemExit):
                package_installer.read_version(pubspec)

    def test_reads_the_repository_version(self):
        version = package_installer.read_version(package_installer.ROOT / 'pubspec.yaml')
        package_installer.windows_file_version(version)

    def test_maps_the_version_to_a_windows_file_version(self):
        self.assertEqual(package_installer.windows_file_version('1.2.3+45'), '1.2.3.45')
        self.assertEqual(package_installer.windows_file_version('1.2.3'), '1.2.3.0')
        with self.assertRaises(SystemExit):
            package_installer.windows_file_version('1.2.3-beta')

    def test_parses_shared_library_dependencies(self):
        output = 'shlibs:Depends=libc6 (>= 2.34), libgtk-3-0t64 (>= 3.24)\n'
        self.assertEqual(package_installer.parse_shlib_depends(output),
                         'libc6 (>= 2.34), libgtk-3-0t64 (>= 3.24)')
        with self.assertRaises(SystemExit):
            package_installer.parse_shlib_depends('shlibs:Depends=\n')

    def test_writes_debian_control_fields(self):
        control = package_installer.debian_control('1.0.0+1', 'libc6 (>= 2.34)', 2048)
        fields = dict(line.split(': ', 1) for line in control.splitlines() if not line.startswith(' '))
        self.assertEqual(fields['Package'], 'qfli-dart-wing')
        self.assertEqual(fields['Version'], '1.0.0+1')
        self.assertEqual(fields['Architecture'], 'amd64')
        self.assertEqual(fields['Installed-Size'], '2048')
        self.assertEqual(fields['Depends'], 'libc6 (>= 2.34)')
        self.assertTrue(control.endswith('\n'))

    def test_desktop_entry_starts_the_launcher(self):
        entry = package_installer.desktop_entry()
        self.assertIn('Exec=qfli-dart-wing\n', entry)
        self.assertIn('Icon=com.azurekiln.qfli.dartwing\n', entry)

    @staticmethod
    def write_png(path, width, height):
        """Write a minimal valid PNG so the probe exercises real bytes."""
        def chunk(kind, payload):
            body = kind + payload
            return (struct.pack('>I', len(payload)) + body
                    + struct.pack('>I', zlib.crc32(body) & 0xffffffff))
        ihdr = struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)
        raw = b''.join(b'\x00' + b'\x00\x00\x00' * width for _ in range(height))
        Path(path).write_bytes(package_installer.PNG_SIGNATURE + chunk(b'IHDR', ihdr)
                               + chunk(b'IDAT', zlib.compress(raw)) + chunk(b'IEND', b''))

    def test_reads_png_dimensions_from_the_header(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'icon.png'
            self.write_png(path, 1254, 1254)
            self.assertEqual(package_installer.png_size(path), (1254, 1254))

    def test_rejects_a_non_png_source(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'icon.png'
            path.write_bytes(b'GIF89a' + b'\x00' * 40)
            with self.assertRaises(SystemExit):
                package_installer.png_size(path)

    def test_copies_a_pixmap_already_within_bounds(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'source.png'
            destination = Path(directory) / 'staged.png'
            self.write_png(source, 256, 256)
            self.assertEqual(package_installer.stage_debian_icon(source, destination), (256, 256))
            self.assertEqual(destination.read_bytes(), source.read_bytes())

    def test_rejects_a_non_square_pixmap(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'source.png'
            self.write_png(source, 1024, 768)
            with self.assertRaises(SystemExit):
                package_installer.stage_debian_icon(source, Path(directory) / 'staged.png')

    def test_reduces_an_oversized_pixmap_to_512(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / 'source.png'
            destination = Path(directory) / 'staged.png'
            self.write_png(source, 1254, 1254)
            commands = []

            def command(arguments, **options):
                commands.append(arguments)
                # The production call resizes; reproduce the observable result.
                self.write_png(destination, package_installer.DEBIAN_ICON_MAX,
                               package_installer.DEBIAN_ICON_MAX)

            with patch.object(package_installer, 'run', command):
                self.assertEqual(package_installer.stage_debian_icon(source, destination),
                                 (512, 512))
            self.assertEqual(commands[0][:2], ['convert', source])
            self.assertIn('-resize', commands[0])
            self.assertIn('512x512', commands[0])

    def test_linux_job_installs_imagemagick(self):
        """The resize above runs `convert`; Ubuntu 24.04 does not ship it.

        The hosted runner image omits ImageMagick, so the Linux build job must
        install it. Without this the installer step fails at run time, and the
        mocked unit test cannot see it.
        """
        workflow = (package_installer.ROOT / '.github/workflows/application-build.yml').read_text(
            encoding='utf-8')
        installed = [line.split('apt-get install', 1)[1].split()
                     for line in workflow.splitlines() if 'apt-get install' in line]
        self.assertTrue(installed, 'application-build.yml has no apt-get install line')
        # Drop the sudo flag so only package names remain.
        packages = [name for line in installed for name in line if not name.startswith('-')]
        self.assertIn('imagemagick', packages)

    def test_writes_checksum_signing_note_and_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            target = output / 'package.deb'
            target.write_bytes(b'installer')
            application = output / 'application.json'
            application.write_text(json.dumps({'commit': 'abc', 'signing': 'unsigned'}))
            package_installer.write_records(
                output, target, 'linux', '1.0.0+1', application,
                {'format': 'deb', 'installVerified': True})
            digest = package_installer.sha256(target)
            self.assertEqual((output / 'SHA256SUMS').read_bytes(),
                             f'{digest}  package.deb\n'.encode())
            self.assertIn(b'Unsigned Debian package', (output / 'SIGNING.txt').read_bytes())
            record = json.loads((output / 'provenance.json').read_text())
            self.assertEqual(record['commit'], 'abc')
            self.assertEqual(record['installer']['file'], 'package.deb')
            self.assertEqual(record['installer']['sha256'], digest)
            self.assertEqual(record['installer']['applicationVersion'], '1.0.0+1')
            self.assertFalse(record['installer']['applicationUiVerified'])
            self.assertTrue(record['installer']['installVerified'])

    def write_ipa(self, directory, extra=()):
        package = Path(directory) / 'app.ipa'
        info = plistlib.dumps({'CFBundleIdentifier': 'com.example.app',
                               'CFBundleShortVersionString': '1.0.0',
                               'CFBundleVersion': '1'}, fmt=plistlib.FMT_BINARY)
        with zipfile.ZipFile(package, 'w') as archive:
            archive.writestr('Payload/Runner.app/Info.plist', info)
            for name in ['Runner', 'Frameworks/App.framework/App',
                         'Frameworks/Flutter.framework/Flutter']:
                archive.writestr('Payload/Runner.app/' + name, b'binary')
            for name in extra:
                archive.writestr(name, b'extra')
        return package

    def test_accepts_an_unsigned_ipa(self):
        with tempfile.TemporaryDirectory() as directory:
            details = package_installer.verify_ios(self.write_ipa(directory))
        self.assertEqual(details['bundleIdentifier'], 'com.example.app')
        self.assertEqual(details['bundleShortVersion'], '1.0.0')
        self.assertEqual(details['bundleVersion'], '1')
        self.assertFalse(details['machOSignatureVerified'])
        self.assertEqual(details['signing'], 'unsigned')
        self.assertFalse(details['installVerified'])

    def test_ios_packaging_removes_inherited_signatures_only_in_staging(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / 'Runner.xcarchive'
            source = archive / 'Products/Applications/Runner.app'
            source.mkdir(parents=True)
            (source / 'Info.plist').write_bytes(plistlib.dumps({}))
            (source / 'Runner').write_bytes(b'application')
            signature = Path('Frameworks/Flutter.framework/_CodeSignature')
            (source / signature).mkdir(parents=True)
            (source / signature / 'CodeResources').write_bytes(b'upstream seal')
            commands = []

            def command(arguments, **options):
                commands.append(arguments)
                if arguments[0] == 'ditto':
                    shutil.copytree(arguments[1], arguments[2])
                elif arguments[0] == 'codesign':
                    self.assertNotEqual(arguments[-1], source / signature.parent)
                    self.assertEqual(arguments[1], '--remove-signature')
                elif arguments[0] == 'zip':
                    staged = Path(options['cwd']) / 'Payload/Runner.app'
                    self.assertFalse((staged / signature).exists())
                    self.assertEqual((staged / 'Runner').read_bytes(), b'application')
                else:
                    self.fail(f'Unexpected packaging command: {arguments}')

            with patch.object(package_installer, 'run', side_effect=command):
                package_installer.build_ios(archive, root)
            self.assertEqual([command[0] for command in commands], ['ditto', 'codesign', 'zip'])
            self.assertEqual((source / signature / 'CodeResources').read_bytes(), b'upstream seal')

    def test_ios_signature_removal_failure_keeps_the_resource_seal(self):
        with tempfile.TemporaryDirectory() as directory:
            app = Path(directory) / 'Runner.app'
            signature = app / 'Frameworks/Flutter.framework/_CodeSignature'
            signature.mkdir(parents=True)
            seal = signature / 'CodeResources'
            seal.write_bytes(b'upstream seal')
            with patch.object(package_installer, 'run',
                              side_effect=subprocess.CalledProcessError(1, 'codesign')):
                with self.assertRaises(subprocess.CalledProcessError):
                    package_installer.remove_ios_bundle_signatures(app)
            self.assertEqual(seal.read_bytes(), b'upstream seal')

    def test_rejects_an_ipa_with_a_profile_or_stray_entries(self):
        with tempfile.TemporaryDirectory() as directory:
            for extra in ['Payload/Runner.app/embedded.mobileprovision',
                          'Payload/Runner.app/_CodeSignature/CodeResources',
                          'Payload/Runner.app/Frameworks/App.framework/_CodeSignature/CodeResources',
                          'Payload/Runner.app/PlugIns/Extension.appex/embedded.mobileprovision',
                          'Symbols/Runner.symbols']:
                with self.assertRaises(SystemExit):
                    package_installer.verify_ios(self.write_ipa(directory, [extra]))

    def test_rejects_an_ipa_without_the_flutter_framework(self):
        with tempfile.TemporaryDirectory() as directory:
            package = Path(directory) / 'app.ipa'
            with zipfile.ZipFile(package, 'w') as archive:
                archive.writestr('Payload/Runner.app/Info.plist', plistlib.dumps({}))
                archive.writestr('Payload/Runner.app/Runner', b'binary')
            with self.assertRaises(SystemExit):
                package_installer.verify_ios(package)

    def make_macos_app(self, directory):
        app = Path(directory) / 'QFLIDartWing.app'
        sdk = app / 'Contents/Helpers/dart-sdk/arm64'
        resources = app / 'Contents/Resources/dart-sdk/arm64'
        for relative in ['LICENSE', 'lib/core/core.dart',
                         'bin/snapshots/analysis_server.dart.snapshot']:
            (resources / relative).parent.mkdir(parents=True, exist_ok=True)
            (resources / relative).write_text('resource')
        (sdk / 'bin').mkdir(parents=True)
        for relative in ['LICENSE', 'lib', 'bin/snapshots']:
            self.link(resources / relative, sdk / relative)
        return app, sdk

    def link(self, target, link):
        try:
            os.symlink(os.path.relpath(target, link.parent), link, target_is_directory=target.is_dir())
        except OSError as error:
            self.skipTest(f'Symbolic links are unavailable: {error}')

    def test_accepts_sdk_links_inside_the_application(self):
        with tempfile.TemporaryDirectory() as directory:
            app, _ = self.make_macos_app(directory)
            self.assertEqual(package_installer.check_macos_sdk_links(app, 'arm64'), 3)

    def test_rejects_an_sdk_link_that_leaves_the_application(self):
        with tempfile.TemporaryDirectory() as directory:
            app, sdk = self.make_macos_app(directory)
            outside = Path(directory) / 'outside.txt'
            outside.write_text('outside')
            self.link(outside, sdk / 'escape')
            with self.assertRaises(SystemExit):
                package_installer.check_macos_sdk_links(app, 'arm64')

    def test_rejects_an_sdk_without_resource_links(self):
        with tempfile.TemporaryDirectory() as directory:
            app = Path(directory) / 'QFLIDartWing.app'
            (app / 'Contents/Helpers/dart-sdk/arm64').mkdir(parents=True)
            (app / 'Contents/Resources/dart-sdk/arm64').mkdir(parents=True)
            with self.assertRaises(SystemExit):
                package_installer.check_macos_sdk_links(app, 'arm64')


if __name__ == '__main__':
    unittest.main()
