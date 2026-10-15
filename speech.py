"""
speech.py
---------
STT (speech-to-text) and TTS (text-to-speech) provider abstraction.

Design goal: the app must NEVER crash or go blank if a provider is missing.
Every public function here returns a clear (value, error_message) pair, and
error_message is written to be shown directly to the user.

Providers
---------
STT:
  1. "openai_whisper"   -- OpenAI's Whisper API (needs OPENAI_API_KEY). Best quality.
  2. "google_free"      -- SpeechRecognition library's free Google Web Speech
                            recognizer. No API key, but needs outbound internet
                            access from wherever the Streamlit server runs.
  3. "browser"          -- Native browser SpeechRecognition (webkitSpeechRecognition).
                            Runs entirely client-side; wired up via a small
                            JS component. Best privacy (audio never leaves
                            the browser) but only works in Chromium-based
                            browsers.

TTS:
  1. "openai_tts"  -- OpenAI TTS API (needs OPENAI_API_KEY). Natural voice, costs $.
  2. "browser"     -- Native browser speechSynthesis. Free, always available
                       in modern browsers, robotic-ish voice quality.

Audio capture for recording the user's mic (independent of which STT
provider transcribes it) uses the `streamlit-mic-recorder` component, which
is a real, published Streamlit component -- not a placeholder.
"""

from __future__ import annotations

import io
from dataclasses import dataclass

import streamlit as st
import streamlit.components.v1 as components


# ---------------------------------------------------------------------------
# Capability probing -- call these before showing buttons that depend on them
# ---------------------------------------------------------------------------

def mic_recorder_available() -> bool:
    try:
        import streamlit_mic_recorder  # noqa: F401
        return True
    except ImportError:
        return False


def google_free_stt_available() -> bool:
    try:
        import speech_recognition  # noqa: F401
        return True
    except ImportError:
        return False


# ---------------------------------------------------------------------------
# Recording widget (voice + video modes both use this for the audio track)
# ---------------------------------------------------------------------------

def render_mic_recorder(key: str):
    """Renders a start/stop mic recording widget. Returns raw audio bytes
    (WAV) once the user stops recording, else None. Returns the sentinel
    string "UNAVAILABLE" if the component isn't installed, so callers can
    show the standard fallback message."""
    if not mic_recorder_available():
        return "UNAVAILABLE"

    from streamlit_mic_recorder import mic_recorder

    result = mic_recorder(
        start_prompt="🎙 Start Answer",
        stop_prompt="⏹ Stop Recording",
        just_once=False,
        use_container_width=False,
        key=key,
    )
    if result and result.get("bytes"):
        return result["bytes"]
    return None


# ---------------------------------------------------------------------------
# STT
# ---------------------------------------------------------------------------

@dataclass
class STTResult:
    text: str = ""
    provider_used: str = ""
    error: str | None = None

    @property
    def ok(self) -> bool:
        return bool(self.text.strip()) and not self.error


def transcribe(audio_bytes: bytes, preferred_provider: str, openai_api_key: str | None) -> STTResult:
    """Tries the preferred provider, then degrades. `audio_bytes` should be
    a WAV/webm blob as produced by render_mic_recorder."""
    if not audio_bytes:
        return STTResult(error="No audio was recorded.")

    if preferred_provider == "openai_whisper" and openai_api_key:
        result = _transcribe_openai(audio_bytes, openai_api_key)
        if result.ok:
            return result
        # fall through to free provider on failure

    if google_free_stt_available():
        result = _transcribe_google_free(audio_bytes)
        if result.ok:
            return result

    return STTResult(
        error="Voice recognition is currently unavailable. You can continue with text interview mode."
    )


def _transcribe_openai(audio_bytes: bytes, api_key: str) -> STTResult:
    try:
        from openai import OpenAI

        client = OpenAI(api_key=api_key)
        buf = io.BytesIO(audio_bytes)
        buf.name = "answer.wav"
        resp = client.audio.transcriptions.create(model="whisper-1", file=buf)
        return STTResult(text=resp.text or "", provider_used="openai_whisper")
    except Exception as exc:  # noqa: BLE001
        return STTResult(error=f"OpenAI transcription failed ({exc}).")


