"""Student-owned staged courses, source links, and deterministic stage exams."""

from datetime import datetime, timezone
from io import BytesIO

from flask import Blueprint, g, jsonify, request, send_file
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from ..extensions import db
from ..models.course import CourseEnrollment, CourseStageAttempt
from ..rag.provider import RagProviderError
from ..rag.service import RagError, answer_course_result
from ..services.auth import csrf_required, login_required
from ..services.course_planner import (
    build_stage_syllabus_pdf, get_or_create_course_plan,
    grade_stage_coding_answer, has_current_course_assessments,
)

courses_bp = Blueprint("courses", __name__)


def _safe_questions(stage):
    return [
        {
            "index": index,
            "topic": question["topic"],
            "difficulty": question["difficulty"],
            "prompt": question["prompt"],
            "options": question["options"],
        }
        for index, question in enumerate(stage["questions"])
    ]


def _serialize_attempt(attempt, stage):
    response = {
        "attempt_id": attempt.id,
        "stage_index": attempt.stage_index,
        "stage_title": stage["title"],
        "pass_percent": stage["pass_percent"],
        "status": attempt.status,
        "syllabus_url": (
            f"/api/courses/enrollments/{attempt.enrollment_id}/stages/"
            f"{attempt.stage_index}/syllabus.pdf"
        ),
        "questions": _safe_questions(stage),
        "coding_question": stage["coding_question"],
    }
    if attempt.status == "submitted":
        result = dict(attempt.review or {})
        result.setdefault("total_marks", result.get("total_questions", 0))
        result.setdefault("awarded_marks", result.get("correct_count", 0))
        if "coding_review" not in result:
            result["coding_review"] = {
                "topic": stage["coding_question"]["topic"],
                "language": stage["coding_question"]["language"],
                "answer": "",
                "score": None,
                "max_score": 0,
                "feedback": "This saved result predates the coding question.",
                "strengths": [],
                "improvements": [],
            }
        response["result"] = result
    return response


def _serialize_enrollment(enrollment):
    plan = enrollment.course_plan
    latest_attempts = {}
    for attempt in enrollment.attempts:
        latest_attempts[attempt.stage_index] = attempt
    stages = []
    for index, stage in enumerate(plan.stages):
        latest = latest_attempts.get(index)
        if enrollment.status == "completed" or index < enrollment.current_stage:
            status = "completed"
        elif index == enrollment.current_stage and enrollment.status == "active":
            status = "available"
        else:
            status = "locked"
        stages.append({
            key: value
            for key, value in stage.items()
            if key not in {"questions", "coding_question", "search_query"}
        } | {
            "status": status,
            "exam_question_count": len(stage["questions"]),
            "coding_question_count": 1,
            "syllabus_url": (
                f"/api/courses/enrollments/{enrollment.id}/stages/{index}/syllabus.pdf"
            ),
            "latest_score": latest.score_percent if latest else None,
            "latest_passed": latest.passed if latest else None,
            "attempt_id": latest.id if latest and latest.status == "in_progress" else None,
        })
    return {
        "enrollment_id": enrollment.id,
        "status": enrollment.status,
        "current_stage": enrollment.current_stage,
        "goal": enrollment.goal,
        "created_at": enrollment.created_at.isoformat(),
        "course": {
            "title": plan.title,
            "summary": plan.summary,
            "destination": plan.destination,
            "stages": stages,
            "youtube_available": plan.youtube_available,
            "resource_warnings": plan.resource_warnings or [],
            "ranking_note": (
                "Videos are ranked by YouTube search relevance and title/topic match; "
                "view count is a popularity signal, not a guarantee of teaching quality."
            ),
            "syllabus_url": f"/api/courses/enrollments/{enrollment.id}/syllabus.pdf",
        },
    }


def _owned_enrollment(enrollment_id):
    return db.session.scalar(
        select(CourseEnrollment).where(
            CourseEnrollment.id == enrollment_id,
            CourseEnrollment.student_id == g.current_user.profile.id,
        )
    )


def _owned_attempt(attempt_id):
    return db.session.scalar(
        select(CourseStageAttempt)
        .join(CourseEnrollment)
        .where(
            CourseStageAttempt.id == attempt_id,
            CourseEnrollment.student_id == g.current_user.profile.id,
        )
    )


