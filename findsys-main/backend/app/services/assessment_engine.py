"""Transparent question selection, adaptive difficulty, and scoring rules."""

from datetime import datetime, timezone

from flask import current_app
from sqlalchemy import select

from ..assessments.question_bank import DIFFICULTIES, QUESTION_COUNT_PER_SKILL
from ..extensions import db
from ..models.assessment import (
    AssessmentAnswer, AssessmentAttempt, AssessmentQuestion, AssessmentResult,
    AssessmentTopicPerformance, SkillProficiencyHistory,
)


def utcnow():
    return datetime.now(timezone.utc)


def as_utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def classify_proficiency(accuracy: float) -> str:
    thresholds = current_app.config["ASSESSMENT_PROFICIENCY_THRESHOLDS"]
    if accuracy < thresholds["developing"]:
        return "beginner"
    if accuracy < thresholds["intermediate"]:
        return "developing"
    if accuracy < thresholds["advanced"]:
        return "intermediate"
    return "advanced"


def recompute_difficulty(attempt: AssessmentAttempt) -> str:
    level_index = 0
    correct_streak = 0
    incorrect_streak = 0
    for answer in sorted(attempt.answers, key=lambda row: row.served_order):
        if answer.selected_answer is None:
            continue
        if answer.selected_answer == answer.question.correct_answer:
            correct_streak += 1
            incorrect_streak = 0
            if correct_streak == 2 and level_index < len(DIFFICULTIES) - 1:
                level_index += 1
                correct_streak = 0
        else:
            incorrect_streak += 1
            correct_streak = 0
            if incorrect_streak == 2 and level_index > 0:
                level_index -= 1
                incorrect_streak = 0
    attempt.current_difficulty = DIFFICULTIES[level_index]
    return attempt.current_difficulty


def serve_next_question(attempt: AssessmentAttempt) -> AssessmentAnswer | None:
    if len(attempt.answers) >= attempt.target_question_count:
        return None
    used_ids = {answer.question_id for answer in attempt.answers}
    questions = list(db.session.scalars(
        select(AssessmentQuestion)
        .where(AssessmentQuestion.skill_key == attempt.skill_key)
        .order_by(AssessmentQuestion.id)
    ))
    remaining = [question for question in questions if question.id not in used_ids]
    if not remaining:
        return None

    levels = list(DIFFICULTIES)
    preferred = levels.index(attempt.current_difficulty)
    level_order = [preferred]
    for distance in range(1, len(levels)):
        if preferred + distance < len(levels):
            level_order.append(preferred + distance)
        if preferred - distance >= 0:
            level_order.append(preferred - distance)
    chosen = None
    for level_index in level_order:
        chosen = next((q for q in remaining if q.difficulty == levels[level_index]), None)
        if chosen:
            attempt.current_difficulty = chosen.difficulty
            break
    if not chosen:
        return None

    answer = AssessmentAnswer(
        attempt=attempt,
        question=chosen,
        served_order=len(attempt.answers) + 1,
    )
    db.session.add(answer)
    return answer


def safe_question(answer: AssessmentAnswer) -> dict:
    question = answer.question
    return {
        "question_id": question.id,
        "order": answer.served_order,
        "skill_key": question.skill_key,
        "skill_name": question.skill_name,
        "topic": question.topic,
        "difficulty": question.difficulty,
        "question_type": question.question_type,
        "prompt": question.prompt,
        "options": question.options,
        "marks": question.marks,
        "concept": question.concept,
        "source": question.source,
        "selected_answer": answer.selected_answer,
    }


def serialize_attempt(attempt: AssessmentAttempt) -> dict:
    remaining = max(0, int((as_utc(attempt.expires_at) - utcnow()).total_seconds()))
    return {
        "attempt_id": attempt.id,
        "skill_key": attempt.skill_key,
        "skill_name": attempt.skill_name,
        "category": attempt.category,
        "status": attempt.status,
        "is_practice": attempt.is_practice,
        "current_difficulty": attempt.current_difficulty,
        "target_question_count": attempt.target_question_count,
        "served_question_count": len(attempt.answers),
        "answered_count": sum(answer.selected_answer is not None for answer in attempt.answers),
        "duration_seconds": attempt.duration_seconds,
        "remaining_seconds": remaining,
        "started_at": attempt.started_at.isoformat() if attempt.started_at else None,
        "expires_at": attempt.expires_at.isoformat() if attempt.expires_at else None,
        "questions": [safe_question(answer) for answer in attempt.answers],
    }


