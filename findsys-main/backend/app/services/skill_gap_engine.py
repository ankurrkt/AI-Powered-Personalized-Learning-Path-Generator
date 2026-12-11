"""Deterministic, explainable career skill-gap scoring and persistence."""

from datetime import datetime, timezone

from flask import current_app
from sqlalchemy import select

from ..extensions import db
from ..models.assessment import AssessmentAttempt, AssessmentResult
from ..models.career import CareerRequirement, CareerRole
from ..models.skill_gap import SkillGapAnalysis, SkillGapResult
from ..skill_gap.career_catalog import ASSESSMENT_SKILL_NAMES, PROFILE_SKILL_ALIASES
from .assessment_engine import as_utc


GAP_BANDS = ((40, "Critical Gap"), (25, "High Gap"), (10, "Moderate Gap"), (0.01, "Low Gap"))


def normalize_skill_name(value: str) -> str:
    return "".join(character.casefold() for character in value if character.isalnum())


def _profile_skills(profile):
    aliases = {}
    for skill in profile.skills:
        key = normalize_skill_name(skill.name)
        aliases.setdefault(key, []).append(skill)
    return aliases


def _collect_assessment_evidence(profile):
    results = db.session.scalars(
        select(AssessmentResult)
        .join(AssessmentAttempt, AssessmentAttempt.id == AssessmentResult.attempt_id)
        .where(
            AssessmentAttempt.student_id == profile.id,
            AssessmentAttempt.is_practice.is_(False),
        )
        .order_by(AssessmentResult.created_at.desc(), AssessmentResult.id.desc())
    )
    by_skill = {}
    for result in results:
        skill_key = result.attempt.skill_key
        by_skill.setdefault(skill_key, []).append(result)
    return by_skill


def _is_complete_evidence(result: AssessmentResult) -> bool:
    attempt = result.attempt
    answered = result.correct_count + result.incorrect_count
    return (
        attempt.status == "submitted"
        and not result.time_expired
        and len(attempt.answers) == attempt.target_question_count
        and answered == attempt.target_question_count
    )


def _latest_valid(results):
    return next((result for result in results if _is_complete_evidence(result)), None)


def _gap_class(gap: float) -> str:
    if gap <= 0:
        return "Skill Meets Requirement"
    for threshold, label in GAP_BANDS:
        if gap >= threshold:
            return label
    return "Low Gap"


