# Design and boundaries

The gap is distribution metadata and collaboration enforcement. Existing
packaging already builds Android release APKs and unsigned OHOS HAP/APP.
Keep the runtime and shared Core pin unchanged unless hosted evidence exposes
a defect required to meet this task.

AGENTS.md receives the exact approved section. Existing migration instructions
remain historical; the newer user authorization governs PR publication,
branch retirement and temporary-worktree recycling for this task.

Publish only reusable generated Trellis files from `.codex` and `.agents`.
Adjust `.gitignore` narrowly and review local template-hash changes against
the existing version marker and generated source. Do not install or update
Trellis locally.

The central signer consumes `.github/release-artifacts.json`. Select the
existing Android per-ABI artifact names and OHOS unsigned application artifact.
Keep signing secrets and production signing in the private release repository.

Build/test workflows must run for PRs using their existing hosted jobs. Keep
manual dispatch for exact-main verification. Convert the old native input
archive publisher to a read-only check of the existing pinned release assets.
Retain the historical publishing implementation in Git history.

Parallel ownership: Pi packaging owns workflow/release files; Pi localization
owns UI copy; Pi integration owns reusable Trellis files; Pi audit reviews
branches and the aggregate diff. The main agent alone commits and pushes each
completed unit, avoiding concurrent Git-index changes in the shared checkout.

README work uses the dedicated `docs/user-readmes` worktree under the approved
Temp directory. Its writer commits one document at a time. The main agent
integrates those commits into the product PR and updates hosted lint paths.
