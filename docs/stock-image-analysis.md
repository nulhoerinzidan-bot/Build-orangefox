# ADVAN Sketsa 3 — stock image analysis

Source examined: user-supplied `img-advan.zip` (11 partition images, 387,973,120 bytes uncompressed). All observations below are from those images unless identified as a build-time inference.

## Device identity

The extracted vendor ramdisk `prop.default` identifies:

- `ro.product.system.device=ADVAN_SKETSA3`
- `ro.product.system.model=1013`
- `ro.product.system.manufacturer=ADVAN`
- `ro.build.display.id=ADVAN_1013_T1029P_V1.0_20251230`
- `ro.build.flavor=ums9230_1h10_Natv-user`
- Android 13 / SDK 33
- Security patch `2025-05-05`
- `ro.sf.lcd_density=210`

The base DTB reports `model = "Spreadtrum UMS9230 1H10 SoC"`, `compatible = "sprd,ums9230"`, and `cpuinfo_hardware = "Unisoc ums9230"`.

## Boot image structures

| Image | Verified structure | Important values |
|---|---|---|
| `boot_a` | Android boot v4 | 64 MiB; kernel 38,240,768 bytes; ramdisk 1,471,615 bytes; header size 0x630 |
| `boot_b` | Android boot v4 | 64 MiB; kernel 38,240,768 bytes; ramdisk 1,471,617 bytes; header size 0x630 |
| `vendor_boot_a` | Vendor boot v4 | 100 MiB; page size 4096; header size 2128; vendor ramdisk 22,753,845 bytes; DT table 122,294 bytes |
| `vendor_boot_b` | Vendor boot v4 | 100 MiB; same page/header/DT table sizes; vendor ramdisk 22,754,106 bytes |
| `dtbo_a/b` | Android DT table | 8 MiB partitions; six entries each |
| `init_boot_a/b` | zero-filled | 8 MiB each in this dump |
| `dtb_a` | zero-filled | 8 MiB in this dump |

The vendor boot header records page size 4096, ramdisk address 0x05400000, DTB address 0x01f00000, and vendor command line `console=ttyS1,115200n8 buildvariant=user`. Its DT table contains one FDT entry.

The GitHub Actions stock-analysis workflow reads the vendor_boot v4 `dtb_size` field, computes the aligned DTB payload offset after the vendor ramdisk, validates the FDT magic and totalsize, and saves the extracted base blob as `vendor_boot_embedded.dtb`. It also accepts an optional separate DTB partition URL and searches it for valid FDT blobs. If the separate dump is omitted or zero-filled, extraction from vendor_boot still proceeds. A `dtc` step decompiles extracted blobs to `.dts` for inspection; this does not create a complete Android device tree source directory.

The base DTB is therefore embedded in `vendor_boot`; the standalone `dtb_a` dump is not the only possible DTB source. `dtbo_a/b` are overlays, not the base DTB.

## Matching DTBO entry and touchscreen

The DTBO table has six entries. Entry 1 has:

- Model: `Spreadtrum UMS9230 1H10 Board`
- Compatible: `sprd,ums9230-1h10`
- `sprd,sc-id = "ums9230 1h10 1000"`
- `sprd,board_id = <0x1100>`
- `bootargs_ext = "androidboot.hardware=ums9230_1h10 androidboot.dtbo_idx=0"`

This agrees with the product's `ums9230_1h10_Natv` build flavor. Other entries in the same table identify 1H10-GO, 4H10-GO, 4H10, 6H10, and 7H10 variants; they should not be substituted for this board.

Entry 1 adds a touchscreen node:

```dts
touchscreen_elan@10 {
    compatible = "elan,ektf";
    reg = <0x10>;
    elan,rst-gpio = <0xffffffff 0x91 0x0>;
    elan,irq-gpio = <0xffffffff 0x90 0x0>;
    chip_type = <1>;
};
```

The same ELAN compatible node is present in entry 1 of both `dtbo_a` and `dtbo_b`. The two slot overlays differ in some panel data, so the active slot/overlay should still be confirmed from the live OS.

