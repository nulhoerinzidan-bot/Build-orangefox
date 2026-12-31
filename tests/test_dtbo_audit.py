import importlib.util
import pathlib
import struct
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "audit_dtbo_overlays.py"
SPEC = importlib.util.spec_from_file_location("audit_dtbo_overlays", SCRIPT)
mod = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(mod)

def make_fdt():
    strings = b"compatible\0model\0"
    offsets = {"compatible": 0, "model": len(b"compatible\0")}
    def word(v):
        return struct.pack(">I", v)
    def node(name):
        raw = name.encode() + b"\0"
        return word(1) + raw + bytes(mod.align4(len(raw)) - len(raw))
    def prop(name, value):
        raw = word(len(value)) + word(offsets[name]) + value
        return word(3) + raw + bytes(mod.align4(len(raw)) - len(raw))
    st = bytearray()
    st += node("")
    st += prop("compatible", b"sprd,ums9230-1h10\0")
    st += prop("model", b"ADVAN Sketsa 3\0")
    st += node("touchscreen_elan@10")
    st += prop("compatible", b"elan,ektf\0")
    st += word(2)
    st += node("lcd_jd9365da_jt_boe_mipi_hd")
    st += word(2)
    st += word(2)
    st += word(9)
    off_struct = 56
    off_strings = off_struct + len(st)
    header = struct.pack(">10I", mod.FDT_MAGIC, off_strings + len(strings),
                         off_struct, off_strings, 40, 17, 16, 0,
                         len(strings), len(st))
    return header + bytes(16) + bytes(st) + strings

class DtboAuditTests(unittest.TestCase):
    def test_parse_board_touch_and_panel(self):
        parsed = mod.parse_fdt(make_fdt())
        self.assertEqual(parsed["root_compatible"], ["sprd,ums9230-1h10"])
        self.assertTrue(any("elan,ektf" in n["compatible"] for n in parsed["nodes"]))
        self.assertTrue(any("jd9365" in n["name"] for n in parsed["nodes"]))

    def test_audit_finds_expected_overlay(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / "dtbo_overlay_0001_id00001100.dtb").write_bytes(make_fdt())
            result = mod.audit(root, 1, "sprd,ums9230-1h10", "elan,ektf", "jd9365")
            self.assertEqual(result["overlay_count"], 1)
            self.assertTrue(any(level == "PASS" and "Overlay index 1" in msg for level, msg in result["findings"]))

    def test_missing_optional_dtbo_is_not_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = mod.audit(pathlib.Path(tmp), 1, "sprd,ums9230-1h10", "elan,ektf", "jd9365")
            self.assertEqual(result["overlay_count"], 0)
            self.assertEqual(result["findings"][0][0], "INFO")

if __name__ == "__main__":
    unittest.main(verbosity=2)
