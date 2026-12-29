"""Live integration tests for GitHub Repository/Org inspection & cloning and Local Workspace Agent."""

from __future__ import annotations

import sys
import uuid
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app


def test_local_workspace_agent_endpoints(tmp_path: Path):
    agent_dir = str(Path(__file__).resolve().parents[2] / "local-agent")
    if agent_dir not in sys.path:
        sys.path.insert(0, agent_dir)
    import agent  # noqa: E402

    with TestClient(agent.app) as ac:
        h = ac.get("/health")
        assert h.status_code == 200
        assert h.json()["status"] == "healthy"

        # Unauthorized browse rejected when token is set
        if agent.AGENT_TOKEN:
            unauth = ac.post("/browse", json={"path": str(tmp_path)})
            assert unauth.status_code == 401

        auth_headers = {"X-CodeSage-Agent-Token": agent.AGENT_TOKEN}
        br = ac.post("/browse", headers=auth_headers, json={"path": str(tmp_path)})
        assert br.status_code == 200
        assert br.json()["current_path"] == str(tmp_path.resolve())


def test_real_github_repo_and_org_discovery_and_indexing():
    """Verify real GitHub public repository & organization discovery, cloning, and indexing."""
    with TestClient(app) as client:
        uniq = uuid.uuid4().hex[:8]
        reg = client.post(
            "/api/auth/register",
            json={
                "email": f"gh_{uniq}@codesage.dev",
                "username": f"gh_{uniq}",
                "password": "StrongPassword123!",
            },
        )
        assert reg.status_code == 201
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

        # 1. Inspect a real small public GitHub repository (octocat/Hello-World or pallets/click)
        repo_meta = client.post(
            "/api/discovery/github/repo",
            headers=headers,
            json={"url": "https://github.com/octocat/Hello-World"},
        )
        # Allow graceful skip only if GitHub API rate limit is hit in unauthenticated CI
        if repo_meta.status_code == 429:
            return
        assert repo_meta.status_code == 200, repo_meta.text
        assert repo_meta.json()["full_name"].lower() == "octocat/hello-world"
        assert repo_meta.json()["default_branch"]

        # 2. Inspect a real GitHub org (octocat)
        org_meta = client.post(
            "/api/discovery/github/org",
            headers=headers,
            json={"org": "https://github.com/octocat"},
        )
        if org_meta.status_code != 429:
            assert org_meta.status_code == 200, org_meta.text
            assert org_meta.json()["total_repos"] >= 1

        # 3. Create & index a real GitHub repo project (small repo: kelseyhightower/nocode or octocat/Spoon-Knife)
        create = client.post(
            "/api/projects",
            headers=headers,
            json={
                "name": "Octocat Spoon-Knife",
                "source_type": "github_repo",
                "source_url": "https://github.com/octocat/Spoon-Knife",
                "auto_index": False,
            },
        )
        assert create.status_code == 201, create.text
        pid = create.json()["id"]

        idx = client.post(f"/api/projects/{pid}/index?sync=true", headers=headers)
        assert idx.status_code == 200, idx.text
        assert idx.json()["status"] == "ready"

        course = client.get(f"/api/projects/{pid}/course", headers=headers)
        assert course.status_code == 200
        assert course.json()["total_lessons"] >= 2

        client.delete(f"/api/projects/{pid}", headers=headers)
