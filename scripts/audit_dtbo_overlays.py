#!/usr/bin/env python3
"""Read-only board/touch/panel audit for extracted Android DTBO overlays."""
from __future__ import annotations
import argparse
import json
import pathlib
import re
import struct

FDT_MAGIC = 0xD00DFEED
BEGIN_NODE, END_NODE, PROP, NOP, END = 1, 2, 3, 4, 9

def align4(value):
    return (value + 3) & ~3

def parse_fdt(data):
    if len(data) < 40:
        raise ValueError("FDT is too small for a header")
    fields = struct.unpack_from(">10I", data, 0)
    magic, total, off_struct, off_strings, _rsv, version, _last, _boot, size_strings, size_struct = fields
    if magic != FDT_MAGIC or total < 40 or total > len(data):
        raise ValueError("FDT magic or total_size is invalid")
    if version < 16 or off_struct + size_struct > total or off_strings + size_strings > total:
        raise ValueError("FDT structure/string block is out of bounds")
    structure = data[off_struct:off_struct + size_struct]
    strings = data[off_strings:off_strings + size_strings]
    nodes, stack, pos = [], [], 0
    while pos + 4 <= len(structure):
        token = struct.unpack_from(">I", structure, pos)[0]
        pos += 4
        if token == BEGIN_NODE:
            end = structure.find(b"\0", pos)
            if end < 0:
                raise ValueError("FDT node name has no terminator")
            name = structure[pos:end].decode("utf-8", "replace")
            pos = align4(end + 1)
            parent = stack[-1]["path"] if stack else ""
            path = (parent.rstrip("/") + "/" + name) if parent else ("/" + name if name else "/")
            node = {"name": name, "path": path, "properties": {}}
            nodes.append(node)
            stack.append(node)
        elif token == END_NODE:
            if not stack:
                raise ValueError("Unbalanced FDT end-node token")
            stack.pop()
        elif token == PROP:
            if pos + 8 > len(structure) or not stack:
                raise ValueError("Invalid FDT property header")
            length, nameoff = struct.unpack_from(">II", structure, pos)
            pos += 8
            if nameoff >= len(strings) or pos + length > len(structure):
                raise ValueError("FDT property is out of bounds")
            name_end = strings.find(b"\0", nameoff)
            if name_end < 0:
                raise ValueError("FDT property name has no terminator")
            prop_name = strings[nameoff:name_end].decode("utf-8", "replace")
            stack[-1]["properties"][prop_name] = structure[pos:pos + length]
            pos = align4(pos + length)
        elif token == NOP:
            continue
        elif token == END:
            break
        else:
            raise ValueError("Unknown FDT token: " + str(token))
    if stack:
        raise ValueError("FDT ended before all nodes closed")
    for node in nodes:
        props = node["properties"]
        node["compatible"] = [x.decode("utf-8", "replace") for x in props.get("compatible", b"").split(b"\0") if x]
        node["model"] = props.get("model", b"").split(b"\0", 1)[0].decode("utf-8", "replace")
    return {
        "size": total,
        "version": version,
        "root_compatible": nodes[0]["compatible"] if nodes else [],
        "model": nodes[0]["model"] if nodes else "",
        "nodes": nodes,
    }

