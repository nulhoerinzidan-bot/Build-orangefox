# OrangeFox Builder — ADVAN Sketsa 3

This repository combines a minimal web landing page with a Jupyter-based OrangeFox build workflow adapted from **[chunix64/jupyter-orangefox-builder](https://github.com/chunix64/jupyter-orangefox-builder)**.

## Start here

- [Open the Advan Jupyter notebook in Google Colab](https://colab.research.google.com/github/nulhoerinzidan-bot/Build-orangefox/blob/main/notebooks/orangefox-builder-advan.ipynb)
- [Open the notebook source](notebooks/orangefox-builder-advan.ipynb)
- [Device bring-up notes](docs/bringup-plan.md)
- [Stock image analysis](docs/stock-image-analysis.md)
- [vendor_boot target assessment](docs/vendor-boot-target-assessment.md)

## Device facts recorded

- ADVAN Sketsa 3 / model 1013
- Board `ums9230_1h10`
- Android 13 / API 33
- Linux kernel 5.4.210, ARM64
- UFS storage and A/B slots

## Important build status

The selected packaging direction is **vendor_boot-as-recovery**, but compatibility is **not yet proven**. The supplied stock vendor_boot images have one PLATFORM ramdisk table entry and no RECOVERY entry. The base DTB is embedded in vendor_boot; the supplied standalone dtb_a dump is zero-filled, while dtbo_a/b contain overlays. The notebook now extracts and validates the embedded DTB automatically, and accepts a separate DTB partition dump as an optional input. A v4 header and the absence of a separate recovery partition do not, by themselves, prove bootloader support.

No verified ADVAN Sketsa 3 device tree is included yet. The notebook deliberately stops before build unless a matching device tree and the vendor_boot validation gates are supplied. Similar UMS9230 devices are references only; their fstab, kernel, modules, and BoardConfig must not be copied as if they belonged to this tablet.

## Build model

The upstream Jupyter approach is used because OrangeFox source synchronization and compilation require a large Linux build environment. Stock `boot.img` and `vendor_boot.img` may be uploaded into a temporary notebook runtime for private inspection; an additional DTB partition dump is optional. The notebook extracts the base DTB from vendor_boot when present and can decompile it to DTS for hardware analysis. A DTB/DTS is not the same as a complete Android device tree source folder, so BoardConfig.mk, device.mk, product makefiles, fstab, and other device-specific build files are still required.

The GitHub Pages page is a launcher/status page. It does not hold a GitHub token, does not upload firmware to a public repository, and does not pretend that a static webpage can execute a multi-hour Android build.

## Upstream and license

The adapted notebook is based on `chunix64/jupyter-orangefox-builder`, licensed under Apache-2.0. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and `LICENSES/Apache-2.0.txt`.

## Safety and release status

No partition flashing or installation workflow is included. Any compiled output remains experimental until its format, ramdisk contents, fstab, kernel/module pairing, and device boot behavior have been independently checked.

## Enable the web page once

To publish the landing page, open **Settings → Pages** in this repository and select **GitHub Actions** as the Build and deployment source. Then open **Actions → Deploy OrangeFox Builder page → Run workflow** once. The workflow checks whether Pages is enabled and skips cleanly until that one-time setting is selected. After activation, changes to `index.html` trigger deployment automatically.
