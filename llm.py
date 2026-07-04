"""Optional LLM wrapper for natural-language flavor text.

This module is entirely isolated from decision logic. If an API key is
present (GROQ_API_KEY, GEMINI_API_KEY, or OPENROUTER_API_KEY) it can be
used to generate friendlier copy for messages and reasons. If no key is
present — the default for this offline demo — every function falls back
to clean templated strings. Nothing in agents/ ever blocks on this, and
no decision (SEND/DEFER/DOWNGRADE/SILENCE) is ever computed here.
"""

from __future__ import annotations

import os


def _has_key() -> bool:
    return bool(
        os.environ.get("GROQ_API_KEY")
        or os.environ.get("GEMINI_API_KEY")
        or os.environ.get("OPENROUTER_API_KEY")
    )


def enhance_message(template: str, context: dict) -> str:
    """Return a nicer customer-facing message if an LLM key is configured.

    Falls back to the deterministic template untouched when offline.
    """
    if not _has_key():
        return template
    try:
        return _call_llm_for_message(template, context)
    except Exception:
        return template


def enhance_reason(template: str, context: dict) -> str:
    """Return a nicer judge-facing reason string if an LLM key is configured."""
    if not _has_key():
        return template
    try:
        return _call_llm_for_reason(template, context)
    except Exception:
        return template


def _call_llm_for_message(template: str, context: dict) -> str:  # pragma: no cover
    # Left intentionally minimal: a real implementation would call
    # Groq/Gemini/OpenRouter here. The demo must run without it.
    return template


def _call_llm_for_reason(template: str, context: dict) -> str:  # pragma: no cover
    return template
