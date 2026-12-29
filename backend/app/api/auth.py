"""Authentication, GitHub OAuth, onboarding assessment, and user settings endpoints."""

from __future__ import annotations

import secrets
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import settings
from app.core.database import get_db
from app.core.security import (
    create_access_token,
    encrypt_secret,
    hash_password,
    verify_password,
)
from app.models import User
from app.schemas.schemas import (
    AuthResponse,
    ExperienceProfileUpdate,
    UserLogin,
    UserRegister,
    UserResponse,
    UserSettingsUpdate,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _serialize_user(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        username=user.username,
        full_name=user.full_name,
        avatar_url=user.avatar_url,
        github_username=user.github_username,
        has_github_token=bool(user.encrypted_github_token),
        has_llm_api_key=bool(user.encrypted_llm_api_key),
        preferred_llm_model=user.preferred_llm_model,
        llm_provider=user.llm_provider,
        default_difficulty=user.default_difficulty,
        experience_profile=user.experience_profile or {},
        created_at=user.created_at,
    )


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegister, db: Session = Depends(get_db)) -> AuthResponse:
    existing_email = db.scalar(select(User).where(User.email == payload.email.lower()))
    if existing_email:
        raise HTTPException(status_code=400, detail="An account with this email already exists.")
    existing_username = db.scalar(select(User).where(User.username == payload.username))
    if existing_username:
        raise HTTPException(status_code=400, detail="This username is already taken.")

    user = User(
        email=payload.email.lower(),
        username=payload.username,
        full_name=payload.full_name or payload.username,
        password_hash=hash_password(payload.password),
        default_difficulty="beginner",
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id)
    return AuthResponse(access_token=token, user=_serialize_user(user))


@router.post("/login", response_model=AuthResponse)
def login(payload: UserLogin, db: Session = Depends(get_db)) -> AuthResponse:
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if not user or not user.password_hash or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Account is disabled.")

    token = create_access_token(user.id)
    return AuthResponse(access_token=token, user=_serialize_user(user))


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return _serialize_user(current_user)


