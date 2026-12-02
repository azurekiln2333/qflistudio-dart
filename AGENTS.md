<!-- TRELLIS:START -->
# Trellis Instructions

These instructions are for AI assistants working in this project.

This project is managed by Trellis. The working knowledge you need lives under `.trellis/`:

- `.trellis/workflow.md` — development phases, when to create tasks, skill routing
- `.trellis/spec/` — package- and layer-scoped coding guidelines (read before writing code in a given layer)
- `.trellis/workspace/` — per-developer journals and session traces
- `.trellis/tasks/` — active and archived tasks (PRDs, research, jsonl context)

If a Trellis command is available on your platform (e.g. `/trellis:finish-work`, `/trellis:continue`), prefer it over manual steps. Not every platform exposes every command.

If you're using Codex or another agent-capable tool, additional project-scoped helpers may live in:
- `.agents/skills/` — reusable Trellis skills
- `.codex/agents/` — optional custom subagents

Managed by Trellis. Edits outside this block are preserved; edits inside may be overwritten by a future `trellis update`.

<!-- TRELLIS:END -->

## Cloud-only development

This policy applies to every agent and every local clone. It overrides older
instructions that request local validation.

- Run builds, tests, analyzers, format checks and dependency installation only
  in GitHub Actions on hosted runners. Do not use local or self-hosted runners.
- Do not run Flutter/Dart bootstrap, pub get, pub upgrade, analyze, test or build
  locally. Do not run Gradle, CMake, Ninja, compiler, CocoaPods, hvigor, npm
  install, pytest or equivalent build/test commands locally.
- Do not start WSL, containers or virtual machines to bypass this restriction.
- Do not download SDKs, Actions artifacts, installers or test fixtures into
  this workspace. Inspect cloud run logs and artifact metadata through gh.
- Local source edits, Git operations, read-only inventory/hash comparison and
  Herdr coordination are allowed. Trellis administrative scripts may run with
  PYTHONDONTWRITEBYTECODE=1. Run the Chinese linter in GitHub Actions.
- Use GitHub as the only remote in a new clone. Keep reviewed work on main.
  Audit branch ancestry before merging or deleting a branch. Never force-push
  or discard another agent's work to obtain a clean status.
- Commit the complete .trellis task/spec/journal/config history. Exclude only
  generated caches and build/test outputs. Keep credentials out of Git.
- The portable sibling checkout is ../qflistudio-core. The Dart package name
  remains qfli_studio_core. CI must use the matching checkout directory.
- Record exact commit SHAs, GitHub run IDs, artifact inventories and unresolved
  signing/device gates in the active Trellis task before a Herdr handoff.
- Retain the old source clone until the new coordinator verifies the handoff.
  Shared WSL images and caches require cross-product cleanup coordination.

改写中文技术文本时套用受控中文规则：一句一动作、主动语态、一词一义（同一概念全篇同一个词）、不用分号连接动作、句长（指令 ≤ 25 字、说明 ≤ 40 字）、去掉虚动词（进行 / 加以 + 名词）、套话（需要注意的是、在一定程度上）、营销形容词（无缝、强大、赋能、闭环）与含糊词（若干、一些、相关）； 不得改动情态（可能 / 也许）：置信度是内容。机械首查用 python <repo>/scripts/ste-lint-zh.py <文件>。

## Versioned parent workspace policy - 2026-11-27

Verbatim source: `E:/MyNewProjects/QFLIProjects/AGENTS.md`.
The repository's stricter cloud-only rules above remain in force.

<!-- QFLI-PARENT-POLICY:2026-11-27:START -->
# QFLI product workspace rules

These rules apply to every agent and every repository under this directory.
The user requires all builds and tests to run on GitHub-hosted runners.

