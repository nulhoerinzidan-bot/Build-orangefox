# OrangeFox Builder — ADVAN Sketsa 3

Proyek ini menggunakan **GitHub Pages sebagai antarmuka** dan **GitHub Actions sebagai lingkungan otomatisasi**. Google Colab/Jupyter bukan bagian dari alur penggunaan.

## Jalur saat ini

1. Unggah aset firmware `boot.img` dan `vendor_boot.img` ke GitHub Releases. Jangan commit firmware stock ke source repository.
2. Buka [workflow analisis firmware](https://github.com/nulhoerinzidan-bot/Build-orangefox/actions/workflows/analyze-stock.yml).
3. Pilih **Run workflow**, lalu masukkan URL aset GitHub untuk boot dan vendor_boot.
4. URL DTB terpisah bersifat opsional. Jika kosong, workflow mencoba mengekstrak base DTB dari vendor_boot.
5. Unduh laporan, DTB, dan DTS dari Actions Artifact.

## Device facts recorded

- ADVAN Sketsa 3 / model 1013
- Board `ums9230_1h10`
- Android 13 / API 33
- Linux kernel 5.4.210, ARM64
- UFS storage and A/B slots

## Status implementasi

- [x] GitHub Pages tidak lagi dirancang sebagai launcher Colab.
- [x] GitHub Actions menerima URL aset firmware, memeriksa boot/vendor_boot, mengekstrak DTB embedded bila tersedia, menerima DTB terpisah secara opsional, dan menyimpan hasil sebagai artifact.
- [ ] Kompilasi OrangeFox penuh di GitHub Actions.
- [ ] Device tree Android ADVAN Sketsa 3 yang tervalidasi.
- [ ] Validasi final target image dan kompatibilitas boot flow.

**Penting:** workflow yang tersedia saat ini adalah tahap analisis stock image, bukan klaim bahwa recovery sudah berhasil dikompilasi. Belum ada device tree Android khusus Sketsa 3 yang terverifikasi siap build. DTB/DTS tidak menggantikan `BoardConfig.mk`, `device.mk`, product makefiles, fstab, dan konfigurasi recovery lainnya. Target vendor_boot-as-recovery juga belum terbukti kompatibel pada bootloader perangkat.

## Referensi dan dokumentasi

- [Device bring-up plan](docs/bringup-plan.md)
- [Stock image analysis](docs/stock-image-analysis.md)
- [Vendor boot target assessment](docs/vendor-boot-target-assessment.md)
- [OrangeFox upstream builder](https://github.com/chunix64/jupyter-orangefox-builder) — referensi asal notebook saja, bukan runtime yang diperlukan.

No flashing or partition-write workflow is included.
