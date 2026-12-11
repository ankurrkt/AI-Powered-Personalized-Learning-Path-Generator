"""Persisted career catalog and editable requirement mappings."""

from datetime import datetime, timezone

from ..extensions import db


class CareerRole(db.Model):
    __tablename__ = "career_roles"

    id = db.Column(db.String(64), primary_key=True)
    title = db.Column(db.String(120), nullable=False, unique=True)
    description = db.Column(db.Text, nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    requirements = db.relationship("CareerRequirement", back_populates="career", cascade="all, delete-orphan", order_by="CareerRequirement.skill_name")
    analyses = db.relationship("SkillGapAnalysis", back_populates="career")


class CareerRequirement(db.Model):
    __tablename__ = "career_requirements"
    __table_args__ = (db.UniqueConstraint("career_id", "skill_key", name="uq_career_requirement_skill"),)

    id = db.Column(db.Integer, primary_key=True)
    career_id = db.Column(db.String(64), db.ForeignKey("career_roles.id", ondelete="CASCADE"), nullable=False, index=True)
    skill_key = db.Column(db.String(80), nullable=False, index=True)
    skill_name = db.Column(db.String(120), nullable=False)
    category = db.Column(db.String(24), nullable=False)
    target_score = db.Column(db.Float, nullable=False)
    importance_weight = db.Column(db.Float, nullable=False)
    recommended_priority = db.Column(db.String(16), nullable=False)
    rationale = db.Column(db.Text, nullable=False)
    dependencies = db.Column(db.JSON, nullable=False, default=list)

    career = db.relationship("CareerRole", back_populates="requirements")


