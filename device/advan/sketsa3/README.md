# ADVAN Sketsa 3 device bring-up

This folder is reserved for the device tree. It is intentionally not build-ready yet.

Verified target:
- `ADVAN_SKETSA3` / model `1013`
- board `ums9230_1h10`
- Android 13, vendor API 33
- kernel `5.4.210`, ARM64
- display timing `800x1280`, density `210`
- touchscreen overlay compatible `elan,ektf`
- stock recovery module `elan_ekth5512c.ko`

Do not use another UMS9230 device's fstab, touchscreen module, kernel, or display settings as a substitute. See [stock-image-analysis.md](../../../docs/stock-image-analysis.md).

Before adding BoardConfig and recovery.fstab, verify the active slot, live boot properties, and UFS by-name symlinks from the running tablet. No stock binary images are stored in this public repository.
