#!/usr/bin/env python3
"""Read-only static audit of the generated ADVAN Sketsa 3 TWRP-compatible tree."""
from __future__ import annotations
import argparse
import collections
import json
import pathlib
import re
import struct

DTBO_MAGIC = 0xD7B7AB1E
FDT_MAGIC = bytes.fromhex("d00dfeed")
MODULE_SIG_MARKER = b"~Module signature appended~\\n"
SPL_HELPER = "/system/bin/create_splloader_dual_slot_byname_path.sh"

def read_text(path):
    return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""

def assignment(text, key):
    match = re.search(rf"(?m)^{re.escape(key)}\s*:=\s*(.*?)\s*$", text)
    return match.group(1) if match else None

def active_lines(path):
    return [line.strip() for line in read_text(path).splitlines()
            if line.strip() and not line.lstrip().startswith("#")]

def inspect_dtb(path):
    if not path.is_file():
        return {"valid": False, "error": "prebuilt/dtb.img tidak ditemukan"}
    data = path.read_bytes()
    if len(data) < 40:
        return {"valid": False, "error": "prebuilt/dtb.img terlalu kecil"}
    if struct.unpack_from(">I", data, 0)[0] == DTBO_MAGIC:
        if len(data) < 32:
            return {"valid": False, "error": "header Android DT table terpotong"}
        _, total, hsize, esize, count, eoff, _, _ = struct.unpack_from(">8I", data, 0)
        end = eoff + count * esize
        if total < 32 or total > len(data) or hsize < 32 or esize < 32 or count < 1 or eoff < hsize or end > total:
            return {"valid": False, "error": "header/tabel Android DT tidak konsisten"}
        entries = []
        for index in range(count):
            off = eoff + index * esize
            size, blob_off, dt_id, revision = struct.unpack_from(">4I", data, off)
            if size < 40 or blob_off < end or blob_off + size > total:
                return {"valid": False, "error": f"rentang entry DTB {index} di luar batas"}
            blob = data[blob_off:blob_off + size]
            if blob[:4] != FDT_MAGIC or struct.unpack_from(">I", blob, 4)[0] != size:
                return {"valid": False, "error": f"FDT entry {index} tidak valid"}
            entries.append({"index": index, "id": dt_id, "revision": revision, "size": size})
        return {"valid": True, "format": "Android DT table", "size": len(data), "entries": entries}
    if data[:4] == FDT_MAGIC:
        size = struct.unpack_from(">I", data, 4)[0]
        return {"valid": 40 <= size <= len(data), "format": "raw FDT", "size": len(data), "fdt_size": size}
    return {"valid": False, "error": f"magic DTB tidak dikenal: {data[:4].hex()}"}

