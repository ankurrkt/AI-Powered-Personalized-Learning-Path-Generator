"""Curated questions, protected attempts, responses, and skill history."""

from datetime import datetime, timezone

from ..extensions import db


class AssessmentQuestion(db.Model):
    __tablename__ = "assessment_questions"
    __table_args__ = (
        db.Index("ix_question_skill_difficulty", "skill_key", "difficulty"),
    )

    id = db.Column(db.String(80), primary_key=True)
    skill_key = db.Column(db.String(64), nullable=False, index=True)
    skill_name = db.Column(db.String(120), nullable=False)
    category = db.Column(db.String(80), nullable=False)
    topic = db.Column(db.String(120), nullable=False, index=True)
    difficulty = db.Column(db.String(16), nullable=False, index=True)
    question_type = db.Column(db.String(32), nullable=False)
    prompt = db.Column(db.Text, nullable=False)
    options = db.Column(db.JSON, nullable=False)
    correct_answer = db.Column(db.String(1), nullable=False)
    explanation = db.Column(db.Text, nullable=False)
    marks = db.Column(db.Integer, nullable=False, default=1)
    concept = db.Column(db.String(180), nullable=False)
    source = db.Column(db.String(24), nullable=False, default="curated")


class AssessmentAttempt(db.Model):
    __tablename__ = "assessment_attempts"
    __table_args__ = (
        db.Index("ix_attempt_student_started", "student_id", "started_at"),
        db.Index("ix_attempt_student_skill", "student_id", "skill_key"),
    )

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    skill_key = db.Column(db.String(64), nullable=False, index=True)
    skill_name = db.Column(db.String(120), nullable=False)
    category = db.Column(db.String(80), nullable=False)
    status = db.Column(db.String(20), nullable=False, default="in_progress", index=True)
    is_practice = db.Column(db.Boolean, nullable=False, default=False, server_default=db.false())
    current_difficulty = db.Column(db.String(16), nullable=False, default="beginner")
    target_question_count = db.Column(db.Integer, nullable=False, default=15)
    duration_seconds = db.Column(db.Integer, nullable=False)
    started_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    expires_at = db.Column(db.DateTime(timezone=True), nullable=False)
    submitted_at = db.Column(db.DateTime(timezone=True), nullable=True)

    student = db.relationship("StudentProfile", back_populates="assessment_attempts")
    answers = db.relationship(
        "AssessmentAnswer", back_populates="attempt",
        cascade="all, delete-orphan", order_by="AssessmentAnswer.served_order",
    )
    result = db.relationship("AssessmentResult", back_populates="attempt", uselist=False, cascade="all, delete-orphan")


class AssessmentAnswer(db.Model):
    __tablename__ = "assessment_answers"
    __table_args__ = (
        db.UniqueConstraint("attempt_id", "question_id", name="uq_attempt_question"),
        db.UniqueConstraint("attempt_id", "served_order", name="uq_attempt_question_order"),
        db.Index("ix_assessment_answer_question", "question_id"),
    )

    id = db.Column(db.Integer, primary_key=True)
    attempt_id = db.Column(db.Integer, db.ForeignKey("assessment_attempts.id", ondelete="CASCADE"), nullable=False, index=True)
    question_id = db.Column(db.String(80), db.ForeignKey("assessment_questions.id", ondelete="RESTRICT"), nullable=False)
    served_order = db.Column(db.Integer, nullable=False)
    selected_answer = db.Column(db.String(1), nullable=True)
    is_correct = db.Column(db.Boolean, nullable=True)
    awarded_marks = db.Column(db.Integer, nullable=True)
    answered_at = db.Column(db.DateTime(timezone=True), nullable=True)

    attempt = db.relationship("AssessmentAttempt", back_populates="answers")
    question = db.relationship("AssessmentQuestion")


class AssessmentResult(db.Model):
    __tablename__ = "assessment_results"

    id = db.Column(db.Integer, primary_key=True)
    attempt_id = db.Column(db.Integer, db.ForeignKey("assessment_attempts.id", ondelete="CASCADE"), nullable=False, unique=True, index=True)
    total_marks = db.Column(db.Integer, nullable=False)
    awarded_marks = db.Column(db.Integer, nullable=False)
    correct_count = db.Column(db.Integer, nullable=False)
    incorrect_count = db.Column(db.Integer, nullable=False)
    accuracy = db.Column(db.Float, nullable=False)
    proficiency = db.Column(db.String(24), nullable=False)
    thresholds = db.Column(db.JSON, nullable=False)
    time_expired = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    attempt = db.relationship("AssessmentAttempt", back_populates="result")
    topic_performance = db.relationship("AssessmentTopicPerformance", back_populates="result", cascade="all, delete-orphan", order_by="AssessmentTopicPerformance.topic")


class AssessmentTopicPerformance(db.Model):
    __tablename__ = "assessment_topic_performance"
    __table_args__ = (
        db.UniqueConstraint("result_id", "topic", name="uq_result_topic"),
    )

    id = db.Column(db.Integer, primary_key=True)
    result_id = db.Column(db.Integer, db.ForeignKey("assessment_results.id", ondelete="CASCADE"), nullable=False, index=True)
    topic = db.Column(db.String(120), nullable=False)
    question_count = db.Column(db.Integer, nullable=False)
    correct_count = db.Column(db.Integer, nullable=False)
    total_marks = db.Column(db.Integer, nullable=False)
    awarded_marks = db.Column(db.Integer, nullable=False)
    accuracy = db.Column(db.Float, nullable=False)

    result = db.relationship("AssessmentResult", back_populates="topic_performance")


class SkillProficiencyHistory(db.Model):
    __tablename__ = "skill_proficiency_history"
    __table_args__ = (
        db.UniqueConstraint("result_id", name="uq_proficiency_history_result"),
        db.Index("ix_skill_history_student_skill", "student_id", "skill_key"),
    )

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    result_id = db.Column(db.Integer, db.ForeignKey("assessment_results.id", ondelete="CASCADE"), nullable=False)
    skill_key = db.Column(db.String(64), nullable=False, index=True)
    proficiency = db.Column(db.String(24), nullable=False)
    accuracy = db.Column(db.Float, nullable=False)
    assessed_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    result = db.relationship("AssessmentResult")
