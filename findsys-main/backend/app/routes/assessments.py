"""Authenticated assessment catalog, attempts, scoring, and analytics API."""

from datetime import timedelta

from flask import Blueprint, current_app, g, jsonify, request
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from ..assessments.question_bank import DIFFICULTIES, QUESTION_COUNT_PER_SKILL, SKILLS
from ..extensions import db
from ..models.assessment import (
    AssessmentAnswer, AssessmentAttempt, AssessmentQuestion, AssessmentResult,
)
from ..services.assessment_engine import (
    as_utc, classify_proficiency, recompute_difficulty, safe_question,
    score_attempt, serialize_attempt, serialize_result, serve_next_question, utcnow,
)
from ..services.auth import csrf_required, login_required
from ..services.skill_gap_engine import get_career, persist_analysis, score_career, serialize_analysis

assessments_bp = Blueprint("assessments", __name__)


def owned_attempt(attempt_id: int):
    return db.session.scalar(select(AssessmentAttempt).where(
        AssessmentAttempt.id == attempt_id,
        AssessmentAttempt.student_id == g.current_user.profile.id,
    ))


def _skill_summary(result: AssessmentResult):
    return {
        "attempt_id": result.attempt_id,
        "skill_key": result.attempt.skill_key,
        "skill_name": result.attempt.skill_name,
        "category": result.attempt.category,
        "accuracy": result.accuracy,
        "proficiency": result.proficiency,
        "assessed_at": result.created_at.isoformat(),
    }


def _student_results(limit=100, include_practice=False):
    query = select(AssessmentResult)
    if not include_practice:
        query = query.where(AssessmentAttempt.is_practice.is_(False))
    return list(db.session.scalars(
        query
        .join(AssessmentAttempt, AssessmentAttempt.id == AssessmentResult.attempt_id)
        .where(AssessmentAttempt.student_id == g.current_user.profile.id)
        .order_by(AssessmentResult.created_at.desc(), AssessmentResult.id.desc())
        .limit(limit)
    ))


@assessments_bp.get("/skills")
@login_required
def get_skills():
    results = _student_results()
    latest_by_skill = {}
    for result in results:
        latest_by_skill.setdefault(result.attempt.skill_key, result)
    catalog = []
    for key, skill in SKILLS.items():
        counts = db.session.execute(
            select(AssessmentQuestion.difficulty, func.count(AssessmentQuestion.id))
            .where(AssessmentQuestion.skill_key == key)
            .group_by(AssessmentQuestion.difficulty)
        ).all()
        latest = latest_by_skill.get(key)
        catalog.append({
            "skill_key": key,
            **skill,
            "question_count": sum(int(count) for _, count in counts),
            "difficulty_counts": {level: next((int(count) for found, count in counts if found == level), 0) for level in DIFFICULTIES},
            "last_accuracy": latest.accuracy if latest else None,
            "last_proficiency": latest.proficiency if latest else None,
            "assessed_at": latest.created_at.isoformat() if latest else None,
        })
    return jsonify(skills=catalog, question_source="curated", question_count_per_skill=QUESTION_COUNT_PER_SKILL)


@assessments_bp.get("/questions")
@login_required
def get_attempt_questions():
    raw_attempt_id = request.args.get("attempt_id", "")
    if not raw_attempt_id.isdigit():
        return jsonify(error="Provide a valid attempt_id."), 400
    attempt = owned_attempt(int(raw_attempt_id))
    if not attempt:
        return jsonify(error="Assessment attempt not found."), 404
    if attempt.status != "in_progress":
        return jsonify(error="This attempt has already been submitted."), 409
    return jsonify(attempt=serialize_attempt(attempt))


