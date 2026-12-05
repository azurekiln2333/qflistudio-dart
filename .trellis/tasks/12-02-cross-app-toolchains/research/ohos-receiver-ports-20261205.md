# Research: Dart OHOS receiver platform ports

- Query: Which real OS APIs and fixed routes satisfy accepted Core ReceiverPorts, and which seams require owner adoption?
- Scope: mixed; immutable Core/Next/Java source plus official OpenHarmony declarations. No receiver activation.
- Date: 2026-12-05

## Findings

**Identity lookup, the read flag, owned file I/O and the fixed Studio callback are identified. A complete accepted receiver is not ready: incoming-grant release, native Want metadata projection and Next's Dart/revision-1 adoption remain open.** A flag check, successful file close or legacy Java callback does not close those gates.

### Authority and SDK boundary

- Core authority is `97cad7ed134f6f9f3f1dae00a1a4a51586b4a524` (Core97). Exact files were read through GitHub's contents API rather than attributed from the later sibling checkout.
- Frozen authority is Next `b3c53351fd01cc3dd6996aa910e9bbbaa302098d` (A6), preserved in `research/amendment6/design.md`. Its lines 1292–1324 require OS caller identity. Lines 1487–1505 require actual Want URI/read grant, random owned staging and unchanged decoded-file limits. A6 does not adopt earlier metadata-projection proposals (`:22`).
- Dart `ohos/build-profile.json5:7–9` has compatible API 18 / target API 24. Its **build SDK is 26**: `tool/ci/ohos-command-line-tools.lock.json:2–6` pins `26.0.0.821`, archive SHA-256 `58da7359019e9360a8bb82da0cd1d3b3b26fedc338379f257849f2162e3ac1fc`, `expectedApiVersion=26`. `tool/ci/ohos_build.py:164–165` enforces it.
- Java's hosted SDK receipt used different archive `0cbdf7ac…`, despite the same release label. It cannot establish Dart's packaged declaration bytes. No exact Dart packaged-port receipt was found in the active task, `tool/ci`, or tests.
- Official signatures below use `openharmony/interface_sdk-js@3de42ffeecdcc26d28995e2503bac4b9ef757792` (SDK source S). Dynamic-ArkTS since-9/10/11 annotations place these declarations below target API 24. They do not identify the source of Dart's locked binary SDK or prove device execution.

### Accepted Core signatures

Core97 `interop/ohos/receiver/v1/types.ets`, blob `26ea1c21358381f95eaca82c0369bee5e94b6317`:

| Port | Exact contract / consequence |
| --- | --- |
| Envelope (`:2–10`) | `ReadonlyMap<string, ReceiverParameterValue>` plus optional top-level `uri`, `flags`, `type`. Preserve native scalar types. |
| Self (`:228–230`) | `readOwnIdentity(control?: ReceiverPreparationControl): Promise<ReceiverIdentity>`; installed facts, actual metadata I/O quiescence. |
| Flag (`:232–233`) | `hasInputReadGrant(flags: number): boolean`; selected SDK enum, not guessed constant. |
| Stage (`:234–236`) | `createStage(binding: ReceiverRuntimeBinding, control: ReceiverPreparationControl): Promise<ReceiverProjectStage>`; clean partial allocations before rejection or return their owner. |
| Stage operations (`:148–162`) | `readArchive(uri, flags, control)` returns bounded entry bytes before materialization. `materialize` and `prepareInput` await actual I/O. `release(): Promise<boolean>` includes incoming-grant release, is uncancelled and idempotent. |
| Reply (`:240–241`) | `replyToStudio(reply: ReceiverReply): Promise<void>`; no caller-selected destination argument. |

`index.ets:1–19` exports these and `createInteropReceiverHost`, not an OS adapter or metadata projection. Core97 `receiver_host.ets:82–99` authenticates before state/I/O/reply. `:288–308` retains the slot until runtime stop, runtime resource release and stage release are all confirmed.

### Caller and installed-self identity

**Caller:** read each actual `onCreate`/`onNewWant` argument's `Want.parameters`. Retain the reserved trio `ohos.aafwk.param.callerBundleName`, `ohos.aafwk.param.callerUid`, `ohos.aafwk.param.callerToken`. SDK source S `api/@ohos.app.ability.Want.d.ts:130–182` documents system replacement, string bundle/token, numeric UID and `Record<string, Object>` parameters. A6's pinned runtime `7ac9d0eba2f0ae1b933c7f1b6b1075f2e3373582`, `services/abilitymgr/src/utils/update_caller_info_util.cpp:53–101`, overwrites token/UID/PID and resolves caller bundle. This concerns ordinary local startAbility, not remote/DMS or privileged as-caller launches.

Core97 `identity.ets:3–24` (blob `76127d26760cc5c09ff2d502ab3bf4b1e09471b5`) already normalizes number/unsigned-decimal-string UID/token with signed-int32 bounds, positive token and exact Studio bundle checks. Do not authenticate with lifecycle IPCSkeleton, want.bundleName, callerBundle, cached cold Want or an app-defined token. Preserve the accepted normalization across the documented-string/native-int discrepancy; actual cold/warm overwrite and scalar types remain a device gate.

