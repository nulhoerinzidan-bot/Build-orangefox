#!/usr/bin/env python3
"""Download and inspect ADVAN Sketsa 3 boot/vendor_boot and extract DTB containers."""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import struct
import sys
import urllib.parse
import urllib.request

ROOT = pathlib.Path("work")
STOCK = ROOT / "stock"
OUT = ROOT / "analysis"
STOCK.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)

ALLOWED_HOSTS = {
    "github.com",
    "www.github.com",
    "raw.githubusercontent.com",
    "githubusercontent.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
}
MAX_DOWNLOAD_BYTES = 2 * 1024**3
FDT_MAGIC = bytes.fromhex("d00dfeed")
DTBO_MAGIC = 0xD7B7AB1E
MAX_DTB_ENTRIES = 4096
MAX_DTB_SIZE = 64 * 1024 * 1024


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def check_url(url: str) -> None:
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    allowed = any(host == item or host.endswith("." + item) for item in ALLOWED_HOSTS)
    if parsed.scheme != "https" or not allowed:
        raise ValueError("URL harus HTTPS dan berasal dari GitHub/GitHub Releases.")


def download(url: str, dest: pathlib.Path, required: bool) -> pathlib.Path | None:
    if not url:
        if required:
            raise ValueError(f"URL wajib belum diisi: {dest.name}")
        print(f"Input opsional dilewati: {dest.name}")
        return None

    check_url(url)
    opener = urllib.request.build_opener(SafeRedirect())
    request = urllib.request.Request(
        url, headers={"User-Agent": "Build-orangefox-Actions/1.0"}
    )
    digest = hashlib.sha256()
    total = 0
    with opener.open(request, timeout=60) as response, dest.open("wb") as output:
        check_url(response.geturl())
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_DOWNLOAD_BYTES:
                raise ValueError(f"{dest.name} melewati batas unduhan 2 GiB.")
            output.write(chunk)
            digest.update(chunk)

    if total == 0:
        raise ValueError(f"File kosong: {dest.name}")
    print(f"{dest.name}: {total:,} bytes SHA256={digest.hexdigest()}")
    return dest


def u32le(data: bytes, offset: int) -> int:
    if offset < 0 or offset + 4 > len(data):
        raise ValueError(f"Offset header di luar file: {offset}")
    return struct.unpack_from("<I", data, offset)[0]


def align(value: int, alignment: int) -> int:
    if alignment <= 0:
        raise ValueError("Alignment tidak valid")
    return (value + alignment - 1) // alignment * alignment


def fdt_at(data: bytes, offset: int, label: str) -> dict:
    if offset < 0 or offset + 40 > len(data) or data[offset:offset + 4] != FDT_MAGIC:
        raise ValueError(f"{label}: magic FDT tidak ditemukan")
    total_size = struct.unpack_from(">I", data, offset + 4)[0]
    version = struct.unpack_from(">I", data, offset + 20)[0]
    if total_size < 40 or offset + total_size > len(data):
        raise ValueError(f"{label}: ukuran FDT tidak valid")
    return {
        "offset": offset,
        "size": total_size,
        "version": version,
        "blob": data[offset:offset + total_size],
    }


def _write_fdt(blob: bytes, out_dir: pathlib.Path, filename: str, label: str) -> dict:
    parsed = fdt_at(blob, 0, label)
    if parsed["size"] > len(blob):
        raise ValueError(f"{label}: FDT melebihi ukuran entry")
    path = out_dir / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(parsed["blob"])
    return {
        "file": str(path),
        "size": parsed["size"],
        "version": parsed["version"],
    }


def extract_android_dtbo(data: bytes, label: str, out_dir: pathlib.Path, prefix: str) -> list:
    """Extract the standard big-endian Android dt_table_header + dt_table_entry format."""
    if len(data) < 32 or struct.unpack_from(">I", data, 0)[0] != DTBO_MAGIC:
        raise ValueError(f"{label}: magic Android DTBO tidak ditemukan")

    (
        _magic,
        total_size,
        header_size,
        entry_size,
        entry_count,
        entries_offset,
        page_size,
        version,
    ) = struct.unpack_from(">8I", data, 0)

    if total_size < 32 or total_size > len(data):
        raise ValueError(f"{label}: total_size DTBO tidak valid")
    if header_size < 32 or entry_size < 32:
        raise ValueError(f"{label}: ukuran header/entry DTBO tidak valid")
    if entry_count < 1 or entry_count > MAX_DTB_ENTRIES:
        raise ValueError(f"{label}: jumlah entry DTBO tidak valid ({entry_count})")
    entries_end = entries_offset + entry_count * entry_size
    if entries_offset < header_size or entries_end > total_size:
        raise ValueError(f"{label}: tabel entry DTBO berada di luar batas")

    results = []
    for index in range(entry_count):
        entry_offset = entries_offset + index * entry_size
        dt_size, dt_offset, dt_id, dt_rev = struct.unpack_from(">4I", data, entry_offset)
        custom = struct.unpack_from(">4I", data, entry_offset + 16)
        if dt_size < 40 or dt_size > MAX_DTB_SIZE:
            raise ValueError(f"{label}: ukuran DTB entry {index} tidak valid")
        if dt_offset < entries_end or dt_offset + dt_size > total_size:
            raise ValueError(f"{label}: offset DTB entry {index} di luar batas")
        filename = f"{prefix}_{index:04d}_id{dt_id:08x}.dtb"
        saved = _write_fdt(
            data[dt_offset:dt_offset + dt_size],
            out_dir,
            filename,
            f"{label} entry {index}",
        )
        if saved["size"] != dt_size:
            raise ValueError(
                f"{label}: ukuran FDT entry {index} ({saved['size']}) "
                f"berbeda dari dt_size ({dt_size})"
            )
        results.append({
            "index": index,
            "id": dt_id,
            "revision": dt_rev,
            "custom": list(custom),
            "dt_offset": dt_offset,
            **saved,
        })

    return [{
        "format": "android-dtbo-table",
        "total_size": total_size,
        "header_size": header_size,
        "entry_size": entry_size,
        "entry_count": entry_count,
        "entries_offset": entries_offset,
        "page_size": page_size,
        "version": version,
        "entries": results,
    }]


