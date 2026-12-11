"""Explainable roadmap generation from persisted Phase 4 analysis snapshots."""

from datetime import datetime, timezone

from sqlalchemy import select

from ..extensions import db
from ..models.assessment import AssessmentAttempt, AssessmentResult
from ..models.career import CareerRole
from ..models.learning_path import (LearningPath, LearningPathCheckpoint, LearningPathExercise,
                                    LearningPathItem, LearningPathObjective, LearningPathPhase)
from ..models.skill_gap import SkillGapAnalysis
from ..models.student_profile import StudentProfile
from ..roadmaps.playbook import PLAYBOOK, activities
from ..skill_gap.career_catalog import ASSESSMENT_SKILL_NAMES, SOFT_SKILL_KEYS
from .assessment_engine import as_utc


class RoadmapError(ValueError):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def _duration_weeks(profile):
    raw = (profile.preferred_learning_duration or "").casefold()
    digits = "".join(char for char in raw if char.isdigit())
    if digits:
        value = int(digits)
        return max(1, min(52, value * 4 if "month" in raw else value))
    return 12


def normalize_settings(profile, payload=None, base=None):
    payload = payload or {}
    base = base or {}
    def value(key, default):
        return payload.get(key, base.get(key, default))
    daily_default = profile.available_hours_per_day or 1
    days_default = len(profile.weekly_availability or []) or 5
    daily = value("hours_per_day", daily_default)
    weekly = payload.get("hours_per_week") if "hours_per_week" in payload else (base.get("hours_per_week") if "hours_per_day" not in payload else None)
    days = value("days_per_week", days_default)
    target_weeks = value("target_duration_weeks", _duration_weeks(profile))
    if isinstance(daily, bool) or (weekly is not None and isinstance(weekly, bool)):
        raise RoadmapError("Study hours must be numeric values.")
    try:
        daily = float(daily)
        weekly = float(weekly) if weekly is not None else None
        days = int(days)
        target_weeks = int(target_weeks)
    except (TypeError, ValueError):
        raise RoadmapError("Study availability and duration must be valid numbers.")
    if weekly is not None:
        if not 1 <= weekly <= 60:
            raise RoadmapError("Weekly study availability must be between 1 and 60 hours.", 422)
        if "hours_per_day" in payload and "hours_per_week" in payload:
            raise RoadmapError("Provide study hours per day or per week, not both.")
        daily = weekly / max(1, min(days, 7))
    else:
        if not 0.5 <= daily <= 12:
            raise RoadmapError("Daily study availability must be between 0.5 and 12 hours.", 422)
        if not 1 <= days <= 7:
            raise RoadmapError("Choose between 1 and 7 study days per week.", 422)
        weekly = daily * days
    if not 1 <= days <= 7:
        raise RoadmapError("Choose between 1 and 7 study days per week.", 422)
    if not 1 <= target_weeks <= 52:
        raise RoadmapError("Target duration must be between 1 and 52 weeks.", 422)
    return {"hours_per_day": round(daily, 2), "hours_per_week": round(weekly, 2), "days_per_week": days,
            "target_duration_weeks": target_weeks}


def _topological_order(results):
    by_key = {row.skill_key: row for row in results}
    dependencies = {key: {dep for dep in (row.dependencies or []) if dep in by_key} for key, row in by_key.items()}
    remaining = set(by_key)
    ordered = []
    while remaining:
        ready = [key for key in remaining if dependencies[key].isdisjoint(remaining)]
        if not ready:
            raise RoadmapError("The selected career requirements contain a prerequisite cycle; no roadmap was generated.", 422)
        ready.sort(key=lambda key: (-by_key[key].priority_score, by_key[key].skill_name.casefold()))
        ordered.extend(ready)
        remaining.difference_update(ready)
    return ordered, dependencies


def _item_kind(row, included):
    if row.assessment_status != "current":
        return "assessment" if row.skill_key in ASSESSMENT_SKILL_NAMES else "evidence_review"
    if row.priority_class == "Skill Meets Requirement":
        return "prerequisite_review"
    return "learning"


def _roadmap_selection(analysis):
    all_rows = list(analysis.results)
    by_key = {row.skill_key: row for row in all_rows}
    selected = {
        row.skill_key for row in all_rows
        if row.priority_class != "Skill Meets Requirement"
        or row.assessment_status != "current"
    }
    if not selected:
        raise RoadmapError(
            "This analysis shows current evidence meeting every mapped requirement. "
            "Generate a new analysis after your goals or evidence change.",
            409,
        )
    frontier = list(selected)
    while frontier:
        key = frontier.pop()
        row = by_key.get(key)
        if not row:
            continue
        for dependency in row.dependencies or []:
            if dependency in by_key and dependency not in selected:
                selected.add(dependency)
                frontier.append(dependency)
    ordered_keys, dependencies = _topological_order(
        [by_key[key] for key in selected]
    )
    return all_rows, by_key, selected, ordered_keys, dependencies


