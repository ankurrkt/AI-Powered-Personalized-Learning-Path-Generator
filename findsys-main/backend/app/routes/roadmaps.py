"""Authenticated student-owned roadmap generation, history, and progress APIs."""

from datetime import datetime, timezone

from flask import Blueprint, g, jsonify, request
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from ..extensions import db
from ..models.learning_path import LearningPath, LearningPathCheckpoint, LearningPathProgress
from ..models.skill_gap import SkillGapAnalysis
from ..rag.provider import RagProviderError
from ..rag.service import RagError
from ..services.auth import csrf_required, login_required
from ..services.learning_journey import (
    AmbiguousCareerGoal, UnsupportedCareerGoal, create_learning_journey,
)
from ..services.skill_gap_engine import serialize_analysis
from ..services.roadmap_engine import (RoadmapError, create_roadmap, normalize_settings,
    progress_summary, serialize_roadmap, valid_assessment_after)

roadmaps_bp = Blueprint("roadmaps", __name__)

def _owned_path(path_id):
    return db.session.scalar(select(LearningPath).where(
        LearningPath.id == path_id, LearningPath.student_id == g.current_user.profile.id))


def _latest_analysis(profile, career_id=None):
    query = select(SkillGapAnalysis).where(SkillGapAnalysis.student_id == profile.id)
    if career_id:
        query = query.where(SkillGapAnalysis.career_id == career_id)
    return db.session.scalar(query.order_by(SkillGapAnalysis.created_at.desc(), SkillGapAnalysis.id.desc()).limit(1))


def _engine_error(error):
    return jsonify(error=str(error)), error.status


@roadmaps_bp.post("/quick-start")
@login_required
@csrf_required
def quick_start():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="Send a goal and optional roadmap settings as JSON."), 400
    goal = payload.get("goal")
    if not isinstance(goal, str) or not goal.strip():
        return jsonify(error="Describe the career you want to pursue.", field="goal"), 400
    goal = goal.strip()
    if len(goal) > 1200:
        return jsonify(error="Keep your career goal under 1200 characters.", field="goal"), 400
    settings = payload.get("settings", {})
    if not isinstance(settings, dict):
        return jsonify(error="Roadmap settings must be an object."), 400
    profile = g.current_user.profile
    try:
        career, analysis, path = create_learning_journey(profile, goal, settings)
        db.session.commit()
        return jsonify(
            career={"career_id": career.id, "title": career.title},
            analysis=serialize_analysis(analysis),
            roadmap=serialize_roadmap(path),
        ), 201
    except AmbiguousCareerGoal as error:
        db.session.rollback()
        return jsonify(error=str(error)), 422
    except UnsupportedCareerGoal as error:
        db.session.rollback()
        return jsonify(error=str(error)), 422
    except RoadmapError as error:
        db.session.rollback()
        return _engine_error(error)
    except RagError as error:
        db.session.rollback()
        return jsonify(error=str(error)), 503
    except RagProviderError as error:
        db.session.rollback()
        return jsonify(error=str(error)), 503
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify(error="Your learning journey could not be created. Please try again."), 500


@roadmaps_bp.post("/generate")
@login_required
@csrf_required
def generate():
    profile = g.current_user.profile
    payload = request.get_json(silent=True)
    if payload is None:
        payload = {}
    if not isinstance(payload, dict):
        return jsonify(error="Expected a JSON settings object."), 400
    analysis_id = payload.get("analysis_id")
    if analysis_id is not None:
        try:
            analysis_id = int(analysis_id)
        except (TypeError, ValueError):
            return jsonify(error="Analysis ID must be a number."), 400
        analysis = db.session.scalar(select(SkillGapAnalysis).where(
            SkillGapAnalysis.id == analysis_id, SkillGapAnalysis.student_id == profile.id))
    else:
        analysis = _latest_analysis(profile, profile.target_career_id)
    if not analysis:
        return jsonify(error="Run Skill Gap Analysis for your selected career before generating a roadmap."), 409
    try:
        path = create_roadmap(profile, analysis, payload)
        db.session.commit()
        return jsonify(roadmap=serialize_roadmap(path)), 201
    except RoadmapError as error:
        db.session.rollback()
        return _engine_error(error)
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify(error="The roadmap could not be saved. Please try again."), 500


@roadmaps_bp.get("")
@login_required
def history():
    rows = db.session.scalars(select(LearningPath).where(
        LearningPath.student_id == g.current_user.profile.id).order_by(LearningPath.created_at.desc(), LearningPath.id.desc()).limit(100))
    return jsonify(roadmaps=[serialize_roadmap(row, include_items=False) for row in rows])


@roadmaps_bp.get("/latest")
@login_required
def latest():
    path = db.session.scalar(select(LearningPath).where(
        LearningPath.student_id == g.current_user.profile.id).order_by(LearningPath.created_at.desc(), LearningPath.id.desc()).limit(1))
    return jsonify(roadmap=serialize_roadmap(path) if path else None)


@roadmaps_bp.get("/<int:path_id>")
@login_required
def detail(path_id):
    path = _owned_path(path_id)
    if not path:
        return jsonify(error="Roadmap not found."), 404
    return jsonify(roadmap=serialize_roadmap(path))


