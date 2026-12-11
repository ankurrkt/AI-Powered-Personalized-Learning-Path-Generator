"""Idempotently seed and refresh the curated career-requirement catalog."""

from sqlalchemy import select

from ..extensions import db
from ..models.career import CareerRequirement, CareerRole
from .career_catalog import CAREERS


def seed_career_catalog() -> None:
    for spec in CAREERS:
        career = db.session.get(CareerRole, spec.career_id)
        if career is None:
            career = CareerRole(id=spec.career_id, title=spec.title, description=spec.description)
            db.session.add(career)
        else:
            career.title = spec.title
            career.description = spec.description
            career.is_active = True
        db.session.flush()

        existing = {
            row.skill_key: row
            for row in db.session.scalars(select(CareerRequirement).where(CareerRequirement.career_id == spec.career_id))
        }
        for requirement in spec.requirements:
            row = existing.get(requirement.skill_key)
            if row is None:
                row = CareerRequirement(career_id=spec.career_id, skill_key=requirement.skill_key)
                db.session.add(row)
            row.skill_name = requirement.skill_name
            row.category = requirement.category
            row.target_score = requirement.target_score
            row.importance_weight = requirement.importance_weight
            row.recommended_priority = requirement.recommended_priority
            row.rationale = requirement.rationale
            row.dependencies = list(requirement.dependencies)
    db.session.commit()