- Do not run local builds, tests, benchmarks, emulators, or native compilation.
- Do not run dependency installation, SDK installation, or dependency restore.
- Do not download build artifacts, installers, SDKs, or build caches to this workspace.
- Do not run Flutter, Dart, Gradle, CMake, Ninja, Xcode, Hvigor, or package-manager commands that generate output.
- Read and edit source locally. Inspect Git metadata and text without creating build or test outputs.
- Run validation through the repository's GitHub Actions workflows. Read results through GitHub API or log output.
- Keep artifacts on GitHub. Record immutable source revisions, run IDs, job conclusions, checksums, and signing limitations in Trellis.
- Keep durable Trellis tasks, specs, research, journals, and project instructions in version control. Keep local runtime/session state and secrets ignored.
- Use GitHub as the sole remote for migrated clones. Check both fetch and push URLs.
- Preserve another agent's work. Coordinate repository ownership and handoff through Herdr.
- Do not delete shared WSL distributions or old source workspaces without the owning coordinators' preservation decision.
- Folder names follow GitHub repository names. Shared core is `qflistudio-core`; its Dart package name remains `qfli_studio_core`.

Each repository must also commit these restrictions in its own AGENTS.md or project policy so fresh clones on another PC retain the rules. This parent file is a convenience copy, not a substitute for versioned repository policy.

Initial coordinated writer: SQL coordinator, Herdr w62:p1, 2026-11-26.
<!-- QFLI-PARENT-POLICY:2026-11-27:END -->

## Migration preservation override - 2026-11-27

The latest migration directive forbids all deletions. This stricter restriction
supersedes any earlier conditional cleanup or deletion permission.

- Do not delete files, directories, branches, worktrees, WSL distributions or VHDX files.
- Do not run `git clean` or unregister WSL distributions.
- Preserve private and generated files by moving them to
  `D:/MyNewProjects/_migration-backup/qflistudio-dart-20261127`.
- Preserve tracked source, nested repositories, migration evidence and existing backups.
  Do not overwrite backup files or follow reparse points while moving files.
- Inventory shared WSL preservation requirements without starting WSL.
  Retain the old source workspace and shared WSL images.
- Use the coordinator's push gate. Do not push directly.
- Do not run output-producing commands in the target workspace.
- Run the Chinese linter only in GitHub Actions. Local readback is not cloud validation.

## 协作规则（用户 2026-12-02 批准）

- 回答先给结论，再给证据（file:line、命令输出、SHA、run ID）。不写防御性、含糊的话。真不知道的事只说一句，并写明用什么检查解决。
- 界面文案直接陈述事实和数据范围，例如"统计从 {date} 开始"。不写"可能未包含……"这类提醒。
- 每完成一处改动就提交。提交信息用 Conventional Commits，英文祈使句。不加 AI 署名。
- 临时 worktree、仓库副本和临时文件只建在 `E:\MyNewProjects\Temp\<仓库>-<用途>-<YYYYMMDD>`。
- 校验通过并合入 main 后，把它们移到 `E:\MyNewProjects\Temp\ARecyclerBin\`。worktree 用 `git worktree move` 移动。不要自行删除任何文件，回收目录由用户清空。
- 不在仓库和工作区目录放临时文件。不提交缓存、日志、下载产物和密钥。
- 本机不跑构建、测试、分析和依赖安装。全部在 GitHub Actions 跑。gh 已登录，直接读 run 状态和日志。
- 每次推送后修到 CI 全绿再汇报。
- 仓库不放签名密钥。正式签名由私有仓 `qflistudio-release` 统一完成。仓库 CI 只产出未签名或 debug 签名的包。
- 改代码或工作流：先推到分支并开 PR。PR 上的 CI 全部 success 后才能合入 main。只改文档和 Trellis 记录可以直接推 main。
- 构建和测试工作流必须有 `pull_request` 触发，保证 PR 上能跑 CI。
- 只保留 `main` 一个分支。分支合入 main 后，删除本地分支和远端分支，把对应的 worktree 移到 `E:\MyNewProjects\Temp\ARecyclerBin\`。
- CI 状态用 gh 读：`gh run list --branch main`。main 最新提交的全部工作流都要是 success。
- 在 Git Bash 里用 herdr 发 `/new`、`/model`、`/thinking` 这类斜杠命令时，先设 `MSYS_NO_PATHCONV=1`，或改用 PowerShell。否则 Git Bash 会把 `/new` 改写成 `D:/ProgramFiles/Git/new`。
- Pi 遇到并发限制时，用 `/new` 重派 3 次。仍失败就切到 `newapi/deepseek-v4.1-flash` 再重派。新任务先切回 `newapi/gpt-6.1-sol`，thinking 设为 `max`。
- README 只写给用户：英文 README.md，简繁中文放 docs/。构建、测试、CI、签名和验收记录写进 docs/development.md。