def audit_tree(tree, analysis_path=None, expected_kernel=None):
    issues = []
    board = read_text(tree / "BoardConfig.mk")
    etc = tree / "recovery/root/system/etc"
    twrp_fstab, recovery_fstab = etc / "twrp.fstab", etc / "recovery.fstab"
    init_rc = tree / "recovery/root/init.recovery.common.rc"
    modules_dir = tree / "recovery/root/lib/modules"
    required = [
        "BoardConfig.mk", "AndroidProducts.mk", "device.mk", "twrp_sketsa3.mk",
        "prebuilt/dtb.img", "recovery/root/system/etc/recovery.fstab",
        "recovery/root/system/etc/twrp.fstab", "recovery/root/lib/modules/modules.load.recovery"
    ]
    missing = [name for name in required if not (tree / name).exists()]
    if missing:
        issues.append(("ERROR", "File wajib hilang: " + ", ".join(missing)))
    dtb = inspect_dtb(tree / "prebuilt/dtb.img")
    if not dtb["valid"]:
        issues.append(("ERROR", "DTB prebuilt tidak valid: " + dtb["error"]))

    modules = sorted(modules_dir.glob("*.ko")) if modules_dir.is_dir() else []
    vermagic_counts = collections.Counter()
    signed_modules = 0
    bad_elf = []
    for module in modules:
        data = module.read_bytes()
        if data.endswith(MODULE_SIG_MARKER):
            signed_modules += 1
        match = re.search(rb"vermagic=([^\x00]+)", data)
        vermagic = match.group(1).decode("ascii", "replace") if match else "MISSING"
        vermagic_counts[vermagic] += 1
        if not data.startswith(b"\x7fELF") or len(data) < 20 or data[4] != 2 or struct.unpack_from("<H", data, 18)[0] != 183:
            bad_elf.append(module.name)
    if bad_elf:
        issues.append(("WARN", f"{len(bad_elf)} modul bukan ELF64/AArch64"))
    if modules and signed_modules == len(modules):
        issues.append(("PASS", f"Seluruh {signed_modules} modul memiliki trailer tanda tangan kernel Linux; kecocokan kunci/cryptographic verification tetap belum diuji."))
    elif modules:
        issues.append(("REVIEW", f"Hanya {signed_modules}/{len(modules)} modul memiliki trailer tanda tangan kernel Linux."))
    if expected_kernel:
        mismatched = [v for v in vermagic_counts if not v.startswith(expected_kernel + " ")]
        if mismatched:
            issues.append(("ERROR", f"vermagic modul tidak cocok dengan kernel {expected_kernel}: {mismatched}"))
        elif modules:
            issues.append(("PASS", f"Seluruh {len(modules)} modul memiliki vermagic kernel {expected_kernel}."))

    load_file = modules_dir / "modules.load.recovery"
    loads = active_lines(load_file)
    missing_loads = [name for name in loads if not (modules_dir / name).is_file()]
    if missing_loads:
        issues.append(("ERROR", "modules.load.recovery merujuk file hilang: " + ", ".join(missing_loads)))
    elif loads:
        issues.append(("PASS", f"Semua {len(loads)} entri modules.load.recovery memiliki file modul."))

    fstab = read_text(twrp_fstab) + "\n" + read_text(recovery_fstab)
    mmc_paths = sorted(set(re.findall(r"/dev/block/mmcblk0boot[01]", fstab)))
    if mmc_paths:
        issues.append(("WARN", "Fstab masih merujuk " + ", ".join(mmc_paths) + "; jalur SPL eMMC generik tidak cocok dengan bukti UFS."))
    if "/dev/block/mmcblk1p1" in fstab:
        issues.append(("REVIEW", "mmcblk1p1 untuk storage eksternal perlu diverifikasi terpisah."))
    init = read_text(init_rc)
    active_force_ro = [line.strip() for line in init.splitlines()
                       if "mmcblk0boot" in line and "force_ro" in line and not line.lstrip().startswith("#")]
    if active_force_ro:
        issues.append(("WARN", f"Ada {len(active_force_ro)} perintah force_ro untuk mmcblk0boot yang belum dinonaktifkan."))
    helper_path = tree / "recovery/root/system/bin/create_splloader_dual_slot_byname_path.sh"
    if SPL_HELPER in init and not helper_path.is_file():
        issues.append(("REVIEW", "Init masih merujuk helper SPL yang tidak disertakan di recovery root."))
    elif helper_path.is_file():
        helper_text = read_text(helper_path)
        has_a = 'spl_a="0:0:0:1/block"' in helper_text
        has_b = 'spl_b="0:0:0:2/block"' in helper_text
        has_emmc_fallback = "mmcblk0boot" in helper_text
        active_service = (
            "service create_splloader_dual_slot_byname_path " in init
            and "start create_splloader_dual_slot_byname_path" in init
        )
        if has_a and has_b and not has_emmc_fallback and active_service:
            issues.append(("PASS", "Helper SPL stock memakai alamat sysfs UFS A/B, fallback eMMC dinonaktifkan, dan service init tetap terpasang."))
        else:
            issues.append(("REVIEW", "Helper SPL ada, tetapi pasangan sysfs UFS, fallback eMMC, atau service init perlu diperiksa."))

    stock = {}
    if analysis_path and analysis_path.is_file():
        stock = json.loads(analysis_path.read_text(encoding="utf-8")).get("vendor_boot", {})
    fragments = stock.get("ramdisk_entries", [])
    has_recovery = any(item.get("type") == 2 for item in fragments)
    if fragments:
        summary = ", ".join(f"{item.get('type_name')}({item.get('size')} bytes)" for item in fragments)
        issues.append(("INFO", f"Stock vendor_boot memiliki {len(fragments)} fragment: {summary}."))
    if fragments and not has_recovery:
        issues.append(("WARN", "Stock vendor_boot tidak memiliki fragment RECOVERY; mekanisme pemilihan ramdisk recovery oleh bootloader belum terbukti."))

    no_recovery = (assignment(board, "TARGET_NO_RECOVERY") or "").lower() == "true"
    recovery_size = assignment(board, "BOARD_RECOVERYIMAGE_PARTITION_SIZE")
    if no_recovery and recovery_size:
        issues.append(("REVIEW", f"TARGET_NO_RECOVERY=true tetapi BOARD_RECOVERYIMAGE_PARTITION_SIZE={recovery_size} masih diisi; hapus nilai template partisi recovery fisik."))
    elif no_recovery and not recovery_size:
        issues.append(("PASS", "TARGET_NO_RECOVERY=true dan tidak ada ukuran partisi recovery fisik di BoardConfig."))
    include_recovery = (assignment(board, "BOARD_INCLUDE_RECOVERY_RAMDISK_IN_VENDOR_BOOT") or "").lower() == "true"
    move_resources = (assignment(board, "BOARD_MOVE_RECOVERY_RESOURCES_TO_VENDOR_BOOT") or "").lower() == "true"
    if include_recovery and move_resources:
        issues.append(("PASS", "BoardConfig mengaktifkan penyertaan recovery ramdisk dan pemindahan resource ke vendor_boot (konfigurasi saja; belum membuktikan bootloader memilihnya)."))
    else:
        issues.append(("REVIEW", "Konfigurasi BoardConfig belum menunjukkan kedua flag vendor_boot recovery aktif."))

    stock_size = stock.get("size")
    configured = assignment(board, "BOARD_VENDOR_BOOTIMAGE_PARTITION_SIZE")
    if stock_size and configured:
        try:
            if int(configured, 0) == int(stock_size):
                issues.append(("PASS", f"Ukuran vendor_boot di BoardConfig cocok dengan image stock ({stock_size} byte)."))
            else:
                issues.append(("ERROR", f"Ukuran vendor_boot BoardConfig ({configured}) tidak cocok dengan image stock ({stock_size})."))
        except ValueError:
            issues.append(("REVIEW", f"Nilai BOARD_VENDOR_BOOTIMAGE_PARTITION_SIZE tidak terbaca: {configured}"))

    return {
        "tree": str(tree), "required_missing": missing, "dtb": dtb,
        "modules": {"count": len(modules), "signed_trailer_count": signed_modules, "vermagic": dict(vermagic_counts),
                    "load_recovery_count": len(loads), "missing_load_entries": missing_loads, "bad_elf": bad_elf},
        "vendor_boot": {"size": stock_size, "ramdisk_entries": fragments, "has_recovery_fragment": has_recovery},
        "issues": issues, "has_errors": any(level == "ERROR" for level, _ in issues)
    }

