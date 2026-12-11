"""Resolve free-form goals and assemble a RAG-grounded learning journey."""

import re

from sqlalchemy import select

from ..extensions import db
from ..models.career import CareerRole
from ..models.student_profile import StudentProfile
from ..rag.provider import select_career_for_goal
from ..rag.service import generate_rag_learning_plan
from .roadmap_engine import create_roadmap, normalize_settings
from .skill_gap_engine import persist_analysis, score_career

CAREER_ALIASES = {
    "data_scientist": ("data scientist", "data science"),
    "data_analyst": ("data analyst", "data analytics", "business intelligence analyst"),
    "machine_learning_engineer": ("machine learning engineer", "ml engineer"),
    "ai_engineer": ("ai engineer", "artificial intelligence engineer"),
    "python_developer": ("python developer", "python programmer"),
    "full_stack_developer": ("full stack developer", "fullstack developer", "full stack"),
    "backend_developer": ("backend developer", "back end developer", "backend engineer"),
    "frontend_developer": ("frontend developer", "front end developer", "frontend engineer"),
    "software_engineer": ("software engineer", "software developer"),
    "cybersecurity_analyst": ("cybersecurity analyst", "cyber security analyst", "cybersecurity", "security analyst"),
}


class AmbiguousCareerGoal(ValueError):
    """Raised when a goal explicitly names multiple supported career roles."""


class UnsupportedCareerGoal(ValueError):
    """Raised when a goal cannot be mapped to a supported career role."""


def _normalize_goal(value):
    return " ".join(re.findall(r"[a-z0-9]+", value.casefold()))


def match_career_goal(goal):
    normalized_goal = f" {_normalize_goal(goal)} "
    matches = []
    careers = db.session.scalars(
        select(CareerRole).where(CareerRole.is_active.is_(True))
    ).all()
    for career in careers:
        phrases = {career.title, *CAREER_ALIASES.get(career.id, ())}
        matched_lengths = [
            len(normalized_phrase.split())
            for phrase in phrases
            if (normalized_phrase := _normalize_goal(phrase))
            and f" {normalized_phrase} " in normalized_goal
        ]
        if matched_lengths:
            matches.append((max(matched_lengths), career))
    if not matches:
        raise UnsupportedCareerGoal("No supported career name was found in the goal.")
    longest = max(length for length, _ in matches)
    best = [career for length, career in matches if length == longest]
    if len(best) != 1:
        choices = ", ".join(sorted(career.title for career in best))
        raise AmbiguousCareerGoal(
            f"Your goal matches more than one career ({choices}); name one role."
        )
    return best[0]


def resolve_career_goal(goal):
    try:
        return match_career_goal(goal)
    except AmbiguousCareerGoal:
        raise
    except UnsupportedCareerGoal:
        careers = db.session.scalars(
            select(CareerRole).where(CareerRole.is_active.is_(True))
        ).all()
        career_id = select_career_for_goal(goal, [
            {
                "career_id": career.id,
                "title": career.title,
                "description": career.description,
            }
            for career in careers
        ])
        career = next((role for role in careers if role.id == career_id), None)
        if career:
            return career
        supported = ", ".join(sorted(role.title for role in careers))
        raise UnsupportedCareerGoal(
            "I couldn't map that idea to one supported career. "
            f"Try describing a goal related to: {supported}."
        )


def create_learning_journey(
    profile: StudentProfile,
    goal: str,
    settings=None,
    career: CareerRole | None = None,
):
    """Create an analysis and RAG-planned path; the caller owns the transaction."""
    career = career or resolve_career_goal(goal)
    normalized_settings = normalize_settings(profile, settings or {})
    profile.career_goal = career.title
    profile.long_term_career_goal = goal
    profile.target_career_id = career.id
    scored = score_career(profile, career)
    analysis = persist_analysis(profile, career, scored)
    rag_plan = generate_rag_learning_plan(
        goal, career, analysis, normalized_settings
    )
    path = create_roadmap(profile, analysis, settings or {}, rag_plan=rag_plan)
    return career, analysis, path
