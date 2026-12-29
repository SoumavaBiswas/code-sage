"""LiteLLM gateway, streaming support, latency/token/cost observability, and faithfulness evaluation."""

from __future__ import annotations

import json
import re
import time
from collections.abc import AsyncGenerator
from typing import Any

import litellm
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import logger
from app.core.security import decrypt_secret
from app.models import LLMCallLog, User

# Suppress noisy litellm stdout logs
litellm.suppress_debug_info = True


DEFAULT_GROQ_MODEL = "groq/openai/gpt-oss-120b"


def _normalize_model_for_provider(model: str | None, provider: str | None, api_key: str | None) -> str:
    """Ensure LiteLLM receives the proper provider prefix (especially for Groq, Gemini, OpenRouter)."""
    m = (model or "").strip()
    prov = (provider or "").strip().lower()
    key = (api_key or "").strip()

    # Auto-detect Groq from provider selection or `gsk_` API key prefix
    if prov == "groq" or key.startswith("gsk_"):
        if not m or m == "gpt-4o-mini":
            return DEFAULT_GROQ_MODEL
        return m if m.startswith("groq/") else f"groq/{m}"

    if prov == "gemini":
        if not m or m == "gpt-4o-mini":
            return "gemini/gemini-2.0-flash"
        return m if m.startswith("gemini/") else f"gemini/{m}"

    if prov == "anthropic":
        if not m or m == "gpt-4o-mini":
            return "claude-3-5-sonnet-20241022"
        return m

    if prov == "openrouter":
        if not m:
            return "openrouter/openai/gpt-4o-mini"
        return m if m.startswith("openrouter/") else f"openrouter/{m}"

    if prov == "ollama":
        if not m or m == "gpt-4o-mini":
            return "ollama/llama3.1"
        return m if m.startswith("ollama/") else f"ollama/{m}"

    return m or settings.LLM_MODEL or "gpt-4o-mini"


def resolve_llm_config(user: User | None = None) -> tuple[str | None, str | None]:
    """Return (model_name, api_key) if an external LLM is configured via user settings or env."""
    if user and user.encrypted_llm_api_key:
        key = decrypt_secret(user.encrypted_llm_api_key)
        if key:
            model = _normalize_model_for_provider(user.preferred_llm_model, user.llm_provider, key)
            return model, key

    if settings.GROQ_API_KEY:
        model = _normalize_model_for_provider(settings.LLM_MODEL, "groq", settings.GROQ_API_KEY)
        return model, settings.GROQ_API_KEY
    if settings.OPENAI_API_KEY:
        return settings.LLM_MODEL or "gpt-4o-mini", settings.OPENAI_API_KEY
    if settings.ANTHROPIC_API_KEY:
        model = settings.LLM_MODEL if "claude" in settings.LLM_MODEL else "claude-3-5-sonnet-20241022"
        return model, settings.ANTHROPIC_API_KEY
    if settings.GEMINI_API_KEY:
        model = settings.LLM_MODEL if "gemini" in settings.LLM_MODEL else "gemini/gemini-2.0-flash"
        return model, settings.GEMINI_API_KEY
    if settings.OPENROUTER_API_KEY:
        model = settings.LLM_MODEL if "openrouter/" in settings.LLM_MODEL else f"openrouter/{settings.LLM_MODEL}"
        return model, settings.OPENROUTER_API_KEY
    if settings.OLLAMA_API_BASE:
        model = settings.LLM_MODEL if "ollama/" in settings.LLM_MODEL else "ollama/llama3.1"
        return model, "ollama"

    return None, None


def _log_llm_call(
    db: Session | None,
    *,
    user_id: str | None,
    project_id: str | None,
    workflow_name: str,
    model: str,
    prompt_tokens: int,
    completion_tokens: int,
    latency_ms: float,
    cost_usd: float,
    status: str = "success",
    error_message: str | None = None,
    eval_faithfulness: float | None = None,
    eval_clarity: float | None = None,
) -> None:
    if db is None:
        return
    try:
        entry = LLMCallLog(
            user_id=user_id,
            project_id=project_id,
            workflow_name=workflow_name,
            model=model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            latency_ms=round(latency_ms, 2),
            cost_usd=round(cost_usd, 6),
            status=status,
            error_message=error_message,
            eval_faithfulness=eval_faithfulness,
            eval_clarity=eval_clarity,
        )
        db.add(entry)
        db.commit()
    except Exception as exc:
        logger.warning("llm_call_log_failed", error=str(exc))


