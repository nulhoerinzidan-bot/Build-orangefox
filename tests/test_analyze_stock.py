import importlib.util
import json
import pathlib
import struct
import tempfile
import unittest
from unittest import mock

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "analyze_stock.py"
SPEC = importlib.util.spec_from_file_location("analyze_stock", SCRIPT)
analyzer = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(analyzer)


def make_fdt(payload=b""):
    total_size = 40 + len(payload)
    blob = bytearray(total_size)
    blob[:4] = bytes.fromhex("d00dfeed")
    struct.pack_into(">I", blob, 4, total_size)
    struct.pack_into(">I", blob, 20, 17)
    blob[40:] = payload
    return bytes(blob)


def make_dtbo_table(blobs):
    header_size = 32
    entry_size = 32
    entries_offset = header_size
    entries_end = entries_offset + len(blobs) * entry_size
    data_offset = entries_end
    entries = bytearray()
    payload = bytearray()
    for index, (blob, dt_id) in enumerate(blobs):
        entries.extend(struct.pack(">8I", len(blob), data_offset, dt_id, 0, 0, 0, 0, 0))
        payload.extend(blob)
        data_offset += len(blob)
    total_size = data_offset
    header = struct.pack(
        ">8I",
        analyzer.DTBO_MAGIC,
        total_size,
        header_size,
        entry_size,
        len(blobs),
        entries_offset,
        2048,
        0,
    )
    return header + bytes(entries) + bytes(payload)


def make_vendor_boot(ramdisk_offset=0, dtb_payload=None):
    page = 4096
    ramdisk = b"0123456789ABCDEF"
    if dtb_payload is None:
        dtb_payload = make_dtbo_table([(make_fdt(b"sample"), 0)])
    dtb_offset = page + analyzer.align(len(ramdisk), page)
    table_offset = dtb_offset + analyzer.align(len(dtb_payload), page)
    table_size = 108
    blob = bytearray(table_offset + table_size)
    blob[:8] = b"VNDRBOOT"
    struct.pack_into("<I", blob, 8, 4)
    struct.pack_into("<I", blob, 12, page)
    struct.pack_into("<I", blob, 24, len(ramdisk))
    struct.pack_into("<I", blob, 2096, 2128)
    struct.pack_into("<I", blob, 2100, len(dtb_payload))
    struct.pack_into("<I", blob, 2112, table_size)
    struct.pack_into("<I", blob, 2116, 1)
    struct.pack_into("<I", blob, 2120, table_size)
    blob[page:page + len(ramdisk)] = ramdisk
    blob[dtb_offset:dtb_offset + len(dtb_payload)] = dtb_payload
    struct.pack_into("<III", blob, table_offset, len(ramdisk), ramdisk_offset, 1)
    return bytes(blob), ramdisk


class AnalyzerTests(unittest.TestCase):
    def test_align(self):
        self.assertEqual(analyzer.align(4096, 4096), 4096)
        self.assertEqual(analyzer.align(4097, 4096), 8192)

    def test_fdt_validation(self):
        fdt = make_fdt(b"node data")
        parsed = analyzer.fdt_at(b"prefix" + fdt, 6, "fixture")
        self.assertEqual(parsed["size"], len(fdt))
        self.assertEqual(parsed["version"], 17)
        with self.assertRaises(ValueError):
            analyzer.fdt_at(b"not-a-dtb" + bytes(40), 0, "bad fixture")

    def test_android_dtbo_table_extracts_multiple_fdt_blobs(self):
        first = make_fdt(b"first")
        second = make_fdt(b"second")
        table = make_dtbo_table([(first, 0x1100), (second, 0x1900)])
        with tempfile.TemporaryDirectory() as tmp:
            result = analyzer.extract_android_dtbo(
                table, "fixture", pathlib.Path(tmp), "overlay"
            )[0]
            self.assertEqual(result["entry_count"], 2)
            self.assertEqual(result["entries"][0]["id"], 0x1100)
            self.assertEqual(result["entries"][1]["id"], 0x1900)
            self.assertEqual(
                pathlib.Path(result["entries"][0]["file"]).read_bytes(), first
            )
            self.assertEqual(
                pathlib.Path(result["entries"][1]["file"]).read_bytes(), second
            )

    def test_sprd_container_extracts_fdt(self):
        fdt = make_fdt(b"sprd")
        offset = 32
        data = (
            b"SPRD"
            + struct.pack("<II", 1, 1)
            + struct.pack("<5I", 0x9230, 0x1100, 0, offset, len(fdt))
            + fdt
        )
        with tempfile.TemporaryDirectory() as tmp:
            result = analyzer.extract_sprd_container(
                data, "fixture", pathlib.Path(tmp), "base"
            )[0]
            self.assertEqual(result["entry_count"], 1)
            self.assertEqual(
                pathlib.Path(result["entries"][0]["file"]).read_bytes(), fdt
            )

    def test_github_url_validation(self):
        analyzer.check_url(
            "https://github.com/example/project/releases/download/v1/boot.img"
        )
        with self.assertRaises(ValueError):
            analyzer.check_url("http://github.com/example/boot.img")
        with self.assertRaises(ValueError):
            analyzer.check_url("https://example.invalid/boot.img")

    def test_vendor_boot_extracts_embedded_dtbo_and_ramdisk_fragment(self):
        vendor, expected_fragment = make_vendor_boot()
        with tempfile.TemporaryDirectory() as tmp:
            report, embedded = analyzer.inspect_vendor_boot(
                vendor, pathlib.Path(tmp)
            )
            self.assertEqual(report["dtb_size"], len(make_dtbo_table([(make_fdt(b"sample"), 0)])))
            self.assertEqual(embedded[0]["format"], "android-dtbo-table")
            self.assertEqual(embedded[0]["entry_count"], 1)
            entry = embedded[0]["entries"][0]
            self.assertEqual(entry["id"], 0)
            self.assertEqual(pathlib.Path(entry["file"]).read_bytes(), make_fdt(b"sample"))
            self.assertFalse(report["has_recovery_fragment"])
            fragment = pathlib.Path(report["ramdisk_entries"][0]["path"])
            self.assertTrue(fragment.is_file())
            self.assertEqual(fragment.read_bytes(), expected_fragment)

    def test_vendor_boot_rejects_fragment_outside_ramdisk(self):
        vendor, _ = make_vendor_boot(ramdisk_offset=32)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                analyzer.inspect_vendor_boot(vendor, pathlib.Path(tmp))


