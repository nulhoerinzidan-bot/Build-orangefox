# OrangeFox Builder — ADVAN Sketsa 3

Proyek ini menggunakan **GitHub Pages sebagai antarmuka** dan **GitHub Actions sebagai lingkungan otomatisasi**. Semua analisis firmware berjalan di GitHub Actions.

## Analisis firmware otomatis

1. Buka [form New Release](https://github.com/nulhoerinzidan-bot/Build-orangefox/releases/new) dan buat tag baru.
2. Saat release masih draft, unggah aset dengan nama tepat `boot.img` dan `vendor_boot.img`.
3. `dtb.img` boleh ditambahkan sebagai input opsional. Jika tidak ada, workflow akan mencoba mengekstrak DTB dari `vendor_boot.img`.
4. Setelah semua aset selesai diunggah, terbitkan release.
5. Event release yang diterbitkan otomatis menjalankan workflow **OrangeFox stock analysis**.
6. Unduh laporan, DTB, dan DTS melalui **Actions → workflow run → Artifacts**.

Jangan commit image firmware stock ke source repository.

## Jalur manual

Jika aset sudah ada di GitHub Releases, workflow [OrangeFox stock analysis](https://github.com/nulhoerinzidan-bot/Build-orangefox/actions/workflows/analyze-stock.yml) juga dapat dijalankan melalui **Run workflow** dengan mengisi URL GitHub untuk `boot.img`, `vendor_boot.img`, dan (opsional) `dtb.img`.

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
- [x] Analisis boot/vendor_boot, ekstraksi DTB embedded, input DTB opsional, dan artifact Actions.
- [ ] Kompilasi OrangeFox penuh di GitHub Actions.
- [ ] Device tree Android ADVAN Sketsa 3 yang tervalidasi.
- [ ] Validasi final target image dan kompatibilitas boot flow.

**Penting:** workflow yang tersedia saat ini adalah tahap analisis stock image, bukan klaim bahwa recovery sudah berhasil dikompilasi. Belum ada device tree Android khusus Sketsa 3 yang terverifikasi siap build. DTB/DTS tidak menggantikan `BoardConfig.mk`, `device.mk`, product makefiles, fstab, dan konfigurasi recovery lainnya. Target `vendor_boot` juga belum terbukti kompatibel dengan alur boot perangkat.

## Referensi dan dokumentasi

- [Device bring-up plan](docs/bringup-plan.md)
- [Stock image analysis](docs/stock-image-analysis.md)
- [Vendor boot target assessment](docs/vendor-boot-target-assessment.md)

No flashing or partition-write workflow is included in this repository.