def roadmap_skill_keys(analysis):
    return _roadmap_selection(analysis)[3]


def _hours(row, kind):
    if kind == "assessment":
        return 0.5
    if kind == "evidence_review":
        return 1.0
    gap = row.gap or 0
    raw = gap * 0.30 * (row.importance_weight / 3)
    if row.skill_key in SOFT_SKILL_KEYS:
        raw *= 0.65
    if row.is_foundational:
        raw *= 1.1
    if kind == "prerequisite_review":
        raw = max(0.5, raw * 0.2)
    return round(max(2.0 if kind == "learning" else 0.5, min(36.0, raw)), 1)


def _profile_snapshot(profile):
    return {"education_level": profile.education_level, "degree": profile.degree, "branch": profile.branch,
            "current_academic_year": profile.current_academic_year, "graduation_year": profile.graduation_year,
            "skills": [{"name": s.name, "category": s.category, "level": s.level} for s in profile.skills],
            "interests": list(profile.interests or []), "profile_updated_at": as_utc(profile.updated_at).isoformat() if profile.updated_at else None}


def _objectives(row, kind, hours):
    if kind in {"assessment", "evidence_review"}:
        return [("Establish a current baseline", f"Use current evidence to establish a baseline for {row.skill_name}.", hours)]
    topics = PLAYBOOK.get(row.skill_key, (row.skill_name, ["Build foundational understanding", "Apply the concept", "Review and validate the result"]))[1]
    weak = sorted((row.topic_performance or []), key=lambda topic: (topic.get("accuracy", 100), topic.get("topic", "")))
    ordered = list(topics)
    if weak and weak[0].get("accuracy", 100) < 70:
        topic = weak[0].get("topic")
        ordered = [f"Review assessed topic: {topic}"] + [entry for entry in ordered if entry.casefold() != str(topic).casefold()]
    slice_hours = round(hours / len(ordered), 1)
    return [(f"Practice {topic.casefold()}", f"Study and practice {topic.casefold()} for {row.skill_name}.", slice_hours) for topic in ordered]


def _distributed_hours(total, count):
    if count <= 0:
        return []
    each = round(total / count, 1)
    values = [each] * count
    values[-1] = round(total - sum(values[:-1]), 1)
    return values


