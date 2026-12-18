#!/usr/bin/env python3
"""Download and inspect stock Android images for the ADVAN Sketsa 3 CI pipeline."""
from __future__ import annotations
import argparse, hashlib, json, os, pathlib, struct, sys, urllib.parse, urllib.request

ROOT = pathlib.Path("work")
STOCK = ROOT / "stock"
OUT = ROOT / "analysis"
STOCK.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)
ALLOWED = {
    "github.com", "www.github.com", "raw.githubusercontent.com",
    "githubusercontent.com", "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
}
MAX_BYTES = 2 * 1024**3

class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def check_url(url: str) -> None:
    p = urllib.parse.urlparse(url)
    host = (p.hostname or "").lower()
    if p.scheme != "https" or not any(host == d or host.endswith("." + d) for d in ALLOWED):
        raise ValueError("URL harus HTTPS dan berasal dari GitHub/GitHub Releases.")

def download(url: str, dest: pathlib.Path, required: bool) -> pathlib.Path | None:
    if not url:
        if required: raise ValueError(f"URL wajib belum diisi: {dest.name}")
        print(f"Input opsional dilewati: {dest.name}")
        return None
    check_url(url)
    opener = urllib.request.build_opener(SafeRedirect())
    req = urllib.request.Request(url, headers={"User-Agent":"Build-orangefox-CI/1.0"})
    h = hashlib.sha256()
    total = 0
    with opener.open(req, timeout=60) as response, dest.open("wb") as f:
        check_url(response.geturl())
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk: break
            total += len(chunk)
            if total > MAX_BYTES: raise ValueError(f"{dest.name} melewati batas 2 GiB.")
            f.write(chunk); h.update(chunk)
    if total == 0: raise ValueError(f"File kosong: {dest.name}")
    print(f"{dest.name}: {total:,} bytes SHA256={h.hexdigest()}")
    return dest

def u32(data: bytes, off: int) -> int:
    if off < 0 or off + 4 > len(data): raise ValueError(f"Offset header di luar file: {off}")
    return struct.unpack_from("<I", data, off)[0]

def align(v: int, a: int) -> int:
    if a <= 0: raise ValueError("Alignment tidak valid")
    return (v + a - 1) // a * a

def fdt_at(data: bytes, off: int, label: str):
    if off < 0 or off + 40 > len(data) or data[off:off+4] != bytes.fromhex("d00dfeed"):
        raise ValueError(f"{label}: magic FDT tidak ditemukan")
    size = struct.unpack_from(">I", data, off+4)[0]
    version = struct.unpack_from(">I", data, off+20)[0]
    if size < 40 or off + size > len(data):
        raise ValueError(f"{label}: ukuran FDT tidak valid")
    return {"offset":off, "size":size, "version":version, "blob":data[off:off+size]}

