"""Question bank used by the frontend and HR interviewer."""

DEFAULT_QUESTIONS = {
    "AI/ML Engineer": [
        "Walk me through a machine learning project you are proud of, from data to deployment.",
        "How do you handle an imbalanced dataset, and which metrics do you trust?",
        "Explain overfitting and three ways you have dealt with it.",
        "How would you deploy a model to production and monitor it?",
    ],
    "Full-Stack Developer": [
        "Walk me through a full-stack project you built, including the architecture.",
        "How do you design a REST API so it stays maintainable?",
        "Tell me about a difficult bug you tracked down.",
    ],
    "Data Analyst": [
        "Tell me about an analysis that changed a decision.",
        "How do you clean and validate a messy dataset?",
    ],
    "HR / Behavioral only": [
        "Tell me about a time you worked in a team and faced a disagreement.",
        "Describe a deadline you were afraid of missing.",
    ],
}

def get_fallback_question(role, difficulty, asked_questions=None):
    """Return a question that has not already been asked."""
    asked_questions = asked_questions or []
    role_questions = DEFAULT_QUESTIONS.get(
        role, DEFAULT_QUESTIONS["AI/ML Engineer"]
    )

    for question in role_questions:
        if question not in asked_questions:
            return question

    extra_questions = [
        f"What skills are important for a {role} role?",
        f"Describe a challenging project relevant to {role}.",
        f"How do you debug code when it does not work as expected?",
    ]

    for question in extra_questions:
        if question not in asked_questions:
            return question

    return f"Explain a technical concept relevant to your {role} role."