def extract_sprd_container(data: bytes, label: str, out_dir: pathlib.Path, prefix: str) -> list:
    """Extract the Spreadtrum SPRD container: LE header and 20-byte entries."""
    if len(data) < 12 or data[:4] != b"SPRD":
        raise ValueError(f"{label}: magic SPRD tidak ditemukan")

    version, count = struct.unpack_from("<II", data, 4)
    if count < 1 or count > MAX_DTB_ENTRIES:
        raise ValueError(f"{label}: jumlah entry SPRD tidak valid ({count})")
    table_end = 12 + count * 20
    if table_end > len(data):
        raise ValueError(f"{label}: tabel SPRD terpotong")

    results = []
    for index in range(count):
        chipset, platform, revision, offset, size = struct.unpack_from(
            "<5I", data, 12 + index * 20
        )
        if size < 40 or size > MAX_DTB_SIZE or offset + size > len(data):
            raise ValueError(f"{label}: rentang DTB SPRD entry {index} tidak valid")
        filename = f"{prefix}_{index:04d}_chipset{chipset:08x}.dtb"
        saved = _write_fdt(
            data[offset:offset + size],
            out_dir,
            filename,
            f"{label} SPRD entry {index}",
        )
        if saved["size"] != size:
            raise ValueError(f"{label}: ukuran FDT SPRD entry {index} tidak cocok")
        results.append({
            "index": index,
            "chipset": chipset,
            "platform": platform,
            "revision": revision,
            "dt_offset": offset,
            **saved,
        })

    return [{
        "format": "sprd-container",
        "version": version,
        "entry_count": count,
        "entries": results,
    }]


def extract_dtb_payload(
    data: bytes, label: str, out_dir: pathlib.Path, prefix: str, strict: bool = False
) -> list:
    if data[:4] == FDT_MAGIC:
        filename = f"{prefix}_0000_raw_fdt.dtb"
        saved = _write_fdt(data, out_dir, filename, label)
        return [{"format": "raw-fdt", "entries": [{"index": 0, **saved}]}]

    if len(data) >= 4 and struct.unpack_from(">I", data, 0)[0] == DTBO_MAGIC:
        return extract_android_dtbo(data, label, out_dir, prefix)

    if data[:4] == b"SPRD":
        return extract_sprd_container(data, label, out_dir, prefix)

    message = f"{label}: format DTB tidak dikenali (magic {data[:4].hex()})"
    if strict:
        raise ValueError(message)
    print("PERINGATAN:", message)
    return []


def inspect_boot(data: bytes) -> dict:
    if len(data) < 44 or data[:8] != b"ANDROID!":
        raise ValueError("boot.img tidak memiliki header ANDROID! yang valid")
    return {
        "size": len(data),
        "kernel_size": u32le(data, 8),
        "ramdisk_size": u32le(data, 12),
        "header_version": u32le(data, 40),
    }


