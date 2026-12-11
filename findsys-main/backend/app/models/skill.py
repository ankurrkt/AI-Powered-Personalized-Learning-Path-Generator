"""A skill and the learner's current self-assessed level."""

from ..extensions import db


class Skill(db.Model):
    __tablename__ = "skills"
    __table_args__ = (db.UniqueConstraint("student_id", "name", name="uq_student_skill_name"),)

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("student_profiles.id", ondelete="CASCADE"), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    category = db.Column(db.String(32), nullable=False, default="technical")
    level = db.Column(db.String(24), nullable=False, default="beginner")
    student = db.relationship("StudentProfile", back_populates="skills")