def create_roadmap(
    profile: StudentProfile,
    analysis: SkillGapAnalysis,
    payload=None,
    base_settings=None,
    rag_plan=None,
):
    career = db.session.get(CareerRole, analysis.career_id)
    if not career or profile.target_career_id != analysis.career_id:
        raise RoadmapError("Choose this career in Skill Gap Analysis and create a fresh analysis before generating its roadmap.", 409)
    settings = normalize_settings(profile, payload, base_settings)
    all_rows, by_key, selected, ordered_keys, dependencies = _roadmap_selection(analysis)
    descriptors = {}
    for key in ordered_keys:
        row = by_key[key]
        kind = _item_kind(row, selected)
        descriptors[key] = {"row": row, "kind": kind, "hours": _hours(row, kind)}
    # Assign each module to a dependency wave; ties use analysis priority deterministically.
    wave = {}
    for key in ordered_keys:
        wave[key] = 1 + max((wave[dep] for dep in dependencies[key]), default=-1)
    total_hours = round(sum(entry["hours"] for entry in descriptors.values()), 1)
    estimated_weeks = round(total_hours / settings["hours_per_week"], 1)
    path = LearningPath(student_id=profile.id, title=f"{career.title} learning roadmap", career_goal=career.title,
        career_id=career.id, source_analysis_id=analysis.id, duration_weeks=settings["target_duration_weeks"],
        target_duration_weeks=settings["target_duration_weeks"], estimated_duration_weeks=estimated_weeks,
        available_hours_per_day=settings["hours_per_day"], available_hours_per_week=settings["hours_per_week"],
        days_per_week=settings["days_per_week"], estimated_hours=total_hours,
        duration_feasible=estimated_weeks <= settings["target_duration_weeks"], status="active",
        settings_snapshot={**settings, "effort_method": "gap × 0.30 hours × importance weight / 3; soft-skill and foundational adjustments; 2–36 hour clamp", "estimate_notice": "Planning estimate only; actual learning time varies."},
        starting_profile_snapshot=_profile_snapshot(profile), target_profile_snapshot={"career_id": career.id, "career_title": analysis.career_title_snapshot,
            "requirements": [{"skill_key": row.skill_key, "skill_name": row.skill_name, "target_score": row.target_score,
                "current_score": row.current_score if row.assessment_status == "current" else None,
                "gap": row.gap if row.assessment_status == "current" else None, "assessment_status": row.assessment_status,
                "priority_class": row.priority_class} for row in all_rows]},
        generation_metadata={"engine": "deterministic-rule-based", "version": 1, "analysis_id": analysis.id,
            "generated_at": datetime.now(timezone.utc).isoformat(), "selected_skill_keys": ordered_keys,
            **({
                "planner": {
                    "kind": "rag",
                    "goal": rag_plan["goal"],
                    "summary": rag_plan["summary"],
                    "sources": rag_plan["sources"],
                }
            } if rag_plan else {})})
    db.session.add(path)
    db.session.flush()
    item_ids = {}
    max_wave = max(wave.values()) if wave else 0
    phase_by_wave = {}
    for w in range(max_wave + 1):
        phase = LearningPathPhase(learning_path_id=path.id, position=w + 1,
            title=f"Phase {w + 1} · {['Foundation', 'Core practice', 'Applied learning', 'Consolidation'][min(w, 3)]}",
            summary="Complete prerequisite modules before moving into dependent skills.", estimated_hours=0, estimated_weeks=0)
        db.session.add(phase)
        phase_by_wave[w] = phase
    db.session.flush()
    phase_hours = {w: 0.0 for w in phase_by_wave}
    for position, key in enumerate(ordered_keys, 1):
        entry = descriptors[key]
        row, kind, hours = entry["row"], entry["kind"], entry["hours"]
        deps = sorted(dependencies[key], key=lambda dep: (wave[dep], dep))
        name = PLAYBOOK.get(key, (row.skill_name, []))[0]
        item = LearningPathItem(learning_path_id=path.id, phase_id=phase_by_wave[wave[key]].id,
            title=(f"Assess {row.skill_name}" if kind == "assessment" else f"Review evidence: {row.skill_name}" if kind == "evidence_review" else f"Review prerequisite: {row.skill_name}" if kind == "prerequisite_review" else f"Build {name}"),
            target_skill=row.skill_name, skill_key=key, category=row.category, item_type=kind, position=position,
            estimated_hours=hours, current_score=row.current_score if row.assessment_status == "current" else None,
            target_score=row.target_score, skill_gap=row.gap if row.assessment_status == "current" else None,
            importance_weight=row.importance_weight, priority_score=row.priority_score, priority_class=row.priority_class,
            assessment_status=row.assessment_status, status="not_started", progress_percent=0,
            rationale=("Prerequisite included because a selected skill depends on it." if kind == "prerequisite_review" else row.rationale),
            prerequisites=deps, snapshot={"explanation": row.explanation, "priority_explanation": row.priority_explanation,
                "topic_performance": row.topic_performance or [], "assessment_available": key in ASSESSMENT_SKILL_NAMES,
                "dependency_names": [by_key[d].skill_name for d in deps]})
        db.session.add(item)
        phase_hours[wave[key]] += hours
        item_ids[key] = item
    db.session.flush()
    for w, phase in phase_by_wave.items():
        phase.estimated_hours = round(phase_hours[w], 1)
        phase.estimated_weeks = round(phase_hours[w] / settings["hours_per_week"], 1)
    for key in ordered_keys:
        item = item_ids[key]
        entry = descriptors[key]
        planned_module = (rag_plan or {}).get("modules", {}).get(key)
        if planned_module:
            statements = list(planned_module["objectives"])
            if entry["kind"] in {"assessment", "evidence_review"}:
                statements = [
                    f"Establish a current baseline for {entry['row'].skill_name}.",
                    *statements[:2],
                ]
            objective_rows = [
                (None, statement, hours)
                for statement, hours in zip(
                    statements, _distributed_hours(entry["hours"], len(statements))
                )
            ]
            exercises = planned_module["exercises"]
            exercise_rows = list(zip(
                exercises, _distributed_hours(entry["hours"], len(exercises))
            ))
        else:
            objective_rows = _objectives(
                entry["row"], entry["kind"], entry["hours"]
            )
            exercises = activities(key, entry["kind"])
            exercise_rows = [
                (exercise, exercise["estimated_hours"]) for exercise in exercises
            ]
        for position, (topic, statement, hours) in enumerate(objective_rows, 1):
            db.session.add(LearningPathObjective(
                item=item, statement=statement, topic=topic, position=position,
                estimated_hours=hours
            ))
        for position, (exercise, hours) in enumerate(exercise_rows, 1):
            db.session.add(LearningPathExercise(
                item=item,
                position=position,
                title=exercise["title"],
                exercise_type=exercise.get(
                    "exercise_type", "project" if position > 1 else "practice"
                ),
                instructions=exercise["instructions"],
                expected_output=exercise["expected_output"],
                estimated_hours=hours,
            ))
        db.session.add(LearningPathCheckpoint(item=item, position=1,
            title="Review the outcome", completion_criteria="Confirm the objectives and exercise output are complete and record any follow-up.",
            checkpoint_type="evidence" if entry["kind"] in {"assessment", "evidence_review"} else "reflection",
            target_score=entry["row"].target_score if entry["kind"] == "assessment" else None))
    db.session.flush()
    return path


