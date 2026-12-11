"""Insert missing curated questions without rewriting historical bank rows."""

from sqlalchemy import select

from ..extensions import db
from ..models.assessment import AssessmentQuestion
from .question_bank import bank_records


def seed_question_bank() -> int:
    existing = set(db.session.scalars(select(AssessmentQuestion.id)))
    added = 0
    for record in bank_records():
        if record["id"] in existing:
            continue
        db.session.add(AssessmentQuestion(**record))
        existing.add(record["id"])
        added += 1
    if added:
        db.session.commit()
    return added
