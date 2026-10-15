"""
config.py
---------
Single source of truth for environment configuration. API keys are read
from environment variables (via a local .env file) and are NEVER rendered
back into a text input in the UI. Settings page shows only a configured /
not-configured status per provider.

A session-only override exists for local testing without a .env file, but
it lives in st.session_state (memory for this browser tab only) and is
explicitly labeled as temporary in the UI -- it is never written to disk
and is not what "configured" means in the Settings status panel.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()

APP_NAME = "AI Interview Coach"
APP_TAGLINE = "Practice smarter. Interview better."


@dataclass(frozen=True)
class ProviderStatus:
    anthropic_configured: bool
    openai_configured: bool
    google_free_stt_configured: bool   # library present, no key needed
    webrtc_configured: bool            # streamlit-webrtc + av present
    mic_recorder_configured: bool      # streamlit-mic-recorder present
    face_detection_configured: bool    # opencv present


def get_provider_status() -> ProviderStatus:
    def _has(module: str) -> bool:
        try:
            __import__(module)
            return True
        except ImportError:
            return False

    return ProviderStatus(
        anthropic_configured=bool(os.getenv("ANTHROPIC_API_KEY")),
        openai_configured=bool(os.getenv("OPENAI_API_KEY")),
        google_free_stt_configured=_has("speech_recognition"),
        webrtc_configured=_has("streamlit_webrtc") and _has("av"),
        mic_recorder_configured=_has("streamlit_mic_recorder"),
        face_detection_configured=_has("cv2"),
    )


def resolve_llm_provider(session_override_provider: str | None = None,
                          session_override_key: str | None = None) -> tuple[str, str | None, str | None]:
    """Returns (provider, api_key, model). Environment variables win; a
    session-only override (Settings page, "temporary" panel) is used only
    if no .env key is present."""
    if os.getenv("ANTHROPIC_API_KEY"):
        return "anthropic", os.getenv("ANTHROPIC_API_KEY"), os.getenv("ANTHROPIC_MODEL") or None
    if os.getenv("OPENAI_API_KEY"):
        return "openai", os.getenv("OPENAI_API_KEY"), os.getenv("OPENAI_MODEL") or None
    if session_override_provider and session_override_provider != "none" and session_override_key:
        return session_override_provider, session_override_key, None
    return "none", None, None


def resolve_openai_key(session_override_key: str | None = None) -> str | None:
    """OpenAI key used for Whisper STT / TTS specifically, independent of
    which provider is chosen for question generation & scoring."""
    return os.getenv("OPENAI_API_KEY") or session_override_key or None


DB_PATH = os.getenv("INTERVIEW_DB_PATH", "interview_history.db")
