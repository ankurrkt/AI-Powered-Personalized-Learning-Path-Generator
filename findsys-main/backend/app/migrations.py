"""Idempotent additive SQLite migrations for existing project schemas."""

from sqlalchemy import inspect, text

from .extensions import db


def migrate_legacy_schema() -> None:
    inspector = inspect(db.engine)
    user_columns = {column["name"] for column in inspector.get_columns("users")}
    profile_columns = {column["name"] for column in inspector.get_columns("student_profiles")}
    profile_additions = {
        "user_id": "INTEGER REFERENCES users(id) ON DELETE CASCADE",
        "age": "INTEGER",
        "country": "VARCHAR(100)",
        "college": "VARCHAR(160)",
        "degree": "VARCHAR(120)",
        "branch": "VARCHAR(160)",
        "current_academic_year": "VARCHAR(24)",
        "graduation_year": "INTEGER",
        "long_term_career_goal": "TEXT",
        "target_companies": "JSON NOT NULL DEFAULT '[]'",
        "preferred_learning_style": "VARCHAR(40)",
        "preferred_learning_duration": "VARCHAR(40)",
        "weekly_availability": "JSON NOT NULL DEFAULT '[]'",
    }
    with db.engine.begin() as connection:
        if "is_admin" not in user_columns:
            connection.execute(text(
                "ALTER TABLE users ADD COLUMN is_admin BOOLEAN NOT NULL DEFAULT FALSE"
            ))

        for name, column_type in profile_additions.items():
            if name not in profile_columns:
                connection.execute(text(f"ALTER TABLE student_profiles ADD COLUMN {name} {column_type}"))
        connection.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_student_profiles_user_id "
            "ON student_profiles(user_id)"
        ))

        skill_columns = {column["name"] for column in inspector.get_columns("skills")}
        if "category" not in skill_columns:
            connection.execute(text(
                "ALTER TABLE skills ADD COLUMN category VARCHAR(32) NOT NULL DEFAULT 'technical'"
            ))

        career_columns = {column["name"] for column in inspect(db.engine).get_columns("student_profiles")}
        if "target_career_id" not in career_columns:
            connection.execute(text(
                "ALTER TABLE student_profiles ADD COLUMN target_career_id VARCHAR(64) "
                "REFERENCES career_roles(id) ON DELETE SET NULL"
            ))
        connection.execute(text(
            "CREATE INDEX IF NOT EXISTS ix_student_profiles_target_career_id "
            "ON student_profiles(target_career_id)"
        ))

        path_columns = {column["name"] for column in inspect(db.engine).get_columns("learning_paths")}
        path_additions = {
            "career_id": "VARCHAR(64)", "source_analysis_id": "INTEGER REFERENCES skill_gap_analyses(id) ON DELETE SET NULL",
            "target_duration_weeks": "INTEGER NOT NULL DEFAULT 12", "estimated_duration_weeks": "FLOAT NOT NULL DEFAULT 0",
            "available_hours_per_day": "FLOAT NOT NULL DEFAULT 1", "available_hours_per_week": "FLOAT NOT NULL DEFAULT 5",
            "days_per_week": "INTEGER NOT NULL DEFAULT 5", "estimated_hours": "FLOAT NOT NULL DEFAULT 0",
            "duration_feasible": "BOOLEAN NOT NULL DEFAULT 1", "settings_snapshot": "JSON NOT NULL DEFAULT '{}'",
            "starting_profile_snapshot": "JSON NOT NULL DEFAULT '{}'", "target_profile_snapshot": "JSON NOT NULL DEFAULT '{}'",
            "generation_metadata": "JSON NOT NULL DEFAULT '{}'", "updated_at": "DATETIME",
        }
        for name, column_type in path_additions.items():
            if name not in path_columns:
                connection.execute(text(f"ALTER TABLE learning_paths ADD COLUMN {name} {column_type}"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_learning_paths_career_id ON learning_paths(career_id)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_learning_paths_source_analysis_id ON learning_paths(source_analysis_id)"))

        item_columns = {column["name"] for column in inspect(db.engine).get_columns("learning_path_items")}
        item_additions = {
            "phase_id": "INTEGER REFERENCES learning_path_phases(id) ON DELETE SET NULL", "skill_key": "VARCHAR(80)",
            "category": "VARCHAR(24)", "item_type": "VARCHAR(24) NOT NULL DEFAULT 'learning'", "position": "INTEGER NOT NULL DEFAULT 0",
            "estimated_hours": "FLOAT", "current_score": "FLOAT", "target_score": "FLOAT", "skill_gap": "FLOAT",
            "importance_weight": "FLOAT", "priority_score": "FLOAT", "priority_class": "VARCHAR(32)",
            "assessment_status": "VARCHAR(32)", "status": "VARCHAR(24) NOT NULL DEFAULT 'not_started'",
            "progress_percent": "INTEGER NOT NULL DEFAULT 0", "rationale": "TEXT NOT NULL DEFAULT ''",
            "prerequisites": "JSON NOT NULL DEFAULT '[]'", "snapshot": "JSON NOT NULL DEFAULT '{}'",
            "started_at": "DATETIME", "completed_at": "DATETIME",
        }
        for name, column_type in item_additions.items():
            if name not in item_columns:
                connection.execute(text(f"ALTER TABLE learning_path_items ADD COLUMN {name} {column_type}"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_learning_path_items_phase_id ON learning_path_items(phase_id)"))

        attempt_columns = {column["name"] for column in inspect(db.engine).get_columns("assessment_attempts")}
        if "is_practice" not in attempt_columns:
            connection.execute(text(
                "ALTER TABLE assessment_attempts ADD COLUMN is_practice BOOLEAN NOT NULL DEFAULT FALSE"
            ))

        if "course_plan_cache" in inspect(db.engine).get_table_names():
            course_columns = {
                column["name"]
                for column in inspect(db.engine).get_columns("course_plan_cache")
            }
            course_additions = {
                "youtube_available": "BOOLEAN NOT NULL DEFAULT FALSE",
                "resource_warnings": "JSON NOT NULL DEFAULT '[]'",
            }
            for name, column_type in course_additions.items():
                if name not in course_columns:
                    connection.execute(
                        text(f"ALTER TABLE course_plan_cache ADD COLUMN {name} {column_type}")
                    )
