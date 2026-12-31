#!/usr/bin/env python3
"""Extract and inventory the stock PLATFORM vendor ramdisk without modifying images."""
from __future__ import annotations
import argparse
import json
import pathlib
import extract_boot_ramdisk as cpio

KEY_PREFIXES=("init","fstab","ueventd","vintf","first_stage")
KEY_NAMES={"default.prop","prop.default","build.prop","modules.load","modules.load.recovery"}

def inspect(fragment: pathlib.Path, output: pathlib.Path) -> dict:
    output.mkdir(parents=True,exist_ok=True)
    kind=cpio.detect(fragment.read_bytes()[:16])
    info={"input":str(fragment),"input_size":fragment.stat().st_size,"compression":kind,
          "extracted":False,"entries":[]}
    try:
        archive=output/"vendor_ramdisk.cpio"
        info["decompressed_size"]=cpio.decompress(fragment,kind,archive)
        if not archive.read_bytes().startswith(cpio.CPIO):
            info["note"]="Payload terdekompresi tidak dimulai dengan CPIO newc."
            return info
        entries=cpio.parse_newc(archive,output/"root")
        info["entries"]=entries
        info["entry_count"]=len(entries)
        info["regular_file_count"]=sum(x["type"]=="file" for x in entries)
        info["extracted"]=True
        info["key_paths"]=[
            x["path"] for x in entries
            if x["path"].lower().startswith(KEY_PREFIXES) or pathlib.PurePosixPath(x["path"]).name.lower() in KEY_NAMES
        ]
        selected=[]
        for item in entries:
            if item["type"]!="file" or item["size"]>256*1024:
                continue
            name=pathlib.PurePosixPath(item["path"]).name.lower()
            if item["path"].lower().startswith(KEY_PREFIXES) or name in KEY_NAMES:
                selected.append(item["path"])
        info["selected_text_candidates"]=selected
    except Exception as exc:
        info["error"]=str(exc)
    return info

def render(info):
    lines=[
      "# Stock vendor_boot PLATFORM ramdisk inspection","",
      "Read-only extraction of the stock vendor ramdisk fragment.","",
      "- Input size: "+str(info["input_size"])+" bytes",
      "- Compression: "+info["compression"],
      "- CPIO extracted: "+str(info["extracted"])
    ]
    if "decompressed_size" in info: lines.append("- Decompressed payload: "+str(info["decompressed_size"])+" bytes")
    if "entry_count" in info: lines.append("- CPIO entries: "+str(info["entry_count"])+" ("+str(info["regular_file_count"])+" regular files)")
    if info.get("key_paths"): lines+=["","## Key init, fstab, and property paths",""]+["- "+x for x in info["key_paths"][:500]]
    if info.get("selected_text_candidates"):
        lines+=["","## Small candidate config files",""]+["- "+x for x in info["selected_text_candidates"][:200]]
    if info.get("note"): lines+=["","Note: "+info["note"]]
    if info.get("error"): lines+=["","Extraction issue: "+info["error"]]
    lines+=["","The PLATFORM fragment is stock vendor boot data; it is not evidence that the bootloader selects it as a recovery ramdisk."]
    return "\n".join(lines)+"\n"

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--fragment",required=True,type=pathlib.Path)
    p.add_argument("--output",required=True,type=pathlib.Path)
    a=p.parse_args()
    info=inspect(a.fragment,a.output)
    (a.output/"ramdisk-report.json").write_text(json.dumps(info,indent=2),encoding="utf-8")
    (a.output/"REPORT.md").write_text(render(info),encoding="utf-8")
    if info.get("entries"):
        (a.output/"FILES.txt").write_text(
          "\n".join(x["type"]+" "+str(x["size"])+" "+x["path"] for x in info["entries"])+"\n",encoding="utf-8")
    print(render(info))
    return 0
if __name__=="__main__": raise SystemExit(main())
