"""
interviewer.py
---------------
The AI interviewer "brain":
  - LLMClient: thin wrapper around Anthropic / OpenAI so the rest of the app
    doesn't care which provider (or neither) is configured.
  - AIInterviewer: holds conversation state, decides the next question
    (adaptive follow-up via LLM, or a curated fallback bank), tracks
    difficulty, and avoids repeats.

This is the ONLY file that talks to a chat-completion LLM API. speech.py
handles STT/TTS providers separately, evaluator.py reuses LLMClient for
scoring but doesn't instantiate its own client.
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass, field
from typing import Any

from questions import get_fallback_question


# ---------------------------------------------------------------------------
# LLM client wrapper
# ---------------------------------------------------------------------------

@dataclass
class LLMClient:
    """Wraps whichever provider the user configured. `available` is False
    (not an exception) when no key is set, so callers can branch cleanly."""

    provider: str = "none"          # "anthropic" | "openai" | "none"
    api_key: str | None = None
    model: str | None = None

    @property
    def available(self) -> bool:
        return bool(self.provider != "none" and self.api_key)

    def complete_json(self, system: str, user: str, max_tokens: int = 600) -> dict[str, Any] | None:
        """Ask the model to return ONLY JSON, parse it. Returns None on any
        failure (missing key, network error, bad JSON) so callers always
        have a heuristic fallback path."""
        if not self.available:
            return None
        try:
            raw = self._complete_text(system, user, max_tokens)
            cleaned = raw.strip()
            if cleaned.startswith("```"):
                cleaned = cleaned.strip("`")
                cleaned = cleaned.split("\n", 1)[-1] if "\n" in cleaned else cleaned
            first, last = cleaned.find("{"), cleaned.rfind("}")
            if first == -1 or last == -1:
                return None
            return json.loads(cleaned[first : last + 1])
        except Exception:  # noqa: BLE001 - degrade to fallback, never crash the UI
            return None

    def complete_text(self, system: str, user: str, max_tokens: int = 300) -> str | None:
        if not self.available:
            return None
        try:
            return self._complete_text(system, user, max_tokens)
        except Exception:  # noqa: BLE001
            return None

    def _complete_text(self, system: str, user: str, max_tokens: int) -> str:
        if self.provider == "anthropic":
            import anthropic

            client = anthropic.Anthropic(api_key=self.api_key)
            resp = client.messages.create(
                model=self.model or "claude-sonnet-4-5",
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
            return "".join(getattr(b, "text", "") for b in resp.content if getattr(b, "type", "") == "text")

        if self.provider == "openai":
            from openai import OpenAI

            client = OpenAI(api_key=self.api_key)
            resp = client.chat.completions.create(
                model=self.model or "gpt-4o-mini",
                max_tokens=max_tokens,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            )
            return resp.choices[0].message.content or ""

        raise RuntimeError(f"Unknown provider: {self.provider}")


# ---------------------------------------------------------------------------
# Interviewer
# ---------------------------------------------------------------------------

DIFFICULTY_LEVELS = ["easy", "medium", "hard"]


@dataclass
class AIInterviewer:
    role: str
    resume_text: str = ""
    llm: LLMClient = field(default_factory=LLMClient)
    total_questions: int = 10
    experience_level: str = "Intermediate"     # Fresher | Entry Level | Intermediate
    interview_type: str = "Technical"          # Technical | HR | Mixed | AI/ML

    asked_questions: list[str] = field(default_factory=list)
    conversation: list[dict[str, str]] = field(default_factory=list)  # [{question, answer}]
    difficulty_index: int = 1  # start at "medium"

    def difficulty(self) -> str:
        return DIFFICULTY_LEVELS[max(0, min(len(DIFFICULTY_LEVELS) - 1, self.difficulty_index))]

    def adjust_difficulty(self, last_score: int) -> None:
        """Simple adaptive rule: two strong answers in a row bump difficulty
        up, a weak answer eases it back down. Kept simple and explainable
        rather than a black box."""
        if last_score >= 85 and self.difficulty_index < len(DIFFICULTY_LEVELS) - 1:
            self.difficulty_index += 1
        elif last_score < 55 and self.difficulty_index > 0:
            self.difficulty_index -= 1

    def next_question(self) -> dict[str, str]:
        """Returns {"text": ..., "source": "llm"|"fallback", "type": "new"|"followup"}."""
        if self.llm.available:
            llm_question = self._llm_next_question()
            if llm_question:
                self.asked_questions.append(llm_question)
                return {"text": llm_question, "source": "llm",
                        "type": "followup" if self.conversation else "new"}

        # Fallback: curated bank, adapted by difficulty/role/interview type.
        fallback = get_fallback_question(self.role, self.difficulty(), self.asked_questions,
                                          interview_type=self.interview_type)
        self.asked_questions.append(fallback)
        return {"text": fallback, "source": "fallback", "type": "new"}

    def _llm_next_question(self) -> str | None:
        history_text = "\n".join(
            f"Q{i+1}: {turn['question']}\nCandidate: {turn['answer']}"
            for i, turn in enumerate(self.conversation[-4:])  # keep prompt bounded
        )
        system = (
            "You are an experienced interviewer conducting a live interview. "
            "Ask exactly ONE question at a time, in a natural, conversational tone. "
            "Prefer a specific follow-up that digs into something the candidate just said "
            "(a tool, a decision, a trade-off, a number) over a generic new topic. "
            "Match the requested interview type: 'Technical'/'AI/ML' means concrete technical "
            "questions (ML, DL, NLP, CV, statistics, data pipelines, deployment, MLOps, etc. as "
            "fits the role); 'HR' means behavioral/situational questions only; 'Mixed' alternates "
            "between the two. Calibrate difficulty to the stated experience level. "
            "Never repeat a question already asked. Do not include preamble, numbering, "
            "or explanation -- output only the question text itself."
        )
        user = (
            f"Role being interviewed for: {self.role}\n"
            f"Candidate experience level: {self.experience_level}\n"
            f"Interview type: {self.interview_type}\n"
            f"Difficulty level: {self.difficulty()}\n"
            f"Resume context (may be empty): {self.resume_text[:2000]}\n"
            f"Questions already asked: {self.asked_questions}\n"
            f"Recent conversation:\n{history_text or '(interview just started)'}\n\n"
            "Give the next interview question now."
        )
        text = self.llm.complete_text(system, user, max_tokens=150)
        if not text:
            return None
        text = text.strip().strip('"')
        if text in self.asked_questions:
            return None
        return text

    def record_answer(self, question: str, answer: str) -> None:
        self.conversation.append({"question": question, "answer": answer})

    def is_complete(self) -> bool:
        return len(self.conversation) >= self.total_questions

    def progress(self) -> tuple[int, int]:
        return (len(self.conversation), self.total_questions)
