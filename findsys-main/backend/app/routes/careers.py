"""Authenticated career requirement catalog API."""

from flask import Blueprint, jsonify

from ..extensions import db
from ..models.career import CareerRole
from ..services.auth import login_required
from ..skill_gap.career_catalog import ASSESSMENT_SKILL_NAMES
from ..services.skill_gap_engine import get_career

careers_bp = Blueprint("careers", __name__)


def serialize_career(career: CareerRole, include_requirements=True):
    result = {
        "career_id": career.id,
        "title": career.title,
        "description": career.description,
        "requirement_count": len(career.requirements),
    }
    if include_requirements:
        result["requirements"] = [
            {
                "skill_key": requirement.skill_key,
                "skill_name": requirement.skill_name,
                "category": requirement.category,
                "target_score": requirement.target_score,
                "target_proficiency": _proficiency_label(requirement.target_score),
                "importance_weight": requirement.importance_weight,
                "recommended_priority": requirement.recommended_priority,
                "dependencies": requirement.dependencies or [],
                "rationale": requirement.rationale,
                "assessment_available": requirement.skill_key in ASSESSMENT_SKILL_NAMES,
            }
            for requirement in career.requirements
        ]
    return result


def _proficiency_label(score: float) -> str:
    if score >= 85:
        return "Advanced"
    if score >= 70:
        return "Intermediate"
    return "Developing"


@careers_bp.get("")
@login_required
def list_careers():
    careers = db.session.query(CareerRole).filter_by(is_active=True).order_by(CareerRole.title).all()
    return jsonify(careers=[serialize_career(career, include_requirements=False) for career in careers])


@careers_bp.get("/<string:career_id>")
@login_required
def career_detail(career_id):
    career = get_career(career_id)
    if not career:
        return jsonify(error="Career role not found."), 404
    return jsonify(career=serialize_career(career))
