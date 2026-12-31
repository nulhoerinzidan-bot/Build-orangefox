# DTBO overlay analysis — ADVAN Sketsa 3

Source archive: the previously supplied `img-advan.zip`. The checks below read the original `dtbo_a` and `dtbo_b` entries directly; neither file was modified.

## Image identity

| Image | Size | SHA-256 |
|---|---:|---|
| `dtbo_a` | 8,388,608 bytes | `a57dbfaf4c95a5e3f7dc41df7c64a2615e9777829b40374b5896d2b2e4a40553` |
| `dtbo_b` | 8,388,608 bytes | `b4d6ed0cc8ded9c45f0e079e96dada4d97c3fd457ec6f0ace41449ab0ed03d2e` |

Both images contain an Android DT table with six 32-byte entries, page size 2048, and version 0. The table's `id` value is not unique for all boards, so the root `compatible` string and overlay contents must be considered together.

## Overlay table

| Index | DT ID | Root compatible | DTBO A size | DTBO B size |
|---:|---:|---|---:|---:|
| 0 | `0x1900` | `sprd,ums9230-1h10-go` | 123,417 | 123,417 |
| 1 | `0x1100` | `sprd,ums9230-1h10` | 35,610 | 33,511 |
| 2 | `0x4900` | `sprd,ums9230-4h10-go` | 117,489 | 117,489 |
| 3 | `0x4100` | `sprd,ums9230-4h10` | 119,649 | 119,649 |
| 4 | `0x6100` | `sprd,ums9230-6h10` | 122,230 | 122,230 |
| 5 | `0x1100` | `sprd,ums9230-7h10` | 128,368 | 128,368 |

## Exact board match

Overlay index 1 is the matching candidate for this tablet:

- Root compatible: `sprd,ums9230-1h10`.
- Model string: `Spreadtrum UMS9230 1H10 Board`.
- Touchscreen node: `/fragment@13/__overlay__/touchscreen_elan@10`, compatible `elan,ektf`.
- DTBO A panel nodes include `lcd_jd9365da_jt_boe_mipi_hd` and `lcd_jd9365_qc_mipi_hd`.
- DTBO B panel node includes `lcd_jd9365da_jt_boe_mipi_hd`.

This matches the live property recorded earlier as `ro.boot.dtbo_idx=1` and the stock ELAN touchscreen kernel module. The property/index correlation is strong evidence for the correct overlay entry, but a static parse does not prove which overlay the bootloader actually applied on a particular boot.

## Partition map cross-check

The eleven partition XML files in `bootloader_pelengkap.zip` are byte-identical (SHA-256 `c6a1360e42d659ab01ce7000a0e478ff7c35ec44aee47906d0644a6937209925`). The partition list includes `boot_a/b`, `vendor_boot_a/b`, `init_boot_a/b`, `dtb_a/b`, and `dtbo_a/b`; it contains no `recovery`, `recovery_a`, or `recovery_b` entry.

## Builder integration

`scripts/audit_dtbo_overlays.py` parses extracted FDT overlays and checks the expected board, ELAN touchscreen, and JD9365 panel tokens. The GitHub Actions workflow runs this audit whenever a `dtbo.img` asset is supplied. The current Release `v0.1.0` still contains only `boot.img` and `vendor_boot.img`, so its latest Actions artifact correctly reports that DTBO analysis was skipped.

## Limitation

This is a static DTBO/partition-map inspection. It does not prove the active overlay was applied, validate every pin/regulator/GPIO value, or establish recovery bootloader behavior. The overlay must be reviewed alongside the base DTB and kernel driver before any device-tree build decision.