def _score_role(profile, career: CareerRole, assessed_results=None):
    requirements = list(career.requirements)
    profile_skills = _profile_skills(profile)
    assessed_results = assessed_results if assessed_results is not None else _collect_assessment_evidence(profile)
    total_weight = sum(requirement.importance_weight for requirement in requirements)
    requirement_by_key = {requirement.skill_key: requirement for requirement in requirements}
    required_by = {
        requirement.skill_key: [other.skill_key for other in requirements if requirement.skill_key in (other.dependencies or [])]
        for requirement in requirements
    }
    now = datetime.now(timezone.utc)
    reassess_after_days = current_app.config["SKILL_GAP_REASSESS_AFTER_DAYS"]
    results = []

    for requirement in requirements:
        evidence_rows = assessed_results.get(requirement.skill_key, [])
        latest_valid = _latest_valid(evidence_rows)
        latest_attempt = evidence_rows[0] if evidence_rows else None
        previous_valid = _latest_valid(evidence_rows[evidence_rows.index(latest_valid) + 1:]) if latest_valid else None
        reported = list(profile_skills.get(normalize_skill_name(requirement.skill_name), []))
        for alias in PROFILE_SKILL_ALIASES.get(requirement.skill_key, ()):
            reported.extend(profile_skills.get(normalize_skill_name(alias), []))
        if reported:
            reported = list({skill.id: skill for skill in reported}.values())
        self_reported = reported[0].level if reported else None
        stale_days = (now - as_utc(latest_valid.created_at)).days if latest_valid else None
        newer_incomplete = bool(
            latest_valid and latest_attempt and latest_attempt.id != latest_valid.id
            and as_utc(latest_attempt.created_at) > as_utc(latest_valid.created_at)
        )
        is_stale = latest_valid is not None and stale_days >= reassess_after_days
        reassessment_required = is_stale or newer_incomplete
        current_score = float(latest_valid.accuracy) if latest_valid else None
        gap = max(0.0, requirement.target_score - current_score) if current_score is not None else None
        weighted_gap = gap * requirement.importance_weight if gap is not None else None
        dependents = required_by[requirement.skill_key]
        foundational = bool(dependents)
        assessment_status = "not_assessed"
        if latest_valid is None:
            assessment_status = "assessment_required"
        elif reassessment_required:
            assessment_status = "reassessment_required"
        else:
            assessment_status = "current"

        if assessment_status in {"assessment_required", "reassessment_required"}:
            priority_class = "Assessment Required"
        else:
            priority_class = _gap_class(gap or 0)

        confidence = None
        proficiency = None
        topic_performance = []
        score_change = None
        assessment_attempt_id = None
        assessment_date = None
        if latest_valid:
            confidence = 1.0 if not reassessment_required else 0.6
            proficiency = latest_valid.proficiency
            assessment_attempt_id = latest_valid.attempt_id
            assessment_date = as_utc(latest_valid.created_at).isoformat()
            topic_performance = [
                {"topic": topic.topic, "accuracy": topic.accuracy, "question_count": topic.question_count}
                for topic in sorted(latest_valid.topic_performance, key=lambda topic: (topic.accuracy, topic.topic))
            ]
            if previous_valid:
                score_change = round(latest_valid.accuracy - previous_valid.accuracy, 2)

        if current_score is None:
            priority_score = requirement.importance_weight * 20 + (8 if foundational else 0)
            if self_reported:
                explanation = (
                    f"{requirement.skill_name} is listed in the profile at {self_reported} level, "
                    "but no complete, non-expired assessment is available. Self-report is contextual only; "
                    "it is not converted into a score."
                )
            elif latest_attempt:
                explanation = (
                    f"{requirement.skill_name} is required for {career.title}, but the latest attempt was "
                    "incomplete or expired and is not used as proficiency evidence."
                )
            else:
                explanation = f"{requirement.skill_name} is required for {career.title}, and there is no completed assessment for it yet."
            if requirement.skill_key in ASSESSMENT_SKILL_NAMES:
                next_action = f"Complete the {requirement.skill_name} assessment to establish a measured baseline."
            else:
                next_action = f"Add verifiable examples of {requirement.skill_name} to your profile; this skill has no standardized quiz in the current assessment catalog."
        else:
            priority_score = (weighted_gap or 0) / 5 + (8 if foundational and (gap or 0) > 0 else 0)
            if reassessment_required:
                priority_score += 10
            explanation = (
                f"{requirement.skill_name} is expected at {requirement.target_score:.0f}/100 for {career.title}. "
                f"The latest complete assessment measured {current_score:.2f}/100, so the gap is "
                f"{gap:.2f} points and the weighted gap is {weighted_gap:.2f} (gap × weight {requirement.importance_weight:g}). "
                f"{requirement.rationale}"
            )
            if topic_performance and topic_performance[0]["accuracy"] < 70:
                explanation += f" The lowest assessed topic was {topic_performance[0]['topic']} ({topic_performance[0]['accuracy']:.0f}%)."
            if reassessment_required:
                reason = "the last complete assessment is old" if is_stale else "a newer attempt was incomplete or expired"
                next_action = f"Reassess {requirement.skill_name}; {reason}."
            elif gap and gap > 0:
                next_action = f"Strengthen {requirement.skill_name}, then retake its assessment to measure the change."
            else:
                next_action = f"Maintain {requirement.skill_name} and reassess when your evidence or goals change."

        unmet_dependencies = []
        for dependency_key in requirement.dependencies or []:
            dependency = requirement_by_key.get(dependency_key)
            dependency_result = _latest_valid(assessed_results.get(dependency_key, [])) if dependency else None
            if dependency and (dependency_result is None or dependency_result.accuracy < dependency.target_score):
                unmet_dependencies.append(dependency_key)
        if unmet_dependencies and current_score is not None:
            dependency_names = [requirement_by_key[key].skill_name for key in unmet_dependencies]
            explanation += f" Foundational skill(s) to assess or strengthen first: {', '.join(dependency_names)}."
            priority_score += 4

        if current_score is None:
            priority_explanation = f"No eligible score: weight {requirement.importance_weight:g} × 20 = {requirement.importance_weight * 20:.2f}"
            if foundational:
                priority_explanation += " + 8 foundational bonus"
        else:
            base_rank_score = (weighted_gap or 0) / 5
            priority_explanation = f"Weighted gap {weighted_gap or 0:.2f} ÷ 5 = {base_rank_score:.2f}"
            if foundational and (gap or 0) > 0:
                priority_explanation += " + 8 foundational gap bonus"
            if reassessment_required:
                priority_explanation += " + 10 reassessment bonus"
            if unmet_dependencies:
                priority_explanation += " + 4 unmet prerequisite bonus"

        results.append({
            "requirement_id": requirement.id,
            "skill_key": requirement.skill_key,
            "skill_name": requirement.skill_name,
            "category": requirement.category,
            "current_score": round(current_score, 2) if current_score is not None else None,
            "target_score": requirement.target_score,
            "gap": round(gap, 2) if gap is not None else None,
            "importance_weight": requirement.importance_weight,
            "weighted_gap": round(weighted_gap, 2) if weighted_gap is not None else None,
            "priority_score": round(priority_score, 2),
            "priority_class": priority_class,
            "assessment_status": assessment_status,
            "assessment_confidence": confidence,
            "assessment_proficiency": proficiency,
            "self_reported_level": self_reported,
            "assessment_attempt_id": assessment_attempt_id,
            "assessment_accuracy": current_score,
            "assessment_date": assessment_date,
            "score_change": score_change,
            "is_foundational": foundational,
            "dependencies": requirement.dependencies or [],
            "dependent_skills": dependents,
            "topic_performance": topic_performance,
            "assessment_available": requirement.skill_key in ASSESSMENT_SKILL_NAMES,
            "explanation": explanation,
            "next_action": next_action,
            "recommended_priority": requirement.recommended_priority,
            "rationale": requirement.rationale,
            "priority_explanation": priority_explanation,
        })

    results.sort(key=lambda row: (-row["priority_score"], row["skill_name"].casefold()))
    for rank, row in enumerate(results, start=1):
        row["priority_rank"] = rank

    assessed = [row for row in results if row["current_score"] is not None and row["assessment_status"] == "current"]
    assessed_weight = sum(row["importance_weight"] for row in assessed)
    total_target_weight = sum(row["target_score"] * row["importance_weight"] for row in assessed)
    weighted_gaps = sum(row["weighted_gap"] or 0 for row in assessed)
    coverage_score = round(max(0, 100 - weighted_gaps / total_target_weight * 100), 2) if total_target_weight else None
    assessment_weight = sum(row["importance_weight"] for row in results if row["assessment_status"] == "current")
    coverage = round(assessment_weight / total_weight * 100, 2) if total_weight else 0.0
    strongest = sorted(
        [row for row in results if row["current_score"] is not None and row["assessment_status"] == "current"],
        key=lambda row: (-row["current_score"], row["skill_name"].casefold()),
    )[:3]
    critical_gaps = [row for row in results if row["priority_class"] in {"Critical Gap", "High Gap"}][:5]
    assessment_required = [row for row in results if row["assessment_status"] in {"assessment_required", "reassessment_required"}]

    return {
        "career_id": career.id,
        "career_title": career.title,
        "career_description": career.description,
        "coverage_score": coverage_score,
        "coverage_scope": "assessed requirements only",
        "assessment_coverage": coverage,
        "assessed_requirement_count": len(assessed),
        "total_requirement_count": len(results),
        "assessed_requirement_weight": round(assessment_weight, 2),
        "total_requirement_weight": round(total_weight, 2),
        "critical_gaps": critical_gaps,
        "strongest_skills": strongest,
        "assessment_required": assessment_required,
        "recommended_priorities": results[:5],
        "skill_results": results,
        "methodology": {
            "current_score": "Latest complete (all target questions answered), submitted, non-expired assessment accuracy. Incomplete and expired attempts are excluded.",
            "self_reported": "Displayed as secondary context only; it is never converted into a numeric score or used to calculate coverage.",
            "gap": "max(0, target_score - current_score). If no eligible assessment exists, current score and gap remain null.",
            "weighted_gap": "gap × career-specific importance weight (1–5).",
            "coverage": "100 × (1 - sum(weighted gaps) / sum(target score × weight)) across eligible assessed requirements only; unassessed requirements are excluded and separately reported in assessment coverage.",
            "confidence": "100% for current complete and recent evidence; 60% when the retained score requires reassessment because it is old or followed by a newer incomplete/expired attempt.",
            "priority": "Gap bands: 40+ critical, 25–39.99 high, 10–24.99 moderate, 0.01–9.99 low; missing or stale evidence is Assessment Required. For measured skills, rank score = weighted gap ÷ 5 + 8 for a foundational gap + 10 for reassessment + 4 for an unmet prerequisite. For unassessed skills, rank score = importance weight × 20 + 8 if foundational.",
            "interpretation": "Coverage describes evidence on this curated requirement set. It is not a probability of employment, certification, or a universal hiring standard.",
        },
    }


