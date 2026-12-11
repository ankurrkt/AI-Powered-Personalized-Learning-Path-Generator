"""Persisted, owner-scoped skill-gap analysis snapshots."""

from datetime import datetime, timezone

from ..extensions import db


class SkillGapAnalysis(db.Model):
    __tablename__ = "skill_gap_analyses"
    __table_args__ = (db.Index("ix_gap_analysis_student_created", "student_id", "created_at"),)

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    career_id = db.Column(db.String(64), db.ForeignKey("career_roles.id", ondelete="RESTRICT"), nullable=False, index=True)
    career_title_snapshot = db.Column(db.String(120), nullable=False)
    coverage_score = db.Column(db.Float, nullable=True)
    assessment_coverage = db.Column(db.Float, nullable=False)
    assessed_requirement_count = db.Column(db.Integer, nullable=False)
    total_requirement_count = db.Column(db.Integer, nullable=False)
    total_requirement_weight = db.Column(db.Float, nullable=False)
    assessed_requirement_weight = db.Column(db.Float, nullable=False)
    evidence_snapshot = db.Column(db.JSON, nullable=False, default=dict)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    student = db.relationship("StudentProfile", back_populates="skill_gap_analyses")
    career = db.relationship("CareerRole", back_populates="analyses")
    results = db.relationship("SkillGapResult", back_populates="analysis", cascade="all, delete-orphan", order_by="SkillGapResult.priority_rank")


class SkillGapResult(db.Model):
    __tablename__ = "skill_gap_results"
    __table_args__ = (db.UniqueConstraint("analysis_id", "skill_key", name="uq_analysis_skill_gap"),)

    id = db.Column(db.Integer, primary_key=True)
    analysis_id = db.Column(db.Integer, db.ForeignKey("skill_gap_analyses.id", ondelete="CASCADE"), nullable=False, index=True)
    requirement_id = db.Column(db.Integer, db.ForeignKey("career_requirements.id", ondelete="SET NULL"), nullable=True)
    skill_key = db.Column(db.String(80), nullable=False)
    skill_name = db.Column(db.String(120), nullable=False)
    category = db.Column(db.String(24), nullable=False)
    current_score = db.Column(db.Float, nullable=True)
    target_score = db.Column(db.Float, nullable=False)
    gap = db.Column(db.Float, nullable=True)
    importance_weight = db.Column(db.Float, nullable=False)
    weighted_gap = db.Column(db.Float, nullable=True)
    priority_score = db.Column(db.Float, nullable=False)
    priority_class = db.Column(db.String(32), nullable=False)
    priority_rank = db.Column(db.Integer, nullable=False)
    assessment_status = db.Column(db.String(32), nullable=False)
    assessment_confidence = db.Column(db.Float, nullable=True)
    assessment_proficiency = db.Column(db.String(24), nullable=True)
    self_reported_level = db.Column(db.String(24), nullable=True)
    assessment_attempt_id = db.Column(db.Integer, db.ForeignKey("assessment_attempts.id", ondelete="SET NULL"), nullable=True)
    assessment_accuracy = db.Column(db.Float, nullable=True)
    score_change = db.Column(db.Float, nullable=True)
    is_foundational = db.Column(db.Boolean, nullable=False, default=False)
    dependencies = db.Column(db.JSON, nullable=False, default=list)
    dependent_skills = db.Column(db.JSON, nullable=False, default=list)
    topic_performance = db.Column(db.JSON, nullable=False, default=list)
    recommended_priority = db.Column(db.String(16), nullable=False)
    rationale = db.Column(db.Text, nullable=False)
    priority_explanation = db.Column(db.Text, nullable=False)
    explanation = db.Column(db.Text, nullable=False)
    next_action = db.Column(db.Text, nullable=False)

    analysis = db.relationship("SkillGapAnalysis", back_populates="results")
    requirement = db.relationship("CareerRequirement")
    assessment_attempt = db.relationship("AssessmentAttempt")
