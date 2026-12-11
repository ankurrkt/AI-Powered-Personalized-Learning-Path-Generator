"""Read-only, administrator-scoped learner and platform reporting."""

from flask import Blueprint, jsonify, request
from sqlalchemy import and_, case, func, select

from ..extensions import db
from ..models.assessment import AssessmentAttempt, AssessmentResult
from ..models.auth import User
from ..models.learning_path import LearningPath
from ..models.rag import RagChunk, RagSource
from ..models.skill_gap import SkillGapAnalysis
from ..models.student_profile import StudentProfile
from ..services.auth import admin_required
from ..services.roadmap_engine import progress_summary

admin_bp = Blueprint("admin", __name__)


def _account_counts():
    return {
        "accounts": db.session.scalar(select(func.count(User.id))) or 0,
        "admin_accounts": db.session.scalar(
            select(func.count(User.id)).where(User.is_admin.is_(True))
        ) or 0,
        "assessment_attempts": db.session.scalar(
            select(func.count(AssessmentAttempt.id))
        ) or 0,
        "submitted_baseline_assessments": db.session.scalar(
            select(func.count(AssessmentAttempt.id)).where(
                AssessmentAttempt.status == "submitted",
                AssessmentAttempt.is_practice.is_(False),
            )
        ) or 0,
        "submitted_practice_assessments": db.session.scalar(
            select(func.count(AssessmentAttempt.id)).where(
                AssessmentAttempt.status == "submitted",
                AssessmentAttempt.is_practice.is_(True),
            )
        ) or 0,
        "roadmaps": db.session.scalar(select(func.count(LearningPath.id))) or 0,
        "rag_sources": db.session.scalar(select(func.count(RagSource.id))) or 0,
        "rag_chunks": db.session.scalar(select(func.count(RagChunk.id))) or 0,
    }


@admin_bp.get("/overview")
@admin_required
def get_overview():
    return jsonify(counts=_account_counts())