@router.put("/onboarding", response_model=UserResponse)
def update_onboarding(
    payload: ExperienceProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserResponse:
    current_user.experience_profile = payload.model_dump()
    current_user.default_difficulty = payload.default_difficulty
    db.add(current_user)
    db.commit()
    db.refresh(current_user)
    return _serialize_user(current_user)


@router.put("/settings", response_model=UserResponse)
def update_settings(
    payload: UserSettingsUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserResponse:
    if payload.full_name is not None:
        current_user.full_name = payload.full_name
    if payload.default_difficulty is not None:
        current_user.default_difficulty = payload.default_difficulty
    if payload.preferred_llm_model is not None:
        current_user.preferred_llm_model = payload.preferred_llm_model.strip() or None
    if payload.llm_provider is not None:
        current_user.llm_provider = payload.llm_provider.strip() or None
    if payload.llm_api_key is not None:
        cleaned = payload.llm_api_key.strip()
        current_user.encrypted_llm_api_key = encrypt_secret(cleaned) if cleaned else None
    if payload.github_token is not None:
        cleaned_gh = payload.github_token.strip()
        current_user.encrypted_github_token = encrypt_secret(cleaned_gh) if cleaned_gh else None

    db.add(current_user)
    db.commit()
    db.refresh(current_user)
    return _serialize_user(current_user)


@router.get("/github/login")
def github_oauth_login(
    user_token: str | None = Query(default=None, description="Optional existing JWT to link GitHub to current user"),
) -> dict[str, str]:
    """Return GitHub OAuth authorization URL (read-only repo/org scopes by default)."""
    if not settings.GITHUB_CLIENT_ID:
        raise HTTPException(
            status_code=503,
            detail="GitHub OAuth is not configured. Set GITHUB_CLIENT_ID and GITHUB_CLIENT_SECRET in .env, or save a GitHub Personal Access Token in Settings.",
        )
    state = secrets.token_urlsafe(24)
    if user_token:
        state = f"link:{state}:{user_token}"
    params = urlencode(
        {
            "client_id": settings.GITHUB_CLIENT_ID,
            "redirect_uri": settings.GITHUB_OAUTH_REDIRECT_URI,
            "scope": "read:user user:email repo read:org",
            "state": state,
        }
    )
    return {"authorize_url": f"https://github.com/login/oauth/authorize?{params}"}


@router.get("/github/callback")
async def github_oauth_callback(
    code: str = Query(...),
    state: str = Query(default=""),
    db: Session = Depends(get_db),
):
    """Exchange GitHub OAuth code for access token (never exposed to frontend) and establish session."""
    if not settings.GITHUB_CLIENT_ID or not settings.GITHUB_CLIENT_SECRET:
        raise HTTPException(status_code=503, detail="GitHub OAuth is not configured on this server.")

    async with httpx.AsyncClient(timeout=20.0) as client:
        token_resp = await client.post(
            "https://github.com/login/oauth/access_token",
            headers={"Accept": "application/json"},
            data={
                "client_id": settings.GITHUB_CLIENT_ID,
                "client_secret": settings.GITHUB_CLIENT_SECRET,
                "code": code,
                "redirect_uri": settings.GITHUB_OAUTH_REDIRECT_URI,
            },
        )
        token_data = token_resp.json()
        gh_access_token = token_data.get("access_token")
        if not gh_access_token:
            raise HTTPException(status_code=400, detail="GitHub OAuth token exchange failed.")

        gh_headers = {
            "Authorization": f"Bearer {gh_access_token}",
            "Accept": "application/vnd.github+json",
        }
        profile_resp = await client.get("https://api.github.com/user", headers=gh_headers)
        if profile_resp.status_code != 200:
            raise HTTPException(status_code=400, detail="Failed to fetch GitHub user profile.")
        profile = profile_resp.json()

        email = profile.get("email")
        if not email:
            emails_resp = await client.get("https://api.github.com/user/emails", headers=gh_headers)
            if emails_resp.status_code == 200:
                for entry in emails_resp.json():
                    if entry.get("primary") and entry.get("verified"):
                        email = entry.get("email")
                        break
        email = (email or f"{profile['login']}@users.noreply.github.com").lower()

    github_id = str(profile["id"])
    github_username = profile["login"]

    # Check if linking to an existing logged-in user
    user: User | None = None
    if state.startswith("link:"):
        parts = state.split(":", 2)
        if len(parts) == 3:
            from app.core.security import decode_access_token

            decoded = decode_access_token(parts[2])
            if decoded and decoded.get("sub"):
                user = db.get(User, decoded["sub"])

    if user is None:
        user = db.scalar(select(User).where(User.github_id == github_id))
    if user is None:
        user = db.scalar(select(User).where(User.email == email))

    if user is None:
        base_username = github_username
        candidate = base_username
        suffix = 1
        while db.scalar(select(User).where(User.username == candidate)):
            candidate = f"{base_username}_{suffix}"
            suffix += 1
        user = User(
            email=email,
            username=candidate,
            full_name=profile.get("name") or github_username,
            avatar_url=profile.get("avatar_url"),
            github_id=github_id,
            github_username=github_username,
            encrypted_github_token=encrypt_secret(gh_access_token),
        )
        db.add(user)
    else:
        user.github_id = github_id
        user.github_username = github_username
        user.avatar_url = profile.get("avatar_url") or user.avatar_url
        user.encrypted_github_token = encrypt_secret(gh_access_token)
        db.add(user)

    db.commit()
    db.refresh(user)

    jwt_token = create_access_token(user.id)
    redirect_url = f"{settings.FRONTEND_URL}/auth/callback?token={jwt_token}"
    return RedirectResponse(url=redirect_url)


@router.get("/privacy-status")
def privacy_and_provider_status(current_user: User = Depends(get_current_user)) -> dict[str, object]:
    """Clearly communicate how repository source code is processed and whether external LLMs are active."""
    from app.services.llm_gateway import resolve_llm_config

    resolved_model, resolved_key = resolve_llm_config(current_user)
    external_active = bool(resolved_model and resolved_key)
    active_model = resolved_model if external_active else "local-ast-grounded-synthesizer"
    return {
        "external_llm_enabled": external_active,
        "active_model": active_model,
        "source_code_handling": (
            "Repository source files are parsed locally with Tree-sitter and never executed or modified. "
            "Secrets and credentials are automatically redacted before indexing or prompt construction. "
            + (
                f"Targeted code snippets (never the whole repository) are sent to {active_model} via LiteLLM."
                if external_active
                else "No external LLM API key is configured; all architecture synthesis, curriculum, and tutor explanations run locally using AST-grounded synthesis. Configure Groq, OpenAI, Anthropic, Gemini, or Ollama in Settings or .env to enable LiteLLM."
            )
        ),
        "github_oauth_configured": bool(settings.GITHUB_CLIENT_ID and settings.GITHUB_CLIENT_SECRET),
    }


@router.post("/test-llm")
def test_llm_connection(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    """Send a tiny ping completion to verify the user's or server's configured LLM (Groq/OpenAI/etc.)."""
    from app.services.llm_gateway import call_llm_text, resolve_llm_config

    model, key = resolve_llm_config(current_user)
    if not model or not key:
        raise HTTPException(
            status_code=400,
            detail="No LLM API key is configured yet. Enter a Groq, OpenAI, Anthropic, or Gemini API key and click Save Settings first.",
        )
    res = call_llm_text(
        system_prompt="You are a concise healthcheck assistant. Reply with 'OK'.",
        user_prompt="Respond with OK.",
        workflow_name="llm_connection_test",
        user=current_user,
        db=db,
        temperature=0.0,
        max_tokens=128,
    )
    if not res:
        raise HTTPException(
            status_code=502,
            detail=f"Failed to connect to {model}. Check your API key, model name, and network access.",
        )
    return {
        "ok": True,
        "model": res["model"],
        "latency_ms": res["latency_ms"],
        "reply": res["content"].strip()[:80],
    }
