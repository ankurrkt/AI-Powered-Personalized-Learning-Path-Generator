"""Authenticated retrieval-augmented learning assistant endpoints."""

from flask import Blueprint, current_app, g, jsonify, request
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from ..extensions import db
from ..models.career import CareerRole
from ..models.learning_path import LearningPath
from ..models.rag import RagChunk, RagSource
from ..rag.provider import RagProviderError, classify_copilot_request
from ..rag.service import RagError, answer_question
from ..services.learning_journey import (
    AmbiguousCareerGoal, UnsupportedCareerGoal, create_learning_journey,
    resolve_career_goal,
)
from ..services.auth import csrf_required, login_required
from ..services.skill_gap_engine import persist_analysis, score_career
from ..services.roadmap_engine import RoadmapError
from ..skill_gap.career_catalog import ASSESSMENT_SKILL_NAMES

resources_bp = Blueprint("resources", __name__)


@resources_bp.get("/status")
@login_required
def status():
    source_count = db.session.scalar(select(func.count(RagSource.id))) or 0
    chunk_count = db.session.scalar(select(func.count(RagChunk.id))) or 0
    return jsonify(
        ready=source_count > 0 and chunk_count > 0,
        indexed_source_count=source_count,
        indexed_chunk_count=chunk_count,
        provider=current_app.config["RAG_PROVIDER"],
    )


@resources_bp.post("/chat")
@login_required
@csrf_required
def chat():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="Expected a JSON question object."), 400
    question = payload.get("question")
    if not isinstance(question, str):
        return jsonify(error="Enter a learning question."), 400
    try:
        result = answer_question(g.current_user.profile, question)
    except RagError as error:
        return jsonify(error=str(error)), 422
    except RagProviderError as error:
        return jsonify(error=str(error)), 503
    return jsonify(**result)


@resources_bp.post("/copilot")
@login_required
@csrf_required
def copilot():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="Send a chat message as JSON."), 400
    message = payload.get("message")
    if not isinstance(message, str) or not message.strip():
        return jsonify(error="Enter a message for the learning copilot."), 400
    message = message.strip()
    if len(message) > 1000:
        return jsonify(error="Keep each message under 1000 characters."), 422
    raw_history = payload.get("history", [])
    if not isinstance(raw_history, list) or len(raw_history) > 12:
        return jsonify(error="Chat history must contain at most 12 messages."), 400
    history = []
    for turn in raw_history:
        if (
            not isinstance(turn, dict)
            or turn.get("role") not in {"user", "assistant"}
            or not isinstance(turn.get("content"), str)
            or len(turn["content"]) > 1000
        ):
            return jsonify(error="Each chat history entry must have a role and short text."), 400
        history.append({"role": turn["role"], "content": turn["content"]})

    profile = g.current_user.profile
    career_rows = db.session.scalars(
        select(CareerRole).where(CareerRole.is_active.is_(True))
    ).all()
    selected_career = next(
        (row for row in career_rows if row.id == profile.target_career_id), None
    )
    active_path = db.session.scalar(
        select(LearningPath.id).where(
            LearningPath.student_id == profile.id,
            LearningPath.status == "active",
        ).order_by(LearningPath.created_at.desc(), LearningPath.id.desc()).limit(1)
    )
    try:
        decision = classify_copilot_request(
            message,
            history[-8:],
            [
                {"career_id": row.id, "title": row.title, "description": row.description}
                for row in career_rows
            ],
            sorted(ASSESSMENT_SKILL_NAMES),
            {
                "selected_career": selected_career.title if selected_career else None,
                "has_active_learning_path": active_path is not None,
            },
        )
        intent = decision["intent"]

        if intent == "create_learning_path":
            goal = decision["goal"].strip() or message
            career = next(
                (row for row in career_rows if row.id == decision["career_id"]), None
            )
            try:
                career, _, path = create_learning_journey(
                    profile, goal, career=career
                )
            except (AmbiguousCareerGoal, UnsupportedCareerGoal) as error:
                db.session.rollback()
                return jsonify(reply=str(error), sources=[], action=None)
            db.session.commit()
            planner = path.generation_metadata["planner"]
            return jsonify(
                reply=planner["summary"],
                sources=planner["sources"],
                action={
                    "type": "navigate",
                    "path": "/path",
                    "label": "Open your generated learning path",
                },
                career={"career_id": career.id, "title": career.title},
                roadmap_id=path.id,
            )

        if intent == "analyze_skill_gaps":
            career_id = decision["career_id"] or profile.target_career_id
            try:
                career = next(
                    (row for row in career_rows if row.id == career_id), None
                )
                if career is None and decision["goal"].strip():
                    career = resolve_career_goal(decision["goal"].strip())
                if career is None:
                    return jsonify(
                        reply=(
                            decision["clarification"].strip()
                            or "Which career should I analyze? Tell me a target role, such as Data Scientist or AI Engineer."
                        ),
                        sources=[],
                        action=None,
                    )
            except (AmbiguousCareerGoal, UnsupportedCareerGoal) as error:
                return jsonify(reply=str(error), sources=[], action=None)
            profile.target_career_id = career.id
            profile.career_goal = career.title
            analysis = persist_analysis(profile, career, score_career(profile, career))
            db.session.commit()
            answer = answer_question(profile, "What are my skill gaps?")
            return jsonify(
                reply=answer["answer"],
                sources=answer["sources"],
                action={
                    "type": "navigate",
                    "path": "/skill-gap",
                    "label": "View your skill-gap analysis",
                },
                analysis_id=analysis.id,
            )

        if intent == "show_progress":
            answer = answer_question(
                profile, "How are my assessment scores and roadmap progress trending?"
            )
            return jsonify(
                reply=answer["answer"],
                sources=answer["sources"],
                action={
                    "type": "navigate",
                    "path": "/analytics",
                    "label": "View your progress",
                },
            )

        if intent == "open_assessments":
            path = (
                f"/assessments/{decision['skill_key']}/start"
                if decision["skill_key"] else "/assessments"
            )
            label = (
                f"Open {decision['skill_key'].replace('_', ' ')} assessment"
                if decision["skill_key"] else "Choose an assessment"
            )
            return jsonify(
                reply="Opening your assessment area. Baseline results can update readiness; practice tests stay separate.",
                sources=[],
                action={"type": "navigate", "path": path, "label": label},
            )

        if intent == "open_learning_path":
            if active_path is None:
                return jsonify(
                    reply="You don't have a saved learning path yet. Tell me what you want to learn or build, and I can create one.",
                    sources=[],
                    action={"type": "navigate", "path": "/", "label": "Create a learning path"},
                )
            return jsonify(
                reply="Opening your saved learning path.",
                sources=[],
                action={"type": "navigate", "path": "/path", "label": "Open your learning path"},
            )

        if intent == "learning_question":
            question = decision["question"].strip() or message
            answer = answer_question(profile, question)
            return jsonify(
                reply=answer["answer"], sources=answer["sources"], action=None
            )

        reply = decision["clarification"].strip()
        return jsonify(
            reply=reply or "Tell me your goal, the career you have in mind, or what you'd like help with.",
            sources=[],
            action=None,
        )
    except RoadmapError as error:
        db.session.rollback()
        return jsonify(error=str(error)), error.status
    except RagError as error:
        db.session.rollback()
        return jsonify(error=str(error)), 503
    except RagProviderError as error:
        db.session.rollback()
        return jsonify(error=str(error)), 503
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify(error="The learning copilot could not complete that action. Please try again."), 500
