#!/usr/bin/env python3
"""Compare generated recovery fstab block references with the stock Unisoc partition XML."""
from __future__ import annotations
import argparse, json, pathlib, re, xml.etree.ElementTree as ET

BY_NAME = re.compile(r"/dev/block/by-name/([A-Za-z0-9_.-]+)")
LOGICAL_PARTITIONS = {"system", "system_ext", "vendor", "product", "odm", "vendor_dlkm", "system_dlkm", "product_dlkm", "odm_dlkm"}

def partition_ids(path):
    root = ET.parse(path).getroot()
    return {item.attrib["id"] for item in root.findall(".//Partition") if "id" in item.attrib}

def audit(xml_path, fstab_paths):
    ids = partition_ids(xml_path)
    has_recovery = any(name in ids for name in ("recovery", "recovery_a", "recovery_b"))
    rows, findings = [], []
    for fstab in fstab_paths:
        if not fstab.is_file():
            findings.append(("REVIEW", "Fstab not found: " + str(fstab)))
            continue
        for lineno, line in enumerate(fstab.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            fields = stripped.split()
            # Android first-stage fstab uses the logical partition name as field 1,
            # while recovery fstab commonly uses /dev/block/by-name/<name>.
            if fields and fields[0] in LOGICAL_PARTITIONS:
                rows.append({"file":str(fstab),"line":lineno,"name":fields[0],"slotselect":"slotselect" in stripped.lower(),"status":"INFO","reason":"dynamic logical partition inside super; not a standalone physical partition ID","line_text":stripped})
                findings.append(("INFO", f"{fstab}:{lineno}: {fields[0]} — dynamic logical partition inside super."))
                continue
            match = BY_NAME.search(stripped)
            if match:
                name = match.group(1)
                slotselect = "slotselect" in stripped.lower()
                if name in LOGICAL_PARTITIONS:
                    status, reason = "INFO", "dynamic logical partition inside super; not a standalone physical partition ID"
                elif name in ids:
                    status, reason = "PASS", "exact partition id is present in XML"
                elif name + "_a" in ids and name + "_b" in ids:
                    if slotselect:
                        status, reason = "PASS", "both slot IDs exist and fstab declares slotselect"
                    else:
                        status, reason = "REVIEW", "both slot IDs exist but fstab does not declare slotselect"
                elif name + "_a" in ids or name + "_b" in ids:
                    status, reason = "REVIEW", "only one slot suffix is present in XML"
                else:
                    status, reason = "REVIEW", "name is absent from partition XML"
                rows.append({"file":str(fstab),"line":lineno,"name":name,"slotselect":slotselect,"status":status,"reason":reason,"line_text":stripped})
                if status in ("REVIEW", "INFO"):
                    findings.append((status, f"{fstab}:{lineno}: {name} — {reason}."))
            elif "/dev/block/mmcblk1p1" in stripped:
                rows.append({"file":str(fstab),"line":lineno,"name":"mmcblk1p1","slotselect":False,"status":"REVIEW","reason":"external storage node is not listed in partition XML","line_text":stripped})
                findings.append(("REVIEW", f"{fstab}:{lineno}: mmcblk1p1 — verify the card/storage node in recovery."))
    if has_recovery:
        findings.append(("INFO", "Partition XML lists a dedicated recovery partition."))
    else:
        findings.append(("PASS", "Partition XML has no recovery/recovery_a/recovery_b entry; the device has no dedicated recovery partition."))
    return {"partition_count":len(ids),"has_recovery_partition":has_recovery,"partition_ids":sorted(ids),"rows":rows,
            "pass_count":sum(x["status"]=="PASS" for x in rows),"info_count":sum(x["status"]=="INFO" for x in rows),"review_count":sum(x["status"]=="REVIEW" for x in rows),"findings":findings}

def render(result):
    lines=["# Partition-map / recovery-fstab audit — ADVAN Sketsa 3","",
           "Static comparison against the supplied bootloader partition XML. Slot suffixes are accepted only when both _a and _b IDs exist and the fstab line declares slotselect.","",
           f"- Partitions in XML: {result['partition_count']}",f"- Fstab references: {len(result['rows'])}",
           f"- References accepted: {result['pass_count']}",f"- Dynamic logical refs informational: {result['info_count']}",f"- References needing review: {result['review_count']}",
           f"- Dedicated recovery partition: {result['has_recovery_partition']}","","## Findings",""]
    lines.extend(f"- **{level}** — {message}" for level,message in result["findings"])
    lines += ["","## Reference table","","| File | Line | Name | slotselect | Status | Reason |","|---|---:|---|---:|---|---|"]
    for x in result["rows"]:
        lines.append(f"| {x['file']} | {x['line']} | {x['name']} | {x['slotselect']} | **{x['status']}** | {x['reason']} |")
    lines += ["","This is a name-level consistency check only. It does not prove that a by-name symlink exists in recovery, validate the selected slot at runtime, or certify that a partition should be mounted by recovery."]
    return "\n".join(lines)+"\n"

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--partition-xml",required=True,type=pathlib.Path)
    p.add_argument("--recovery-fstab",required=True,type=pathlib.Path)
    p.add_argument("--twrp-fstab",required=True,type=pathlib.Path)
    p.add_argument("--additional-fstab",action="append",default=[],type=pathlib.Path)
    p.add_argument("--report",required=True,type=pathlib.Path)
    p.add_argument("--json",required=True,type=pathlib.Path)
    a=p.parse_args()
    result=audit(a.partition_xml,[a.recovery_fstab,a.twrp_fstab,*a.additional_fstab])
    a.report.parent.mkdir(parents=True,exist_ok=True); a.json.parent.mkdir(parents=True,exist_ok=True)
    a.report.write_text(render(result),encoding="utf-8"); a.json.write_text(json.dumps(result,indent=2),encoding="utf-8")
    print(render(result))
    return 0
if __name__=="__main__": raise SystemExit(main())
