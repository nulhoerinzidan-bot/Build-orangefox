# ADVAN Sketsa 3 — latest runtime diagnostic capture

**Source:** user-provided `OrangeFox-data.zip`, captured 2026-12-31.  
**Purpose:** supplement static stock-image analysis with read-only live Android runtime evidence.  
**Scope:** this archive is diagnostic data; it does not contain `boot.img` or `vendor_boot.img`.

## 1. Partition-name map

The capture contains 74 symlinks in `/dev/block/by-name`: 71 partition-name links plus the three disk aliases `sda`, `sdb`, and `sdc`. The 71 partition-name links include:
- All 69 IDs in `device-data/partition-map.xml`.
- Two additional runtime aliases: `spl_a -> /dev/block/sdb` and `spl_b -> /dev/block/sdc`. These are not IDs in the supplied partition XML.

The complete read-only mapping is stored in `device-data/runtime-by-name-map.txt`. Most named partitions map to `/dev/block/sdaN`; SPL uses separate `sdb` and `sdc` nodes. This strengthens the UFS physical-name inventory, but does not prove that a recovery ramdisk will create the same symlinks or that a static `/dev/block/sdaN` path is stable across boot environments.

The capture reports that `/dev/block/bootdevice/by-name` does not exist. Do not substitute that path into recovery fstab.

## 2. First-stage filesystem layout

The captured `etc/fstab.ums9230_1h10` corroborates the existing Android 13 dynamic-partition model:
- `system`, `system_ext`, `vendor`, `odm`, `product`, and `vendor_dlkm` are logical partitions backed by `super`.
- `metadata` is mounted separately.
- `userdata` is mounted at `/data` using F2FS with file-based encryption options.
- `cache` has F2FS and ext4 alternatives.
- `prodnv` is mounted at `/mnt/vendor`.
- `/dev/block/mmcblk1` is the removable-storage path in the stock fstab; its exact recovery-side node remains unverified.

The captured runtime map lets the audit associate the 69 XML IDs with exact Android-side block nodes. It does **not** resolve the remaining OEM recovery-fstab review entries: `l_cdsp`, `wcnmodem`, and `gnssmodem` are absent from the 69-ID XML; `l_fixnv1` and `l_fixnv2` have both A/B IDs but the inherited recovery fstab lacks `slotselect`; removable storage still needs recovery-side validation. These entries remain review items and have not been silently rewritten.

## 3. Kernel and module evidence

The decompressed `/proc/config.gz` confirms:
- `CONFIG_MODULE_SIG_FORCE=y`, with SHA-512 module signatures configured.
- `CONFIG_DM_VERITY=y`, `CONFIG_DM_CRYPT=y`.
- EXT4, F2FS, and EROFS filesystem support.
- UFS host support, including the Unisoc QOGIRL6 driver as a module.
- USB configfs support and initramfs support.

The archive contains 173 entries in `/proc/modules`. The captured `modules.load` files each contain 116 entries in the vendor and vendor_dlkm locations, and those two lists are identical in this capture. Separately, GitHub Actions stock vendor_boot extraction found 146 kernel modules and 146 `modules.load.recovery` entries, all with kernel 5.4.210 vermagic and signature trailers. These counts refer to different sources/stages and must not be collapsed into one count.

Because `CONFIG_MODULE_SIG_FORCE=y`, a signature trailer and matching vermagic do not by themselves prove that the running kernel accepts a module; signer/key trust still needs verification. The selected config summary is stored in `device-data/kernel-config-recovery-summary.txt`.

## 4. Device identity and vendor configuration

The captured ODM build properties identify:
- Brand/manufacturer: ADVAN
- Model: 1013
- Device: ADVAN_SKETSA3
- Board: `ums9230_1h10`
- Android release/API: 13 / 33
- Display density: 210

The captured vendor init tree includes the `ums9230_1h10` init files and related Unisoc service configuration. The log contains ELAN touchscreen and Unisoc WCN/GPU runtime messages, but this is not a recovery boot log and does not prove recovery touchscreen, Wi-Fi, or display operation.

## 5. What this changes for the OrangeFox work

1. The UFS partition-name inventory is now mapped against all 69 stock XML IDs, with the two SPL runtime aliases recorded separately.
2. A recovery fstab should prefer verified partition-name links if the recovery environment recreates them; it must not hard-code Android's transient `/dev/block/sdaN` enumeration without a recovery-side check.
3. Preserve the stock PLATFORM vendor ramdisk and the matched kernel/module set while the recovery boot path is being researched.
4. Keep the existing fstab review items visible. The new runtime map does not resolve absent OEM names, slot-selection semantics, or removable-storage availability.
5. Keep module loading conservative until the forced-signature trust chain is understood.

## 6. Still missing / unproven

- This ZIP does not include stock `boot.img` or `vendor_boot.img`; those remain the firmware assets consumed by the existing Actions analysis workflow.
- No pstore dump is present in the archive.
- Recovery-side `/dev/block/by-name` creation and exact aliases are not captured.
- The stock vendor_boot image has one PLATFORM ramdisk fragment and no RECOVERY fragment.
- Bootloader selection behavior for a newly built recovery ramdisk is unproven.
- OrangeFox-specific adaptation and a full OrangeFox compile have not been completed.
- No recovery image has been boot-tested.

## 7. Related Actions evidence

The latest successful stock-analysis workflow run before this capture was run **#24** (run ID `52919762714`). Its artifact contains the 217-file preliminary TWRP-compatible generated tree, 146 extracted modules, DTB/DTS, and static audit reports. It is not an OrangeFox image.

**Bottom line:** the ZIP materially improves the physical UFS map and kernel configuration record. It does not remove the central build gate: the actual recovery boot target and OrangeFox packaging still need proof before we should publish an image as usable.
