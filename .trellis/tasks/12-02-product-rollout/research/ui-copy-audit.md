# Product UI copy review

Pi reviewer w6M:p3 reviewed 114 tracked Dart-owned text/UI/resource files
across lib, curriculum, assets and platform directories. No actionable
defensive coverage-copy issue was found, so no product-source change is needed.

- `lib/dart_tools_page.dart:434` states scanner/parser coverage directly.
- `lib/dart_runner.dart:98` describes syntax-only scope.
- `lib/dart_runner.dart:172` retains the actual Kernel capability limit.
- `curriculum/chapters/dart3.dart:240` and `:245` are map-pattern demo output.
- `curriculum/chapters/generics.dart:57` describes a real inference limitation.
- OHOS en_US and zh_CN string resources use direct product text.

A read-only shared-Core review found Chinese wording in
`studio_localizations.dart` keys `savedExamplesUnavailable` and
`refreshProjectsFailed`. The main agent sent the findings to Core coordinator
`w6A:p1` via Herdr. Dart does not own those files. No shared-Core edit was made.

This is source review, not a local analyzer or test run.
