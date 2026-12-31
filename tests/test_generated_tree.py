import importlib.util
import pathlib
import struct
import tempfile
import unittest

SCRIPTS = pathlib.Path(__file__).resolve().parents[1] / "scripts"

def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / filename)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    return module

adapt = load("adapt_generated_tree", "adapt_generated_tree.py")
audit = load("audit_generated_tree", "audit_generated_tree.py")

def make_dtb_table():
    fdt = bytearray(40)
    fdt[:4] = bytes.fromhex("d00dfeed")
    struct.pack_into(">I", fdt, 4, 40)
    struct.pack_into(">I", fdt, 20, 17)
    return (struct.pack(">8I", audit.DTBO_MAGIC, 104, 32, 32, 1, 32, 2048, 0)
            + struct.pack(">8I", 40, 64, 0, 0, 0, 0, 0, 0) + fdt)

class GeneratedTreeTests(unittest.TestCase):
    def make_tree(self, root):
        tree = root / "tree"
        (tree / "recovery/root/system/etc").mkdir(parents=True)
        (tree / "recovery/root/lib/modules").mkdir(parents=True)
        (tree / "prebuilt").mkdir()
        (tree / "BoardConfig.mk").write_text("BOARD_VENDOR_BOOTIMAGE_PARTITION_SIZE := 104857600\nTARGET_NO_RECOVERY := true\nBOARD_RECOVERYIMAGE_PARTITION_SIZE := 104857600\nBOARD_INCLUDE_RECOVERY_RAMDISK_IN_VENDOR_BOOT := true\nBOARD_MOVE_RECOVERY_RESOURCES_TO_VENDOR_BOOT := true\n")
        for name in ("AndroidProducts.mk", "device.mk", "twrp_sketsa3.mk"):
            (tree / name).write_text("test\n")
        (tree / "recovery/root/system/etc/twrp.fstab").write_text(
            "/spl emmc /dev/block/mmcblk0boot0 flags=display=spl\n/data f2fs /dev/block/by-name/userdata defaults\n")
        (tree / "recovery/root/system/etc/recovery.fstab").write_text(
            "/dev/block/mmcblk0boot1 /spl_bk emmc defaults\n/dev/block/by-name/userdata /data f2fs defaults\n")
        (tree / "recovery/root/init.recovery.common.rc").write_text(
            "service create_splloader_dual_slot_byname_path /system/bin/create_splloader_dual_slot_byname_path.sh\n"
            "    user root\n    oneshot\n\non init\n"
            "    start create_splloader_dual_slot_byname_path\n"
            "    write /sys/block/mmcblk0boot0/force_ro 0\n\non boot\n")
        module = (b"\x7fELF" + bytes([2]) + bytes(13) + struct.pack("<H", 183) + bytes(40)
                  + b"vermagic=5.4.210 SMP preempt mod_unload modversions aarch64\x00"
                  + b"~Module signature appended~\n")
        (tree / "recovery/root/lib/modules/a.ko").write_bytes(module)
        (tree / "recovery/root/lib/modules/modules.load.recovery").write_text("a.ko\n")
        (tree / "prebuilt/dtb.img").write_bytes(make_dtb_table())
        return tree

    def analysis(self, root):
        path = root / "stock-analysis.json"
        path.write_text('{"vendor_boot":{"size":104857600,"ramdisk_entries":[{"type":1,"type_name":"PLATFORM","size":32}]}}')
        return path

    def test_ufs_cleanup_is_narrow_and_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            tree = self.make_tree(root)
            backups, report = root / "backup", root / "patches.md"
            first = adapt.apply(tree, backups, report)
            self.assertEqual(first["twrp_fstab_lines_removed"], 1)
            self.assertEqual(first["recovery_fstab_lines_removed"], 1)
            self.assertEqual(first["force_ro_commands_disabled"], 1)
            self.assertEqual(first["physical_recovery_partition_size_removed"], 1)
            self.assertNotIn("BOARD_RECOVERYIMAGE_PARTITION_SIZE", (tree / "BoardConfig.mk").read_text())
            self.assertTrue((backups / "BoardConfig.mk.orig").is_file())
            self.assertEqual(first["missing_spl_service_lines_removed"], 5)
            self.assertTrue((backups / "twrp.fstab.orig").is_file())
            self.assertNotIn("mmcblk0boot", (tree / "recovery/root/system/etc/twrp.fstab").read_text())
            init = (tree / "recovery/root/init.recovery.common.rc").read_text()
            self.assertNotIn("start create_splloader", init)
            self.assertIn("# Disabled:", init)
            self.assertEqual(sum(adapt.apply(tree, backups, report).values()), 0)


    def test_stock_ufs_spl_helper_is_copied_and_eMMC_fallback_is_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            tree = self.make_tree(root)
            stock = root / "stock-vendor-ramdisk"
            helper = stock / "system/bin/create_splloader_dual_slot_byname_path.sh"
            helper.parent.mkdir(parents=True)
            helper.write_text(
                '#!/system/bin/sh\n'
                'spl_a="0:0:0:1/block"\n'
                'spl_b="0:0:0:2/block"\n'
                'if [ -e /sys/class/block/sda ]; then\n'
                '  echo ufs\n'
                '  else\n'
                '    ln -s /dev/block/mmcblk0boot0 /dev/block/by-name/spl_a\n'
                '    ln -s /dev/block/mmcblk0boot1 /dev/block/by-name/spl_b\n'
                '  fi\n'
            )
            summary = adapt.apply(tree, root / "backup", root / "patches.md", stock)
            installed = tree / "recovery/root/system/bin/create_splloader_dual_slot_byname_path.sh"
            content = installed.read_text()
            init = (tree / "recovery/root/init.recovery.common.rc").read_text()
            self.assertEqual(summary["stock_spl_helper_copied"], 1)
            self.assertEqual(summary["eMMC_fallback_disabled_in_spl_helper"], 1)
            self.assertIn('spl_a="0:0:0:1/block"', content)
            self.assertIn('spl_b="0:0:0:2/block"', content)
            self.assertNotIn("mmcblk0boot", content)
            self.assertIn("start create_splloader_dual_slot_byname_path", init)
            self.assertTrue((root / "backup/create_splloader.stock.orig").is_file())
            self.assertNotIn("BOARD_RECOVERYIMAGE_PARTITION_SIZE", (tree / "BoardConfig.mk").read_text())
            self.assertEqual(sum(adapt.apply(tree, root / "backup", root / "patches.md", stock).values()), 0)

    def test_audit_flags_unadapted_eMMC_boot_luns(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            tree = self.make_tree(root)
            result = audit.audit_tree(tree, self.analysis(root), "5.4.210")
            self.assertTrue(any(level == "WARN" and "mmcblk0boot" in msg for level, msg in result["issues"]))

    def test_audit_passes_structure_but_warns_recovery_fragment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            tree = self.make_tree(root)
            adapt.apply(tree, root / "backup", root / "patches.md")
            result = audit.audit_tree(tree, self.analysis(root), "5.4.210")
            self.assertFalse(result["has_errors"])
            self.assertTrue(result["dtb"]["valid"])
            self.assertEqual(result["modules"]["count"], 1)
            self.assertEqual(result["modules"]["signed_trailer_count"], 1)
            self.assertTrue(any(level == "PASS" and "trailer tanda tangan" in msg for level, msg in result["issues"]))
            self.assertFalse(result["vendor_boot"]["has_recovery_fragment"])
            self.assertTrue(any(level == "PASS" and "tidak ada ukuran partisi recovery fisik" in msg for level, msg in result["issues"]))
            self.assertTrue(any(level == "PASS" and "recovery ramdisk" in msg for level, msg in result["issues"]))
            self.assertTrue(any(level == "WARN" and "RECOVERY" in msg for level, msg in result["issues"]))

if __name__ == "__main__":
    unittest.main(verbosity=2)
