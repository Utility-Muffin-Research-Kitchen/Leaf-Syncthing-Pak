#!/usr/bin/env python3
"""Reject drift between the Syncthing release lock and package metadata."""

from __future__ import annotations

import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
VERSION_RE = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")
COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
DIGEST_IMAGE_RE = re.compile(r"^[^@\s]+@sha256:[0-9a-f]{64}$")
XYLEM_PLATFORMS = ("mlp1-xylem", "rgdsplus-xylem")


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"release metadata: {message}")


def main() -> None:
    lock = load(ROOT / "release-lock.json")
    require(lock.get("schema") == 1, "unsupported release-lock schema")
    for field in ("pak_version", "floor_version", "min_leaf_version"):
        value = lock.get(field, "")
        require(isinstance(value, str) and VERSION_RE.fullmatch(value) is not None,
                f"{field} must be MAJOR.MINOR.PATCH")
    require(tuple(map(int, lock["floor_version"].split("."))) <
            tuple(map(int, lock["pak_version"].split("."))),
            "floor_version must be older than pak_version")
    require(lock.get("go_version") == "1.22.12", "unexpected Go release toolchain")
    require(
        isinstance(lock.get("xylem_catastrophe_commit"), str)
        and COMMIT_RE.fullmatch(lock["xylem_catastrophe_commit"]) is not None,
        "xylem_catastrophe_commit must be a 40-character git commit hash",
    )
    require(
        isinstance(lock.get("xylem_toolchain_image"), str)
        and DIGEST_IMAGE_RE.fullmatch(lock["xylem_toolchain_image"]) is not None,
        "xylem_toolchain_image must be pinned by sha256 digest",
    )

    upstream_path = ROOT / lock.get("upstream_lock", "")
    require(upstream_path.parent == ROOT / "upstream" and upstream_path.is_file(),
            "upstream_lock must name a checked-in upstream lock")
    upstream = load(upstream_path)
    require(upstream.get("schema") == 1, "unsupported upstream lock schema")
    require(upstream.get("version", "").startswith("v"),
            "upstream version must be a release tag")

    manifest = load(ROOT / "pak.json")
    require(manifest.get("id") == "org.umrk.syncthing", "runtime id mismatch")
    require(manifest.get("name") == "Syncthing", "runtime name is not production")
    require(manifest.get("pak_version") == lock["pak_version"],
            "runtime pak_version does not match release-lock")
    require(manifest.get("min_leaf_version") == lock["min_leaf_version"],
            "runtime min_leaf_version does not match release-lock")
    require(isinstance(manifest.get("service"), dict), "real runtime has no service")

    catalog = load(ROOT / "pakrat.json")
    require(catalog.get("id") == manifest["id"], "Pak Rat id mismatch")
    packages = catalog.get("leaf", {}).get("packages", [])
    expected_platforms = ("mlp1", *XYLEM_PLATFORMS)
    require(isinstance(packages, list) and len(packages) == len(expected_platforms),
            f"Pak Rat metadata must have exactly {len(expected_platforms)} packages")
    package = packages[0]
    require(package.get("platform") == "mlp1", "Pak Rat platform mismatch")
    require(package.get("version") == lock["pak_version"],
            "Pak Rat version does not match release-lock")
    require(package.get("min_leaf_version") == lock["min_leaf_version"],
            "Pak Rat minimum does not match release-lock")
    require(package.get("artifact_name") == "Syncthing.mlp1.pak.zip",
            "unexpected Pak Rat artifact name")
    require(package.get("install_name") == "Syncthing.pak",
            "unexpected Pak Rat install name")
    require(package.get("build_command") ==
            ["make", "package-platform", "PLATFORM=mlp1"],
            "Pak Rat build command mismatch")

    for index, platform in enumerate(XYLEM_PLATFORMS, start=1):
        entry = packages[index]
        require(entry.get("platform") == platform,
                f"Pak Rat platform mismatch at index {index}")
        require(entry.get("version") == lock["pak_version"],
                f"Pak Rat version for {platform} does not match release-lock")
        require("min_leaf_version" not in entry,
                f"Pak Rat {platform} entry should not set min_leaf_version")
        require(entry.get("artifact_name") == f"Syncthing.{platform}.pak.zip",
                f"unexpected Pak Rat artifact name for {platform}")
        require(entry.get("install_name") == "Syncthing.pak",
                f"unexpected Pak Rat install name for {platform}")
        require(entry.get("runtime_manifest_path") == "pak.json",
                f"unexpected Pak Rat runtime_manifest_path for {platform}")
        require(entry.get("package_dir") == f"build/{platform}/package/Syncthing.pak",
                f"unexpected Pak Rat package_dir for {platform}")
        require(entry.get("build_command") ==
                ["make", "package-platform", f"PLATFORM={platform}"],
                f"Pak Rat build command mismatch for {platform}")

    floor_template = load(ROOT / "floor" / "pak.json.in")
    require(floor_template.get("pak_version") == "@PAK_VERSION@",
            "floor manifest lost its version placeholder")
    require("min_leaf_version" not in floor_template and "service" not in floor_template,
            "floor manifest must remain ungated and inert")

    for version in (lock["floor_version"], lock["pak_version"]):
        require((ROOT / "docs" / f"release-notes-v{version}.md").is_file(),
                f"missing release notes for v{version}")

    print(
        "release metadata: "
        f"floor={lock['floor_version']} real={lock['pak_version']} "
        f"leaf>={lock['min_leaf_version']} upstream={upstream['version']}"
    )


if __name__ == "__main__":
    main()
