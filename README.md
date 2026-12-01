# QFLIDartWing
English | [简体中文](docs/README.zh-CN.md) | [繁體中文](docs/README.zh-TW.md)

QFLIDartWing is an offline Dart editor and course app for people learning to write small Dart programs.

## Features

- Study 120 lessons across 14 chapters, with 120 paired examples and exercises.
- Create local Dart projects and edit their files in the project tree.
- Open lesson or example code in the editor for your own experiments.
- Run Dart programs locally and read their output in the app.
- Format Dart code and locate syntax errors.
- Explore imports, classes, and functions in the source overview.
- Use the built-in terminal for local Dart tasks.
- Compile Dart programs for reuse on Android and desktop.

## Platforms

- Android: ARM64 and x86_64.
- HarmonyOS (OHOS): ARM64.
- Windows and Linux: x64.
- macOS: Apple silicon and Intel.

[GitHub Releases](https://github.com/azurekiln2333/qflistudio-dart/releases)

## Getting started

1. Open the app's lessons or examples.
2. Choose a Dart lesson or example.
3. Open its code in the editor.
4. Edit the program.
5. Select Run to see its output in the terminal.

## Privacy

The app works offline and keeps projects on your device.
Android requests no network permission, and HarmonyOS requests clipboard access for pasting.

## Not supported

- No breakpoint debugging, stepping, or variable inspection.
- Syntax checks exclude type, lint, and dependency analysis.
- No online package installation or global package installation.
- No networking or port services.
- HarmonyOS does not support the full Dart language and library set.

## Related projects

- [QFLIStudio](https://github.com/azurekiln2333/qflistudio-next): the QFLIStudio application.
- [QFLIStudio Core](https://github.com/azurekiln2333/qflistudio-core): shared editor, terminal, and file browser.

## License

This project uses the [GNU General Public License v3.0](LICENSE).
Components with separate licenses retain their own terms, including the bundled interpreter's [MIT license](vendor/tom_d4rt/LICENSE).

Developer documentation: [docs/development.md](docs/development.md)
