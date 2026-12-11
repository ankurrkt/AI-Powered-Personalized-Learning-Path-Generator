"""Student preferences and learning context."""

from datetime import datetime, timezone

from ..extensions import db


class StudentProfile(db.Model):
    __tablename__ = "student_profiles"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id", ondelete="CASCADE"), nullable=True, unique=True, index=True)
    display_name = db.Column(db.String(120), nullable=False)
    age = db.Column(db.Integer, nullable=True)
    country = db.Column(db.String(100), nullable=True)
    education_level = db.Column(db.String(80), nullable=True)
    college = db.Column(db.String(160), nullable=True)
    degree = db.Column(db.String(120), nullable=True)
    branch = db.Column(db.String(160), nullable=True)
    current_academic_year = db.Column(db.String(24), nullable=True)
    graduation_year = db.Column(db.Integer, nullable=True)
    interests = db.Column(db.JSON, nullable=False, default=list)
    career_goal = db.Column(db.String(160), nullable=True)
    long_term_career_goal = db.Column(db.Text, nullable=True)
    target_companies = db.Column(db.JSON, nullable=False, default=list)
    available_hours_per_day = db.Column(db.Float, nullable=True)
    preferred_learning_style = db.Column(db.String(40), nullable=True)
    preferred_learning_duration = db.Column(db.String(40), nullable=True)
    weekly_availability = db.Column(db.JSON, nullable=False, default=list)
    target_career_id = db.Column(db.String(64), db.ForeignKey("career_roles.id", ondelete="SET NULL"), nullable=True, index=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    user = db.relationship("User", back_populates="profile")
    skills = db.relationship("Skill", back_populates="student", cascade="all, delete-orphan")
    learning_paths = db.relationship("LearningPath", back_populates="student", cascade="all, delete-orphan")
    assessment_attempts = db.relationship("AssessmentAttempt", back_populates="student", cascade="all, delete-orphan")
    target_career = db.relationship("CareerRole", foreign_keys=[target_career_id])
    skill_gap_analyses = db.relationship("SkillGapAnalysis", back_populates="student", cascade="all, delete-orphan")