def _refresh_enrollment_curriculum(enrollment):
    if has_current_course_assessments(enrollment.course_plan.stages):
        return None
    try:
        course_plan, _, _ = get_or_create_course_plan(enrollment.goal)
        if course_plan.id == enrollment.course_plan_id:
            return None
        enrollment.course_plan = course_plan
        enrollment.updated_at = datetime.now(timezone.utc)
        for attempt in enrollment.attempts:
            if attempt.status == "in_progress":
                attempt.status = "superseded"
        db.session.commit()
        return None
    except RagError as error:
        db.session.rollback()
        return str(error), 503
    except RagProviderError as error:
        db.session.rollback()
        return str(error), 503
    except SQLAlchemyError:
        db.session.rollback()
        return "The updated learning course could not be saved. Please try again.", 500


@courses_bp.post("/generate")
@login_required
@csrf_required
def generate():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="Send a learning goal as a JSON object."), 400
    goal = payload.get("goal")
    if not isinstance(goal, str) or not goal.strip():
        return jsonify(error="Describe what you want to learn."), 400
    goal = goal.strip()
    if len(goal) > 1200:
        return jsonify(error="Keep your learning goal under 1200 characters."), 422

    try:
        course_plan, _, cache_hit = get_or_create_course_plan(goal)
        profile_id = g.current_user.profile.id
        existing = db.session.scalar(
            select(CourseEnrollment)
            .where(
                CourseEnrollment.student_id == profile_id,
                CourseEnrollment.course_plan_id == course_plan.id,
                CourseEnrollment.status == "active",
            )
            .order_by(CourseEnrollment.updated_at.desc())
            .limit(1)
        )
        if existing:
            existing.goal = goal
            existing.updated_at = datetime.now(timezone.utc)
            db.session.commit()
            return jsonify(
                enrollment=_serialize_enrollment(existing),
                cache_hit=cache_hit,
                already_enrolled=True,
            )
        active_enrollments = db.session.scalars(
            select(CourseEnrollment).where(
                CourseEnrollment.student_id == profile_id,
                CourseEnrollment.status == "active",
            )
        ).all()
        for active in active_enrollments:
            active.status = "paused"
        enrollment = CourseEnrollment(
            student_id=profile_id,
            course_plan=course_plan,
            goal=goal,
            status="active",
            current_stage=0,
        )
        db.session.add(enrollment)
        db.session.commit()
        return jsonify(
            enrollment=_serialize_enrollment(enrollment),
            cache_hit=cache_hit,
            already_enrolled=False,
        ), 201
    except RagError as error:
        db.session.rollback()
        return jsonify(error=str(error)), 503
    except RagProviderError as error:
        db.session.rollback()
        return jsonify(error=str(error)), 503
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify(error="Your learning course could not be saved. Please try again."), 500


@courses_bp.get("/current")
@login_required
def current():
    enrollment = db.session.scalar(
        select(CourseEnrollment)
        .where(CourseEnrollment.student_id == g.current_user.profile.id)
        .order_by(CourseEnrollment.updated_at.desc(), CourseEnrollment.id.desc())
        .limit(1)
    )
    if enrollment:
        refresh_error = _refresh_enrollment_curriculum(enrollment)
        if refresh_error:
            return jsonify(error=refresh_error[0]), refresh_error[1]
    return jsonify(
        enrollment=_serialize_enrollment(enrollment) if enrollment else None
    )


@courses_bp.get("/enrollments/<int:enrollment_id>")
@login_required
def enrollment_detail(enrollment_id):
    enrollment = _owned_enrollment(enrollment_id)
    if not enrollment:
        return jsonify(error="Learning course not found."), 404
    refresh_error = _refresh_enrollment_curriculum(enrollment)
    if refresh_error:
        return jsonify(error=refresh_error[0]), refresh_error[1]
    return jsonify(enrollment=_serialize_enrollment(enrollment))


@courses_bp.get("/enrollments/<int:enrollment_id>/syllabus.pdf")
@login_required
def syllabus_pdf(enrollment_id):
    enrollment = _owned_enrollment(enrollment_id)
    if not enrollment:
        return jsonify(error="Learning course not found."), 404
    pdf = enrollment.course_plan.syllabus_pdf
    if not pdf:
        return jsonify(error="The syllabus PDF is not available for this course."), 404
    return send_file(
        BytesIO(pdf),
        mimetype="application/pdf",
        as_attachment=True,
        download_name="learning-syllabus.pdf",
    )