def inspect_vendor_boot(data: bytes, out_dir: pathlib.Path) -> tuple[dict, list]:
    if len(data) < 2128 or data[:8] != b"VNDRBOOT":
        raise ValueError("vendor_boot.img tidak memiliki header VNDRBOOT v3/v4 yang valid")

    version = u32le(data, 8)
    page_size = u32le(data, 12)
    ramdisk_size = u32le(data, 24)
    header_size = u32le(data, 2096)
    if page_size < 512 or page_size & (page_size - 1):
        raise ValueError("vendor_boot page_size tidak valid")
    if page_size + ramdisk_size > len(data):
        raise ValueError("Vendor ramdisk berada di luar ukuran vendor_boot")

    report = {
        "size": len(data),
        "header_version": version,
        "header_size": header_size,
        "page_size": page_size,
        "vendor_ramdisk_size": ramdisk_size,
    }
    embedded_entries = []

    if version >= 4:
        dtb_size = u32le(data, 2100)
        table_size = u32le(data, 2112)
        entry_count = u32le(data, 2116)
        entry_size = u32le(data, 2120)
        bootconfig_size = u32le(data, 2124)
        dtb_offset = page_size + align(ramdisk_size, page_size)
        table_offset = dtb_offset + align(dtb_size, page_size)

        report.update({
            "dtb_size": dtb_size,
            "dtb_offset": dtb_offset,
            "ramdisk_table_size": table_size,
            "ramdisk_entry_count": entry_count,
            "ramdisk_entry_size": entry_size,
            "bootconfig_size": bootconfig_size,
            "ramdisk_table_offset": table_offset,
        })

        if dtb_size:
            if dtb_offset + dtb_size > len(data):
                raise ValueError("Payload DTB di vendor_boot berada di luar file")
            embedded_entries = extract_dtb_payload(
                data[dtb_offset:dtb_offset + dtb_size],
                "DTB vendor_boot",
                out_dir,
                "vendor_boot_dtb",
                strict=True,
            )
            report["embedded_dtb"] = embedded_entries

        if entry_count > MAX_DTB_ENTRIES:
            raise ValueError("Jumlah vendor ramdisk table entry terlalu besar")
        if entry_count and entry_size < 108:
            raise ValueError("Ukuran vendor ramdisk table entry kurang dari 108 byte")
        if table_size < entry_count * entry_size:
            raise ValueError("Vendor ramdisk table_size tidak konsisten")
        if table_offset + table_size > len(data):
            raise ValueError("Vendor ramdisk table berada di luar ukuran vendor_boot")

        names = {0: "NONE", 1: "PLATFORM", 2: "RECOVERY", 3: "DLKM"}
        fragment_dir = out_dir / "vendor_ramdisk_fragments"
        fragment_dir.mkdir(parents=True, exist_ok=True)
        entries = []
        for index in range(entry_count):
            entry = data[
                table_offset + index * entry_size:
                table_offset + (index + 1) * entry_size
            ]
            fragment_size = int.from_bytes(entry[0:4], "little")
            fragment_offset = int.from_bytes(entry[4:8], "little")
            fragment_type = int.from_bytes(entry[8:12], "little")
            type_name = names.get(fragment_type, "UNKNOWN")
            fragment_name = entry[12:44].split(bytes([0]), 1)[0].decode(
                "ascii", "replace"
            )

            if fragment_offset + fragment_size > ramdisk_size:
                raise ValueError(
                    f"Vendor ramdisk fragment {index} berada di luar vendor_ramdisk_size"
                )

            item = {
                "index": index,
                "size": fragment_size,
                "offset": fragment_offset,
                "type": fragment_type,
                "type_name": type_name,
                "name": fragment_name,
            }
            if fragment_size:
                safe_name = re.sub(
                    r"[^a-zA-Z0-9_.-]+", "_", fragment_name
                ).strip("._") or "unnamed"
                path = fragment_dir / (
                    f"fragment_{index:02d}_{type_name.lower()}_{safe_name}.bin"
                )
                start = page_size + fragment_offset
                path.write_bytes(data[start:start + fragment_size])
                item["path"] = str(path)
            entries.append(item)

        report["ramdisk_entries"] = entries
        report["has_recovery_fragment"] = any(
            item["type"] == 2 for item in entries
        )
    else:
        report["note"] = (
            "Header < v4; v4 vendor ramdisk table parsing was not applied."
        )

    return report, embedded_entries


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--boot-url", required=True)
    parser.add_argument("--vendor-boot-url", required=True)
    parser.add_argument("--dtb-url", default="")
    parser.add_argument("--dtbo-url", default="")
    args = parser.parse_args()

    boot_path = download(args.boot_url, STOCK / "boot.img", True)
    vendor_path = download(args.vendor_boot_url, STOCK / "vendor_boot.img", True)
    separate_path = download(args.dtb_url, STOCK / "dtb.img", False)
    dtbo_path = download(args.dtbo_url, STOCK / "dtbo.img", False)

    boot_data = boot_path.read_bytes()
    vendor_data = vendor_path.read_bytes()
    report = {
        "device": "ADVAN Sketsa 3 / 1013 / ums9230_1h10",
        "boot": inspect_boot(boot_data),
        "vendor_boot": {},
        "embedded_dtb": [],
        "separate_dtb": [],
        "separate_dtbo": [],
    }
    report["vendor_boot"], report["embedded_dtb"] = inspect_vendor_boot(
        vendor_data, OUT
    )

    if separate_path:
        report["separate_dtb"] = extract_dtb_payload(
            separate_path.read_bytes(),
            "Partisi DTB terpisah",
            OUT,
            "separate_dtb",
            strict=False,
        )

    if dtbo_path:
        report["separate_dtbo"] = extract_dtb_payload(
            dtbo_path.read_bytes(),
            "Partisi DTBO overlay",
            OUT,
            "dtbo_overlay",
            strict=True,
        )

    if not report["embedded_dtb"] and not report["separate_dtb"]:
        report["warning"] = (
            "Tidak ditemukan DTB valid. Analisis DTB dilewati; "
            "input partisi DTB tetap opsional."
        )

    report_path = OUT / "stock-analysis.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print("Stock-image analysis selesai. Tidak ada flashing atau perubahan perangkat.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise
