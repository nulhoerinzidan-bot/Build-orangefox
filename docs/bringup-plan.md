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

For this device, the final target must remain **UNDECIDED** until the stock boot flow and vendor_boot ramdisk fragment layout are positively identified. Do not set `FOX_VENDOR_BOOT_RECOVERY=1` merely because vendor_boot exists or has header v4.

## 3. OrangeFox branch choice

Initial investigation should use the OrangeFox 12.1 manifest family as the conservative starting point for an Android 13-era device. This is a planning choice, not proof of compatibility. The OrangeFox wiki explicitly cautions against using its 14.x branch unless the device requires it and notes substantial build-space requirements.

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

## Current status

**Research and planning only. No OrangeFox compilation has been run. No recovery image exists. No device partition has been modified.**