def score_attempt(attempt: AssessmentAttempt, time_expired: bool) -> AssessmentResult:
    served = sorted(attempt.answers, key=lambda row: row.served_order)
    for answer in served:
        if answer.selected_answer is None:
            answer.is_correct = None
            answer.awarded_marks = 0
        else:
            answer.is_correct = answer.selected_answer == answer.question.correct_answer
            answer.awarded_marks = answer.question.marks if answer.is_correct else 0

    total_marks = sum(answer.question.marks for answer in served)
    awarded_marks = sum(answer.awarded_marks or 0 for answer in served)
    correct_count = sum(answer.is_correct is True for answer in served)
    incorrect_count = sum(answer.is_correct is False for answer in served)
    unanswered_count = sum(answer.selected_answer is None for answer in served)
    accuracy = (awarded_marks / total_marks * 100.0) if total_marks else 0.0
    thresholds = current_app.config["ASSESSMENT_PROFICIENCY_THRESHOLDS"]
    result = AssessmentResult(
        attempt=attempt,
        total_marks=total_marks,
        awarded_marks=awarded_marks,
        correct_count=correct_count,
        incorrect_count=incorrect_count,
        accuracy=round(accuracy, 2),
        proficiency=classify_proficiency(accuracy),
        thresholds=dict(thresholds),
        time_expired=time_expired,
    )
    db.session.add(result)

    by_topic: dict[str, list[AssessmentAnswer]] = {}
    for answer in served:
        by_topic.setdefault(answer.question.topic, []).append(answer)
    for topic, rows in by_topic.items():
        topic_total = sum(row.question.marks for row in rows)
        topic_awarded = sum(row.awarded_marks or 0 for row in rows)
        db.session.add(AssessmentTopicPerformance(
            result=result,
            topic=topic,
            question_count=len(rows),
            correct_count=sum(row.is_correct is True for row in rows),
            total_marks=topic_total,
            awarded_marks=topic_awarded,
            accuracy=round(topic_awarded / topic_total * 100.0, 2) if topic_total else 0.0,
        ))

    if not attempt.is_practice:
        db.session.add(SkillProficiencyHistory(
            student_id=attempt.student_id,
            result=result,
            skill_key=attempt.skill_key,
            proficiency=result.proficiency,
            accuracy=result.accuracy,
        ))
    attempt.status = "submitted"
    attempt.submitted_at = utcnow()
    return result


def serialize_result(result: AssessmentResult, include_review: bool = False) -> dict:
    attempt = result.attempt
    data = {
        "result_id": result.id,
        "attempt_id": attempt.id,
        "skill_key": attempt.skill_key,
        "skill_name": attempt.skill_name,
        "category": attempt.category,
        "status": attempt.status,
        "is_practice": attempt.is_practice,
        "total_marks": result.total_marks,
        "awarded_marks": result.awarded_marks,
        "correct_count": result.correct_count,
        "incorrect_count": result.incorrect_count,
        "unanswered_count": max(0, len(attempt.answers) - result.correct_count - result.incorrect_count),
        "question_count": len(attempt.answers),
        "accuracy": result.accuracy,
        "proficiency": result.proficiency,
        "thresholds": result.thresholds,
        "time_expired": result.time_expired,
        "started_at": attempt.started_at.isoformat() if attempt.started_at else None,
        "submitted_at": attempt.submitted_at.isoformat() if attempt.submitted_at else None,
        "topic_performance": [
            {"topic": topic.topic, "question_count": topic.question_count,
             "correct_count": topic.correct_count, "total_marks": topic.total_marks,
             "awarded_marks": topic.awarded_marks, "accuracy": topic.accuracy}
            for topic in result.topic_performance
        ],
    }
    if include_review:
        data["answers"] = [
            {
                **safe_question(answer),
                "correct_answer": answer.question.correct_answer,
                "explanation": answer.question.explanation,
                "is_correct": answer.is_correct,
                "awarded_marks": answer.awarded_marks,
            }
            for answer in sorted(attempt.answers, key=lambda row: row.served_order)
        ]
    return data
