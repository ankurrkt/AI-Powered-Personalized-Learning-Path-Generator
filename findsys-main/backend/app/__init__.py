"""Flask application factory."""

from flask import Flask, request
from flask_cors import CORS

from config import Config
from .extensions import db


def create_app(config_overrides: dict | None = None) -> Flask:
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(Config)
    if config_overrides:
        app.config.update(config_overrides)
    Config.ensure_instance_folder(app)

    db.init_app(app)
    CORS(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}}, supports_credentials=True)

    from . import models  # noqa: F401 — registers models with SQLAlchemy metadata
    from .routes import api

    app.register_blueprint(api, url_prefix="/api")

    @app.after_request
    def prevent_private_api_caching(response):
        if request.path.startswith(("/api/auth/", "/api/profile", "/api/assessments/", "/api/skill-gap/", "/api/roadmaps", "/api/resources/", "/api/admin/", "/api/courses/")):
            response.headers["Cache-Control"] = "no-store"
        return response

    with app.app_context():
        db.create_all()
        from .migrations import migrate_legacy_schema

        migrate_legacy_schema()
        from .assessments.seed import seed_question_bank

        seed_question_bank()
        from .skill_gap.seed import seed_career_catalog

        seed_career_catalog()
        from .rag.service import initialize_search_index

        initialize_search_index()

    return app
