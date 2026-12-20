#!/usr/bin/env python3
"""Assemble the MLP1 controller and UI package."""

from __future__ import annotations

import argparse
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import tarfile
import zipfile


ROOT = Path(__file__).resolve().parents[1]
LOCK_PATH = ROOT / "upstream" / "syncthing-v2.1.3.lock.json"
UPSTREAM_DIR = ROOT / "workdir" / "upstream" / "v2.1.3"
PLATFORMS = ("mlp1", "mlp1-xylem", "rgdsplus-xylem")
VERSION_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")


def render_xylem_script(source: Path, board: str, add_wayland_fallbacks: bool) -> str:
    text = source.read_text(encoding="utf-8")
    target_line = "PLATFORM=${PLATFORM:-mlp1}"
    if target_line not in text:
        raise RuntimeError(f"{source.name} is missing expected PLATFORM fallback")
    text = text.replace(target_line, f"PLATFORM=${{PLATFORM:-{board}}}", 1)
    if add_wayland_fallbacks:
        anchor = "SDCARD_PATH=${SDCARD_PATH:-/mnt/sdcard}\n"
        if anchor not in text:
            raise RuntimeError(f"{source.name} is missing expected SDCARD_PATH fallback")
        fallbacks = (
            "XDG_RUNTIME_DIR=${XDG_RUNTIME_DIR:-/run/xylem/xdg}\n"
            "WAYLAND_DISPLAY=${WAYLAND_DISPLAY:-wayland-1}\n"
            "export XDG_RUNTIME_DIR WAYLAND_DISPLAY\n"
        )
        text = text.replace(anchor, fallbacks + anchor, 1)
    return text


def package_version(value: str) -> str:
    if not VERSION_RE.fullmatch(value) or any(
        int(component) > 9999 for component in value.split(".")
    ):
        raise argparse.ArgumentTypeError("must be an exact MAJOR.MINOR.PATCH")
    return value


def copy_archive_member(package: tarfile.TarFile, name: str, target: Path) -> None:
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts:
        raise RuntimeError(f"unsafe archive path: {name}")
    member = package.getmember(name)
    source = package.extractfile(member)
    if source is None or not member.isfile():
        raise RuntimeError(f"archive member is not a file: {name}")
    target.parent.mkdir(parents=True, exist_ok=True)
    with source, target.open("wb") as output:
        shutil.copyfileobj(source, output)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--platform", choices=PLATFORMS, default="mlp1")
    parser.add_argument("--pak-version", type=package_version)
    parser.add_argument("--min-leaf-version", type=package_version)
    args = parser.parse_args()
    is_xylem = args.platform.endswith("-xylem")
    if is_xylem:
        if args.min_leaf_version is not None:
            parser.error("--min-leaf-version is not used for Xylem packages")
    elif (args.pak_version is None) != (args.min_leaf_version is None):
        parser.error("--pak-version and --min-leaf-version must be supplied together")

    package_dir = ROOT / "build" / args.platform / "package" / "Syncthing.pak"
    archive_path = (
        ROOT / "dist" / f"Syncthing.{args.platform}.pak.zip"
        if is_xylem
        else ROOT / "build" / "mlp1" / "Syncthing.mlp1.pak.zip"
    )
    controller = (
        ROOT / "build" / "xylem" / "bin" / "leaf-syncthing"
        if is_xylem
        else ROOT / "build" / "mlp1" / "bin" / "leaf-syncthing"
    )
    ui = ROOT / "build" / args.platform / "bin" / "leaf-syncthing-ui"
    floor = ROOT / "build" / args.platform / "bin" / "leaf-syncthing-floor"

    lock = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
    version = lock["version"]
    binary_archive = UPSTREAM_DIR / lock["binary"]["name"]
    if not all(path.is_file() for path in (binary_archive, controller, ui, floor)):
        raise SystemExit("verified upstream, controller, or device UI binary is missing")

    if package_dir.parent.exists():
        shutil.rmtree(package_dir.parent)
    package_dir.mkdir(parents=True)
    archive_root = f"syncthing-linux-arm64-{version}"
    with tarfile.open(binary_archive, "r:gz") as package:
        copy_archive_member(package, f"{archive_root}/syncthing", package_dir / "bin" / "syncthing")
        copy_archive_member(package, f"{archive_root}/LICENSE.txt", package_dir / "licenses" / "Syncthing-MPL-2.0.txt")

    shutil.copy2(controller, package_dir / "bin" / "leaf-syncthing")
    shutil.copy2(ui, package_dir / "bin" / "leaf-syncthing-ui")
    shutil.copy2(floor, package_dir / "bin" / "leaf-syncthing-floor")
    if is_xylem:
        board = args.platform.removesuffix("-xylem")
        (package_dir / "launch.sh").write_text(
            render_xylem_script(ROOT / "launch.sh", board, add_wayland_fallbacks=True),
            encoding="utf-8",
        )
        (package_dir / "service.sh").write_text(
            render_xylem_script(ROOT / "service.sh", board, add_wayland_fallbacks=False),
            encoding="utf-8",
        )
    else:
        shutil.copy2(ROOT / "launch.sh", package_dir / "launch.sh")
        shutil.copy2(ROOT / "service.sh", package_dir / "service.sh")
    (package_dir / "lib").mkdir()
    shutil.copy2(
        ROOT / "lib" / "leaf-version-gate.sh",
        package_dir / "lib" / "leaf-version-gate.sh",
    )
    manifest = json.loads((ROOT / "pak.json").read_text(encoding="utf-8"))
    manifest["platform"] = args.platform
    if args.pak_version is not None:
        manifest["name"] = "Syncthing"
        manifest["description"] = "Optional managed Syncthing service for Leaf."
        manifest["pak_version"] = args.pak_version
        if not is_xylem:
            manifest["min_leaf_version"] = args.min_leaf_version
    if is_xylem:
        manifest.pop("min_leaf_version", None)
    (package_dir / "pak.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    shutil.copy2(ROOT / "LICENSE", package_dir / "licenses" / "Leaf-Syncthing-Pak-MIT.txt")
    shutil.copy2(ROOT / "third_party" / "qrcodegen.LICENSE", package_dir / "licenses" / "qrcodegen-MIT.txt")
    shutil.copy2(LOCK_PATH, package_dir / "licenses" / LOCK_PATH.name)
    for executable in (
        package_dir / "launch.sh",
        package_dir / "service.sh",
        package_dir / "bin" / "syncthing",
        package_dir / "bin" / "leaf-syncthing",
        package_dir / "bin" / "leaf-syncthing-ui",
        package_dir / "bin" / "leaf-syncthing-floor",
    ):
        executable.chmod(0o755)

    archive_path.parent.mkdir(parents=True, exist_ok=True)
    if archive_path.exists():
        archive_path.unlink()
    with zipfile.ZipFile(archive_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as output:
        for path in sorted(package_dir.rglob("*")):
            if not path.is_file():
                continue
            relative = PurePosixPath(package_dir.name) / path.relative_to(package_dir)
            mode = 0o755 if path.stat().st_mode & stat.S_IXUSR else 0o644
            info = zipfile.ZipInfo(str(relative), date_time=(1980, 1, 1, 0, 0, 0))
            info.external_attr = (stat.S_IFREG | mode) << 16
            info.create_system = 3
            output.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)

    installed = sum(path.stat().st_size for path in package_dir.rglob("*") if path.is_file())
    print(f"package={package_dir}")
    print(f"archive={archive_path}")
    print(f"installed_bytes={installed}")


if __name__ == "__main__":
    main()