@assessments_bp.post("/start")
@login_required
@csrf_required
def start_assessment():
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return jsonify(error="Send the assessment skill and mode as a JSON object."), 400
    skill_key = payload.get("skill_key")
    if not isinstance(skill_key, str) or skill_key not in SKILLS:
        return jsonify(error="Choose a supported assessment skill.", field="skill_key"), 400
    mode = payload.get("mode", "baseline")
    if not isinstance(mode, str) or mode not in {"baseline", "practice"}:
        return jsonify(error="Choose baseline or practice mode.", field="mode"), 400
    is_practice = mode == "practice"

    try:
        duration_minutes = payload.get("duration_minutes", current_app.config["DEFAULT_ASSESSMENT_DURATION_MINUTES"])
        if isinstance(duration_minutes, bool) or not isinstance(duration_minutes, int) or not 5 <= duration_minutes <= 60:
            raise ValueError
    except (TypeError, ValueError):
        return jsonify(error="Assessment duration must be a whole number from 5 to 60 minutes.", field="duration_minutes"), 400

    now = utcnow()
    active = db.session.scalar(select(AssessmentAttempt).where(
        AssessmentAttempt.student_id == g.current_user.profile.id,
        AssessmentAttempt.skill_key == skill_key,
        AssessmentAttempt.is_practice.is_(is_practice),
        AssessmentAttempt.status == "in_progress",
    ).order_by(AssessmentAttempt.started_at.desc()))
    if active:
        if as_utc(active.expires_at) <= now:
            score_attempt(active, time_expired=True)
            db.session.commit()
        else:
            return jsonify(attempt=serialize_attempt(active), resumed=True), 200

    skill = SKILLS[skill_key]
    attempt = AssessmentAttempt(
        student_id=g.current_user.profile.id,
        skill_key=skill_key,
        skill_name=skill["name"],
        category=skill["category"],
        status="in_progress",
        is_practice=is_practice,
        current_difficulty="beginner",
        target_question_count=QUESTION_COUNT_PER_SKILL,
        duration_seconds=duration_minutes * 60,
        started_at=now,
        expires_at=now + timedelta(minutes=duration_minutes),
    )
    db.session.add(attempt)
    db.session.flush()
    first = serve_next_question(attempt)
    if first is None:
        db.session.rollback()
        return jsonify(error="No curated questions are available for this skill."), 503
    db.session.commit()
    return jsonify(attempt=serialize_attempt(attempt), resumed=False), 201


@assessments_bp.post("/answer")
@login_required
@csrf_required
def save_answer():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="Send attempt_id, question_id, and answer as JSON."), 400
    attempt_id, question_id, selected = payload.get("attempt_id"), payload.get("question_id"), payload.get("answer")
    if not isinstance(attempt_id, int) or isinstance(attempt_id, bool) or not isinstance(question_id, str) or not isinstance(selected, str):
        return jsonify(error="Attempt, question, and answer are required."), 400
    attempt = owned_attempt(attempt_id)
    if not attempt:
        return jsonify(error="Assessment attempt not found."), 404
    if attempt.status != "in_progress":
        return jsonify(error="This assessment has already been submitted."), 409
    if as_utc(attempt.expires_at) <= utcnow():
        return jsonify(error="Time is up. Submit this attempt to see your results.", time_expired=True), 409

    answer = next((row for row in attempt.answers if row.question_id == question_id), None)
    if not answer:
        return jsonify(error="That question was not served in this attempt."), 400
    option_keys = {chr(65 + index) for index in range(len(answer.question.options))}
    if selected not in option_keys:
        return jsonify(error="Choose one of the available answer options."), 400

    answer.selected_answer = selected
    answer.is_correct = selected == answer.question.correct_answer
    answer.awarded_marks = answer.question.marks if answer.is_correct else 0
    answer.answered_at = utcnow()
    recompute_difficulty(attempt)

    unanswered = [row for row in attempt.answers if row.selected_answer is None]
    if not unanswered and len(attempt.answers) < attempt.target_question_count:
        serve_next_question(attempt)

    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify(error="Your answer could not be saved. Please retry."), 500
    return jsonify(attempt=serialize_attempt(attempt))