The corresponding display nodes in this overlay include JD9365 panel variants with timing values `hactive=800`, `vactive=1280`. Stock density is 210. The overlay also contains a dummy 720x1280 timing node; do not use that dummy node as the actual panel resolution.

## Touchscreen kernel module

The vendor ramdisk was decompressed and its module metadata inspected:

- File: `lib/modules/elan_ekth5512c.ko`
- ELF: AArch64 relocatable module
- Module name: `elan_ekth5512c`
- Description: `ELAN HID-I2C and I2C Touchscreen Driver`
- OF alias: `of:N*T*Celan,ektf`
- `vermagic=5.4.210 SMP preempt mod_unload modversions aarch64`
- It appears in `lib/modules/modules.load.recovery` at line 145.
- `modules.dep` lists the ELAN module with no direct module dependency. The I2C controller, GPIO, and pinctrl platform modules are also in the recovery module load list.

This is a strong match between the DTBO touchscreen node and the module shipped in the stock recovery vendor ramdisk. The generated tree retains all 146 stock `.ko` files byte-for-byte. A direct inspection found the Linux `~Module signature appended~` trailer on all 146 files, and the static audit now checks for that trailer in addition to ELF64/AArch64 and `vermagic=5.4.210`. The kernel configuration enables `CONFIG_MODULE_SIG_FORCE=y`, so the matched stock kernel/module set and module bytes must be preserved. The audit does not cryptographically validate the signature key against the running kernel; it verifies presence of the standard trailer only.

## Kernel config

The stock kernel contains an embedded IKCONFIG. Both boot slots yielded the same config SHA-256:

`853d88227559d622b1b78c2f34627791685e3eb557fc75b2998f2b2b675eae5a`

Relevant settings include:

- `CONFIG_I2C=y`
- `CONFIG_INPUT=y`
- `CONFIG_INPUT_TOUCHSCREEN=y`
- `CONFIG_HID_MULTITOUCH=y`
- `CONFIG_MODULES=y`
- `CONFIG_MODULE_SIG_FORCE=y`
- `CONFIG_MODULE_SIG_ALL=y`
- `CONFIG_MODULE_SIG_SHA512=y`

The kernel string reports Linux 5.4.210, ARM64, Android clang based on r416183b. Because module signature enforcement is enabled, the initial recovery should retain the stock kernel and stock signed modules as a matched set. Rebuilding a kernel or replacing modules would require a compatible signing arrangement and is out of scope for the first pass.

## Filesystem and recovery fstab notes

The vendor ramdisk contains:

- `first_stage_ramdisk/fstab.ums9230_1h10`
- `system/etc/recovery.fstab`
- `lib/modules/modules.load.recovery`
- `lib/modules/modules.dep`
- `lib/modules/modules.alias`

The first-stage fstab uses logical EROFS partitions for system, system_ext, vendor, odm, product, and vendor_dlkm, plus metadata. The recovery fstab additionally describes data (F2FS with file-based encryption), cache, persist, boot, dtbo, vbmeta and other firmware partitions.

Caution: the OEM recovery fstab contains `/dev/block/mmcblk0boot0` and `mmcblk0boot1` references, which do not match the tablet's verified UFS internal storage. The same stock vendor ramdisk also ships `system/bin/create_splloader_dual_slot_byname_path.sh`; inspection shows it resolves `spl_a` and `spl_b` by matching UFS sysfs paths (`0:0:0:1/block` and `0:0:0:2/block`) and creates `/dev/block/by-name` aliases. That helper matches the previously observed live aliases (`spl_a -> /dev/block/sdb`, `spl_b -> /dev/block/sdc`). The generated tree adaptation now copies this stock helper and disables only its eMMC fallback; it does not hard-code `sdb`/`sdc`. Direct `mmcblk0boot*` fstab entries and their `force_ro` writes are excluded. Other by-name paths and slot selection should still be checked on the running tablet.

## Likely recovery image target

The captured GPT layout has A/B boot and vendor_boot partitions but no separately listed recovery partition. Together with the vendor_boot v4 layout, this strongly suggests the recovery resources should be packaged in `vendor_boot`, leaving the stock kernel in `boot`. The final BoardConfig and build target must be aligned with the actual partition map and active slot.

