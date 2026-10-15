"""
utils.py
--------
Shared helpers used across the app: session-state scaffolding, text-analysis
metrics (filler words, WPM, pauses), and final report assembly.

Nothing in this file talks to a network API. Everything here is deterministic
and works with zero configuration, so the rest of the app can always fall
back to it if an LLM / STT / TTS provider is unavailable.
"""

from __future__ import annotations

import re
import statistics
import time
from dataclasses import dataclass, field
from typing import Any


# ---------------------------------------------------------------------------
# Filler words
# ---------------------------------------------------------------------------

FILLER_WORDS = [
    "um", "uh", "uhh", "umm", "like", "you know", "sort of", "kind of",
    "basically", "actually", "literally", "i mean", "so yeah", "right?",
    "well,", "hmm",
]

_FILLER_PATTERN = re.compile(
    r"\b(" + "|".join(re.escape(w) for w in FILLER_WORDS) + r")\b",
    re.IGNORECASE,
)


def count_filler_words(transcript: str) -> dict[str, int]:
    """Return {filler_word: count} for a transcript. Cheap regex-based scan,
    no ML required so it always works offline."""
    counts: dict[str, int] = {}
    for match in _FILLER_PATTERN.finditer(transcript or ""):
        w = match.group(1).lower()
        counts[w] = counts.get(w, 0) + 1
    return counts


def total_filler_count(transcript: str) -> int:
    return sum(count_filler_words(transcript).values())


def words_per_minute(transcript: str, duration_seconds: float) -> float:
    """WPM from a transcript and known speaking duration. Returns 0 if
    duration is unusable (avoids div-by-zero on tiny clips)."""
    if not transcript or duration_seconds <= 0.5:
        return 0.0
    word_count = len(transcript.split())
    return round(word_count / (duration_seconds / 60.0), 1)


def detect_long_pauses(
    silence_intervals: list[tuple[float, float]], threshold_seconds: float = 1.5
) -> list[tuple[float, float]]:
    """Given a list of (start, end) silence windows detected in the audio
    (seconds), return the ones long enough to count as a hesitation pause.
    The actual silence detection happens in speech.py / video.py, using
    real amplitude data -- this function just applies the threshold so the
    definition of "long pause" lives in one place."""
    return [
        (s, e) for (s, e) in (silence_intervals or []) if (e - s) >= threshold_seconds
    ]


# ---------------------------------------------------------------------------
# Heuristic scoring fallback (used when no LLM key is configured)
# ---------------------------------------------------------------------------

def heuristic_score(
    question: str,
    answer: str,
    resume_context: str = "",
    duration_seconds: float | None = None,
) -> dict[str, Any]:
    """A transparent, deterministic scoring fallback. It is intentionally
    simple and explainable -- it does NOT pretend to be as good as an LLM
    judge, but it keeps the product fully usable with zero API keys."""

    answer = (answer or "").strip()
    word_count = len(answer.split())

    if word_count == 0:
        return {
            "overall": 0,
            "clarity": 0,
            "technical": 0,
            "relevance": 0,
            "completeness": 0,
            "strengths": [],
            "improvements": ["No answer was recorded. Try answering the question before submitting."],
            "scoring_method": "heuristic",
        }

    fillers = total_filler_count(answer)
    filler_ratio = fillers / max(word_count, 1)

    # Completeness: rewards reasonably developed answers, penalizes very short ones.
    completeness = min(100, max(10, int((word_count / 120) * 100)))

    # Clarity: penalized by filler ratio, rewarded by sentence structure.
    sentence_count = max(1, len(re.split(r"[.!?]+", answer)))
    avg_sentence_len = word_count / sentence_count
    clarity = 100
    clarity -= min(40, int(filler_ratio * 400))
    if avg_sentence_len > 40:
        clarity -= 10  # likely a rambling run-on
    clarity = max(10, min(100, clarity))

    # Relevance: crude keyword overlap between question and answer.
    q_words = {w.lower() for w in re.findall(r"[a-zA-Z]{4,}", question or "")}
    a_words = {w.lower() for w in re.findall(r"[a-zA-Z]{4,}", answer)}
    overlap = len(q_words & a_words)
    relevance = min(100, 50 + overlap * 8)

    # Technical content: rewards concrete signals (numbers, named tools/methods,
    # "because"/"so that" reasoning) since we can't judge domain correctness
    # without an LLM.
    has_numbers = bool(re.search(r"\d", answer))
    has_reasoning = bool(re.search(r"\b(because|so that|in order to|which allowed)\b", answer, re.I))
    has_example = bool(re.search(r"\b(for example|for instance|specifically|e\.g\.)\b", answer, re.I))
    technical = 55 + (10 if has_numbers else 0) + (15 if has_reasoning else 0) + (10 if has_example else 0)
    technical = min(100, technical)

    overall = round(
        0.3 * clarity + 0.25 * technical + 0.25 * relevance + 0.2 * completeness
    )

    strengths = []
    improvements = []
    if has_example:
        strengths.append("You backed up your answer with a concrete example.")
    if has_reasoning:
        strengths.append("You explained the reasoning behind your decisions, not just what you did.")
    if word_count >= 80:
        strengths.append("Your answer was appropriately detailed.")
    if not strengths:
        strengths.append("You addressed the question directly.")

    if filler_ratio > 0.03:
        improvements.append(f"Try reducing filler words ({fillers} detected) -- pause silently instead.")
    if word_count < 40:
        improvements.append("Expand your answer with more specific detail or a concrete example.")
    if not has_example:
        improvements.append("Give a specific example when discussing your experience.")
    if relevance < 60:
        improvements.append("Tie your answer back more directly to what was asked.")
    if not improvements:
        improvements.append("Keep refining your structure: situation, action, result.")

    return {
        "overall": overall,
        "clarity": clarity,
        "technical": technical,
        "relevance": relevance,
        "completeness": completeness,
        "strengths": strengths[:3],
        "improvements": improvements[:3],
        "scoring_method": "heuristic",
    }