def call_llm_text(
    *,
    system_prompt: str,
    user_prompt: str,
    workflow_name: str,
    user: User | None = None,
    project_id: str | None = None,
    db: Session | None = None,
    temperature: float = 0.3,
    max_tokens: int = 1800,
    json_mode: bool = False,
) -> dict[str, Any] | None:
    """Call LiteLLM synchronously if configured. Returns None when no external provider is active."""
    model, api_key = resolve_llm_config(user)
    if not model or not api_key:
        return None

    start = time.perf_counter()
    kwargs: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
        "timeout": 45,
    }
    if api_key != "ollama":
        kwargs["api_key"] = api_key
    elif settings.OLLAMA_API_BASE:
        kwargs["api_base"] = settings.OLLAMA_API_BASE
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}

    try:
        try:
            resp = litellm.completion(**kwargs)
        except Exception as inner_exc:
            # Some providers/models (e.g. certain Groq or open-weight models) reject strict json_object mode;
            # retry cleanly without response_format while keeping JSON instructions in the system prompt.
            if json_mode and "response_format" in kwargs:
                kwargs.pop("response_format", None)
                resp = litellm.completion(**kwargs)
            else:
                raise inner_exc
        latency_ms = (time.perf_counter() - start) * 1000
        content = resp.choices[0].message.content or ""
        usage = getattr(resp, "usage", None)
        p_tok = int(getattr(usage, "prompt_tokens", 0) or 0)
        c_tok = int(getattr(usage, "completion_tokens", 0) or 0)
        try:
            cost = float(litellm.completion_cost(completion_response=resp) or 0.0)
        except Exception:
            cost = 0.0

        _log_llm_call(
            db,
            user_id=user.id if user else None,
            project_id=project_id,
            workflow_name=workflow_name,
            model=model,
            prompt_tokens=p_tok,
            completion_tokens=c_tok,
            latency_ms=latency_ms,
            cost_usd=cost,
            status="success",
        )
        return {
            "content": content,
            "model": model,
            "latency_ms": round(latency_ms, 2),
            "token_usage": {
                "prompt_tokens": p_tok,
                "completion_tokens": c_tok,
                "total_tokens": p_tok + c_tok,
            },
            "cost_usd": round(cost, 6),
        }
    except Exception as exc:
        latency_ms = (time.perf_counter() - start) * 1000
        logger.warning("litellm_call_failed", model=model, workflow=workflow_name, error=str(exc))
        _log_llm_call(
            db,
            user_id=user.id if user else None,
            project_id=project_id,
            workflow_name=workflow_name,
            model=model,
            prompt_tokens=0,
            completion_tokens=0,
            latency_ms=latency_ms,
            cost_usd=0.0,
            status="error",
            error_message=str(exc)[:400],
        )
        return None


def call_llm_json(
    *,
    system_prompt: str,
    user_prompt: str,
    workflow_name: str,
    user: User | None = None,
    project_id: str | None = None,
    db: Session | None = None,
    max_tokens: int = 2200,
) -> dict[str, Any] | None:
    res = call_llm_text(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        workflow_name=workflow_name,
        user=user,
        project_id=project_id,
        db=db,
        temperature=0.2,
        max_tokens=max_tokens,
        json_mode=True,
    )
    if not res:
        return None
    raw = res["content"].strip()
    # Strip optional reasoning blocks (<think>...</think>) and markdown code fences
    raw = re.sub(r"<think>[\s\S]*?</think>", "", raw, flags=re.IGNORECASE).strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        # Fallback: extract the outermost JSON object if extra prose surrounds it
        m = re.search(r"\{[\s\S]*\}", raw)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                pass
        return None


