"""Deterministic repairs for build-config damage.

Models like to "improve" build tooling, and a broken tsconfig or a dropped path
alias fails every downstream gate at once. These checks are cheap, run after
every write, and cover the failure modes actually observed rather than being
general-purpose validation.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from .filesystem import is_probably_text

GUARDED_CONFIG_FILES = ("tsconfig.json", "package.json", "vite.config.ts")

PATH_ALIAS_IMPORT_MARKERS = (
    'from "@/',
    "from '@/",
    'import("@/',
    "import('@/",
)


def snapshot_config_files(root: Path) -> dict[str, str]:
    """Capture pristine config files so broken edits can be reverted."""
    snapshots: dict[str, str] = {}
    for name in GUARDED_CONFIG_FILES:
        path = root / name
        if path.is_file():
            snapshots[name] = path.read_text(encoding="utf-8")
    return snapshots


def tsconfig_reference_errors(root: Path, content: str) -> list[str]:
    try:
        data = json.loads(content)
    except json.JSONDecodeError as exc:
        return [f"invalid JSON: {exc}"]

    errors: list[str] = []
    for ref in data.get("references", []):
        rel = ref.get("path")
        if rel and not (root / rel).is_file():
            errors.append(f"references missing file: {rel}")
    return errors


def fix_build_script_for_single_tsconfig(root: Path) -> None:
    """`tsc -b` cannot work once project references are gone."""
    package_path = root / "package.json"
    if not package_path.is_file():
        return

    try:
        package = json.loads(package_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return

    scripts = package.get("scripts", {})
    build = scripts.get("build", "")
    if "tsc -b" not in build:
        return

    scripts["build"] = build.replace("tsc -b", "tsc --noEmit", 1)
    package["scripts"] = scripts
    package_path.write_text(json.dumps(package, indent=2) + "\n", encoding="utf-8")
    print("  guard: updated package.json build script for single-file tsconfig")


def project_uses_path_alias(root: Path) -> bool:
    src = root / "src"
    if not src.is_dir():
        return False
    for path in src.rglob("*"):
        if not path.is_file() or not is_probably_text(path):
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if any(marker in text for marker in PATH_ALIAS_IMPORT_MARKERS):
            return True
    return False


def config_has_at_alias(content: str) -> bool:
    return '"@"' in content or "'@'" in content or '"@/*"' in content


def ensure_vite_path_alias(root: Path, template_snapshots: dict[str, str]) -> None:
    """Restore `resolve.alias` if the template had it and generated code needs it."""
    if not config_has_at_alias(template_snapshots.get("vite.config.ts", "")):
        return
    if not project_uses_path_alias(root):
        return

    vite_path = root / "vite.config.ts"
    if not vite_path.is_file():
        return

    content = vite_path.read_text(encoding="utf-8")
    if config_has_at_alias(content) or "resolve:" in content:
        return

    if "node:path" not in content:
        for marker, addition in (
            ("import react from '@vitejs/plugin-react'",
             "\nimport { resolve } from 'node:path'"),
            ('import react from "@vitejs/plugin-react"',
             '\nimport { resolve } from "node:path"'),
        ):
            if marker in content:
                content = content.replace(marker, marker + addition, 1)
                break
        else:
            content = "import { resolve } from 'node:path'\n" + content

    alias_block = """  resolve: {
    alias: {
      "@": resolve(__dirname, "src"),
    },
  },
"""
    content, replaced = re.subn(
        r"(plugins:\s*\[[^\]]*\],?\s*\n)",
        r"\1" + alias_block,
        content,
        count=1,
    )
    if replaced == 0:
        return

    vite_path.write_text(content, encoding="utf-8")
    print("  guard: restored vite @ path alias")


def ensure_tsconfig_path_alias(root: Path, template_snapshots: dict[str, str]) -> None:
    """Restore the `@/*` path mapping if an edit dropped it."""
    template_ts = template_snapshots.get("tsconfig.json")
    if not template_ts:
        return
    try:
        template_data = json.loads(template_ts)
    except json.JSONDecodeError:
        return

    template_paths = template_data.get("compilerOptions", {}).get("paths", {})
    if "@/*" not in template_paths or not project_uses_path_alias(root):
        return

    tsconfig_path = root / "tsconfig.json"
    if not tsconfig_path.is_file():
        return

    try:
        data = json.loads(tsconfig_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return

    compiler = data.setdefault("compilerOptions", {})
    if "@/*" in compiler.get("paths", {}):
        return

    compiler["baseUrl"] = template_data.get("compilerOptions", {}).get("baseUrl", ".")
    compiler["paths"] = template_paths
    tsconfig_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print("  guard: restored tsconfig @/* path mapping")


def guard_project_integrity(root: Path, template_snapshots: dict[str, str]) -> None:
    """Revert or repair known-broken config edits."""
    tsconfig_path = root / "tsconfig.json"
    if tsconfig_path.is_file():
        errors = tsconfig_reference_errors(
            root, tsconfig_path.read_text(encoding="utf-8")
        )
        if errors and "tsconfig.json" in template_snapshots:
            tsconfig_path.write_text(
                template_snapshots["tsconfig.json"], encoding="utf-8"
            )
            print(f"  guard: reverted tsconfig.json ({errors[0]})")
            fix_build_script_for_single_tsconfig(root)

    ensure_vite_path_alias(root, template_snapshots)
    ensure_tsconfig_path_alias(root, template_snapshots)
