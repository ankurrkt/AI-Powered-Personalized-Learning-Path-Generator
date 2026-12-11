"""Immutable roadmap snapshots, ordered modules, activities, and progress."""

from datetime import datetime, timezone

from ..extensions import db


def utcnow():
    return datetime.now(timezone.utc)


class LearningPath(db.Model):
    __tablename__ = "learning_paths"
    __table_args__ = (db.Index("ix_learning_path_student_created", "student_id", "created_at"),)

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    title = db.Column(db.String(160), nullable=False)
    career_goal = db.Column(db.String(160), nullable=True)
    career_id = db.Column(db.String(64), nullable=True, index=True)
    source_analysis_id = db.Column(db.Integer, db.ForeignKey("skill_gap_analyses.id", ondelete="SET NULL"), nullable=True, index=True)
    duration_weeks = db.Column(db.Integer, nullable=True)
    target_duration_weeks = db.Column(db.Integer, nullable=False, default=12)
    estimated_duration_weeks = db.Column(db.Float, nullable=False, default=0)
    available_hours_per_day = db.Column(db.Float, nullable=False, default=1)
    available_hours_per_week = db.Column(db.Float, nullable=False, default=5)
    days_per_week = db.Column(db.Integer, nullable=False, default=5)
    estimated_hours = db.Column(db.Float, nullable=False, default=0)
    duration_feasible = db.Column(db.Boolean, nullable=False, default=True)
    status = db.Column(db.String(24), nullable=False, default="active", index=True)
    settings_snapshot = db.Column(db.JSON, nullable=False, default=dict)
    starting_profile_snapshot = db.Column(db.JSON, nullable=False, default=dict)
    target_profile_snapshot = db.Column(db.JSON, nullable=False, default=dict)
    generation_metadata = db.Column(db.JSON, nullable=False, default=dict)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    student = db.relationship("StudentProfile", back_populates="learning_paths")
    source_analysis = db.relationship("SkillGapAnalysis")
    phases = db.relationship("LearningPathPhase", back_populates="learning_path", cascade="all, delete-orphan", order_by="LearningPathPhase.position")
    items = db.relationship("LearningPathItem", back_populates="learning_path", cascade="all, delete-orphan", order_by="LearningPathItem.position")
    progress_events = db.relationship("LearningPathProgress", back_populates="learning_path", cascade="all, delete-orphan", order_by="LearningPathProgress.created_at")


class LearningPathPhase(db.Model):
    __tablename__ = "learning_path_phases"
    __table_args__ = (db.UniqueConstraint("learning_path_id", "position", name="uq_path_phase_position"),)

    id = db.Column(db.Integer, primary_key=True)
    learning_path_id = db.Column(db.Integer, db.ForeignKey("learning_paths.id", ondelete="CASCADE"), nullable=False, index=True)
    title = db.Column(db.String(160), nullable=False)
    summary = db.Column(db.Text, nullable=False)
    position = db.Column(db.Integer, nullable=False)
    estimated_hours = db.Column(db.Float, nullable=False, default=0)
    estimated_weeks = db.Column(db.Float, nullable=False, default=0)

    learning_path = db.relationship("LearningPath", back_populates="phases")
    items = db.relationship("LearningPathItem", back_populates="phase", order_by="LearningPathItem.position")


