#!/usr/bin/env python3
"""Apply narrowly-scoped, evidence-based UFS adaptation to a generated Unisoc tree."""
from __future__ import annotations
import argparse
import pathlib
import re
import shutil
import stat

MMC_BOOT_RE = re.compile(r"/dev/block/mmcblk0boot[01]")
FORCE_RO_RE = re.compile(r"/sys/block/mmcblk0boot[01]/force_ro")
SERVICE_RE = re.compile(r"^service\s+create_splloader_dual_slot_byname_path\s+")
START_RE = re.compile(r"^\s*start\s+create_splloader_dual_slot_byname_path\s*$")
HELPER_REL = pathlib.Path("system/bin/create_splloader_dual_slot_byname_path.sh")
HELPER = pathlib.Path("recovery/root") / HELPER_REL

def backup_once(source: pathlib.Path, backup: pathlib.Path) -> None:
    backup.parent.mkdir(parents=True, exist_ok=True)
    if source.is_file() and not backup.exists():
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
            output.append("    # Disabled: UFS target; original: " + line.strip() + ending)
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

def install_stock_ufs_helper(tree: pathlib.Path, stock_root: pathlib.Path | None, backup_dir: pathlib.Path) -> tuple[int, int]:
    if stock_root is None:
        return 0, 0
    source = stock_root / HELPER_REL
    if not source.is_file():
        return 0, 0
    content = source.read_text(encoding="utf-8", errors="replace")
    if 'spl_a="0:0:0:1/block"' not in content or 'spl_b="0:0:0:2/block"' not in content:
        raise ValueError("Stock SPL helper tidak memiliki pasangan sysfs UFS yang diharapkan; tidak disalin.")
    old_fallback = (
        "  else\n"
        "    ln -s /dev/block/mmcblk0boot0 /dev/block/by-name/spl_a\n"
        "    ln -s /dev/block/mmcblk0boot1 /dev/block/by-name/spl_b\n"
        "  fi"
    )
    new_fallback = (
        "  else\n"
        '    echo "UFS SCSI topology not found; refusing eMMC SPL fallback" >&2\n'
        "    exit 1\n"
        "  fi"
    )
    changed = 0
    if old_fallback in content:
        content = content.replace(old_fallback, new_fallback, 1)
        changed = 1
    if "mmcblk0boot" in content:
        raise ValueError("Stock SPL helper masih memiliki referensi eMMC yang tidak dikenal.")
    destination = tree / HELPER
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_file():
        existing = destination.read_text(encoding="utf-8", errors="replace")
        if existing == content:
            return 0, 0
        backup_once(destination, backup_dir / "create_splloader.generated.orig")
    backup_once(source, backup_dir / "create_splloader.stock.orig")
    destination.write_text(content, encoding="utf-8")
    try:
        source_mode = stat.S_IMODE(source.stat().st_mode)
        destination.chmod(source_mode | stat.S_IXUSR)
    except OSError:
        destination.chmod(0o755)
    return 1, changed

def remove_physical_recovery_partition_size(board_config: pathlib.Path, backup_dir: pathlib.Path) -> int:
    if not board_config.is_file():
        return 0
    original = board_config.read_text(encoding="utf-8", errors="replace")
    if not re.search(r"(?m)^TARGET_NO_RECOVERY\s*:?=\s*true\s*$", original):
        return 0
    updated, count = re.subn(
        r"(?m)^BOARD_RECOVERYIMAGE_PARTITION_SIZE\s*:?=[^\n]*\n?",
        "",
        original,
    )
    if count:
        backup_once(board_config, backup_dir / "BoardConfig.mk.orig")
        board_config.write_text(updated, encoding="utf-8")
    return count

def apply(tree: pathlib.Path, backup_dir: pathlib.Path, report_path: pathlib.Path,
          stock_vendor_ramdisk: pathlib.Path | None = None) -> dict:
    etc = tree / "recovery/root/system/etc"
    init_rc = tree / "recovery/root/init.recovery.common.rc"
    copied, fallback_disabled = install_stock_ufs_helper(tree, stock_vendor_ramdisk, backup_dir)
    recovery_size_removed = remove_physical_recovery_partition_size(tree / "BoardConfig.mk", backup_dir)
    summary = {
        "physical_recovery_partition_size_removed": recovery_size_removed,
        "twrp_fstab_lines_removed": edit_lines(etc / "twrp.fstab", backup_dir / "twrp.fstab.orig", strip_mmc_fstab),
        "recovery_fstab_lines_removed": edit_lines(etc / "recovery.fstab", backup_dir / "recovery.fstab.orig", strip_mmc_fstab),
        "force_ro_commands_disabled": edit_lines(init_rc, backup_dir / "init.recovery.common.rc.orig", disable_force_ro),
        "stock_spl_helper_copied": copied,
        "eMMC_fallback_disabled_in_spl_helper": fallback_disabled,
        "missing_spl_service_lines_removed": edit_lines(
            init_rc, backup_dir / "init.recovery.common.rc.orig",
            lambda lines: remove_missing_spl_service(lines, (tree / HELPER).is_file())
        ),
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    if copied:
        helper_note = (
            "The stock create_splloader_dual_slot_byname_path.sh was copied from the extracted PLATFORM vendor ramdisk. "
            "It maps spl_a/spl_b using the observed UFS sysfs addresses 0:0:0:1/block and 0:0:0:2/block. "
            "Its eMMC mmcblk0boot0/1 fallback was replaced with a fail-closed message; no fixed sdb/sdc alias was guessed."
        )
    elif stock_vendor_ramdisk:
        helper_note = "No validated stock SPL helper was available; the generated init service is removed rather than left pointing to a missing file."
    else:
        helper_note = "No stock vendor ramdisk source was supplied; the generated init service is removed rather than left pointing to a missing file."
    lines = [
        "# Evidence-based UFS adaptation applied to generated tree", "",
        "The target's verified internal storage is UFS. Explicit mmcblk0boot0/1 fstab entries and force_ro sysfs writes are not carried over.",
        "Because the partition map has no dedicated recovery partition and TARGET_NO_RECOVERY is true, the generated physical BOARD_RECOVERYIMAGE_PARTITION_SIZE template value is removed.",
        "",
        helper_note,
        "",
        "Original generator/helper files are preserved in generator-originals/ in the workflow artifact.", "",
        "## Changes", ""
    ]
    lines.extend(f"- {key}: {value}" for key, value in summary.items())
    lines.extend(["", f"Total changed/copied items: {sum(summary.values())}", ""])
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return summary

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tree", required=True, type=pathlib.Path)
    parser.add_argument("--backup-dir", required=True, type=pathlib.Path)
    parser.add_argument("--report", required=True, type=pathlib.Path)
    parser.add_argument("--stock-vendor-ramdisk", type=pathlib.Path)
    args = parser.parse_args()
    for key, value in apply(args.tree, args.backup_dir, args.report, args.stock_vendor_ramdisk).items():
        print(f"{key}={value}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