## Remaining read-only checks on the running tablet

Run from the controller phone:

```sh
termux-adb shell '
echo "slot=$(getprop ro.boot.slot_suffix)"
echo "hardware=$(getprop ro.boot.hardware)"
echo "dtbo_idx=$(getprop ro.boot.dtbo_idx)"
echo "model=$(getprop ro.product.device)"
echo "=== cmdline ==="
cat /proc/cmdline
echo "=== by-name ==="
ls -l /dev/block/by-name
'
```

These results are needed to finalize slot-aware paths and the recovery fstab. They are read-only.

## Similar public trees: use as references only

- The Nubia Z2577 tree uses UMS9230 and a vendor_boot-based recovery flow, but its hardware is a different board, Android 16, kernel 5.15, and 720x1640 display. Its device-specific fstab and touchscreen settings are not transferable.
- The Realme C71 tree also uses UMS9230 and vendor_boot, but it identifies a different board (`ums9230_dhaka`) and must not be copied as an Advan device tree.

## Current status

This branch records the stock-image research only. It does **not** yet contain a complete device tree, an OrangeFox manifest/workflow, a compiled recovery image, or flashable files. The stock image archive and extracted vendor modules have deliberately not been committed to this public repository.


## Slot A/B are not interchangeable

A/B files were compared after extraction:

- `prop.default` in slot A reports build display ID `ADVAN_1013_T1029P_V1.0_20251230` (2025-12-30).
- `prop.default` in slot B reports `ADVAN_1013_T1029P_V1.0_20250701` (2025-07-01).
- Both slots report the same Android version, build fingerprint family, kernel version (5.4.210), and identical embedded kernel config.
- The kernel binary bytes differ substantially between `boot_a` and `boot_b`.
- The 145 vendor kernel modules in the two vendor ramdisks differ in binary content, including `elan_ekth5512c.ko`, even though the recovery module load list and module metadata format are consistent.
- The main fstab and `modules.load.recovery` text files are identical across the two slots.

**Do not combine a kernel from one slot with vendor modules from the other slot.** Use a matched set (`boot_a + vendor_boot_a + dtbo_a` or `boot_b + vendor_boot_b + dtbo_b`) after confirming the currently active slot. The running OS query below provides that confirmation.


## Live read-only checks supplied by the owner (2026-12-17)

The running Android shell returned:

- `ro.boot.slot_suffix=_a` — slot A is active.
- `ro.boot.hardware=ums9230_1h10` — agrees with the vendor build flavor.
- `ro.boot.dtbo_idx=1` — IMPORTANT: this does not match the earlier interpretation of the DTBO entry whose embedded `bootargs_ext` contains `androidboot.dtbo_idx=0`. Re-check the DTBO table's zero-based entry indexing and the exact overlay selected by the bootloader before declaring a panel/touch overlay match.
- `ro.product.device=ADVAN_SKETSA3` — agrees with the extracted vendor properties.
- `/proc/cmdline` was not readable from the unprivileged shell (Permission denied); no conclusion should be drawn from its absence.

The live UFS `/dev/block/by-name` symlinks confirm the GPT naming and partition locations. Key entries:

| Name | Block device |
|---|---|
| `boot_a` | `/dev/block/sda36` |
| `boot_b` | `/dev/block/sda37` |
| `vendor_boot_a` | `/dev/block/sda38` |
| `vendor_boot_b` | `/dev/block/sda39` |
| `init_boot_a` | `/dev/block/sda40` |
| `init_boot_b` | `/dev/block/sda41` |
| `dtb_a` | `/dev/block/sda42` |
| `dtb_b` | `/dev/block/sda43` |
| `dtbo_a` | `/dev/block/sda44` |
| `dtbo_b` | `/dev/block/sda45` |
| `super` | `/dev/block/sda46` |
| `userdata` | `/dev/block/sda69` |
| `vbmeta_a/b` | `/dev/block/sda49`, `/dev/block/sda50` |

This confirms UFS by-name paths and active slot A. It does not by itself validate a recovery fstab or the exact DTBO overlay selected. The live `dtbo_idx=1` discrepancy must be resolved against the raw DTBO headers/bootloader convention before using any overlay-specific panel or touch data.