@roadmaps_bp.put("/<int:path_id>/settings")
@login_required
@csrf_required
def update_settings(path_id):
    path = _owned_path(path_id)
    if not path:
        return jsonify(error="Roadmap not found."), 404
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="Expected a JSON settings object."), 400
    try:
        settings = normalize_settings(g.current_user.profile, payload, path.settings_snapshot)
        path.target_duration_weeks = settings["target_duration_weeks"]
        path.duration_weeks = settings["target_duration_weeks"]
        path.available_hours_per_day = settings["hours_per_day"]
        path.available_hours_per_week = settings["hours_per_week"]
        path.days_per_week = settings["days_per_week"]
        path.estimated_duration_weeks = round(path.estimated_hours / settings["hours_per_week"], 1) if settings["hours_per_week"] else 0
        path.duration_feasible = path.estimated_duration_weeks <= path.target_duration_weeks
        path.settings_snapshot = {**(path.settings_snapshot or {}), **settings}
        for phase in path.phases:
            phase.estimated_weeks = round(phase.estimated_hours / settings["hours_per_week"], 1) if settings["hours_per_week"] else 0
        db.session.commit()
        return jsonify(roadmap=serialize_roadmap(path))
    except RoadmapError as error:
        db.session.rollback()
        return _engine_error(error)
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify(error="The roadmap settings could not be saved."), 500


@roadmaps_bp.post("/<int:path_id>/regenerate")
@login_required
@csrf_required
def regenerate(path_id):
    previous = _owned_path(path_id)
    if not previous:
        return jsonify(error="Roadmap not found."), 404
    profile = g.current_user.profile
    analysis = _latest_analysis(profile, previous.career_id)
    if not analysis:
        return jsonify(error="Run a new skill-gap analysis for this career before regenerating."), 409
    payload = request.get_json(silent=True) or {}
    if not isinstance(payload, dict):
        return jsonify(error="Expected a JSON settings object."), 400
    try:
        path = create_roadmap(profile, analysis, payload, previous.settings_snapshot)
        db.session.commit()
        return jsonify(roadmap=serialize_roadmap(path)), 201
    except RoadmapError as error:
        db.session.rollback()
        return _engine_error(error)
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify(error="The roadmap could not be regenerated."), 500


@roadmaps_bp.get("/<int:path_id>/progress")
@login_required
def get_progress(path_id):
    path = _owned_path(path_id)
    if not path:
        return jsonify(error="Roadmap not found."), 404
    events = db.session.scalars(select(LearningPathProgress).where(
        LearningPathProgress.learning_path_id == path.id).order_by(LearningPathProgress.created_at.desc()).limit(100))
    return jsonify(progress=progress_summary(path), events=[{"id": event.id, "item_id": event.item_id,
        "previous_percent": event.previous_percent, "progress_percent": event.progress_percent,
        "status": event.status, "note": event.note, "created_at": event.created_at.isoformat()} for event in events])


@roadmaps_bp.post("/<int:path_id>/progress")
@login_required
@csrf_required
def update_progress(path_id):
    path = _owned_path(path_id)
    if not path:
        return jsonify(error="Roadmap not found."), 404
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="Expected a JSON progress object."), 400
    try:
        raw_item_id, raw_percent = payload.get("item_id"), payload.get("progress_percent")
        if isinstance(raw_item_id, bool) or isinstance(raw_percent, bool):
            raise ValueError
        item_id = int(raw_item_id)
        percent = int(raw_percent)
    except (TypeError, ValueError):
        return jsonify(error="Choose a roadmap item and enter progress from 0 to 100."), 400
    note = payload.get("note")
    if note is not None and not isinstance(note, str):
        return jsonify(error="Progress notes must be text."), 400
    if not 0 <= percent <= 100:
        return jsonify(error="Progress must be between 0 and 100."), 422
    item = next((candidate for candidate in path.items if candidate.id == item_id), None)
    if not item:
        return jsonify(error="Roadmap item not found."), 404
    if percent == 100:
        if item.item_type == "assessment":
            result = valid_assessment_after(path.student_id, item.skill_key, path.created_at)
            if result is None:
                return jsonify(error="Complete a current, full in-app assessment for this skill before marking it complete."), 409
            for checkpoint in item.checkpoints:
                if checkpoint.checkpoint_type == "evidence":
                    checkpoint.completed_at = result.created_at
        unmet = [key for key in item.prerequisites if any(other.skill_key == key and other.status != "completed" for other in path.items)]
        if unmet:
            return jsonify(error="Complete prerequisite modules first: " + ", ".join(unmet) + "."), 409
        for checkpoint in item.checkpoints:
            checkpoint.completed_at = datetime.now(timezone.utc)
    else:
        for checkpoint in item.checkpoints:
            checkpoint.completed_at = None
    previous = item.progress_percent
    status = "not_started" if percent == 0 else "completed" if percent == 100 else "in_progress"
    item.progress_percent = percent
    item.status = status
    if percent > 0 and item.started_at is None:
        item.started_at = datetime.now(timezone.utc)
    item.completed_at = datetime.now(timezone.utc) if status == "completed" else None
    path.status = "completed" if path.items and all(row.status == "completed" for row in path.items) else "active"
    event = LearningPathProgress(learning_path_id=path.id, item_id=item.id, previous_percent=previous,
        progress_percent=percent, status=status, note=(note or "")[:500] or None)
    db.session.add(event)
    try:
        db.session.commit()
    except SQLAlchemyError:
        db.session.rollback()
        return jsonify(error="Progress could not be saved. Please try again."), 500
    return jsonify(roadmap=serialize_roadmap(path), progress=progress_summary(path))
