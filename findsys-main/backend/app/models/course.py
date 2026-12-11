"""Reusable course curricula, learner enrollments, and staged exam attempts."""

from datetime import datetime, timezone

from ..extensions import db


def utcnow():
    return datetime.now(timezone.utc)


class CoursePlanCache(db.Model):
    __tablename__ = "course_plan_cache"

    id = db.Column(db.Integer, primary_key=True)
    cache_key = db.Column(db.String(64), nullable=False, unique=True, index=True)
    normalized_goal = db.Column(db.String(1200), nullable=False)
    embedding = db.Column(db.JSON, nullable=False)
    embedding_model = db.Column(db.String(160), nullable=False)
    title = db.Column(db.String(180), nullable=False)
    summary = db.Column(db.Text, nullable=False)
    destination = db.Column(db.String(300), nullable=False)
    stages = db.Column(db.JSON, nullable=False)
    youtube_available = db.Column(db.Boolean, nullable=False, default=False)
    resource_warnings = db.Column(db.JSON, nullable=False, default=list)
    syllabus_pdf = db.Column(db.LargeBinary, nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    enrollments = db.relationship(
        "CourseEnrollment", back_populates="course_plan", cascade="all, delete-orphan"
    )


class CourseEnrollment(db.Model):
    __tablename__ = "course_enrollments"
    __table_args__ = (
        db.Index("ix_course_enrollment_student_updated", "student_id", "updated_at"),
    )

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(
        db.Integer,
        db.ForeignKey("student_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    course_plan_id = db.Column(
        db.Integer,
        db.ForeignKey("course_plan_cache.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    goal = db.Column(db.String(1200), nullable=False)
    status = db.Column(db.String(24), nullable=False, default="active", index=True)
    current_stage = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    course_plan = db.relationship("CoursePlanCache", back_populates="enrollments")
    attempts = db.relationship(
        "CourseStageAttempt",
        back_populates="enrollment",
        cascade="all, delete-orphan",
        order_by="CourseStageAttempt.started_at",
    )


class CourseStageAttempt(db.Model):
    __tablename__ = "course_stage_attempts"
    __table_args__ = (
        db.Index(
            "ix_course_stage_attempt_enrollment_stage",
            "enrollment_id",
            "stage_index",
            "started_at",
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    enrollment_id = db.Column(
        db.Integer,
        db.ForeignKey("course_enrollments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    stage_index = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(24), nullable=False, default="in_progress", index=True)
    selected_answers = db.Column(db.JSON, nullable=False, default=dict)
    score_percent = db.Column(db.Float, nullable=True)
    passed = db.Column(db.Boolean, nullable=True)
    review = db.Column(db.JSON, nullable=True)
    started_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    submitted_at = db.Column(db.DateTime(timezone=True), nullable=True)

    enrollment = db.relationship("CourseEnrollment", back_populates="attempts")
