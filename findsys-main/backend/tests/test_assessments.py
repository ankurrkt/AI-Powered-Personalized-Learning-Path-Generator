"""Assessment API, adaptive selection, privacy, and persistence tests."""

import unittest

from app import create_app
from app.assessments.question_bank import SKILLS, bank_records
from app.extensions import db
from app.models.assessment import (
    AssessmentAnswer, AssessmentAttempt, AssessmentQuestion, AssessmentResult,
    AssessmentTopicPerformance, SkillProficiencyHistory,
)
from app.models.student_profile import StudentProfile
from app.services.assessment_engine import classify_proficiency


class AssessmentTests(unittest.TestCase):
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
        response = self.client.post("/api/auth/register", json={
            "full_name": "Assessment Student", "email": "student@example.edu",
            "password": "correct-horse-42",
        })
        self.assertEqual(response.status_code, 201, response.get_json())
        self.csrf = response.get_json()["csrf_token"]

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    def start(self, skill_key="python", duration=20, mode="baseline"):
        return self.client.post("/api/assessments/start", json={
            "skill_key": skill_key, "duration_minutes": duration, "mode": mode,
        }, headers={"X-CSRF-Token": self.csrf})

    def answer(self, attempt_id, question, value):
        return self.client.post("/api/assessments/answer", json={
            "attempt_id": attempt_id, "question_id": question, "answer": value,
        }, headers={"X-CSRF-Token": self.csrf})

    def answer_all_correctly(self, attempt):
        for _ in range(attempt["target_question_count"]):
            unanswered = next(row for row in attempt["questions"] if row["selected_answer"] is None)
            correct = db.session.get(AssessmentQuestion, unanswered["question_id"]).correct_answer
            response = self.answer(attempt["attempt_id"], unanswered["question_id"], correct)
            self.assertEqual(response.status_code, 200, response.get_json())
            attempt = response.get_json()["attempt"]
        return attempt

    def test_curated_bank_has_fifteen_questions_for_all_catalog_skills(self):
        self.assertEqual(len(SKILLS), 18)
        self.assertEqual(len(bank_records()), 270)
        counts = db.session.query(AssessmentQuestion.skill_key, db.func.count(AssessmentQuestion.id)).group_by(AssessmentQuestion.skill_key).all()
        self.assertEqual(len(counts), len(SKILLS))
        self.assertEqual({count for _, count in counts}, {15})

    def test_assessment_catalog_is_protected_and_reports_curated_source(self):
        anonymous = self.app.test_client().get("/api/assessments/skills")
        self.assertEqual(anonymous.status_code, 401)
        response = self.client.get("/api/assessments/skills")
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertEqual(body["question_source"], "curated")
        self.assertEqual(body["question_count_per_skill"], 15)
        self.assertEqual(len(body["skills"]), 18)

    def test_adaptive_questions_are_private_and_unique_before_submission(self):
        started = self.start()
        self.assertEqual(started.status_code, 201, started.get_json())
        attempt = started.get_json()["attempt"]
        self.assertEqual(attempt["questions"][0]["difficulty"], "beginner")
        correct_choice = db.session.get(AssessmentQuestion, attempt["questions"][0]["question_id"]).correct_answer
        for forbidden in ("correct_answer", "explanation", "is_correct"):
            self.assertNotIn(forbidden, attempt["questions"][0])

        for _ in range(2):
            current = attempt["questions"][-1]
            correct_choice = db.session.get(AssessmentQuestion, current["question_id"]).correct_answer
            saved = self.answer(attempt["attempt_id"], current["question_id"], correct_choice)
            self.assertEqual(saved.status_code, 200, saved.get_json())
            attempt = saved.get_json()["attempt"]
        self.assertEqual(attempt["questions"][-1]["difficulty"], "intermediate")
        for _ in range(2):
            current = attempt["questions"][-1]
            correct = db.session.get(AssessmentQuestion, current["question_id"]).correct_answer
            wrong = next(option for option in "ABCD" if option != correct)
            saved = self.answer(attempt["attempt_id"], current["question_id"], wrong)
            self.assertEqual(saved.status_code, 200, saved.get_json())
            attempt = saved.get_json()["attempt"]
        self.assertEqual(attempt["questions"][-1]["difficulty"], "beginner")
        ids = [row["question_id"] for row in attempt["questions"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertNotIn("correct_answer", self.client.get(f"/api/assessments/questions?attempt_id={attempt['attempt_id']}").get_json()["attempt"]["questions"][0])

    def test_submission_scores_served_questions_and_persists_result(self):
        attempt = self.start().get_json()["attempt"]
        first = attempt["questions"][0]
        correct = db.session.get(AssessmentQuestion, first["question_id"]).correct_answer
        saved = self.answer(attempt["attempt_id"], first["question_id"], correct)
        attempt = saved.get_json()["attempt"]
        second = attempt["questions"][-1]
        wrong = next(option for option in "ABCD" if option != db.session.get(AssessmentQuestion, second["question_id"]).correct_answer)
        saved = self.answer(attempt["attempt_id"], second["question_id"], wrong)
        self.assertEqual(saved.status_code, 200)

        submitted = self.client.post("/api/assessments/submit", json={
            "attempt_id": attempt["attempt_id"],
        }, headers={"X-CSRF-Token": self.csrf})
        self.assertEqual(submitted.status_code, 200, submitted.get_json())
        result = submitted.get_json()["result"]
        self.assertEqual(result["question_count"], 3)
        self.assertEqual(result["correct_count"], 1)
        self.assertEqual(result["incorrect_count"], 1)
        self.assertEqual(result["unanswered_count"], 1)
        self.assertEqual(result["accuracy"], 33.33)
        self.assertIn("correct_answer", result["answers"][0])
        self.assertTrue(result["answers"][0]["explanation"])
        self.assertEqual(db.session.query(AssessmentResult).count(), 1)
        self.assertGreater(db.session.query(AssessmentTopicPerformance).count(), 0)
        self.assertEqual(db.session.query(SkillProficiencyHistory).count(), 1)
        self.assertEqual(db.session.query(AssessmentAttempt).one().status, "submitted")
        self.assertEqual(db.session.query(AssessmentAnswer).count(), 3)
        repeated = self.client.post("/api/assessments/submit", json={
            "attempt_id": attempt["attempt_id"],
        }, headers={"X-CSRF-Token": self.csrf})
        self.assertEqual(repeated.status_code, 200)
        self.assertTrue(repeated.get_json()["already_submitted"])
        self.assertEqual(repeated.get_json()["result"]["result_id"], result["result_id"])
        self.assertEqual(db.session.query(AssessmentResult).count(), 1)

    def test_expired_attempt_is_scored_and_threshold_edges_are_explicit(self):
        attempt = self.start().get_json()["attempt"]
        row = db.session.get(AssessmentAttempt, attempt["attempt_id"])
        row.expires_at = row.started_at
        db.session.commit()
        submitted = self.client.post("/api/assessments/submit", json={
            "attempt_id": attempt["attempt_id"],
        }, headers={"X-CSRF-Token": self.csrf})
        self.assertEqual(submitted.status_code, 200)
        self.assertTrue(submitted.get_json()["result"]["time_expired"])
        self.assertEqual(classify_proficiency(39.99), "beginner")
        self.assertEqual(classify_proficiency(40), "developing")
        self.assertEqual(classify_proficiency(70), "intermediate")
        self.assertEqual(classify_proficiency(85), "advanced")

    def test_attempt_and_results_are_owned_by_current_student(self):
        attempt = self.start().get_json()["attempt"]
        second_client = self.app.test_client()
        registered = second_client.post("/api/auth/register", json={
            "full_name": "Other Student", "email": "other@example.edu",
            "password": "correct-horse-42",
        })
        self.assertEqual(registered.status_code, 201)
        attempt_id = attempt["attempt_id"]
        self.assertEqual(second_client.get(f"/api/assessments/questions?attempt_id={attempt_id}").status_code, 404)
        self.assertEqual(second_client.get(f"/api/assessments/results/{attempt_id}").status_code, 404)

    def test_invalid_duration_and_missing_csrf_are_rejected(self):
        invalid = self.client.post("/api/assessments/start", json={
            "skill_key": "python", "duration_minutes": 2,
        }, headers={"X-CSRF-Token": self.csrf})
        self.assertEqual(invalid.status_code, 400)
        missing_csrf = self.client.post("/api/assessments/start", json={"skill_key": "python"})
        self.assertEqual(missing_csrf.status_code, 403)

    def test_history_and_analysis_reflect_submitted_baseline(self):
        attempt = self.start().get_json()["attempt"]
        question = attempt["questions"][0]
        correct = db.session.get(AssessmentQuestion, question["question_id"]).correct_answer
        self.answer(attempt["attempt_id"], question["question_id"], correct)
        response = self.client.post("/api/assessments/submit", json={"attempt_id": attempt["attempt_id"]}, headers={"X-CSRF-Token": self.csrf})
        self.assertEqual(response.status_code, 200)
        history = self.client.get("/api/assessments/history").get_json()["history"]
        analysis = self.client.get("/api/assessments/skill-analysis").get_json()
        self.assertEqual(history[0]["status"], "submitted")
        self.assertEqual(analysis["skills_assessed_count"], 1)
        self.assertEqual(analysis["overall_accuracy"], 50.0)
        self.assertEqual(len(analysis["skills_not_assessed"]), 17)

    def test_practice_results_are_separate_and_baseline_submission_refreshes_career_analysis(self):
        profile = db.session.query(StudentProfile).one()
        profile.target_career_id = "data_scientist"
        db.session.commit()

        practice = self.start(mode="practice").get_json()["attempt"]
        baseline = self.start(mode="baseline").get_json()["attempt"]
        self.assertNotEqual(practice["attempt_id"], baseline["attempt_id"])
        self.assertTrue(practice["is_practice"])
        self.assertFalse(baseline["is_practice"])

        practice = self.answer_all_correctly(practice)
        practice_result = self.client.post("/api/assessments/submit", json={
            "attempt_id": practice["attempt_id"],
        }, headers={"X-CSRF-Token": self.csrf})
        self.assertTrue(practice_result.get_json()["result"]["is_practice"])
        self.assertIsNone(practice_result.get_json()["analysis"])
        gap = self.client.post("/api/skill-gap/analyze", json={"career_id": "data_scientist"},
                               headers={"X-CSRF-Token": self.csrf}).get_json()["analysis"]
        python = next(row for row in gap["skill_results"] if row["skill_key"] == "python")
        self.assertIsNone(python["current_score"])
        self.assertEqual(self.client.get("/api/assessments/skill-analysis").get_json()["skills_assessed_count"], 0)

        baseline = self.answer_all_correctly(baseline)
        submitted = self.client.post("/api/assessments/submit", json={
            "attempt_id": baseline["attempt_id"],
        }, headers={"X-CSRF-Token": self.csrf})
        self.assertEqual(submitted.status_code, 200, submitted.get_json())
        self.assertFalse(submitted.get_json()["result"]["is_practice"])
        self.assertEqual(submitted.get_json()["analysis"]["career_id"], "data_scientist")
        updated_python = next(
            row for row in submitted.get_json()["analysis"]["skill_results"]
            if row["skill_key"] == "python"
        )
        self.assertEqual(updated_python["current_score"], 100)
        self.assertEqual(db.session.query(SkillProficiencyHistory).count(), 1)

        history = self.client.get("/api/assessments/history").get_json()["history"]
        self.assertEqual({row["is_practice"] for row in history}, {True, False})
        self.assertTrue(all(isinstance(row["topic_performance"], list) for row in history))


if __name__ == "__main__":
    unittest.main()
