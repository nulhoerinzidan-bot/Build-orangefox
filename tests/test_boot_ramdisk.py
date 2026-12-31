import gzip
import importlib.util
import pathlib
import struct
import tempfile
import unittest

SCRIPT=pathlib.Path(__file__).resolve().parents[1]/"scripts"/"extract_boot_ramdisk.py"
SPEC=importlib.util.spec_from_file_location("ramdisk_extract",SCRIPT)
mod=importlib.util.module_from_spec(SPEC); assert SPEC and SPEC.loader; SPEC.loader.exec_module(mod)

def entry(name,payload=b"",mode=0o100644):
 n=name.encode()+b"\0"
 fields=[1,mode,0,0,1,0,len(payload),0,0,0,0,len(n),0]
 record=b"070701"+b"".join(f"{x:08x}".encode() for x in fields)+n
 record+=bytes(mod.align4(len(record))-len(record)); record+=payload
 return record+bytes(mod.align4(len(record))-len(record))
def archive():
 return entry("init.rc",b"on init\n")+entry("etc/recovery.fstab",b"/data f2fs userdata\n")+entry("TRAILER!!!",b"",0)
def bootimage(raw):
 page=mod.PAGE; kernel=b"K"*5000; off=page+((len(kernel)+page-1)//page)*page
 image=bytearray(off+len(raw)); image[:8]=b"ANDROID!"
 struct.pack_into("<I",image,8,len(kernel)); struct.pack_into("<I",image,12,len(raw)); struct.pack_into("<I",image,40,4)
 image[page:page+len(kernel)]=kernel; image[off:]=raw
 return bytes(image)
class Tests(unittest.TestCase):
 def test_gzip_newc_extracts_files(self):
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d); b=root/"boot.img"; out=root/"out"; b.write_bytes(bootimage(gzip.compress(archive())))
   info=mod.inspect(b,out); self.assertTrue(info["extracted"]); self.assertEqual(info["compression"],"gzip")
   self.assertIn("init.rc",info["key_paths"]); self.assertEqual((out/"root/init.rc").read_bytes(),b"on init\n")
 def test_raw_cpio_detection(self): self.assertEqual(mod.detect(archive()),"cpio-newc")
 def test_path_traversal_rejected(self):
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d); b=root/"boot.img"; b.write_bytes(bootimage(gzip.compress(entry("../outside",b"x")+entry("TRAILER!!!",b"",0))))
   info=mod.inspect(b,root/"out"); self.assertFalse(info["extracted"]); self.assertIn("path traversal",info["error"])
 def test_boot_bounds_checked(self):
  with tempfile.TemporaryDirectory() as d:
   root=pathlib.Path(d); b=root/"boot.img"; b.write_bytes(bootimage(gzip.compress(archive()))[:-5])
   with self.assertRaises(ValueError): mod.inspect(b,root/"out")
if __name__=="__main__": unittest.main(verbosity=2)
