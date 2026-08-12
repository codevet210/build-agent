"""Reading the project into context, and writing generated files back out.

Every write goes through `resolve_inside`, so a model that returns
`../../etc/passwd` gets an exception rather than a file.
"""

from __future__ import annotations

from pathlib import Path

from .models import FileChange

IGNORED_DIRS = {
    ".git", "node_modules", ".next", "dist", "build",
    ".venv", "venv", "__pycache__", ".pytest_cache",
}

# Never worth a single token: lockfiles, vendored worker code, and the agent's
# own artifacts. A 164 KB package-lock.json alone exceeds MAX_CONTEXT_CHARS, so
# leaving it in pushed every source file out of the snapshot entirely.
SNAPSHOT_EXCLUDED_FILES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "bun.lockb",
    ".agent-plan.json",
    ".agent-report.json",
    "mockServiceWorker.js",
}

MAX_TEXT_FILE_BYTES = 200_000
MAX_CONTEXT_CHARS = 120_000

# Source is what the model reasons about, so it is laid down before configs and
# docs and never loses budget to them.
SNAPSHOT_PRIORITY_DIRS = ("src/",)


def resolve_inside(root: Path, relative: str) -> Path:
    """Resolve a project-relative path, rejecting traversal outside root."""
    root = root.resolve()
    candidate = (root / relative).resolve()
    if candidate != root and root not in candidate.parents:
        raise ValueError(f"Unsafe path outside project: {relative}")
    return candidate


def copy_template(template: Path, output: Path) -> None:
    """Copy the boilerplate. Refuses to overwrite an existing directory."""
    import shutil

    if not template.is_dir():
        raise SystemExit(f"Template directory does not exist: {template}")
    if output.exists():
        raise SystemExit(
            f"Output already exists: {output}\n"
            "Use a new directory or delete the existing one explicitly."
        )
    output.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(template, output)


def is_probably_text(path: Path) -> bool:
    try:
        if path.stat().st_size > MAX_TEXT_FILE_BYTES:
            return False
        return b"\x00" not in path.read_bytes()
    except OSError:
        return False


def project_snapshot(root: Path) -> str:
    """Render a bounded text view of the project for the model.

    Source files are emitted first so that if the budget runs out it is docs
    and configs that get dropped, never the code being reasoned about.
    """
    chunks: list[str] = []
    used = 0

    candidates = [
        path for path in root.rglob("*")
        if path.is_file()
        and not any(part in IGNORED_DIRS for part in path.parts)
    ]

    def rank(path: Path) -> tuple[int, str]:
        rel = path.relative_to(root).as_posix()
        return (0 if rel.startswith(SNAPSHOT_PRIORITY_DIRS) else 1), rel

    for path in sorted(candidates, key=rank):
        rel = path.relative_to(root).as_posix()
        if rel in SNAPSHOT_EXCLUDED_FILES or path.name in SNAPSHOT_EXCLUDED_FILES:
            continue
        if not is_probably_text(path):
            continue

        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue

        chunk = f"\n===== FILE: {rel} =====\n{text}\n"
        if used + len(chunk) > MAX_CONTEXT_CHARS:
            remaining = MAX_CONTEXT_CHARS - used
            if remaining > 1000:
                chunks.append(chunk[:remaining])
            chunks.append("\n[Snapshot truncated]\n")
            break
        chunks.append(chunk)
        used += len(chunk)

    return "".join(chunks)


def snapshot_files(root: Path, paths: list[str]) -> dict[str, str]:
    """Capture named files verbatim, skipping any that are missing."""
    snapshots: dict[str, str] = {}
    for rel in paths:
        path = root / rel
        if path.is_file():
            snapshots[rel] = path.read_text(encoding="utf-8")
    return snapshots


def apply_changes(root: Path, changes: list[FileChange]) -> None:
    """Write a model's file changes to disk."""
    for change in changes:
        target = resolve_inside(root, change.path)
        target.parent.mkdir(parents=True, exist_ok=True)

        action = change.action
        if action == "create" and target.exists():
            print(f"  note: treating create as replace for existing {change.path}")
            action = "replace"

        target.write_text(change.content, encoding="utf-8")
        print(f"  {action} {change.path}")
