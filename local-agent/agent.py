"""CodeSage Local Workspace Agent.

A lightweight, securely authenticated local daemon (127.0.0.1:8401) that gives the CodeSage
web UI controlled, read-only access to native OS folder picking, local directory browsing,
and recursive multi-repository Git discovery—without ever modifying or executing source code.
"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

# Allow reusing CodeSage's read-only local workspace scanner directly
BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from app.core.config import settings
from app.services.local_workspace_service import (
    browse_local_directory,
    discover_local_repositories,
)

AGENT_TOKEN = os.getenv("LOCAL_AGENT_TOKEN") or settings.LOCAL_AGENT_TOKEN

app = FastAPI(
    title="CodeSage Local Workspace Agent",
    version="1.0.0",
    description="Authenticated local filesystem bridge for CodeSage Local Workspaces.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3400",
        "http://127.0.0.1:3400",
        "http://localhost:3000",
        settings.FRONTEND_URL,
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


def verify_agent_token(x_codesage_agent_token: str | None = Header(default=None)) -> None:
    if not AGENT_TOKEN:
        return
    if x_codesage_agent_token != AGENT_TOKEN:
        raise HTTPException(status_code=401, detail="Invalid Local Workspace Agent token.")


class BrowseRequest(BaseModel):
    path: str | None = None


class ScanRequest(BaseModel):
    path: str
    max_depth: int = Field(default=4, ge=1, le=8)


def _open_native_folder_dialog(initial_dir: str | None = None) -> str | None:
    """Invoke a real OS native folder selection dialog."""
    start = str(Path(initial_dir).expanduser().resolve()) if initial_dir else str(Path.home())
    system = platform.system()

    if system == "Linux":
        if shutil.which("zenity"):
            res = subprocess.run(
                ["zenity", "--file-selection", "--directory", "--title=Select CodeSage Local Workspace", f"--filename={start}/"],
                capture_output=True,
                text=True,
                timeout=120,
            )
            if res.returncode == 0 and res.stdout.strip():
                return res.stdout.strip()
            return None
        if shutil.which("kdialog"):
            res = subprocess.run(
                ["kdialog", "--getexistingdirectory", start, "--title", "Select CodeSage Local Workspace"],
                capture_output=True,
                text=True,
                timeout=120,
            )
            if res.returncode == 0 and res.stdout.strip():
                return res.stdout.strip()
            return None

    elif system == "Darwin":
        script = f'POSIX path of (choose folder with prompt "Select CodeSage Local Workspace" default location POSIX file "{start}")'
        res = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=120)
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
        return None

    # Cross-platform tkinter fallback (Windows/Linux/macOS when GUI display is available)
    try:
        import tkinter as tk
        from tkinter import filedialog

        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        selected = filedialog.askdirectory(initialdir=start, title="Select CodeSage Local Workspace")
        root.destroy()
        return selected or None
    except Exception:
        return None


@app.get("/health")
def health() -> dict[str, Any]:
    has_native_picker = bool(
        shutil.which("zenity") or shutil.which("kdialog") or platform.system() == "Darwin"
    )
    return {
        "status": "healthy",
        "service": "codesage-local-agent",
        "platform": platform.system(),
        "home_dir": str(Path.home()),
        "native_picker_available": has_native_picker,
    }


@app.post("/pick-folder", dependencies=[Depends(verify_agent_token)])
def pick_folder(payload: BrowseRequest = BrowseRequest()) -> dict[str, Any]:
    selected = _open_native_folder_dialog(payload.path)
    if not selected:
        return {"cancelled": True, "path": None}
    return {"cancelled": False, "path": str(Path(selected).resolve())}


@app.post("/browse", dependencies=[Depends(verify_agent_token)])
def browse(payload: BrowseRequest = BrowseRequest()) -> dict[str, Any]:
    return browse_local_directory(payload.path)


@app.post("/scan", dependencies=[Depends(verify_agent_token)])
def scan(payload: ScanRequest) -> dict[str, Any]:
    try:
        return discover_local_repositories(payload.path, max_depth=payload.max_depth)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("LOCAL_AGENT_PORT", "8401"))
    uvicorn.run(app, host="127.0.0.1", port=port)
