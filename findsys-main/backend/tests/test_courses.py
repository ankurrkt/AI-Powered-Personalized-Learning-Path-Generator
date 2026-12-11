"""Course-cache, stage-gating, and deterministic exam-review tests."""

import unittest
from unittest.mock import patch

from sqlalchemy import inspect, text

from app import create_app
from app.extensions import db
from app.migrations import migrate_legacy_schema
from app.models.course import CourseEnrollment, CoursePlanCache, CourseStageAttempt
from app.models.student_profile import StudentProfile
from app.services.course_planner import grade_stage_coding_answer, search_youtube_videos


def questions():
    return [
        {
            "topic": "Foundations" if index < 10 else "Application",
            "difficulty": "beginner" if index < 7 else "intermediate",
            "prompt": f"Question {index + 1}?",
            "options": ["Correct", "Alternative one", "Alternative two", "Alternative three"],
            "correct_answer": ["A", "B", "C", "A"][index % 4],
            "explanation": f"Explanation for question {index + 1}.",
        }
        for index in range(20)
    ]


def coding_question():
    return {
        "topic": "Application",
        "language": "Python",
        "prompt": "Write a small function that applies the stage concept.",
        "requirements": ["Accept a value", "Return a useful result"],
        "rubric": ["Correct behavior", "Clear structure", "Handles a basic edge case"],
    }


def plan_stages():
    return [{
        "index": stage_index,
        "title": f"Stage {stage_index + 1}",
        "summary": "Study the approved lesson and practice the core idea.",
        "outcome": "Demonstrate the stage skill.",
        "estimated_hours": 3,
        "objectives": ["Explain the core idea", "Apply the idea in a small example"],
        "topics": ["Foundations", "Application"],
        "sources": [{
            "title": "Approved Guide",
            "url": "https://docs.example.org/guide",
            "license": "Example License",
            "license_url": "https://docs.example.org/license",
        }],
        "youtube_videos": [],
        "search_query": "course foundations",
        "questions": questions(),
        "coding_question": coding_question(),
        "pass_percent": 75.0,
    } for stage_index in range(4)]


def curriculum():
    return {
        "title": "Python Course",
        "summary": "A staged Python course based on approved learning sources.",
        "destination": "Build and explain a Python application.",
        "stages": [{
            "title": f"Stage {index + 1}",
            "summary": "Study the approved lesson and practice the core idea.",
            "outcome": "Demonstrate the stage skill.",
            "estimated_hours": 3,
            "objectives": ["Explain the core idea", "Apply the idea in a small example"],
            "topics": ["Foundations", "Application"],
            "search_query": "Python course foundations",
            "source_ids": [1],
            "questions": questions(),
            "coding_question": coding_question(),
        } for index in range(4)],
    }


class CourseTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app({
            "TESTING": True,
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
            "CORS_ORIGINS": [],
            "SESSION_COOKIE_SECURE": False,
            "YOUTUBE_API_KEY": "",
        })
        self.context = self.app.app_context()
        self.context.push()
        self.client = self.app.test_client()
        response = self.client.post(
            "/api/auth/register",
            json={
                "full_name": "Course Student",
                "email": "course@example.edu",
                "password": "safe-password-42",
            },
        )
        self.assertEqual(response.status_code, 201)
        self.csrf = response.get_json()["csrf_token"]
        self.profile = db.session.query(StudentProfile).one()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    def add_enrollment(self):
        plan = CoursePlanCache(
            cache_key="a" * 64,
            normalized_goal="learn python",
            embedding=[1.0, 0.0],
            embedding_model="test-embedding",
            title="Python Course",
            summary="Learn Python step by step.",
            destination="Build a Python application.",
            stages=plan_stages(),
            youtube_available=False,
            resource_warnings=[],
            syllabus_pdf=b"%PDF-test",
        )
        enrollment = CourseEnrollment(
            student_id=self.profile.id,
            course_plan=plan,
            goal="Learn Python",
            status="active",
            current_stage=0,
        )
        db.session.add(enrollment)
        db.session.commit()
        return enrollment

    @patch(
        "app.services.course_planner.evaluate_course_code",
        return_value={
            "score": 4,
            "max_score": 5,
            "feedback": "Most requirements are met.",
            "strengths": ["Clear loop"],
            "improvements": ["Handle an empty list"],
        },
    )
    @patch(
        "app.services.course_planner.retrieve",
        return_value=[{
            "title": "Approved Guide",
            "url": "https://docs.example.org/guide",
            "content": "Python loops process items in an iterable.",
        }],
    )
    def test_coding_grader_uses_stage_topics_and_retrieved_docs(self, retrieve_docs, evaluate):
        stage = plan_stages()[0]
        result = grade_stage_coding_answer(stage, "for item in items: print(item)")
        self.assertEqual(result["score"], 4)
        query = retrieve_docs.call_args.args[0]
        self.assertIn("Application", query)
        self.assertIn("Foundations", query)
        self.assertEqual(evaluate.call_args.args[0], stage["coding_question"])
        self.assertIn("Python loops", evaluate.call_args.args[2][0]["content"])

    def test_course_generation_caches_syllabus_and_exports_pdf(self):
        references = [{
            "title": "Approved Guide",
            "url": "https://docs.example.org/guide",
            "license": "Example License",
            "license_url": "https://docs.example.org/license",
            "content": "Python functions organize reusable behavior.",
        }]
        with patch(
            "app.services.course_planner.embed_texts",
            return_value=[[1.0, 0.0]],
        ), patch(
            "app.services.course_planner.embedding_model_name",
            return_value="test-embedding",
        ), patch(
            "app.services.course_planner.retrieve",
            return_value=references,
        ), patch(
            "app.services.course_planner.generate_curriculum",
            return_value=curriculum(),
        ) as generate_curriculum, patch(
            "app.services.course_planner.search_youtube_videos",
            return_value=([], None),
        ) as youtube_search:
            response = self.client.post(
                "/api/courses/generate",
                json={"goal": "I want to learn Python."},
                headers={"X-CSRF-Token": self.csrf},
            )
            self.assertEqual(response.status_code, 201, response.get_json())
            body = response.get_json()
            self.assertFalse(body["cache_hit"])
            stage = body["enrollment"]["course"]["stages"][0]
            self.assertEqual(stage["exam_question_count"], 20)
            self.assertEqual(stage["coding_question_count"], 1)
            self.assertEqual(stage["sources"][0]["url"], references[0]["url"])
            self.assertNotIn("questions", stage)
            self.assertNotIn("coding_question", stage)
            self.assertNotIn("correct_answer", str(stage))
            self.assertFalse(youtube_search.called)
            generate_curriculum.assert_called_once()

            enrollment_id = body["enrollment"]["enrollment_id"]
            pdf = self.client.get(
                f"/api/courses/enrollments/{enrollment_id}/syllabus.pdf"
            )
            self.assertEqual(pdf.status_code, 200)
            self.assertEqual(pdf.mimetype, "application/pdf")
            self.assertTrue(pdf.data.startswith(b"%PDF"))
            stage_pdf = self.client.get(stage["syllabus_url"])
            self.assertEqual(stage_pdf.status_code, 200)
            self.assertEqual(stage_pdf.mimetype, "application/pdf")
            self.assertTrue(stage_pdf.data.startswith(b"%PDF"))
            self.assertEqual(stage_pdf.headers["Content-Disposition"], 'attachment; filename=stage-1-syllabus.pdf')

            self.app.config["YOUTUBE_API_KEY"] = "server-only-test-key"
            video = {
                "video_id": "abcdefghijk",
                "title": "Python foundations",
                "channel": "Example Learning",
                "url": "https://www.youtube.com/watch?v=abcdefghijk",
                "thumbnail_url": "https://i.ytimg.com/vi/abcdefghijk/hqdefault.jpg",
                "published_at": "2026-01-01T00:00:00Z",
                "duration": "12m",
                "view_count": 1234,
                "title_relevance": 1.0,
            }
            with patch(
                "app.services.course_planner.search_youtube_videos",
                return_value=([video], None),
            ) as refresh_youtube:
                cached = self.client.post(
                    "/api/courses/generate",
                    json={"goal": "I want to learn Python."},
                    headers={"X-CSRF-Token": self.csrf},
                )
            self.assertEqual(cached.status_code, 200, cached.get_json())
            self.assertTrue(cached.get_json()["cache_hit"])
            self.assertTrue(cached.get_json()["already_enrolled"])
            self.assertTrue(
                cached.get_json()["enrollment"]["course"]["youtube_available"]
            )
            self.assertEqual(
                len(cached.get_json()["enrollment"]["course"]["stages"][0]["youtube_videos"]),
                1,
            )
            self.assertEqual(refresh_youtube.call_count, 4)
            self.assertEqual(db.session.query(CoursePlanCache).count(), 1)

    def test_course_cache_migration_adds_youtube_fields_idempotently(self):
        self.add_enrollment()
        with db.engine.begin() as connection:
            connection.execute(text(
                "ALTER TABLE course_plan_cache DROP COLUMN youtube_available"
            ))
            connection.execute(text(
                "ALTER TABLE course_plan_cache DROP COLUMN resource_warnings"
            ))

        migrate_legacy_schema()
        migrate_legacy_schema()

        columns = {
            column["name"]
            for column in inspect(db.engine).get_columns("course_plan_cache")
        }
        self.assertIn("youtube_available", columns)
        self.assertIn("resource_warnings", columns)
        db.session.expire_all()
        cached_plan = db.session.query(CoursePlanCache).one()
        self.assertFalse(cached_plan.youtube_available)
        self.assertEqual(cached_plan.resource_warnings, [])

    def test_outdated_course_refresh_preserves_progress_and_retires_old_attempts(self):
        enrollment = self.add_enrollment()
        old_stages = plan_stages()
        for stage in old_stages:
            stage["questions"] = stage["questions"][:4]
            stage.pop("coding_question")
        enrollment.course_plan.stages = old_stages
        enrollment.current_stage = 1
        old_attempt = CourseStageAttempt(
            enrollment=enrollment,
            stage_index=1,
            status="in_progress",
        )
        db.session.add(old_attempt)
        db.session.commit()

        references = [{
            "title": "Approved Guide",
            "url": "https://docs.example.org/guide",
            "license": "Example License",
            "license_url": "https://docs.example.org/license",
            "content": "Python functions organize reusable behavior.",
        }]
        with patch(
            "app.services.course_planner.embed_texts",
            return_value=[[1.0, 0.0]],
        ), patch(
            "app.services.course_planner.embedding_model_name",
            return_value="test-embedding",
        ), patch(
            "app.services.course_planner.retrieve",
            return_value=references,
        ), patch(
            "app.services.course_planner.generate_curriculum",
            return_value=curriculum(),
        ), patch(
            "app.services.course_planner.search_youtube_videos",
            return_value=([], None),
        ):
            response = self.client.get("/api/courses/current")

        self.assertEqual(response.status_code, 200, response.get_json())
        current = response.get_json()["enrollment"]
        self.assertEqual(current["current_stage"], 1)
        self.assertEqual(current["course"]["stages"][1]["exam_question_count"], 20)
        self.assertEqual(current["course"]["stages"][1]["coding_question_count"], 1)
        self.assertEqual(old_attempt.status, "superseded")

    def test_stage_exam_hides_answers_grades_deterministically_and_unlocks_next(self):
        enrollment = self.add_enrollment()
        headers = {"X-CSRF-Token": self.csrf}
        locked = self.client.post(
            f"/api/courses/enrollments/{enrollment.id}/stages/1/attempts",
            json={},
            headers=headers,
        )
        self.assertEqual(locked.status_code, 409)

        started = self.client.post(
            f"/api/courses/enrollments/{enrollment.id}/stages/0/attempts",
            json={},
            headers=headers,
        )
        self.assertEqual(started.status_code, 201, started.get_json())
        attempt = started.get_json()["attempt"]
        self.assertNotIn("correct_answer", str(attempt))
        self.assertNotIn("explanation", str(attempt))

        exam_answers = {}
        for index, question in enumerate(questions()):
            correct = question["correct_answer"]
            if index < 17:
                exam_answers[str(index)] = correct
            else:
                exam_answers[str(index)] = next(
                    answer for answer in ("A", "B", "C", "D") if answer != correct
                )
        with patch(
            "app.routes.courses.grade_stage_coding_answer",
            return_value={
                "score": 5,
                "max_score": 5,
                "feedback": "The solution meets the rubric.",
                "strengths": ["Correct behavior"],
                "improvements": [],
            },
        ) as grade_code:
            submitted = self.client.post(
                f"/api/courses/attempts/{attempt['attempt_id']}/submit",
                json={"answers": exam_answers, "coding_answer": "def solve(value): return value"},
                headers=headers,
            )
        self.assertEqual(submitted.status_code, 200, submitted.get_json())
        result = submitted.get_json()["attempt"]["result"]
        self.assertEqual(result["score_percent"], 88)
        self.assertTrue(result["passed"])
        self.assertEqual(result["weak_topics"], ["Application"])
        self.assertEqual(result["review"][3]["correct_answer"], "A")
        self.assertIn("Explanation for question 4.", result["review"][3]["explanation"])
        self.assertEqual(result["coding_review"]["score"], 5)
        self.assertEqual(result["coding_review"]["language"], "Python")
        grade_code.assert_called_once()
        with patch(
            "app.routes.courses.answer_course_result",
            return_value={
                "answer": "Your application topic is the main review area. [1]",
                "sources": [{
                    "citation": 1,
                    "title": "Approved Guide",
                    "url": "https://docs.example.org/guide",
                    "license": "Example License",
                    "license_url": "https://docs.example.org/license",
                }],
            },
        ) as coach:
            feedback = self.client.post(
                f"/api/courses/attempts/{attempt['attempt_id']}/coach",
                json={
                    "question": "What should I study next?",
                    "history": [],
                },
                headers=headers,
            )
        self.assertEqual(feedback.status_code, 200, feedback.get_json())
        self.assertIn("[1]", feedback.get_json()["answer"])
        self.assertEqual(feedback.get_json()["sources"][0]["title"], "Approved Guide")
        coach.assert_called_once()

        current = self.client.get("/api/courses/current").get_json()["enrollment"]
        self.assertEqual(current["current_stage"], 1)
        self.assertEqual(current["course"]["stages"][0]["status"], "completed")
        self.assertEqual(current["course"]["stages"][1]["status"], "available")
        next_stage = self.client.post(
            f"/api/courses/enrollments/{enrollment.id}/stages/1/attempts",
            json={},
            headers=headers,
        )
        self.assertEqual(next_stage.status_code, 201)

    def test_failed_stage_stays_available_and_rejects_invalid_answers(self):
        enrollment = self.add_enrollment()
        headers = {"X-CSRF-Token": self.csrf}
        started = self.client.post(
            f"/api/courses/enrollments/{enrollment.id}/stages/0/attempts",
            json={},
            headers=headers,
        )
        attempt_id = started.get_json()["attempt"]["attempt_id"]
        missing_code = self.client.post(
            f"/api/courses/attempts/{attempt_id}/submit",
            json={"answers": {}, "coding_answer": " "},
            headers=headers,
        )
        self.assertEqual(missing_code.status_code, 400)
        invalid = self.client.post(
            f"/api/courses/attempts/{attempt_id}/submit",
            json={"answers": {"20": "A"}, "coding_answer": "print('hello')"},
            headers=headers,
        )
        self.assertEqual(invalid.status_code, 400)
        with patch(
            "app.routes.courses.grade_stage_coding_answer",
            return_value={
                "score": 0,
                "max_score": 5,
                "feedback": "No working solution was provided.",
                "strengths": [],
                "improvements": ["Implement the required behavior."],
            },
        ):
            failed = self.client.post(
                f"/api/courses/attempts/{attempt_id}/submit",
                json={"answers": {"0": "B", "1": "A"}, "coding_answer": "pass"},
                headers=headers,
            )
        self.assertEqual(failed.status_code, 200, failed.get_json())
        result = failed.get_json()["attempt"]["result"]
        self.assertFalse(result["passed"])
        self.assertEqual(result["unanswered_count"], 18)
        self.assertEqual(enrollment.current_stage, 0)
        self.assertEqual(enrollment.status, "active")
        self.assertEqual(db.session.query(CourseStageAttempt).count(), 1)

        retry = self.client.post(
            f"/api/courses/enrollments/{enrollment.id}/stages/0/attempts",
            json={},
            headers=headers,
        )
        self.assertEqual(retry.status_code, 201)
        self.assertNotEqual(retry.get_json()["attempt"]["attempt_id"], attempt_id)

    def test_course_and_attempt_routes_enforce_auth_csrf_and_ownership(self):
        anonymous = self.app.test_client()
        self.assertEqual(
            anonymous.post("/api/courses/generate", json={"goal": "Learn Python"}).status_code,
            401,
        )
        missing_csrf = self.client.post(
            "/api/courses/generate", json={"goal": "Learn Python"}
        )
        self.assertEqual(missing_csrf.status_code, 403)

        enrollment = self.add_enrollment()
        attempt = self.client.post(
            f"/api/courses/enrollments/{enrollment.id}/stages/0/attempts",
            json={},
            headers={"X-CSRF-Token": self.csrf},
        ).get_json()["attempt"]
        other_client = self.app.test_client()
        other = other_client.post(
            "/api/auth/register",
            json={
                "full_name": "Another Student",
                "email": "another@example.edu",
                "password": "safe-password-43",
            },
        )
        self.assertEqual(other.status_code, 201)
        self.assertEqual(
            other_client.get(
                f"/api/courses/enrollments/{enrollment.id}"
            ).status_code,
            404,
        )
        self.assertEqual(
            other_client.get(
                f"/api/courses/enrollments/{enrollment.id}/stages/0/syllabus.pdf"
            ).status_code,
            404,
        )
        self.assertEqual(
            other_client.get(
                f"/api/courses/attempts/{attempt['attempt_id']}"
            ).status_code,
            404,
        )

    @patch("app.services.course_planner._api_get")
    def test_youtube_results_use_official_metadata_and_reject_invalid_ids(self, api_get):
        self.app.config["YOUTUBE_API_KEY"] = "server-only-test-key"
        api_get.side_effect = [
            {
                "items": [
                    {
                        "id": {"videoId": "abcdefghijk"},
                        "snippet": {
                            "title": "Python Functions Tutorial",
                            "channelTitle": "Example Learning",
                            "publishedAt": "2026-01-01T00:00:00Z",
                        },
                    },
                    {
                        "id": {"videoId": "not-valid"},
                        "snippet": {"title": "Ignored"},
                    },
                ]
            },
            {
                "items": [{
                    "id": "abcdefghijk",
                    "contentDetails": {"duration": "PT1H2M30S"},
                    "statistics": {"viewCount": "1200"},
                }]
            },
        ]
        with self.app.app_context():
            videos, warning = search_youtube_videos("Python functions")
        self.assertIsNone(warning)
        self.assertEqual(len(videos), 1)
        self.assertEqual(videos[0]["url"], "https://www.youtube.com/watch?v=abcdefghijk")
        self.assertEqual(videos[0]["duration"], "1h 3m")
        self.assertEqual(videos[0]["view_count"], 1200)
        self.assertEqual(api_get.call_args_list[0].args[0], "search")
        self.assertEqual(api_get.call_args_list[1].args[0], "videos")


if __name__ == "__main__":
    unittest.main()
