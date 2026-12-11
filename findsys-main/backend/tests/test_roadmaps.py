"""Roadmap sequencing, evidence, ownership, persistence, and settings tests."""

import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from app import create_app
from app.extensions import db
from app.models.assessment import AssessmentAnswer, AssessmentAttempt, AssessmentQuestion, AssessmentResult
from app.models.learning_path import LearningPath, LearningPathItem, LearningPathProgress
from app.models.skill_gap import SkillGapAnalysis
from app.models.student_profile import StudentProfile
from app.rag.service import RagError


class RoadmapTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app({"TESTING": True, "SQLALCHEMY_DATABASE_URI": "sqlite://", "CORS_ORIGINS": [], "SESSION_COOKIE_SECURE": False})
        self.context = self.app.app_context(); self.context.push()
        self.client = self.app.test_client()
        auth = self.client.post("/api/auth/register", json={"full_name": "Roadmap Student", "email": "roadmap@example.edu", "password": "safe-password-42"})
        self.assertEqual(auth.status_code, 201, auth.get_json())
        self.csrf = auth.get_json()["csrf_token"]
        self.profile = db.session.query(StudentProfile).one()

    def tearDown(self):
        db.session.remove(); db.drop_all(); self.context.pop()

    def create_result(self, skill_key="python", accuracy=55, days_ago=2):
        now = datetime.now(timezone.utc) - timedelta(days=days_ago)
        attempt = AssessmentAttempt(student_id=self.profile.id, skill_key=skill_key, skill_name=skill_key.title(), category="technical",
            status="submitted", current_difficulty="intermediate", target_question_count=15, duration_seconds=1200,
            started_at=now - timedelta(minutes=20), expires_at=now + timedelta(minutes=20), submitted_at=now)
        db.session.add(attempt); db.session.flush()
        questions = db.session.query(AssessmentQuestion).filter_by(skill_key=skill_key).order_by(AssessmentQuestion.id).limit(15).all()
        for index, question in enumerate(questions, 1):
            db.session.add(AssessmentAnswer(attempt_id=attempt.id, question_id=question.id, served_order=index,
                selected_answer="A", is_correct=None, awarded_marks=0))
        db.session.flush()
        correct = round(accuracy * 15 / 100)
        result = AssessmentResult(attempt_id=attempt.id, total_marks=15, awarded_marks=correct, correct_count=correct,
            incorrect_count=15-correct, accuracy=accuracy, proficiency="developing", thresholds={"developing": 40}, time_expired=False, created_at=now)
        db.session.add(result); db.session.commit()
        return result

    def analyze(self):
        return self.client.post("/api/skill-gap/analyze", json={"career_id": "data_scientist"}, headers={"X-CSRF-Token": self.csrf})

    def generate(self, payload=None):
        return self.client.post("/api/roadmaps/generate", json=payload or {}, headers={"X-CSRF-Token": self.csrf})

    def quick_start(self, goal, settings=None):
        payload = {"goal": goal}
        if settings is not None:
            payload["settings"] = settings
        return self.client.post("/api/roadmaps/quick-start", json=payload, headers={"X-CSRF-Token": self.csrf})

    def make_rag_plan(self, goal, _career, analysis, _settings):
        source = {
            "citation": 1,
            "title": "Learning guide",
            "url": "https://docs.example.org/guide",
            "license": "Example License",
            "license_url": "https://docs.example.org/license",
        }
        return {
            "goal": goal,
            "summary": "A personalized plan grounded in learning documentation.",
            "modules": {
                row.skill_key: {
                    "objectives": ["Build a dashboard foundation", "Explain your design choices"],
                    "exercises": [{
                        "title": "Create a small project",
                        "instructions": "Build and test a small example for this skill.",
                        "expected_output": "A working example with a short explanation.",
                    }],
                }
                for row in analysis.results
            },
            "sources": [source],
        }

    def test_generation_orders_prerequisites_preserves_unknown_scores_and_saves_modules(self):
        self.create_result("python", 55)
        self.create_result("data_science", 80, days_ago=240)
        analysis = self.analyze()
        self.assertEqual(analysis.status_code, 201)
        response = self.generate({"hours_per_day": 1.5, "days_per_week": 4, "target_duration_weeks": 16})
        self.assertEqual(response.status_code, 201, response.get_json())
        roadmap = response.get_json()["roadmap"]
        self.assertEqual(roadmap["source_analysis_id"], analysis.get_json()["analysis"]["analysis_id"])
        self.assertEqual(roadmap["available_hours_per_week"], 6)
        self.assertTrue(roadmap["items"])
        keys = [item["skill_key"] for item in roadmap["items"]]
        self.assertLess(keys.index("python"), keys.index("machine_learning"))
        self.assertLess(keys.index("data_science"), keys.index("machine_learning"))
        stale = next(item for item in roadmap["items"] if item["skill_key"] == "data_science")
        self.assertEqual(stale["assessment_status"], "reassessment_required")
        self.assertIsNone(stale["current_score"])
        self.assertIsNone(stale["skill_gap"])
        self.assertEqual(stale["item_type"], "assessment")
        self.assertTrue(stale["objectives"] and stale["exercises"] and stale["checkpoints"])
        self.assertEqual(db.session.query(LearningPath).count(), 1)
        self.assertEqual(db.session.query(LearningPathItem).count(), len(roadmap["items"]))

    def test_history_settings_progress_and_regeneration_keep_snapshots(self):
        self.create_result("python", 60)
        self.analyze()
        first = self.generate().get_json()["roadmap"]
        item = next(row for row in first["items"] if row["item_type"] == "learning")
        update = self.client.post(f"/api/roadmaps/{first['id']}/progress", json={"item_id": item["id"], "progress_percent": 40, "note": "Practiced functions"}, headers={"X-CSRF-Token": self.csrf})
        self.assertEqual(update.status_code, 200, update.get_json())
        self.assertGreater(update.get_json()["progress"]["progress_percent"], 0)
        settings = self.client.put(f"/api/roadmaps/{first['id']}/settings", json={"hours_per_day": 2, "days_per_week": 5, "target_duration_weeks": 20}, headers={"X-CSRF-Token": self.csrf})
        self.assertEqual(settings.status_code, 200, settings.get_json())
        events = self.client.get(f"/api/roadmaps/{first['id']}/progress").get_json()["events"]
        self.assertEqual(events[0]["progress_percent"], 40)
        regenerated = self.client.post(f"/api/roadmaps/{first['id']}/regenerate", json={}, headers={"X-CSRF-Token": self.csrf})
        self.assertEqual(regenerated.status_code, 201, regenerated.get_json())
        second = regenerated.get_json()["roadmap"]
        self.assertNotEqual(first["id"], second["id"])
        self.assertEqual(second["available_hours_per_week"], 10)
        history = self.client.get("/api/roadmaps").get_json()["roadmaps"]
        self.assertEqual(len(history), 2)
        previous = self.client.get(f"/api/roadmaps/{first['id']}").get_json()["roadmap"]
        saved_item = next(row for row in previous["items"] if row["id"] == item["id"])
        self.assertEqual(saved_item["progress_percent"], 40)

    def test_auth_owner_scope_validation_and_completion_gates(self):
        self.create_result("python", 55); self.analyze()
        generated = self.generate({"hours_per_day": 1, "days_per_week": 5, "target_duration_weeks": 12})
        self.assertEqual(generated.status_code, 201)
        roadmap = generated.get_json()["roadmap"]
        missing_evidence = next(item for item in roadmap["items"] if item["item_type"] == "assessment")
        response = self.client.post(f"/api/roadmaps/{roadmap['id']}/progress", json={"item_id": missing_evidence["id"], "progress_percent": 100}, headers={"X-CSRF-Token": self.csrf})
        self.assertEqual(response.status_code, 409)
        dependent = next((item for item in roadmap["items"] if item["prerequisites"]), None)
        if dependent:
            response = self.client.post(f"/api/roadmaps/{roadmap['id']}/progress", json={"item_id": dependent["id"], "progress_percent": 100}, headers={"X-CSRF-Token": self.csrf})
            self.assertEqual(response.status_code, 409)
        bad = self.client.post("/api/roadmaps/generate", json={"hours_per_day": 99}, headers={"X-CSRF-Token": self.csrf})
        self.assertEqual(bad.status_code, 422)
        anonymous = self.app.test_client()
        self.assertEqual(anonymous.get("/api/roadmaps").status_code, 401)
        other = self.app.test_client()
        other.post("/api/auth/register", json={"full_name": "Other", "email": "other@example.edu", "password": "safe-password-42"})
        self.assertEqual(other.get(f"/api/roadmaps/{roadmap['id']}").status_code, 404)

    def test_requires_owned_current_career_analysis_and_has_no_fake_gap_zeros(self):
        self.assertEqual(self.generate().status_code, 409)
        self.analyze()
        response = self.generate()
        self.assertEqual(response.status_code, 201, response.get_json())
        for item in response.get_json()["roadmap"]["items"]:
            if item["assessment_status"] != "current":
                self.assertIsNone(item["current_score"])
                self.assertIsNone(item["skill_gap"])
        self.assertEqual(self.client.post("/api/roadmaps/generate", json={"analysis_id": 999}, headers={"X-CSRF-Token": self.csrf}).status_code, 409)

    def test_meets_target_skill_is_added_only_as_a_prerequisite(self):
        self.create_result("python", 100)
        self.create_result("data_science", 50)
        self.analyze()
        response = self.generate()
        self.assertEqual(response.status_code, 201, response.get_json())
        python = next(row for row in response.get_json()["roadmap"]["items"] if row["skill_key"] == "python")
        self.assertEqual(python["priority_class"], "Skill Meets Requirement")
        self.assertEqual(python["item_type"], "prerequisite_review")
        self.assertTrue(any("python" in item["prerequisites"] for item in response.get_json()["roadmap"]["items"]))

    def test_weekly_availability_is_normalized_into_daily_and_duration_estimates(self):
        self.analyze()
        response = self.generate({"hours_per_week": 14, "days_per_week": 7, "target_duration_weeks": 10})
        self.assertEqual(response.status_code, 201, response.get_json())
        roadmap = response.get_json()["roadmap"]
        self.assertEqual(roadmap["available_hours_per_week"], 14)
        self.assertEqual(roadmap["available_hours_per_day"], 2)
        self.assertEqual(roadmap["target_duration_weeks"], 10)

    def test_quick_start_turns_a_goal_prompt_into_analysis_and_first_roadmap(self):
        with patch(
            "app.services.learning_journey.generate_rag_learning_plan",
            side_effect=self.make_rag_plan,
        ):
            response = self.quick_start("I want to pursue a machine learning engineer career.")
        self.assertEqual(response.status_code, 201, response.get_json())
        body = response.get_json()
        self.assertEqual(body["career"], {"career_id": "machine_learning_engineer", "title": "Machine Learning Engineer"})
        self.assertEqual(body["roadmap"]["source_analysis_id"], body["analysis"]["analysis_id"])
        self.assertEqual(body["roadmap"]["career_id"], "machine_learning_engineer")
        self.assertGreater(body["roadmap"]["progress"]["total_items"], 0)
        planner = body["roadmap"]["generation_metadata"]["planner"]
        self.assertEqual(planner["kind"], "rag")
        self.assertEqual(planner["sources"][0]["url"], "https://docs.example.org/guide")
        first_module = body["roadmap"]["items"][0]
        self.assertIn("Build a dashboard foundation", [
            item["statement"] for item in first_module["objectives"]
        ])
        self.assertEqual(self.profile.target_career_id, "machine_learning_engineer")
        self.assertEqual(self.profile.long_term_career_goal, "I want to pursue a machine learning engineer career.")

    def test_quick_start_rejects_unsupported_or_ambiguous_goals_without_saving(self):
        with patch("app.services.learning_journey.select_career_for_goal", return_value=None):
            unsupported = self.quick_start("I want to become a doctor.")
        self.assertEqual(unsupported.status_code, 422)
        self.assertIn("Data Scientist", unsupported.get_json()["error"])
        ambiguous = self.quick_start("I want to become a data analyst and a data scientist.")
        self.assertEqual(ambiguous.status_code, 422)
        self.assertIn("matches more than one career", ambiguous.get_json()["error"])
        self.assertIsNone(self.profile.target_career_id)
        self.assertEqual(db.session.query(SkillGapAnalysis).count(), 0)
        self.assertEqual(db.session.query(LearningPath).count(), 0)

    def test_freeform_idea_uses_ai_role_mapping_and_persists_rag_plan(self):
        goal = "I want to build an intelligent tool that helps small businesses understand sales."
        with patch(
            "app.services.learning_journey.select_career_for_goal",
            return_value="data_scientist",
        ) as select_career, patch(
            "app.services.learning_journey.generate_rag_learning_plan",
            side_effect=self.make_rag_plan,
        ) as create_plan:
            response = self.quick_start(goal)

        self.assertEqual(response.status_code, 201, response.get_json())
        body = response.get_json()
        self.assertEqual(body["career"]["career_id"], "data_scientist")
        select_career.assert_called_once()
        self.assertEqual(select_career.call_args.args[0], goal)
        self.assertEqual(create_plan.call_args.args[0], goal)
        self.assertEqual(body["roadmap"]["generation_metadata"]["planner"]["goal"], goal)
        self.assertTrue(all(
            item["objectives"] and item["exercises"]
            for item in body["roadmap"]["items"]
        ))

    def test_quick_start_rolls_back_if_rag_planner_is_unavailable(self):
        with patch(
            "app.services.learning_journey.generate_rag_learning_plan",
            side_effect=RagError("No matching indexed learning sources."),
        ):
            response = self.quick_start("I want to become a data scientist.")

        self.assertEqual(response.status_code, 503)
        self.assertIsNone(self.profile.target_career_id)
        self.assertEqual(db.session.query(SkillGapAnalysis).count(), 0)
        self.assertEqual(db.session.query(LearningPath).count(), 0)

    def test_quick_start_rolls_back_profile_when_roadmap_settings_are_invalid(self):
        response = self.quick_start("I want to become a data scientist.", {"hours_per_day": 0})
        self.assertEqual(response.status_code, 422)
        self.assertIsNone(self.profile.target_career_id)
        self.assertEqual(db.session.query(SkillGapAnalysis).count(), 0)
        self.assertEqual(db.session.query(LearningPath).count(), 0)


if __name__ == "__main__":
    unittest.main()