def audit(overlay_dir, expected_index, board_compatible, touch_compatible, panel_token):
    pattern = re.compile(r"dtbo_overlay_(\d{4})_.*\.dtb$")
    paths = sorted(overlay_dir.glob("dtbo_overlay_*.dtb"))
    entries, findings = [], []
    for path in paths:
        match = pattern.match(path.name)
        parsed = parse_fdt(path.read_bytes())
        nodes = parsed["nodes"]
        touches = [{"path": n["path"], "compatible": n["compatible"]}
                   for n in nodes if touch_compatible in n["compatible"]]
        panels = [n["path"] for n in nodes if panel_token.lower() in n["name"].lower() and "__local_fixups__" not in n["path"]]
        entries.append({
            "index": int(match.group(1)) if match else None,
            "file": path.name,
            "size": parsed["size"],
            "root_compatible": parsed["root_compatible"],
            "model": parsed["model"],
            "touch_matches": touches,
            "panel_nodes": panels,
        })
    if not paths:
        findings.append(("INFO", "No DTBO overlay was supplied; overlay audit skipped."))
    else:
        board_matches = [e for e in entries if board_compatible in e["root_compatible"]]
        expected = [e for e in entries if e["index"] == expected_index]
        if len(board_matches) == 1:
            findings.append(("PASS", "Board compatible " + board_compatible + " appears uniquely at overlay index " + str(board_matches[0]["index"]) + "."))
        else:
            findings.append(("REVIEW", "Board compatible " + board_compatible + " appears " + str(len(board_matches)) + " times."))
        if len(expected) == 1:
            item = expected[0]
            has_board = board_compatible in item["root_compatible"]
            has_touch = bool(item["touch_matches"])
            has_panel = bool(item["panel_nodes"])
            if has_board and has_touch and has_panel:
                findings.append(("PASS", "Overlay index " + str(expected_index) + " contains the expected board, touchscreen, and panel nodes."))
            else:
                findings.append(("REVIEW", "Expected overlay index " + str(expected_index) + " has board=" + str(has_board) + ", touchscreen=" + str(has_touch) + ", panel=" + str(has_panel) + "."))
        else:
            findings.append(("REVIEW", "Expected overlay index " + str(expected_index) + " appears " + str(len(expected)) + " times."))
        touch_count = sum(bool(e["touch_matches"]) for e in entries)
        findings.append(("INFO", str(touch_count) + " overlay entries contain touchscreen compatible " + touch_compatible + "."))
    return {
        "overlay_count": len(entries),
        "expected_index": expected_index,
        "expected_board_compatible": board_compatible,
        "expected_touch_compatible": touch_compatible,
        "expected_panel_token": panel_token,
        "entries": entries,
        "findings": findings,
    }

def render(result):
    lines = [
        "# DTBO overlay audit — ADVAN Sketsa 3", "",
        "Read-only inspection of extracted flattened device-tree overlays.", "",
        "- Overlay entries found: " + str(result["overlay_count"]),
        "- Expected runtime index to correlate: " + str(result["expected_index"]),
        "- Board compatible: " + result["expected_board_compatible"],
        "- Touchscreen compatible: " + result["expected_touch_compatible"],
        "- Panel name token: " + result["expected_panel_token"], "",
        "## Findings", "",
    ]
    lines.extend("- **" + level + "** — " + message for level, message in result["findings"])
    if result["entries"]:
        lines += ["", "## Overlay table", "", "| Index | Root compatible | Model | Touch compatible | Panel nodes |", "|---:|---|---|---|---|"]
        for item in result["entries"]:
            touch = ", ".join(x["compatible"][0] for x in item["touch_matches"])
            panels = ", ".join(item["panel_nodes"])
            compatible = ", ".join(item["root_compatible"])
            lines.append("| " + str(item["index"]) + " | " + compatible + " | " + item["model"] + " | " + touch + " | " + panels + " |")
    lines += ["", "The runtime ro.boot.dtbo_idx value is correlated with the zero-based table index for review only. Static inspection does not prove which overlay the bootloader actually applied."]
    return "\n".join(lines) + "\n"

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--overlay-dir", required=True, type=pathlib.Path)
    parser.add_argument("--expected-index", type=int, default=1)
    parser.add_argument("--board-compatible", default="sprd,ums9230-1h10")
    parser.add_argument("--touch-compatible", default="elan,ektf")
    parser.add_argument("--panel-token", default="jd9365")
    parser.add_argument("--report", required=True, type=pathlib.Path)
    parser.add_argument("--json", required=True, type=pathlib.Path)
    args = parser.parse_args()
    result = audit(args.overlay_dir, args.expected_index, args.board_compatible,
                   args.touch_compatible, args.panel_token)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.json.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(render(result), encoding="utf-8")
    args.json.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(render(result))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
