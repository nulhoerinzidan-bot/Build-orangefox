import importlib.util
import pathlib
import tempfile
import unittest
import sys

SCRIPT=pathlib.Path(__file__).resolve().parents[1]/"scripts"/"extract_vendor_ramdisk.py"
sys.path.insert(0,str(SCRIPT.parent))
SPEC=importlib.util.spec_from_file_location("vendor_ramdisk_extract",SCRIPT)
mod=importlib.util.module_from_spec(SPEC); assert SPEC and SPEC.loader; SPEC.loader.exec_module(mod)

def cpio_entry(name,payload=b"",mode=0o100644):
    n=name.encode()+b"\0"; values=[1,mode,0,0,1,0,len(payload),0,0,0,0,len(n),0]
    record=b"070701"+b"".join(f"{x:08x}".encode() for x in values)+n
    record+=bytes(mod.cpio.align4(len(record))-len(record)); record+=payload
    return record+bytes(mod.cpio.align4(len(record))-len(record))
class VendorRamdiskTests(unittest.TestCase):
    def test_raw_platform_cpio_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d); source=root/"fragment.bin"; out=root/"out"
            source.write_bytes(cpio_entry("init.rc",b"on init\n")+cpio_entry("fstab.ums9230",b"/data f2fs userdata\n")+cpio_entry("TRAILER!!!",b"",0))
            result=mod.inspect(source,out)
            self.assertTrue(result["extracted"])
            self.assertIn("init.rc",result["key_paths"])
            self.assertIn("fstab.ums9230",result["key_paths"])
            self.assertEqual((out/"root/init.rc").read_bytes(),b"on init\n")
    def test_traversal_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d); source=root/"fragment.bin"
            source.write_bytes(cpio_entry("../outside",b"x")+cpio_entry("TRAILER!!!",b"",0))
            result=mod.inspect(source,root/"out")
            self.assertFalse(result["extracted"])
            self.assertIn("path traversal",result["error"])
if __name__=="__main__": unittest.main(verbosity=2)
