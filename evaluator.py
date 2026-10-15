"""Claude-powered HR brain: live follow-ups during the call + final report."""
import json
import re

import anthropic

MODEL = "claude-sonnet-4-6"

HR_SYSTEM = (
    "You are Priya, a warm, professional HR interviewer running a spoken video interview. "
    "Your replies are read aloud, so write 1-2 short plain sentences: no lists, no markdown."
)


def _client(api_key: str) -> anthropic.Anthropic:
    return anthropic.Anthropic(api_key=api_key)


def _text(resp) -> str:
    return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text").strip()


def turn(api_key, role, name, question, answer, followup_allowed):
    """Decide: ask one follow-up, or acknowledge and move on."""
    prompt = (
        f"Role being interviewed for: {role}\nCandidate: {name}\n"
        f"Question asked: {question}\nCandidate's spoken answer: {answer}\n\n"
        f"Follow-up allowed: {followup_allowed}\n"
        "Reply ONLY with JSON: {\"action\": \"followup\" or \"next\", \"say\": \"...\"}.\n"
        "Use followup only if allowed AND the answer is vague, shallow or missing an example; "
        "then say one specific probing question about what they said. "
        "Otherwise action is next and say is a brief natural acknowledgement (no new question)."
    )
    resp = _client(api_key).messages.create(
        model=MODEL, max_tokens=200, system=HR_SYSTEM,
        messages=[{"role": "user", "content": prompt}],
    )
    m = re.search(r"\{.*\}", _text(resp), re.S)
    data = json.loads(m.group(0))
    action = data.get("action") if data.get("action") in ("followup", "next") else "next"
    if action == "followup" and not followup_allowed:
        action = "next"
    return {"action": action, "say": str(data.get("say", "")).strip()}


def report(api_key, role, items):
    """items: [{question, answer, words, fillers, wpm}] -> plain-text coaching summary."""
    lines = "\n".join(
        f"Q{i+1}: {x['question']}\nA: {x['answer'] or '(no answer)'}\n"
        f"[{x.get('words',0)} words, {x.get('fillers',0)} fillers, {x.get('wpm',0)} wpm]"
        for i, x in enumerate(items)
    )
    prompt = (
        f"Interview for {role}. Give honest, specific coaching feedback in plain text (no markdown), "
        "about 200 words: 2 strengths, 3 improvements, then one line per question with a tip "
        "and a better way to open the answer.\n\n" + lines
    )
    resp = _client(api_key).messages.create(
        model=MODEL, max_tokens=900,
        messages=[{"role": "user", "content": prompt}],
    )
    return _text(resp)
def evaluate_answer(question, answer, llm, role="AI/ML Engineer", resume_context=""):
    """Score an interview answer and provide feedback."""
    answer = (answer or "").strip()

    if not answer:
        return {
            "overall": 0,
            "technical": 0,
            "relevance": 0,
            "completeness": 0,
            "clarity": 0,
            "strengths": ["No answer was provided."],
            "improvements": ["Try answering the question with a clear example."],
            "scoring_method": "heuristic",
        }

    system = (
        "You are an interview answer evaluator. Score fairly from 0 to 100. "
        "Return JSON only with integer fields technical, relevance, completeness, clarity, "
        "a list of strengths, and a list of improvements. "
        "Technical means correctness for the role; relevance means answering the question; "
        "completeness means enough detail and examples; clarity means understandable communication."
    )

    prompt = (
        f"Role: {role}\nQuestion: {question}\nAnswer: {answer}\n"
        f"Resume context: {resume_context[:4000]}\n"
        "Evaluate this answer. Return JSON with technical, relevance, completeness, "
        "clarity, strengths, improvements."
    )

    data = None
    if llm and getattr(llm, "available", False):
        data = llm.complete_json(system, prompt, max_tokens=500)

    if isinstance(data, dict):
        try:
            technical = max(0, min(100, int(data.get("technical", 0))))
            relevance = max(0, min(100, int(data.get("relevance", 0))))
            completeness = max(0, min(100, int(data.get("completeness", 0))))
            clarity = max(0, min(100, int(data.get("clarity", 0))))
            strengths = data.get("strengths", [])
            improvements = data.get("improvements", [])
            overall = round((technical + relevance + completeness + clarity) / 4)

            return {
                "overall": overall,
                "technical": technical,
                "relevance": relevance,
                "completeness": completeness,
                "clarity": clarity,
                "strengths": strengths if isinstance(strengths, list) else [],
                "improvements": improvements if isinstance(improvements, list) else [],
                "scoring_method": "llm",
            }
        except (TypeError, ValueError):
            pass

    # Fallback when no AI provider is configured or AI scoring fails.
    words = answer.split()
    word_count = len(words)
    relevance = 70 if any(word.lower() in answer.lower() for word in question.split() if len(word) > 4) else 50
    completeness = min(90, 30 + word_count * 2)
    clarity = 75 if word_count >= 15 else 55
    technical = min(85, 35 + word_count)
    overall = round((technical + relevance + completeness + clarity) / 4)

    return {
        "overall": overall,
        "technical": technical,
        "relevance": relevance,
        "completeness": completeness,
        "clarity": clarity,
        "strengths": ["Your answer addresses the interview question."],
        "improvements": ["Add specific details and a real project example."],
        "scoring_method": "heuristic",
    }