def serialize_analysis(analysis: SkillGapAnalysis, include_details=True):
    data = {
        "analysis_id": analysis.id,
        "career_id": analysis.career_id,
        "career_title": analysis.career_title_snapshot,
        "coverage_score": analysis.coverage_score,
        "coverage_scope": "assessed requirements only",
        "assessment_coverage": analysis.assessment_coverage,
        "assessed_requirement_count": analysis.assessed_requirement_count,
        "total_requirement_count": analysis.total_requirement_count,
        "assessed_requirement_weight": analysis.assessed_requirement_weight,
        "total_requirement_weight": analysis.total_requirement_weight,
        "created_at": as_utc(analysis.created_at).isoformat(),
        "critical_gaps": [],
        "strongest_skills": [],
        "assessment_required": [],
        "recommended_priorities": [],
        "skill_results": [],
    }
    rows = []
    for result in sorted(analysis.results, key=lambda row: row.priority_rank):
        rows.append({
            "requirement_id": result.requirement_id,
            "skill_key": result.skill_key,
            "skill_name": result.skill_name,
            "category": result.category,
            "current_score": result.current_score,
            "target_score": result.target_score,
            "gap": result.gap,
            "importance_weight": result.importance_weight,
            "weighted_gap": result.weighted_gap,
            "priority_score": result.priority_score,
            "priority_class": result.priority_class,
            "priority_rank": result.priority_rank,
            "assessment_status": result.assessment_status,
            "assessment_confidence": result.assessment_confidence,
            "assessment_proficiency": result.assessment_proficiency,
            "self_reported_level": result.self_reported_level,
            "assessment_attempt_id": result.assessment_attempt_id,
            "assessment_accuracy": result.assessment_accuracy,
            "score_change": result.score_change,
            "is_foundational": result.is_foundational,
            "dependencies": result.dependencies,
            "dependent_skills": result.dependent_skills,
            "topic_performance": result.topic_performance,
            "explanation": result.explanation,
            "next_action": result.next_action,
            "recommended_priority": result.recommended_priority,
            "rationale": result.rationale,
            "priority_explanation": result.priority_explanation,
            "assessment_available": result.skill_key in ASSESSMENT_SKILL_NAMES,
        })
    data["skill_results"] = rows if include_details else []
    data["critical_gaps"] = [row for row in rows if row["priority_class"] in {"Critical Gap", "High Gap"}][:5]
    data["strongest_skills"] = sorted([row for row in rows if row["current_score"] is not None and row["assessment_status"] == "current"], key=lambda row: -row["current_score"])[:3]
    data["assessment_required"] = [row for row in rows if row["assessment_status"] in {"assessment_required", "reassessment_required"}]
    data["recommended_priorities"] = rows[:5]
    data["methodology"] = _methodology()
    return data


