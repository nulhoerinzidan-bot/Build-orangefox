import importlib.util, pathlib, tempfile, unittest
SCRIPT=pathlib.Path(__file__).resolve().parents[1]/"scripts"/"audit_partition_map.py"
SPEC=importlib.util.spec_from_file_location("audit_partition_map",SCRIPT)
mod=importlib.util.module_from_spec(SPEC); assert SPEC and SPEC.loader; SPEC.loader.exec_module(mod)

class PartitionAuditTests(unittest.TestCase):
    def test_slotselect_and_exact_names(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d); xml=root/"partitions.xml"
            xml.write_text("<Partitions><Partition id='boot_a'/><Partition id='boot_b'/><Partition id='userdata'/></Partitions>")
            fstab=root/"recovery.fstab"; fstab.write_text("/boot emmc /dev/block/by-name/boot defaults slotselect\n/data f2fs /dev/block/by-name/userdata defaults\n/bogus emmc /dev/block/by-name/ghost defaults\n")
            twrp=root/"twrp.fstab"; twrp.write_text("/boot emmc /dev/block/by-name/boot flags=slotselect\n")
            result=mod.audit(xml,[fstab,twrp])
            self.assertEqual(result["pass_count"],3); self.assertEqual(result["review_count"],1)
            self.assertTrue(any("ghost" in text for _level,text in result["findings"]))
    def test_super_backed_logical_partition_is_info_not_missing(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d)
            xml=root/"p.xml"; xml.write_text("<Partitions><Partition id='super'/></Partitions>")
            fstab=root/"f"; fstab.write_text("/system erofs /dev/block/by-name/system ro,slotselect\n")
            result=mod.audit(xml,[fstab])
            self.assertEqual(result["review_count"],0)
            self.assertEqual(result["info_count"],1)
            self.assertIn("logical partition",result["findings"][0][1])

    def test_first_stage_fstab_logical_source_is_info(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d)
            xml=root/"p.xml"; xml.write_text("<Partitions><Partition id='super'/></Partitions>")
            fstab=root/"fstab.ums9230_1h10"
            fstab.write_text("vendor /vendor erofs ro wait,logical,first_stage_mount,slotselect\\n")
            result=mod.audit(xml,[fstab])
            self.assertEqual(result["review_count"],0)
            self.assertEqual(result["info_count"],1)
            self.assertEqual(result["rows"][0]["name"],"vendor")
    def test_unslotted_pair_needs_review(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d); xml=root/"p.xml"; xml.write_text("<Partitions><Partition id='nv_a'/><Partition id='nv_b'/></Partitions>")
            fstab=root/"f"; fstab.write_text("/nv emmc /dev/block/by-name/nv defaults\n")
            result=mod.audit(xml,[fstab])
            self.assertEqual(result["review_count"],1); self.assertIn("slotselect",result["findings"][0][1])
if __name__=="__main__": unittest.main(verbosity=2)
