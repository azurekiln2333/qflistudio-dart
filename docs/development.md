# 开发文档

用户说明：[English](../README.md) | [简体中文](README.zh-CN.md) | [繁體中文](README.zh-TW.md)

## 当前开发与签名规则

构建、测试、分析、中文检查和依赖安装只在 GitHub 托管运行器执行。
本机只读写源码和 Git 元数据。
正式签名由私有仓 `qflistudio-release` 统一完成。
本仓库不保存签名密钥。
本仓库的云端工作流只输出未签名或 debug 签名的包。

下文保留原 README 的开发事实和历史验收记录。
原文基线是 `314ed6b29b34dc4c78e3aa4b859d76dd2775fa40`。
历史本机签名步骤不再是执行流程。
当前规则覆盖文末保留的旧签名说明。

## 同级仓库与依赖

本仓库依赖同级仓库 `qflistudio-core`。
Dart 包名仍为 `qfli_studio_core`。

```text
checkout-parent/
  qflistudio-core/
  qflistudio-dart/
```

编辑器补丁来自 `../qflistudio-core/vendor/re_editor`。
`pubspec.yaml` 用路径覆盖指向它。
GitHub Actions 在临时目录解析依赖。

## 实现契约与云端检查

下表链接完整契约，避免在本页重复接口和校验步骤。
契约中的旧本机命令受本页云端规则约束。

| 范围 | 文档 |
| --- | --- |
| 工具页、格式化、语法诊断、源码结构 | [Dart 工具契约](../.trellis/spec/frontend/dart-tools.md) |
| 两类终端、命令路由、运行与编译参数 | [Dart 终端契约](../.trellis/spec/frontend/dart-terminal.md) |
| 课程、示例、资产生成与全量验证 | [课程契约](../.trellis/spec/frontend/dart-curriculum.md) |
| 课程代码导入、文件保存与编辑器导航 | [代码导入契约](../.trellis/spec/frontend/content-code-import.md) |
| 原生 SDK、Android ABI、桌面和 Apple 打包 | [原生运行时契约](../.trellis/spec/backend/dart-native-runtime.md) |
| 便携解释器、语言能力和运行监督 | [便携运行时契约](../.trellis/spec/backend/dart-portable-runtime.md) |
| 文件读写范围与离线能力 | [离线主机契约](../.trellis/spec/backend/dart-offline-host.md) |
| OHOS 包结构和签名检查 | [HAP 检查契约](../.trellis/spec/backend/dart-hap-inspection.md) |
| 中文文案 | [受控中文规则](../.trellis/spec/guides/controlled-chinese.md) |

云端工作流、产物和下载记录见 [GitHub 构建说明](../GITHUB_BUILD.zh-CN.md)。
旧 README 记录的命令如下。
所有构建、测试、分析和中文检查只在 GitHub 托管运行器执行。

```powershell
python scripts/ste-lint-zh.py docs/README.zh-CN.md docs/README.zh-TW.md
```

生成课程资产。

```powershell
dart run tool/build_dart_content.dart
```

用官方 SDK 验证全部课程。

```powershell
dart run tool/verify_dart_content.dart
```

检查引擎兼容说明。

```powershell
dart run tool/audit_compat.dart
```

用便携解释器验证全部课程。

```powershell
dart run tool/verify_portable_content.dart --report portable-report.json
```

运行静态分析和测试。

```powershell
flutter analyze --no-pub
flutter test --no-pub
```

运行原生离线通道测试。
测试覆盖离线拒绝和本地能力。

```powershell
node --max-old-space-size=128 --test test/native_entry_ability_test.cjs
```

Android 构建前先铺设原生 SDK。

```powershell
./native/dart-sdk/android/stage.ps1 -Abi arm64-v8a -Sdk '<SDK_ARM64_DIR>'
./native/dart-sdk/android/stage.ps1 -Abi x86_64 -Sdk '<SDK_X64_DIR>'
```

构建 ARM64 APK。

```powershell
flutter build apk --release --target-platform android-arm64 --no-pub
```

## 运行后端与权限

Android 和桌面用官方 Dart SDK。
Android 打包 arm64-v8a 与 x86_64 两种 SDK。
OHOS 的 HAP 不带官方 SDK，使用内置便携解释器。
该解释器位于 `vendor/tom_d4rt`。
原 README 记录的版本为 `1.229.0+qfli.1`。
它保留上游 MIT 许可证。
`dart_eval` 0.8.5 只保留给旧的 EVC 编译动作。

