# Vendor_boot target assessment — ADVAN Sketsa 3

## User-selected packaging direction

The requested OrangeFox target is **vendor_boot**, specifically the OrangeFox vendor_boot-as-recovery build path. This is a recorded project direction, not a claim that the tablet's bootloader has been proven to support it.

Terminology matters:
- `vendor` is the Android vendor logical partition.
- `vendor_boot` is a boot-chain partition containing vendor ramdisk data and, on header-v4 devices, a vendor ramdisk table.
- This project is evaluating `vendor_boot`; it is not targeting the logical `vendor` partition as a recovery image destination.

## Evidence available for this tablet

- Stock `vendor_boot_a` and `vendor_boot_b` images were identified as Android vendor boot header version 4, page size 4096, header size 2128, and DTB size 122,294 bytes.
- The uploaded ZIP was reopened and parsed directly. `vendor_boot_a` SHA-256: `4e197cd23d98914ebe2952e36216e55fb9ae0062ae3c0b62302a21e0cb9cdf6d`; `vendor_boot_b` SHA-256: `803906386a75618ecb92dfb9c4514040df68f3f5368bc5b432dbe880df126ee3`.
- Both images declare exactly one vendor ramdisk table entry (entry size 108 bytes; table size 108 bytes). Entry 0 has `ramdisk_size` equal to the full vendor ramdisk size, `ramdisk_offset=0`, `ramdisk_type=1` (`VENDOR_RAMDISK_TYPE_PLATFORM`), empty name, and all-zero board ID fields.
- **Neither supplied slot contains a `VENDOR_RAMDISK_TYPE_RECOVERY` (type 2) entry.** This is a confirmed property of these two image files, not an inference from the device model.
- The supplied partition map has no dedicated `recovery`, `recovery_a`, or `recovery_b` partition.
- The device is A/B, with slot `_a` active at the last read-only check.
- The vendor boot image contains stock vendor ramdisk content and a vendor ramdisk table.
- The stock PLATFORM ramdisk includes `init.recovery.common.rc`, a `ro.bootmode=recovery` trigger, recovery module metadata, the ELAN touchscreen module, and a UFS-aware SPL alias helper.
- The stock `init_boot` dump supplied for analysis was zero-filled; this alone does not establish the bootloader's recovery selection behavior.

## Platform behavior relevant to the decision

Android's boot image documentation explains that header-v4 vendor_boot images can contain multiple vendor ramdisk fragments with types such as PLATFORM, DLKM, and RECOVERY. The bootloader may select a subset of these fragments for normal boot or recovery boot. It may also ignore the table and load all fragments. Therefore, the existence of a v4 table is not proof that this particular bootloader recognizes or selects a recovery fragment.

Android's generic boot documentation also says that devices without a dedicated recovery partition move recovery resources into vendor_boot. This is a useful architectural reference, but the device-specific bootloader implementation and actual stock fragment metadata still need verification.

## OrangeFox-specific limitation

OrangeFox exposes the build variable `FOX_VENDOR_BOOT_RECOVERY` for vendor_boot-as-recovery devices. Its current build-variable documentation explicitly labels this path experimental and warns that bootloops and device damage are possible. It also notes that some normal OrangeFox features are removed in this mode.

The current OrangeFox build guide (last updated October 1, 2026) says to use the `fox_12.1` manifest family for Android 12 and newer ROMs and lists at least 45 GB of disk space for that source branch. It says `fox_14.1` is mainly for devices launched with Android 14 or newer and needs at least 85 GB. Since this tablet's stock system is Android 13, `fox_12.1` is the provisional source branch to investigate; this does not certify device-tree compatibility.

The current build-variable reference (last updated October 1, 2026) labels `FOX_VENDOR_BOOT_RECOVERY` **Experimental** and warns that vendor_boot-as-recovery can bootloop or damage a device; it says custom recoveries in this mode are at an early stage and removes several normal OrangeFox features. It also describes `FOX_INSTALLER_VENDOR_BOOT_RAMDISK_INSTALL` (experimental, defaults to 1 when the boot header is v4) and optional `FOX_REFERENCE_VENDOR_BOOT_IMAGE` for preserving stock vendor_boot ramdisk resources, libraries, and modules. OrangeFox-specific `FOX_*` variables must be placed in a shell script or `vendorsetup.sh`, not in `BoardConfig.mk`.

