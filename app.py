"""
app.py
------
AI Interview Coach -- main Streamlit entry point.

Run with:  python -m streamlit run app.py

Pages: Dashboard, Practice Interview, Resume Analysis, Performance,
Interview History, Settings. All share one interview engine
(interviewer.py + evaluator.py + speech.py + video.py) and one local
SQLite history store (storage.py). API keys come from environment
variables only (config.py) -- see .env.example.
"""

from __future__ import annotations

import streamlit as st

st.set_page_config(page_title="AI Interview Coach", page_icon=None, layout="wide",
                    initial_sidebar_state="expanded")

import pandas as pd

import config
import theme
import storage
import speech
import video
from interviewer import AIInterviewer, LLMClient
from resume_parser import parse_resume, ParsedResume
from evaluator import evaluate_answer
from utils import build_final_report, format_seconds

theme.inject_css()

ROLE_OPTIONS = ["AI/ML Engineer", "Machine Learning Engineer", "Data Scientist",
                "Python Developer", "Software Engineer", "Other"]
EXPERIENCE_OPTIONS = ["Fresher", "Entry Level", "Intermediate"]
TYPE_OPTIONS = ["Technical", "HR", "Mixed", "AI/ML"]
DIFFICULTY_OPTIONS = ["Easy", "Medium", "Hard"]
DIFFICULTY_TO_INDEX = {"Easy": 0, "Medium": 1, "Hard": 2}
QUESTION_COUNT_OPTIONS = [5, 10, 15]
NAV_PAGES = ["Dashboard", "Practice Interview", "Resume Analysis", "Performance",
             "Interview History", "Settings"]


# ---------------------------------------------------------------------------
# Session state
# ---------------------------------------------------------------------------