if __name__ == "__main__":
    unittest.main(verbosity=2)

INPUT_SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "prepare_firmware_inputs.py"
INPUT_SPEC = importlib.util.spec_from_file_location("prepare_firmware_inputs", INPUT_SCRIPT)
firmware_inputs = importlib.util.module_from_spec(INPUT_SPEC)
assert INPUT_SPEC and INPUT_SPEC.loader
INPUT_SPEC.loader.exec_module(firmware_inputs)


class TestFirmwareReleaseInputs(unittest.TestCase):
    def setUp(self):
        self.assets = [
            {
                "name": "boot.img",
                "browser_download_url": "https://github.com/example/project/releases/download/stock/boot.img",
            },
            {
                "name": "vendor_boot.img",
                "browser_download_url": "https://github.com/example/project/releases/download/stock/vendor_boot.img",
            },
        ]

    def test_release_assets_resolve_required_files(self):
        result = firmware_inputs.release_asset_urls({"release": {"assets": self.assets}})
        self.assertEqual(result["boot_url"], self.assets[0]["browser_download_url"])
        self.assertEqual(result["vendor_boot_url"], self.assets[1]["browser_download_url"])
        self.assertEqual(result["dtb_url"], "")
        self.assertEqual(result["dtbo_url"], "")

    def test_release_accepts_optional_separate_dtb(self):
        assets = self.assets + [{
            "name": "dtb.img",
            "browser_download_url": "https://github.com/example/project/releases/download/stock/dtb.img",
        }]
        result = firmware_inputs.release_asset_urls({"release": {"assets": assets}})
        self.assertTrue(result["dtb_url"].endswith("/dtb.img"))

    def test_release_accepts_optional_dtbo_overlay(self):
        assets = self.assets + [{
            "name": "dtbo.img",
            "browser_download_url": "https://github.com/example/project/releases/download/stock/dtbo.img",
        }]
        result = firmware_inputs.release_asset_urls({"release": {"assets": assets}})
        self.assertTrue(result["dtbo_url"].endswith("/dtbo.img"))

    def test_release_rejects_missing_required_asset(self):
        with self.assertRaisesRegex(ValueError, "vendor_boot.img"):
            firmware_inputs.release_asset_urls({"release": {"assets": self.assets[:1]}})

    def test_release_rejects_duplicate_asset_names(self):
        assets = self.assets + [dict(self.assets[0])]
        with self.assertRaisesRegex(ValueError, "duplikat"):
            firmware_inputs.release_asset_urls({"release": {"assets": assets}})

    def test_release_rejects_non_github_asset_url(self):
        assets = [dict(asset) for asset in self.assets]
        assets[0]["browser_download_url"] = "https://example.org/boot.img"
        with self.assertRaisesRegex(ValueError, "GitHub"):
            firmware_inputs.release_asset_urls({"release": {"assets": assets}})

    def test_url_rejects_newline_injection(self):
        with self.assertRaisesRegex(ValueError, "karakter"):
            firmware_inputs.validate_github_url(
                "boot.img", "https://github.com/user/repo/boot.img" + chr(10) + "other=value"
            )

    def test_manual_inputs_keep_dtb_optional(self):
        result = firmware_inputs.prepare_urls(
            "workflow_dispatch",
            "",
            {
                "BOOT_URL": self.assets[0]["browser_download_url"],
                "VENDOR_BOOT_URL": self.assets[1]["browser_download_url"],
                "DTB_URL": "",
                "DTBO_URL": "",
            },
        )
        self.assertEqual(result["dtb_url"], "")
        self.assertEqual(result["dtbo_url"], "")

    def test_release_event_requires_release_payload(self):
        with self.assertRaisesRegex(ValueError, "objek release"):
            firmware_inputs.release_asset_urls({"action": "published"})

    def test_push_event_uses_latest_release_assets(self):
        expected = {
            "boot_url": self.assets[0]["browser_download_url"],
            "vendor_boot_url": self.assets[1]["browser_download_url"],
            "dtb_url": "",
            "dtbo_url": "",
        }
        with mock.patch.object(firmware_inputs, "latest_release_asset_urls", return_value=expected) as resolver:
            result = firmware_inputs.prepare_urls(
                "push", "", {"GITHUB_REPOSITORY": "example/project", "GITHUB_TOKEN": "test-token"}
            )
        resolver.assert_called_once()
        self.assertEqual(result, expected)


if __name__ == "__main__":
    unittest.main()
