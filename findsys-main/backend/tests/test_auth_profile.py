"""Authentication and student profile API regression tests."""

import unittest
from datetime import date

from app import create_app
from app.extensions import db
from app.models.auth import AuthSession, User
from app.models.student_profile import StudentProfile


class AuthProfileTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app({
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "CORS_ORIGINS": ["http://localhost:5173"],
            "SESSION_COOKIE_SECURE": False,
        })
        self.context = self.app.app_context()
        self.context.push()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    def register(self):
        return self.client.post("/api/auth/register", json={
            "full_name": "Avery Student",
            "email": "avery@example.edu",
            "password": "correct-horse-42",
        })

    def profile_payload(self):
        return {
            "full_name": "Avery Student",
            "age": 20,
            "country": "India",
            "education_level": "undergraduate",
            "college": "Example Institute",
            "degree": "B.Tech",
            "branch": "Computer Science",
            "current_academic_year": "2nd year",
            "graduation_year": date.today().year + 2,
            "skills": [
                {"name": "Python", "category": "programming_language", "proficiency": "intermediate"},
                {"name": "Public speaking", "category": "non_technical", "proficiency": "beginner"},
            ],
            "desired_career_role": "Data engineer",
            "career_interests": ["Data", "Cloud computing"],
            "target_companies": ["Example Labs"],
            "long_term_career_goal": "Lead a data platform team.",
            "available_study_hours_per_day": 2,
            "preferred_learning_style": "hands_on",
            "preferred_learning_duration": "12 weeks",
            "weekly_availability": ["Monday", "Wednesday", "Saturday"],
        }

    def test_registration_hashes_password_and_sets_http_only_session(self):
        response = self.register()

        self.assertEqual(response.status_code, 201)
        cookie = response.headers["Set-Cookie"]
        self.assertIn("HttpOnly", cookie)
        user = db.session.query(User).one()
        self.assertNotEqual(user.password_hash, "correct-horse-42")
        self.assertTrue(user.password_hash.startswith("scrypt:"))
        self.assertEqual(user.email, "avery@example.edu")
        self.assertEqual(self.client.get("/api/profile").get_json()["profile"]["full_name"], "Avery Student")

    def test_duplicate_email_is_case_insensitive(self):
        self.assertEqual(self.register().status_code, 201)
        response = self.client.post("/api/auth/register", json={
            "full_name": "Another Student",
            "email": "AVERY@example.edu",
            "password": "correct-horse-42",
        })

        self.assertEqual(response.status_code, 409)

    def test_invalid_credentials_are_rejected(self):
        self.register()
        response = self.client.post("/api/auth/login", json={
            "email": "avery@example.edu",
            "password": "wrong-password",
        })

        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.get_json()["error"], "Email or password is incorrect.")

    def test_protected_profile_rejects_anonymous_requests(self):
        response = self.client.get("/api/profile")

        self.assertEqual(response.status_code, 401)

    def test_profile_create_edit_logout_login_and_persistence(self):
        self.assertEqual(self.register().status_code, 201)
        self.assertEqual(self.client.get("/api/profile").status_code, 200)

        session = self.client.get("/api/auth/session").get_json()
        saved = self.client.put(
            "/api/profile",
            json=self.profile_payload(),
            headers={"X-CSRF-Token": session["csrf_token"]},
        )
        self.assertEqual(saved.status_code, 200, saved.get_json())
        self.assertEqual(len(saved.get_json()["profile"]["skills"]), 2)

        edited = self.profile_payload()
        edited["desired_career_role"] = "Machine learning engineer"
        edited["skills"][0]["proficiency"] = "advanced"
        edited_response = self.client.put(
            "/api/profile",
            json=edited,
            headers={"X-CSRF-Token": session["csrf_token"]},
        )
        self.assertEqual(edited_response.status_code, 200)
        self.assertEqual(edited_response.get_json()["profile"]["desired_career_role"], "Machine learning engineer")

        logout = self.client.post("/api/auth/logout", headers={"X-CSRF-Token": session["csrf_token"]})
        self.assertEqual(logout.status_code, 200)
        self.assertEqual(self.client.get("/api/profile").status_code, 401)

        login = self.client.post("/api/auth/login", json={
            "email": "avery@example.edu",
            "password": "correct-horse-42",
        })
        self.assertEqual(login.status_code, 200)
        persisted = self.client.get("/api/profile").get_json()["profile"]
        self.assertEqual(persisted["desired_career_role"], "Machine learning engineer")
        self.assertEqual(persisted["skills"][0]["proficiency"], "advanced")

    def test_profile_requires_valid_csrf_and_rejects_duplicate_skills(self):
        self.register()
        missing_csrf = self.client.put("/api/profile", json=self.profile_payload())
        self.assertEqual(missing_csrf.status_code, 403)

        session = self.client.get("/api/auth/session").get_json()
        duplicate = self.profile_payload()
        duplicate["skills"].append({
            "name": "python", "category": "technical", "proficiency": "beginner",
        })
        response = self.client.put(
            "/api/profile", json=duplicate,
            headers={"X-CSRF-Token": session["csrf_token"]},
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("skills.2", response.get_json()["fields"])

    def test_profile_malformed_enum_values_return_validation_errors(self):
        self.register()
        csrf = self.client.get("/api/auth/session").get_json()["csrf_token"]
        for field, value in (("education_level", []), ("preferred_learning_style", {})):
            malformed = self.profile_payload()
            malformed[field] = value
            response = self.client.put(
                "/api/profile", json=malformed,
                headers={"X-CSRF-Token": csrf},
            )
            self.assertEqual(response.status_code, 400, response.get_json())

        malformed = self.profile_payload()
        malformed["skills"][0]["category"] = []
        response = self.client.put(
            "/api/profile", json=malformed,
            headers={"X-CSRF-Token": csrf},
        )
        self.assertEqual(response.status_code, 400, response.get_json())

    def test_user_relationships_keep_profile_and_session_rows_consistent(self):
        self.register()
        user = db.session.query(User).one()
        self.assertEqual(user.profile.user_id, user.id)
        self.assertEqual(user.profile.skills, [])
        db.session.delete(user)
        db.session.commit()

        self.assertEqual(db.session.query(User).count(), 0)
        self.assertEqual(db.session.query(StudentProfile).count(), 0)
        self.assertEqual(db.session.query(AuthSession).count(), 0)


if __name__ == "__main__":
    unittest.main()