async def stream_llm_text(
    *,
    system_prompt: str,
    user_prompt: str,
    fallback_text: str,
    user: User | None = None,
) -> AsyncGenerator[str, None]:
    """Stream tokens via LiteLLM when configured, else stream grounded synthesized explanation smoothly."""
    model, api_key = resolve_llm_config(user)
    if model and api_key:
        try:
            kwargs: dict[str, Any] = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.35,
                "stream": True,
                "timeout": 45,
            }
            if api_key != "ollama":
                kwargs["api_key"] = api_key
            elif settings.OLLAMA_API_BASE:
                kwargs["api_base"] = settings.OLLAMA_API_BASE

            response = await litellm.acompletion(**kwargs)
            async for chunk in response:
                delta = chunk.choices[0].delta.content if chunk.choices else None
                if delta:
                    yield delta
            return
        except Exception as exc:
            logger.warning("litellm_stream_fallback", error=str(exc))

    # Stream the AST-grounded pedagogical response in natural chunks
    words = fallback_text.split(" ")
    buf: list[str] = []
    for w in words:
        buf.append(w)
        if len(buf) >= 6:
            yield " ".join(buf) + " "
            buf = []
    if buf:
        yield " ".join(buf)


SYNTAX_TUTORIAL_ANTIPATTERNS = [
    re.compile(r"(?i)\bdefines a (?:reusable )?function\b"),
    re.compile(r"(?i)\bdeclares a blueprint\b"),
    re.compile(r"(?i)\bloops over multiple items\b"),
    re.compile(r"(?i)\bmakes a decision based on a condition\b"),
    re.compile(r"(?i)\bbrings in code from another module\b"),
    re.compile(r"(?i)\bwhat is a (?:variable|function|class|for loop|type hint)\b"),
]


def evaluate_response_quality(
    response_text: str,
    cited_files: list[str],
    valid_files: set[str],
    valid_symbols: set[str],
    difficulty_mode: str = "beginner",
) -> dict[str, Any]:
    """Evaluate tutor responses for source grounding, system-KT depth, and absence of syntax-tutorial fluff."""
    if cited_files:
        verified = [f for f in cited_files if f in valid_files or any(vf.endswith(f) for vf in valid_files)]
        faithfulness = len(verified) / len(cited_files)
    else:
        faithfulness = 0.85

    symbol_mentions = sum(1 for s in list(valid_symbols)[:200] if len(s) >= 4 and s in response_text)
    grounding_score = min(1.0, 0.5 + 0.1 * symbol_mentions)

    lower = response_text.lower()
    has_analogy = any(k in lower for k in ("imagine", "think of", "analogy", "like a", "similar to"))
    has_system_focus = any(
        k in lower
        for k in ("workflow", "responsibility", "boundary", "caller", "downstream", "failure", "lifecycle", "business", "impact", "debug")
    )
    has_question = "?" in response_text

    # Penalize generic programming-syntax tutorial fluff
    syntax_penalties = sum(1 for pat in SYNTAX_TUTORIAL_ANTIPATTERNS if pat.search(response_text))
    # Penalize raw dumps of >12 files with minimal relationship explanation
    file_tokens = re.findall(r"[A-Za-z0-9_/-]+\.(?:py|ts|tsx|js|go|java|rs|cpp|cs|php)", response_text)
    file_dump_penalty = 0.25 if (len(set(file_tokens)) > 12 and not has_system_focus) else 0.0

    clarity = 0.65
    if has_analogy:
        clarity += 0.12
    if has_system_focus:
        clarity += 0.15
    if has_question:
        clarity += 0.08
    clarity = max(0.2, min(1.0, round(clarity - 0.15 * syntax_penalties - file_dump_penalty, 2)))

    return {
        "faithfulness": round(faithfulness, 2),
        "grounding": round(grounding_score, 2),
        "beginner_clarity": clarity,
        "system_kt_focus": has_system_focus,
        "syntax_fluff_detected": syntax_penalties > 0,
        "has_analogy": has_analogy,
        "has_verification_question": has_question,
        "difficulty_mode": difficulty_mode,
        "passed": faithfulness >= 0.7 and grounding_score >= 0.5 and syntax_penalties == 0,
    }


