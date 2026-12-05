# Scoped Core capability producer adoption

Accepted Core implementation is `97cad7ed134f6f9f3f1dae00a1a4a51586b4a524`.
Its owner receipt and exact successful merge runs are preserved in
`dependency-readiness-20261205.md`. This unit uses that existing authority.

## Owned implementation

The application workflow adds an independent hosted `toolchain-capabilities`
job. It uses the pinned Flutter checkout, the accepted Core checkout and the
product's resolved package configuration. Core's actual
`tool/interop/canonicalize_capabilities.dart` produces the complete source
document's canonical bytes and digest; a second invocation uses `--check`.
The Core CLI's hosted-runner environment guard remains enabled.

The two outputs are uploaded as
`dart-toolchain-core-capabilities-<runId>-<runAttempt>`. The package job requires
that producer and the existing host-boundary job, then downloads the same
attempt's artifact. `actions/download-artifact` is pinned to
`37930b1c2abaa49bbe596cd826c3c89aef350131`. Root inspected its exact action
descriptor through the GitHub API: without a different token/run/repository,
the named artifact is resolved from the current workflow run.

Recovery must rerun the whole application workflow with `gh run rerun <runId>`.
Do not use `--failed` or a package-only rerun: Actions would retain an already
successful producer from the previous attempt, while the consumer correctly
requires a new attempt-qualified artifact. No old-attempt fallback is allowed.
The full rerun regenerates both Core outputs before consuming them.

The prepare command requires `--canonical-capabilities` and
`--capability-digest`. Python independently checks the source's strict schema
and frozen Dart profiles, exact canonical bytes and SHA-256. Packaged bytes
come from the supplied Core output; missing or changed outputs fail closed.
Existing final APK capability, manifest and byte-inventory checks remain.
No capability/profile, prepared schema or release record field changes.

Checkout pins and existing provenance values change together in application,
Apple and OHOS workflows. The sibling path dependency and unused legacy
`tool/ci/prepare_core.py` remain outside this unit. This commit does not supply
OHOS receiver ports, real Next UID execution or release availability.

## Validation scope

Source review precedes root commit. The new Python boundary tests run in the
existing hosted unittest discovery; the independent producer job executes
the actual Dart codec, and packaging proves the resulting byte wiring. All
product builds and tests run against the exact new Core pin. No local imports,
builds, tests, lint, dependency installation or artifact downloads are used.
New source/run/attempt/job results must be recorded after the commit is pushed.
