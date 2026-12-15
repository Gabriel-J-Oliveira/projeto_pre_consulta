"""One safe progress projection shared by the medical and reception interfaces.

Progress counts resolved P1–P8 answers. The currently displayed question is a
separate indicator and is never counted as completed until an answer is stored.
"""

CORE_QUESTIONS = tuple(f"P{number}" for number in range(1, 9))
RESOLVED_OUTCOMES = {"answered", "partial", "unknown", "declined", "not_applicable"}


def project_interview_progress(session):
    answers = (session.answers or {}) if session else {}
    completed = [question for question in CORE_QUESTIONS
                 if (answers.get(question) or {}).get("outcome") in RESOLVED_OUTCOMES]
    pending = [question for question in CORE_QUESTIONS if question not in completed]
    accepted = bool((answers.get("P0") or {}).get("outcome") == "answered")
    current = session.current_question if session else None
    if not accepted:
        current = None
    elif session.state in {"completed", "declined", "cancelled"}:
        current = None
    percent = (len(completed) * 100 / len(CORE_QUESTIONS)) if accepted else 0
    return {
        "current_stage": current,
        "completed_stages": completed if accepted else [],
        "pending_stages": pending if accepted else list(CORE_QUESTIONS),
        "completed_count": len(completed) if accepted else 0,
        "pending_count": len(pending) if accepted else len(CORE_QUESTIONS),
        "total_stages": len(CORE_QUESTIONS),
        "percent": percent,
        "partial_stages": [question for question in completed
                           if (answers.get(question) or {}).get("outcome") == "partial"],
    }