**Self:** import bundleManager from AbilityKit and call `getBundleInfoForSelf(bundleFlags: int): Promise<BundleInfo>`, using `BundleFlag.GET_BUNDLE_INFO_WITH_APPLICATION` (`0x00000001`). SDK source S `api/@ohos.bundle.bundleManager.d.ts:91–101,1635–1648` marks this dynamic API 9; the sync overload is API 10 (`:1667–1682`). No arbitrary caller-selected bundle name is accepted.

Use installed `BundleInfo.name`, `versionCode`, `appInfo` (`api/bundleManager/BundleInfo.d.ts:39–50,64–74,112–122`) and `ApplicationInfo.accessTokenId`, `uid` (`api/bundleManager/ApplicationInfo.d.ts:216–238`). S spells scalar aliases long/int; Java's different packaged SDK reports number. Map to `{bundle: name, version: canonicalDecimal(versionCode), uid: appInfo.uid, token: appInfo.accessTokenId}`, then satisfy Core97 `identity.ets:36–39`. Validate integer/range first; do not wrap tokens or use versionName/source app.json5. Device evidence must establish the actual self-token/Want-token relationship. With a preparation control, await the metadata call to quiescence before honoring a latched stop.

**Native metadata gap:** Core97 `request_codec.ets:195–198` permits only protocol keys plus the trio. The reviewed runtime also inserts PID/Ability/clone and conditional signature metadata. Blind forwarding therefore conflicts with this decoder. Core's `research/ohos-want-projection-review.md` remains a proposal; Core97 has no adopted helper. Core/Next must approve exact optional metadata predicates and bind them to the selected SDK/local route. Dropping every unknown key or accepting every ohos.* key would change the closed boundary.

### Read grant, bounded owned copy and release

**Flag:** use `wantConstant.Flags.FLAG_AUTH_READ_URI_PERMISSION` from AbilityKit. SDK source S `api/@ohos.app.ability.wantConstant.d.ts:444–453` defines `0x00000001`, dynamic API 9. After Core's numeric validation, test `(flags & enumValue) !== 0`. Core97 `receiver_host.ets:96` invokes this for execute. Preserve actual top-level URI/flags. A payloadUri parameter is not a replacement and is unknown to Core (`request_codec.ets:195–198,240–248`). OS enforcement still occurs at URI open.

**File I/O:** SDK source S `api/@ohos.file.fs.d.ts` provides these public dynamic-API-9 primitives.

| Signature | Lines / concrete role |
| --- | --- |
| `open(path: string, mode?: number): Promise<File>` | `2591`; open actual URI read-only, own returned handle. |
| `read(fd: number, buffer: ArrayBuffer, options?: ReadOptions): Promise<number>` | `2768–2772`; bounded chunks. |
| `close(file: number | File): Promise<void>` | `391`; await every owned close. |
| `mkdtemp(prefix: string): Promise<string>` | `2029`; random cache leaf, not sessionId reuse. |
| `mkdir(path: string): Promise<void>` | `1860`; create admitted owned directories. |
| `unlink(path: string): Promise<void>` / `rmdir(path: string): Promise<void>` | `3610` / `3247`; cleanup after I/O/runtime quiescence. |

Dart `PickerBridge.ets:74–81` already uses URI open/read/close, but allocates unchecked stat.size wholesale. It is not a receiver stage. Create the copy inside a fresh owned leaf; validate ZIP inventory, paths, decoded bytes and hashes before materializing the admitted 64 files / 256 KiB. readArchive must return bounded entries; unchecked zlib extraction is not the contract. Retain ownership/handles and control fences through actual I/O. No complete bounded ZIP/inflate/materialization stage exists in reviewed Dart source.

**Incoming-grant release blocks a complete port.** SDK source S `api/@ohos.application.uriPermissionManager.d.ts:303–333` declares `revokeUriPermission(uri: string, targetBundleName: string): Promise<number>` but marks it systemapi and documents error 202 for non-system callers. Since-10 declaration presence is not an ordinary-app path. `api/@ohos.fileshare.d.ts:391–407,486–502` exposes persistent-policy revoke/deactivate with FILE_ACCESS_PERSIST; it does not establish release of the received temporary Want grant. No public equivalent or automatic-lifecycle receipt satisfying this Core contract was established.

Closing fd and deleting the owned copy prove local cleanup only. Do not convert them to confirmed incoming-grant release. Platform/Core/Next owners must supply a supported API/route plus target receipt, or approve an explicit contract interpretation/amendment. Adding persistent/file-access permissions or calling a system API is outside this unit.

### Fixed routes and remaining Next adoption

