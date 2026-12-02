# Product rollout for qflistudio-dart

## Authorization and source

The user approved execution on 2026-12-02. Implement sections 0, 1 and 2
of the sibling qflistudio-next task `12-02-product-rollout/prd.md`, including
the PR gate and recycler amendments through plan revision `b0cd70c`.
This authorization includes task creation, implementation, commits, pushes,
PR creation and merge after successful CI, and retirement of non-main branches.

## Requirements

- Append the exact approved collaboration section to AGENTS.md, including
  Git Bash slash-command protection, PR CI gating and recycler rules.
- Verify and publish the existing Trellis 0.6.17 Codex/shared-skill integration.
  Keep runtime state, credentials, logs and caches ignored.
- Review product UI and localization copy. State actual coverage and status
  directly while retaining technical facts and uncertainty in tutorial content.
- Publish unsigned OHOS HAP and APP packages and release Android APK artifacts.
  Preserve `com.azurekiln.qfli.dart` and keep OHOS signingConfigs empty.
- Add `.github/release-artifacts.json` using the centrally approved schema.
- Enable pull_request on build/test workflows and merge code/workflow changes
  only after all PR jobs succeed. Track the latest main SHA to successful CI.
- Inventory every local/remote branch, worktree and open PR. Preserve obsolete
  unmerged tips under pushed archive tags, then retire non-main branches.
  Move temporary worktrees under Temp to ARecyclerBin after detaching them.
- Leave user-owned `assets/app_icon.png` and `icon/` untouched and uncommitted.
- Preserve the old source checkout, private backup, WSL and existing ACLs.
  The cleanup authorization concerns this checkout's branches and temporary
  worktrees, not unrelated preserved migration directories.
- Rewrite README.md in English, docs/README.zh-CN.md in Simplified Chinese,
  and docs/README.zh-TW.md in Taiwan Traditional Chinese under approved
  section 5. Keep the same product facts and structure, 40-100 lines each.
  Move developer material into docs/development.md without losing information.
  Commit each document separately, update old links and hosted lint paths.

## Acceptance

- The main agent is gpt-6-astra ultra/xhigh and all four workspace Pi agents
  use newapi/gpt-6.1-sol with thinking max, verified from pane footers.
- Each coherent change has a Conventional Commit without AI attribution.
- PR CI succeeds before integration; latest main workflows succeed on GitHub.
- Release manifest selectors match real uploaded APK/HAP/APP artifact paths.
- Only main and origin/main remain, with no open PRs.
- Trellis records exact commit SHAs, run IDs, results and signing/device limits.
- All builds, tests, analyzers, format checks and installs run on hosted Actions.
- All three user READMEs follow the actual app title and the approved writing
  skill; the Chinese documents use the natural Chinese mode.