## Generated artifact audit and UFS review (2026-12-31)

The first successful GitHub Actions generation was run `52906706478` using the published slot-A `boot.img` and `vendor_boot.img`. The artifact was downloaded and inspected separately from the green workflow status.

Observed generated-tree properties:

- `prebuilt/dtb.img` is an Android DT table, 122,294 bytes, containing one FDT entry of 122,230 bytes.
- `BOARD_VENDOR_BOOTIMAGE_PARTITION_SIZE` is 104,857,600 bytes, matching the supplied 100 MiB stock vendor_boot image.
- The generated recovery root contains 146 kernel modules; all 146 entries in `modules.load.recovery` have corresponding files.
- All 146 modules are ELF64/AArch64 and have `vermagic` matching Linux 5.4.210.
- The stock vendor_boot table contains one PLATFORM fragment and no RECOVERY fragment.

### Generator output that needs UFS-specific treatment

The unmodified generated files contained explicit `/dev/block/mmcblk0boot0` and `/dev/block/mmcblk0boot1` SPL paths in both `twrp.fstab` and `recovery.fstab`, as well as two `force_ro` writes to the matching eMMC sysfs nodes. The generated init file also referenced an SPL helper script that was absent from the recovery root.

The workflow now runs a narrowly-scoped adaptation after generation:

- Remove only fstab lines that explicitly point to `mmcblk0boot0/1`.
- Comment out the corresponding `force_ro` writes.
- Remove the init service/start stanza for the absent SPL helper.
- Preserve the unmodified generator files under `generator-originals/` in the Actions artifact.
- Do not invent replacement SPL paths. The known `spl_a` and `spl_b` UFS nodes require complete, slot-aware mapping before an fstab entry is added.

Important distinction: an fstab filesystem/type label such as `emmc` is not, by itself, proof that the tablet uses eMMC for internal storage. The adaptation targets only explicit `mmcblk0boot*` device paths and sysfs commands tied to those nodes.

The generated fstab also contains `/dev/block/mmcblk1p1` for external storage; this remains a REVIEW item. Other `/dev/block/by-name` entries must still be checked against the recovery environment and slot behavior.

### Automated checks now included

Each new stock-analysis run now creates `DEVICE-TREE-PATCHES.md` (UFS-specific edits and counts), `DEVICE-AUDIT.md` (static DTB, module, module-load, fstab, vendor_boot-size, and ramdisk-fragment findings), and `generator-originals/` (copies of generator files changed by the adaptation).

These reports provide static evidence only. They do not prove that the bootloader selects a recovery ramdisk, that OrangeFox can compile from this tree, or that any output image is bootable. Because stock vendor_boot has no RECOVERY fragment, the target packaging/boot flow remains unresolved. No recovery image is generated or installed by this workflow.

## Additional automated ramdisk inspection (2026-12-31)

The Actions workflow now extracts both compressed ramdisks from the published images.

### boot.img ramdisk

- Header v4; ramdisk begins at byte offset 38,248,448.
- Compressed size 1,471,615 bytes; magic 02214c18 identifies legacy LZ4.
- Decompresses to a 2,737,920-byte CPIO newc archive.
- Contains 12 CPIO entries and two regular files: a statically linked AArch64 Android 13 init executable and system/etc/ramdisk/build.prop.
- No standalone fstab or init*.rc file is present in this ramdisk.

The binary init contains generic Android init strings mentioning recovery mode and fstab handling. Those strings alone do not demonstrate a device-specific bootloader recovery path.

### vendor_boot PLATFORM ramdisk

- One stock PLATFORM fragment, 22,753,845 bytes compressed with legacy LZ4.
- Decompresses to 52,409,856 bytes of CPIO newc.
- Contains 667 entries, including 411 regular files.
- Includes first_stage_ramdisk/fstab.ums9230_1h10, init.recovery.common.rc, lib/modules/modules.load.recovery, and the stock SPL helper script.
- The common recovery init file contains the property trigger on property:ro.bootmode=recovery followed by class_start recovery. This is direct evidence that the PLATFORM ramdisk carries recovery-related init logic; it is not proof that the bootloader selects a separate recovery fragment.
- The first-stage fstab describes logical system partitions and metadata; it is not a complete recovery fstab for all physical partitions.

