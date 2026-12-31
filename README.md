# OrangeFox Builder — ADVAN Sketsa 3

Proyek ini menggunakan **GitHub Pages sebagai antarmuka** dan **GitHub Actions sebagai lingkungan otomatisasi**. Semua analisis firmware berjalan di GitHub Actions.

## Analisis firmware otomatis

1. Buka [form New Release](https://github.com/nulhoerinzidan-bot/Build-orangefox/releases/new) dan buat tag baru.
2. Saat release masih draft, unggah aset dengan nama tepat `boot.img` dan `vendor_boot.img`.
3. `dtb.img` (DTB dasar) dan `dtbo.img` (overlay panel/touch) boleh ditambahkan sebagai input opsional. Jika DTB dasar terpisah tidak ada, workflow mencoba mengekstraknya dari `vendor_boot.img`.
4. Setelah semua aset selesai diunggah, terbitkan release.
5. Event release yang diterbitkan otomatis menjalankan workflow **OrangeFox stock analysis**.
6. Workflow membedah `vendor_boot.img`, mengekstrak DTB, lalu menjalankan generator Unisoc untuk menyusun device tree TWRP awal.
7. Unduh laporan, DTB/DTS, dan hasil device tree melalui **Actions → workflow run → Artifacts**.

Jangan commit image firmware stock ke source repository.

## Jalur manual

Jika aset sudah ada di GitHub Releases, workflow [OrangeFox stock analysis](https://github.com/nulhoerinzidan-bot/Build-orangefox/actions/workflows/analyze-stock.yml) juga dapat dijalankan melalui **Run workflow** dengan mengisi URL GitHub untuk `boot.img`, `vendor_boot.img`, serta (opsional) `dtb.img` dan `dtbo.img`.

## Device facts recorded

- ADVAN Sketsa 3 / model 1013
- Board `ums9230_1h10`
- Android 13 / API 33
- Linux kernel 5.4.210, ARM64
- UFS storage and A/B slots

## Status implementasi

- [x] GitHub Pages menjadi antarmuka proyek.
- [x] GitHub Release yang diterbitkan dapat memicu analisis firmware secara otomatis.
- [x] Workflow manual berbasis URL tetap tersedia.
- [x] Analisis boot/vendor_boot, ekstraksi DTB embedded, inventaris ramdisk boot/vendor, input DTB/DTBO opsional, dan artifact Actions.
- [x] Integrasi generator device tree Unisoc dari `vendor_boot` pada commit upstream yang dipin.
- [x] Adaptasi terbatas untuk membuang fstab/force_ro eMMC dan mempertahankan helper SPL stock berbasis sysfs UFS dengan fallback eMMC dinonaktifkan.
- [x] Audit statis DTB, ELF/arsitektur, vermagic dan trailer tanda tangan modul, kelengkapan `modules.load.recovery`, ukuran `vendor_boot`, dan fragment RECOVERY.
- [x] Audit DTBO opsional untuk board-compatible, ELAN touchscreen, dan panel JD9365.
- [x] Audit nama partisi fstab terhadap 69 ID pada partition XML stock, termasuk pemeriksaan pasangan slot _a/_b.
- [x] Simpan peta runtime UFS `/dev/block/by-name` dan ringkasan konfigurasi kernel dari capture read-only 2026-12-31.
- [ ] Kompilasi OrangeFox penuh di GitHub Actions.
- [ ] Selesaikan review semantik fstab recovery, verifikasi alias by-name di recovery, dan adaptasi device tree TWRP agar cocok dengan OrangeFox.
- [ ] Validasi final target image dan kompatibilitas boot flow.

**Penting:** workflow saat ini adalah tahap analisis stock image, bukan klaim bahwa recovery sudah berhasil dikompilasi. Generator menghasilkan kerangka device tree TWRP dari stock `vendor_boot`; workflow kemudian menjalankan adaptasi UFS yang terbatas dan audit statis. Referensi perangkat eksplisit `/dev/block/mmcblk0boot0/1` dan perintah `force_ro` terkait dinonaktifkan, sedangkan jalur SPL pengganti tidak ditebak. Label tipe filesystem `emmc` di fstab tidak otomatis menunjukkan media internal eMMC. Entri fstab lainnya, alias by-name di recovery, semantik slot untuk entri fstab yang masih REVIEW, kompatibilitas OrangeFox, serta alur recovery `vendor_boot` tetap belum tervalidasi. Capture runtime terbaru dirangkum di `docs/runtime-diagnostic-analysis.md`. Lihat `DEVICE-AUDIT.md` dan `DEVICE-TREE-PATCHES.md` di artifact Actions.

## Referensi dan dokumentasi

- [Device bring-up plan](docs/bringup-plan.md)
- [Stock image analysis](docs/stock-image-analysis.md)
- [DTBO overlay analysis](docs/dtbo-overlay-analysis.md)
- Partition-map audit details are recorded in [Stock image analysis](docs/stock-image-analysis.md).
- [Vendor boot target assessment](docs/vendor-boot-target-assessment.md)
- [Latest runtime diagnostic analysis](docs/runtime-diagnostic-analysis.md)

No flashing or partition-write workflow is included in this repository.
