import importlib.util
import json
import pathlib
import struct
import sys
import tempfile
import unittest
from unittest import mock

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "analyze_stock.py"
SPEC = importlib.util.spec_from_file_location("analyze_stock", SCRIPT)
analyzer = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(analyzer)


def make_fdt():
    blob = bytearray(40)
    blob[:4] = bytes.fromhex("d00dfeed")
    struct.pack_into(">I", blob, 4, 40)
    struct.pack_into(">I", blob, 20, 17)
    return bytes(blob)


def make_boot():
    blob = bytearray(64)
    blob[:8] = b"ANDROID!"
    struct.pack_into("<I", blob, 8, 1)
    struct.pack_into("<I", blob, 12, 1)
    struct.pack_into("<I", blob, 40, 4)
    return bytes(blob)


def make_vendor_boot(ramdisk_offset=0):
    page = 4096
    ramdisk = b"0123456789ABCDEF"
    dtb = make_fdt()
    dtb_offset = page + analyzer.align(len(ramdisk), page)
    table_offset = dtb_offset + analyzer.align(len(dtb), page)
    table_size = 108
    blob = bytearray(table_offset + table_size)
    blob[:8] = b"VNDRBOOT"
    struct.pack_into("<I", blob, 8, 4)
    struct.pack_into("<I", blob, 12, page)
    struct.pack_into("<I", blob, 24, len(ramdisk))
    struct.pack_into("<I", blob, 2100, len(dtb))
    struct.pack_into("<I", blob, 2112, table_size)
    struct.pack_into("<I", blob, 2116, 1)
    struct.pack_into("<I", blob, 2120, table_size)
    blob[page:page + len(ramdisk)] = ramdisk
    blob[dtb_offset:dtb_offset + len(dtb)] = dtb
    struct.pack_into("<III", blob, table_offset, len(ramdisk), ramdisk_offset, 1)
    return bytes(blob), ramdisk


class AnalyzerTests(unittest.TestCase):
    def test_align(self):
        self.assertEqual(analyzer.align(4096, 4096), 4096)
        self.assertEqual(analyzer.align(4097, 4096), 8192)

    def test_fdt_at_and_scan(self):
        fdt = make_fdt()
        parsed = analyzer.fdt_at(b"prefix" + fdt, 6, "fixture")
        self.assertEqual(parsed["size"], 40)
        self.assertEqual(parsed["version"], 17)
        self.assertEqual(len(analyzer.scan_fdt(b"x" + fdt + b"padding" + fdt, "fixture")), 2)

    def test_fdt_rejects_bad_magic(self):
        with self.assertRaises(ValueError):
            analyzer.fdt_at(b"not a device tree" + bytes(40), 0, "bad fixture")

    def test_github_url_validation(self):
        analyzer.check_url("https://github.com/example/project/releases/download/v1/boot.img")
        with self.assertRaises(ValueError):
            analyzer.check_url("http://github.com/example/boot.img")
        with self.assertRaises(ValueError):
            analyzer.check_url("https://example.invalid/boot.img")

    def run_pipeline_fixture(self, vendor_offset=0):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = pathlib.Path(temp.name)
        stock_dir = root / "stock"
        out_dir = root / "analysis"
        stock_dir.mkdir()
        out_dir.mkdir()
        boot_path = stock_dir / "boot.img"
        vendor_path = stock_dir / "vendor_boot.img"
        boot_path.write_bytes(make_boot())
        vendor_bytes, ramdisk_payload = make_vendor_boot(vendor_offset)
        vendor_path.write_bytes(vendor_bytes)
        analyzer.STOCK = stock_dir
        analyzer.OUT = out_dir
        args = [
            "analyze_stock.py",
            "--boot-url", "https://github.com/fixture/boot.img",
            "--vendor-boot-url", "https://github.com/fixture/vendor_boot.img",
        ]
        with mock.patch.object(analyzer.sys, "argv", args), mock.patch.object(
            analyzer, "download", side_effect=[boot_path, vendor_path, None]
        ):
            if vendor_offset:
                with self.assertRaises(ValueError):
                    analyzer.main()
                return None, None, out_dir
            analyzer.main()
        return json.loads((out_dir / "stock-analysis.json").read_text()), ramdisk_payload, out_dir

    def test_vendor_boot_v4_extracts_embedded_dtb_and_ramdisk_fragment(self):
        report, expected_fragment, out_dir = self.run_pipeline_fixture()
        self.assertEqual(report["vendor_boot"]["embedded_dtb"]["offset"], 8192)
        self.assertFalse(report["vendor_boot"]["has_recovery_fragment"])
        entry = report["vendor_boot"]["ramdisk_entries"][0]
        self.assertEqual(entry["type_name"], "PLATFORM")
        fragment = pathlib.Path(entry["path"])
        self.assertTrue(fragment.is_file())
        self.assertEqual(fragment.read_bytes(), expected_fragment)
        self.assertTrue((out_dir / "vendor_boot_embedded.dtb").is_file())

    def test_vendor_boot_rejects_fragment_outside_ramdisk(self):
        self.run_pipeline_fixture(vendor_offset=32)


if __name__ == "__main__":
    unittest.main(verbosity=2)
