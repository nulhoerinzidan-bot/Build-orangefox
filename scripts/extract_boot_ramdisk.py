#!/usr/bin/env python3
"""Safe, read-only extraction of an Android boot v3/v4 ramdisk containing newc CPIO."""
from __future__ import annotations
import argparse, bz2, gzip, json, lzma, pathlib, re, shutil, stat, struct, subprocess

PAGE=4096
MAX_TOTAL=512*1024*1024
MAX_ENTRIES=50000
MAX_FILE=128*1024*1024
CPIO=(b"070701",b"070702")
MAGICS={
 b"\x1f\x8b":"gzip", b"\xfd7zXZ\x00":"xz", b"BZh":"bzip2",
 b"\x28\xb5\x2f\xfd":"zstd", b"\x02\x21\x4c\x18":"lz4-legacy",
 b"\x04\x22\x4d\x18":"lz4-frame", b"\x89LZO\x00":"lzo"
}
def align4(v): return (v+3)&~3
def detect(raw):
 if raw.startswith(CPIO): return "cpio-newc"
 for magic,name in MAGICS.items():
  if raw.startswith(magic): return name
 return "unknown"
def bounded_copy(src,dst):
 total=0
 with dst.open("wb") as out:
  while True:
   chunk=src.read(1024*1024)
   if not chunk: break
   total+=len(chunk)
   if total>MAX_TOTAL: raise ValueError("hasil dekompresi melebihi 512 MiB")
   out.write(chunk)
 return total