def _methodology():
    return {
        "current_score": "Latest complete, submitted, non-expired assessment accuracy.",
        "self_reported": "Secondary context only; never converted into a numeric score.",
        "gap": "max(0, target score - current score); null where eligible evidence is missing.",
        "weighted_gap": "gap × importance weight (1–5).",
        "coverage": "Weighted coverage among eligible assessed requirements only; assessment coverage separately reports measured weight against all required weight.",
        "confidence": "100% for current complete and recent evidence; 60% when the retained score requires reassessment because it is old or followed by a newer incomplete/expired attempt.",
        "priority": "Gap bands: 40+ critical, 25–39.99 high, 10–24.99 moderate, 0.01–9.99 low; missing or stale evidence is Assessment Required. See each skill's priority_explanation for the ranking score breakdown.",
        "interpretation": "This is a transparent fit-to-curated-requirements indicator, not a hiring probability, certification, or universal standard.",
    }


def persist_analysis(profile, career: CareerRole, scored: dict) -> SkillGapAnalysis:
    snapshot = {
        "profile_updated_at": as_utc(profile.updated_at).isoformat() if profile.updated_at else None,
        "assessment_ids": sorted({row["assessment_attempt_id"] for row in scored["skill_results"] if row["assessment_attempt_id"] is not None}),
    }
    analysis = SkillGapAnalysis(
        student_id=profile.id,
        career_id=career.id,
        career_title_snapshot=career.title,
        coverage_score=scored["coverage_score"],
        assessment_coverage=scored["assessment_coverage"],
        assessed_requirement_count=scored["assessed_requirement_count"],
        total_requirement_count=scored["total_requirement_count"],
        total_requirement_weight=scored["total_requirement_weight"],
        assessed_requirement_weight=scored["assessed_requirement_weight"],
        evidence_snapshot=snapshot,
    )
    db.session.add(analysis)
    profile.target_career_id = career.id
    db.session.flush()
    for row in scored["skill_results"]:
        db.session.add(SkillGapResult(
            analysis_id=analysis.id,
            requirement_id=row["requirement_id"],
            skill_key=row["skill_key"],
            skill_name=row["skill_name"],
            category=row["category"],
            current_score=row["current_score"],
            target_score=row["target_score"],
            gap=row["gap"],
            importance_weight=row["importance_weight"],
            weighted_gap=row["weighted_gap"],
            priority_score=row["priority_score"],
            priority_class=row["priority_class"],
            priority_rank=row["priority_rank"],
            assessment_status=row["assessment_status"],
            assessment_confidence=row["assessment_confidence"],
            assessment_proficiency=row["assessment_proficiency"],
            self_reported_level=row["self_reported_level"],
            assessment_attempt_id=row["assessment_attempt_id"],
            assessment_accuracy=row["assessment_accuracy"],
            score_change=row["score_change"],
            is_foundational=row["is_foundational"],
            dependencies=row["dependencies"],
            dependent_skills=row["dependent_skills"],
            topic_performance=row["topic_performance"],
            recommended_priority=row["recommended_priority"],
            rationale=row["rationale"],
            priority_explanation=row["priority_explanation"],
            explanation=row["explanation"],
            next_action=row["next_action"],
        ))
    db.session.flush()
    return analysis


def get_career(career_id: str) -> CareerRole | None:
    return db.session.scalar(select(CareerRole).where(CareerRole.id == career_id, CareerRole.is_active.is_(True)))


def score_career(profile, career: CareerRole):
    return _score_role(profile, career)
