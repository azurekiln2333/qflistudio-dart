# Execution plan

- [x] Read global AGENTS, repository AGENTS and workflow in order.
- [x] Read spec indexes and verify main/Pi model configuration.
- [ ] Commit and push approved AGENTS rules and task plan.
- [ ] Create a feature branch before code, hook, ignore or workflow edits.
- [ ] Pi: audit reusable Trellis 0.6.17 integration and publish missing files.
- [ ] Pi: review UI copy and make focused corrections if needed.
- [ ] Pi: verify APK/HAP/APP packaging, manifest and PR workflow triggers.
- [ ] Pi: audit branch ancestry, worktrees, PRs and final changes read-only.
- [ ] Main: commit/push each finished unit and create the PR.
- [ ] Read hosted results and failed logs; repair until every PR job succeeds.
- [ ] Merge, synchronize main and retire branches after ancestry checks.
- [ ] Record results and complete the task without changing user icon files.
- [ ] Dispatch required main checks and verify every latest-SHA workflow.

Validation is GitHub-hosted only. Use `gh run list`, `gh run view` and API
artifact metadata. Record checksums/provenance without downloading artifacts.
Preserve branch tips before removal if they are not reachable from main.
No temporary worktree is required for disjoint edits in this checkout.