# ---------------------------------------------------------------------------
# Report assembly
# ---------------------------------------------------------------------------

def build_final_report(history: list[dict[str, Any]]) -> dict[str, Any]:
    """history: list of per-question records, each shaped like the dict
    produced in app.py after every answer (question, answer, scores, metrics).
    Pure aggregation -- no network calls."""

    if not history:
        return {
            "overall_score": 0,
            "averages": {},
            "questions_attempted": 0,
            "strongest_areas": [],
            "areas_to_improve": [],
            "per_question": [],
            "recommended_practice": [
                "Complete at least one question to generate a personalized report."
            ],
            "struggled_questions": [],
            "next_practice": "Complete an interview to get a personalized recommendation.",
        }

    dims = ["clarity", "technical", "relevance", "completeness"]
    averages = {}
    for d in dims:
        vals = [h["scores"].get(d, 0) for h in history if h.get("scores")]
        averages[d] = round(statistics.mean(vals), 1) if vals else 0

    overall_vals = [h["scores"].get("overall", 0) for h in history if h.get("scores")]
    overall_score = round(statistics.mean(overall_vals)) if overall_vals else 0

    ranked = sorted(averages.items(), key=lambda kv: kv[1], reverse=True)
    strongest = [k.replace("_", " ").title() for k, v in ranked[:2] if v >= 60]
    weakest = [k.replace("_", " ").title() for k, v in ranked[::-1][:2] if v < 80]

    # Aggregate delivery metrics if present (voice/video modes)
    total_fillers = sum(h.get("metrics", {}).get("filler_words", 0) for h in history)
    speaking_times = [h.get("metrics", {}).get("speaking_time_seconds", 0) for h in history if h.get("metrics")]
    total_speaking_time = sum(speaking_times)
    wpm_vals = [h.get("metrics", {}).get("wpm", 0) for h in history if h.get("metrics", {}).get("wpm")]
    avg_wpm = round(statistics.mean(wpm_vals), 1) if wpm_vals else None

    recommended = []
    if averages.get("technical", 100) < 75:
        recommended.append("Explain your ML/technical decisions with concrete trade-offs and examples.")
    if averages.get("completeness", 100) < 75:
        recommended.append("Practice giving fuller answers using the STAR structure (Situation, Task, Action, Result).")
    if total_fillers and len(history) and (total_fillers / len(history)) > 3:
        recommended.append("Reduce filler words -- practice pausing silently instead of saying 'um'/'like'.")
    if averages.get("relevance", 100) < 75:
        recommended.append("Re-read the question before answering and make sure you address it directly.")
    if not recommended:
        recommended.append("Keep practicing to build consistency across question types.")

    struggled = [
        {"question": h["question"], "overall": h["scores"].get("overall", 0)}
        for h in history
        if h.get("scores") and h["scores"].get("overall", 100) < 60
    ]

    if overall_score >= 80:
        next_practice = "You're performing well -- try a Hard difficulty session or a Mixed interview type next."
    elif overall_score >= 60:
        next_practice = "Solid foundation -- repeat this difficulty and focus on the improvement notes above."
    else:
        next_practice = "Revisit fundamentals for this role at Easy difficulty before increasing difficulty."

    return {
        "overall_score": overall_score,
        "averages": averages,
        "questions_attempted": len(history),
        "strongest_areas": strongest or ["Not enough data yet"],
        "areas_to_improve": weakest or ["Not enough data yet"],
        "per_question": history,
        "total_filler_words": total_fillers,
        "total_speaking_time_seconds": total_speaking_time,
        "average_wpm": avg_wpm,
        "recommended_practice": recommended,
        "struggled_questions": struggled,
        "next_practice": next_practice,
    }


def format_seconds(seconds: float) -> str:
    seconds = int(seconds or 0)
    m, s = divmod(seconds, 60)
    return f"{m}m {s}s" if m else f"{s}s"


# ---------------------------------------------------------------------------
# Safe-call wrapper -- every external API call in the app should go through
# this so a missing key / network error / rate limit degrades gracefully
# instead of crashing Streamlit.
# ---------------------------------------------------------------------------

def safe_call(fn, *args, fallback=None, on_error=None, **kwargs):
    try:
        return fn(*args, **kwargs), None
    except Exception as exc:  # noqa: BLE001 - intentionally broad, this is a UX guard
        if on_error:
            on_error(exc)
        return fallback, exc


@dataclass
class Timer:
    """Small helper to measure elapsed wall-clock time for a recording."""
    start_time: float = field(default_factory=time.time)

    def elapsed(self) -> float:
        return time.time() - self.start_time