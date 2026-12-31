#!/usr/bin/env python3
"""Apply narrowly-scoped, evidence-based UFS cleanup to a generated Unisoc TWRP tree."""
from __future__ import annotations
import argparse
import pathlib
import re
import shutil

MMC_BOOT_RE = re.compile(r"/dev/block/mmcblk0boot[01]")
FORCE_RO_RE = re.compile(r"/sys/block/mmcblk0boot[01]/force_ro")
SERVICE_RE = re.compile(r"^service\s+create_splloader_dual_slot_byname_path\s+")
START_RE = re.compile(r"^\s*start\s+create_splloader_dual_slot_byname_path\s*$")
HELPER = "recovery/root/system/bin/create_splloader_dual_slot_byname_path.sh"

def backup_once(source: pathlib.Path, backup: pathlib.Path) -> None:
    backup.parent.mkdir(parents=True, exist_ok=True)
    if not backup.exists():
        shutil.copy2(source, backup)

def edit_lines(path: pathlib.Path, backup: pathlib.Path, transform) -> int:
    if not path.is_file():
        return 0
    original = path.read_text(encoding="utf-8", errors="replace").splitlines(keepends=True)
    updated, count = transform(original)
    if count:
        backup_once(path, backup)
        path.write_text("".join(updated), encoding="utf-8")
    return count

def strip_mmc_fstab(lines):
    kept, removed = [], 0
    for line in lines:
        if MMC_BOOT_RE.search(line):
            removed += 1
        else:
            kept.append(line)
    return kept, removed

def disable_force_ro(lines):
    output, changed = [], 0
    for line in lines:
        if FORCE_RO_RE.search(line) and not line.lstrip().startswith("#"):
            ending = "\n" if line.endswith("\n") else ""
            output.append("    # Disabled for UFS target; original: " + line.strip() + ending)
            changed += 1
        else:
            output.append(line)
    return output, changed

def remove_missing_spl_service(lines, helper_exists):
    if helper_exists:
        return lines, 0
    output, removed, skipping = [], 0, False
    for line in lines:
        if SERVICE_RE.match(line):
            skipping = True
            removed += 1
            continue
        if skipping:
            if line.startswith((" ", "\t")) or not line.strip():
                removed += 1
                continue
            skipping = False
        if START_RE.match(line):
            removed += 1
            continue
        output.append(line)
    return output, removed

def apply(tree: pathlib.Path, backup_dir: pathlib.Path, report_path: pathlib.Path) -> dict:
    etc = tree / "recovery/root/system/etc"
    init_rc = tree / "recovery/root/init.recovery.common.rc"
    summary = {
        "twrp_fstab_lines_removed": edit_lines(etc / "twrp.fstab", backup_dir / "twrp.fstab.orig", strip_mmc_fstab),
        "recovery_fstab_lines_removed": edit_lines(etc / "recovery.fstab", backup_dir / "recovery.fstab.orig", strip_mmc_fstab),
        "force_ro_commands_disabled": edit_lines(init_rc, backup_dir / "init.recovery.common.rc.orig", disable_force_ro),
        "missing_spl_service_lines_removed": edit_lines(
            init_rc, backup_dir / "init.recovery.common.rc.orig",
            lambda lines: remove_missing_spl_service(lines, (tree / HELPER).is_file())
        ),
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Evidence-based UFS cleanup applied to generated tree", "",
        "The generated tree included explicit eMMC boot-LUN paths (mmcblk0boot0/1) and matching force_ro sysfs writes. The supplied live partition map identifies internal storage as UFS, so only those unsupported eMMC-specific paths and the absent SPL helper service are removed or disabled.",
        "",
        "No replacement SPL paths were guessed. The known spl_a and spl_b UFS nodes remain unconfigured until their exact slot-aware mapping is validated in the recovery environment.",
        "",
        "Original files are preserved in generator-originals/ in the workflow artifact.", "",
        "## Changes", ""
    ]
    lines.extend(f"- {key}: {value}" for key, value in summary.items())
    lines.extend(["", f"Total changed/removed lines: {sum(summary.values())}", ""])
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return summary

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tree", required=True, type=pathlib.Path)
    parser.add_argument("--backup-dir", required=True, type=pathlib.Path)
    parser.add_argument("--report", required=True, type=pathlib.Path)
    args = parser.parse_args()
    for key, value in apply(args.tree, args.backup_dir, args.report).items():
        print(f"{key}={value}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