The stock helper is now copied into the preliminary generated tree. The exact UFS sysfs identity matching is retained, while the eMMC fallback branch is replaced by a fail-closed message. The existing init service remains present when that helper is successfully supplied.

### DTBO analysis input

The analysis workflow accepts an optional asset named dtbo.img. It extracts each Android DT table overlay as a separate FDT/DTS for inspection. This allows the base DTB from vendor_boot to be examined alongside board-specific overlays, including the previously identified ELAN touchscreen overlay, without treating overlays as the base DTB.

## Partition XML cross-check against generated fstab (2026-12-31)

The 2,935-byte `partition_1797477273.xml` from `bootloader_pelengkap.zip` is byte-identical across all 11 partition XML files in that archive (SHA-256 `c6a1360e42d659ab01ce7000a0e478ff7c35ec44aee47906d0644a6937209925`). The checked-in copy is `device-data/partition-map.xml` so every Actions run can compare generated block references against the source partition IDs.

The XML contains 69 partition IDs and no `recovery`, `recovery_a`, or `recovery_b` partition.

A direct cross-check of the generated recovery fstab found:

- `recovery.fstab`: 27 references accepted by exact-name or valid `_a`/`_b` plus `slotselect` matching; 5 need review.
- `twrp.fstab`: 28 references accepted; 5 need review.
- The five review items are `l_cdsp`, `wcnmodem`, `gnssmodem` (not present in the XML) and `l_fixnv1`, `l_fixnv2` (the XML has `_a` and `_b` variants, but generated fstab lines lack `slotselect`).
- These same five names also occur in the stock PLATFORM ramdisk's `system/etc/recovery.fstab` and `recovery.tmpfsdata.fstab`; they are inherited OEM recovery-fstab entries, not introduced by the device-tree generator. Their presence in the OEM file still does not make them valid partition IDs, because none of the three missing base names appears in the supplied partition XML and the two NV entries have separate slot IDs.
- `/dev/block/mmcblk1p1` for external storage is independently marked for runtime-node verification.

The workflow compares both generated fstab files and the two OEM fstab files from the stock PLATFORM ramdisk against the same XML. It treats super-backed logical names such as `system`, `system_ext`, `product`, and `vendor` as informational rather than missing physical partitions. It generates `PARTITION-FSTAB-AUDIT.md` and `partition-fstab-audit.json`. These five entries are deliberately left unchanged: the XML shows they are unverified, but does not prove what aliases or storage nodes the recovery environment creates. No replacement names or slot policy are guessed.

## Additional stock device evidence archive (2026-12-31)

A user-supplied evidence archive adds the board's Android first-stage fstab, boot command line, property dumps, and 118 vendor kernel modules. The exact `fstab.ums9230_1h10` has been preserved as `device-data/fstab.ums9230_1h10` and is now included in the automated partition-map audit.

Key confirmations from the archive:

- Hardware identity is `ums9230_1h10`, board platform `ums9230`, model `1013`, Android 13 / API 33, and slot suffix `_a`.
- Boot command line reports UFS, DTBO index 1, and the same board-specific boot device path already recorded for this device.
- The stock first-stage fstab explicitly declares `system`, `system_ext`, `vendor`, `odm`, `product`, and `vendor_dlkm` as logical partitions with `first_stage_mount` and `slotselect`. These are names inside `super`, not standalone physical partition IDs.
- Its physical by-name references include `metadata`, `userdata`, `prodnv`, `cache`, `misc`, and `blackbox`. These names can be checked directly against the stock partition XML.
- The archive contains 118 `.ko` files; every one reports `5.4.210 SMP preempt mod_unload modversions aarch64` as its vermagic. This is a strong kernel-version/architecture consistency signal, but it does not by itself establish that every module is required by recovery.
- The archive's 118-module subset is not the same thing as the previously extracted 146-module inventory; the counts refer to different supplied collections and should not be merged or described as identical.

The archive also contains a `getprop.txt` with device identifiers. Sensitive serial-number fields are intentionally not copied into the repository documentation.