class LearningPathItem(db.Model):
    __tablename__ = "learning_path_items"
    __table_args__ = (
        db.UniqueConstraint("learning_path_id", "position", name="uq_path_item_position"),
        db.Index("ix_path_item_path_phase", "learning_path_id", "phase_id"),
    )

    id = db.Column(db.Integer, primary_key=True)
    learning_path_id = db.Column(db.Integer, db.ForeignKey("learning_paths.id", ondelete="CASCADE"), nullable=False, index=True)
    phase_id = db.Column(db.Integer, db.ForeignKey("learning_path_phases.id", ondelete="SET NULL"), nullable=True, index=True)
    title = db.Column(db.String(160), nullable=False)
    target_skill = db.Column(db.String(120), nullable=True)
    skill_key = db.Column(db.String(80), nullable=True, index=True)
    category = db.Column(db.String(24), nullable=True)
    item_type = db.Column(db.String(24), nullable=False, default="learning")
    position = db.Column(db.Integer, nullable=False)
    estimated_hours = db.Column(db.Float, nullable=True)
    current_score = db.Column(db.Float, nullable=True)
    target_score = db.Column(db.Float, nullable=True)
    skill_gap = db.Column(db.Float, nullable=True)
    importance_weight = db.Column(db.Float, nullable=True)
    priority_score = db.Column(db.Float, nullable=True)
    priority_class = db.Column(db.String(32), nullable=True)
    assessment_status = db.Column(db.String(32), nullable=True)
    status = db.Column(db.String(24), nullable=False, default="not_started")
    progress_percent = db.Column(db.Integer, nullable=False, default=0)
    rationale = db.Column(db.Text, nullable=False, default="")
    prerequisites = db.Column(db.JSON, nullable=False, default=list)
    snapshot = db.Column(db.JSON, nullable=False, default=dict)
    started_at = db.Column(db.DateTime(timezone=True), nullable=True)
    completed_at = db.Column(db.DateTime(timezone=True), nullable=True)

    learning_path = db.relationship("LearningPath", back_populates="items")
    phase = db.relationship("LearningPathPhase", back_populates="items")
    objectives = db.relationship("LearningPathObjective", back_populates="item", cascade="all, delete-orphan", order_by="LearningPathObjective.position")
    exercises = db.relationship("LearningPathExercise", back_populates="item", cascade="all, delete-orphan", order_by="LearningPathExercise.position")
    checkpoints = db.relationship("LearningPathCheckpoint", back_populates="item", cascade="all, delete-orphan", order_by="LearningPathCheckpoint.position")
    progress_events = db.relationship("LearningPathProgress", back_populates="item", cascade="all, delete-orphan", order_by="LearningPathProgress.created_at")


class LearningPathObjective(db.Model):
    __tablename__ = "learning_path_objectives"
    __table_args__ = (db.UniqueConstraint("item_id", "position", name="uq_path_objective_position"),)

    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey("learning_path_items.id", ondelete="CASCADE"), nullable=False, index=True)
    statement = db.Column(db.Text, nullable=False)
    position = db.Column(db.Integer, nullable=False)
    topic = db.Column(db.String(160), nullable=True)
    estimated_hours = db.Column(db.Float, nullable=False, default=0)

    item = db.relationship("LearningPathItem", back_populates="objectives")


class LearningPathExercise(db.Model):
    __tablename__ = "learning_path_exercises"
    __table_args__ = (db.UniqueConstraint("item_id", "position", name="uq_path_exercise_position"),)

    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey("learning_path_items.id", ondelete="CASCADE"), nullable=False, index=True)
    title = db.Column(db.String(180), nullable=False)
    exercise_type = db.Column(db.String(24), nullable=False, default="practice")
    instructions = db.Column(db.Text, nullable=False)
    expected_output = db.Column(db.Text, nullable=False)
    estimated_hours = db.Column(db.Float, nullable=False, default=0)
    position = db.Column(db.Integer, nullable=False)

    item = db.relationship("LearningPathItem", back_populates="exercises")


class LearningPathCheckpoint(db.Model):
    __tablename__ = "learning_path_checkpoints"
    __table_args__ = (db.UniqueConstraint("item_id", "position", name="uq_path_checkpoint_position"),)

    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey("learning_path_items.id", ondelete="CASCADE"), nullable=False, index=True)
    title = db.Column(db.String(160), nullable=False)
    completion_criteria = db.Column(db.Text, nullable=False)
    checkpoint_type = db.Column(db.String(24), nullable=False, default="reflection")
    target_score = db.Column(db.Float, nullable=True)
    required = db.Column(db.Boolean, nullable=False, default=True)
    position = db.Column(db.Integer, nullable=False)
    completed_at = db.Column(db.DateTime(timezone=True), nullable=True)

    item = db.relationship("LearningPathItem", back_populates="checkpoints")


class LearningPathProgress(db.Model):
    __tablename__ = "learning_path_progress"

    id = db.Column(db.Integer, primary_key=True)
    learning_path_id = db.Column(db.Integer, db.ForeignKey("learning_paths.id", ondelete="CASCADE"), nullable=False, index=True)
    item_id = db.Column(db.Integer, db.ForeignKey("learning_path_items.id", ondelete="CASCADE"), nullable=False, index=True)
    previous_percent = db.Column(db.Integer, nullable=False)
    progress_percent = db.Column(db.Integer, nullable=False)
    status = db.Column(db.String(24), nullable=False)
    note = db.Column(db.String(500), nullable=True)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)

    learning_path = db.relationship("LearningPath", back_populates="progress_events")
    item = db.relationship("LearningPathItem", back_populates="progress_events")