def scan_fdt(data: bytes, label: str):
    found=[]; pos=0; magic=bytes.fromhex("d00dfeed")
    while True:
        pos=data.find(magic,pos)
        if pos < 0: break
        try:
            item=fdt_at(data,pos,label); found.append(item); pos += item["size"]
        except ValueError: pos += 4
    return found

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--boot-url", required=True)
    ap.add_argument("--vendor-boot-url", required=True)
    ap.add_argument("--dtb-url", default="")
    args=ap.parse_args()
    boot=download(args.boot_url, STOCK/"boot.img", True)
    vendor=download(args.vendor_boot_url, STOCK/"vendor_boot.img", True)
    separate=download(args.dtb_url, STOCK/"dtb.img", False)
    report={"device":"ADVAN Sketsa 3 / 1013 / ums9230_1h10","boot":{},"vendor_boot":{},"separate_dtb":[]}
    b=boot.read_bytes()
    if b[:8] != b"ANDROID!": raise ValueError("boot.img tidak memiliki magic ANDROID!")
    report["boot"]={"size":len(b),"kernel_size":u32(b,8),"ramdisk_size":u32(b,12),"header_version":u32(b,40)}
    v=vendor.read_bytes()
    if v[:8] != b"VNDRBOOT": raise ValueError("vendor_boot.img tidak memiliki magic VNDRBOOT")
    version,page,ramdisk=u32(v,8),u32(v,12),u32(v,24)
    if page < 512 or page & (page-1): raise ValueError("vendor_boot page_size tidak valid")
    vr={"size":len(v),"header_version":version,"page_size":page,"vendor_ramdisk_size":ramdisk}
    embedded=None
    if version >= 4:
        dtb_size=u32(v,2100); table_size=u32(v,2112); count=u32(v,2116); entry_size=u32(v,2120)
        dtb_off=page+align(ramdisk,page)
        vr.update({"dtb_size":dtb_size,"ramdisk_table_size":table_size,"ramdisk_entry_count":count,"ramdisk_entry_size":entry_size})
        if dtb_size:
            embedded=fdt_at(v,dtb_off,"DTB vendor_boot")
            (OUT/"vendor_boot_embedded.dtb").write_bytes(embedded["blob"])
            vr["embedded_dtb"]={k:embedded[k] for k in ("offset","size","version")}
        table_off=dtb_off+align(dtb_size,page)
        if entry_size < 108 or table_size < count*entry_size or table_off+table_size > len(v):
            raise ValueError("Vendor ramdisk table tidak konsisten atau di luar file")
        names={0:"NONE",1:"PLATFORM",2:"RECOVERY",3:"DLKM"}; entries=[]
        fragment_dir=OUT/"vendor_ramdisk_fragments"
        fragment_dir.mkdir(parents=True,exist_ok=True)
        if page+ramdisk > len(v):
            raise ValueError("Vendor ramdisk berada di luar ukuran vendor_boot")
        for i in range(count):
            e=v[table_off+i*entry_size:table_off+(i+1)*entry_size]
            frag_size=int.from_bytes(e[:4],"little")
            frag_off=int.from_bytes(e[4:8],"little")
            typ=int.from_bytes(e[8:12],"little")
            typ_name=names.get(typ,"UNKNOWN")
            frag_name=e[12:44].split(bytes([0]),1)[0].decode("ascii","replace")
            if frag_off+frag_size > ramdisk:
                raise ValueError(f"Fragment vendor ramdisk {i} berada di luar vendor_ramdisk_size")
            item={"index":i,"size":frag_size,"offset":frag_off,"type":typ,"type_name":typ_name,"name":frag_name}
            if frag_size:
                safe_name=re.sub(r"[^a-zA-Z0-9_.-]+","_",frag_name).strip("._") or "unnamed"
                fragment_path=fragment_dir/f"fragment_{i:02d}_{typ_name.lower()}_{safe_name}.bin"
                start=page+frag_off
                fragment_path.write_bytes(v[start:start+frag_size])
                item["path"]=str(fragment_path)
            entries.append(item)
        vr["ramdisk_entries"]=entries
        vr["has_recovery_fragment"]=any(e["type"]==2 for e in entries)
    else:
        vr["note"]="Header < v4; v4 embedded-DTB/table offsets were not applied."
    report["vendor_boot"]=vr
    if separate:
        for i,item in enumerate(scan_fdt(separate.read_bytes(),"DTB partition")):
            (OUT/f"separate_dtb_{i}.dtb").write_bytes(item["blob"])
            report["separate_dtb"].append({k:item[k] for k in ("offset","size","version")})
    if embedded is None and not report["separate_dtb"]:
        report["warning"]="No valid base DTB found. DTB analysis is skipped; input remains optional."
    (OUT/"stock-analysis.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report,indent=2))
    print("Stock-image analysis complete. This workflow does not flash or modify a device.")

if __name__=="__main__":
    try: main()
    except Exception as exc:
        print(f"ERROR: {exc}",file=sys.stderr); raise
