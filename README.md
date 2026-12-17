# OrangeFox bring-up — ADVAN Sketsa 3

**Status: stock-image analysis complete; vendor_boot target selected for investigation; recovery build not yet started.**
This branch is preparation only. It does not contain a flashable image and must not be treated as a build-ready device tree.

## Target identity verified from the supplied stock images

- Product: `ADVAN_SKETSA3`
- Model code: `1013`
- Build display ID: `ADVAN_1013_T1029P_V1.0_20251230`
- Android: 13 / API 33
- Board: `ums9230_1h10` (build flavor `ums9230_1h10_Natv-user`)
- Kernel: Linux `5.4.210`, ARM64
- Screen data in matching DTBO overlay: `800 x 1280`; stock density: `210`
- Touch controller: ELAN, Device Tree compatible `elan,ektf`; kernel module `elan_ekth5512c.ko`

## Verified stock image layout

- `boot_a/b`: Android boot header v4, 64 MiB partitions, kernel plus ramdisk.
- `vendor_boot_a/b`: vendor boot header v4, 100 MiB partitions, vendor ramdisk plus a DT table. Direct parsing of the uploaded images confirms exactly one table entry in each slot: type `1` (`PLATFORM`), offset `0`, empty name, zeroed board ID; neither image has a type `2` (`RECOVERY`) entry.
- `dtbo_a/b`: 8 MiB partitions; each contains six DTBO entries. Entry 1 identifies the UMS9230 1H10 board.
- `init_boot_a/b` and `dtb_a`: zero-filled in the supplied dump.
- The base DTB is embedded in `vendor_boot`; the board-specific overlay is in `dtbo`.

## Important constraints

1. The supplied stock kernel enforces module signatures (`CONFIG_MODULE_SIG_FORCE=y`). Preserve the stock kernel and its matching signed vendor modules for the first recovery bring-up; do not substitute a separately compiled kernel yet.
2. The stock vendor ramdisk contains the ELAN driver and a recovery module load list. The module has `vermagic=5.4.210 ... aarch64`.
3. The OEM `recovery.fstab` has generic eMMC boot0/boot1 references. The tablet dump was identified as UFS, so that fstab must not be copied blindly.
4. Live checks confirm slot `_a`, UFS storage, and the current `/dev/block/by-name` map. These are not enough to finalize the recovery fstab or prove vendor_boot-as-recovery compatibility. The stock vendor_boot table has no RECOVERY fragment, so the stock recovery boot path still needs to be identified.
5. The stock images are not copied into this public repository. They contain vendor binaries; supply them to the build runner privately or use a local extraction step.

See [docs/stock-image-analysis.md](docs/stock-image-analysis.md) for stock evidence and [docs/bringup-plan.md](docs/bringup-plan.md) for OrangeFox target constraints, upstream guidance, and the remaining engineering gates. The requested target direction is `vendor_boot` (OrangeFox vendor_boot-as-recovery), not the logical `vendor` partition. This direction is recorded, but compatibility is not yet proven. See [docs/vendor-boot-target-assessment.md](docs/vendor-boot-target-assessment.md) for the remaining validation gates and upstream warnings.

**No OrangeFox build has been run. No recovery image exists. No partition has been modified.**