def evaluate_lesson_quality(
    content_json: dict[str, Any],
    cited_files: list[str],
    valid_files: set[str],
    valid_symbols: set[str],
) -> dict[str, Any]:
    """9-Dimension Interactive Senior-Engineer Teaching Quality Evaluator (Section 16).

    Rejects static entity catalogues, syntax-tutorial fluff, and non-interactive reports.
    """
    steps = content_json.get("kt_steps") or []
    step_narratives = " ".join(str(s.get("narrative", "")) for s in steps)
    blob = (
        step_narratives
        + " "
        + " ".join(
            str(content_json.get(k, ""))
            for k in ("what_we_learn", "why_it_exists", "analogy", "how_it_works_in_system", "what_can_go_wrong", "recap")
        )
    )
    lower = blob.lower()

    syntax_hits = sum(1 for pat in SYNTAX_TUTORIAL_ANTIPATTERNS if pat.search(blob))
    # Detect report-style attribute catalogue dumps (anti-pattern!)
    is_catalogue_dump = blob.count("*Key attributes:*") >= 3 or blob.count("Attributes:") >= 4

    checkpoints = [s.get("checkpoint") for s in steps if isinstance(s, dict) and s.get("checkpoint")]
    diagrams = [s.get("diagram") for s in steps if isinstance(s, dict) and s.get("diagram") and s["diagram"].get("mermaid")]
    exercises = [s for s in steps if isinstance(s, dict) and s.get("step_type") == "exercise"]

    business_understanding = 1.0 if any(w in lower for w in ("imagine", "scenario", "business", "customer", "user", "product", "workflow")) else 0.55
    architecture = 1.0 if any(w in lower for w in ("owns", "responsibility", "boundary", "service", "component", "separate")) else 0.6
    workflow_completeness = 1.0 if (len(steps) >= 3 and any(w in lower for w in ("step", "flow", "then", "next", "triggers", "creates", "updates"))) else 0.6
    relationship_accuracy = 1.0 if (any(w in lower for w in ("relates", "belongs", "multiple", "caller", "depends", "connected", "one-to-many", "links")) and not is_catalogue_dump) else 0.55

    if cited_files:
        verified_ratio = sum(1 for f in cited_files if f in valid_files) / len(cited_files)
    else:
        verified_ratio = 0.85
    code_grounding = round(verified_ratio, 2)

    clarity = 0.95 if (not is_catalogue_dump and syntax_hits == 0 and len(steps) >= 2) else 0.45
    interactivity = 1.0 if len(checkpoints) >= 2 else (0.75 if len(checkpoints) == 1 else 0.25)
    visual_quality = 1.0 if len(diagrams) >= 1 else 0.7
    practical_relevance = 1.0 if (exercises or content_json.get("practical_exercise")) and any(w in lower for w in ("fail", "debug", "change", "investigate", "break")) else 0.6

    dimensions = {
        "business_understanding": round(business_understanding, 2),
        "architecture": round(architecture, 2),
        "workflow_completeness": round(workflow_completeness, 2),
        "relationship_accuracy": round(relationship_accuracy, 2),
        "code_grounding": code_grounding,
        "clarity": round(clarity, 2),
        "interactivity": round(interactivity, 2),
        "visual_quality": round(visual_quality, 2),
        "practical_relevance": round(practical_relevance, 2),
    }
    overall = round(sum(dimensions.values()) / len(dimensions), 2)
    return {
        "overall_score": overall,
        "dimensions": dimensions,
        "criteria": dimensions,  # backwards-compatible alias
        "interactive_checkpoints": len(checkpoints),
        "diagrams_count": len(diagrams),
        "catalogue_dump_detected": is_catalogue_dump,
        "syntax_tutorial_fluff_detected": syntax_hits > 0,
        "passed": overall >= 0.78 and not is_catalogue_dump and syntax_hits == 0 and len(checkpoints) >= 1 and code_grounding >= 0.7,
    }
