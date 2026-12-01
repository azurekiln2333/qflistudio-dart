# QFLIDartWing
[English](../README.md) | [简体中文](README.zh-CN.md) | 繁體中文

QFLIDartWing 是離線 Dart 編輯器與課程應用程式，適合 Dart 初學者。

## 功能

- 學習 14 章共 120 課，搭配 120 個範例與練習。
- 建立本機 Dart 專案，在檔案樹中編輯檔案。
- 將課程或範例程式碼匯入編輯器，嘗試修改程式碼。
- 在應用程式中執行 Dart 程式，查看輸出。
- 格式化 Dart 程式碼，找出語法錯誤。
- 在原始碼結構中查看匯入項目、類別與函式。
- 使用內建終端機完成本機 Dart 操作。
- 在 Android 和桌面平台編譯 Dart 程式，供之後執行。

## 支援平台

- Android：ARM64 和 x86_64。
- HarmonyOS（OHOS）：ARM64。
- Windows 和 Linux：x64。
- macOS：Apple 晶片和 Intel 晶片。

[GitHub 發布頁](https://github.com/azurekiln2333/qflistudio-dart/releases)

## 快速開始

1. 開啟應用程式中的課程或範例頁面。
2. 選擇一課或一個 Dart 範例。
3. 將程式碼匯入編輯器。
4. 修改程式。
5. 點選執行，在終端機查看輸出。

## 隱私與權限

應用程式離線運作，專案儲存在裝置上。
Android 不要求網路權限，HarmonyOS 要求剪貼簿讀取權限。

## 不支援

- 不支援中斷點除錯、逐步執行與變數檢視。
- 語法檢查不含型別、lint 與相依性分析。
- 不支援透過網路安裝套件或全域安裝套件。
- 不支援網路連線與連接埠服務。
- HarmonyOS 不支援完整的 Dart 語法與函式庫。

## 相關專案

- [QFLIStudio](https://github.com/azurekiln2333/qflistudio-next)：QFLIStudio 主應用程式。
- [QFLIStudio Core](https://github.com/azurekiln2333/qflistudio-core)：共用編輯器、終端機與檔案瀏覽器。

## 授權條款

本專案採用 [GNU GPL v3.0 授權條款](../LICENSE)。
另有授權的元件沿用各自條款。
內建直譯器採用 [MIT 授權條款](../vendor/tom_d4rt/LICENSE)。

開發者文件：[docs/development.md](development.md)