@assessments_bp.post("/submit")
@login_required
@csrf_required
def submit_assessment():
    payload = request.get_json(silent=True)
    attempt_id = payload.get("attempt_id") if isinstance(payload, dict) else None
    if not isinstance(attempt_id, int) or isinstance(attempt_id, bool):
        return jsonify(error="Provide a valid attempt_id."), 400
    attempt = owned_attempt(attempt_id)
    if not attempt:
        return jsonify(error="Assessment attempt not found."), 404
    if attempt.result:
        return jsonify(result=serialize_result(attempt.result, include_review=True), already_submitted=True), 200

    time_expired = as_utc(attempt.expires_at) <= utcnow()
    result = score_attempt(attempt, time_expired=time_expired)
    analysis = None
    profile = g.current_user.profile
    if not attempt.is_practice and profile.target_career_id:
        career = get_career(profile.target_career_id)
        if career is None:
            db.session.rollback()
            return jsonify(error="Your selected career is no longer available. Choose a supported career and retry."), 409
        analysis = persist_analysis(profile, career, score_career(profile, career))
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify(error="The assessment result could not be saved. Please try again."), 500
    return jsonify(
        result=serialize_result(result, include_review=True),
        analysis=serialize_analysis(analysis) if analysis else None,
    ), 200


@assessments_bp.get("/results")
@login_required
def get_results():
    raw_limit = request.args.get("limit", "50")
    try:
        limit = max(1, min(100, int(raw_limit)))
    except ValueError:
        limit = 50
    return jsonify(results=[serialize_result(result) for result in _student_results(limit, include_practice=True)])


@assessments_bp.get("/results/<int:attempt_id>")
@login_required
def get_result(attempt_id):
    attempt = owned_attempt(attempt_id)
    if not attempt or not attempt.result:
        return jsonify(error="Assessment result not found."), 404
    return jsonify(result=serialize_result(attempt.result, include_review=True))


@assessments_bp.get("/history")
@login_required
def get_history():
    attempts = db.session.scalars(
        select(AssessmentAttempt)
        .where(AssessmentAttempt.student_id == g.current_user.profile.id)
        .order_by(AssessmentAttempt.started_at.desc())
        .limit(100)
    )
    history = []
    for attempt in attempts:
        history.append({
            "attempt_id": attempt.id,
            "skill_key": attempt.skill_key,
            "skill_name": attempt.skill_name,
            "category": attempt.category,
            "status": attempt.status,
            "is_practice": attempt.is_practice,
            "started_at": attempt.started_at.isoformat(),
            "submitted_at": attempt.submitted_at.isoformat() if attempt.submitted_at else None,
            "accuracy": attempt.result.accuracy if attempt.result else None,
            "proficiency": attempt.result.proficiency if attempt.result else None,
            "question_count": len(attempt.answers),
            "correct_count": attempt.result.correct_count if attempt.result else None,
            "topic_performance": [
                {"topic": topic.topic, "question_count": topic.question_count,
                 "accuracy": topic.accuracy}
                for topic in attempt.result.topic_performance
            ] if attempt.result else [],
        })
    return jsonify(history=history)


@assessments_bp.get("/skill-analysis")
@login_required
def get_skill_analysis():
    results = _student_results(limit=1000)
    latest_by_skill = {}
    for result in results:
        latest_by_skill.setdefault(result.attempt.skill_key, result)
    assessed = [_skill_summary(result) for result in latest_by_skill.values()]
    assessed.sort(key=lambda row: (-row["accuracy"], row["skill_name"].casefold()))
    unassessed = [
        {"skill_key": key, **skill}
        for key, skill in SKILLS.items()
        if key not in latest_by_skill
    ]
    overall = round(sum(row["accuracy"] for row in assessed) / len(assessed), 2) if assessed else None
    recent = [_skill_summary(result) for result in results[:5]]
    return jsonify(
        skills_assessed_count=len(assessed),
        total_skills=len(SKILLS),
        overall_accuracy=overall,
        overall_proficiency=classify_proficiency(overall) if overall is not None else None,
        strongest_skills=[row for row in assessed if row["accuracy"] >= 70][:3],
        weakest_skills=list(reversed(assessed[-3:])) if assessed else [],
        skills_not_assessed=unassessed,
        recent_assessments=recent,
        assessed_skills=assessed,
    )
