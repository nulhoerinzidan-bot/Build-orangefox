#!/usr/bin/env python3
"""Resolve stock-image URLs from a published GitHub Release or manual inputs."""
from __future__ import annotations

import json
import os
import sys
import urllib.parse
import urllib.request
import urllib.error
import re
from pathlib import Path

ALLOWED_HOSTS = {
    "github.com",
    "www.github.com",
    "raw.githubusercontent.com",
    "githubusercontent.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
}


def validate_github_url(label: str, value: str, required: bool = True) -> str:
    value = (value or "").strip()
    if not value:
        if required:
            raise ValueError(f"Aset wajib tidak ditemukan: {label}")
        return ""

    if any(char in value for char in ("\r", "\n", "\0")):
        raise ValueError(f"URL {label} mengandung karakter yang tidak valid.")

    parsed = urllib.parse.urlsplit(value)
    host = (parsed.hostname or "").lower()
    allowed = any(host == item or host.endswith("." + item) for item in ALLOWED_HOSTS)
    if parsed.scheme != "https" or not allowed or parsed.username or parsed.password:
        raise ValueError(f"URL {label} harus HTTPS dan berasal dari GitHub/GitHub Releases.")
    return value


def release_asset_urls(event: dict) -> dict[str, str]:
    release = event.get("release")
    if not isinstance(release, dict):
        raise ValueError("Payload event tidak memuat objek release.")

    assets = release.get("assets")
    if not isinstance(assets, list):
        raise ValueError("Daftar aset release tidak valid.")

    by_name: dict[str, list[dict]] = {}
    for asset in assets:
        if isinstance(asset, dict) and isinstance(asset.get("name"), str):
            by_name.setdefault(asset["name"], []).append(asset)

    result: dict[str, str] = {}
    for name, output_name, required in (
        ("boot.img", "boot_url", True),
        ("vendor_boot.img", "vendor_boot_url", True),
        ("dtb.img", "dtb_url", False),
        ("dtbo.img", "dtbo_url", False),
    ):
        matches = by_name.get(name, [])
        if len(matches) > 1:
            raise ValueError(f"Nama aset duplikat pada release: {name}")
        if not matches:
            if required:
                raise ValueError(
                    f"Release belum memiliki aset wajib {name}. "
                    "Unggah boot.img dan vendor_boot.img sebelum Publish release."
                )
            result[output_name] = ""
            continue

        result[output_name] = validate_github_url(
            name, str(matches[0].get("browser_download_url", "")), required
        )

    return result


def latest_release_asset_urls(environ: dict[str, str]) -> dict[str, str]:
    repository = (environ.get("GITHUB_REPOSITORY") or "").strip()
    token = (environ.get("GITHUB_TOKEN") or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository):
        raise ValueError("GITHUB_REPOSITORY tidak valid untuk membaca release terbaru.")
    if not token:
        raise ValueError("GITHUB_TOKEN tidak tersedia untuk membaca release terbaru.")

    url = f"https://api.github.com/repos/{repository}/releases/latest"
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "Build-orangefox-Actions/1.0",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            release = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise ValueError(f"Gagal membaca GitHub Release terbaru: HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise ValueError(f"Gagal menghubungi GitHub API: {exc.reason}") from exc
    return release_asset_urls({"release": release})


def prepare_urls(event_name: str, event_path: str, environ: dict[str, str]) -> dict[str, str]:
    if event_name == "push":
        return latest_release_asset_urls(environ)

    if event_name == "release":
        if not event_path:
            raise ValueError("GITHUB_EVENT_PATH tidak tersedia untuk event release.")
        event = json.loads(Path(event_path).read_text(encoding="utf-8"))
        return release_asset_urls(event)

    return {
        "boot_url": validate_github_url("boot.img", environ.get("BOOT_URL", "")),
        "vendor_boot_url": validate_github_url(
            "vendor_boot.img", environ.get("VENDOR_BOOT_URL", "")
        ),
        "dtb_url": validate_github_url(
            "dtb.img", environ.get("DTB_URL", ""), required=False
        ),
        "dtbo_url": validate_github_url(
            "dtbo.img", environ.get("DTBO_URL", ""), required=False
        ),
    }


def write_outputs(path: str, values: dict[str, str]) -> None:
    with Path(path).open("a", encoding="utf-8") as output:
        for key in ("boot_url", "vendor_boot_url", "dtb_url", "dtbo_url"):
            value = values[key]
            if any(char in value for char in ("\r", "\n", "\0")):
                raise ValueError(f"Nilai output {key} tidak valid.")
            output.write(f"{key}={value}\n")


def main() -> int:
    try:
        values = prepare_urls(
            os.environ.get("GITHUB_EVENT_NAME", ""),
            os.environ.get("GITHUB_EVENT_PATH", ""),
            dict(os.environ),
        )
        output_path = os.environ.get("GITHUB_OUTPUT", "")
        if not output_path:
            raise ValueError("GITHUB_OUTPUT tidak tersedia.")
        write_outputs(output_path, values)
        print("URL aset firmware berhasil disiapkan.")
        print("boot.img: tersedia")
        print("vendor_boot.img: tersedia")
        print(f"dtb.img: {'tersedia' if values['dtb_url'] else 'opsional, dilewati'}")
        print(f"dtbo.img: {'tersedia' if values['dtbo_url'] else 'opsional, dilewati'}")
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