def decompress(raw_path,kind,dst):
 if kind=="cpio-newc":
  shutil.copyfile(raw_path,dst); return dst.stat().st_size
 if kind=="gzip":
  with gzip.open(raw_path,"rb") as f: return bounded_copy(f,dst)
 if kind=="xz":
  with lzma.open(raw_path,"rb") as f: return bounded_copy(f,dst)
 if kind=="bzip2":
  with bz2.open(raw_path,"rb") as f: return bounded_copy(f,dst)
 if kind in ("lz4-legacy","lz4-frame","zstd"):
  exe="lz4" if kind.startswith("lz4") else "zstd"
  if not shutil.which(exe): raise RuntimeError(exe+" executable is unavailable")
  with dst.open("wb") as out:
   p=subprocess.Popen([exe,"-d","-c",str(raw_path)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
   total=0
   assert p.stdout
   while True:
    chunk=p.stdout.read(1024*1024)
    if not chunk: break
    total+=len(chunk)
    if total>MAX_TOTAL:
     p.kill(); raise ValueError("hasil dekompresi melebihi 512 MiB")
    out.write(chunk)
   err=p.stderr.read().decode("utf-8","replace") if p.stderr else ""
   code=p.wait(timeout=120)
   if code: dst.unlink(missing_ok=True); raise RuntimeError(exe+" failed: "+err[-600:])
  return total
 raise RuntimeError("format ramdisk tidak didukung: "+kind)
def safe_path(root,name):
 name=name.replace("\\","/")
 if not name or name in (".","./"): return root
 if name.startswith("/") or re.match(r"^[A-Za-z]:",name): raise ValueError("absolute path ditolak: "+repr(name))
 parts=[x for x in name.split("/") if x not in ("",".")]
 if any(x==".." for x in parts): raise ValueError("path traversal ditolak: "+repr(name))
 out=root.joinpath(*parts)
 if not out.resolve().is_relative_to(root.resolve()): raise ValueError("path keluar dari root: "+repr(name))
 return out
def parse_newc(archive,root):
 result=[]; total=0; root.mkdir(parents=True,exist_ok=True)
 size=archive.stat().st_size; offset=0
 with archive.open("rb") as f:
  while offset<size:
   f.seek(offset); h=f.read(110)
   if len(h)!=110: raise ValueError("header cpio terpotong")
   if h[:6] not in CPIO: raise ValueError("magic cpio tidak valid pada offset "+str(offset))
   try: v=[int(h[6+i*8:14+i*8],16) for i in range(13)]
   except ValueError as e: raise ValueError("field cpio tidak valid") from e
   mode,filesize,namesize=v[1],v[6],v[11]
   if not 1<=namesize<=4096: raise ValueError("CPIO namesize tidak valid")
   nb=f.read(namesize)
   if len(nb)!=namesize or not nb.endswith(b"\0"): raise ValueError("nama CPIO terpotong")
   name=nb[:-1].decode("utf-8","replace")
   dataoff=align4(offset+110+namesize); nextoff=align4(dataoff+filesize)
   if nextoff>size: raise ValueError("payload CPIO di luar archive: "+name)
   if name=="TRAILER!!!": break
   if len(result)>=MAX_ENTRIES: raise ValueError("jumlah entry CPIO melewati batas")
   if filesize>MAX_FILE: raise ValueError("file CPIO terlalu besar: "+name)
   dest=safe_path(root,name); kind=stat.S_IFMT(mode)
   item={"path":name,"size":filesize,"mode":oct(mode),"type":"other"}
   if kind==stat.S_IFDIR:
    dest.mkdir(parents=True,exist_ok=True); item["type"]="directory"
   elif kind==stat.S_IFREG:
    dest.parent.mkdir(parents=True,exist_ok=True); f.seek(dataoff); remain=filesize
    with dest.open("wb") as out:
     while remain:
      chunk=f.read(min(1024*1024,remain))
      if not chunk: raise ValueError("file CPIO terpotong: "+name)
      out.write(chunk); remain-=len(chunk)
    total+=filesize
    if total>MAX_TOTAL: raise ValueError("total file CPIO melebihi 512 MiB")
    item["type"]="file"
   elif kind==stat.S_IFLNK:
    f.seek(dataoff); target=f.read(filesize).decode("utf-8","replace")
    side=dest.with_name(dest.name+".symlink-target.txt"); side.parent.mkdir(parents=True,exist_ok=True)
    side.write_text(target,encoding="utf-8"); item.update(type="symlink",target=target)
   else: item["type"]="special:"+oct(kind)
   result.append(item); offset=nextoff
 return result
def inspect(boot,out):
 n=boot.stat().st_size
 with boot.open("rb") as f: h=f.read(64)
 if len(h)<44 or h[:8]!=b"ANDROID!": raise ValueError("boot.img magic tidak valid")
 kernel,ramdisk,version=struct.unpack_from("<III",h,8)[0],struct.unpack_from("<I",h,12)[0],struct.unpack_from("<I",h,40)[0]
 if version not in (3,4): raise ValueError("hanya boot header v3/v4 didukung")
 offset=PAGE+((kernel+PAGE-1)//PAGE)*PAGE
 if not ramdisk or offset+ramdisk>n: raise ValueError("rentang ramdisk di luar boot.img")
 out.mkdir(parents=True,exist_ok=True); rawpath=out/"ramdisk.raw"
 with boot.open("rb") as f:
  f.seek(offset); raw=f.read(ramdisk)
 if len(raw)!=ramdisk: raise ValueError("ramdisk tidak terbaca penuh")
 rawpath.write_bytes(raw); kind=detect(raw)
 info={"header_version":version,"boot_size":n,"kernel_size":kernel,"ramdisk_size":ramdisk,
       "ramdisk_offset":offset,"magic_hex":raw[:16].hex(),"magic_ascii":raw[:16].decode("ascii","replace"),
       "compression":kind,"extracted":False,"entries":[]}
 if kind=="unknown":
  info["note"]="Ramdisk disimpan mentah; format belum dikenali."; return info
 cpio=out/"ramdisk.cpio"
 try:
  info["decompressed_size"]=decompress(rawpath,kind,cpio)
  if not cpio.read_bytes().startswith(CPIO):
   info["note"]="Payload terdekompresi bukan CPIO newc."; return info
  entries=parse_newc(cpio,out/"root"); info["entries"]=entries
  info["entry_count"]=len(entries); info["regular_file_count"]=sum(x["type"]=="file" for x in entries)
  info["extracted"]=True
  info["key_paths"]=[x["path"] for x in entries if x["path"].lower().startswith(("init","fstab","ueventd","recovery")) or x["path"].lower() in ("default.prop","prop.default","system/build.prop")]
 except Exception as e:
  info["error"]=str(e)
 return info
def report(info):
 lines=["# Stock boot.img ramdisk inspection","",
 "Read-only extraction; no device partition is changed.","",
 "- Header version: "+str(info["header_version"]),
 "- Kernel size: "+str(info["kernel_size"])+" bytes",
 "- Ramdisk offset: "+str(info["ramdisk_offset"])+" bytes",
 "- Ramdisk size: "+str(info["ramdisk_size"])+" bytes",
 "- First 16 bytes: "+info["magic_hex"],
 "- Detected encoding: "+info["compression"],
 "- CPIO extracted: "+str(info["extracted"])]
 if "decompressed_size" in info: lines.append("- Decompressed payload: "+str(info["decompressed_size"])+" bytes")
 if "entry_count" in info: lines.append("- CPIO entries: "+str(info["entry_count"])+" ("+str(info["regular_file_count"])+" regular files)")
 if info.get("key_paths"):
  lines+=["","## Paths requiring recovery-flow review",""]+["- "+p for p in info["key_paths"][:300]]
 if info.get("note"): lines+=["","Note: "+info["note"]]
 if info.get("error"): lines+=["","Extraction issue: "+info["error"]]
 lines+=["","The presence of init/fstab or recovery-named files is evidence about ramdisk contents only; it does not prove which image the bootloader selects in recovery mode."]
 return "\n".join(lines)+"\n"
def main():
 p=argparse.ArgumentParser(); p.add_argument("--boot",required=True,type=pathlib.Path); p.add_argument("--output",required=True,type=pathlib.Path); a=p.parse_args()
 info=inspect(a.boot,a.output); (a.output/"ramdisk-report.json").write_text(json.dumps(info,indent=2),encoding="utf-8")
 (a.output/"REPORT.md").write_text(report(info),encoding="utf-8")
 if info.get("entries"):
  (a.output/"FILES.txt").write_text("\n".join(x["type"]+" "+str(x["size"])+" "+x["path"] for x in info["entries"] if x["type"] in ("file","symlink"))+"\n",encoding="utf-8")
 print(report(info))
 return 0
if __name__=="__main__": raise SystemExit(main())
