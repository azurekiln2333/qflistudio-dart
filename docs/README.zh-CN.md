# QFLIDartWing
[English](../README.md) | 简体中文 | [繁體中文](README.zh-TW.md)

QFLIDartWing 是离线 Dart 编辑器和课程应用，面向 Dart 初学者。

## 功能

- 学习 14 章共 120 课，配有 120 个示例和练习。
- 创建本地 Dart 项目，在文件树中编辑文件。
- 将课程或示例代码导入编辑器，尝试修改代码。
- 在应用中运行 Dart 程序，查看输出。
- 格式化 Dart 代码，定位语法错误。
- 在源码结构中查看导入、类和函数。
- 使用内置终端完成本地 Dart 操作。
- 在 Android 和桌面平台编译 Dart 程序，供以后运行。

## 支持平台

- Android：ARM64 和 x86_64。
- HarmonyOS（OHOS）：ARM64。
- Windows 和 Linux：x64。
- macOS：Apple 芯片和 Intel 芯片。

[GitHub 发布页](https://github.com/azurekiln2333/qflistudio-dart/releases)

## 快速上手

1. 打开应用中的课程或示例页。
2. 选择一课或一个 Dart 示例。
3. 将代码导入编辑器。
4. 修改程序。
5. 点击运行，在终端查看输出。

## 隐私与权限

应用离线运行，项目保存在设备上。
Android 不申请联网权限，HarmonyOS 申请剪贴板读取权限。

## 不支持

- 不支持断点调试、单步运行和变量查看。
- 语法检查不含类型、lint 和依赖分析。
- 不支持联网安装依赖包或全局安装依赖包。
- 不支持联网和端口服务。
- HarmonyOS 不支持完整的 Dart 语法和库。

## 相关项目

- [QFLIStudio](https://github.com/azurekiln2333/qflistudio-next)：QFLIStudio 主应用。
- [QFLIStudio Core](https://github.com/azurekiln2333/qflistudio-core)：共享编辑器、终端和文件浏览器。

## 许可证

本项目采用 [GNU GPL v3.0 许可证](../LICENSE)。
独立许可的组件沿用各自条款。
内置解释器采用 [MIT 许可证](../vendor/tom_d4rt/LICENSE)。

开发者文档：[docs/development.md](development.md)
