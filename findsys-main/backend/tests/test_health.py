"""Smoke tests for service readiness and initial database schema."""

import unittest

from app import create_app
from app.extensions import db


class HealthEndpointTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app({
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "CORS_ORIGINS": ["http://localhost:5173"],
        })
        self.context = self.app.app_context()
        self.context.push()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    def test_health_reports_database_ready(self):
        response = self.client.get("/api/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {
            "status": "ok",
            "service": "sih-learning-api",
            "database": "ok",
        })

    def test_initial_schema_contains_core_tables(self):
        tables = set(db.inspect(db.engine).get_table_names())

        self.assertTrue({
            "student_profiles", "skills", "learning_paths", "learning_path_items"
        }.issubset(tables))


if __name__ == "__main__":
    unittest.main()