便携解释器只支持部分 Dart 语言和库。
它拒绝联网、原生进程、标准输入和符号链接遍历。
它只读预加载的项目源码。
文件读写限于项目目录和临时目录。

应用不打开外部网页。
Android 主清单不申请联网权限。
调试清单和性能清单申请联网权限。
OHOS 清单只申请读取剪贴板权限。
编辑器、终端和文件树来自共享核心。

## 课程发布与草稿记录

已发布资产含 120 课和 120 个配对示例。
课程分 14 章，编号 001 到 120。
每课有讲解、目标、代码、输出和练习。
另有 180 组草稿，编号 121 到 300。
草稿放在 16 个章节文件里。
草稿未进入发布资产，发布聚合保持 120/120。

草稿提升要求通过原有 OHOS 验收。
原 README 记录的草稿验证只覆盖主机。
主机验证含官方 SDK 运行和便携运行。
编号 181 到 238 的 58 项练习已在主机复跑。
官方 SDK 和便携运行均通过。
原 README 未记录草稿的 OHOS 设备证据。

## 历史设备与打包记录

主机 SDK、主机便携、OHOS 打包、设备运行分开验收。
Windows AOT 结果属于主机记录。
原 README 未记录 Dart 的 OHOS 设备验收。
共享 x64 模拟器已存在。
Dart 未获得 OHOS 设备时段。
Dart 未在 OHOS 设备上安装、启动或停止应用。

Android 原生 SDK 通过九项模拟器验证。
该模拟器为 API 37 x86_64，使用 16 KiB 页。
ARM64 应用运行仍需真机记录。
发布 HAP 和 APP 时指定 arm64-v8a。
另有 x86_64 审计 HAP，由下列脚本生成。

```powershell
tool/ohos/build_dart_audit.ps1
```

该审计包用于主机打包检查，不作为发布包。
原生离线守卫的验证记录来自主机通道测试。
当时的审计包早于原生离线守卫。
没有 HDC 目标的运行记录不含设备证据。

## 功能范围补充

工具页和终端的 `dart analyze` 只报告扫描与解析结果。
它们不做类型、lint 或依赖分析。
缺少输入时返回不可用原因。
语法结果为空不能作为类型正确的结论。

Android 和桌面编译生成 Kernel `.dill`。
OHOS 的 `dart compile kernel` 返回不可用原因。
旧 EVC 动作生成 `dart_eval` 字节码。
终端支持运行、格式化、语法诊断和 Kernel 编译。
终端拒绝 `pub get` 和全局安装。

应用不支持断点调试、单步和变量查看 API。
日志输出不作为断点调试能力。
应用不支持联网和端口功能。
不支持的能力返回明确错误。

## 历史构建与签名说明

以下内容保留旧 README 的路径和参数。
正式签名现在由 `qflistudio-release` 处理。
以下 OHOS 构建命令只允许在 GitHub 托管运行器执行。

```powershell
flutter build hap --release --target-platform ohos-arm64 --no-pub
flutter build app --release --target-platform ohos-arm64 --no-pub
```

原文记录 Android release 使用调试密钥。
原文要求发布前配置商店签名密钥。
当前正式签名规则取代这项本仓库配置要求。

历史签名 HAP 路径为：

```text
build/ohos/hap/entry-default-signed.hap
```

历史签名 APP 路径为：

```text
build/ohos/app/ohos-default-signed.app
```

旧构建在没有签名材料时使用 `--no-codesign`。
原文要求私钥、证书和口令只留在本机。
原文要求在本机配置 OHOS 发布签名。
原文把该配置命名为 `releaseKey`。
这些本机步骤现作历史记录保存。

签名配置授权的 bundle 名来自 `ohos/AppScope/app.json5`。
证书必须与签名者一致。
打包、签名和设备运行分别验收。
文件名带 `signed` 不能作为商店签名结论。
旧验证入口调用 `hap-sign-tool` 检查签名和 profile。

```powershell
tool/ohos/verify_dart_hap.ps1 -HapPath <hap>
```

## 原 README 的待办记录

GitHub 已生成未签名 OHOS HAP 和 APP。
这两类产物通过包结构检查。
以下事项在原文基线中仍开放。

- OHOS 发布签名与真机验收。
- 180 组草稿提升。
- 全量 300 组内容验证。
- 共享核心最终修订评审。

## 许可证

本仓库代码采用 [GNU GPL v3.0](../LICENSE)。
单独声明许可证的内容沿用原许可证。
内置 `tom_d4rt` 采用 [MIT 许可证](../vendor/tom_d4rt/LICENSE)。

英文旧 README 保存在 [development.en.md](development.en.md)。
