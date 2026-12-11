"""Owner-scoped explainable skill-gap analysis endpoints."""

from flask import Blueprint, g, jsonify, request
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from ..extensions import db
from ..models.skill_gap import SkillGapAnalysis
from ..services.auth import csrf_required, login_required
from ..services.skill_gap_engine import get_career, persist_analysis, score_career, serialize_analysis

skill_gap_bp = Blueprint("skill_gap", __name__)


def _owned_analysis(analysis_id):
    return db.session.scalar(select(SkillGapAnalysis).where(
        SkillGapAnalysis.id == analysis_id,
        SkillGapAnalysis.student_id == g.current_user.profile.id,
    ))


@skill_gap_bp.post("/analyze")
@login_required
@csrf_required
def analyze():
    payload = request.get_json(silent=True)
    career_id = payload.get("career_id") if isinstance(payload, dict) else None
    if not isinstance(career_id, str) or not career_id.strip():
        return jsonify(error="Choose a career role to analyze.", field="career_id"), 400
    career = get_career(career_id.strip())
    if not career:
        return jsonify(error="Choose one of the available career roles.", field="career_id"), 400

    try:
        scored = score_career(g.current_user.profile, career)
        analysis = persist_analysis(g.current_user.profile, career, scored)
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify(error="The skill-gap analysis could not be saved. Please try again."), 500
    return jsonify(analysis=serialize_analysis(analysis)), 201


@skill_gap_bp.get("/latest")
@login_required
def latest():
    profile = g.current_user.profile
    analysis = db.session.scalar(select(SkillGapAnalysis).where(
        SkillGapAnalysis.student_id == profile.id,
    ).order_by(SkillGapAnalysis.created_at.desc(), SkillGapAnalysis.id.desc()).limit(1))
    return jsonify(
        selected_career_id=profile.target_career_id,
        selected_career_title=profile.target_career.title if profile.target_career else None,
        analysis=serialize_analysis(analysis) if analysis else None,
    )


@skill_gap_bp.get("/analysis/<int:analysis_id>")
@login_required
def analysis_detail(analysis_id):
    analysis = _owned_analysis(analysis_id)
    if not analysis:
        return jsonify(error="Skill-gap analysis not found."), 404
    return jsonify(analysis=serialize_analysis(analysis))


@skill_gap_bp.get("/history")
@login_required
def history():
    analyses = db.session.scalars(select(SkillGapAnalysis).where(
        SkillGapAnalysis.student_id == g.current_user.profile.id,
    ).order_by(SkillGapAnalysis.created_at.desc(), SkillGapAnalysis.id.desc()).limit(100))
    return jsonify(history=[
        {
            "analysis_id": row.id,
            "career_id": row.career_id,
            "career_title": row.career_title_snapshot,
            "coverage_score": row.coverage_score,
            "assessment_coverage": row.assessment_coverage,
            "assessed_requirement_count": row.assessed_requirement_count,
            "total_requirement_count": row.total_requirement_count,
            "created_at": row.created_at.isoformat(),
        }
        for row in analyses
    ])


@skill_gap_bp.get("/career-comparison")
@login_required
def career_comparison():
    raw_ids = request.args.get("career_ids", "")
    career_ids = list(dict.fromkeys(value.strip() for value in raw_ids.split(",") if value.strip()))
    if len(career_ids) < 2 or len(career_ids) > 4:
        return jsonify(error="Compare between two and four different career roles.", field="career_ids"), 400
    careers = [get_career(career_id) for career_id in career_ids]
    if any(career is None for career in careers):
        return jsonify(error="One or more career roles are not available.", field="career_ids"), 400
    profile = g.current_user.profile
    comparisons = [score_career(profile, career) for career in careers]
    return jsonify(
        comparisons=comparisons,
        methodology="Every role uses the same current student profile and latest eligible assessment evidence. Coverage is measured only over assessed requirements; assessment coverage reports the weighted portion with eligible evidence.",
    )