The current repository workflows use the standard `ubuntu-latest` GitHub-hosted runner. GitHub's current public-repository runner reference lists 4 CPU, 16 GB RAM, and only 14 GB SSD for that label. OrangeFox's documented `fox_12.1` source requirement is at least 45 GB, so a full source sync/build cannot fit on the default runner as documented. GitHub's larger-runner reference lists Ubuntu options with 75 GB or 150 GB SSD, but using one requires a separately configured and billable larger-runner setup; its availability is not assumed here.

Consequently, this repo continues to run firmware analysis, tree generation, and static audits on standard Actions. It does **not** start a full OrangeFox source sync/build or set `FOX_VENDOR_BOOT_RECOVERY`. A compile should only be enabled after a suitable larger runner is actually available and the vendor_boot recovery-selection gate is resolved. See [OrangeFox Building](https://wiki.orangefox.tech/dev/building), [OrangeFox build variables](https://wiki.orangefox.tech/dev/build_vars), [GitHub-hosted runners](https://docs.github.com/en/actions/reference/runners/github-hosted-runners), and [GitHub larger runners](https://docs.github.com/en/actions/reference/runners/larger-runners).

Accordingly:
- Do not mark a build as compatible merely because `vendor_boot` is header v4.
- Do not produce or publish a purportedly installable recovery image until the device's vendor ramdisk fragment metadata, bootloader behavior, and packaging requirements are verified.
- Do not overwrite the complete stock vendor_boot image as a shortcut; the stock image contains device-specific ramdisk resources and modules that may be required for normal boot.
- Preserve the exact stock slot-matched vendor_boot and kernel/module pairing during engineering analysis.

## Latest runtime capture supplement (2026-12-31)

The new read-only `OrangeFox-data.zip` capture maps all 69 IDs in the stock partition XML to Android-side `/dev/block/by-name` symlinks and records `spl_a -> /dev/block/sdb` plus `spl_b -> /dev/block/sdc` as additional runtime aliases. The complete map is tracked in `device-data/runtime-by-name-map.txt`. This helps identify the UFS partition nodes but does not prove that recovery recreates those symlinks.

The capture also reports `CONFIG_MODULE_SIG_FORCE=y`; the generated vendor_boot artifact found 146 signed-module trailers and matching 5.4.210 vermagic, but cryptographic acceptance by the recovery kernel is still unknown. See [runtime diagnostic analysis](runtime-diagnostic-analysis.md).

## Remaining validation gates

1. Reconcile the evidence that stock `boot.img` contains only the init executable/build.prop while the vendor_boot PLATFORM fragment contains `init.recovery.common.rc` and a `ro.bootmode=recovery` trigger. The vendor_boot table itself still has no RECOVERY fragment, so bootloader fragment selection remains unproven.
2. Establish whether the bootloader has a recovery boot mode that selects a RECOVERY-type vendor ramdisk fragment if one is introduced, or whether stock recovery is supplied by another component.
3. Reconcile the live `ro.boot.dtbo_idx=1` value with the earlier DTBO metadata interpretation before relying on panel or touch overlay assumptions.
4. Preserve the stock PLATFORM ramdisk's recovery init logic, UFS SPL alias helper, required firmware resources, and matching kernel modules alongside any OrangeFox recovery ramdisk.
5. Verify the correct OrangeFox source branch and build integration against the actual boot image layout.
6. Only then create the device-specific build files and run a controlled compile plus static image inspection.

## Official references

- Android vendor boot partitions: https://source.android.com/docs/core/architecture/partitions/vendor-boot-partitions
- Android generic boot partition: https://source.android.com/docs/core/architecture/partitions/generic-boot
- OrangeFox build variables: https://wiki.orangefox.tech/dev/build_vars
- OrangeFox build guide: https://wiki.orangefox.tech/dev/building

## Status

**Selected target direction: vendor_boot-as-recovery.**
**Compatibility: not yet proven.** The uploaded stock vendor_boot images have only one PLATFORM ramdisk entry and no RECOVERY entry.
**Generated device tree: automated extraction/generation is now wired into the stock-analysis workflow using a pinned Unisoc-aware TWRP generator; output still requires review and OrangeFox adaptation. Latest successful analysis run: #24 (`52919762714`).**
**Compiled OrangeFox image: not yet produced.**
**No device partition has been modified.**