@courses_bp.get("/enrollments/<int:enrollment_id>/stages/<int:stage_index>/syllabus.pdf")
@login_required
def stage_syllabus_pdf(enrollment_id, stage_index):
    enrollment = _owned_enrollment(enrollment_id)
    if not enrollment:
        return jsonify(error="Learning course not found."), 404
    refresh_error = _refresh_enrollment_curriculum(enrollment)
    if refresh_error:
        return jsonify(error=refresh_error[0]), refresh_error[1]
    if not 0 <= stage_index < len(enrollment.course_plan.stages):
        return jsonify(error="Learning stage not found."), 404
    plan = {
        "title": enrollment.course_plan.title,
        "summary": enrollment.course_plan.summary,
        "destination": enrollment.course_plan.destination,
        "resource_warnings": enrollment.course_plan.resource_warnings or [],
        "ranking_note": (
            "Videos are ranked by YouTube search relevance and title/topic match; "
            "view count is a popularity signal, not a guarantee of teaching quality."
        ),
    }
    stage = enrollment.course_plan.stages[stage_index]
    pdf = build_stage_syllabus_pdf(plan, stage)
    return send_file(
        BytesIO(pdf),
        mimetype="application/pdf",
        as_attachment=True,
        download_name=f"stage-{stage_index + 1}-syllabus.pdf",
    )


@courses_bp.post("/enrollments/<int:enrollment_id>/stages/<int:stage_index>/attempts")
@login_required
@csrf_required
def start_stage_attempt(enrollment_id, stage_index):
    enrollment = _owned_enrollment(enrollment_id)
    if not enrollment:
        return jsonify(error="Learning course not found."), 404
    refresh_error = _refresh_enrollment_curriculum(enrollment)
    if refresh_error:
        return jsonify(error=refresh_error[0]), refresh_error[1]
    if enrollment.status != "active" or stage_index != enrollment.current_stage:
        return jsonify(error="Complete the current stage exam before opening another stage."), 409
    if not 0 <= stage_index < len(enrollment.course_plan.stages):
        return jsonify(error="Learning stage not found."), 404
    active = db.session.scalar(
        select(CourseStageAttempt)
        .where(
            CourseStageAttempt.enrollment_id == enrollment.id,
            CourseStageAttempt.stage_index == stage_index,
            CourseStageAttempt.status == "in_progress",
        )
        .order_by(CourseStageAttempt.started_at.desc())
        .limit(1)
    )
    stage = enrollment.course_plan.stages[stage_index]
    if active:
        return jsonify(attempt=_serialize_attempt(active, stage), resumed=True)
    attempt = CourseStageAttempt(
        enrollment_id=enrollment.id,
        stage_index=stage_index,
        status="in_progress",
    )
    db.session.add(attempt)
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify(error="The stage assessment could not be started."), 500
    return jsonify(attempt=_serialize_attempt(attempt, stage), resumed=False), 201


@courses_bp.get("/attempts/<int:attempt_id>")
@login_required
def get_stage_attempt(attempt_id):
    attempt = _owned_attempt(attempt_id)
    if not attempt:
        return jsonify(error="Stage assessment not found."), 404
    refresh_error = _refresh_enrollment_curriculum(attempt.enrollment)
    if refresh_error:
        return jsonify(error=refresh_error[0]), refresh_error[1]
    if attempt.status == "superseded":
        return jsonify(error="This assessment was replaced by an updated stage exam. Start the exam again from your course map."), 409
    stage = attempt.enrollment.course_plan.stages[attempt.stage_index]
    return jsonify(attempt=_serialize_attempt(attempt, stage))