def _item_dict(item):
    return {"id": item.id, "title": item.title, "target_skill": item.target_skill, "skill_key": item.skill_key,
        "category": item.category, "item_type": item.item_type, "position": item.position, "estimated_hours": item.estimated_hours,
        "current_score": item.current_score, "target_score": item.target_score, "skill_gap": item.skill_gap,
        "importance_weight": item.importance_weight, "priority_score": item.priority_score, "priority_class": item.priority_class,
        "assessment_status": item.assessment_status, "status": item.status, "progress_percent": item.progress_percent,
        "rationale": item.rationale, "prerequisites": item.prerequisites or [], "snapshot": item.snapshot or {},
        "objectives": [{"id": x.id, "statement": x.statement, "position": x.position, "topic": x.topic, "estimated_hours": x.estimated_hours} for x in item.objectives],
        "exercises": [{"id": x.id, "title": x.title, "exercise_type": x.exercise_type, "instructions": x.instructions,
            "expected_output": x.expected_output, "estimated_hours": x.estimated_hours, "position": x.position} for x in item.exercises],
        "checkpoints": [{"id": x.id, "title": x.title, "completion_criteria": x.completion_criteria, "checkpoint_type": x.checkpoint_type,
            "target_score": x.target_score, "required": x.required, "position": x.position, "completed": x.completed_at is not None} for x in item.checkpoints]}


def progress_summary(path):
    items = path.items
    total = len(items)
    completed = sum(item.status == "completed" for item in items)
    in_progress = sum(item.status == "in_progress" for item in items)
    hours = sum(item.estimated_hours or 0 for item in items)
    percent = round(sum((item.progress_percent * (item.estimated_hours or 1)) for item in items) /
                    sum((item.estimated_hours or 1) for item in items)) if items else 0
    return {"total_items": total, "completed_items": completed, "in_progress_items": in_progress,
            "progress_percent": percent, "completed_hours": round(sum((item.estimated_hours or 0) * item.progress_percent / 100 for item in items), 1),
            "estimated_hours": round(hours, 1)}


def serialize_roadmap(path, include_items=True):
    progress = progress_summary(path)
    data = {"id": path.id, "title": path.title, "career_goal": path.career_goal, "career_id": path.career_id,
        "career_title": path.target_profile_snapshot.get("career_title", path.career_goal), "source_analysis_id": path.source_analysis_id,
        "duration_weeks": path.duration_weeks, "target_duration_weeks": path.target_duration_weeks,
        "estimated_duration_weeks": path.estimated_duration_weeks, "available_hours_per_day": path.available_hours_per_day,
        "available_hours_per_week": path.available_hours_per_week, "days_per_week": path.days_per_week,
        "estimated_hours": path.estimated_hours, "duration_feasible": path.duration_feasible,
        "settings": path.settings_snapshot or {}, "status": path.status,
        "created_at": as_utc(path.created_at).isoformat(), "updated_at": as_utc(path.updated_at).isoformat() if path.updated_at else None,
        "generation_metadata": path.generation_metadata or {}, "progress": progress,
        "phases": [{"id": phase.id, "title": phase.title, "summary": phase.summary, "position": phase.position,
            "estimated_hours": phase.estimated_hours, "estimated_weeks": phase.estimated_weeks,
            "items": [_item_dict(item) for item in phase.items] if include_items else []} for phase in path.phases]}
    if include_items:
        data["items"] = [_item_dict(item) for item in path.items]
    return data


def valid_assessment_after(profile_id, skill_key, since):
    results = db.session.scalars(select(AssessmentResult).join(AssessmentAttempt, AssessmentAttempt.id == AssessmentResult.attempt_id)
        .where(AssessmentAttempt.student_id == profile_id, AssessmentAttempt.skill_key == skill_key,
               AssessmentAttempt.is_practice.is_(False),
               AssessmentAttempt.status == "submitted", AssessmentResult.time_expired.is_(False),
               AssessmentAttempt.submitted_at >= since).order_by(AssessmentAttempt.submitted_at.desc()))
    for result in results:
        attempt = result.attempt
        answered = result.correct_count + result.incorrect_count
        if len(attempt.answers) == attempt.target_question_count and answered == attempt.target_question_count:
            return result
    return None
