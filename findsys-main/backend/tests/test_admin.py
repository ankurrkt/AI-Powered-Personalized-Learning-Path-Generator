"""Administrator authorization and learner reporting tests."""

import unittest
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app import create_app
from app.assessments.question_bank import bank_records
from app.extensions import db
from app.models.assessment import AssessmentAnswer, AssessmentAttempt, AssessmentQuestion, AssessmentResult
from app.models.auth import AuthSession, User
from app.models.student_profile import StudentProfile
from create_admin import reset_password
from werkzeug.security import check_password_hash


class AdminTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app({
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "CORS_ORIGINS": ["http://localhost:5173"],
            "SESSION_COOKIE_SECURE": False,
        })
        self.context = self.app.app_context()
        self.context.push()
        self.admin_client = self.app.test_client()
        response = self.admin_client.post("/api/auth/register", json={
            "full_name": "Portal Admin",
            "email": "admin@example.edu",
            "password": "correct-horse-42",
        })
        self.assertEqual(response.status_code, 201)
        user = db.session.scalar(db.select(User).where(User.email == "admin@example.edu"))
        user.is_admin = True
        db.session.commit()
        self.assertTrue(self.admin_client.get("/api/auth/session").get_json()["user"]["is_admin"])

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    def test_admin_endpoints_require_login_and_admin_role(self):
        anonymous = self.app.test_client()
        self.assertEqual(anonymous.get("/api/admin/overview").status_code, 401)

        student = self.app.test_client()
        response = student.post("/api/auth/register", json={
            "full_name": "Regular Student",
            "email": "student@example.edu",
            "password": "correct-horse-42",
        })
        self.assertEqual(response.status_code, 201)
        self.assertFalse(response.get_json()["user"]["is_admin"])
        self.assertEqual(student.get("/api/admin/learners").status_code, 403)

    def test_admin_can_view_account_summaries_and_learning_records_only(self):
        student = self.app.test_client()
        registered = student.post("/api/auth/register", json={
            "full_name": "Learning Student",
            "email": "student@example.edu",
            "password": "correct-horse-42",
        })
        self.assertEqual(registered.status_code, 201)
        learner_id = registered.get_json()["user"]["id"]
        learner_profile = db.session.scalar(
            select(StudentProfile).where(StudentProfile.user_id == learner_id)
        )
        question = db.session.get(AssessmentQuestion, bank_records()[0]["id"])
        now = datetime.now(timezone.utc)
        attempt = AssessmentAttempt(
            student=learner_profile,
            skill_key=question.skill_key,
            skill_name=question.skill_name,
            category=question.category,
            status="submitted",
            duration_seconds=1200,
            started_at=now,
            expires_at=now + timedelta(minutes=20),
            submitted_at=now,
        )
        attempt.answers.append(AssessmentAnswer(
            question=question,
            served_order=0,
            selected_answer=question.correct_answer,
            is_correct=True,
            awarded_marks=1,
        ))
        attempt.result = AssessmentResult(
            total_marks=1,
            awarded_marks=1,
            correct_count=1,
            incorrect_count=0,
            accuracy=100,
            proficiency="advanced",
            thresholds={"advanced": 85},
        )
        db.session.add(attempt)
        db.session.commit()

        listing = self.admin_client.get("/api/admin/learners")
        self.assertEqual(listing.status_code, 200, listing.get_json())
        body = listing.get_json()
        self.assertEqual(body["total"], 2)
        learner = next(row for row in body["learners"] if row["id"] == learner_id)
        self.assertEqual(learner["full_name"], "Learning Student")
        self.assertEqual(learner["assessment_attempts"], 1)
        self.assertEqual(learner["mean_baseline_accuracy"], 100)

        detail_response = self.admin_client.get(f"/api/admin/learners/{learner_id}")
        self.assertEqual(detail_response.status_code, 200, detail_response.get_json())
        detail = detail_response.get_json()["learner"]
        self.assertEqual(detail["email"], "student@example.edu")
        self.assertEqual(detail["assessments"][0]["accuracy"], 100)
        self.assertNotIn("answers", detail["assessments"][0])
        self.assertNotIn("selected_answer", detail["assessments"][0])
        self.assertNotIn("password_hash", detail)
        self.assertNotIn("age", detail)

        overview = self.admin_client.get("/api/admin/overview")
        self.assertEqual(overview.status_code, 200, overview.get_json())
        self.assertEqual(overview.get_json()["counts"]["accounts"], 2)

    def test_admin_pagination_is_bounded_and_invalid_ids_are_not_found(self):
        self.assertEqual(
            self.admin_client.get("/api/admin/learners?limit=101").status_code,
            400,
        )
        self.assertEqual(
            self.admin_client.get("/api/admin/learners?offset=-1").status_code,
            400,
        )
        self.assertEqual(
            self.admin_client.get("/api/admin/learners/999").status_code,
            404,
        )

    def test_password_reset_hashes_new_password_and_revokes_sessions(self):
        user = db.session.scalar(select(User).where(User.email == "admin@example.edu"))
        self.assertGreater(db.session.query(AuthSession).filter_by(user_id=user.id).count(), 0)

        reset_password(user, "fresh-password-123")
        db.session.commit()

        self.assertTrue(check_password_hash(user.password_hash, "fresh-password-123"))
        self.assertEqual(db.session.query(AuthSession).filter_by(user_id=user.id).count(), 0)


if __name__ == "__main__":
    unittest.main()