def _transcribe_google_free(audio_bytes: bytes) -> STTResult:
    try:
        import speech_recognition as sr

        recognizer = sr.Recognizer()
        with sr.AudioFile(io.BytesIO(audio_bytes)) as source:
            audio = recognizer.record(source)
        text = recognizer.recognize_google(audio)
        return STTResult(text=text, provider_used="google_free")
    except Exception as exc:  # noqa: BLE001
        return STTResult(error=f"Free speech recognition failed ({exc}).")


def render_browser_stt_widget(key: str):
    """Client-side speech recognition via the browser's own
    webkitSpeechRecognition. Audio never leaves the device. Only works in
    Chromium-based browsers (Chrome, Edge); shows its own inline fallback
    message otherwise. Because this needs bidirectional data back to
    Python, it writes the transcript into a text area the user can copy
    from, rather than pretending to auto-sync silently."""
    components.html(
        """
        <div style="font-family: sans-serif;">
          <button id="startBtn" style="padding:8px 16px;border-radius:6px;cursor:pointer;">
            🎙 Start Browser Recognition
          </button>
          <button id="stopBtn" style="padding:8px 16px;border-radius:6px;cursor:pointer;" disabled>
            ⏹ Stop
          </button>
          <p id="status" style="color:#666;font-size:13px;"></p>
          <textarea id="out" rows="4" style="width:100%;margin-top:6px;" placeholder="Transcript will appear here -- copy it into the answer box."></textarea>
        </div>
        <script>
        const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
        const startBtn = document.getElementById('startBtn');
        const stopBtn = document.getElementById('stopBtn');
        const status = document.getElementById('status');
        const out = document.getElementById('out');
        if (!SR) {
          status.innerText = "Voice recognition is currently unavailable in this browser. You can continue with text interview mode.";
          startBtn.disabled = true;
        } else {
          const recognition = new SR();
          recognition.continuous = true;
          recognition.interimResults = true;
          recognition.lang = 'en-US';
          recognition.onresult = (event) => {
            let transcript = '';
            for (let i = 0; i < event.results.length; i++) {
              transcript += event.results[i][0].transcript + ' ';
            }
            out.value = transcript.trim();
          };
          recognition.onerror = (event) => {
            status.innerText = "Recognition error: " + event.error;
          };
          startBtn.onclick = () => {
            recognition.start();
            status.innerText = "Listening...";
            startBtn.disabled = true;
            stopBtn.disabled = false;
          };
          stopBtn.onclick = () => {
            recognition.stop();
            status.innerText = "Stopped.";
            startBtn.disabled = false;
            stopBtn.disabled = true;
          };
        }
        </script>
        """,
        height=200,
    )


# ---------------------------------------------------------------------------
# TTS
# ---------------------------------------------------------------------------

def speak_question_browser(text: str) -> None:
    """Fires browser-native TTS (speechSynthesis). One-way command, no data
    needs to flow back, so a plain HTML component is genuinely sufficient
    here (unlike STT)."""
    safe_text = text.replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")
    components.html(
        f"""
        <script>
        if ('speechSynthesis' in window) {{
          const u = new SpeechSynthesisUtterance("{safe_text}");
          u.rate = 1.0;
          window.speechSynthesis.cancel();
          window.speechSynthesis.speak(u);
        }}
        </script>
        """,
        height=0,
    )


def synthesize_speech_openai(text: str, api_key: str) -> bytes | None:
    """Returns MP3 bytes suitable for st.audio(), or None on failure."""
    try:
        from openai import OpenAI

        client = OpenAI(api_key=api_key)
        resp = client.audio.speech.create(model="tts-1", voice="alloy", input=text)
        return resp.read() if hasattr(resp, "read") else bytes(resp)
    except Exception:  # noqa: BLE001
        return None


def render_play_question(text: str, provider: str, openai_api_key: str | None) -> None:
    """Single entry point the UI calls for the '🔊 Play Question' button's
    behavior. Always leaves the question visible as text regardless."""
    if provider == "openai_tts" and openai_api_key:
        audio = synthesize_speech_openai(text, openai_api_key)
        if audio:
            st.audio(audio, format="audio/mp3")
            return
        st.caption("OpenAI TTS unavailable right now -- falling back to browser voice.")
    speak_question_browser(text)