| Direction | Existing exact route | Immutable evidence |
| --- | --- | --- |
| Receiver to Studio | bundle `com.azurekiln.qflistudio`; Ability `InteropBridgeAbility`; action `action.system.qfli.interop.event` | Core97 `lib/interop/interop_targets.dart:33–42`, blob `780e8cc120fa485cfd4e1724024d12df99d37ee3`; Next A6 `module.json5:65–81`, blob `d9482711ae76bb68871e947e961cbf8d38a4ad4e`. |
| Studio to existing language receiver | Ability `InteropAbility`; action `action.system.qfli.interop.request`; actual URI/type/read flag | Next A6 `ets/interop/StudioInterop.ets:41–42,329–352`, blob `0a0acc042ec1e030c2ede59a7ed80b65a2185f6e`. Paths in this table are under ohos/entry/src/main. |

replyToStudio transfers Core's reply Map to native parameters without scalar coercion, then awaits `UIAbilityContext.startAbility(want: Want, options?: StartOptions): Promise<void>` with the fixed three destination fields. SDK source S `api/application/UIAbilityContext.d.ts:221–272` marks the public main-thread/UIAbility overload dynamic API 9. Keep actual foreground/lifecycle readiness through the awaited call; no service/background permission is inferred. Core97 `event_writer.ets:35–59` already supplies identity/generation/capability fields. Do not build a second wire serializer.

Java's reviewed green PR head `be84c20750de8a3627725ee374be3c30d9a35dcf`, `ohos/entry/src/main/ets/interop/InteropReceiver.ets:23–37,338–345` (blob `b39b9e6e796e227a5dd1b8f56a629459cc9222dc`) confirms the callback constants and startAbility shape. Its callerBundle-derived destination and claimed-caller parser are legacy code, not trusted auth. Its whole-file copy/decompression (`:235–266`) and swallowed cleanup failure are not S3 stage ports. That reviewed head's interop directory contains no JavaToolchain port sources; newer Java worktree files/designs are not that receipt.

**Next dependency:** frozen A6 StudioInterop `:52–56` allowlists only Java/C++/Pyflow. `InteropBridgeAbility.ets:51–56` (blob `06b86683dc85f2da4967e8a8dcb67e6f08feeec8`) forwards only injected bundle, not completed revision-1 UID/token/session binding. Core97 legacy InteropTargets.all also lists only those three (`interop_targets.dart:71–75`). The eleven-product identity catalog does not adopt Dart discovery, receiver routing or revision-1 negotiation. Those remain Next/Core-owned.

### Concrete future implementation file map

| Dart location | Responsibility / current state |
| --- | --- |
| `ohos/entry/src/main/ets/interop/shared/core/` | Exact Core97 synchronized sources/provenance via hosted tool. Shared auth/codec/state machine remain owner code. |
| New language-owned platform adapter under ets/interop | Native Want conversion, self lookup, flag, bounded stage and fixed reply. Filename is an owner choice. Approved metadata projection and real grant release are prerequisites. |
| New bounded ZIP/stage helper under ets/interop | Random owned cache, bounded inventory/inflate, materialization, finite input, I/O fences, truthful cleanup. No reviewed Dart equivalent exists. |
| Reviewed receiver Ability and module.json5 | Current module has only home EntryAbility (`:14–35`) and pasteboard permission (`:36–44`). Next currently explicitly addresses InteropAbility. A Dart route registration is a reviewed activation change. |
| EntryAbility.ets / internal runtime bridge | Current class supplies window/engine/platform calls only (`:18–84`). Preserve its startup/plugin/picker/share behavior. Signal host.onReady only when the actual runtime bridge is ready; channel schema and synchronous stop handle remain language-owned. |

Related specs read: Dart backend/dart-toolchain-boundary.md, frontend/ohos-startup.md and shared guides/cross-layer-thinking-guide.md / code-reuse-thinking-guide.md; Core backend/toolchain-interop.md. Cloud-only policy overrides their older local-validation examples.

## External references

- Official SDK source S: <https://github.com/openharmony/interface_sdk-js/tree/3de42ffeecdcc26d28995e2503bac4b9ef757792/api>. Exact paths/lines above were read through GitHub contents APIs.
- Frozen local caller provenance: <https://github.com/openharmony/ability_ability_runtime/blob/7ac9d0eba2f0ae1b933c7f1b6b1075f2e3373582/services/abilitymgr/src/utils/update_caller_info_util.cpp#L53-L101>.
- URI manager restriction: <https://github.com/openharmony/interface_sdk-js/blob/3de42ffeecdcc26d28995e2503bac4b9ef757792/api/%40ohos.application.uriPermissionManager.d.ts#L303-L333>.
- Public self lookup: <https://github.com/openharmony/interface_sdk-js/blob/3de42ffeecdcc26d28995e2503bac4b9ef757792/api/%40ohos.bundle.bundleManager.d.ts#L1635-L1682>.

## Caveats / Not Found

- Not found: adopted Core97 native metadata projection; accepted ordinary-app temporary-grant release; reviewed Next Dart/revision-1 adoption; complete reviewed Dart ZIP/stage/platform adapter; exact Dart locked-SDK port declaration inspection. The named owners must close these with hosted selected-SDK inspection and target receipts.
- Only this new research file was written. No SDK/artifact download, local build/test/analyzer/linter/import/dependency command, Git mutation, production/module/permission change or watchdog change ran. A read-only source-matching command failed on regex escaping; literal matching recovered the bounded read. It produced no source write or validation result.