@admin_bp.get("/learners")
@admin_required
def get_learners():
    try:
        limit = int(request.args.get("limit", "50"))
        offset = int(request.args.get("offset", "0"))
    except ValueError:
        return jsonify(error="Limit and offset must be whole numbers."), 400
    if limit < 1 or limit > 100 or offset < 0:
        return jsonify(error="Limit must be 1–100 and offset cannot be negative."), 400

    total = db.session.scalar(select(func.count(User.id))) or 0
    rows = db.session.execute(
        select(User, StudentProfile)
        .outerjoin(StudentProfile, StudentProfile.user_id == User.id)
        .order_by(User.created_at.desc(), User.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    profile_ids = [profile.id for _, profile in rows if profile is not None]

    assessment_stats = {}
    roadmap_stats = {}
    if profile_ids:
        assessment_rows = db.session.execute(
            select(
                AssessmentAttempt.student_id,
                func.count(AssessmentAttempt.id).label("attempt_count"),
                func.sum(case(
                    (and_(
                        AssessmentAttempt.status == "submitted",
                        AssessmentAttempt.is_practice.is_(False),
                    ), 1),
                    else_=0,
                )).label("baseline_count"),
                func.sum(case(
                    (and_(
                        AssessmentAttempt.status == "submitted",
                        AssessmentAttempt.is_practice.is_(True),
                    ), 1),
                    else_=0,
                )).label("practice_count"),
                func.avg(case(
                    (and_(
                        AssessmentAttempt.status == "submitted",
                        AssessmentAttempt.is_practice.is_(False),
                    ), AssessmentResult.accuracy),
                    else_=None,
                )).label("baseline_mean_accuracy"),
            )
            .outerjoin(AssessmentResult, AssessmentResult.attempt_id == AssessmentAttempt.id)
            .where(AssessmentAttempt.student_id.in_(profile_ids))
            .group_by(AssessmentAttempt.student_id)
        ).all()
        assessment_stats = {
            student_id: {
                "assessment_attempts": int(attempt_count or 0),
                "submitted_baseline_assessments": int(baseline_count or 0),
                "submitted_practice_assessments": int(practice_count or 0),
                "mean_baseline_accuracy": (
                    round(float(mean_accuracy), 2) if mean_accuracy is not None else None
                ),
            }
            for student_id, attempt_count, baseline_count, practice_count, mean_accuracy in assessment_rows
        }
        roadmap_stats = dict(db.session.execute(
            select(LearningPath.student_id, func.count(LearningPath.id))
            .where(LearningPath.student_id.in_(profile_ids))
            .group_by(LearningPath.student_id)
        ).all())

    learners = []
    for user, profile in rows:
        stats = assessment_stats.get(profile.id, {}) if profile is not None else {}
        learners.append({
            "id": user.id,
            "email": user.email,
            "full_name": profile.display_name if profile else "",
            "is_admin": user.is_admin,
            "created_at": user.created_at.isoformat(),
            "career_goal": profile.career_goal if profile else None,
            "target_career": (
                profile.target_career.title
                if profile is not None and profile.target_career is not None
                else None
            ),
            "assessment_attempts": stats.get("assessment_attempts", 0),
            "submitted_baseline_assessments": stats.get("submitted_baseline_assessments", 0),
            "submitted_practice_assessments": stats.get("submitted_practice_assessments", 0),
            "mean_baseline_accuracy": stats.get("mean_baseline_accuracy"),
            "roadmaps": roadmap_stats.get(profile.id, 0) if profile is not None else 0,
        })
    return jsonify(learners=learners, total=total, limit=limit, offset=offset)


@admin_bp.get("/learners/<int:user_id>")
@admin_required
def get_learner(user_id: int):
    user = db.session.get(User, user_id)
    if user is None:
        return jsonify(error="Learner account not found."), 404

    profile = user.profile
    if profile is None:
        return jsonify(
            learner={
                "id": user.id,
                "email": user.email,
                "full_name": "",
                "is_admin": user.is_admin,
                "created_at": user.created_at.isoformat(),
                "career_goal": None,
                "target_career": None,
                "skills": [],
                "assessments": [],
                "roadmaps": [],
                "skill_gap_history": [],
            }
        )

    attempts = db.session.scalars(
        select(AssessmentAttempt)
        .where(AssessmentAttempt.student_id == profile.id)
        .order_by(AssessmentAttempt.started_at.desc(), AssessmentAttempt.id.desc())
        .limit(100)
    ).all()
    roadmaps = db.session.scalars(
        select(LearningPath)
        .where(LearningPath.student_id == profile.id)
        .order_by(LearningPath.created_at.desc(), LearningPath.id.desc())
        .limit(50)
    ).all()
    analyses = db.session.scalars(
        select(SkillGapAnalysis)
        .where(SkillGapAnalysis.student_id == profile.id)
        .order_by(SkillGapAnalysis.created_at.desc(), SkillGapAnalysis.id.desc())
        .limit(50)
    ).all()

    assessment_data = []
    for attempt in attempts:
        result = attempt.result
        assessment_data.append({
            "attempt_id": attempt.id,
            "skill_key": attempt.skill_key,
            "skill_name": attempt.skill_name,
            "status": attempt.status,
            "is_practice": attempt.is_practice,
            "started_at": attempt.started_at.isoformat(),
            "submitted_at": attempt.submitted_at.isoformat() if attempt.submitted_at else None,
            "accuracy": result.accuracy if result else None,
            "proficiency": result.proficiency if result else None,
            "correct_count": result.correct_count if result else None,
            "question_count": len(attempt.answers) if result else None,
            "topics": [
                {
                    "topic": topic.topic,
                    "accuracy": topic.accuracy,
                    "question_count": topic.question_count,
                }
                for topic in result.topic_performance
            ] if result else [],
        })

    roadmap_data = []
    for path in roadmaps:
        roadmap_data.append({
            "id": path.id,
            "title": path.title,
            "career_goal": path.career_goal,
            "status": path.status,
            "created_at": path.created_at.isoformat(),
            "progress": progress_summary(path),
        })

    return jsonify(learner={
        "id": user.id,
        "email": user.email,
        "full_name": profile.display_name,
        "is_admin": user.is_admin,
        "created_at": user.created_at.isoformat(),
        "career_goal": profile.career_goal,
        "target_career": profile.target_career.title if profile.target_career else None,
        "skills": [
            {"name": skill.name, "category": skill.category, "proficiency": skill.proficiency}
            for skill in profile.skills
        ],
        "assessments": assessment_data,
        "roadmaps": roadmap_data,
        "skill_gap_history": [
            {
                "analysis_id": analysis.id,
                "career_title": analysis.career_title_snapshot,
                "coverage_score": analysis.coverage_score,
                "assessment_coverage": analysis.assessment_coverage,
                "assessed_requirement_count": analysis.assessed_requirement_count,
                "total_requirement_count": analysis.total_requirement_count,
                "created_at": analysis.created_at.isoformat(),
            }
            for analysis in analyses
        ],
    })
