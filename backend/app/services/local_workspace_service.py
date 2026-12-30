"""Local Workspace discovery, .gitignore-aware file filtering, language/framework detection,
and incremental change tracking. Never modifies or executes user source code."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from pathlib import Path
from typing import Any

import pathspec

from app.core.config import settings

# Mandatory excluded directories & generated artifacts
EXCLUDED_DIRS: set[str] = {
    ".git",
    "node_modules",
    ".venv",
    "venv",
    "env",
    "__pycache__",
    "dist",
    "build",
    ".next",
    ".nuxt",
    ".svelte-kit",
    ".cache",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".tox",
    ".nox",
    "target",
    "vendor",
    "coverage",
    "htmlcov",
    ".idea",
    ".vscode",
    ".gradle",
    ".terraform",
    "out",
    "bin",
    "obj",
    "Pods",
    ".eggs",
}

EXCLUDED_EXTENSIONS: set[str] = {
    ".png", ".jpg", ".jpeg", ".gif", ".bmp", ".ico", ".svg", ".webp",
    ".mp3", ".mp4", ".wav", ".avi", ".mov", ".pdf", ".doc", ".docx",
    ".zip", ".tar", ".gz", ".bz2", ".xz", ".7z", ".rar", ".whl", ".jar", ".war",
    ".so", ".dll", ".dylib", ".exe", ".o", ".a", ".class", ".pyc", ".pyo",
    ".wasm", ".ttf", ".otf", ".woff", ".woff2", ".eot", ".sqlite", ".sqlite3", ".db",
    ".map", ".min.js", ".min.css", ".lock",
}

EXCLUDED_FILENAMES: set[str] = {
    ".env",
    ".env.local",
    ".env.production",
    ".env.development",
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "poetry.lock",
    "uv.lock",
    "Cargo.lock",
    "composer.lock",
    "Gemfile.lock",
    "id_rsa",
    "id_ed25519",
    "credentials.json",
    "secrets.json",
    ".npmrc",
    ".pypirc",
}

SENSITIVE_EXTENSIONS: set[str] = {".pem", ".key", ".p12", ".pfx", ".jks", ".keystore"}

EXTENSION_LANGUAGE_MAP: dict[str, str] = {
    ".py": "python",
    ".pyi": "python",
    ".js": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".jsx": "javascript",
    ".ts": "typescript",
    ".tsx": "tsx",
    ".mts": "typescript",
    ".java": "java",
    ".go": "go",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".cxx": "cpp",
    ".hpp": "cpp",
    ".h": "cpp",
    ".c": "cpp",
    ".cs": "c_sharp",
    ".rs": "rust",
    ".php": "php",
    ".sql": "sql",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".json": "json",
    ".toml": "toml",
    ".md": "markdown",
    ".prisma": "prisma",
    ".graphql": "graphql",
    ".gql": "graphql",
    ".proto": "protobuf",
    ".dockerfile": "dockerfile",
    ".tf": "terraform",
    ".hcl": "terraform",
    ".vue": "vue",
    ".svelte": "svelte",
    ".kt": "kotlin",
    ".scala": "scala",
    ".rb": "ruby",
}


def detect_language(path: Path) -> str | None:
    name_lower = path.name.lower()
    if name_lower == "dockerfile" or name_lower.startswith("dockerfile."):
        return "dockerfile"
    if name_lower in ("makefile", "gnumakefile"):
        return "makefile"
    return EXTENSION_LANGUAGE_MAP.get(path.suffix.lower())


def _safe_git_read(repo_dir: Path, args: list[str]) -> str | None:
    try:
        res = subprocess.run(
            ["git", "-c", "core.hooksPath=/dev/null", *args],
            cwd=str(repo_dir),
            capture_output=True,
            text=True,
            timeout=10,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        )
        if res.returncode == 0:
            return res.stdout.strip()
    except Exception:
        pass
    return None


def _parse_gitmodules(repo_dir: Path) -> set[Path]:
    gitmodules = repo_dir / ".gitmodules"
    submodules: set[Path] = set()
    if not gitmodules.is_file():
        return submodules
    try:
        content = gitmodules.read_text(encoding="utf-8", errors="ignore")
        for match in re.finditer(r"^\s*path\s*=\s*(.+)$", content, re.MULTILINE):
            sub_path = (repo_dir / match.group(1).strip()).resolve()
            submodules.add(sub_path)
    except Exception:
        pass
    return submodules


def _load_gitignore(root_dir: Path) -> pathspec.PathSpec | None:
    gitignore = root_dir / ".gitignore"
    if not gitignore.is_file():
        return None
    try:
        lines = gitignore.read_text(encoding="utf-8", errors="ignore").splitlines()
        return pathspec.PathSpec.from_lines("gitignore", lines)
    except Exception:
        return None


def _is_binary_file(path: Path) -> bool:
    try:
        with path.open("rb") as f:
            chunk = f.read(4096)
        return b"\x00" in chunk
    except OSError:
        return True


def is_file_excluded(rel_path: str, file_path: Path, gitignore: pathspec.PathSpec | None = None) -> bool:
    name = file_path.name
    name_lower = name.lower()
    if name_lower in EXCLUDED_FILENAMES or name_lower.startswith(".env."):
        return True
    suffix = file_path.suffix.lower()
    if suffix in EXCLUDED_EXTENSIONS or suffix in SENSITIVE_EXTENSIONS:
        return True
    if name_lower.endswith(".min.js") or name_lower.endswith(".min.css"):
        return True
    if any(part in EXCLUDED_DIRS for part in file_path.parts):
        return True
    if gitignore and gitignore.match_file(rel_path):
        return True
    try:
        size = file_path.stat().st_size
        if size == 0 or size > settings.MAX_FILE_SIZE_BYTES:
            return True
    except OSError:
        return True
    if _is_binary_file(file_path):
        return True
    return False


def detect_frameworks(repo_dir: Path) -> list[str]:
    """Detect frameworks and technologies across ecosystems via pluggable detectors (read-only)."""
    from app.services.analyzers.frameworks import detect_project_frameworks

    return detect_project_frameworks(repo_dir)


def collect_repo_files(repo_dir: Path, max_files: int | None = None) -> list[dict[str, Any]]:
    """Walk a repository directory respecting .gitignore and mandatory exclusions."""
    limit = max_files or settings.MAX_FILES_PER_REPO
    gitignore = _load_gitignore(repo_dir)
    files: list[dict[str, Any]] = []

    for dirpath, dirnames, filenames in os.walk(repo_dir):
        current = Path(dirpath)
        # Prune excluded directories & nested git repos (handled as separate repo entries)
        pruned: list[str] = []
        for d in sorted(dirnames):
            if d in EXCLUDED_DIRS:
                continue
            sub = current / d
            if sub != repo_dir and (sub / ".git").exists():
                continue
            rel_dir = sub.relative_to(repo_dir).as_posix() + "/"
            if gitignore and gitignore.match_file(rel_dir):
                continue
            pruned.append(d)
        dirnames[:] = pruned

        for fname in sorted(filenames):
            fpath = current / fname
            rel_path = fpath.relative_to(repo_dir).as_posix()
            if is_file_excluded(rel_path, fpath, gitignore):
                continue
            lang = detect_language(fpath)
            if not lang:
                continue
            try:
                st = fpath.stat()
            except OSError:
                continue
            files.append(
                {
                    "abs_path": fpath,
                    "rel_path": rel_path,
                    "language": lang,
                    "size": st.st_size,
                    "mtime_ns": st.st_mtime_ns,
                }
            )
            if len(files) >= limit:
                return files

    return files


def discover_local_repositories(root_path_str: str, max_depth: int = 4) -> dict[str, Any]:
    """Recursively discover Git repositories (including nested repos and submodules) in a local directory."""
    root = Path(root_path_str).expanduser().resolve()
    if not root.exists() or not root.is_dir():
        raise ValueError(f"Directory does not exist or is not accessible: {root_path_str}")

    discovered: list[dict[str, Any]] = []
    seen_paths: set[Path] = set()
    known_submodules: dict[Path, Path] = {}  # submodule_path -> parent_repo_path

    def _inspect_git_dir(repo_dir: Path, is_submodule: bool = False, parent_path: str | None = None) -> dict[str, Any]:
        branch = _safe_git_read(repo_dir, ["rev-parse", "--abbrev-ref", "HEAD"]) or "HEAD"
        commit_sha = _safe_git_read(repo_dir, ["rev-parse", "HEAD"])
        remote_origin = _safe_git_read(repo_dir, ["config", "--get", "remote.origin.url"])
        # Strip embedded credentials from remote origin if any
        if remote_origin:
            remote_origin = re.sub(r"https?://[^@\s]+@", "https://", remote_origin)

        # Quick language & file count summary
        files = collect_repo_files(repo_dir, max_files=600)
        lang_counts: dict[str, int] = {}
        for f in files:
            lang = f["language"]
            if lang not in ("json", "yaml", "toml", "markdown"):
                lang_counts[lang] = lang_counts.get(lang, 0) + 1
        primary_lang = max(lang_counts, key=lang_counts.get) if lang_counts else (files[0]["language"] if files else None)
        frameworks = detect_frameworks(repo_dir)

        rel_display = repo_dir.relative_to(root).as_posix() if repo_dir != root else "."
        return {
            "name": repo_dir.name,
            "relative_path": rel_display,
            "local_path": str(repo_dir),
            "current_branch": branch,
            "default_branch": branch,
            "commit_sha": commit_sha,
            "remote_origin": remote_origin,
            "is_submodule": is_submodule,
            "parent_path": parent_path,
            "primary_language": primary_lang,
            "languages": lang_counts,
            "frameworks": frameworks,
            "file_count": len(files),
        }

    root_gitignore = _load_gitignore(root) if (root / ".git").exists() else None

    for dirpath, dirnames, _filenames in os.walk(root):
        current = Path(dirpath).resolve()
        try:
            depth = len(current.relative_to(root).parts)
        except ValueError:
            depth = 0

        git_marker = current / ".git"
        if git_marker.exists() and current not in seen_paths:
            seen_paths.add(current)
            # Record any declared submodules inside this repository
            for sub_p in _parse_gitmodules(current):
                known_submodules[sub_p] = current
            is_sub = current in known_submodules or git_marker.is_file()
            parent_p = str(known_submodules[current]) if current in known_submodules else None
            discovered.append(_inspect_git_dir(current, is_submodule=is_sub, parent_path=parent_p))

        if depth >= max_depth:
            dirnames[:] = []
            continue

        kept_dirs: list[str] = []
        for d in sorted(dirnames):
            if d in EXCLUDED_DIRS:
                continue
            sub_dir = (current / d).resolve()
            # Respect parent repo's .gitignore (e.g. skip ignored runtime dirs like `data/repos/`) unless it's a declared submodule!
            if root_gitignore and sub_dir not in known_submodules:
                try:
                    rel_dir = sub_dir.relative_to(root).as_posix() + "/"
                    if root_gitignore.match_file(rel_dir):
                        continue
                except ValueError:
                    pass
            kept_dirs.append(d)
        dirnames[:] = kept_dirs

    # If the selected folder itself has source files even without .git, treat it as a single local folder repo
    if not discovered:
        files = collect_repo_files(root, max_files=600)
        if files:
            lang_counts: dict[str, int] = {}
            for f in files:
                lang = f["language"]
                if lang not in ("json", "yaml", "toml", "markdown"):
                    lang_counts[lang] = lang_counts.get(lang, 0) + 1
            primary_lang = max(lang_counts, key=lang_counts.get) if lang_counts else files[0]["language"]
            discovered.append(
                {
                    "name": root.name,
                    "relative_path": ".",
                    "local_path": str(root),
                    "current_branch": "local",
                    "default_branch": "local",
                    "commit_sha": None,
                    "remote_origin": None,
                    "is_submodule": False,
                    "parent_path": None,
                    "primary_language": primary_lang,
                    "languages": lang_counts,
                    "frameworks": detect_frameworks(root),
                    "file_count": len(files),
                }
            )

    return {
        "root_path": str(root),
        "workspace_name": root.name,
        "total_repositories": len(discovered),
        "repositories": discovered,
    }


def browse_local_directory(path_str: str | None = None) -> dict[str, Any]:
    """Safely browse local directories so users can pick a real folder in the UI."""
    target = Path(path_str).expanduser().resolve() if path_str else Path.home().resolve()
    if not target.exists() or not target.is_dir():
        target = Path.home().resolve()

    entries: list[dict[str, Any]] = []
    try:
        for child in sorted(target.iterdir(), key=lambda p: p.name.lower()):
            if child.name.startswith(".") and child.name not in (".", ".."):
                continue
            if not child.is_dir():
                continue
            if child.name in EXCLUDED_DIRS:
                continue
            is_git = (child / ".git").exists()
            has_child_git = False
            if not is_git:
                try:
                    for sub in child.iterdir():
                        if sub.is_dir() and (sub / ".git").exists():
                            has_child_git = True
                            break
                except OSError:
                    pass
            entries.append(
                {
                    "name": child.name,
                    "path": str(child),
                    "is_git_repo": is_git,
                    "contains_git_repos": has_child_git,
                }
            )
    except PermissionError:
        pass

    parent = str(target.parent) if target.parent != target else None
    return {
        "current_path": str(target),
        "parent_path": parent,
        "is_git_repo": (target / ".git").exists(),
        "directories": entries[:150],
    }


def build_scan_manifest_and_diff(
    repo_dir: Path, previous_manifest: dict[str, Any] | None = None
) -> tuple[dict[str, dict[str, Any]], dict[str, list[str]]]:
    """Build current file manifest and detect added, modified, and deleted files since previous scan."""
    files = collect_repo_files(repo_dir)
    prev = previous_manifest or {}
    new_manifest: dict[str, dict[str, Any]] = {}
    added: list[str] = []
    modified: list[str] = []

    for f in files:
        rel = f["rel_path"]
        try:
            raw = f["abs_path"].read_bytes()
            sha = hashlib.sha256(raw).hexdigest()[:16]
        except OSError:
            continue
        new_manifest[rel] = {"mtime_ns": f["mtime_ns"], "size": f["size"], "sha": sha}
        if rel not in prev:
            added.append(rel)
        elif prev[rel].get("sha") != sha:
            modified.append(rel)

    deleted = [rel for rel in prev.keys() if rel not in new_manifest]
    return new_manifest, {"added": added, "modified": modified, "deleted": deleted}