@courses_bp.post("/attempts/<int:attempt_id>/submit")
@login_required
@csrf_required
def submit_stage_attempt(attempt_id):
    attempt = _owned_attempt(attempt_id)
    if not attempt:
        return jsonify(error="Stage assessment not found."), 404
    refresh_error = _refresh_enrollment_curriculum(attempt.enrollment)
    if refresh_error:
        return jsonify(error=refresh_error[0]), refresh_error[1]
    if attempt.status == "superseded":
        return jsonify(error="This assessment was replaced by an updated stage exam. Start the exam again from your course map."), 409
    if attempt.status == "submitted":
        return jsonify(attempt=_serialize_attempt(
            attempt, attempt.enrollment.course_plan.stages[attempt.stage_index]
        )), 200
    if attempt.status != "in_progress":
        return jsonify(error="This stage assessment cannot be submitted."), 409
    payload = request.get_json(silent=True)
    answers = payload.get("answers") if isinstance(payload, dict) else None
    if not isinstance(answers, dict):
        return jsonify(error="Send your selected answers as a JSON object."), 400
    coding_answer = payload.get("coding_answer")
    if not isinstance(coding_answer, str) or not coding_answer.strip():
        return jsonify(error="Answer the stage coding question before submitting."), 400
    if len(coding_answer) > 12000:
        return jsonify(error="Keep the coding answer under 12000 characters."), 422

    enrollment = attempt.enrollment
    if (
        enrollment.status != "active"
        or attempt.stage_index != enrollment.current_stage
    ):
        return jsonify(error="This stage is no longer available for assessment."), 409
    stage = enrollment.course_plan.stages[attempt.stage_index]
    questions = stage["questions"]
    valid_indices = {str(index) for index in range(len(questions))}
    if any(key not in valid_indices for key in answers):
        return jsonify(error="The submission contains an unknown question."), 400

    review = []
    topics = {}
    correct_count = 0
    for index, question in enumerate(questions):
        selected = answers.get(str(index))
        if selected is not None and (
            not isinstance(selected, str)
            or selected not in {"A", "B", "C", "D"}
        ):
            return jsonify(error="Choose one of the available answer options."), 400
        correct_answer = question["correct_answer"]
        is_correct = selected == correct_answer if selected else None
        if is_correct:
            correct_count += 1
        topic = question["topic"]
        stats = topics.setdefault(topic, {"question_count": 0, "correct_count": 0})
        stats["question_count"] += 1
        stats["correct_count"] += int(bool(is_correct))
        review.append({
            "question_number": index + 1,
            "topic": topic,
            "difficulty": question["difficulty"],
            "prompt": question["prompt"],
            "options": question["options"],
            "selected_answer": selected,
            "correct_answer": correct_answer,
            "is_correct": is_correct,
            "explanation": question["explanation"],
        })

    try:
        coding_review = grade_stage_coding_answer(stage, coding_answer)
    except RagError as error:
        return jsonify(error=str(error)), 422
    except RagProviderError as error:
        return jsonify(error=str(error)), 503

    total = len(questions)
    total_marks = total + coding_review["max_score"]
    score_percent = round(
        (correct_count + coding_review["score"]) * 100 / total_marks, 2
    )
    pass_percent = float(stage["pass_percent"])
    passed = score_percent >= pass_percent
    topic_breakdown = [
        {
            "topic": topic,
            **values,
            "accuracy": round(values["correct_count"] * 100 / values["question_count"], 2),
        }
        for topic, values in sorted(
            topics.items(),
            key=lambda row: (
                row[1]["correct_count"] / row[1]["question_count"],
                row[0].casefold(),
            ),
        )
    ]
    result = {
        "score_percent": score_percent,
        "correct_count": correct_count,
        "incorrect_count": sum(row["is_correct"] is False for row in review),
        "unanswered_count": sum(row["is_correct"] is None for row in review),
        "total_questions": total,
        "total_marks": total_marks,
        "awarded_marks": correct_count + coding_review["score"],
        "passed": passed,
        "pass_percent": pass_percent,
        "topic_breakdown": topic_breakdown,
        "weak_topics": [
            row["topic"] for row in topic_breakdown
            if row["accuracy"] < pass_percent
        ],
        "review": review,
        "coding_review": {
            "topic": stage["coding_question"]["topic"],
            "language": stage["coding_question"]["language"],
            "answer": coding_answer.strip(),
            **coding_review,
        },
    }
    attempt.selected_answers = answers
    attempt.score_percent = score_percent
    attempt.passed = passed
    attempt.review = result
    attempt.status = "submitted"
    attempt.submitted_at = datetime.now(timezone.utc)
    if passed:
        enrollment.current_stage += 1
        if enrollment.current_stage >= len(enrollment.course_plan.stages):
            enrollment.status = "completed"
    enrollment.updated_at = datetime.now(timezone.utc)
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify(error="The stage result could not be saved. Please try again."), 500
    return jsonify(attempt=_serialize_attempt(attempt, stage))


@courses_bp.post("/attempts/<int:attempt_id>/coach")
@login_required
@csrf_required
def coach_on_stage_result(attempt_id):
    attempt = _owned_attempt(attempt_id)
    if not attempt:
        return jsonify(error="Stage assessment not found."), 404
    if attempt.status != "submitted":
        return jsonify(error="Submit the stage exam before asking for result feedback."), 409
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="Send a question as JSON."), 400
    question = payload.get("question")
    history = payload.get("history", [])
    if not isinstance(question, str) or not question.strip():
        return jsonify(error="Enter a question about your stage result."), 400
    if not isinstance(history, list) or len(history) > 12:
        return jsonify(error="Chat history must contain at most 12 messages."), 400
    try:
        result = answer_course_result(attempt, question, history)
    except RagError as error:
        return jsonify(error=str(error)), 422
    except RagProviderError as error:
        return jsonify(error=str(error)), 503
    return jsonify(**result)
