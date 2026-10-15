"""
video.py
--------
Video interview mode: webcam + mic capture via streamlit-webrtc, plus
analysis that is STRICTLY limited to observable communication signals:

    - speaking time
    - words per minute
    - filler words
    - long pauses
    - whether the face stayed reasonably centered in frame (a rough,
      clearly-labeled proxy people sometimes call "eye contact
      approximation" -- it is NOT gaze tracking and is presented as such)

This module explicitly does NOT attempt to infer emotion, personality,
mental state, or intelligence from the camera feed. That is a hard product
requirement, not just a comment -- there is no code path here that produces
those claims.

Webcam/mic access only starts when the user clicks the on-screen button
(streamlit-webrtc requires this by design: the browser's own permission
prompt gates access). Nothing is written to disk; frames/audio are held in
memory only for the duration of the current answer and discarded after
metrics are computed.
"""

from __future__ import annotations

import io
import time
import wave
from dataclasses import dataclass, field

import numpy as np
import streamlit as st


def webrtc_available() -> bool:
    try:
        import streamlit_webrtc  # noqa: F401
        import av  # noqa: F401
        return True
    except ImportError:
        return False


def face_detection_available() -> bool:
    try:
        import cv2  # noqa: F401
        return True
    except ImportError:
        return False


@dataclass
class VideoAnswerBuffer:
    """Accumulates frames/audio for the current answer in memory only."""
    audio_frames: list[np.ndarray] = field(default_factory=list)
    sample_rate: int = 48000
    frame_count: int = 0
    centered_frame_count: int = 0
    start_time: float = field(default_factory=time.time)

    def audio_seconds(self) -> float:
        total_samples = sum(a.shape[-1] for a in self.audio_frames)
        return total_samples / self.sample_rate if self.sample_rate else 0.0

    def face_centered_ratio(self) -> float | None:
        if self.frame_count == 0:
            return None
        return round(self.centered_frame_count / self.frame_count, 2)

    def to_wav_bytes(self) -> bytes | None:
        if not self.audio_frames:
            return None
        pcm = np.concatenate(self.audio_frames).astype(np.int16)
        buf = io.BytesIO()
        with wave.open(buf, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(self.sample_rate)
            wf.writeframes(pcm.tobytes())
        return buf.getvalue()


def make_processors(buffer: VideoAnswerBuffer):
    """Builds the video/audio frame callbacks used by streamlit-webrtc.
    Kept as a factory so app.py can wire them up without importing av/cv2
    directly (those imports only happen if webrtc_available() is True)."""
    import cv2

    face_cascade = None
    if face_detection_available():
        cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        try:
            face_cascade = cv2.CascadeClassifier(cascade_path)
        except Exception:  # noqa: BLE001
            face_cascade = None

    def video_frame_callback(frame):
        img = frame.to_ndarray(format="bgr24")
        buffer.frame_count += 1

        if face_cascade is not None and not face_cascade.empty():
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            faces = face_cascade.detectMultiScale(gray, scaleFactor=1.2, minNeighbors=5, minSize=(60, 60))
            h, w = img.shape[:2]
            if len(faces) > 0:
                x, y, fw, fh = max(faces, key=lambda f: f[2] * f[3])
                cx, cy = x + fw / 2, y + fh / 2
                # "Centered" = face midpoint within the middle 50% of frame.
                if (0.25 * w < cx < 0.75 * w) and (0.2 * h < cy < 0.8 * h):
                    buffer.centered_frame_count += 1
                cv2.rectangle(img, (x, y), (x + fw, y + fh), (0, 200, 0), 2)

        import av as _av
        return _av.VideoFrame.from_ndarray(img, format="bgr24")

    def audio_frame_callback(frame):
        arr = frame.to_ndarray()
        buffer.sample_rate = frame.sample_rate
        buffer.audio_frames.append(arr.flatten())
        return frame

    return video_frame_callback, audio_frame_callback


def render_video_capture(buffer: VideoAnswerBuffer, key: str):
    """Renders the webcam widget. Returns True if streamlit-webrtc is
    active, False (with an inline fallback message already shown) if the
    dependency or the browser's camera isn't available."""
    if not webrtc_available():
        st.warning(
            "🎥 Video capture requires the `streamlit-webrtc` package to be installed. "
            "You can continue with Voice or Text interview mode."
        )
        return False

    from streamlit_webrtc import webrtc_streamer, WebRtcMode

    video_cb, audio_cb = make_processors(buffer)

    ctx = webrtc_streamer(
        key=key,
        mode=WebRtcMode.SENDRECV,
        video_frame_callback=video_cb,
        audio_frame_callback=audio_cb,
        media_stream_constraints={"video": True, "audio": True},
        async_processing=True,
    )
    if ctx.state.playing:
        return True
    st.caption("Click **Start** above, then allow camera/microphone access to begin.")
    return False


def detect_silence_intervals(buffer: VideoAnswerBuffer, silence_rms_threshold: float = 400.0,
                              window_seconds: float = 0.25) -> list[tuple[float, float]]:
    """Simple RMS-based silence detection over the buffered PCM audio.
    Not as robust as a dedicated VAD model, but it's a real computation
    over real amplitude data (no fabricated numbers)."""
    if not buffer.audio_frames:
        return []
    pcm = np.concatenate(buffer.audio_frames).astype(np.float64)
    sr = buffer.sample_rate or 48000
    window = max(1, int(window_seconds * sr))

    silences: list[tuple[float, float]] = []
    in_silence = False
    silence_start = 0.0
    for i in range(0, len(pcm), window):
        chunk = pcm[i : i + window]
        if chunk.size == 0:
            continue
        rms = float(np.sqrt(np.mean(chunk**2)))
        t = i / sr
        if rms < silence_rms_threshold:
            if not in_silence:
                in_silence = True
                silence_start = t
        else:
            if in_silence:
                silences.append((silence_start, t))
                in_silence = False
    if in_silence:
        silences.append((silence_start, len(pcm) / sr))
    return silences


def analyze_video_answer(buffer: VideoAnswerBuffer, transcript: str) -> dict:
    """Pure computation over the collected buffer -- observable signals only."""
    duration = buffer.audio_seconds() or (time.time() - buffer.start_time)
    from utils import words_per_minute, total_filler_count, detect_long_pauses

    silences = detect_silence_intervals(buffer)
    long_pauses = detect_long_pauses(silences, threshold_seconds=1.5)

    metrics = {
        "speaking_time_seconds": round(duration, 1),
        "wpm": words_per_minute(transcript, duration),
        "filler_words": total_filler_count(transcript),
        "long_pauses": len(long_pauses),
        "face_centered_ratio": buffer.face_centered_ratio(),
    }
    return metrics