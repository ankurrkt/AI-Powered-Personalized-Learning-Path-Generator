"""Career catalog, evidence rules, analysis history, and privacy tests."""

import unittest
from datetime import datetime, timedelta, timezone

from app import create_app
from app.extensions import db
from app.models.assessment import AssessmentAnswer, AssessmentAttempt, AssessmentQuestion, AssessmentResult, AssessmentTopicPerformance
from app.models.career import CareerRequirement, CareerRole
from app.models.skill_gap import SkillGapAnalysis, SkillGapResult
from app.models.skill import Skill
from app.models.student_profile import StudentProfile
from app.migrations import migrate_legacy_schema
from sqlalchemy import inspect


class SkillGapTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app({
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "CORS_ORIGINS": [],
            "SESSION_COOKIE_SECURE": False,
            "SKILL_GAP_REASSESS_AFTER_DAYS": 180,
        })
        self.context = self.app.app_context()
        self.context.push()
        self.client = self.app.test_client()
        response = self.register(self.client, "gap-student@example.edu")
        self.csrf = response["csrf_token"]
        self.profile = db.session.query(StudentProfile).one()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    @staticmethod
    def register(client, email):
        response = client.post("/api/auth/register", json={
            "full_name": "Gap Student", "email": email, "password": "safe-password-42",
        })
        if response.status_code != 201:
            raise AssertionError(response.get_json())
        return response.get_json()

    def create_result(self, skill_key="python", accuracy=60.0, days_ago=2, question_count=15,
                      correct_count=None, incorrect_count=None, expired=False):
        now = datetime.now(timezone.utc) - timedelta(days=days_ago)
        complete_correct = int(round(accuracy * question_count / 100)) if correct_count is None else correct_count
        complete_incorrect = question_count - complete_correct if incorrect_count is None else incorrect_count
        attempt = AssessmentAttempt(
            student_id=self.profile.id,
            skill_key=skill_key,
            skill_name=skill_key.replace("_", " ").title(),
            category="technical",
            status="submitted",
            current_difficulty="intermediate",
            target_question_count=15,
            duration_seconds=1200,
            started_at=now - timedelta(minutes=20),
            expires_at=now + timedelta(minutes=20),
            submitted_at=now,
        )
        db.session.add(attempt)
        db.session.flush()
        questions = db.session.query(AssessmentQuestion).filter_by(skill_key=skill_key).order_by(AssessmentQuestion.id).limit(question_count).all()
        for order, question in enumerate(questions, start=1):
            db.session.add(AssessmentAnswer(
                attempt_id=attempt.id,
                question_id=question.id,
                served_order=order,
                selected_answer="A",
                is_correct=None,
                awarded_marks=0,
            ))
        db.session.flush()
        result = AssessmentResult(
            attempt_id=attempt.id,
            total_marks=question_count,
            awarded_marks=int(round(accuracy * question_count / 100)),
            correct_count=complete_correct,
            incorrect_count=complete_incorrect,
            accuracy=accuracy,
            proficiency="intermediate" if accuracy >= 70 else "developing",
            thresholds={"developing": 40, "intermediate": 70, "advanced": 85},
            time_expired=expired,
            created_at=now,
        )
        db.session.add(result)
        db.session.flush()
        db.session.add(AssessmentTopicPerformance(
            result_id=result.id,
            topic="Data preparation",
            question_count=question_count,
            correct_count=complete_correct,
            total_marks=question_count,
            awarded_marks=result.awarded_marks,
            accuracy=accuracy,
        ))
        db.session.commit()
        return attempt, result

    def analyze(self, career_id="data_scientist", client=None, csrf=None):
        client = client or self.client
        csrf = csrf or self.csrf
        return client.post("/api/skill-gap/analyze", json={"career_id": career_id}, headers={"X-CSRF-Token": csrf})

    def test_catalog_is_seeded_with_ten_roles_and_transparent_mappings(self):
        response = self.client.get("/api/careers")
        self.assertEqual(response.status_code, 200)
        roles = response.get_json()["careers"]
        self.assertEqual(len(roles), 10)
        self.assertIn("Data Scientist", {row["title"] for row in roles})
        detail = self.client.get("/api/careers/data_scientist").get_json()["career"]
        self.assertGreaterEqual(detail["requirement_count"], 5)
        self.assertTrue(all(1 <= row["importance_weight"] <= 5 for row in detail["requirements"]))
        self.assertTrue(all(0 < row["target_score"] <= 100 and row["rationale"] for row in detail["requirements"]))
        self.assertEqual(db.session.query(CareerRole).count(), 10)
        self.assertEqual(db.session.query(CareerRequirement).count(), 68)

    def test_no_assessment_is_null_not_zero_even_with_self_reported_skill(self):
        db.session.add(Skill(student_id=self.profile.id, name="Python", category="programming_language", level="advanced"))
        db.session.commit()
        response = self.analyze()
        self.assertEqual(response.status_code, 201, response.get_json())
        analysis = response.get_json()["analysis"]
        python = next(row for row in analysis["skill_results"] if row["skill_key"] == "python")
        self.assertIsNone(python["current_score"])
        self.assertIsNone(python["gap"])
        self.assertEqual(python["self_reported_level"], "advanced")
        self.assertEqual(python["assessment_status"], "assessment_required")
        self.assertEqual(analysis["coverage_score"], None)
        self.assertEqual(analysis["assessment_coverage"], 0)
        self.assertTrue(python["explanation"].find("not converted into a score") >= 0)
        communication = next(row for row in analysis["skill_results"] if row["skill_key"] == "communication")
        self.assertIsNone(communication["current_score"])
        self.assertFalse(communication["assessment_available"])

    def test_assessment_is_primary_and_weighted_gap_and_coverage_are_explainable(self):
        db.session.add(Skill(student_id=self.profile.id, name="Python", category="programming_language", level="beginner"))
        self.create_result(accuracy=60)
        response = self.analyze()
        self.assertEqual(response.status_code, 201, response.get_json())
        analysis = response.get_json()["analysis"]
        python = next(row for row in analysis["skill_results"] if row["skill_key"] == "python")
        self.assertEqual(python["current_score"], 60)
        self.assertEqual(python["gap"], 15)
        self.assertEqual(python["importance_weight"], 5)
        self.assertEqual(python["weighted_gap"], 75)
        self.assertIn("Weighted gap 75.00 ÷ 5 = 15.00", python["priority_explanation"])
        self.assertEqual(python["assessment_status"], "current")
        self.assertEqual(python["assessment_proficiency"], "developing")
        self.assertEqual(python["topic_performance"][0]["topic"], "Data preparation")
        self.assertEqual(analysis["coverage_score"], 80)
        self.assertAlmostEqual(analysis["assessment_coverage"], 16.67, places=2)
        self.assertEqual(python["priority_class"], "Moderate Gap")

    def test_over_target_assessment_meets_requirement_and_has_zero_gap(self):
        self.create_result(accuracy=100)
        response = self.analyze()
        python = next(row for row in response.get_json()["analysis"]["skill_results"] if row["skill_key"] == "python")
        self.assertEqual(python["gap"], 0)
        self.assertEqual(python["weighted_gap"], 0)
        self.assertEqual(python["priority_class"], "Skill Meets Requirement")

    def test_incomplete_and_expired_attempts_are_excluded_from_final_evidence(self):
        self.create_result(accuracy=90, question_count=5, correct_count=5, incorrect_count=0)
        response = self.analyze()
        python = next(row for row in response.get_json()["analysis"]["skill_results"] if row["skill_key"] == "python")
        self.assertIsNone(python["current_score"])
        self.assertEqual(python["assessment_status"], "assessment_required")
        self.create_result(skill_key="sql", accuracy=95, expired=True)
        response = self.analyze("data_analyst")
        sql = next(row for row in response.get_json()["analysis"]["skill_results"] if row["skill_key"] == "sql")
        self.assertIsNone(sql["current_score"])
        self.assertEqual(sql["assessment_status"], "assessment_required")

    def test_latest_valid_attempt_wins_and_newer_incomplete_attempt_triggers_reassessment(self):
        self.create_result(accuracy=50, days_ago=30)
        self.create_result(accuracy=80, days_ago=10)
        self.create_result(accuracy=40, days_ago=1, question_count=4, correct_count=2, incorrect_count=2)
        response = self.analyze()
        python = next(row for row in response.get_json()["analysis"]["skill_results"] if row["skill_key"] == "python")
        self.assertEqual(python["current_score"], 80)
        self.assertEqual(python["score_change"], 30)
        self.assertEqual(python["assessment_status"], "reassessment_required")
        self.assertEqual(python["priority_class"], "Assessment Required")

    def test_stale_evidence_requires_reassessment_but_remains_visible(self):
        self.create_result(accuracy=65, days_ago=240)
        response = self.analyze()
        python = next(row for row in response.get_json()["analysis"]["skill_results"] if row["skill_key"] == "python")
        self.assertEqual(python["current_score"], 65)
        self.assertEqual(python["assessment_status"], "reassessment_required")
        self.assertEqual(python["assessment_confidence"], 0.6)
        self.assertIsNone(response.get_json()["analysis"]["coverage_score"])

    def test_comparison_history_persistence_and_student_ownership(self):
        self.create_result(accuracy=75)
        first = self.analyze("data_scientist")
        self.assertEqual(first.status_code, 201)
        first_id = first.get_json()["analysis"]["analysis_id"]
        second = self.analyze("data_analyst")
        self.assertEqual(second.status_code, 201)
        self.assertEqual(self.profile.target_career_id, "data_analyst")
        history = self.client.get("/api/skill-gap/history").get_json()["history"]
        self.assertEqual(len(history), 2)
        self.assertEqual(history[0]["career_id"], "data_analyst")
        self.assertEqual(self.client.get(f"/api/skill-gap/analysis/{first_id}").status_code, 200)

        comparison = self.client.get("/api/skill-gap/career-comparison?career_ids=data_scientist,data_analyst")
        self.assertEqual(comparison.status_code, 200)
        self.assertEqual(len(comparison.get_json()["comparisons"]), 2)
        other = self.app.test_client()
        other_auth = self.register(other, "other-gap-student@example.edu")
        self.assertEqual(other.get(f"/api/skill-gap/analysis/{first_id}").status_code, 404)
        self.assertEqual(other.get("/api/skill-gap/history").get_json()["history"], [])
        self.assertEqual(other.get("/api/skill-gap/career-comparison?career_ids=data_scientist").status_code, 400)
        self.assertEqual(other_auth["user"]["email"], "other-gap-student@example.edu")
        self.assertEqual(db.session.query(SkillGapAnalysis).count(), 2)
        self.assertEqual(db.session.query(SkillGapResult).count(), 13)

    def test_analysis_requires_auth_csrf_and_valid_role(self):
        anonymous = self.app.test_client()
        self.assertEqual(anonymous.get("/api/careers").status_code, 401)
        self.assertEqual(anonymous.get("/api/skill-gap/latest").status_code, 401)
        missing_csrf = self.client.post("/api/skill-gap/analyze", json={"career_id": "data_scientist"})
        self.assertEqual(missing_csrf.status_code, 403)
        invalid = self.analyze("not_a_real_role")
        self.assertEqual(invalid.status_code, 400)

    def test_phase4_additive_migration_preserves_student_profile(self):
        db.session.get(StudentProfile, self.profile.id).target_career_id = "data_scientist"
        db.session.commit()
        migrate_legacy_schema()
        migrate_legacy_schema()
        columns = {column["name"] for column in inspect(db.engine).get_columns("student_profiles")}
        self.assertIn("target_career_id", columns)
        attempt_columns = {column["name"] for column in inspect(db.engine).get_columns("assessment_attempts")}
        self.assertIn("is_practice", attempt_columns)
        self.assertEqual(db.session.get(StudentProfile, self.profile.id).display_name, "Gap Student")
        self.assertEqual(db.session.get(StudentProfile, self.profile.id).target_career_id, "data_scientist")
        self.assertEqual(db.session.query(CareerRole).count(), 10)


if __name__ == "__main__":
    unittest.main()
