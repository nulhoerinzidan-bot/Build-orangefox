# OrangeFox bring-up plan — ADVAN Sketsa 3

This document separates confirmed device facts from build decisions that still require proof. It is intentionally a preparation plan, not a flash guide.

## 1. Confirmed target

| Item | Current evidence |
|---|---|
| Product / model | ADVAN_SKETSA3 / 1013 |
| Board | `ums9230_1h10` |
| SoC / ABI | Unisoc UMS9230 / ARM64 |
| Android | 13 (API 33) |
| Active slot at last read-only check | `_a` |
| Storage | UFS |
| Kernel | Linux 5.4.210 |
| Boot image format | Android boot header v4 |
| Vendor boot format | Vendor boot header v4 |
| Dynamic partitions | `super` exists; first-stage fstab uses logical partitions |
| Display candidate | 800x1280, density 210 |
| Touch candidate | ELAN `elan,ektf`; stock module `elan_ekth5512c.ko` |

Source evidence is recorded in [stock-image-analysis.md](stock-image-analysis.md). Live properties and by-name links were supplied by the device owner on 2026-12-17.

## 2. Important correction: recovery target is not decided

The absence of a dedicated `recovery` partition is confirmed in the supplied partition map. That fact alone does **not** prove that this device should be built as vendor_boot-as-recovery.

The OrangeFox developer documentation currently describes `FOX_VENDOR_BOOT_RECOVERY` as experimental, warns of bootloop/brick risk, and says vendor_boot-as-recovery should not be selected casually. It also describes ordinary A/B devices without a separate recovery partition as a boot-image build path, while vendor_boot-as-recovery uses a distinct experimental path.

References:
- OrangeFox build guide: https://wiki.orangefox.tech/dev/building
- OrangeFox build variables: https://wiki.orangefox.tech/dev/build_vars

The stock target has no dedicated recovery partition, uses a v4 vendor_boot, and exposes only a PLATFORM vendor ramdisk fragment. The generated template sets `TARGET_NO_RECOVERY := true`, both vendor_boot recovery flags, and also a `BOARD_RECOVERYIMAGE_PARTITION_SIZE` value; the new static audit now marks that size as REVIEW because it is not evidence of a physical recovery partition. The final target must remain **UNDECIDED** until the stock boot flow and bootloader selection behavior are positively identified. Do not set `FOX_VENDOR_BOOT_RECOVERY=1` merely because vendor_boot exists or has header v4.

## 3. OrangeFox branch choice

Initial investigation should use the OrangeFox `fox_12.1` manifest family as the conservative starting point for this Android 13-era device. The current official guide says Android 12+ ROMs use `fox_12.1` and calls for at least 45 GB of disk space. It reserves `fox_14.1` mainly for devices launched with Android 14+ and says it needs at least 85 GB. This remains a planning choice, not proof of compatibility.

Official build overview: https://wiki.orangefox.tech/dev/building

Do not create a CI job that silently picks a moving branch. Pin the manifest branch and record the sync revision when the build configuration is eventually approved.

## 4. Stock kernel and module constraints

- The stock kernel reports Linux 5.4.210 ARM64.
- Embedded kernel config includes `CONFIG_MODULE_SIG_FORCE=y`.
- Slot A and slot B kernel images differ.
- The vendor modules differ between slots, including the ELAN touchscreen module.
- Therefore, never mix a kernel from one slot with vendor modules from the other.
- For an initial recovery bring-up, the kernel/module pairing and signature behavior must be understood before deciding what is bundled or loaded.
- A module's matching `vermagic` alone does not prove that the running kernel will accept it when forced signature verification is enabled.

## 5. DTB discovery versus Android device-tree source work

The stock base DTB is embedded in vendor_boot, so a separate DTB partition image is not mandatory for hardware-tree inspection. The builder extracts the vendor_boot DTB and can decompile it to DTS. A standalone DTB partition dump is an optional additional input, not a required upload.

A DTB/DTS describes hardware nodes and properties; it does not contain the complete Android build integration. A build-ready Android device tree source still needs the makefiles, BoardConfig, fstab, recovery configuration, and other device-specific files below.

## 5. Device-tree work still required

A build-ready device tree needs, at minimum:

1. A correct product makefile and `AndroidProducts.mk`.
2. `BoardConfig.mk` with the verified architecture, boot header details, image layout, and correct recovery target.
3. Recovery fstab based on the actual UFS by-name paths and logical-partition layout—not the OEM eMMC boot0/boot1 entries.
4. Verified display, input, USB/ADB, storage, crypto/decryption, and reboot behavior.
5. A plan for the stock kernel and signed vendor modules that matches the chosen recovery packaging model.
6. A pinned OrangeFox manifest and a reproducible build environment.
7. Build logs and static checks before any device-side test.

None of these should be filled with guessed values. In particular, the exact DTBO overlay selection is unresolved: live `ro.boot.dtbo_idx=1`, while the earlier table interpretation associated the matching board entry with an embedded `androidboot.dtbo_idx=0`. Recheck the raw DTBO headers and bootloader index convention before finalizing display or touchscreen claims.