def render(result):
    dtb = result["dtb"]
    if dtb.get("valid") and dtb.get("entries"):
        dtb_label = f"{dtb['format']} ({dtb['size']} bytes; {len(dtb['entries'])} embedded FDT)"
    elif dtb.get("valid"):
        dtb_label = f"{dtb['format']} ({dtb['size']} bytes)"
    else:
        dtb_label = dtb.get("error", "tidak tersedia")
    lines = [
        "# Generated device-tree audit — ADVAN Sketsa 3", "",
        "Read-only static audit. This does not certify a bootable recovery or approve device installation.", "",
        f"- Tree: {result['tree']}", f"- Prebuilt DTB: {dtb_label}",
        f"- Kernel modules: {result['modules']['count']}",
        f"- Recovery module-load entries: {result['modules']['load_recovery_count']}",
        f"- Stock vendor_boot RECOVERY fragment: {result['vendor_boot']['has_recovery_fragment']}", "",
        "## Findings", ""
    ]
    lines.extend([f"- **{level}** — {message}" for level, message in result["issues"]] or ["No findings recorded."])
    lines += [
        "", "## Not yet validated", "",
        "- Exact block-device names and slot-aware mapping for every fstab entry.",
        "- Bootloader behavior for recovery-ramdisk selection and vendor_boot packaging.",
        "- OrangeFox source compatibility, full compilation, and output image layout.",
        "- Runtime GUI, touch, decryption, USB, and mount behavior.",
        "", "No files on the tablet are changed by this audit."
    ]
    return "\n".join(lines) + "\n"

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tree", required=True, type=pathlib.Path)
    parser.add_argument("--analysis", type=pathlib.Path)
    parser.add_argument("--expected-kernel-version", default="")
    parser.add_argument("--report", required=True, type=pathlib.Path)
    args = parser.parse_args()
    result = audit_tree(args.tree, args.analysis, args.expected_kernel_version or None)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(render(result), encoding="utf-8")
    print(render(result))
    return 1 if result["has_errors"] else 0

if __name__ == "__main__":
    raise SystemExit(main())
