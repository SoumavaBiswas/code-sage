"""GitHub REST API integration, safe repository cloning/syncing, and branch diffing."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any

import httpx

from app.core.config import settings
from app.core.logging import logger
from app.core.security import validate_github_url

GITHUB_API = "https://api.github.com"


class GitHubError(RuntimeError):
    def __init__(self, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.status_code = status_code


def _headers(token: str | None = None) -> dict[str, str]:
    effective = token or settings.GITHUB_TOKEN or None
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "CodeSage-Learning-Platform/1.0",
    }
    if effective:
        headers["Authorization"] = f"Bearer {effective}"
    return headers


def _check_rate_limit(resp: httpx.Response) -> None:
    if resp.status_code == 403 and resp.headers.get("X-RateLimit-Remaining") == "0":
        reset_at = resp.headers.get("X-RateLimit-Reset", "soon")
        raise GitHubError(
            f"GitHub API rate limit exceeded (resets at epoch {reset_at}). Connect GitHub OAuth or add a GitHub token in Settings for higher limits.",
            status_code=429,
        )
    if resp.status_code == 401:
        raise GitHubError("GitHub authentication failed. Please reconnect GitHub or update your token in Settings.", status_code=401)
    if resp.status_code == 404:
        raise GitHubError(
            "GitHub repository or organization not found (or it is private and requires GitHub OAuth / token authorization).",
            status_code=404,
        )
    if resp.status_code >= 400:
        detail = ""
        try:
            detail = resp.json().get("message", "")
        except Exception:
            detail = resp.text[:200]
        raise GitHubError(f"GitHub API error ({resp.status_code}): {detail}", status_code=resp.status_code)


async def inspect_repository(url: str, token: str | None = None) -> dict[str, Any]:
    """Validate URL, retrieve repository metadata, default branch, languages, and branches."""
    owner, repo = validate_github_url(url, allow_org=False)
    assert repo is not None
    headers = _headers(token)

    async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
        repo_resp = await client.get(f"{GITHUB_API}/repos/{owner}/{repo}", headers=headers)
        _check_rate_limit(repo_resp)
        data = repo_resp.json()

        branches_resp = await client.get(
            f"{GITHUB_API}/repos/{owner}/{repo}/branches",
            headers=headers,
            params={"per_page": 50},
        )
        branches: list[str] = []
        if branches_resp.status_code == 200:
            branches = [b["name"] for b in branches_resp.json()]
        default_branch = data.get("default_branch", "main")
        if default_branch not in branches:
            branches.insert(0, default_branch)

        lang_resp = await client.get(f"{GITHUB_API}/repos/{owner}/{repo}/languages", headers=headers)
        languages = lang_resp.json() if lang_resp.status_code == 200 else {}

    return {
        "owner": owner,
        "name": data.get("name", repo),
        "full_name": data.get("full_name", f"{owner}/{repo}"),
        "url": data.get("html_url", f"https://github.com/{owner}/{repo}"),
        "description": data.get("description") or "",
        "default_branch": default_branch,
        "branches": branches,
        "is_private": bool(data.get("private", False)),
        "primary_language": data.get("language"),
        "languages": languages,
        "stars": data.get("stargazers_count", 0),
        "size_kb": data.get("size", 0),
        "updated_at": data.get("updated_at"),
    }


async def inspect_organization(org_input: str, token: str | None = None) -> dict[str, Any]:
    """Discover accessible repositories inside a GitHub organization (or user account)."""
    org_name, _ = validate_github_url(org_input, allow_org=True)
    headers = _headers(token)

    async with httpx.AsyncClient(timeout=25.0, follow_redirects=True) as client:
        org_resp = await client.get(f"{GITHUB_API}/orgs/{org_name}", headers=headers)
        is_user_fallback = False
        if org_resp.status_code == 404:
            # Allow inspecting a GitHub user's repos if someone enters a personal account
            org_resp = await client.get(f"{GITHUB_API}/users/{org_name}", headers=headers)
            is_user_fallback = True
        _check_rate_limit(org_resp)
        org_info = org_resp.json()

        repos_endpoint = (
            f"{GITHUB_API}/users/{org_name}/repos"
            if is_user_fallback
            else f"{GITHUB_API}/orgs/{org_name}/repos"
        )
        repos_resp = await client.get(
            repos_endpoint,
            headers=headers,
            params={"per_page": 100, "sort": "updated", "type": "all"},
        )
        _check_rate_limit(repos_resp)
        raw_repos = repos_resp.json()

    repos: list[dict[str, Any]] = []
    for r in raw_repos:
        if r.get("archived"):
            continue
        repos.append(
            {
                "name": r["name"],
                "full_name": r["full_name"],
                "url": r["html_url"],
                "description": r.get("description") or "",
                "default_branch": r.get("default_branch", "main"),
                "is_private": bool(r.get("private", False)),
                "primary_language": r.get("language"),
                "stars": r.get("stargazers_count", 0),
                "size_kb": r.get("size", 0),
                "updated_at": r.get("updated_at"),
            }
        )

    return {
        "org": org_name,
        "name": org_info.get("name") or org_name,
        "description": org_info.get("description") or org_info.get("bio") or "",
        "avatar_url": org_info.get("avatar_url"),
        "html_url": org_info.get("html_url", f"https://github.com/{org_name}"),
        "total_repos": len(repos),
        "repositories": repos,
    }


def _safe_git_env(token: str | None = None) -> dict[str, str]:
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_ASKPASS"] = "echo"
    return env


def _run_git(args: list[str], cwd: Path | None = None, timeout: int = 120) -> subprocess.CompletedProcess[str]:
    cmd = ["git", "-c", "core.hooksPath=/dev/null", "-c", "protocol.file.allow=never", *args]
    return subprocess.run(
        cmd,
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        timeout=timeout,
        env=_safe_git_env(),
    )


def clone_or_sync_repository(
    project_id: str,
    repo_name: str,
    repo_url: str,
    branch: str | None = None,
    token: str | None = None,
) -> dict[str, Any]:
    """Safely clone or pull a GitHub repository into managed storage (never executes hooks)."""
    owner, clean_repo = validate_github_url(repo_url, allow_org=False)
    assert clean_repo is not None

    safe_dirname = re.sub(r"[^A-Za-z0-9_.-]+", "_", f"{owner}__{repo_name or clean_repo}")
    target_dir = settings.repo_storage_path / project_id / safe_dirname
    target_dir.parent.mkdir(parents=True, exist_ok=True)

    effective_token = token or settings.GITHUB_TOKEN or None
    if effective_token:
        clone_url = f"https://x-access-token:{effective_token}@github.com/{owner}/{clean_repo}.git"
    else:
        clone_url = f"https://github.com/{owner}/{clean_repo}.git"

    prev_sha: str | None = None
    if (target_dir / ".git").exists():
        prev_res = _run_git(["rev-parse", "HEAD"], cwd=target_dir, timeout=15)
        if prev_res.returncode == 0:
            prev_sha = prev_res.stdout.strip()
        # Update remote URL temporarily for authenticated fetch, then strip token from config
        _run_git(["remote", "set-url", "origin", clone_url], cwd=target_dir, timeout=15)
        fetch_args = ["fetch", "--depth", "50", "origin"]
        if branch:
            fetch_args.append(branch)
        fetch_res = _run_git(fetch_args, cwd=target_dir, timeout=120)
        _run_git(["remote", "set-url", "origin", f"https://github.com/{owner}/{clean_repo}.git"], cwd=target_dir, timeout=15)
        if fetch_res.returncode != 0:
            logger.warning("git_fetch_failed", repo=repo_url, stderr=fetch_res.stderr[:300])
        else:
            if branch:
                _run_git(["checkout", "-B", branch, f"origin/{branch}"], cwd=target_dir, timeout=30)
            else:
                _run_git(["reset", "--hard", "FETCH_HEAD"], cwd=target_dir, timeout=30)
    else:
        clone_args = ["clone", "--depth", "50", "--no-single-branch"]
        if branch:
            clone_args.extend(["--branch", branch])
        clone_args.extend([clone_url, str(target_dir)])
        res = _run_git(clone_args, timeout=180)
        if res.returncode != 0 and branch:
            # Retry without --branch if branch was not found or default
            res = _run_git(["clone", "--depth", "50", clone_url, str(target_dir)], timeout=180)
        if res.returncode != 0:
            # Redact token if present in stderr
            err_msg = res.stderr.replace(effective_token, "[REDACTED]") if effective_token else res.stderr
            raise GitHubError(f"Failed to clone repository: {err_msg.strip()[:400]}", status_code=400)
        # Immediately strip any token from .git/config
        _run_git(["remote", "set-url", "origin", f"https://github.com/{owner}/{clean_repo}.git"], cwd=target_dir, timeout=15)

    head_sha = _run_git(["rev-parse", "HEAD"], cwd=target_dir, timeout=15).stdout.strip()
    cur_branch = _run_git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=target_dir, timeout=15).stdout.strip()

    changed_files: dict[str, list[str]] = {"added": [], "modified": [], "deleted": []}
    if prev_sha and head_sha and prev_sha != head_sha:
        diff_res = _run_git(["diff", "--name-status", f"{prev_sha}..{head_sha}"], cwd=target_dir, timeout=30)
        if diff_res.returncode == 0:
            for line in diff_res.stdout.splitlines():
                parts = line.split("\t")
                if len(parts) >= 2:
                    code_status, filepath = parts[0], parts[-1]
                    if code_status.startswith("A"):
                        changed_files["added"].append(filepath)
                    elif code_status.startswith("D"):
                        changed_files["deleted"].append(filepath)
                    else:
                        changed_files["modified"].append(filepath)

    return {
        "local_path": str(target_dir),
        "commit_sha": head_sha,
        "previous_sha": prev_sha,
        "current_branch": cur_branch,
        "changed_files": changed_files,
    }


def list_local_git_refs(repo_path: str) -> list[str]:
    """List local & remote branches and recent commits for a cloned/local git repo."""
    p = Path(repo_path)
    if not p.exists():
        return []
    refs: list[str] = []
    res = _run_git(["branch", "-a", "--format=%(refname:short)"], cwd=p, timeout=15)
    if res.returncode == 0:
        for line in res.stdout.splitlines():
            cleaned = line.strip()
            if cleaned and "HEAD" not in cleaned and cleaned not in refs:
                refs.append(cleaned)
    log_res = _run_git(["log", "-n", "15", "--pretty=format:%h %s"], cwd=p, timeout=15)
    if log_res.returncode == 0:
        for line in log_res.stdout.splitlines():
            if line.strip():
                refs.append(line.strip().split(" ", 1)[0])
    return refs


def compute_git_diff(repo_path: str, base_ref: str, head_ref: str) -> dict[str, Any]:
    """Compute real git diff between base_ref and head_ref (branches or commit SHAs)."""
    p = Path(repo_path)
    if not p.exists():
        raise GitHubError(f"Repository path not found on disk: {repo_path}", status_code=404)

    # Validate ref names against shell/option injection
    ref_pattern = re.compile(r"^[A-Za-z0-9_./~^@{}-]{1,160}$")
    if not ref_pattern.match(base_ref) or not ref_pattern.match(head_ref) or base_ref.startswith("-") or head_ref.startswith("-"):
        raise GitHubError("Invalid git branch or commit reference format.", status_code=400)

    range_spec = f"{base_ref}..{head_ref}"
    status_res = _run_git(["diff", "--name-status", range_spec], cwd=p, timeout=30)
    if status_res.returncode != 0:
        # Try with origin/ prefix if branch only exists as remote tracking ref
        alt_spec = f"origin/{base_ref}..origin/{head_ref}"
        alt_res = _run_git(["diff", "--name-status", alt_spec], cwd=p, timeout=30)
        if alt_res.returncode == 0:
            range_spec = alt_spec
            status_res = alt_res
        else:
            raise GitHubError(
                f"Unable to compare '{base_ref}' and '{head_ref}': {status_res.stderr.strip() or 'Unknown git ref'}",
                status_code=400,
            )

    added: list[str] = []
    modified: list[str] = []
    deleted: list[str] = []
    for line in status_res.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) >= 2:
            st, fpath = parts[0], parts[-1]
            if st.startswith("A"):
                added.append(fpath)
            elif st.startswith("D"):
                deleted.append(fpath)
            else:
                modified.append(fpath)

    stat_res = _run_git(["diff", "--stat", range_spec], cwd=p, timeout=30)
    patch_res = _run_git(["diff", "--unified=4", range_spec], cwd=p, timeout=30)
    commits_res = _run_git(["log", "--pretty=format:%h|%an|%ad|%s", "--date=short", range_spec], cwd=p, timeout=30)

    commits: list[dict[str, str]] = []
    if commits_res.returncode == 0:
        for line in commits_res.stdout.splitlines()[:30]:
            parts = line.split("|", 3)
            if len(parts) == 4:
                commits.append({"sha": parts[0], "author": parts[1], "date": parts[2], "message": parts[3]})

    return {
        "range": range_spec,
        "added_files": added,
        "modified_files": modified,
        "deleted_files": deleted,
        "stat_summary": stat_res.stdout.strip(),
        "patch": patch_res.stdout[:60000],  # cap huge diffs safely
        "commits": commits,
    }
