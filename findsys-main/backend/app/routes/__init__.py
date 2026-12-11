"""API route registration."""

from flask import Blueprint

from .health import health_bp
from .auth import auth_bp
from .profile import profile_bp
from .assessments import assessments_bp
from .careers import careers_bp
from .skill_gap import skill_gap_bp
from .roadmaps import roadmaps_bp
from .resources import resources_bp
from .admin import admin_bp
from .courses import courses_bp

api = Blueprint("api", __name__)
api.register_blueprint(health_bp)
api.register_blueprint(auth_bp, url_prefix="/auth")
api.register_blueprint(profile_bp, url_prefix="/profile")
api.register_blueprint(assessments_bp, url_prefix="/assessments")
api.register_blueprint(careers_bp, url_prefix="/careers")
api.register_blueprint(skill_gap_bp, url_prefix="/skill-gap")
api.register_blueprint(roadmaps_bp, url_prefix="/roadmaps")
api.register_blueprint(resources_bp, url_prefix="/resources")
api.register_blueprint(admin_bp, url_prefix="/admin")
api.register_blueprint(courses_bp, url_prefix="/courses")