## 6. Slot policy

The last live read-only result reported `ro.boot.slot_suffix=_a`. The supplied stock analysis found substantial binary differences between slots. Treat the slot-A stock images as one matched set and slot-B images as a separate matched set. Recheck the active slot before any future image extraction or debugging.

## 7. Build pipeline acceptance criteria

A build pipeline should not publish an image just because compilation exits with status zero. Before calling a build successful, verify:

- The expected product/device target was selected.
- The output image format and header are the expected format.
- The output fits the documented target partition/ramdisk constraints.
- Required ramdisk files, fstab, init scripts, and module metadata are present.
- The build log has no unresolved missing dependencies or silently skipped device-specific components.
- The output is clearly marked experimental until boot and recovery functions have been validated on the actual hardware.

No flash or partition-write workflow is included in this repository at this stage.

## 8. What is deliberately not included

- No stock partition images or proprietary vendor binaries.
- No guessed fstab.
- No speculative BoardConfig.
- No workflow that claims to build a working recovery before the target layout is known.
- No partition flashing instructions.

## 11. User-selected target direction: vendor_boot-as-recovery

The project owner has explicitly selected `vendor_boot` as the intended OrangeFox destination. The intended OrangeFox path is therefore vendor_boot-as-recovery, not writing a recovery image into the logical `vendor` partition. This is a target preference, not proof of bootloader compatibility. See [vendor-boot-target-assessment.md](vendor-boot-target-assessment.md) for Android header-v4 behavior, OrangeFox's experimental warning, and the remaining validation gates.

The device-specific vendor ramdisk table and bootloader recovery selection behavior remain unverified. Do not mark the device tree build-ready or publish an installable image until those checks are complete.

## 11. Latest runtime diagnostic capture (2026-12-31)

The new `OrangeFox-data.zip` capture is documented in [runtime-diagnostic-analysis.md](runtime-diagnostic-analysis.md). It records 71 partition-name symlinks (the 69 stock XML IDs plus `spl_a` and `spl_b` runtime aliases), a selected kernel config, 173 loaded modules, and identical 116-entry `modules.load` lists from the vendor and vendor_dlkm locations. The complete Android-side mapping is in `device-data/runtime-by-name-map.txt`.

This narrows the physical UFS mapping question, but it does not establish that the same `/dev/block/by-name` links exist in recovery. The capture also confirms `CONFIG_MODULE_SIG_FORCE=y`; module signature trailers and vermagic are not enough to prove that the recovery kernel trusts the module signer.

The latest successful stock-analysis run is #24 (`52919762714`), which generated the preliminary 217-file TWRP-compatible tree and audited 146 extracted modules. The latest runtime capture and the generated-tree artifact are distinct evidence sets.

## Current status

**Research and preparation only. No OrangeFox compilation has been run. No recovery image exists. No device partition has been modified.**


## 9. Public reference-tree search

A search for an exact public `ADVAN_SKETSA3` recovery/device tree did not surface a matching tree. This is not proof that none exists; it means no exact source was verified during this pass.

Some public UMS9230 trees surfaced, including devices using a different board variant or different kernel/Android generation. They are **reference material only**. Do not copy their partition maps, fstab, panel, touchscreen, kernel, or BoardConfig values into this device tree.

For example, a public Tecno KG5n tree contains UMS9230-related configuration, but the device is not the Advan Sketsa 3. A public Nubia Z2577 tree also differs in board and kernel generation. Similar SoC names do not make device trees interchangeable.

A public device-information listing independently associates ADVAN_SKETSA3 with model 1013, Android 13, kernel 5.4.210, and UMS9230_1H10. This is corroborative only; stock images and live device properties remain the primary evidence:
- https://www.specdeviceinfo.com/devices/advan/1013-97792/
- https://github.com/RadGoodNow/android_device_tecno_KG5n
- https://github.com/XTENSEI/android_device_nubia_Z2577

## 10. Next engineering gates

The initial generated tree and automated audit now exist. Latest successful stock-analysis run: `52919762714`; see the generated `DEVICE-AUDIT.md` and `DEVICE-TREE-PATCHES.md` in its artifact. The next engineering gates are still unresolved and must be answered from stock artifacts and a compatible build system—not by guessing:

1. Identify the exact boot-time recovery arrangement (boot ramdisk vs vendor_boot recovery ramdisk) from the stock ramdisk layout and device boot flow.
2. Resolve the `ro.boot.dtbo_idx=1` versus DTBO `bootargs_ext` index discrepancy.
3. Determine which stock slot-A kernel/module set is intended for recovery and whether the recovery ramdisk can use the shipped signed modules as-is.
4. Finish recovery fstab review using the newly captured Android-side UFS by-name map, then prove the same aliases and slot behavior inside recovery.
5. Adapt the preliminary TWRP tree to OrangeFox 12.1, including its product makefile and vendor_boot integration, then run a pinned build only after the recovery target is proven.

Until then, a generated `BoardConfig.mk` or workflow would encode unverified assumptions and could misleadingly look build-ready.