def init_state() -> None:
    defaults = {
        "page": "Dashboard",
        "interview_stage": "setup",   # setup -> interviewing -> complete
        "setup": {
            "role": "AI/ML Engineer",
            "role_custom": "",
            "experience_level": "Intermediate",
            "interview_type": "Technical",
            "difficulty": "Medium",
            "num_questions": 10,
            "mode": "Text",
        },
        "resume": None,
        "interviewer": None,
        "current_question": None,
        "transcript_draft": "",
        "history": [],
        "video_buffer": None,
        "last_eval": None,
        "last_report": None,
        "saved_session_id": None,
        "stt_provider": "google_free",
        "tts_provider": "browser",
        "session_llm_provider": "none",
        "session_llm_key": "",
        "session_openai_key": "",
        "selected_history_id": None,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


init_state()
provider_status = config.get_provider_status()


def get_llm() -> LLMClient:
    provider, key, model = config.resolve_llm_provider(
        st.session_state["session_llm_provider"], st.session_state["session_llm_key"]
    )
    return LLMClient(provider=provider, api_key=key, model=model)


def get_openai_key() -> str | None:
    return config.resolve_openai_key(st.session_state["session_openai_key"])


def resolved_role() -> str:
    s = st.session_state["setup"]
    return s["role_custom"].strip() if s["role"] == "Other" and s["role_custom"].strip() else s["role"]


# ---------------------------------------------------------------------------
# Sidebar navigation
# ---------------------------------------------------------------------------

def render_sidebar() -> None:
    with st.sidebar:
        st.markdown(f"#### {config.APP_NAME}")
        st.markdown(f'<div class="aic-caption">{config.APP_TAGLINE}</div>', unsafe_allow_html=True)
        st.write("")
        for item in NAV_PAGES:
            is_active = st.session_state["page"] == item
            if st.button(item, key=f"nav_{item}", use_container_width=True,
                         type="primary" if is_active else "secondary"):
                st.session_state["page"] = item
                st.rerun()
        st.divider()
        llm = get_llm()
        dot = theme.status_dot(llm.available)
        label = f"{llm.provider.title()} connected" if llm.available else "Offline mode (heuristic scoring)"
        st.markdown(f'<div class="aic-caption">{dot}{label}</div>', unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Shared: score + report rendering
# ---------------------------------------------------------------------------

def render_score_block(record: dict) -> None:
    scores = record["scores"]
    st.metric("Overall Score", f"{scores['overall']}/100")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Technical Accuracy", scores["technical"])
    c2.metric("Relevance", scores["relevance"])
    c3.metric("Completeness", scores["completeness"])
    c4.metric("Clarity", scores["clarity"])

    metrics = record.get("metrics") or {}
    if metrics:
        st.markdown('<div class="aic-caption">Speaking analysis</div>', unsafe_allow_html=True)
        cols = st.columns(4)
        if metrics.get("speaking_time_seconds") is not None:
            cols[0].markdown(f"**{format_seconds(metrics['speaking_time_seconds'])}**<br>"
                              f'<span class="aic-caption">Speaking time</span>', unsafe_allow_html=True)
        if metrics.get("wpm"):
            cols[1].markdown(f"**{metrics['wpm']}**<br><span class='aic-caption'>Words / min</span>",
                              unsafe_allow_html=True)
        if metrics.get("filler_words") is not None:
            cols[2].markdown(f"**{metrics['filler_words']}**<br><span class='aic-caption'>Filler words</span>",
                              unsafe_allow_html=True)
        if metrics.get("long_pauses") is not None:
            cols[3].markdown(f"**{metrics['long_pauses']}**<br><span class='aic-caption'>Long pauses</span>",
                              unsafe_allow_html=True)
        if metrics.get("face_centered_ratio") is not None:
            st.markdown(
                f'<div class="aic-caption" style="margin-top:8px;">Framing: face centered in frame '
                f"{int(metrics['face_centered_ratio']*100)}% of the time. "
                f"This is a positioning signal only -- not eye-contact, emotion, or confidence detection."
                f"</div>", unsafe_allow_html=True)

    st.write("")
    colA, colB = st.columns(2)
    with colA:
        st.markdown("**Strengths**")
        for s in scores["strengths"]:
            st.markdown(f"- {s}")
    with colB:
        st.markdown("**Areas to improve**")
        for i in scores["improvements"]:
            st.markdown(f"- {i}")

    st.markdown(theme.badge(
        "AI-scored" if scores.get("scoring_method") == "llm" else "Heuristic fallback (no AI provider configured)",
        "accent" if scores.get("scoring_method") == "llm" else "muted"
    ), unsafe_allow_html=True)


def render_report_detail(report: dict, meta: dict | None = None) -> None:
    meta = meta or {}
    st.metric("Overall Score", f"{report['overall_score']}/100")
    st.caption(f"Questions attempted: {report['questions_attempted']}"
               + (f" · Role: {meta['role']}" if meta.get("role") else "")
               + (f" · Mode: {meta['mode']}" if meta.get("mode") else ""))

    avgs = report["averages"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Technical", avgs.get("technical", 0))
    c2.metric("Relevance", avgs.get("relevance", 0))
    c3.metric("Completeness", avgs.get("completeness", 0))
    c4.metric("Clarity", avgs.get("clarity", 0))

    if report.get("total_speaking_time_seconds"):
        st.markdown(
            f'<div class="aic-caption">Total speaking time: {format_seconds(report["total_speaking_time_seconds"])} · '
            f'Average pace: {report.get("average_wpm") or "n/a"} WPM · '
            f'Total filler words: {report.get("total_filler_words", 0)}</div>',
            unsafe_allow_html=True,
        )

    st.write("")
    colA, colB = st.columns(2)
    with colA:
        st.markdown("**Strongest areas**")
        for a in report["strongest_areas"]:
            st.markdown(f"- {a}")
    with colB:
        st.markdown("**Areas to improve**")
        for a in report["areas_to_improve"]:
            st.markdown(f"- {a}")

    if report.get("struggled_questions"):
        st.markdown("**Questions you struggled with**")
        for q in report["struggled_questions"]:
            st.markdown(f"- {q['question']} — scored {q['overall']}/100")

    st.markdown("**Recommended practice topics**")
    for i, rec in enumerate(report["recommended_practice"], 1):
        st.markdown(f"{i}. {rec}")

    st.markdown(f'**Suggested next practice:** {report.get("next_practice", "")}')

    st.divider()
    st.markdown("#### Question-by-question feedback")
    for i, record in enumerate(report["per_question"], 1):
        with st.expander(f"Q{i}: {record['question']}"):
            st.write(f"**Answer:** {record['answer']}")
            render_score_block(record)


# ---------------------------------------------------------------------------
# DASHBOARD
# ---------------------------------------------------------------------------

def render_dashboard() -> None:
    theme.hero(
        config.APP_NAME.upper(),
        config.APP_TAGLINE,
        "An AI-powered interview simulator that evaluates your technical answers, "
        "communication, and observable speaking patterns.",
    )

    agg = storage.aggregate_metrics()
    sessions = agg["sessions"]
    total_sessions = len(sessions)
    total_questions = sum(len(s.get("per_question", [])) for s in sessions)
    avg_score = round(sum(s["overall_score"] for s in sessions) / total_sessions) if total_sessions else 0
    best_score = max((s["overall_score"] for s in sessions), default=0)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Interview Sessions", total_sessions)
    c2.metric("Questions Practiced", total_questions)
    c3.metric("Average Score", f"{avg_score}/100" if total_sessions else "—")
    c4.metric("Best Score", f"{best_score}/100" if total_sessions else "—")

    st.write("")
    theme.section_title("Start Practice")

    mode_cards = [
        ("Text Interview", "Answer questions by typing. Fastest way to practice structure and content.", "Text"),
        ("Voice Interview", "Answer using your microphone with live speech-to-text transcription.", "Voice"),
        ("Video Interview", "Practice with webcam + microphone in a realistic interview environment.", "Video"),
    ]
    cols = st.columns(3)
    for col, (title, desc, mode_value) in zip(cols, mode_cards):
        with col:
            with st.container(border=True):
                st.markdown(f"**{title}**")
                st.markdown(f'<div class="aic-caption">{desc}</div>', unsafe_allow_html=True)
                st.write("")
                if st.button("Start", key=f"start_{mode_value}", use_container_width=True, type="primary"):
                    st.session_state["setup"]["mode"] = mode_value
                    st.session_state["interview_stage"] = "setup"
                    st.session_state["page"] = "Practice Interview"
                    st.rerun()


# ---------------------------------------------------------------------------
# PRACTICE INTERVIEW -- setup
# ---------------------------------------------------------------------------

def render_setup_form() -> None:
    theme.section_title("Interview Setup", "Configure your mock interview, then start when ready.")

    s = st.session_state["setup"]
    with st.container(border=True):
        col1, col2 = st.columns(2)
        with col1:
            s["role"] = st.selectbox("Target role", ROLE_OPTIONS, index=ROLE_OPTIONS.index(s["role"])
                                      if s["role"] in ROLE_OPTIONS else 0)
            if s["role"] == "Other":
                s["role_custom"] = st.text_input("Specify role", value=s.get("role_custom", ""))
            s["experience_level"] = st.selectbox("Experience level", EXPERIENCE_OPTIONS,
                                                  index=EXPERIENCE_OPTIONS.index(s["experience_level"]))
            s["interview_type"] = st.selectbox("Interview type", TYPE_OPTIONS,
                                                index=TYPE_OPTIONS.index(s["interview_type"]))
        with col2:
            s["difficulty"] = st.selectbox("Difficulty", DIFFICULTY_OPTIONS,
                                            index=DIFFICULTY_OPTIONS.index(s["difficulty"]))
            s["num_questions"] = st.select_slider("Number of questions", QUESTION_COUNT_OPTIONS,
                                                   value=s["num_questions"])
            s["mode"] = st.selectbox("Interview mode", ["Text", "Voice", "Video"],
                                      index=["Text", "Voice", "Video"].index(s["mode"]))

        if s["mode"] == "Voice" and not speech.mic_recorder_available():
            st.info("Microphone capture package not installed -- Voice mode will use the in-browser "
                     "recognition widget with a manual transcript box instead.")
        if s["mode"] == "Video" and not video.webrtc_available():
            st.warning("Video mode requires `streamlit-webrtc`, which isn't installed. "
                        "Choose Text or Voice mode, or install the dependency (see Settings).")

        st.write("")
        st.markdown("**Resume (optional)** — used to personalize questions to your actual projects.")
        uploaded = st.file_uploader("Upload resume", type=["pdf", "docx", "txt", "md"],
                                     label_visibility="collapsed")
        if uploaded is not None and st.session_state.get("_resume_name") != uploaded.name:
            parsed = parse_resume(uploaded)
            st.session_state["resume"] = parsed
            st.session_state["_resume_name"] = uploaded.name
            if parsed.warning:
                st.warning(parsed.warning)
            elif parsed.available:
                st.success(f"Resume parsed. Detected skills: {', '.join(parsed.skills[:8]) or 'none detected'}")

        resume: ParsedResume | None = st.session_state.get("resume")
        if resume and resume.available:
            st.markdown(theme.badge("Resume attached", "success"), unsafe_allow_html=True)

        st.write("")
        can_start = not (s["role"] == "Other" and not s["role_custom"].strip())
        if st.button("Start Interview", type="primary", disabled=not can_start):
            resume_text = resume.text if resume and resume.available else ""
            st.session_state["interviewer"] = AIInterviewer(
                role=resolved_role(),
                resume_text=resume_text,
                llm=get_llm(),
                total_questions=s["num_questions"],
                experience_level=s["experience_level"],
                interview_type=s["interview_type"],
                difficulty_index=DIFFICULTY_TO_INDEX[s["difficulty"]],
            )
            st.session_state["history"] = []
            st.session_state["current_question"] = None
            st.session_state["last_eval"] = None
            st.session_state["interview_stage"] = "interviewing"
            st.rerun()


# ---------------------------------------------------------------------------
# PRACTICE INTERVIEW -- live flow (Text / Voice / Video)
# ---------------------------------------------------------------------------

def ensure_current_question() -> None:
    interviewer: AIInterviewer = st.session_state["interviewer"]
    if st.session_state["current_question"] is None and not interviewer.is_complete():
        with st.spinner("Preparing next question..."):
            st.session_state["current_question"] = interviewer.next_question()


def submit_answer(answer_text: str, metrics: dict | None = None) -> None:
    interviewer: AIInterviewer = st.session_state["interviewer"]
    question = st.session_state["current_question"]["text"]
    resume: ParsedResume | None = st.session_state.get("resume")
    resume_text = resume.text if resume and resume.available else ""

    with st.spinner("Evaluating your answer..."):
        scores = evaluate_answer(question, answer_text, get_llm(), role=resolved_role(),
                                  resume_context=resume_text)

    interviewer.record_answer(question, answer_text)
    interviewer.adjust_difficulty(scores["overall"])

    record = {
        "question": question,
        "answer": answer_text,
        "scores": scores,
        "metrics": metrics or {},
        "mode": st.session_state["setup"]["mode"],
    }
    st.session_state["history"].append(record)
    st.session_state["last_eval"] = record
    st.session_state["current_question"] = None
    st.session_state["transcript_draft"] = ""
    st.session_state["video_buffer"] = None


def render_question_header() -> None:
    interviewer: AIInterviewer = st.session_state["interviewer"]
    n, total = interviewer.progress()
    col1, col2 = st.columns([3, 1])
    with col1:
        st.markdown(f'<div class="aic-caption">Question {n + 1} of {total} '
                     f'&nbsp;·&nbsp; {interviewer.difficulty().title()} difficulty '
                     f'&nbsp;·&nbsp; {interviewer.interview_type}</div>', unsafe_allow_html=True)
    with col2:
        st.progress((n) / total if total else 0)


def render_text_mode() -> None:
    interviewer: AIInterviewer = st.session_state["interviewer"]
    ensure_current_question()
    render_question_header()
    q = st.session_state["current_question"]["text"]
    n, _ = interviewer.progress()

    with st.container(border=True):
        st.markdown(f"#### {q}")
        answer = st.text_area("Your answer", height=180, key=f"answer_{n}", label_visibility="collapsed",
                               placeholder="Type your answer here...")
        col1, col2, col3 = st.columns([1, 1, 4])
        submit = col1.button("Submit Answer", type="primary", disabled=not answer.strip())
        skip = col2.button("Skip Question")
        if submit:
            submit_answer(answer)
            st.rerun()
        if skip:
            submit_answer("")
            st.rerun()

    if st.button("End Interview"):
        st.session_state["interview_stage"] = "complete"
        st.rerun()


def render_voice_mode() -> None:
    interviewer: AIInterviewer = st.session_state["interviewer"]
    ensure_current_question()
    render_question_header()
    q = st.session_state["current_question"]["text"]
    n, _ = interviewer.progress()

    with st.container(border=True):
        st.markdown(f"#### {q}")
        if st.button("Play Question (audio)"):
            openai_key = get_openai_key() if st.session_state["tts_provider"] == "openai_tts" else None
            speech.render_play_question(q, st.session_state["tts_provider"], openai_key)

        st.divider()
        if speech.mic_recorder_available():
            audio_bytes = speech.render_mic_recorder(key=f"mic_{n}")
            if audio_bytes and audio_bytes != "UNAVAILABLE":
                with st.spinner("Transcribing..."):
                    stt_key = get_openai_key() if st.session_state["stt_provider"] == "openai_whisper" else None
                    result = speech.transcribe(audio_bytes, st.session_state["stt_provider"], stt_key)
                if result.ok:
                    st.session_state["transcript_draft"] = result.text
                else:
                    st.error(result.error)
        else:
            st.caption("Using in-browser recognition -- copy the transcript into the box below.")
            speech.render_browser_stt_widget(key=f"browser_stt_{n}")

        transcript = st.text_area("Transcript (edit if needed)", value=st.session_state["transcript_draft"],
                                   height=140, key=f"voice_transcript_{n}")
        col1, col2 = st.columns([1, 1])
        if col1.button("Submit Answer", type="primary", disabled=not (transcript or "").strip()):
            submit_answer(transcript or "")
            st.rerun()
        if col2.button("Skip Question", key=f"skip_voice_{n}"):
            submit_answer("")
            st.rerun()

    if st.button("End Interview", key="end_voice"):
        st.session_state["interview_stage"] = "complete"
        st.rerun()


def render_video_mode() -> None:
    interviewer: AIInterviewer = st.session_state["interviewer"]
    ensure_current_question()
    render_question_header()
    q = st.session_state["current_question"]["text"]
    n, _ = interviewer.progress()

    with st.container(border=True):
        st.markdown(f"#### {q}")
        if st.button("Play Question (audio)"):
            openai_key = get_openai_key() if st.session_state["tts_provider"] == "openai_tts" else None
            speech.render_play_question(q, st.session_state["tts_provider"], openai_key)

        st.divider()
        if st.session_state["video_buffer"] is None:
            st.session_state["video_buffer"] = video.VideoAnswerBuffer()

        is_active = video.render_video_capture(st.session_state["video_buffer"], key=f"webrtc_{n}")
        st.markdown(f'<div class="aic-caption">Camera/microphone status: '
                     f'{"active" if is_active else "not started"}</div>', unsafe_allow_html=True)

        st.divider()
        if st.button("End Answer", disabled=not is_active):
            buf = st.session_state["video_buffer"]
            wav_bytes = buf.to_wav_bytes()
            stt_key = get_openai_key() if st.session_state["stt_provider"] == "openai_whisper" else None
            with st.spinner("Transcribing and analyzing..."):
                result = speech.transcribe(wav_bytes, st.session_state["stt_provider"], stt_key) if wav_bytes \
                    else speech.STTResult(error="No audio captured.")
                metrics = video.analyze_video_answer(buf, result.text if result.ok else "")
            if not result.ok:
                st.error(result.error)
            st.session_state["_pending_video_transcript"] = result.text
            st.session_state["_pending_video_metrics"] = metrics
            st.rerun()

        if st.session_state.get("_pending_video_transcript") is not None:
            transcript = st.text_area("Transcript (edit if needed)",
                                       value=st.session_state["_pending_video_transcript"], height=140,
                                       key=f"video_transcript_{n}")
            col1, col2 = st.columns([1, 1])
            if col1.button("Submit Answer", type="primary", disabled=not (transcript or "").strip()):
                metrics = st.session_state.pop("_pending_video_metrics", {})
                submit_answer(transcript or "", metrics=metrics)
                st.session_state.pop("_pending_video_transcript", None)
                st.rerun()
            if col2.button("Skip Question", key=f"skip_video_{n}"):
                st.session_state.pop("_pending_video_transcript", None)
                st.session_state.pop("_pending_video_metrics", None)
                submit_answer("")
                st.rerun()

    if st.button("End Interview", key="end_video"):
        st.session_state["interview_stage"] = "complete"
        st.rerun()


def render_interview_flow() -> None:
    interviewer: AIInterviewer = st.session_state["interviewer"]

    if interviewer.is_complete():
        st.session_state["interview_stage"] = "complete"
        st.rerun()
        return

    if st.session_state["last_eval"] is not None and st.session_state["current_question"] is None:
        with st.container(border=True):
            st.markdown("#### Last answer feedback")
            render_score_block(st.session_state["last_eval"])
        col1, col2 = st.columns(2)
        if col1.button("Next Question", type="primary"):
            st.session_state["last_eval"] = None
            st.rerun()
        if col2.button("End Interview Early", key="end_early"):
            st.session_state["interview_stage"] = "complete"
            st.rerun()
        return

    mode = st.session_state["setup"]["mode"]
    if mode == "Text":
        render_text_mode()
    elif mode == "Voice":
        render_voice_mode()
    elif mode == "Video":
        render_video_mode()


def render_interview_complete() -> None:
    if st.session_state["last_report"] is None:
        report = build_final_report(st.session_state["history"])
        st.session_state["last_report"] = report
        if report["questions_attempted"] > 0 and st.session_state["saved_session_id"] is None:
            s = st.session_state["setup"]
            session_id = storage.save_session(resolved_role(), s["mode"], s["interview_type"],
                                               s["difficulty"], report)
            st.session_state["saved_session_id"] = session_id

    st.success("Interview complete — saved to your Interview History.")
    render_report_detail(st.session_state["last_report"],
                          {"role": resolved_role(), "mode": st.session_state["setup"]["mode"]})

    st.divider()
    if st.button("Start New Practice", type="primary"):
        for k in ["interviewer", "current_question", "history", "last_eval", "video_buffer",
                  "last_report", "saved_session_id"]:
            st.session_state.pop(k, None)
        init_state()
        st.session_state["interview_stage"] = "setup"
        st.rerun()


def render_practice_interview() -> None:
    stage = st.session_state["interview_stage"]
    if stage == "setup":
        render_setup_form()
    elif stage == "interviewing":
        render_interview_flow()
    elif stage == "complete":
        render_interview_complete()


# ---------------------------------------------------------------------------
# RESUME ANALYSIS
# ---------------------------------------------------------------------------

def render_resume_analysis() -> None:
    theme.section_title("Resume Analysis", "Upload your resume to personalize interview questions to your actual projects.")

    with st.container(border=True):
        uploaded = st.file_uploader("Upload resume (PDF, DOCX, or TXT)", type=["pdf", "docx", "txt", "md"])
        if uploaded is not None:
            parsed = parse_resume(uploaded)
            st.session_state["resume"] = parsed
            st.session_state["_resume_name"] = uploaded.name
            if parsed.warning:
                st.warning(parsed.warning)

    resume: ParsedResume | None = st.session_state.get("resume")
    if not resume or not resume.available:
        st.info("No resume analyzed yet. Upload one above.")
        return

    st.write("")
    theme.section_title("Resume Summary")
    sections = {
        "education": "Not detected in resume text.",
        "experience": "Not detected in resume text.",
        "projects": "Not detected in resume text.",
        "certifications": "Not detected in resume text.",
    }

    if resume.skills:
        sections["projects"] = "Detected skills/tools: " + ", ".join(resume.skills)
    labels = {"education": "Education", "experience": "Experience", "projects": "Projects",
              "certifications": "Certifications"}
    cols = st.columns(2)
    for i, (key, label) in enumerate(labels.items()):
        with cols[i % 2]:
            with st.container(border=True):
                st.markdown(f"**{label}**")
                st.markdown(f'<div class="aic-caption">{sections.get(key) or "Not detected in resume text."}</div>',
                            unsafe_allow_html=True)

    st.write("")
    with st.container(border=True):
        st.markdown("**Skills detected**")
        if resume.skills:
            st.markdown(" ".join(theme.badge(s, "accent") for s in resume.skills), unsafe_allow_html=True)
        else:
            st.markdown('<div class="aic-caption">No recognized technical keywords detected.</div>',
                        unsafe_allow_html=True)

    st.write("")
    with st.container(border=True):
        st.markdown("**Potential interview topics from this resume**")
        st.markdown('<div class="aic-caption">Based on detected skills -- the AI interviewer (when an '
                     "AI provider is configured) will also generate specific follow-ups referencing your "
                     "actual projects.</div>", unsafe_allow_html=True)
        if resume.skills:
            for skill in resume.skills[:8]:
                st.markdown(f"- Why did you choose **{skill}** for one of your projects, and what were the trade-offs?")

    st.write("")
    if st.button("Generate Interview From Resume", type="primary"):
        st.session_state["interview_stage"] = "setup"
        st.session_state["page"] = "Practice Interview"
        st.rerun()


# ---------------------------------------------------------------------------
# PERFORMANCE
# ---------------------------------------------------------------------------

def render_performance() -> None:
    theme.section_title("Performance", "Analytics across all your completed interview sessions.")

    agg = storage.aggregate_metrics()
    if not agg["has_data"]:
        st.info("No completed interviews yet. Finish a Practice Interview to see analytics here.")
        return

    sessions = agg["sessions"]
    df = pd.DataFrame(sessions)
    df["created_at"] = pd.to_datetime(df["created_at"])
    for dim in ["technical", "relevance", "completeness", "clarity"]:
        df[dim] = df["averages"].apply(lambda a: a.get(dim, 0))

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Overall", round(df["overall_score"].mean()))
    c2.metric("Technical", round(df["technical"].mean()))
    c3.metric("Communication (Clarity)", round(df["clarity"].mean()))
    c4.metric("Relevance", round(df["relevance"].mean()))
    c5.metric("Completeness", round(df["completeness"].mean()))

    voice_video = df[df["average_wpm"].notna()]
    if not voice_video.empty:
        st.write("")
        st.markdown('<div class="aic-caption">Voice / Video sessions</div>', unsafe_allow_html=True)
        c1, c2, c3 = st.columns(3)
        c1.metric("Avg WPM", round(voice_video["average_wpm"].mean()))
        c2.metric("Avg Filler Words", round(voice_video["total_filler_words"].mean()))
        c3.metric("Avg Speaking Time", format_seconds(voice_video["total_speaking_time_seconds"].mean()))

    st.write("")
    with st.container(border=True):
        st.markdown("**Performance by interview**")
        chart_df = df.set_index("created_at")[["overall_score"]].rename(columns={"overall_score": "Overall score"})
        st.line_chart(chart_df, height=240)

    col1, col2 = st.columns(2)
    with col1:
        with st.container(border=True):
            st.markdown("**Technical performance trend**")
            st.line_chart(df.set_index("created_at")[["technical"]], height=220)
    with col2:
        with st.container(border=True):
            st.markdown("**Communication trend**")
            st.line_chart(df.set_index("created_at")[["clarity"]], height=220)

    with st.container(border=True):
        st.markdown("**Difficulty vs. score**")
        by_difficulty = df.groupby("difficulty")["overall_score"].mean().reindex(DIFFICULTY_OPTIONS).dropna()
        if not by_difficulty.empty:
            st.bar_chart(by_difficulty, height=220)
        else:
            st.markdown('<div class="aic-caption">Not enough data across difficulty levels yet.</div>',
                        unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# INTERVIEW HISTORY
# ---------------------------------------------------------------------------

def render_history() -> None:
    theme.section_title("Interview History", "Every completed session is stored locally so you can revisit past reports.")

    sessions = storage.list_sessions()
    if not sessions:
        st.info("No interviews completed yet.")
        return

    for s in sessions:
        with st.container(border=True):
            col1, col2, col3, col4, col5 = st.columns([2, 2, 1, 1, 1])
            col1.markdown(f"**{s.role}**")
            col2.markdown(f'<span class="aic-caption">{s.created_at[:16].replace("T", " ")}</span>',
                          unsafe_allow_html=True)
            col3.markdown(theme.badge(s.mode, "muted"), unsafe_allow_html=True)
            col4.markdown(f"{s.questions_attempted} Qs")
            col5.markdown(f"**{s.overall_score}**/100")

            btn_col, del_col = st.columns([1, 1])
            if btn_col.button("View Report", key=f"view_{s.id}"):
                st.session_state["selected_history_id"] = s.id
                st.rerun()
            if del_col.button("Delete", key=f"del_{s.id}"):
                storage.delete_session(s.id)
                if st.session_state["selected_history_id"] == s.id:
                    st.session_state["selected_history_id"] = None
                st.rerun()

            if st.session_state["selected_history_id"] == s.id:
                report = storage.get_session_report(s.id)
                if report:
                    st.divider()
                    render_report_detail(report, {"role": s.role, "mode": s.mode})


# ---------------------------------------------------------------------------
# SETTINGS
# ---------------------------------------------------------------------------

def render_settings() -> None:
    theme.section_title("Settings", "Provider configuration, speech/video status, and privacy information.")

    with st.container(border=True):
        st.markdown("**AI provider status**")
        st.markdown(theme.status_dot(provider_status.anthropic_configured) +
                     f"Anthropic API key {'configured' if provider_status.anthropic_configured else 'not configured'} (ANTHROPIC_API_KEY)",
                     unsafe_allow_html=True)
        st.markdown(theme.status_dot(provider_status.openai_configured) +
                     f"OpenAI API key {'configured' if provider_status.openai_configured else 'not configured'} (OPENAI_API_KEY)",
                     unsafe_allow_html=True)
        st.markdown('<div class="aic-caption" style="margin-top:6px;">Set these in a local .env file '
                     "(see .env.example). Without either key, question generation and scoring use the "
                     "offline fallback engine automatically.</div>", unsafe_allow_html=True)

    st.write("")
    with st.container(border=True):
        st.markdown("**Speech & video configuration**")
        rows = [
            ("Free speech-to-text (SpeechRecognition)", provider_status.google_free_stt_configured),
            ("Webcam capture (streamlit-webrtc + av)", provider_status.webrtc_configured),
            ("Mic recorder (streamlit-mic-recorder)", provider_status.mic_recorder_configured),
            ("Face-framing detection (opencv)", provider_status.face_detection_configured),
        ]
        for label, ok in rows:
            st.markdown(theme.status_dot(ok) + f"{label} — {'available' if ok else 'not installed'}",
                        unsafe_allow_html=True)

        st.write("")
        st.session_state["stt_provider"] = st.selectbox(
            "Preferred speech-to-text provider", ["google_free", "openai_whisper"],
            index=["google_free", "openai_whisper"].index(st.session_state["stt_provider"]))
        st.session_state["tts_provider"] = st.selectbox(
            "Preferred text-to-speech provider", ["browser", "openai_tts"],
            index=["browser", "openai_tts"].index(st.session_state["tts_provider"]))

    st.write("")
    with st.expander("Advanced: temporary session override (not saved to disk)"):
        st.caption("Only use this for local testing without a .env file. This key lives in memory for "
                    "this browser tab only and is cleared when you close it.")
        st.session_state["session_llm_provider"] = st.selectbox(
            "Temporary LLM provider", ["none", "anthropic", "openai"],
            index=["none", "anthropic", "openai"].index(st.session_state["session_llm_provider"]))
        if st.session_state["session_llm_provider"] != "none":
            st.session_state["session_llm_key"] = st.text_input("Temporary API key", type="password",
                                                                  value=st.session_state["session_llm_key"])
        st.session_state["session_openai_key"] = st.text_input(
            "Temporary OpenAI key (for Whisper/TTS only, if different)", type="password",
            value=st.session_state["session_openai_key"])

    st.write("")
    with st.container(border=True):
        st.markdown("**Privacy**")
        st.markdown(
            '<div class="aic-caption">Webcam/microphone access starts only when you click the on-screen '
            "control. Audio/video is processed in memory for the current answer only and is never written "
            "to disk. Interview history (questions, answers, scores) is stored locally in a SQLite file "
            "next to the app. Nothing is sent to a third party beyond the STT/TTS/LLM provider you "
            "explicitly configure, and only when a feature that needs it is used.</div>",
            unsafe_allow_html=True,
        )


# ---------------------------------------------------------------------------
# Router
# ---------------------------------------------------------------------------

render_sidebar()

page = st.session_state["page"]
if page == "Dashboard":
    render_dashboard()
elif page == "Practice Interview":
    render_practice_interview()
elif page == "Resume Analysis":
    render_resume_analysis()
elif page == "Performance":
    render_performance()
elif page == "Interview History":
    render_history()
elif page == "Settings":
    render_settings()


